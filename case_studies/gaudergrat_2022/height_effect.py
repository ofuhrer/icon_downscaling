"""Model-only changes across heights at the lidar sampling positions and times."""

from pathlib import Path
import argparse

import numpy as np
import pandas as pd
from scipy.interpolate import RegularGridInterpolator

from beam import coordinates, sample
from gates import BINS, select, qc


def at_height(d, g):
    x, y, unit = coordinates(g, str(d["crs"]))
    assert np.max(np.abs(unit[:, 2])) < 1e-7
    t = g.sec.to_numpy()

    def radial(u, v, axis):
        def interp(field):
            return RegularGridInterpolator((d["time"], axis, axis), field)((t, y, x))

        a, b = interp(u), interp(v)
        return a * unit[:, 0] + b * unit[:, 1], np.hypot(a, b)

    g = g.copy()
    g["radial10"], g["scalar10"] = radial(d["u10"], d["v10"], d["axis8"])
    g["radial_low"], g["scalar_low"] = radial(d["u"][:, 0], d["v"][:, 0], d["axis"])
    m = sample(d, t, x, y, g.z.to_numpy(), g.terrain.to_numpy(), unit)
    g["beam_height"] = g.z.to_numpy() - m.surface.to_numpy()
    g["low_height"] = (m.lowest - m.surface).to_numpy()
    g["beam"] = m.asl_linear.to_numpy()
    for level in [30, 60, 100]:
        result = sample(d, t, x, y, np.full(len(x), level, dtype=float), np.zeros_like(x), unit)
        g["radial" + str(level)] = result.agl_linear.to_numpy()
    return g


def profile(d, gates, reference, name=None):
    if name is None:
        name = "H" + str(int(d["dx"]))
    q = reference[
        (reference.test == "primary") & (reference["shift"] == 0) & reference["mode"].eq("RHE")
    ]
    g = gates[gates["mode"].eq("RHE") & gates.event.isin(q.event)].copy()
    g = at_height(d, g)
    results = []
    fields = [
        "radial10",
        "scalar10",
        "radial_low",
        "scalar_low",
        "radial30",
        "radial60",
        "radial100",
        "beam",
        "low_height",
        "beam_height",
    ]
    for row in q.itertuples():
        sign = 1 if row.flow == "NW" else -1
        u = g[g.event.eq(row.event)]
        u = u[select(u, "RHE", row.offset_m * sign) & u.valid]
        assert row.n == len(u) and np.isfinite(u[fields]).all().all()
        np.testing.assert_allclose(sign * qc(u), row.obs, atol=2e-6)
        np.testing.assert_allclose(sign * u.beam.median(), getattr(row, name), atol=2e-6)
        results.append(
            dict(
                event=row.event,
                run=name,
                flow=row.flow,
                offset=row.offset_m,
                obs=row.obs,
                **{
                    k: float(u[k].median()) * (sign if k.startswith("radial") or k == "beam" else 1)
                    for k in fields
                },
            )
        )
    return pd.DataFrame(results)


def summarize(table):
    rows = []
    for (flow, run), f in table.groupby(["flow", "run"]):
        assert f.event.nunique() == (12 if flow == "SE" else 5)
        assert all(np.array_equal(np.sort(block.offset), BINS) for _, block in f.groupby("event"))
        for label in [
            "obs",
            "beam",
            "radial10",
            "radial_low",
            "radial30",
            "radial60",
            "radial100",
            "scalar10",
            "scalar_low",
        ]:
            b = f.pivot(index="event", columns="offset", values=label)
            drop = b[0] - b[270]
            hours = pd.to_datetime(b.index).ceil("h")
            omit = [drop[hours != h].mean() for h in hours.unique()]
            rows.append(
                dict(
                    flow=flow,
                    run=run,
                    variable=label,
                    events=len(b),
                    rise=(b[0] - b[-270]).mean(),
                    drop=drop.mean(),
                    positive_drop=(drop > 0).sum(),
                    omit_min=min(omit),
                    omit_max=max(omit),
                    **{str(k): b[k].mean() for k in BINS},
                )
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("gates", type=Path)
    parser.add_argument("cores", type=Path, nargs="+")
    a = parser.parse_args()
    g = pd.read_csv(a.gates)
    p = pd.read_csv(a.dest / "profiles.csv")
    rows = []
    for core in a.cores:
        with np.load(core) as d:
            rows.append(profile(dict(d), g, p))
    events = pd.concat(rows, ignore_index=True)
    events.to_csv(a.dest / "heights.csv", index=False, float_format="%.6f")
    summarize(events).to_csv(a.dest / "height_profiles.csv", index=False, float_format="%.6f")
