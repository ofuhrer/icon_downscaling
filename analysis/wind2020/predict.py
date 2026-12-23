"""Station-only posterior using SEK's frozen GP and obsweatherscale ec7c312."""

import sys
import pickle
import time
from pathlib import Path
import numpy as np
import yaml
import torch
import gpytorch
import obsweatherscale as ows


def model(folder, x, y, cfg, transform):
    f = cfg["features"]
    m = cfg["model"]
    opts = m["model_params"]

    def indices(name):
        return [f["all"].index(v) for v in f[name]]

    def network(name, n):
        dims = indices(name)
        return ows.MLP(dimensions=[len(dims), *opts["hidden_dims_" + name], n], active_dims=dims)

    mean = ows.NeuralMean(net=network("mean", 1))
    spatial = ows.ScaledRBFKernel(
        lengthscale=torch.tensor(opts["s_lengthscale"]),
        active_dims=tuple(indices("spatial")),
        train_lengthscale=False,
    )
    neural = ows.NeuralKernel(net=network("kernel", 4), kernel=ows.ScaledRBFKernel())
    noise = ows.TransformedFixedGaussianNoise(
        transform, torch.as_tensor(m["noise_model_params"]["noise_var"])
    )
    likelihood = ows.TransformedGaussianLikelihood(noise_covar=noise)
    gp = ows.GPModel(mean, spatial * neural, likelihood, x, y, opts["nan_policy"])
    gp.load_state_dict(torch.load(folder / "best_model.pt", map_location="cpu", weights_only=True))
    return gp.eval()


def predict(label, folder):
    torch.set_num_threads(4)
    torch.manual_seed(123)
    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    data = np.load(label + "-context.npz")
    nc, nt = len(data["context"]), len(data["ids"])
    assert nc > 0 and nt > 0 and not set(data["ids"]) & set(data["context"])
    # Only load the frozen scaler from the trusted SEK model directory.
    with (folder / "x_transformer.pkl").open("rb") as f:
        scaler = pickle.load(f)
    names = cfg["features"]["all"]
    x = torch.empty(len(data["t"]), nc + nt, len(names))
    for i, k in enumerate(names):
        x[:, :, i] = torch.from_numpy(data[k])
    x = scaler.transform(x)
    trans = ows.QuantileFittedTransformer(**cfg["data_transformations"]["obs_transform_params"])
    y = trans.transform(torch.from_numpy(data["y"]))
    gp = model(folder, x[:1, :nc], y[:1], cfg, trans)
    print("inference", len(y), torch.__version__, gpytorch.__version__, flush=True)
    result = []
    start = time.monotonic()
    with (
        torch.no_grad(),
        gpytorch.settings.memory_efficient(True),
        gpytorch.settings.max_cholesky_size(700),
    ):
        for i in range(0, len(y), 8):
            batch = x[i : i + 8]
            posterior = gp.predict_posterior(batch[:, :nc], y[i : i + 8], batch[:, nc:])
            result.append(torch.stack([posterior.mean, posterior.stddev], dim=-1).numpy())
            if i % 400 == 0:
                print(i, round(time.monotonic() - start, 1), flush=True)
    mu, sd = np.concatenate(result).transpose(2, 0, 1)
    assert np.isfinite(mu + sd).all() and sd.min() > 0
    # Integrate the inverse-transformed Gaussian instead of introducing Monte Carlo noise.
    q, w = np.polynomial.hermite.hermgauss(40)
    a, b, c = [cfg["data_transformations"]["obs_transform_params"][k] for k in "abc"]
    pred = sum(
        wi * a / (c + np.exp(-b * (mu + np.sqrt(2) * qi * sd))) for qi, wi in zip(q, w)
    ) / np.sqrt(np.pi)
    assert pred.shape == (len(y), nt)
    np.savez(
        label + "-" + folder.name + ".npz", pred=pred, mu=mu, sd=sd, ids=data["ids"], t=data["t"]
    )
    print("mean range", pred.mean(), pred.min(), pred.max())
    if folder.name == "experiment":
        archived = np.load(label + "-target.npz")["archived"]
        diff = pred[:-24] - archived
        print(
            "archive difference",
            np.nanmean(diff),
            np.nanmean(abs(diff)),
            np.corrcoef(pred[:-24].ravel(), archived.ravel())[0, 1],
        )


if __name__ == "__main__":
    predict(sys.argv[1], Path(sys.argv[2]))
