"""Single-process replay only. Run the frozen Terrain.balance on CUDA arrays."""

from copy import copy
from unittest.mock import patch

import numpy as np

from hybrid_wind import solver


def compare_field(key, reference, actual):
    """Keep exact metadata checks. Report any rounding in published precision."""
    if reference.shape != actual.shape or reference.dtype != actual.dtype:
        raise ValueError("different field layout")
    if key not in ("u", "v", "speed", "max_flux_error"):
        np.testing.assert_array_equal(reference, actual)
        return 0, 0.0
    if any(np.ma.is_masked(x) or not np.isfinite(x).all() for x in (reference, actual)):
        raise ValueError("missing wind or residual")
    if key == "max_flux_error":
        if min(actual.min(), reference.min()) < 0 or max(actual.max(), reference.max()) > 1e-9:
            raise ArithmeticError("mass residual exceeds replay tolerance")
    elif np.max(np.abs(reference.astype(float) - actual)) > 1e-5:
        raise ArithmeticError("wind differs by more than 1e-5 m/s")
    return int(np.count_nonzero(reference != actual)), float(np.max(np.abs(reference - actual)))


def enable(stack, dom):
    import cupy as cp
    from cupyx.scipy.fft import dctn, idctn

    # Only the scalar parameter check passes a Python list to isfinite.
    class Arrays:
        @staticmethod
        def isfinite(a):
            return np.isfinite(a) if isinstance(a, list) else cp.isfinite(a)

        def __getattr__(self, name):
            return getattr(cp, name)

    mesh = copy(dom.mesh)
    for name in ("dz", "agl", "sy", "sx", "mix"):
        setattr(mesh, name, cp.asarray(getattr(mesh, name)))
    host_sample = dom.mesh.at10

    def sample(wind):
        if isinstance(wind.u, cp.ndarray):
            return tuple(cp.asnumpy(a) for a in mesh.at10(wind))
        return host_sample(wind)

    def balance(wind, adjusted, *args, **kwargs):
        # Keep the host endpoints used by the reader and the original scalar
        # target calculation. Time both input transfers for every interval.
        state = solver.Wind(*(cp.asarray(a) for a in (wind.u, wind.v, wind.w, wind.rho)))
        result = mesh.balance(state, cp.asarray(adjusted), *args, **kwargs)
        cp.cuda.get_current_stream().synchronize()
        return result

    # The prefetch thread uses only the Wind dataclass from this module.
    # The original hour routine performs the max residual reduction via
    # CuPy's ufunc dispatch and rotates the sampled 10 m velocities on CPU.
    for obj, name, fn in [
        (solver, "np", Arrays()),
        (solver, "dctn", dctn),
        (solver, "idctn", idctn),
        (dom.mesh, "at10", sample),
        (dom.mesh, "balance", balance),
    ]:
        stack.enter_context(patch.object(obj, name, fn))
    print("balance on CUDA", cp.__version__, cp.cuda.runtime.runtimeGetVersion(), flush=True)
