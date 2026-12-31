"""Isolated replay of a bounded speed update on the three verified national controls."""

from datetime import datetime
from pathlib import Path
import os
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import audit, inspect
from .conditional_domain import REV
from .conditional_grid import CASES, hours
from .daily import sealed
from .daily_product import published, indices
from .holdout import SOURCE
from .produce import FIELDS, HOUR, digest, run
from .replay import save
from .retain_holdout import HICAR
from .boundary import GRID

REFERENCE = {
    "2020-02-11": (6034841, "9229c8e0fd162f4eefcd00b196afe1aa8cf7426f19cd801885edc07243b583b7"),
    "2020-07-15": (6034842, "50513095a5f36330e60838937afe4683c6d012081924778be83ee1fda6ec0163"),
    "2023-01-01": (6034849, "59037298f0763eae3dcddc6fdddc08957cc7137932252beb793bcbb0e99e9cf1"),
}


def prepare(root, day, ix):
    cycle, job, _, control_sha = CASES[day]
    prior, sha = REFERENCE[day]
    block = root / "hybrid" / f"block-{job}"
    trial = root / "hybrid" / f"conditional-{prior}"
    sample = sealed(trial, "sample")
    base, m, identity = published(block)
    geo = root / "sek2020_v1/grid.npz"
    post = sealed(root / "data" / f"cycle-{cycle}", "posterior")
    a, b = (x / "target.npz" for x in (block, trial))
    if (
        identity[:2] != (SOURCE, HICAR)
        or digest(base) != control_sha
        or digest(sample) != sha
        or digest(a) != m["inputs"][26]
        or digest(geo) != GRID
        or not all(t.with_suffix(".npz.ready").is_file() for t in (a, b))
    ):
        raise ValueError("unexpected trial source")
    with (
        np.load(a) as old,
        np.load(b) as new,
        np.load(sample) as s,
        np.load(geo) as g,
        np.load(post) as p,
    ):
        if (
            s["revision"] != REV
            or s["target_sha"] != digest(b)
            or s["control_sha"] != control_sha
            or old["posterior_sha256"] != digest(post)
        ):
            raise ValueError("wrong comparison")
        for k in (
            "ending_utc",
            "domain_sha256",
            "context",
            "context_count",
            "lag_fill",
            "support",
            "posterior_sha256",
        ):
            np.testing.assert_array_equal(old[k], new[k])
        ids = s["ids"]
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        j, i = indices(p, dict(ids=ids, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use]))
        gp = old["speed_m_s"][ix]
        center = new["speed_m_s"][ix]
        np.testing.assert_array_equal(s["ending_utc"], old["ending_utc"])
        np.testing.assert_array_equal(s["speed"][ix], gp[:, j, i])
        np.testing.assert_array_equal(s["conditional"][ix], center[:, j, i])
        np.testing.assert_array_equal(old["support"][j, i], 1)
        save(
            Path("target.npz"),
            conditioning="bounded_trial",
            speed_m_s=gp,
            conditional=center,
            **{k: old[k] for k in ("domain_sha256", "context", "support", "posterior_sha256")},
            **{k: old[k][ix] for k in ("ending_utc", "context_count", "lag_fill")},
            table_sha=s["table_sha"],
            source_sha=sha,
        )
        data = dict(ids=ids, ending_utc=s["ending_utc"][ix], source_sha=sha)
    return block, base, m, identity, data, j, i


def replay(root, day, mode):
    ix = hours(mode)
    block, base, m, identity, data, j, i = prepare(root, day, ix)
    output = Path("result")
    rev = os.environ["COORDINATOR_COMMIT"]
    target = Path("target.npz")
    start = datetime.fromisoformat(day) + int(ix[0]) * HOUR
    for expected in ("published", "verified"):
        if run(block, output, start, len(ix), rev, HICAR, target, direct=True) != expected:
            raise ValueError("unexpected publication state")
    if not audit(output, start, start + len(ix) * HOUR)["complete"]:
        raise ValueError("incomplete audit")
    (marker,) = output.glob("*.nc.ready")
    path = marker.with_suffix("")
    meta, key = inspect(path)
    if (
        key != (rev, *identity[1:])
        or meta["kind"] != "bounded_trial"
        or meta["inputs"]
        != [
            m["inputs"][0],
            *m["inputs"][1 + int(ix[0]) : 3 + int(ix[-1])],
            digest(target),
            *m["inputs"][-3:],
        ]
    ):
        raise ValueError("changed calculation")
    with nc.Dataset(path) as f, nc.Dataset(base) as control:
        for k in ("time", "context_count", "lag_fill"):
            np.testing.assert_array_equal(field(f[k]), field(control[k])[ix])
        mask = field(f["station_support"]) == 1
        np.testing.assert_array_equal(
            field(f["station_support"]), field(control["station_support"])
        )
        if mask.sum() != 1372000:
            raise ValueError("invalid interior")
        for k in FIELDS:
            data[k] = np.stack([field(f[k], h)[j, i] for h in range(len(ix))])
        data["residual"] = field(f["max_flux_error"])
        data["summary"] = np.array(
            [
                summary(field(f["speed"], h), field(control["speed"], int(k)), mask)
                for h, k in enumerate(ix)
            ]
        )
    print(
        "closure, peak, mean change, absolute change, bytes",
        data["residual"].max(),
        data["summary"][:, 0].max(),
        data["summary"][:, 1:].mean(0),
        path.stat().st_size,
    )
    save(Path("sample.npz"), **data, revision=rev, product=digest(path), target=digest(target))


def summary(speed, old, mask):
    delta = speed[mask] - old[mask]
    return speed.max(), delta.mean(), abs(delta).mean()


if __name__ == "__main__":
    replay(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
