"""Compare pre-projection targets at held-out Swiss cells on fixed 2019 hours."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .corridor_transfer import SELECTION
from .corridor_patch import VARIANTS
from .corridor_grid import TREES
from .daily import sealed
from .dense_score import speed_metrics
from .holdout import MODEL
from .produce import digest
from .quarter_scores import episodes, paired
from .strong_ranking import select_hours
from .year_samples import available

REV = "f689a2cb2c75a4b851e8d8d5ec661ff0ea4f629f"
PAIRS = "730de0d38592935844b219de6f7ee5ff79d84e2dd4cfc946cbc9d1366714c8a2"


def verify(path, d, stamps):
    with np.load(path) as f:
        if (
            f["selection"] != SELECTION
            or f["model"] != MODEL
            or f["table"] != TREES
            or f["revision"] != REV
        ):
            raise ValueError("incorrect calibration, source or selection")
        np.testing.assert_array_equal(f["samples"], stamps)
        np.testing.assert_array_equal(f["variants"], VARIANTS)
        np.testing.assert_array_equal(f["ids"], d["ids"])
        n = len(stamps) * 24
        np.testing.assert_array_equal(f["ending_utc"], d["ending_utc"][:n])
        x = f["speed"]
        if x.shape != (n, 3, 2, 48) or not np.isfinite(x).all() or x.min() < 0:
            raise ValueError("invalid cell predictions")
        np.testing.assert_array_equal(x[:, 0, 0], d["gp"][:n])
        return x


def strong(obs, speed):
    """Retrospective within-site ranking, using the reported count for each site."""
    event = obs > 8
    keep = np.isfinite(obs)
    if not np.isfinite(speed[keep]).all() or np.any(speed[keep] < 0):
        raise ValueError("missing speed or negative forecast")
    selected = select_hours(np.where(keep, speed, -1.0), event.sum(0))
    return dict(
        observed_strong=obs[event].mean() if event.any() else np.nan,
        estimated_strong=speed[event].mean() if event.any() else np.nan,
        hindsight_hits=(selected & event).sum(),
    )


def run(h, pilot, trial=None):
    source = h / "series-6035650-4fca3cc/paired.npz"
    selection = h / "readback-6035650/selection.json"
    if digest(source) != PAIRS or digest(selection) != SELECTION:
        raise ValueError("modified 2019 reference")
    with np.load(source) as f:
        d = dict(f)
    stamps = [sample for _, sample, _ in available(selection)]
    first = verify(sealed(pilot, "transfer"), d, stamps[:1])
    if trial:
        x = verify(sealed(trial, "transfer"), d, stamps)
        np.testing.assert_array_equal(x[:24], first)
        windows = episodes(d["ending_utc"])
    else:
        x = first
        windows = [("pilot", slice(None))]
    y = d["obs"][: len(x)]
    fields = {k: d[k][: len(x)] for k in ("mlwind", "blend", "point_blend", "hybrid", "rea")}
    for j, name in enumerate(VARIANTS):
        fields["gp_" + name] = x[:, j, 0]
        fields["corrected_" + name] = x[:, j, 1]
        fields["blend_" + name] = 0.75 * x[:, j, 0] + 0.25 * fields["rea"]
    np.testing.assert_allclose(fields["blend_replicated"], fields["blend"], rtol=0, atol=2e-6)
    rows = []
    sites = []
    for name, v in fields.items():
        for group, sel in (
            ("all", True),
            ("high", d["tpi"] > 50),
            ("valley", d["tpi"] < -50),
            ("10m", d["ground_all"]),
        ):
            use = sel & np.isfinite(y).any(0)
            rows.append(
                dict(
                    group=group,
                    method=name,
                    **speed_metrics(y[:, use], v[:, use]),
                    **strong(y[:, use], v[:, use]),
                )
            )
        for k, station in enumerate(d["ids"]):
            if np.isfinite(y[:, k]).any():
                sites.append(
                    dict(
                        site=station,
                        tpi=d["tpi"][k],
                        method=name,
                        **speed_metrics(y[:, [k]], v[:, [k]]),
                        **strong(y[:, [k]], v[:, [k]]),
                    )
                )
    pd.DataFrame(rows).to_csv("scores.csv", index=False, mode="x")
    pd.DataFrame(sites).to_csv("sites.csv", index=False, mode="x")
    changes = []
    for a, b in [
        ("gp_all", "gp_replicated"),
        ("blend_all", "blend"),
        ("corrected_all", "corrected_replicated"),
        ("corrected_all", "corrected_vectors"),
        ("corrected_all", "gp_all"),
        ("corrected_all", "mlwind"),
        ("corrected_all", "blend"),
        ("corrected_all", "point_blend"),
        ("corrected_all", "hybrid"),
    ]:
        for period, ix in windows:
            result = paired(
                d["e"],
                d["n"],
                np.isfinite(y[ix]),
                abs(fields[a][ix] - y[ix]),
                abs(fields[b][ix] - y[ix]),
            )
            result["trial"] = result.pop("hybrid")
            changes.append(dict(period=period, method=a, control=b, **result))
    pd.DataFrame(changes).to_csv("changes.csv", index=False, mode="x")


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
