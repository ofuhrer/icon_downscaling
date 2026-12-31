"""Private encoder trial. Keep the original four-thread BLAS shapes and arithmetic."""

import numpy as np
from numba import njit, prange


@njit(parallel=True, nogil=True)
def gather(x, indices):
    z = np.empty((len(x), len(indices)), np.float32)
    for i in prange(len(x)):
        for j in range(len(indices)):
            z[i, j] = x[i, indices[j]]
    return z


@njit(parallel=True, nogil=True)
def activate(z, bias):
    for i in prange(len(z)):
        for j in range(len(bias)):
            value = z[i, j] + bias[j]
            z[i, j] = np.float32(0) if value <= 0 else value


def encode(gp, features):
    if features.ndim != 2 or features.shape[1] != len(gp.names) or not np.isfinite(features).all():
        raise ValueError("invalid features")
    p = gp.p
    x = features.astype("f4", copy=False) - p["offset"]
    x /= p["scale"]
    if x.dtype != np.float32:
        raise ValueError("expected single precision features")

    def network(k):
        idx = p[k]
        if idx.ndim != 1 or idx.min() < 0 or idx.max() >= x.shape[1]:
            raise ValueError("invalid columns")
        z = gather(x, idx)
        i = 0
        while True:
            z = z @ p[f"{k}_{i}_weight"].T
            bias = p[f"{k}_{i}_bias"]
            if z.dtype != np.float32 or bias.shape != (z.shape[1],) or bias.dtype != np.float32:
                raise ValueError("wrong network precision or shape")
            i += 1
            if f"{k}_{i}_weight" not in p:
                z += bias
                return z
            activate(z, bias)

    z = np.column_stack(
        (x[:, p["spatial"]] / p["spatial_length"], network("kernel") / p["kernel_length"])
    )
    return network("mean")[:, 0].astype(float), z.astype(float)
