"""Project the identical interpolated GP without the directional correction."""

import os
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .boundary import GRID
from .conditional_grid import CASES, hours, replay
from .corridor_domain import adjacent, NAMES, repeated_hour
from .corridor_readback import JOBS, REV
from .daily import sealed
from .daily_product import indices, published
from .holdout import MODEL, SOURCE
from .produce import digest
from .replay import save
from .retain_holdout import HICAR

# Samples bind both the national target and the projected wind in audit 6036049.
SAMPLES = {
    "2020-02-11": "28b3ae4c86bfa22a58eeb63b07f27e1cff49a781345471144a4ef5473f0af6aa",
    "2020-07-15": "35c7d85511f6bb35bd45b803d94c3321694ac85dcb60cc38b52df1d64f5e62ba",
    "2023-01-01": "1a85ec12385cc76201e09756d47ae72516defb887acb125296b579a78ab2881a",
}


def plain_target(t, ix):
    if t["conditioning"] != "bounded_trial" or t["weather"] != "all":
        raise ValueError("expected bounded correction with full GP interpolation")
    return dict(
        conditioning="conditional_trial",
        weather="all",
        update="gp_only",
        table_sha=MODEL,
        **{k: t[k] for k in ("context", "domain_sha256", "support", "reference_posterior_sha256")},
        **{k: t[k][ix] for k in ("ending_utc", "context_count", "lag_fill", "speed_m_s")},
    )


def prepare(root, date, ix):
    day = date.date().isoformat()
    cycle, parent, _, control = CASES[day]
    block = root / f"hybrid/block-{parent}"
    base, meta, identity = published(block)
    prior = root / f"hybrid/check-{JOBS[day]}"
    src = sealed(prior, "sample")
    path = prior / "target.npz"
    geo = root / "sek2020_v1/grid.npz"
    post = sealed(root / f"data/cycle-{cycle}", "posterior")
    if (
        identity[:2] != (SOURCE, HICAR)
        or digest(base) != control
        or digest(geo) != GRID
        or digest(src) != SAMPLES[day]
        or not path.with_suffix(".npz.ready").is_file()
    ):
        raise ValueError("unexpected comparison inputs")
    with np.load(src) as s, np.load(path) as t, np.load(geo) as g, np.load(post) as p:
        if (
            s["revision"] != REV
            or s["control_sha"] != control
            or s["target_sha"] != digest(path)
            or t["reference_posterior_sha256"] != digest(post)
        ):
            raise ValueError("unverified GP field")
        ids = s["ids"]
        use = np.isin(g["sites"], ids)
        np.testing.assert_array_equal(g["sites"][use], ids)
        j, i = indices(p, dict(ids=ids, excluded=g["sites"], e=g["sx"][use], n=g["sy"][use]))
        target = plain_target(t, ix)
        for key in ("ending_utc", "context_count", "lag_fill"):
            np.testing.assert_array_equal(target[key], p[key][ix])
        np.testing.assert_array_equal(target["context"], p["context"])
        np.testing.assert_array_equal(target["speed_m_s"][:, j, i], s["speed"][ix])
        np.testing.assert_array_equal(target["support"][j, i], 1)
        save(Path("target.npz"), **target, parent_sha=s["target_sha"])
        sample = dict(
            ids=ids,
            ending_utc=target["ending_utc"],
            speed=s["speed"][ix],
            control_sha=control,
            parent_sample=SAMPLES[day],
            update="gp_only",
        )
    return block, base, meta, identity, sample, j, i


def run(root, day, mode, pilot=None):
    ix = hours(mode)
    replay(root, day, mode, os.environ["COORDINATOR_COMMIT"], prepare_target=prepare)
    (wind,) = Path("result").glob("*.nc")
    if day == "2020-02-11" and mode == "day":
        if pilot is None:
            raise ValueError("missing storm pilot")
        short = root / f"hybrid/check-{int(pilot)}"
        (prior,) = (short / "result").glob("*.nc")
        with np.load(sealed(short, "sample")) as p:
            if (
                p["revision"] != os.environ["COORDINATOR_COMMIT"]
                or p["product_sha"] != digest(prior)
                or p["parent_sample"] != SAMPLES[day]
            ):
                raise ValueError("unverified pilot")
        repeated_hour(prior, wind)
    prior = root / f"hybrid/check-{JOBS[day]}"
    (other,) = (prior / "result").glob("*.nc")
    with np.load(prior / "sample.npz") as s:
        if digest(other) != s["product_sha"]:
            raise ValueError("wrong bounded trial")
    with np.load(root / "sek2020_v1/grid.npz") as g, nc.Dataset(wind) as a, nc.Dataset(other) as b:
        keep = g["swiss"]
        edges, vectors = [], []
        for k in ("x", "y", "station_support"):
            np.testing.assert_array_equal(field(a[k]), field(b[k]))
        for k in ("time", "context_count", "lag_fill"):
            np.testing.assert_array_equal(field(a[k]), field(b[k])[ix])
        for z, h in enumerate(ix):
            x, y = [[field(f[k], int(t)) for k in NAMES] for f, t in ((a, z), (b, h))]
            if np.any(np.hypot(*x[1:]) > x[0] + 2e-5):
                raise ValueError("vector exceeds speed")
            edges.append(adjacent(keep, x[0], y[0]))
            vectors.append(adjacent(keep, np.stack(x[1:], -1), np.stack(y[1:], -1), vector=True))
    save(
        Path("spatial.npz"),
        sample=digest(Path("sample.npz")),
        edges=np.array(edges),
        vector=np.array(vectors),
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), *sys.argv[2:])
