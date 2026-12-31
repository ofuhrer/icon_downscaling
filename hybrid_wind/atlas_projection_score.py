"""Reconcile HICAR atlas pressure trials with independent station readbacks."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .atlas_projection import CASES, INDEX
from .daily import sealed
from .hicar_atlas import atlas, replay
from .produce import bounded_target, digest
from .retain_holdout import HICAR
from .season_score import point_series, read

REV = "4562e9b535fecfcba97578e418bc821ed16a603a"
MANIFEST = "ae012751d8202db66f81af45c674d9ee4527432f1bb2f510c1ed48eab6eb8ee2"


def run(h, folders):
    if len(folders) not in (1, 4):
        raise ValueError("expected first date or four seasons")
    point = point_series(h, 2023)
    e, n, factor, mask = atlas(h, point["ids"])
    if not mask.all():
        raise ValueError("unmatched atlas support")
    series = []
    totals = []
    root = h / "replica-results"
    for day, folder in zip(list(CASES)[: len(folders)], folders, strict=True):
        if (folder / "sources").read_text().splitlines() != [REV, HICAR, MANIFEST, day]:
            raise ValueError("wrong trial sources")
        d, _, models, *_ = read(h, root, day, point)
        src = sealed(root, day)
        with (
            np.load(sealed(folder, "sample")) as a,
            np.load(src) as f,
            np.load(sealed(root / "trace", day)) as t,
        ):
            if (
                digest(src) != a["site_sha"]
                or a["site_sha"] != CASES[day][2]
                or a["day"] != day
                or a["ending"] != d["ending_utc"][INDEX]
            ):
                raise ValueError("wrong control or hour")
            for x, y in (
                (a["ids"], d["ids"]),
                (e, d["e"]),
                (n, d["n"]),
                (a["reference_wind"], models["projected"][INDEX]),
            ):
                np.testing.assert_array_equal(x, y)
            np.testing.assert_allclose(a["factor"], factor, rtol=0, atol=1e-12)
            gp, c = np.moveaxis(f["targets"], 1, 0)
            updated = np.maximum(0, c + factor * f["raw"])
            target = bounded_target(t["initial"][..., 0] * t["scale"], gp, updated)
            trial = replay(t["uv"], t["mix"], t["agl"], t["scale"], target)
            for key, value in (("reference", t["adjusted"][..., 0]), ("atlas", trial)):
                np.testing.assert_allclose(a[key + "_adjusted"], value[INDEX], atol=1e-9, rtol=0)
                if not 0 <= a[key + "_flux"] <= 1e-9:
                    raise ValueError("failed mass closure")
            y = d["obs"][INDEX]
            measured = d["measured"][INDEX, :, 1:]
            vals = dict(day=day, site=d["ids"], obs=y)
            for key in ("reference", "atlas"):
                vals[key + "_adjusted"] = a[key + "_adjusted"]
                vals[key + "_projected"] = a[key + "_wind"][:, 0]
                vals[key + "_vector_error"] = np.linalg.norm(
                    a[key + "_wind"][:, 1:] - measured, axis=1
                )
            series.append(pd.DataFrame(vals))
            for group in ("covered", "edge", "outside"):
                cells, mean, maximum, vector, large = a[group]
                totals.append(
                    dict(
                        day=day,
                        group=group,
                        cells=int(cells),
                        pre=float(a["pre_mae"]) if group == "covered" else np.nan,
                        speed=mean,
                        maximum=maximum,
                        vector=vector,
                        over_one=int(large),
                        residual=float(a["atlas_flux"]),
                    )
                )
    data = pd.concat(series)
    data.to_csv("stations.csv", index=False, mode="x")
    table = pd.DataFrame(totals)
    table.to_csv("response.csv", index=False, mode="x")
    print(
        table.groupby("group")
        .agg(
            dict(
                cells="mean",
                pre="mean",
                speed="mean",
                maximum="max",
                vector="mean",
                over_one="sum",
                residual="max",
            )
        )
        .to_string()
    )
    print("paired speed, vector", data.obs.count(), data.atlas_vector_error.count())
    for k in ("reference", "atlas"):
        print(
            k,
            "report-weighted errors",
            *[abs(data[k + s] - data.obs).mean() for s in ("_adjusted", "_projected")],
            data[k + "_vector_error"].mean(),
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), list(map(Path, sys.argv[2:])))
