"""Compare the forcing and resulting HICAR field at identically sampled scans."""

import argparse
from pathlib import Path
import numpy as np
import pandas as pd

from beam import project
from verify import read_rays, match, evaluate


def run(a):
    with np.load(a.forcing) as f:
        d = dict(f)
    assert a.run == "H" + str(int(d["dx"]))
    label = "input" + str(int(d["dx"]))
    rays = project(d, pd.read_csv(a.gates))
    rays.to_csv(label + "-rays.csv.gz", index=False)
    raw, names = read_rays([a.run, label])
    profiles = match(raw, names, pd.read_csv(a.episodes))
    scans, scores = evaluate(profiles, names)
    a.out.mkdir(exist_ok=True, parents=True)
    for name, df in [("profiles", profiles), ("events", scans), ("scores", scores)]:
        df[df.test.isin(["primary", "nearest_time"])].to_csv(
            a.out / (name + ".csv"), index=False, float_format="%.6f"
        )
    print(scores[scores.test == "primary"].iloc[:, :11].to_string(index=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ["forcing", "gates", "episodes", "out"]:
        p.add_argument(name, type=Path)
    p.add_argument("run")
    run(p.parse_args())
