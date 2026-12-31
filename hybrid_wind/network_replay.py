"""Estimate network-induced changes with weather, targets and source values held fixed."""

from pathlib import Path
import sys
import numpy as np

from .portable import Frozen
from .replay import save
from .variance import intervals


def matching_hours(t):
    """Match by interval start in UTC, dropping the extra 24 leap-day intervals."""
    start = t - np.timedelta64(1, "h")
    year = start.astype("datetime64[Y]").astype(int) + 1970
    winter = np.flatnonzero(year == 2005)
    index = np.flatnonzero(
        (year == 2020) & (start.astype("datetime64[D]") != np.datetime64("2020-02-29"))
    )
    if len(index) != 8760 or len(winter) != 8760:
        raise ValueError("expected complete years")
    for part in ("M", "h"):
        modulo = 12 if part == "M" else 24
        col = start.astype(f"datetime64[{part}]").astype(int) % modulo
        np.testing.assert_array_equal(col[winter], col[index])
    day = start.astype("datetime64[D]") - start.astype("datetime64[M]").astype("datetime64[D]")
    np.testing.assert_array_equal(day[winter], day[index])
    return winter, index


def skill(gp, z, y, tpi):
    speed, mu, sd = z.transpose(1, 0, 2)
    lo, hi = intervals(gp, mu, sd)
    use = np.isfinite(y)
    excess = speed > 8
    high = y > 8
    diff = speed - y

    def mae(sel):
        return np.nanmean(abs(diff[:, sel]), 0).mean()

    print(
        "hourly, high, low, MAE of means, CSI, coverage",
        mae(slice(None)),
        mae(tpi > 50),
        mae(tpi < -50),
        abs(np.nanmean(diff, 0)).mean(),
        (excess & high & use).sum() / ((excess | high) & use).sum(),
        np.mean((((lo <= y) & (y <= hi)) & use).sum(0) / use.sum(0)),
        flush=True,
    )


def inputs(root, network, gp, pilot):
    src = root / "sek2020"
    mask = np.load(network / "archive-mask.npz")
    current = np.load(network / "context-2020.npz")
    first, second = matching_hours(mask["ending"])
    c = np.load(src / "annual-context.npz")
    target = np.load(src / "annual-target.npz")
    verified = np.load(root / "hybrid/variance-340011d/year.npz")
    np.testing.assert_array_equal(c["ids"], target["ids"])
    np.testing.assert_array_equal(c["t"], target["t"])
    np.testing.assert_array_equal(verified["hours"], c["t"])
    np.testing.assert_array_equal(mask["context"], current["context"])
    if set(c["ids"]) & set(mask["context"]):
        raise ValueError("target leakage")
    swiss = (target["smn"] | target["spn"]).astype(bool)
    ids = target["ids"][swiss]
    np.testing.assert_array_equal(verified["ids"], ids)
    tpi = c["TOPO_TPI_2000M"][0, -len(swiss) :][swiss]
    cols = np.array([list(c["context"]).index(k) for k in mask["context"]])
    use = np.r_[cols, len(c["context"]) + np.flatnonzero(swiss)]
    rows = (current["ending"] - np.datetime64("2020-01-01T01")) // np.timedelta64(1, "h")
    np.testing.assert_array_equal(rows, np.arange(8784))
    p = second - np.searchsorted(mask["ending"], current["ending"][0])
    np.testing.assert_array_equal(current["ending"][p], mask["ending"][second])
    if pilot:
        first, p = first[:24], p[:24]
    y = current["y"][p]
    np.testing.assert_array_equal(y[np.isfinite(y)], c["y"][p][:, cols][np.isfinite(y)])
    features = np.empty((len(p), len(use), len(gp.names)), dtype="f4")
    for j, name in enumerate(gp.names):
        features[:, :, j] = np.broadcast_to(c[name], (8784, len(c["context"]) + len(swiss)))[
            np.ix_(p, use)
        ]
    out = {"full": verified["observed"][p]}
    obs = target["obs"][p][:, swiss].astype(float)
    raw = target["rea"][p][:, swiss]
    return mask, first, p, ids, features, y, obs, raw, out, tpi


def replay(root, network, model, pilot):
    gp = Frozen(model)
    mask, first, p, ids, features, y, obs, raw, out, tpi = inputs(root, network, gp, pilot)
    nt = y.shape[1]
    for key, valid in [
        ("dated", np.isfinite(y)),
        ("early", mask["active"][first]),
        ("core", np.broadcast_to(mask["core"], y.shape)),
    ]:
        cond = np.where(valid, y, np.nan)
        count = np.isfinite(cond).sum(1)
        if count.min() == 0:
            raise ValueError("empty network")
        print(key, "reporting min,mean", count.min(), count.mean(), flush=True)
        out[key] = np.stack(
            [
                gp.predict(gp.condition(x[:nt], v, "observed"), x[nt:])
                for x, v in zip(features, cond)
            ]
        )
    positive_support = np.isfinite(obs).any(axis=0)
    if not pilot:
        if not positive_support.all():
            raise ValueError("empty annual site")
        with np.load("pilot.npz") as earlier:
            np.testing.assert_array_equal(earlier["ids"], ids)
            np.testing.assert_array_equal(earlier["hours"], p[:24] + 1)
            for key, v in out.items():
                np.testing.assert_allclose(v[:24], earlier[key], atol=1e-8, rtol=0)
    print("scored sites, hours with observations", positive_support.sum(), np.isfinite(obs).sum())
    for k, v in out.items():
        print(k, end=" ")
        skill(gp, v[:, :, positive_support], obs[:, positive_support], tpi[positive_support])
        print(
            "cheap speed MAE",
            np.nanmean(abs(0.75 * v[:, 0] + 0.25 * raw - obs)[:, positive_support], 0).mean(),
        )
    for k, left, right in [
        ("early to dated", "early", "dated"),
        ("dated to full", "dated", "full"),
        ("core to dated", "core", "dated"),
    ]:
        delta = out[right][:, 0] - out[left][:, 0]
        site = delta.mean(0)
        print(
            k,
            "speed MAE, mean change, site range/count>0.2",
            abs(delta).mean(),
            site.mean(),
            site.min(),
            site.max(),
            (abs(site) > 0.2).sum(),
            flush=True,
        )
    save(Path("pilot.npz" if pilot else "comparison.npz"), ids=ids, hours=p + 1, **out)


if __name__ == "__main__":
    replay(*map(Path, sys.argv[1:4]), pilot=sys.argv[4] == "pilot")
