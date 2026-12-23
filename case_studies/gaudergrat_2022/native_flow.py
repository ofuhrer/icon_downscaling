"""Trace observed sign to fixed, unmodified REA-L columns near the crest."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Geod, Transformer

from gates import qc, select


def unit(g):
    tr = Transformer.from_crs(2056, 4326, always_xy=True)
    lon, lat = tr.transform(g.e.to_numpy(), g.n.to_numpy())
    lon0, lat0 = tr.transform(g.e0.to_numpy(), g.n0.to_numpy())
    az, _, length = Geod(ellps="WGS84").inv(lon0, lat0, lon, lat)
    a = np.deg2rad(az)
    d = np.column_stack((length * np.sin(a), length * np.cos(a), g.z - g.z0))
    return d / np.linalg.norm(d, axis=1, keepdims=True)


def component(data, j, height, direction):
    z = data["HHL"][:, j]
    full = (z[1:] + z[:-1]) / 2
    # No below-ground extrapolation, even at nearby points on higher ridges.
    return sum(
        direction[:, k]
        * np.interp(height, z if k == 2 else full, data[key][:, j], left=np.nan, right=np.nan)
        for k, key in enumerate(("U", "V", "W"))
    )


def analyze(folder, gates, profiles):
    archive = {}
    for path in folder.glob("native-*.npz"):
        with np.load(path) as d:
            h = int(d["hour"])
            assert h not in archive
            archive[h] = dict(d)
    source = archive[36]
    for state in archive.values():
        for name in ("cell", "e", "n", "HHL"):
            np.testing.assert_array_equal(state[name], source[name])
    cols = np.argsort(source["distance"])[:5]
    rows = []
    ref = profiles[(profiles.test == "primary") & profiles.offset_m.eq(0)]
    ref = ref[ref["mode"].isin(["reference", "RHE"])]
    for row in ref.itertuples():
        mode = "RHE" if row.mode == "RHE" else "RHI"
        g = gates[gates.event.eq(row.event) & gates["mode"].eq(mode)]
        g = g[select(g, "RHE" if mode == "RHE" else "ref", 0)]
        sign = 1 if row.flow == "NW" else -1
        assert np.isclose(sign * qc(g), row.obs, atol=1e-6)
        g = g[g.valid]
        assert len(g) == row.n and g.sec.nunique() == 1
        h, sec = divmod(int(g.sec.iloc[0]) + 3600 * row.shift, 3600)
        a = sec / 3600
        direction = unit(g)
        if h not in archive or h + 1 not in archive:
            raise ValueError(f"Missing hour for {row.event} at shift {row.shift}")
        for rank, j in enumerate(cols, 1):
            left, right = [component(archive[t], j, g.z, direction) * sign for t in (h, h + 1)]
            if not np.isfinite(left + right).all():
                continue
            rows.append(
                dict(
                    event=row.event,
                    flow=row.flow,
                    level=row.mode,
                    shift=row.shift,
                    rank=rank,
                    cell=source["cell"][j],
                    distance=source["distance"][j],
                    terrain=source["HHL"][0, j],
                    start_hour=h,
                    fraction=a,
                    n=row.n,
                    obs=row.obs,
                    native=np.median(left * (1 - a) + right * a),
                    native_start=np.median(left),
                    native_end=np.median(right),
                    native_nearest=np.median(left if a < 0.5 else right),
                    prepared=row.input200,
                    hicar=row.H200,
                )
            )
    table = pd.DataFrame(rows)
    assert len(table[table["rank"] == 1]) == len(ref) == 68
    summaries = []
    for key, f in table.groupby(["flow", "level", "shift"]):
        for label, data in [("closest", f[f["rank"] == 1]), ("nearby", f)]:
            for model in ("native", "native_nearest", "prepared", "hicar"):
                if label == "nearby" and model in ("prepared", "hicar"):
                    continue
                summaries.append(
                    dict(
                        flow=key[0],
                        level=key[1],
                        shift=key[2],
                        columns=label,
                        model=model,
                        events=data.event.nunique(),
                        pairs=len(data),
                        same_sign=int((data[model] * data.obs > 0).sum()),
                        positive=int((data[model] > 0).sum()),
                        median=float(data[model].median()),
                    )
                )
    return table, pd.DataFrame(summaries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["folder", "gates", "out"]:
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    df, summary = analyze(
        args.folder, pd.read_csv(args.gates), pd.read_csv(args.out / "input-200/profiles.csv")
    )
    df.to_csv(args.out / "native_events.csv", index=False, float_format="%.6f")
    summary.to_csv(args.out / "native_sign.csv", index=False, float_format="%.6f")
