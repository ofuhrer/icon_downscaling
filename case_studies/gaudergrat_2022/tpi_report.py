"""Paired, fixed-support station, valley and observed-direction lidar comparison."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.ndimage import maximum_filter

import beam
import event_skill
import height_effect
import valley_report as valley
import verify

NAMES = ("TPI_on", "TPI_off")


def compare_ridge(cores, gates, episodes, reference):
    # Join the same gates before any selection or reduction.
    model = None
    for name, core in cores.items():
        projected = beam.project(core, gates)
        fields = ["asl_linear", "asl_nearest", "agl_linear"]
        renamed = projected.rename(columns={k: name + "_" + k for k in fields})
        if model is None:
            model = renamed
        else:
            pd.testing.assert_frame_equal(
                model[["event", "mode", "gate", "shift", "obs"]],
                renamed[["event", "mode", "gate", "shift", "obs"]],
            )
            for k in fields:
                model[name + "_" + k] = renamed[name + "_" + k]
    profiles = verify.match(model, NAMES, episodes)
    events, scores = verify.evaluate(profiles, NAMES)

    def main_scans(f):
        return f.loc[(f["mode"] == "RHE") & (f["shift"] == 0) & (f.test == "primary")].copy()

    primary = main_scans(events)
    old = main_scans(reference)
    for source, target in [("obs", "obs"), ("H200", "TPI_on")]:
        a = old[old.run == source].set_index("event").sort_index()
        b = primary[primary.run == target].set_index("event").sort_index()
        assert a.index.equals(b.index) and len(b) == 17
        for k in ["approach", "crest", "lee", "rise", "deficit", "mae"]:
            np.testing.assert_allclose(a[k], b[k], atol=2e-5)
    heights = pd.concat(
        [height_effect.profile(d, gates, profiles, name) for name, d in cores.items()]
    )
    summary = height_effect.summarize(heights)
    rows = []
    for flow, group in primary.groupby("flow"):
        obs = group[group.run == "obs"].set_index("event")
        for name, r in group.groupby("run"):
            f = r.set_index("event")
            assert f.index.equals(obs.index)
            drop = f.deficit - obs.deficit
            rows.append(
                dict(
                    flow=flow,
                    run=name,
                    n=len(f),
                    hours=pd.to_datetime(f.index).ceil("h").nunique(),
                    approach=f.approach.mean(),
                    crest=f.crest.mean(),
                    lee=f.lee.mean(),
                    acceleration=f.rise.mean(),
                    drop=f.deficit.mean(),
                    drop_mae=abs(drop).mean(),
                    profile_mae=f.mae.mean(),
                    positive_drops=(f.deficit > 0).sum(),
                    crest_sign_matches=(np.sign(f.crest) == np.sign(obs.crest)).sum(),
                    candidate_reversals=f.reversal.sum(),
                    hits=(obs.reversal & f.reversal).sum(),
                )
            )
    return {
        "Lidar-summary": pd.DataFrame(rows),
        "Lidar-crossings": primary,
        "Profiles": main_scans(profiles),
        "Heights": summary,
        "Sensitivity": event_skill.summarize(events, NAMES[0]),
        "Scan-scores": scores,
    }


def compare_valley(d, surf, runs, context, crs):
    mask = valley.corridor(d)
    tpi = valley.relief(d["terrain"])
    adjacent = maximum_filter(tpi, footprint=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
    capped = mask & (adjacent < -100)
    assert capped.sum() == 490
    point = np.zeros_like(mask)
    point[valley.POINT] = True
    trace = valley.traces(d, surf, runs, {"corridor": mask, "point": point, "capped": capped})
    sites = valley.verify(d, surf, runs, context, crs)
    scores = valley.metrics(sites, ("rea10", *NAMES))
    # Baseline and no-TPI have identical forcing. Confirm closure against original control.
    base, alt = [runs[k] for k in NAMES]
    np.testing.assert_array_equal(base["uv"][:, 0], alt["uv"][:, 0])
    for k, v in runs.items():
        assert str(v["mode"]) == k.lower().replace("_", "-")
        np.testing.assert_array_equal(v["uv"][:, 1], v["uv"][:, 2])
        assert v["surface"].shape == (493, 2, 161, 161)
        print(k, len(v["residual"]), v["residual"].max(), valley.speed(v["surface"]).max())
    with np.load("run-6011554.npz") as archive:
        for key in ("uv", "surface", "model"):
            error = np.abs(archive[key] - base[key]).max()
            print("Prior control max difference", key, error)
            assert error < 2e-5
    # Isolate the component along the terrain-defined valley on each cell.
    fields = [
        "rea10",
        "TPI_on_final",
        "TPI_off_final",
        "rea10_along",
        "TPI_on_along",
        "TPI_off_along",
        "rea10_cross_abs",
        "TPI_on_cross_abs",
        "TPI_off_cross_abs",
    ]
    means = []
    for area, f in trace.groupby("region"):
        daylight = ((f.hour - 1) % 24).between(9, 16)
        for title, sel in [
            ("all", f.hour > 0),
            ("daytime", daylight),
            ("other", ~daylight),
            ("2 May 14-15", f.hour == 15),
        ]:
            means.append(
                dict(region=area, window=title, hours=sel.sum(), **f.loc[sel, fields].mean())
            )
    return {
        "Valley-summary": pd.DataFrame(means),
        "Valley-stages": trace,
        "Station-hours": sites,
        "Station-scores": scores,
    }


def main(dest, study, folder, on, off):
    runs = {}
    cores = {}
    for name, id in zip(NAMES, [on, off]):
        with np.load(folder / f"run-{id}.npz") as r:
            runs[name] = dict(r)
        with np.load(folder / f"core-{id}.npz") as c:
            cores[name] = dict(c)
        core = cores[name]
        assert core["dx"] == 200 and core["extent"] == 32
        assert str(core["model"]) == "e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d"
        assert str(core["run"]).endswith("run-" + str(id))
        np.testing.assert_array_equal(core["time"], np.arange(493) * 300)
        for i, k in enumerate(["u10", "v10"]):
            np.testing.assert_array_equal(core[k], runs[name]["surface"][:, i, 60:101, 60:101])
    for key in ["axis", "axis8", "surface", "surface8", "z", "crs", "station"]:
        np.testing.assert_array_equal(cores[NAMES[0]][key], cores[NAMES[1]][key])
    tables = compare_valley(
        dict(np.load("native.npz")),
        np.load("surface.npz")["uv"],
        runs,
        "../snapshots/context.npz",
        str(cores[NAMES[0]]["crs"]),
    )
    tables.update(
        compare_ridge(
            cores,
            pd.read_csv("../gates.csv.gz"),
            pd.read_csv(study / "episodes.csv"),
            pd.read_csv(study / "matched/events.csv"),
        )
    )
    dest.mkdir(exist_ok=True)
    for name, table in tables.items():
        table.to_csv(dest / (name + ".csv"), index=False, float_format="%.6f")
    print(tables["Lidar-summary"].round(4).to_string(index=False))


if __name__ == "__main__":
    main(*(Path(p) for p in sys.argv[1:4]), *sys.argv[4:])
