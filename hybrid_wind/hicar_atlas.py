"""Test the static HICAR exposure increment on archived 250 m columns before projection."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import map_coordinates

from .daily import sealed
from .dense_score import speed_metrics
from .hicar_exposure import ATLAS
from .operational import locate
from .produce import digest, bounded_target
from .score_pair import spatial_difference
from .season_sample import MONTHLY, REPLICATION, REPLICA_BATCHES
from .season_score import point_series, read
from .stages import increment
from .valley_exposure import ARCHIVE

REA_ATLAS = "eeec1c7bf6459a9bc462e1fbf8f48959b4f310dd26383645b392d13ee3cf1b7b"


def local_factor(native, background, reference, valid):
    """Quarter-weight HICAR anomaly per unit of REA-L speed. No fill beyond support."""
    if (
        native.shape != background.shape
        or native.shape != reference.shape
        or valid.shape != native.shape
        or valid.dtype != bool
        or not np.isfinite((native + background + reference)[valid]).all()
        or (reference[valid] <= 0).any()
        or (native[valid] < 0).any()
        or (background[valid] < 0).any()
    ):
        raise ValueError("invalid annual support")
    result = np.zeros_like(native, dtype=float)
    result[valid] = 0.25 * (native[valid] - background[valid]) / reference[valid]
    return result


def atlas_grid(root, ids):
    for stem, sha in [
        ("grid", ARCHIVE["grid"]),
        ("atlasH", ATLAS),
        ("atlasR", REA_ATLAS),
        ("annualH", ARCHIVE["annualH"]),
    ]:
        if digest(root / (stem + ".npz")) != sha:
            raise ValueError("unverified annual climate")
    with (
        np.load(root / "grid.npz") as g,
        np.load(root / "atlasH.npz") as a,
        np.load(root / "atlasR.npz") as b,
        np.load(root / "annualH.npz") as d,
    ):
        swiss, ch = g["swiss"], g["ch"]
        x, y = g["e"], np.sort(g["n"])
        np.testing.assert_array_equal(g["x"][0], x[::4] + 375)
        np.testing.assert_array_equal(g["y"][:, 0], y[::4] + 375)
        rows, cols = np.where(swiss)
        coords = np.stack(((rows - 1.5) / 4, (cols - 1.5) / 4))

        def expand(values):
            data = np.zeros(ch.shape)
            data[ch] = values
            return map_coordinates(data, coords, order=1, mode="constant", cval=0)

        support = expand(np.ones(ch.sum()))
        native = np.full(g["interior"].shape, np.nan)
        native[g["interior"]] = a["annual"][0]
        values = native.ravel()[g["match"]]
        ok = np.isfinite(values) & (support > 0)
        denom = np.where(ok, support, 1)
        factors = local_factor(
            values, expand(a["regional"][0]) / denom, expand(b["regional"][0]) / denom, ok
        )
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        # Independently reconcile the native and coarse climate against the 8,784-hour archive.
        idx = g["loc"][0, use]
        target = native.ravel()[idx]
        valid = np.isfinite(target)
        np.testing.assert_allclose(
            target[valid], d["station"][:, 0, use][:, valid].mean(0, dtype=float), atol=1e-6, rtol=0
        )
        e, n = g["sx"][use], g["sy"][use]
        near = np.argmin((g["x"][ch, None] - e) ** 2 + (g["y"][ch, None] - n) ** 2, axis=0)
        np.testing.assert_allclose(
            a["regional"][0, near], a["sites"][:, use].mean(0, dtype=float), atol=1e-6, rtol=0
        )
        j, i = locate(y, n)[0], locate(x, e)[0]
        field = np.zeros(swiss.shape)
        field[swiss] = factors
        mask = np.zeros_like(swiss)
        mask[swiss] = ok
        print(
            "Swiss cells, supported, reference masts, active masts",
            len(ok),
            ok.sum(),
            valid.sum(),
            mask[j, i].sum(),
        )
        print("factor quantiles", np.quantile(factors[ok], [0, 0.01, 0.5, 0.99, 1]))
        return e, n, field, mask, j, i


def atlas(h, ids):
    e, n, field, mask, j, i = atlas_grid(h.parent / "sek2020", ids)
    return e, n, field[j, i], mask[j, i]


def replay(uv, mix, agl, scale, target):
    """Reconstruct scalar speed at the exact pre-projection stage."""
    if (
        len(uv) != len(target) + 1
        or uv.shape[1:] != (2, len(scale))
        or target.shape[1:] != scale.shape
        or (scale <= 0).any()
    ):
        raise ValueError("wrong hourly columns")
    out = []
    for i, t in enumerate(target):
        u, v = increment(uv[i : i + 2], t, mix, agl).transpose(1, 0, 2)
        out.append(np.hypot(u, v).mean(0) / scale)
    return np.array(out)


def compare(h, year, days, point, e, n, factor):
    folder = h / ("season-results" if year == 2019 else "replica-results")
    values = []
    for day in sorted(days):
        d, speeds, *_ = read(h, folder, day, point)
        np.testing.assert_array_equal(d["e"], e)
        np.testing.assert_array_equal(d["n"], n)
        with np.load(sealed(folder, day)) as f, np.load(sealed(folder / "trace", day)) as a:
            gp, centre = np.moveaxis(f["targets"], 1, 0)
            args = [a[k] for k in ("uv", "mix", "agl", "scale")]
            old = replay(*args, a["target"])
            np.testing.assert_allclose(old, speeds["adjusted"], rtol=0, atol=1e-9)
            new = np.maximum(0, centre + factor * f["raw"])
            target = bounded_target(a["initial"][..., 0] * a["scale"], gp, new)
            trial = replay(*args, target)
            values.append((d["obs"], centre, new, old, trial, speeds["projected"]))
    obs, centre, new, old, trial, projected = (np.concatenate(x) for x in zip(*values, strict=True))
    tpi = point["tpi"]
    groups = dict(all=np.ones(len(tpi), bool), high=tpi > 50, valley=tpi < -50)
    scores = []
    for key, m in groups.items():
        for method, x in dict(
            centre=centre,
            atlas_centre=new,
            adjusted=old,
            atlas_adjusted=trial,
            original_projected=projected,
        ).items():
            scores.append(
                dict(year=year, group=key, method=method, **speed_metrics(obs[:, m], x[:, m]))
            )
    site = pd.DataFrame(dict(year=year, site=point["ids"], tpi=tpi, factor=factor))
    pairs = []
    for method, x, y in (("centre", new, centre), ("adjusted", trial, old)):
        after, before = [np.nanmean(abs(obs - a), 0) for a in (x, y)]
        site[method + "_change"] = after - before
        if not np.isfinite(after + before).all():
            raise ValueError("missing station")
        pairs.append(
            dict(
                year=year,
                stage=method,
                **spatial_difference(e, n, np.zeros_like(before), after, before),
            )
        )
    return pd.DataFrame(scores), site, pd.DataFrame(pairs)


def run(h, mode):
    # Avoid the 30 December 2019 HICAR spin-up and the preceding seven days.
    dates = {
        2019: sorted(d for d in MONTHLY if d < "2019-12-23"),
        2023: {"twelve": sum(REPLICA_BATCHES[:3], ()), "full": REPLICATION}[mode],
    }
    p = point_series(h, 2019)
    e, n, factor, mask = atlas(h, p["ids"])
    parts = []
    for year, days in dates.items():
        point = point_series(h, year)
        np.testing.assert_array_equal(point["ids"], p["ids"])
        print(year, len(days))
        scores, sites, pairs = compare(h, year, days, point, e, n, factor)
        parts.append((scores, sites.assign(supported=mask), pairs))
    for k, frames in zip(("scores", "stations", "changes"), zip(*parts, strict=True), strict=True):
        out = pd.concat(frames)
        out.to_csv(k + ".csv", index=False, mode="x")
        if k == "changes":
            print(out.round(5).to_string(index=False))


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
