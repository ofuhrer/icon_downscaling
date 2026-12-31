"""Read the consecutive directional pilots from storage without access to producer scratch."""

from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .corridor_maps import identity, STATIC, TREES
from .corridor_stream import EVIDENCE
from .corridor_window_audit import midnight
from .envelope_archive import audit
from .holdout import MODEL, SOURCE
from .joint import calibration
from .produce import digest
from .retain_holdout import HICAR
from .season_sample import PILOTS

# SHA-256 of the 24 ordered hexadecimal packed-pair hashes in the audited evidence.
PACKED = {
    "2019-01-08": "26fa01c523cd31a397a1ec7d23bf8e48890cad1da3f4d7d40032a5a559410e5e",
    "2019-01-09": "be2dad00a66b3c818c306afdb0d2d2c43f65ebfa907a9b19db94aa99391927b1",
}


def receipt(folder, day, revision, manifest):
    if day not in EVIDENCE and day not in PILOTS:
        raise ValueError("unplanned daily pair")
    when = datetime.fromisoformat(day)
    pair = folder / "pair.json"
    if digest(pair) != pair.with_suffix(".json.ready").read_text().strip():
        raise ValueError("unverified daily pair")
    record = json.loads(pair.read_text())
    src = record["recipe"][:10]
    if (
        record["day"] != when.isoformat()
        or record["coordinator"] != revision
        or record["hicar"] != HICAR
        or record["preparation"] != SOURCE
        or record["manifest"] != manifest
        or record["reference"] != EVIDENCE.get(day)
        or src[2:4] != [MODEL, STATIC]
        or src[8:] != list(calibration(when))
        or record["recipe"] != identity(src, revision, compact=True)
        or record["recipe"][-2] != TREES
    ):
        raise ValueError("wrong candidate receipt")
    wind = folder / when.strftime("%Y%m%dT00-24h.nc")
    limits = folder / "limits.nc"
    for path, k in [(wind, "wind"), (limits, "limits")]:
        rec = json.loads(path.with_suffix(".json").read_text())
        if (
            rec != dict(record, sha256=record[k], filename=path.name)
            or path.with_suffix(".nc.ready").read_text().strip() != record[k]
        ):
            raise ValueError("disconnected wind or limits")
    return record, wind, limits


def check(folder, day, revision, manifest, *, capture=None, device=False):
    record, wind, limits = receipt(folder, day, revision, manifest)
    meta, ident = inspect(wind)
    if ident[:2] != (revision, HICAR) or len(meta["inputs"]) != 30:
        raise ValueError("incompatible wind source")
    with nc.Dataset(wind) as w:
        if (
            w.stream_driver != revision
            or w.stream_manifest != manifest
            or w.stream_mode != ("gpu-balance" if device else "cpu")
            or getattr(w, "station_device", None) != ("cuda" if device else None)
            or (device and record["max_residual"] > 1e-9)
            or w.stream_schedule != "pipeline"
            or int(w.stream_cpus) != 8
            or float(field(w["max_flux_error"]).max()) != record["max_residual"]
        ):
            raise ValueError("unexpected replay configuration")
        for i in range(24):
            speed, u, v = (field(w[name], i) for name in ("speed", "u", "v"))
            if np.any(speed < 0) or np.any(np.hypot(u, v) > speed + 2e-5):
                raise ValueError("invalid projected vector")
    sig = dict(wind=record["wind"], target=meta["inputs"][26], recipe=record["recipe"])
    proof = audit(limits, wind, sig, capture=capture)
    expected = PACKED[day] if day in PACKED else record["packed"]
    if hashlib.sha256("".join(proof["hashes"]).encode()).hexdigest() != expected:
        raise ValueError("different full-grid packed limits")
    print(day, record["wind"], record["limits"], flush=True)
    print(
        "wind bytes, limit bytes, max residual",
        wind.stat().st_size,
        limits.stat().st_size,
        record["max_residual"],
        flush=True,
    )
    return (meta, ident), record["edges"]


def run(first, second, revision, manifest):
    left = check(first, "2019-01-08", revision, manifest)
    right = check(second, "2019-01-09", revision, manifest)
    midnight(left, right, datetime(2019, 1, 9))
    print(
        "verified 48 hours, both halves of every interval, common midnight endpoint and shifted predictors"
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
