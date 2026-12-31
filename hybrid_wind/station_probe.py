"""Private CPU and CUDA trials on verified national directional checkpoints."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
import os
import sys
from time import monotonic
from unittest.mock import patch

import numpy as np
from scipy.spatial.distance import cdist
from . import history
from .corridor_resume import run
from .portable import Frozen
from .retain_holdout import HICAR


class Probe(Frozen):
    """Preserve the encoder, hourly conditioning and calibration on the host."""

    def __init__(self, path, pool, device, fused=False):
        super().__init__(path)
        self.fused = fused
        self.pool = pool
        self.device = device
        self.time = Counter()
        self.index = 0

    def condition(self, *args):
        self.report()
        self.index += 1
        return super().condition(*args)

    def report(self):
        if self.index:
            print(
                "GP substeps",
                self.index,
                {k: round(v, 4) for k, v in self.time.items()},
                flush=True,
            )
        self.time.clear()

    def encode(self, features):
        start = monotonic()
        if self.fused:
            from .station_encode import encode

            result = encode(self, features)
        else:
            result = super().encode(features)
        self.time["encode"] += monotonic() - start
        return result

    def covariance(self, x, y):
        start = monotonic()
        if self.pool is None or len(y) < 1024:
            result = super().covariance(x, y)
        else:
            result = np.empty((len(x), len(y)))

            def calculate(t):
                a, b = t
                d = result[a:b]
                cdist(x[a:b], y, "sqeuclidean", out=d)
                d *= -0.5
                np.exp(d, out=d)
                d *= self.variance

            splits = np.linspace(0, len(x), min(len(x), 4) + 1, dtype=int)
            list(self.pool.map(calculate, zip(splits[:-1], splits[1:], strict=True)))
        self.time["covariance"] += monotonic() - start
        return result

    def moments(self, mu, sd):
        start = monotonic()
        if self.device is None:
            result = super().moments(mu, sd)
        else:
            result = self.device.moments(self, mu, sd)
        self.time["moments"] += monotonic() - start
        return result

    def predict(self, context, features, *, rows=None):
        start = monotonic()
        if self.device is None:
            result = super().predict(context, features, rows=rows)
        else:
            m, x = self.encode(features)
            if rows is not None:
                m, x = m[rows], x[rows]
            tick = monotonic()
            mu, sd = self.device.distribution(self, context, m, x)
            self.time["device_distribution"] += monotonic() - tick
            result = self.moments(mu, sd)
        self.time["predict_inclusive"] += monotonic() - start
        return result


class CUDA:
    """Compute cross covariance, solve and quadrature in double precision."""

    def __init__(self):
        import cupy as cp
        from cupyx.scipy.linalg import solve_triangular

        if cp.cuda.runtime.getDeviceCount() != 1:
            raise ValueError("expected one visible device")
        print("CUDA", cp.__version__, cp.cuda.runtime.getDeviceProperties(0)["name"], flush=True)
        self.cp = cp
        self.solve = solve_triangular
        self.cross = cp.ElementwiseKernel(
            "raw float64 z, raw float64 x, int32 cells, int32 width, float64 variance",
            "float64 k",
            """
            double d=0.;
            for(int j=0; j<width; ++j){
                double dx=z[(i/cells)*width+j]-x[(i%cells)*width+j];
                d+=dx*dx;
            }
            k=variance*exp(-0.5*d);
            """,
            "station_cross",
            options=("--fmad=false",),
        )
        self.integrate = cp.ElementwiseKernel(
            "float64 mu, float64 sd, raw float64 nodes, raw float64 weights, int32 count, float64 a, float64 b, float64 c",
            "float64 speed",
            """
            speed=0.;
            for(int j=0; j<count; ++j)
                speed+=weights[j]*a/(c+exp(-b*(mu+nodes[j]*sd)));
            """,
            "station_mean",
            options=("--fmad=false",),
        )

    def distribution(self, gp, context, m, x):
        cp = self.cp
        z, lmat, alpha = context
        if x.ndim != 2 or x.shape[1] != z.shape[1] or len(m) != len(x):
            raise ValueError("invalid encoded grid")
        k = self.cross(
            cp.asarray(z.ravel()),
            cp.asarray(x.ravel()),
            len(x),
            x.shape[1],
            gp.variance,
            size=len(z) * len(x),
        ).reshape(len(z), len(x))
        mu = (cp.asarray(alpha) @ k).get() + m
        v = self.solve(cp.asarray(lmat), k, lower=True, check_finite=False)
        latent = gp.variance - cp.sum(v * v, axis=0).get()
        if not np.isfinite(mu + latent).all() or latent.min() < -1e-8:
            raise ValueError("invalid posterior")
        return mu, np.sqrt(np.maximum(0, latent) + gp.noise(mu))

    def moments(self, gp, mu, sd):
        cp = self.cp
        speed = self.integrate(
            cp.asarray(mu),
            cp.asarray(sd),
            cp.asarray(np.sqrt(2) * gp.q),
            cp.asarray(gp.w),
            len(gp.q),
            gp.a,
            gp.b,
            gp.c,
        ).get()
        if not np.isfinite(speed + mu + sd).all() or np.any(speed < 0):
            raise ValueError("invalid predictive distribution")
        return speed, mu, sd


def trial(root, mode):
    if (
        mode not in ("cpu", "threads", "cuda", "fused-threads", "fused-cuda")
        or os.environ.get("HICAR_COMMIT") != HICAR
        or os.environ.get("CYCLE_RESTART_DIR")
        or int(os.environ["STOP_AFTER_GP"]) not in (1, 3)
    ):
        raise ValueError("expected short isolated trial")
    with ExitStack() as stack:
        pool = stack.enter_context(ThreadPoolExecutor(4)) if mode.endswith("threads") else None
        device = CUDA() if mode.endswith("cuda") else None
        models = []

        def build(path):
            gp = Probe(path, pool, device, mode.startswith("fused-"))
            models.append(gp)
            return gp

        stack.enter_context(patch.object(history, "Frozen", build))
        day = os.environ.get("PROBE_DATE", "2023-01-01")
        serial = day == "2023-01-01"
        run(root, day, check_serial=serial, check_compact=not serial)
        (gp,) = models
        gp.report()
        if device is not None:
            print("memory pool bytes", device.cp.get_default_memory_pool().total_bytes())


if __name__ == "__main__":
    trial(Path(sys.argv[1]), sys.argv[2])
