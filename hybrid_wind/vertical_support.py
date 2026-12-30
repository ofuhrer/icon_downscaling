"""Release raw W only after excluding every outlier from the vertical interpolation."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys

import numpy as np

# Run as a script with the solver's PYTHONPATH to use its precise remapping.
from hybrid_wind.block import DirectDomain
from hybrid_wind.direct import interpolate
from hybrid_wind.produce import digest, period


def check(geom, target, raw, remap):
    if not np.isfinite(raw).all() or raw.shape[0] != geom.shape[0]:
        raise ValueError("invalid vertical wind")
    invalid = abs(raw) > 100
    levels = np.flatnonzero(invalid.any(1))
    if not len(levels):
        raise ValueError("not a quarantined field")
    if (
        levels[0] < 2
        or not np.isfinite(geom).all()
        or not np.isfinite(target).all()
        or (np.diff(geom, axis=0) <= 0).any()
        or (np.diff(target, axis=0) <= 0).any()
    ):
        raise ValueError("invalid geometry or low level outlier")
    # Require the entire preceding horizontal plane above the highest
    # target interface, including the three extra boundary layers.
    clearance = float(np.min(geom[levels[0] - 1] - target[-1]))
    if clearance <= 0:
        raise ValueError("outlier can enter the vertical interpolation stencil")

    def mapped(w):
        with np.errstate(over="raise", invalid="raise"):
            out = interpolate(geom, remap(w), target, False)
        if not np.isfinite(out).all():
            raise ValueError("nonfinite mapped W")
        return out

    original = mapped(raw)
    # interpolate() also clips to full-column extrema. Check this path
    # numerically using a counterfactual, never replacing any stored W.
    other = mapped(np.where(invalid, 0.0, raw))
    np.testing.assert_array_equal(original, other)
    return dict(
        count=int(invalid.sum()),
        peak=float(abs(raw).max()),
        clearance_m=clearance,
        levels=(len(raw) - levels).tolist(),
        interfaces=original.size,
    )


def release(folder, start, n, prep, solver):
    dates = period(start, n)
    dom = None
    checked = []
    for date in dates:
        path = folder / date.strftime("%Y%m%dT%H%M%S.npz")
        staged = path.with_suffix(".quarantine")
        if not staged.exists():
            if not path.with_suffix(".npz.ready").is_file():
                raise ValueError("incomplete extraction")
            continue
        if path.exists() or path.with_suffix(".npz.ready").exists():
            raise ValueError("duplicate endpoint")
        if dom is None:
            dom = DirectDomain(folder / "domain.nc")
        with np.load(staged) as f:
            if str(f["valid"]) != date.isoformat() or any(
                str(f[k]) != v for k, v in dom.provenance.items()
            ):
                raise ValueError("wrong endpoint")
            result = check(
                dom.geom, dom.hhl, f["W"], lambda x: dom.op.apply(x, backend=dom.backend)
            )
        # Include the terrain correction, rotation and original finite/range checks.
        dom.load(staged, date)
        result.update(valid=date.isoformat(), sha256=digest(staged))
        print(result, flush=True)
        checked.append((staged, path, result))
    receipt = dict(
        preprocessor=prep,
        solver=solver,
        hicar=os.environ["HICAR_COMMIT"],
        start=start.isoformat(),
        hours=n,
        exceptions=[r for _, _, r in checked],
    )
    temp = folder / "preparation.partial.json"
    temp.write_text(json.dumps(receipt, sort_keys=True) + "\n")
    if json.loads(temp.read_text()) != receipt:
        raise ValueError("preparation readback")
    final = folder / "preparation.json"
    os.replace(temp, final)
    final.with_suffix(".json.ready").write_text(digest(final) + "\n")
    for staged, path, r in checked:
        os.replace(staged, path)
        path.with_suffix(".npz.ready").touch()


if __name__ == "__main__":
    release(Path.cwd(), datetime.fromisoformat(sys.argv[1]), int(sys.argv[2]), *sys.argv[3:])
