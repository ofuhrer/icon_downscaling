"""Build the offline paired map and observation report from the verified CSVs and arrays."""

from pathlib import Path
import base64
import json
import sys

import numpy as np
import pandas as pd

from snapshots import PALETTE
from valley_report import corridor, hour, speed


def encode(a):
    return base64.b64encode(a.tobytes()).decode()


def maps(d, surf, runs, trace):
    mask = corridor(d)
    fields = []
    for name, uv, n in [
        ("rea10", surf, 6),
        ("TPI_on_final", runs[0], 12),
        ("TPI_off_final", runs[1], 12),
    ]:
        mean = hour(speed(uv), n)
        np.testing.assert_allclose(mean[:, mask].mean(1), trace[name], atol=0.00002)
        assert np.isfinite(mean).all() and mean.max() < 65
        # 81 x 81 cell centres, clip half a cell at each boundary for exactly 16 km.
        fields.append(encode(np.rint(1000 * mean[:, 120:39:-1, 40:121]).astype("<u2")))
    return fields, encode(mask[120:39:-1, 40:121].astype("u1"))


def render(dest, folder, on, off):
    trace = pd.read_csv(dest / "Valley-stages.csv").query("region=='corridor'").sort_values("hour")
    assert list(trace.hour) == list(range(1, 42))
    stations = pd.read_csv(dest / "Station-hours.csv")
    rows = []
    for key, f in stations.groupby("station", sort=False):
        f = f.sort_values("hour")
        assert list(f.hour) == list(range(1, 42))
        s = f.iloc[0]
        rows.append(
            dict(
                name=key,
                x=s.x_m,
                y=s.y_m,
                height=s.mast_m,
                values=f[["obs", "rea10", "TPI_on", "TPI_off"]].values.tolist(),
            )
        )
    uv = [np.load(folder / f"run-{job}.npz")["surface"] for job in [on, off]]
    arrays, mask = maps(dict(np.load("native.npz")), np.load("surface.npz")["uv"], uv, trace)
    payload = dict(
        palette=PALETTE(np.linspace(0, 1, 256), bytes=True)[:, :3].tolist(),
        fields=arrays,
        mask=mask,
        stations=rows,
        means=trace[["rea10", "TPI_on_final", "TPI_off_final"]].values.tolist(),
    )
    template = Path(__file__).with_name("tpi_viewer.html").read_text()
    scores = pd.read_csv(dest / "Station-scores.csv")
    for key, window in [("DAY", "09-17"), ("ALL", "all"), ("OTHER", "other")]:
        f = scores[scores.window == window]
        table = f.pivot(index="station", columns="model", values="mae").reindex(
            [s["name"] for s in rows]
        )
        payload[key] = table[["rea10", "TPI_on", "TPI_off"]].values.tolist()
    ridge = pd.read_csv(dest / "Lidar-summary.csv")
    lines = []
    for flow in ["SE", "NW"]:
        r = ridge[ridge.flow == flow].set_index("run")
        for name, title in [("obs", "Lidar"), ("TPI_on", "TPI on"), ("TPI_off", "TPI off")]:
            a = r.loc[name]
            lines.append(
                "<tr><td>"
                + flow
                + "</td><td>"
                + title
                + "</td>"
                + "".join(f"<td>{a[c]:.3f}</td>" for c in ["approach", "crest", "lee", "drop"])
                + "</tr>"
            )
    html = template.replace(
        "@@DATA@@", json.dumps(payload, allow_nan=False, separators=(",", ":"))
    ).replace("@@ROWS@@", "".join(lines))
    for key in ["Ridge", "Valley"]:
        html = html.replace(
            "@@" + key + "@@", base64.b64encode((dest / (key + ".png")).read_bytes()).decode()
        )
    assert "@@" not in html
    (dest / "Explore.html").write_text(html)


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
