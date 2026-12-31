"""Check national network contrasts against annual station masks and independent readbacks."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from . import corridor_window_score, corridor_national_score
from .conditional_grid_score import surface_controls
from .corridor_check import assess
from .daily import sealed
from .interval_transfer import evaluate
from .network_projection import CONTROLS, NAMES, STAGES, GROUPS, MASK
from .produce import digest
from .retain_holdout import HICAR

REV = "3a23a4dfc6b1b5a354081fbed296082b229c8f4a"
ANNUAL = {
    "2019": "a19508f4f798f62e59399a3edc1ce48ace08eb40b775d4584faebf9fd734e508",
    "2023": "d846d3c8319850e1e400189dc05088935f560bafb7df2f0a69033c1cb6dce9da",
}


def check(h, folder):
    rev, hicar, manifest, day, start, count = (folder / "sources").read_text().splitlines()
    driver = h / ("net-driver-" + rev[:7]) / "driver.sha256"
    if hicar != HICAR or rev != REV or digest(driver) != manifest:
        raise ValueError("unknown driver")
    with np.load(sealed(folder, "sample")) as f:
        sample = dict(f)
    ix = np.arange(int(start), int(start) + int(count))
    job, sha = CONTROLS[day]
    read = corridor_window_score.read if day.startswith("2019") else corridor_national_score.read
    date, hours, d, s, e, *_ = read(h, h / f"corridor-{job}")
    if (
        date != day
        or sample["revision"] != rev
        or sample["sample"] != sha
        or sample["mask"] != MASK
    ):
        raise ValueError("wrong trial")
    for a, b in [
        (hours, np.arange(24)),
        (sample["ids"], s["ids"]),
        (sample["hours"], ix),
        (sample["ending"], s["ending_utc"][ix]),
        (sample["names"], NAMES),
        (sample["stages"], STAGES),
        (sample["groups"], GROUPS),
        (sample["dated_flux"], s["residual"][ix]),
        (sample["dated_limits"], e["bounds"][:, ix].transpose(1, 0, 2)),
    ]:
        np.testing.assert_array_equal(a, b)
    for k, name in enumerate(("speed", "u", "v")):
        np.testing.assert_array_equal(sample["dated_winds"][..., k], s["trial_" + name][ix])
    for k, name in enumerate(("speed", "conditional")):
        np.testing.assert_array_equal(sample["dated_sites"][:, k], s[name][ix])
    year = day[:4]
    path = sealed(h / "net-transfer-6036343", year)
    if digest(path) != ANNUAL[year]:
        raise ValueError("wrong reporting network controls")
    with np.load(path) as q:
        np.testing.assert_array_equal(q["members"], sample["members"])
        np.testing.assert_array_equal(q["ids"], sample["ids"])
        idx = np.searchsorted(q["ending"], sample["ending"])
        np.testing.assert_array_equal(q["ending"][idx], sample["ending"])
        for k, name in enumerate(NAMES):
            np.testing.assert_array_equal(q[name + "_n"][idx], sample["counts"][k])
            wind = sample[name + "_winds"]
            lo, hi = sample[name + "_limits"].transpose(1, 0, 2)
            if (
                not np.isfinite(wind).all()
                or not np.isfinite(lo + hi).all()
                or np.any(lo > wind[..., 0])
                or np.any(hi < wind[..., 0])
            ):
                raise ValueError("invalid speed envelope")
            flux = sample[name + "_flux"]
            if not (np.isfinite(flux) & (flux >= 0) & (flux <= 1e-8)).all():
                raise ValueError("bad closure")
    sample.update({k: d[k][ix] for k in ("obs", "measured", "mlwind")})
    # Same 1 km wind direction as the original projected comparison.
    controls = surface_controls(d, s, hours)
    sample["blend"] = np.stack(controls["blend"], axis=-1)[ix]
    sample["rea"] = np.stack([d[k][ix] for k in ("rea", "rea_u", "rea_v")], axis=-1)
    sample["tpi"] = d["tpi"]
    return day, sample


def summarize(day, p):
    fields = {k: p[k + "_winds"] for k in NAMES}
    fields.update({k: p[k] for k in ("blend", "mlwind", "rea")})
    scores = assess(day, "national", p["obs"], p["measured"], p["tpi"], fields)
    grid = []
    sites = []
    limits = []
    for k in NAMES:
        lo, hi = p[k + "_limits"].transpose(1, 0, 2)
        for group, m in [("all", np.isfinite(p["obs"])), ("strong", p["obs"] > 8)]:
            if m.any():
                limits.append(
                    dict(day=day, method=k, group=group, **evaluate(p["obs"][m], lo[m], hi[m]))
                )
        if k == "dated":
            continue
        for group, row in zip(GROUPS, p[k + "_totals"].sum(0), strict=True):
            if (
                not np.isfinite(row).all()
                or len(row) != 11
                or (group == "full" and row[0] != 1372000 * len(lo))
            ):
                raise ValueError("wrong spatial statistics")
            if row[0]:
                grid.append(
                    dict(
                        day=day,
                        method=k,
                        group=group,
                        cells=row[0],
                        **dict(zip(STAGES, row[1:6] / row[0], strict=True)),
                        signed=row[6] / row[0],
                        vector=row[7] / row[0],
                        over1=row[8] / row[0],
                        lost=row[9],
                        gained=row[10],
                    )
                )
        for j, site in enumerate(p["ids"]):
            before = p[k + "_sites"][:, :, j] - p["dated_sites"][:, :, j]
            after = p[k + "_winds"][:, j, 0] - fields["dated"][:, j, 0]
            diffs = np.column_stack([before, after])
            sites.append(
                dict(
                    day=day,
                    method=k,
                    site=site,
                    **dict(zip(STAGES, abs(diffs).mean(0), strict=True)),
                    signed=after.mean(),
                    pre_signed=before[:, -1].mean(),
                    hours=len(after),
                )
            )
    return [pd.DataFrame(x) for x in (scores, grid, sites, limits)]


def run(h, folders):
    parts = [check(h, p) for p in folders]
    if len({d for d, _ in parts}) != len(parts):
        raise ValueError("duplicate dates")
    first = parts[0][1]
    for _, p in parts:
        for key in ("ids", "tpi", "members"):
            np.testing.assert_array_equal(p[key], first[key])
    for day, p in parts:
        print(
            day,
            len(p["ending"]),
            p["counts"].min(1),
            p["counts"].max(1),
            max(p[k + "_flux"].max() for k in NAMES),
        )
    tables = [summarize(*part) for part in parts]
    if len(parts) > 1:
        pooled = {
            k: np.concatenate([p[k] for _, p in parts])
            for k in first
            if k.endswith(("_sites", "_winds", "_limits", "_totals"))
            or k in ("obs", "measured", "blend", "mlwind", "rea")
        }
        tables.append(summarize("pooled", dict(pooled, ids=first["ids"], tpi=first["tpi"])))
    for k, items in zip(
        ("scores", "grid", "sites", "coverage"), zip(*tables, strict=True), strict=True
    ):
        pd.concat(items).to_csv(k + ".csv", index=False, mode="x")


if __name__ == "__main__":
    run(Path(sys.argv[1]), list(map(Path, sys.argv[2:])))
