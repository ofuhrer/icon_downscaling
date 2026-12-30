"""Compare portable national inference against the original GP with the same finite reports."""

from pathlib import Path
import sys
import numpy as np

from .hindcast import matrices, infer
from .produce import digest


def check(root, folder):
    import yaml

    cfg = yaml.safe_load((root / "sek2020/prod/model_config.yaml").read_text())
    src = root / "hybrid"
    package = src / "history-62dbb3a/stations.npz"
    path = folder / "posterior.npz"
    if (folder / "posterior.sha256").read_text().split()[0] != digest(path):
        raise ValueError("posterior transfer")
    g = np.load(src / "withhold-166ea2d-986/grid.npz")
    c = np.load(root / "sek2020/annual-context.npz")
    prev = np.load(src / "hind-7a9969e/swiss.npz")
    early = src / "nation-537dc40"
    raw = np.load(early / "20050101.npz")
    sx = np.load(early / "20050101-sx.npz")
    station = np.load(package)
    result = np.load(path)
    if result["inputs"][1] != digest(package) or result["inputs"][2] != digest(
        src / "portable-be2fa5e/frozen.npz"
    ):
        raise ValueError("station or model digest")
    for k in ("x", "y"):
        np.testing.assert_array_equal(result[k], g[k])
    np.testing.assert_array_equal(result["ending_utc"], prev["ending_utc"])
    np.testing.assert_array_equal(result["context"], station["ids"])
    np.testing.assert_array_equal(raw["ids"], prev["context"])
    ix = [list(c["context"]).index(k) for k in raw["ids"]]
    jx = [list(station["ids"]).index(k) for k in raw["ids"]]
    for h in range(2):
        y = station["y"][h, jx]
        use = np.isfinite(y)
        if (
            use.sum() != result["context_count"][h]
            or use.sum() != np.isfinite(station["y"][h]).sum()
        ):
            raise ValueError("different station network")
        sites, grid = matrices(cfg["features"]["all"], c, g, ix, raw, sx, h + 1)
        target = infer(root / "sek2020/prod", cfg, (sites[:, use], grid), y[use])
        err = abs(target - result["speed"][h])
        sensitivity = abs(target - prev["speed_m_s"][h])
        print(
            "hour",
            h + 1,
            "reporting",
            use.sum(),
            "implementation mean max",
            err.mean(),
            err.max(),
            "network policy mean max",
            sensitivity.mean(),
            sensitivity.max(),
            flush=True,
        )
        if err.max() > 0.001:
            raise ValueError("posterior mismatch")


if __name__ == "__main__":
    check(Path(sys.argv[1]), Path(sys.argv[2]))
