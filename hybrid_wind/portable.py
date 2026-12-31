"""CPU inference of the frozen WmeanH posterior, using only NumPy and SciPy."""

from pathlib import Path
import sys
import numpy as np
from scipy.linalg import cho_factor, cho_solve, solve_triangular
from scipy.spatial.distance import cdist

from .replay import save


def export(folder, path):
    """Convert trusted local checkpoint and scaler. No pickle reader needed on the cluster."""
    import pickle
    import torch
    import yaml
    import hashlib

    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    with (folder / "x_transformer.pkl").open("rb") as f:
        tr = pickle.load(f)
    weights = torch.load(folder / "best_model.pt", map_location="cpu", weights_only=True)
    names = cfg["features"]["all"]
    m = cfg["model"]
    if m["architecture"] != "custom_mlp_model" or m["noise_model"] != "fixed_gaussian_noise":
        raise ValueError("unsupported GP")
    values = dict(
        names=names,
        offset=tr.mean.numpy(),
        scale=tr.std.numpy(),
        noise=m["noise_model_params"]["noise_var"],
        **cfg["data_transformations"]["obs_transform_params"],
    )
    for k in ("model_config.yaml", "best_model.pt", "x_transformer.pkl"):
        values["sha_" + k] = hashlib.sha256((folder / k).read_bytes()).hexdigest()
    for k in ("spatial", "mean", "kernel"):
        values[k] = [names.index(x) for x in cfg["features"][k]]
    for k, prefix in [("mean", "mean_module"), ("kernel", "covar_module.kernels.1")]:
        n = 1 + len(m["model_params"]["hidden_dims_" + k])
        for i in range(n):
            for v in ("weight", "bias"):
                values[f"{k}_{i}_{v}"] = weights[f"{prefix}.net.mlp.{2 * i}.{v}"].numpy()
    for k, prefix in [
        ("spatial", "covar_module.kernels.0.kernel"),
        ("kernel", "covar_module.kernels.1.kernel.kernel"),
    ]:
        for suffix, label in [
            ("raw_outputscale", "variance"),
            ("base_kernel.raw_lengthscale", "length"),
        ]:
            key = prefix + "." + suffix
            if weights[key + "_constraint.lower_bound"].item() != 0 or not torch.isposinf(
                weights[key + "_constraint.upper_bound"]
            ):
                raise ValueError("expected positive constraint")
            values[k + "_" + label] = torch.nn.functional.softplus(weights[key]).numpy()
    np.testing.assert_array_equal(
        values["spatial"], weights["covar_module.kernels.0.kernel.active_dims"].numpy()
    )
    save(path, **values)


class Frozen:
    def __init__(self, path):
        with np.load(path, allow_pickle=False) as f:
            self.p = {k: f[k] for k in f.files}
        self.names = list(self.p["names"])
        self.a, self.b, self.c = [float(self.p[k]) for k in "abc"]
        self.variance = float(self.p["spatial_variance"]) * float(self.p["kernel_variance"])
        self.q, self.w = np.polynomial.hermite.hermgauss(40)
        self.w /= np.sqrt(np.pi)

    def encode(self, features):
        p = self.p
        if (
            features.ndim != 2
            or features.shape[1] != len(self.names)
            or not np.isfinite(features).all()
        ):
            raise ValueError("invalid features")
        x = (features.astype("f4", copy=False) - p["offset"]) / p["scale"]

        def network(k):
            z = np.ascontiguousarray(x[:, p[k]])
            i = 0
            while f"{k}_{i}_weight" in p:
                if i:
                    np.maximum(z, 0, out=z)
                z = z @ p[f"{k}_{i}_weight"].T + p[f"{k}_{i}_bias"]
                i += 1
            return z

        z = np.column_stack(
            (x[:, p["spatial"]] / p["spatial_length"], network("kernel") / p["kernel_length"])
        )
        return network("mean")[:, 0].astype(float), z.astype(float)

    def covariance(self, x, y):
        d = cdist(x, y, "sqeuclidean")
        d *= -0.5
        np.exp(d, out=d)
        return self.variance * d

    def noise(self, mu):
        # The frozen likelihood evaluates the derivative at the latent
        # distribution mean for both conditioning and predictive noise.
        speed = self.a / (self.c + np.exp(-self.b * mu))
        return self.p["noise"] * (self.a / (self.b * speed * (self.a - self.c * speed))) ** 2

    def condition(self, features, y, policy="replay"):
        """Match GPyTorch 1.15.1 by default. Other policies are sensitivity controls."""
        if policy not in {"replay", "observed", "consistent"}:
            raise ValueError("unknown covariance policy")
        valid = np.isfinite(y)
        if y.shape != (len(features),) or not valid.any() or np.isinf(y).any():
            raise ValueError("no valid station network")
        m, z = self.encode(features[valid])
        obs = -np.log(self.a / np.clip(y[valid].astype(float), 1e-3, 70) - self.c) / self.b
        k = self.covariance(z, z)
        k[np.diag_indices_from(k)] += self.noise(m)
        factor = cho_factor(k, lower=True)
        solution = cho_solve(factor, obs - m)
        if policy == "consistent":
            return z, factor[0], solution
        # Exact GP inference (fast_pred_var off) uses a zero-mean prior
        # to evaluate the transformed noise in the covariance solve. Its
        # "fill" policy masks missing stations only in the mean solve.
        if policy == "replay" and not valid.all():
            _, z = self.encode(features)
            alpha = np.zeros(len(y))
            alpha[valid] = solution
            k = self.covariance(z, z)
        else:
            alpha = solution
            k[np.diag_indices_from(k)] = self.variance
        k[np.diag_indices_from(k)] += self.noise(0.0)
        return z, cho_factor(k, lower=True)[0], alpha

    def leave_one_out(self, features, y):
        """Predict each available report from the others under the observed policy.

        Mean and covariance have distinct noise conventions. Use both
        precision diagonals to reproduce station deletion without N refits.
        """
        ok = np.isfinite(y)
        if ok.sum() < 2 or y.shape != (len(features),) or np.isinf(y).any():
            raise ValueError("need at least two valid stations")
        m, z = self.encode(features[ok])
        obs = -np.log(self.a / np.clip(y[ok].astype(float), 1e-3, 70) - self.c) / self.b
        cov = self.covariance(z, z)
        ix = np.diag_indices_from(cov)
        unit = np.eye(len(obs))
        cov[ix] += self.noise(m)
        precision = cho_solve(cho_factor(cov, lower=True), unit)
        mu = obs - (precision @ (obs - m)) / precision[ix]
        noise = self.noise(0.0)
        cov[ix] = self.variance + noise
        latent = 1 / cho_solve(cho_factor(cov, lower=True), unit)[ix] - noise
        if latent.min() < -1e-8:
            raise ValueError("negative LOO variance")
        return self.moments(mu, np.sqrt(np.maximum(0, latent) + self.noise(mu)))

    def predict(self, context, features, *, rows=None):
        z, lmat, alpha = context
        m, x = self.encode(features)
        if rows is not None:
            # Preserve the single-precision encoder layout, then restrict the
            # double-precision covariance solve to the requested cells.
            m, x = m[rows], x[rows]
        cross = self.covariance(z, x)
        mu = m + alpha @ cross
        v = solve_triangular(lmat, cross, lower=True, check_finite=False)
        latent = self.variance - np.einsum("ij,ij->j", v, v)
        if np.min(latent) < -1e-8:
            raise ValueError("negative posterior variance")
        sd = np.sqrt(np.maximum(0, latent) + self.noise(mu))
        return self.moments(mu, sd)

    def moments(self, mu, sd):
        speed = np.zeros_like(mu)
        for node, w in zip(self.q, self.w):
            speed += w * self.a / (self.c + np.exp(-self.b * (mu + np.sqrt(2) * node * sd)))
        if not np.isfinite(speed + mu + sd).all() or np.any(speed < 0):
            raise ValueError("invalid predictive distribution")
        return speed, mu, sd


def check(folder, path):
    gp = Frozen(path)
    with np.load(folder / "annual-context.npz") as c, np.load(folder / "annual-prod.npz") as ref:
        np.testing.assert_array_equal(c["ids"], ref["ids"])
        np.testing.assert_array_equal(c["t"], ref["t"])
        count = len(c["context"])
        hours = np.array([1, 313, 986, 1008, 4718, 8783]) - 1
        cols = []
        for name in gp.names:
            a = c[name]
            cols.append(np.broadcast_to(a, (len(c["t"]), count + len(c["ids"])))[hours])
        x = np.stack(cols, axis=-1)
        diffs = []
        sensitivity = []
        obs = c["y"][hours]
        for row, idx, y in zip(x, hours, obs):
            result = gp.predict(gp.condition(row[:count], y), row[count:])
            d = np.asarray([abs(out - ref[k][idx]) for k, out in zip(("pred", "mu", "sd"), result)])
            print(
                idx + 1,
                "n, max speed, latent mean and sd differences",
                np.isfinite(y).sum(),
                d.max(1),
            )
            diffs.append(d)
            alt = gp.predict(gp.condition(row[:count], y, "observed"), row[count:])
            sensitivity.append(np.array(alt) - np.array(result))
        print(
            "observed minus replay mean and max abs",
            np.mean(sensitivity, axis=(0, 2)),
            np.max(np.abs(sensitivity), axis=(0, 2)),
        )
        if np.max(diffs) > 0.001:
            raise ValueError("GP disagreement")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    path = Path("frozen.npz")
    export(folder / "prod", path)
    check(folder, path)
