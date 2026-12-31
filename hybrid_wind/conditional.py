"""Fit a conditional location and scale correction from reporting-station deletions."""

from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

from .holdout import MODEL
from .network_replay import inputs
from .portable import Frozen
from .produce import digest
from .replay import save

# Half-octaves of 1 + speed, half-octaves of REA-L to GP ratio, and 100 m TPI.
SHAPE = (11, 13, 7)
PRIOR = 100.0
HOUR = np.timedelta64(1, "h")
DAYS = np.array(["2020-02-11", "2020-07-15"], dtype="datetime64[D]")


def coordinates(mean, raw, tpi):
    if (
        mean.shape != raw.shape
        or not np.isfinite(mean + raw).all()
        or not np.isfinite(tpi).all()
        or (mean < 0).any()
        or (raw < 0).any()
    ):
        raise ValueError("invalid wind or topography")
    a = np.log2(1 + mean.astype(float)) * 2
    b = np.log2(1 + raw.astype(float)) * 2 - a + 6
    c = np.broadcast_to(tpi / 100 + 3, a.shape)
    return np.stack([np.clip(x, 0, n - 1) for x, n in zip([a, b, c], SHAPE, strict=True)])


def fit(mean, raw, tpi, z):
    """Accumulate trilinearly weighted latent errors with a unit-normal prior."""
    if z.ndim != 1 or not len(z) or mean.shape != z.shape or not np.isfinite(z).all():
        raise ValueError("empty, misaligned or invalid residuals")
    xyz = coordinates(mean, raw, tpi)
    left = np.minimum(xyz.astype(int), np.array(SHAPE)[:, None] - 2)
    frac = xyz - left
    totals = np.zeros((3, *SHAPE))
    z = np.clip(z, -4.0, 4.0)
    for corner in np.ndindex(2, 2, 2):
        bit = np.array(corner)[:, None]
        weight = np.prod(np.where(bit, frac, 1 - frac), 0)
        address = np.ravel_multi_index(left + bit, SHAPE)
        for field, value in zip(totals, (weight, weight * z, weight * z * z), strict=True):
            field += np.bincount(address, weights=value, minlength=field.size).reshape(SHAPE)
    count, first, second = totals
    return np.stack((first / (count + PRIOR), (second + PRIOR) / (count + PRIOR), count))


def correct(table, mean, raw, tpi, mu, sd):
    if (
        table.shape != (3, *SHAPE)
        or not np.isfinite(table).all()
        or np.any(table[2] < 0)
        or mean.shape != mu.shape
        or mu.shape != sd.shape
        or not np.isfinite(mu + sd).all()
        or not (sd > 0).all()
    ):
        raise ValueError("invalid calibration or distribution")
    xyz = coordinates(mean, raw, tpi)
    a, b = (map_coordinates(field, xyz, order=1, mode="nearest") for field in table[:2])
    var = b - a * a
    if (var <= 0).any():
        raise ValueError("nonpositive variance")
    return mu + a * sd, np.sqrt(var) * sd


def blocks(ending):
    """Leave out one calendar quarter plus a full week on either side."""
    if ending.ndim != 1 or (np.diff(ending) <= np.timedelta64(0, "h")).any():
        raise ValueError("unordered hours")
    start = ending - HOUR
    edges = np.arange("2020-01", "2021-02", 3, dtype="datetime64[M]").astype("datetime64[h]")
    if not ((start >= edges[0]) & (start < edges[-1])).all():
        raise ValueError("development year only")
    for a, b in zip(edges[:-1], edges[1:], strict=True):
        test = (start >= a) & (start < b)
        train = (start < a - 168 * HOUR) | (start >= b + 168 * HOUR)
        if test.any():
            if not train.any():
                raise ValueError("no independent training hours")
            yield train, test


def prepare(root, pilot, *, buffered=False):
    from .exceedance import latent
    from .network_spread import PLAN, REFERENCE

    h = root / "hybrid"
    network = h / "network20-ba07284"
    plan = h / "quality-747e56d/plan-2020.npz"
    model = h / "portable-be2fa5e/frozen.npz"
    control = h / "netcompare-36b1356/comparison.npz"
    for path, sha in [
        (model, MODEL),
        (plan, PLAN),
        (control, REFERENCE),
        (
            network / "context-2020.npz",
            "18cdf25ef6a2174224bc53582048c76f20e9c31cf882f86315693fc265c53504",
        ),
        (
            root / "sek2020/annual-context.npz",
            "3349af524cc15f8ae216055ea4e651b44307f41212ec764e9096f0ab0c9c9e65",
        ),
    ]:
        if digest(path) != sha:
            raise ValueError(f"changed development source {path.name}")
    gp = Frozen(model)
    mask, _, p, ids, x, y, _, _, _, _ = inputs(root, network, gp, False)
    with np.load(plan) as design, np.load(control) as ref:
        context = design["context"]
        np.testing.assert_array_equal(context, mask["context"])
        np.testing.assert_array_equal(ids, design["ids"])
        np.testing.assert_array_equal(p + 1, ref["hours"])
        np.testing.assert_array_equal(ids, ref["ids"])
        if set(ids) & set(context) or len(set(context)) != 121 or len(set(ids)) != 48:
            raise ValueError("invalid site exclusions")
        ends = design["ending_utc"][p]
        keep = design["margin"][p]
        np.testing.assert_array_equal(keep, np.arange(8760) < 8758)
        sample = np.isin((ends - HOUR).astype("datetime64[D]"), DAYS)
        assert sample.sum() == 48
        ix = np.where(sample if pilot else keep)[0]
        target = ref["dated"][ix]
        if buffered:
            subset = design["buffered"]
            if not 10 < subset.sum() < len(context):
                raise ValueError("invalid exclusion area")
            y = np.where(subset, y, np.nan)
    n = len(context)
    tpi = x[0, :n, gp.names.index("TOPO_TPI_2000M")]
    raw = x[ix, :n, gp.names.index("NWP_WSPEED_10M_AV")]
    valid = np.isfinite(y[ix])
    mean = np.full(raw.shape, np.nan)
    residual = np.full_like(mean, np.nan)
    for k, i in enumerate(ix):
        features, obs = x[i, :n], y[i]
        ok = valid[k]
        if y.shape[1] != n or ok.sum() < 10 or not ((obs[ok] > 0) & (obs[ok] < gp.a / gp.c)).all():
            raise ValueError("invalid dated conditioning reports")
        speed, mu, sd = gp.leave_one_out(features, obs)
        mean[k, ok] = speed
        residual[k, ok] = (latent(gp, obs[ok].astype(float)) - mu) / sd
        if sample[i] or k % 720 == 0:
            if not buffered:
                expected = gp.predict(gp.condition(features, obs, "observed"), x[i, n:])
                np.testing.assert_array_equal(expected, target[k])
            col = np.flatnonzero(ok)[k % ok.sum()]
            other = obs.copy()
            other[col] = np.nan
            check = gp.predict(gp.condition(features, other, "observed"), features[col : col + 1])
            np.testing.assert_allclose(
                np.ravel(check),
                [speed[k % ok.sum()], mu[k % ok.sum()], sd[k % ok.sum()]],
                rtol=0,
                atol=1e-5,
            )
    out = dict(
        mean=mean,
        raw=raw,
        tpi=tpi,
        residual=residual,
        context=context,
        ids=ids,
        ending=ends[ix],
        model=MODEL,
        plan=PLAN,
    )
    if buffered:
        if valid[:, ~subset].any():
            raise ValueError("neighbour leakage")
        out["buffered"] = subset
    print("hours, leave-one-out residuals, sites", len(ix), valid.sum(), n)
    if not pilot:
        with np.load("pilot.npz") as test:
            for key, values in out.items():
                np.testing.assert_array_equal(
                    values[sample[ix]] if key in ("mean", "raw", "residual", "ending") else values,
                    test[key],
                )
        print("matched both pilot days")
    save(Path("pilot.npz" if pilot else "training.npz"), **out)


def learn(d, train):
    valid = np.isfinite(d["residual"]) & train[:, None]
    if not np.array_equal(valid, np.isfinite(d["mean"]) & train[:, None]):
        raise ValueError("inconsistent reports")
    return fit(
        d["mean"][valid],
        d["raw"][valid],
        np.broadcast_to(d["tpi"], valid.shape)[valid],
        d["residual"][valid],
    )


if __name__ == "__main__":
    if sys.argv[2] not in ("pilot", "year"):
        raise ValueError("expected pilot or year")
    prepare(Path(sys.argv[1]), sys.argv[2] == "pilot")
