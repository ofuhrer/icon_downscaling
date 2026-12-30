"""Check overlapping pilot predictions or add a matched HICAR comparison."""

import argparse
from pathlib import Path
import numpy as np

from .boundary import GRID
from .daily import sealed
from .dense import hicar_segments
from .holdout_score import assemble, check_control, score
from .replay import save


def check_prefix(data, pilot):
    for k in (
        "ids",
        "smn",
        "ground",
        "ground_all",
        "tpi",
        "e",
        "n",
        "excluded",
        "station_sha",
        "model_sha",
        "plan_sha",
        "source",
    ):
        np.testing.assert_array_equal(data[k], pilot[k])
    if len(pilot["ending_utc"]) != 2 or len(data["ending_utc"]) != 24:
        raise ValueError("expected 2 hours and one day")
    for k in (
        "ending_utc",
        "point_count",
        "context_count",
        "obs",
        "measured",
        "station_rea",
        "rea",
        "rea_u",
        "rea_v",
        "gp",
        "hybrid",
        "hybrid_u",
        "hybrid_v",
        "blend",
    ):
        np.testing.assert_array_equal(data[k][:2], pilot[k])
    for k in ("mlwind", "point_blend", "lower", "upper", "mu", "sd", "loo_factor"):
        np.testing.assert_allclose(data[k][:2], pilot[k], rtol=0, atol=1e-5)
    print("verified first two hours at all target stations")


def attach(data, h):
    for k in ["ending_utc", "ids", "excluded", "e", "n"]:
        np.testing.assert_array_equal(data[k], h[k])
    start = data["ending_utc"][0] - np.timedelta64(1, "h")
    _, segment, spinup = hicar_segments(start.astype("datetime64[s]").item())
    np.testing.assert_array_equal(data["ending_utc"], start + np.arange(1, 25) * np.timedelta64(1, "h"))
    if (
        h["grid_sha"] != GRID
        or h["hicar_commit"] != "0294a983bcd7077d8f5ca605cce19d2755deed83"
        or bool(h["spinup"]) != spinup
        or len(set(h["archives"])) != 2
        or len(set(h["segments"])) != 2
    ):
        raise ValueError("HICAR provenance mismatch")
    for key in ("hicar", "hicar_u", "hicar_v"):
        if h[key].shape != data["obs"].shape or not np.isfinite(h[key]).all():
            raise ValueError("incomplete HICAR pairs")
    data.update(
        {
            k: h[k]
            for k in (
                "hicar",
                "hicar_u",
                "hicar_v",
                "spinup",
                "archives",
                "segments",
                "hicar_commit",
            )
        }
    )
    if spinup:
        print("HICAR spin-up hours since initialization", segment * 12, (segment + 2) * 12)
    else:
        print("HICAR scored day", start)


def run():
    parser = argparse.ArgumentParser()
    for name in ("root", "plan", "folder", "vectors"):
        parser.add_argument(name, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prefix", type=Path)
    group.add_argument("--hicar", type=Path)
    parser.add_argument("--control", type=Path)
    args = parser.parse_args()
    data = assemble(args.root, args.plan, args.folder, args.vectors)
    if args.prefix:
        with np.load(args.prefix / "paired.npz") as pilot:
            check_prefix(data, pilot)
    if args.hicar:
        with np.load(sealed(args.hicar, "sample")) as h:
            attach(data, h)
    if args.control:
        check_control(data, args.control)
        with np.load(args.control / "paired.npz") as ref:
            for name in ("hicar", "hicar_u", "hicar_v"):
                np.testing.assert_array_equal(data[name], ref[name])
    save(Path("paired.npz"), **data)
    score(data)


if __name__ == "__main__":
    run()
