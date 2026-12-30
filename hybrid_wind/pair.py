"""Pair the two physical treatments on an identical independent GP map."""

from datetime import datetime
from pathlib import Path
import sys
from time import monotonic

import numpy as np
from pyproj import Transformer

from .analysis import Domain
from .operational import locate
from .produce import digest, period
from .column import prepare, analyze
from .replay import save


def run(pilot, withheld):
    start = monotonic()
    dates = period(datetime(2020, 1, 14), 1)
    dom = Domain(pilot / "domain.nc")
    e, n = Transformer.from_crs(4326, 2056, always_xy=True).transform(dom.lon, dom.lat)
    with np.load(withheld) as m:
        assert m["hour"] == 313 and len(m["excluded"]) == 83 and len(m["context"]) == 685
        assert not set(m["context"]) & set(m["excluded"])
        i, dx = locate(m["x"], e)
        j, dy = locate(m["y"], n)
        target = m["speed"][j, i]
        taper = np.clip(np.minimum(dx, dy) / 5000, 0, 1)
        data = dict(
            excluded=m["excluded"],
            ml=target,
            support=taper.astype("f4"),
            e=e.astype(float),
            n=n.astype(float),
            hour=313,
            static_sha256=dom.digest,
            target_sha256=digest(withheld),
        )
    files = [pilot / t.strftime("%Y%m%dT%H%M%S.nc") for t in dates]
    if not all(p.with_suffix(".nc.ready").is_file() for p in files):
        raise ValueError("unpublished pilot input")
    left, right = [dom.load(p, t) for p, t in zip(files, dates)]

    def mix(base):
        return base + taper * (target - base)

    surface = sum(np.hypot(*dom.mesh.at10(w)) for w in (left, right)) * 0.5
    print("load", monotonic() - start)
    start = monotonic()
    hybrid = dom.hour(left, right, mix(surface), 0.75, increments=True)
    print("hybrid", monotonic() - start)
    start = monotonic()
    a, b = prepare(dom.mesh, left), prepare(dom.mesh, right)
    print("unconditioned projections", monotonic() - start)
    start = monotonic()
    mean = sum(np.hypot(*dom.mesh.at10(w.wind)) for w in (a, b)) * 0.5
    comp = analyze(dom, a, b, mix(mean))
    print("compensation", monotonic() - start)
    for name, values in [("hybrid", hybrid), ("comp", comp)]:
        if values["max_flux_error"] > 1.0e-8 or not all(
            np.isfinite(v).all() for v in values.values()
        ):
            raise ValueError("non-finite or unbalanced fields")
        if (values["speed"] + 1.0e-8 < np.hypot(values["u"], values["v"])).any():
            raise ValueError("scalar and vector speed mismatch")
        print(name, values["max_flux_error"], values["speed"].max())
        for key, v in values.items():
            data[name + "_" + key] = v.astype("f4") if np.ndim(v) > 0 else v
    save(Path("comparison.npz"), **data)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
