"""Check surface vectors at Weissfluhjoch using the same 18 ending hours."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from pyproj import Transformer
from case_studies.gaudergrat_2022.valley_report import observations
from hybrid_wind.analysis import Domain


def check(folder, archive, output):
    domain = Domain(folder / "domain.nc")
    with np.load(archive / "context.npz") as ctx:
        e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(domain.lon, domain.lat)
        (k,) = np.flatnonzero(ctx["ids"] == "WFJ")
        assert not ctx["train"][k]
        idx = np.hypot(e - ctx["x"][k], n - ctx["y"][k]).argmin()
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
    for name, pred in [("diagnostic", vals[:, 2:]), ("hybrid", vals[:, :2])]:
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
