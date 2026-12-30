"""Trace held-out station columns through the frozen 10 m speed update and projection."""

from dataclasses import replace
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from preprocessing.hicarprep.rotation import earth_to_grid_wind, grid_to_earth_wind
from .analysis import field
from .block import DirectDomain
from .daily import sealed
from .daily_product import published
from .direct import interpolate
from .holdout import SOURCE
from .neighbourhood import COORDS
from .operational import locate
from .produce import START, HOUR, digest
from .replay import save
from .retain_holdout import HICAR


def increment(pair, target, mix, agl):
    """Pre-projection 10 m velocities from the original two-level observation operator."""
    speed = np.hypot(*np.moveaxis(pair, 1, 0))
    mean = speed.mean(0)
    adjusted = target * speed / np.maximum(mean, 1e-6)
    scale = 0.75 * (adjusted - speed) / np.hypot(speed, 0.5)
    taper = np.exp(-np.maximum(agl[:2] - 10, 0) / 100)
    at10 = taper[0] + mix * (taper[1] - taper[0])
    return pair * (1 + scale * at10)[:, None]


def average(pair, sine, cosine):
    # Rotate each endpoint separately. The leading index denotes time.
    u, v = np.stack([grid_to_earth_wind(*endpoint, sine, cosine) for endpoint in pair], axis=1)
    return np.stack([np.hypot(u, v).mean(0), u.mean(0), v.mean(0)], axis=-1)


def columns(dom, j, i):
    rows = np.ravel_multi_index((j, i), dom.op.target_shape)
    op = replace(
        dom.op,
        donor_index=dom.op.donor_index[rows],
        weight=dom.op.weight[rows],
        target_shape=(len(rows),),
    )
    z = dom.geom[:, j, i]
    targets = np.concatenate([dom.hhl[:1, j, i], dom.hfl[:2, j, i]])
    mix = dom.mesh.mix[j, i]
    sine, cosine = (v[j, i] for v in dom.rotation)

    def read(path, time):
        with np.load(path) as a:
            if str(a["valid"]) != time.isoformat() or any(
                str(a[k]) != v for k, v in dom.provenance.items()
            ):
                raise ValueError("wrong endpoint")
            earth = []
            for k in ["U", "V"]:
                v = interpolate(
                    z, op.apply(a[k], monotone=True, backend=dom.backend), targets, True
                )
                earth.append(v[0] + mix * (v[1] - v[0]))
        # Rotation is linear and is identical on both levels.
        return np.array(earth_to_grid_wind(*earth, sine, cosine))

    def hourly(pair):
        return average(pair, sine, cosine)

    return read, hourly


def run(root, dest, jobs, trial):
    sample = sealed(dest / "holdout_27e992e/2019/01/20190101T00", "sample")
    if digest(sample) != COORDS or len(set(jobs)) != len(jobs) or not 1 <= len(jobs) <= 10:
        raise ValueError("incorrect stations or blocks")
    if trial and jobs != [6033543]:
        raise ValueError("development check requires storm day")
    with np.load(sample) as a:
        ids, e, n = a["ids"], a["e"], a["n"]
    records = []
    stamps = []
    hashes = []
    for num, job in enumerate(jobs):
        folder = root / "hybrid" / f"block-{job}"
        path, m, identity = published(folder)
        if m["hours"] != 24 or identity[:2] != (SOURCE, HICAR):
            raise ValueError("unexpected product")
        if num == 0:
            dom = DirectDomain(folder / "domain.nc")
            i, _ = locate(dom.x, e)
            j, _ = locate(dom.y, n)
            if not (dom.support[j, i] == 1).all():
                raise ValueError("partial support")
            read, hourly = columns(dom, j, i)
        if m["inputs"][0] != dom.digest or m["inputs"][-3:] != [
            dom.provenance[k] for k in ("weights", "donors", "hhl")
        ]:
            raise ValueError("wrong grid")
        first = START + (m["first_hour"] - 1) * HOUR
        hours = [1] if trial else list(range(24))
        target = folder / "target.npz"
        if digest(target) != m["inputs"][26]:
            raise ValueError("wrong GP target")
        with np.load(target) as t:
            if t["policy"] != "observed" or set(ids) & set(t["context"]):
                raise ValueError("station overlap")
            np.testing.assert_array_equal(
                t["ending_utc"], np.datetime64(first, "h") + np.arange(1, 25)
            )
            gp = t["speed_m_s"][:, j, i]
        prev = None
        with nc.Dataset(path) as f:
            for h in range(hours[0], hours[-1] + 2):
                time = first + h * HOUR
                p = folder / time.strftime("%Y%m%dT%H%M%S.npz")
                if digest(p) != m["inputs"][h + 1]:
                    raise ValueError("input changed")
                current = read(p, time)
                if trial:
                    wind = dom.load(p, time)
                    reference = np.stack([v[j, i] for v in dom.mesh.at10(wind)])
                    print("full remap difference", time, abs(current - reference).max(), flush=True)
                    np.testing.assert_allclose(current, reference, rtol=0, atol=1e-9)
                if prev is not None:
                    pair = np.stack([prev, current])
                    updated = increment(pair, gp[h - 1], dom.mesh.mix[j, i], dom.mesh.agl[:2, j, i])
                    final = np.stack(
                        [field(f[k], h - 1)[j, i] for k in ("speed", "u", "v")], axis=-1
                    )
                    records.append((gp[h - 1], hourly(pair), hourly(updated), final))
                    stamps.append(time)
                prev = current
        print("trace", job, first, len(hours), flush=True)
        hashes.append(path.with_suffix(".nc.ready").read_text().strip())
    gp, initial, adjusted, projected = map(np.stack, zip(*records))
    save(
        Path("sample.npz"),
        ids=ids,
        e=e,
        n=n,
        ending_utc=np.array(stamps, dtype="datetime64[h]"),
        gp=gp,
        initial=initial,
        adjusted=adjusted,
        projected=projected,
        products=np.array(hashes),
    )


if __name__ == "__main__":
    if sys.argv[3] not in ("trial", "days"):
        raise ValueError("expected trial or days")
    run(Path(sys.argv[1]), Path(sys.argv[2]), list(map(int, sys.argv[4:])), sys.argv[3] == "trial")
