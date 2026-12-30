"""Estimate an empirical GP interval adjustment without either pilot week or any test sites."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .portable import Frozen
from .replay import save
from .variance import intervals
from .crossday import read
from .interval_transfer import evaluate


def keep_days(ends):
    days = (ends - np.timedelta64(1, "h")).astype("datetime64[D]")
    return np.logical_and.reduce(
        [
            abs(days - np.datetime64(date)) > np.timedelta64(7, "D")
            for date in ("2020-01-14", "2020-02-11", "2020-07-15")
        ]
    )


def estimate(y, speed, lo, hi, raw, tpi):
    if (
        not (y.shape == speed.shape == lo.shape == hi.shape == raw.shape)
        or (speed <= lo).any()
        or (speed >= hi).any()
    ):
        raise ValueError("invalid reference bounds")
    # Scale the lower and upper GP distances together to retain the skew.
    error = y - speed
    score = abs(error) / np.where(error < 0, speed - lo, hi - speed)
    group = (tpi > 50).astype(int) * 2 + (raw > 8).astype(int)
    params = []
    for index in range(4):
        use = (group == index) & np.isfinite(score)
        if use.sum() < 200:
            raise ValueError("insufficient calibration support")
        value = np.quantile(score[use], 0.90, method="higher")
        print(
            "high terrain, strong REA-L, pairs, sites, q90",
            index // 2,
            index % 2,
            use.sum(),
            use.any(0).sum(),
            value,
        )
        params.append(value)
    return np.array(params)


def fit(root, cal, mode):
    h = root / "hybrid"
    model = Frozen(h / "portable-be2fa5e/frozen.npz")
    with (
        np.load(root / "sek2020/annual-context.npz") as a,
        np.load(cal / "locations.npz") as loc,
        np.load(h / "network20-ba07284/context-2020.npz") as net,
        np.load(h / "reserve-19851ae/split-2020.npz") as reserve,
    ):
        t = net["ending"]
        np.testing.assert_array_equal(a["t"], reserve["hour"])
        np.testing.assert_array_equal(
            t, np.datetime64("2020-01-01T00") + a["t"].astype("timedelta64[h]")
        )
        pool = a["context"]
        hold = loc["ids"][loc["test"]]
        other = loc["ids"][~loc["test"]]
        if (
            set(net["context"]) & set(loc["ids"])
            or set(other) & set(a["ids"])
            or set(pool) & set(hold)
        ):
            raise ValueError("station overlap")
        first = np.array([list(pool).index(s) for s in net["context"]])
        ix = np.array([list(pool).index(s) for s in other])
        test = np.array([len(pool) + list(a["ids"]).index(k) for k in hold])
        n = len(first)
        rows = np.flatnonzero(keep_days(t) & reserve["with_margin"])
        if mode == "pilot":
            rows = rows[:24]
        elif mode != "year":
            raise ValueError("unknown mode")
        features = np.empty((len(rows), n + len(other) + len(test), len(model.names)), dtype="f4")
        for i, k in enumerate(model.names):
            features[:, :, i] = np.broadcast_to(a[k], (len(t), len(pool) + len(a["ids"])))[
                np.ix_(rows, np.r_[first, ix, test])
            ]
        np.testing.assert_array_equal(loc["tpi"][~loc["test"]], a["TOPO_TPI_2000M"][0, ix])
        y = a["y"][np.ix_(rows, ix)].astype(float)
        np.testing.assert_array_equal(a["t"][rows[:24]], np.arange(1, 25))
        # Only observations at the same calibration masts count.
        m = pd.read_csv(h / "installations.csv").set_index("installation_id")
        meta = pd.read_csv(h / "stations_metadata.csv").set_index("station").loc[other]
        dated = m.loc[meta.installation_id]
        np.testing.assert_array_equal(dated.nat_abbr, other)
        day = t[rows].astype("datetime64[D]")[:, None]
        active = (day > dated.since_date.to_numpy(dtype="datetime64[D]")) & (
            day < dated.till_date.fillna("2100-01-01").to_numpy(dtype="datetime64[D]")
        )
        y[~active] = np.nan
        obs = net["y"][rows]
        forecast = []
        for i, (x, v) in enumerate(zip(features, obs)):
            # Test predictions serve only as a reproducibility control in the first 24 hours.
            end = len(x) if i < 24 else n + len(ix)
            forecast.append(
                np.stack(model.predict(model.condition(x[:n], v, "observed"), x[n:end]))
            )
        pilot = np.stack(forecast[:24])
        with np.load(h / "netcompare-36b1356/pilot.npz") as p:
            np.testing.assert_array_equal(p["ids"], hold)
            np.testing.assert_allclose(pilot[:, :, len(ix) :], p["dated"], atol=1e-5, rtol=0)
        if mode == "pilot":
            save(Path("pilot.npz"), forecast=pilot)
            print("pilot reproduced", pilot.shape)
            return
        with np.load("pilot.npz") as p:
            np.testing.assert_allclose(pilot, p["forecast"], atol=1e-8, rtol=0)
        speed, mu, sd = np.moveaxis(np.stack([v[:, : len(ix)] for v in forecast]), 1, 0)
        lo, hi = intervals(model, mu, sd)
        raw = a["NWP_WSPEED_10M_AV"][np.ix_(rows, ix)]
        print("times, paired, sites", len(rows), np.isfinite(y).sum(), np.isfinite(y).any(0).sum())
        scales = estimate(y, speed, lo, hi, raw, loc["tpi"][~loc["test"]])
        save(Path("scales.npz"), scales=scales, ending_utc=t[rows], ids=other)


def verify(cal, x, z, *blocks):
    if len(blocks) not in (0, 2):
        raise ValueError("expected both paired samples")
    summaries = []
    with np.load("scales.npz") as s:
        for i, path in enumerate([x, z]):
            p = read(cal, path, blocks[i] if blocks else None)
            if (
                set(s["ids"]) & set(p["ids"][p["test"]])
                or np.intersect1d(s["ending_utc"], p["ending_utc"]).size
            ):
                raise ValueError("non-independent cases")
            with np.load(path / "sample.npz") as data:
                group = 2 * (p["tpi"] > 50) + (data["rea"] > 8).astype(int)
            for method in ["gp", "hybrid"]:
                if method not in p:
                    continue
                for label, scale in [("direct", 1.0), ("conditional", s["scales"][group])]:
                    low = np.maximum(0, p[method] + scale * (p["lower"] - p["gp"]))
                    high = p[method] + scale * (p["upper"] - p["gp"])
                    for g, sel in [
                        ("all", p["test"]),
                        ("high", p["test"] & (p["tpi"] > 50)),
                        ("valley", p["test"] & (p["tpi"] < -50)),
                    ]:
                        ok = sel & np.isfinite(p["obs"])
                        summaries.append(
                            dict(
                                date=p["date"],
                                model=method,
                                method=label,
                                group=g,
                                **evaluate(p["obs"][ok], low[ok], high[ok]),
                            )
                        )
    frame = pd.DataFrame(summaries)
    frame.to_csv("intervals-" + ("hybrid" if blocks else "gp") + ".csv", mode="x", index=False)
    print(frame[frame.group == "all"].round(4).to_string(index=False))


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        verify(*map(Path, sys.argv[2:]))
    else:
        fit(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[1])
