"""Full-domain archived 10 m speed for selected UTC ending hours and buffered ML inputs."""

import json
from pathlib import Path
import os

import netCDF4 as nc
import numpy as np

from extract import publish
from ml_inputs import grid, terrain

HOURS = np.r_[13:22, 33:42] if os.environ.get("KIND") == "windows" else np.array([15, 17, 20, 37])
RUNS = {250: 6011061, 200: 6011059, 100: 6011065, 50: 6011202}


def speed(path, dx):
    d = json.loads((path / "segment.json").read_text())
    assert d["status"] == "complete" and not d["validation_warnings"] and d["output_times"] == 493
    with nc.Dataset(d["static"]) as f:
        x = np.asarray(f["x"][:])
        np.testing.assert_array_equal(x, np.arange(-16000, 16001, dx))
        np.testing.assert_array_equal(f["y"][:], x)
        topo = f["topo"][:].filled(np.nan)
    times = HOURS[:, None] * 3600 + np.arange(-3600, 1, 300)
    chosen = set(times.ravel())
    records = {}
    timeline = []
    for p in sorted((path / "output").glob("*.nc")):
        with nc.Dataset(p) as src:
            t = src["time"]
            sec = nc.date2num(nc.num2date(t[:], t.units), "seconds since 2022-05-02 00:00:00")
            # Same second rounding as compact.py, checked against the full timeline.
            timeline.extend(np.rint(sec).astype(int))
            ix = [i for i, s in enumerate(np.rint(sec)) if s in chosen]
            if not ix:
                continue
            for i in ix:
                s = int(round(sec[i]))
                assert s not in records
                u, v = [src[k][i].filled(np.nan) for k in ("u10m", "v10m")]
                records[s] = np.hypot(u, v)
    np.testing.assert_array_equal(timeline, np.arange(0, 41 * 3600 + 1, 300))
    assert set(records) == chosen
    out = np.stack(
        [
            ((records[h[0]] + records[h[-1]]) * 0.5 + sum(records[k] for k in h[1:-1])) / 12
            for h in times
        ]
    )
    assert out.shape == (len(HOURS), len(x), len(x)) and np.isfinite(out).all()
    publish(
        f"speed-{dx}",
        axis=x,
        hours=HOURS,
        topo=topo,
        speed=out,
        job=RUNS[dx],
        revision=d["hicar_commit"],
    )
    print(dx, out.shape, out.min(), out.max(), flush=True)


if __name__ == "__main__":
    root = Path(os.environ["RESULTS"]).parent
    if os.environ["KIND"] == "windows" and os.environ.get("MAP_RUNS"):
        RUNS = {int(k): int(v) for k, v in json.loads(os.environ["MAP_RUNS"]).items()}
        assert set(RUNS) <= {500, 1000} and all(v > 0 for v in RUNS.values())
    if os.environ["KIND"] == "grid":
        # Allow for grid convergence between LV95 and HICAR's projection.
        grid(17000)
        terrain(17500)
    else:
        for dx, job in RUNS.items():
            speed(root / f"32km_{dx}m/run-{job}", dx)
