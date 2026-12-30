"""Check surface vectors at Weissfluhjoch using the same 18 ending hours."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from pyproj import Transformer
from case_studies.gaudergrat_2022.valley_report import observations, hour
from preprocessing.hicarprep.rotation import grid_to_earth_wind
from hybrid_wind.analysis import Domain


def check(folder, archive, output):
    domain = Domain(folder / "domain.nc")
    with np.load(archive / "context.npz") as ctx:
        e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(domain.lon, domain.lat)
        (k,) = np.flatnonzero(ctx["ids"] == "WFJ")
        assert not ctx["train"][k]
        idx = np.hypot(e - ctx["x"][k], n - ctx["y"][k]).argmin()
        base = np.column_stack([ctx[f"NWP_{component}_10M_AV"][:, k] for component in ("U", "V")])
        times = ctx["t"]
    speed, vec = observations("WFJ", archive / "valley")
    df = pd.read_csv(output / "stations.csv")
    a = df[df.site == "WFJ"].copy()
    h = a.hour.to_numpy()
    np.testing.assert_array_equal(h, np.r_[13:22, 33:42])
    np.testing.assert_allclose(speed[h - 1], a.obs, atol=0.16)
    rows = []
    for t in h:
        with np.load(output / f"hour-{t}.npz") as f:
            assert f["end_hour"] == t and f["max_flux_error"] < 1.0e-9
            rows.append([f[name].flat[idx] for name in ("u", "v", "diagnostic_u", "diagnostic_v")])
    vals = np.asarray(rows)
    np.testing.assert_array_equal(times[h], 20448 + h)
    with np.load(archive / "core-6011061-6011062.npz") as core:
        np.testing.assert_array_equal(core["time"], np.arange(493) * 300)
        (site,) = np.flatnonzero(core["station"] == "WFJ")
        row, col = np.unravel_index(idx, domain.lat.shape)
        np.testing.assert_allclose(
            [domain.x[col], domain.y[row]], [core["sx_cell"][site], core["sy_cell"][site]], atol=1
        )
        u, v = grid_to_earth_wind(
            core["mast_u"][:, site, None, None],
            core["mast_v"][:, site, None, None],
            *(term[row : row + 1, col : col + 1] for term in domain.rotation),
        )
        u, v = u.ravel(), v.ravel()
        baseline = hour(np.column_stack([u, v]), 12)[h - 1]
        np.testing.assert_allclose(hour(np.hypot(u, v), 12)[h - 1], a.hicar, atol=1e-4)
    for name, pred in [
        ("REA-L", base[h]),
        ("HICAR", baseline),
        ("diagnostic", vals[:, 2:]),
        ("hybrid", vals[:, :2]),
    ]:
        d = vec[h - 1]
        direction = np.degrees(
            np.arctan2(abs(pred[:, 0] * d[:, 1] - pred[:, 1] * d[:, 0]), (pred * d).sum(1))
        )
        keep = np.linalg.norm(d, axis=1) >= 1
        print(
            "WFJ",
            name,
            "mean vector error",
            np.linalg.norm(d - pred, axis=1).mean(),
            "direction MAE observed >=1m/s",
            direction[keep].mean(),
            keep.sum(),
        )


if __name__ == "__main__":
    check(*(Path(v) for v in sys.argv[1:]))
