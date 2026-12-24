"""Frozen MLWind GP on the actual 50 m terrain predictors at each support."""
from pathlib import Path
import argparse
import hashlib
import os
import pickle
import time

import gpytorch
import numpy as np
import torch
import yaml

from predict import model, ows


def indices(coords, targets):
    # Ascending cell centres. Resolve exact ties toward the larger coordinate.
    delta = np.diff(coords)
    assert np.all(delta == delta[0])
    index = np.floor((targets - coords[0]) / delta[0] + .5).astype(int)
    assert index.min() >= 0 and index.max() < len(coords)
    return index


def targets(dx, c, phase):
    x, y = np.meshgrid(np.arange(2778000, 2782000, dx) + dx / 2,
                       np.arange(1190000, 1194000, dx) + dx / 2)
    near = np.hypot(c["x"] - 2779824, c["y"] - 1192219) < 15000
    def cells(a, k):
        return np.r_[a.ravel(), ((c[k][near] - phase) // dx + .5) * dx] + phase
    return cells(x, "x"), cells(y, "y"), near


def predictors(names, g, r, x, y, dx, h):
    i, j = indices(g["x"], x), indices(g["y"], y)
    ir, jr = indices(r["x"], x), indices(r["y"], y)
    # Reuse the repeated 1 km meteorological drivers only. Construct all
    # terrain and exposure predictors at the target location afresh.
    theta = g["NWP_WDIR_10M"][h[:, None], j, i]
    sector = np.rint(theta / 5).astype(int) % 72
    sx = np.zeros_like(theta)
    offsets = np.arange(dx // 50) * 50 + 25 - dx / 2
    for a in offsets:
        for b in offsets:
            sx += r["sx"][sector, indices(r["y"], y + b), indices(r["x"], x + a)]
    sx /= len(offsets) ** 2
    terrain = {k: r[k][jr, ir] for k in r if k.startswith("TOPO_")}
    terrain.update(TOPO_EASTING=x, TOPO_NORTHING=y,
                   TOPO_model_elevation_difference=g["NWP_HSURF"][j, i] - terrain["TOPO_DEM"],
                   NWP_SX_500M_10M=sx)
    result = np.empty((*theta.shape, len(names)), dtype=np.float32)
    for n, k in enumerate(names):
        a = g[k]
        if a.ndim == 3:
            value = a[h[:, None], j, i]
        elif a.ndim == 2:
            value = a[j, i]
        else:
            value = a[h, None]
        if dx == 250 and k in terrain:
            np.testing.assert_allclose(value, terrain[k], atol=1e-5, rtol=0, err_msg=k)
        result[..., n] = terrain.get(k, value)
    assert np.isfinite(result).all()
    return torch.from_numpy(result), g["delivered"][h[:, None], j, i]


def domain_targets(dx):
    # LV95 bounds include all four rotated corners, retaining the original lattice.
    def centres(a, b):
        return np.arange((a // dx) * dx, b, dx) + dx / 2

    x, y = np.meshgrid(centres(2763000, 2796500), centres(1175500, 1209000))
    return x.ravel(), y.ravel()


def run(folder, dx, pilot, phase, domain=False, windows=False):
    start = time.monotonic()
    torch.set_num_threads(4)
    torch.manual_seed(123)
    for name, digest in [
        ("best_model.pt", "50f2f12223fc60d9901995f82ba5fcc662b1775fecc641817e08c470e6c408bd"),
        ("x_transformer.pkl", "a8a04d21fa7de7af31e9429e249443c5d300e6d91e6becfe3127ca0f35b0629d"),
        ("model_config.yaml", "782452ff27a3ebc4043c10661eced8db8ccbeec736c01ad65f1eecba6a4db20e"),
    ]:
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest
    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    names = cfg["features"]["all"]
    with (folder / "x_transformer.pkl").open("rb") as f:
        scaler = pickle.load(f)
    params = cfg["data_transformations"]["obs_transform_params"]
    tr = ows.QuantileFittedTransformer(**params)
    c, g, r = (dict(np.load(k + ".npz")) for k in ("context", "grid", "terrain"))
    assert np.array_equal(c["t"], g["t"])
    h = np.array([14, 17, 36]) if pilot else np.arange(48)
    x, y, near = targets(dx, c, phase)
    if domain:
        h = np.r_[13:22, 33:42] if windows else np.array([15, 17, 20, 37])
        x, y = domain_targets(dx)
    xt, delivered = predictors(names, g, r, x, y, dx, h)
    xt = scaler.transform(xt)
    xc = torch.from_numpy(np.stack([np.broadcast_to(c[k], c["obs"].shape)[h]
                                    for k in names], axis=-1).astype("float32"))
    xc = scaler.transform(xc)
    yc = tr.transform(torch.from_numpy(c["obs"][h]))
    out = dict(t=c["t"][h], x=x, y=y, ids=c["ids"][near], obs=c["obs"][h][:, near],
               train=c["train"][near], height=c["height_above_ground"][near])
    q, weights = np.polynomial.hermite.hermgauss(40)
    a, b, d = (params[k] for k in "abc")
    for key, keep in [("full", np.ones_like(near)), ("withheld", ~near)]:
        then = time.monotonic()
        xx, yy = xc[:, keep], yc[:, keep]
        gp = model(folder, xx[:1], yy[:1], cfg, tr)
        speed = np.empty(xt.shape[:2], dtype=np.float32)
        with torch.no_grad(), gpytorch.settings.memory_efficient(True), gpytorch.settings.max_cholesky_size(1000):
            for begin in range(0, len(h), 3):
                z = slice(begin, begin + 3)
                for m in range(0, len(x), 1024):
                    u = slice(m, m + 1024)
                    post = gp.predict_posterior(xx[z], yy[z], xt[z, u])
                    mean, sd = post.mean.numpy(), post.stddev.numpy()
                    speed[z, u] = sum(w * a / (d + np.exp(-b * (mean + np.sqrt(2)*s*sd)))
                                      for s, w in zip(q, weights)) / np.sqrt(np.pi)
        assert np.isfinite(speed).all()
        out[key] = speed
        out[key + "_seconds"] = time.monotonic() - then
        print(dx, key, speed.shape, speed.mean(), out[key + "_seconds"], flush=True)
        if dx == 250 and key == "full":
            delta = speed - delivered
            out["delivered"] = delivered
            print("bias, MAE, p95, correlation", delta.mean(), abs(delta).mean(),
                  np.quantile(abs(delta), .95), np.corrcoef(speed.ravel(), delivered.ravel())[0, 1])
            if not np.isfinite(delta).all() or abs(delta).mean() > .1:
                raise ValueError("Investigate baseline before extending")
    out["total_seconds"] = time.monotonic() - start
    suffix = f"-phase{phase:+d}" if phase else ""
    if domain:
        suffix = "-windows" if windows else "-domain"
    path = Path(f"mlwind-{dx}{suffix}" + ("-pilot" if pilot else "") + ".npz")
    tmp = path.with_suffix(".partial.npz")
    np.savez(tmp, **out)
    with np.load(tmp) as check:
        assert np.array_equal(check["full"], out["full"])
    os.replace(tmp, path)
    path.with_suffix(".ready").touch()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("dx", type=int, choices=[1000, 500, 250, 200, 100, 50])
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--phase", type=int, choices=[-25, 0, 25], default=0)
    parser.add_argument("--domain", action="store_true")
    parser.add_argument("--windows", action="store_true", help="both complete lidar windows, implies --domain")
    args = parser.parse_args()
    args.domain |= args.windows
    if args.dx > 250 and not args.windows:
        parser.error("Coarse predictions require the buffered --windows inputs")
    if args.domain and (args.pilot or args.phase):
        parser.error("Use native placement for domain maps")
    if args.phase and args.dx == 250:
        parser.error("Keep the delivered 250 m reference grid fixed")
    run(args.model, args.dx, args.pilot, args.phase, args.domain, args.windows)
