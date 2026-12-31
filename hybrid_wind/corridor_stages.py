"""Trace the streamed directional update at withheld cells using the original endpoints."""

from datetime import datetime
from pathlib import Path
import sys

import numpy as np

from .audit import inspect
from .block import DirectDomain
from .corridor_stream_audit import receipt
from .corridor_stream_sites import NEW, PAIR
from .daily import sealed
from .daily_product import indices
from .produce import bounded_target, digest, period, START, HOUR
from .replay import save
from .stages import columns, increment

CASES = {
    "2019-01-09": (
        6036230,
        PAIR,
        "93cdca9386f4192105aef3c819201a0f1e94de965e0f5c4a1ce6a8fd2e9f89bb",
    ),
    "2019-01-10": (
        6036239,
        NEW,
        "8feb8ccc2500860f241f2826ff8e578b26a9dc0a483df141ba65ad1a9b608590",
    ),
}


def trace(pair, targets, mix, agl, hourly, scale):
    """Keep the model's endpoint quadrature, calm damping and vertical decay."""
    base = np.hypot(pair[:, 0], pair[:, 1]).mean(0)
    target = bounded_target(base, *targets)
    initial = hourly(pair)
    # The solver applies the target before undoing the smoothed grid rotation.
    np.testing.assert_allclose(initial[:, 0] * scale, base, atol=1e-9, rtol=0)
    adjusted = hourly(increment(pair, target, mix, agl))
    return initial, target, adjusted


def run(root, archive, day):
    job, pin, expected = CASES[day]
    reconstruct(root, archive, day, job, pin, sealed(root / "hybrid/check-6036246", day), expected)


def reconstruct(root, archive, day, job, pin, src, expected):
    dates = period(datetime.fromisoformat(day), 24)
    if digest(src) != expected:
        raise ValueError("unexpected site extract")
    with np.load(src) as a:
        sites = dict(a)
    rec, path, _ = receipt(archive / f"job-{job}", day, *pin)
    meta, _ = inspect(path)
    folder = root / f"hybrid/block-{job}"
    dom = DirectDomain(folder / "domain.nc")
    files = [folder / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates]
    inputs = [
        dom.digest,
        *map(digest, files),
        digest(folder / "target.npz"),
        *(dom.provenance[k] for k in ("weights", "donors", "hhl")),
    ]
    if (
        meta["inputs"] != inputs
        or meta["kind"] != "bounded_trial"
        or meta["first_hour"] != 1 + (dates[0] - START) // HOUR
        or meta["hours"] != 24
        or sites["product_sha"] != rec["wind"]
        or sites["limits_sha"] != rec["limits"]
    ):
        raise ValueError("mismatched directional analysis inputs")
    np.testing.assert_array_equal(sites["ending_utc"], np.array(dates[1:], dtype="datetime64[h]"))
    with np.load(folder / "target.npz") as t:
        j, i = indices(dict(context=t["context"], x=dom.x, y=dom.y), sites)
        np.testing.assert_array_equal(t["ending_utc"], sites["ending_utc"])
        for k, name in enumerate(("speed_m_s", "conditional")):
            np.testing.assert_array_equal(t[name][:, j, i], sites["targets"][:, k])
    if not (dom.support[j, i] == 1).all():
        raise ValueError("sites outside full support")
    read, hourly = columns(dom, j, i)
    mix, agl = dom.mesh.mix[j, i], dom.mesh.agl[:2, j, i]
    scale = np.hypot(*(a[j, i] for a in dom.rotation))
    uv = []
    for h, (file, date) in enumerate(zip(files, dates, strict=True)):
        wind = read(file, date)
        if h < 2:
            full = dom.load(file, date)
            reference = np.stack([a[j, i] for a in dom.mesh.at10(full)])
            del full
            np.testing.assert_allclose(wind, reference, atol=1e-9, rtol=0)
            print(date, "max remap difference", abs(wind - reference).max(), flush=True)
        uv.append(wind)
    uv = np.stack(uv)
    initial, target, adjusted = map(
        np.stack,
        zip(
            *(trace(uv[h : h + 2], sites["targets"][h], mix, agl, hourly, scale) for h in range(24))
        ),
    )
    if not np.isfinite(initial + adjusted + target[..., None]).all():
        raise ValueError("nonfinite stage")
    save(
        Path(day + ".npz"),
        site_sha=expected,
        ids=sites["ids"],
        ending_utc=sites["ending_utc"],
        scale=scale,
        initial=initial,
        target=target,
        adjusted=adjusted,
        uv=uv,
        mix=mix,
        agl=agl,
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
