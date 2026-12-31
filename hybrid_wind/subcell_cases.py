"""Score the fixed within-cell operator on previously archived storm and transfer dates."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .corridor_baseline import SAMPLES
from .corridor_check import assess
from .corridor_events import PREDICTIONS
from .corridor_national_score import read as national
from .corridor_patch import CHECKS
from .corridor_readback import JOBS
from .corridor_stream_score import observations
from .daily import sealed
from .produce import digest
from .retain_holdout import HICAR
from .season_budget import read
from .season_score import losses, pair_scores
from .subcell_pilot import PATCH, STORM
from .subcell_score import predictions

REV = "e8963a928004c560886ed849da82b2738c2043c7"
MANIFEST = "b0a18ef0d9f19b6efbd3025295bc67649ab450dd228486fb213bad2f855c7bf8"


def reference(root, day):
    if day in STORM:
        source = STORM[day][-1]
        sample = read(root / "corridor-6036246" / f"{day}.npz", source)
        d = observations(root, day)
        for k in ("ids", "e", "n", "ending_utc", "counts"):
            np.testing.assert_array_equal(sample[k], d[k])
        d["blend"] = 0.75 * sample["gp"] + 0.25 * sample["raw"]
        d.update(rea=sample["raw"], rea_u=sample["u"], rea_v=sample["v"])
        return d, sample["wind"].transpose(0, 2, 1), sample["targets"], source
    folder = root / f"corridor-{JOBS[day]}"
    if digest(sealed(folder, "sample")) != SAMPLES[day]:
        raise ValueError("wrong projected sample")
    date, ix, d, s, _ = national(root, folder)
    if date != day:
        raise ValueError("wrong national run")
    np.testing.assert_array_equal(ix, np.arange(24))
    wind = np.stack([s["trial_" + k] for k in ("speed", "u", "v")], axis=-1)
    return d, wind, np.stack([s["speed"], s["conditional"]], axis=1), CHECKS[day]


def check(d, patch, target, source, expected):
    rev, manifest = (
        (REV, MANIFEST)
        if source not in CHECKS.values()
        else (
            "fcfbe40b97414b691539a5134719f2bfc2c0f555",
            "380d825ff344c32a69c62c91e39f1fbd4786c38a1ccd225a19a26709672f5fff",
        )
    )
    if any(
        target[key] != value
        for key, value in dict(
            source=source, patch=PATCH, hicar=HICAR, revision=rev, manifest=manifest
        ).items()
    ):
        raise ValueError("wrong replay identity")
    for key in ("ids", "e", "n"):
        np.testing.assert_array_equal(patch[key], d[key])
    np.testing.assert_array_equal(target["ids"], d["ids"])
    np.testing.assert_array_equal(target["ending"], d["ending_utc"])
    if target["targets"].shape != (24, 2, 48, 25):
        raise ValueError("wrong fine grid")
    np.testing.assert_allclose(target["targets"][..., 12], expected, rtol=0, atol=2e-5)


def score(root, day, patch):
    d, wind, expected, source = reference(root, day)
    job, sha = RUNS[day]
    target = read(root / f"subcell-{job}/{day}.npz", sha)
    check(d, patch, target, source, expected)
    year = int(day[:4])
    kind = "development" if year == 2020 else "transfer"
    p = read(root / f"corridor-{kind}-8893511/predictions-{year}.npz", PREDICTIONS[year])
    ix = np.searchsorted(p["ending"], d["ending_utc"])
    for key in ("ids", "tpi"):
        np.testing.assert_array_equal(d[key], p[key])
    np.testing.assert_array_equal(p["ending"][ix], d["ending_utc"])
    np.testing.assert_array_equal(p["obs"][ix], d["obs"])
    fields, checks = predictions(wind, target["targets"], patch)
    if "hicar" in d:
        fields["hicar"] = np.stack([d[k] for k in ("hicar", "hicar_u", "hicar_v")], -1)
    points = {k: d[k] for k in ("mlwind", "point_blend", "blend")}
    points["directional_point"] = p["directional"][ix]
    rows = assess(day, "hourly", d["obs"], d["measured"], d["tpi"], {**fields, **points})
    fields["projected"] = fields.pop("directional")
    speed = {**{k: v[..., 0] for k, v in fields.items()}, **points}
    pairs = pair_scores(day, d, losses(d["obs"], d["measured"], speed, fields))
    return rows, pairs, [dict(day=day, **r) for r in checks]


def run(root):
    patch = read(root / "terrain-6036595/patch.npz", PATCH)
    frames = []
    for name, tables in zip(
        ("scores", "pairs", "checks"),
        zip(*(score(root, d, patch) for d in RUNS), strict=True),
        strict=True,
    ):
        df = pd.DataFrame([r for table in tables for r in table])
        df.to_csv(name + ".csv", index=False, mode="x")
        frames.append(df)
    print(
        frames[0]
        .query("group == 'all'")[["day", "method", "mae", "hits", "miss", "false", "vector_error"]]
        .round(4)
        .to_string(index=False)
    )


RUNS = {
    "2019-01-09": (6036599, "24da90b7358442713b6276ad025bee75bce53f0986f7dd30d7ef20383a48d3da"),
    "2019-01-10": (6036599, "19297013a41e15e4bd0fc88d73e73da9eae5509bc407530be7718317b6d70b01"),
    "2020-02-11": (6036601, "96e0d963e69ea2659a39039022289ddf955fdcc5b122694080c3ae87bfaadd48"),
    "2020-07-15": (6036601, "1e961ce82e604c8c220324043dd8b9d4684e893e6a7c5810fa40bd121dfdb79b"),
    "2023-01-01": (6036601, "f5468239c49ac9ed0eb9792f254d567e92b5cfd5a4b10cf6a2b57d1937b239e6"),
}

if __name__ == "__main__":
    run(Path(sys.argv[1]))
