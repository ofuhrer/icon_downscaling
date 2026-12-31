"""Recover the exact cell wind components from sealed directional pilot weather."""

from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import map_coordinates

from .daily import sealed
from .daily_product import indices
from .produce import digest
from .replay import save
from .retain_holdout import HICAR
from .season_read import source, publish_extract

LEVELS = ("10M_AV", "ml80", "ml71")


def sample(fields, j, i, n, shape=(265, 370)):
    if j.shape != i.shape or j.ndim != 1 or n < 0:
        raise ValueError("invalid coordinates")
    coords = (np.stack([j, i]) - 1.5) / 4
    out = []
    for level in LEVELS:
        components = []
        for name in ("U_", "V_"):
            raw = fields["NWP_" + name + level]
            grid = raw[:, n:].reshape(24, *shape)
            val = np.stack([map_coordinates(a, coords, order=1, cval=np.nan) for a in grid])
            if not np.isfinite(val).all():
                raise ValueError("outside available grid")
            components.append(val)
        out.append(np.stack(components, -1))
    return np.stack(out, axis=2)


def extract(root, reader):
    folder = root / "hybrid" / f"season-{reader}"
    _, hicar, _, day, job, station, counts = (folder / "sources").read_text().splitlines()
    if hicar != HICAR or int(job) <= 0:
        raise ValueError("unexpected archived run")
    pin = source(day, int(job))
    site = sealed(folder, day)
    weather = sealed(root / "data" / f"cycle-{job}", "cycle")
    with np.load(site) as s, np.load(weather) as a:
        if (
            (s["revision"], s["manifest"]) != pin
            or s["recipe"][0] != digest(weather)
            or s["recipe"][1] != station
            or s["recipe"][-1] != pin[0]
        ):
            raise ValueError("different station or wind inputs")
        np.testing.assert_array_equal(s["counts"], np.array(counts.split(","), int))
        ends = np.datetime64(day, "h") + np.arange(1, 25)
        np.testing.assert_array_equal(s["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"], ends)
        j, i = indices(
            dict(
                context=a["ids"],
                x=np.arange(2474125, 2844000, 250),
                y=np.arange(1059125, 1324000, 250),
            ),
            s,
        )
        n = len(a["ids"])
        for k in ("u", "v"):
            raw = a[f"NWP_{k.upper()}_10M_AV"]
            np.testing.assert_array_equal(raw[:, n + (j // 4) * 370 + i // 4], s[k])
        uv = sample(a, j, i, n)
        save(
            Path(day + ".npz"),
            uv=uv,
            ids=s["ids"],
            levels=LEVELS,
            ending=ends,
            site_sha=digest(site),
            weather=s["recipe"][0],
        )
        _, sha = publish_extract(Path.cwd(), day)
        print(day, job, reader, sha, flush=True)


if __name__ == "__main__":
    readers = list(map(int, sys.argv[2:]))
    if len(readers) != len(set(readers)) or not 1 <= len(readers) <= 57:
        raise ValueError("expected one pilot or a bounded archived sample")
    for reader in readers:
        extract(Path(sys.argv[1]), reader)
