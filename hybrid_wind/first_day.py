"""First two hours of 2005 on the local pilot. Validate the remap on 2 May 2022."""

from pathlib import Path
import sys
import numpy as np
from .replay import save


def sector(d):
    angle = (270 - np.degrees(np.arctan2(d["NWP_V_10M"], d["NWP_U_10M"]))) % 360
    return np.rint(angle / 5).astype(int) % 72


def features(folder, raw, alternative=False):
    import pandas as pd
    from case_studies.gaudergrat_2022.hybrid import remap
    from .analysis import Domain

    s = np.load(folder / "sek2020/annual-context.npz")
    gg = folder / "gg22/snapshots"
    g = np.load(gg / "grid.npz")
    r = np.load(gg / "terrain.npz")
    p = np.load(raw / "20050101.npz")
    check = np.load(raw / "20220502.npz")
    context = p["ids"]
    np.testing.assert_array_equal(context, check["ids"])
    ix = [list(s["context"]).index(x) for x in context]
    n = len(ix)
    # A Delaunay interpolation on EPSG:32632 is close to, but not bitwise
    # identical with, the operational remap. Compare each available field.
    for key in check.files[1:]:
        a = check[key]
        ref = g[key][1:3]
        if a.ndim == 2:
            a = a[:2, n:].reshape(ref.shape)
        err = np.max(abs(a - ref))
        # Near-zero CAPE has very little variance in this night case.
        # Use an absolute tolerance in J/kg, and retain the wind test in m/s.
        floor = 0.01 if key.startswith("NWP_CAPE_") else 0.001
        if not np.isfinite(err) or err > max(floor, 0.004 * np.std(ref)):
            raise ValueError((key, err))
        if key in ["NWP_U_10M_AV", "NWP_V_10M_AV"]:
            print("max interpolation difference", key, err)
    dom = Domain(folder / "hybrid/early/domain.nc")
    x, y = np.meshgrid(g["x"], g["y"])
    cells = remap(x.ravel(), y.ravel(), dom.lon, dom.lat).ravel()
    use = np.r_[np.arange(n), n + cells]
    station = pd.read_csv(next((folder / "hybrid").glob("smn_corrected*010h0*.csv")), nrows=3)
    np.testing.assert_array_equal(station.datetime[1:], [200501010100, 200501010200])
    obs = station.iloc[1:][context].to_numpy(dtype="f4")
    obs[(obs <= 0) | (obs > 75)] = np.nan
    if set(context) & set(s["ids"]) or not np.isfinite(obs).any(axis=1).all():
        raise ValueError("unexpected station selection")
    vals = {k: p[k][:, use] for k in p.files if k.startswith("NWP_")}
    for k in ["10M", "10M_AV", "ml71", "ml80", "pl700", "pl850"]:
        vals["NWP_WSPEED_" + k] = np.hypot(vals["NWP_U_" + k], vals["NWP_V_" + k])
    speed = vals["NWP_WSPEED_10M_AV"]
    # Compatibility with SEK naming. m1h is the next hour, p1h is the previous.
    vals["NWP_WSPEED_m1h_10M_AV"] = speed[1:]
    vals["NWP_WSPEED_p1h_10M_AV"] = speed[[1 if alternative else 0, 0]]
    fields = {k: v[:2] for k, v in vals.items()}
    for k in s.files:
        if k.startswith("TOPO_"):
            fields[k] = np.r_[s[k][0, ix], g[k].ravel()[cells]][None, :]
        if k.startswith("WRI_"):
            fields[k] = p[k][None, None]
        if k.startswith("TIME_"):
            fields[k] = g[k][1:3, None]
    # Recover the static exposure by exact sector from existing predictor
    # tables. No observations from later years enter this lookup.
    az = sector(fields)
    refaz = sector(s)[:, ix]
    sx = s["NWP_SX_500M_10M"][:, ix]
    exposure = np.zeros(az.shape, dtype="f4")
    for h, i in np.ndindex(2, n):
        matches = sx[refaz[:, i] == az[h, i], i]
        if len(matches) == 0 or np.ptp(matches) > 1e-5:
            raise ValueError("missing or ambiguous station exposure")
        exposure[h, i] = matches[0]
    high = r["sx"]
    for dx in [-100, -50, 0, 50, 100]:
        for dy in [-100, -50, 0, 50, 100]:
            i = np.searchsorted(r["x"], x.ravel()[cells] + dx)
            j = np.searchsorted(r["y"], y.ravel()[cells] + dy)
            exposure[:, n:] += high[az[:, n:], j, i] / 25
    fields["NWP_SX_500M_10M"] = exposure
    if any(not np.isfinite(v).all() for v in fields.values()):
        raise ValueError("nonfinite input")
    print("stations", n, np.isfinite(obs).sum(1))
    save(
        Path("features.npz"),
        **fields,
        context=context,
        y=obs,
        domain_sha256=dom.digest,
        shape=dom.lat.shape,
        alternative=alternative,
    )


def infer(folder):
    import pickle
    import yaml
    import torch
    import gpytorch
    from analysis.wind2020.predict import model, ows

    torch.set_num_threads(4)
    torch.manual_seed(123)
    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    features = np.load("features.npz")
    n = len(features["context"])
    shape = tuple(features["shape"])
    cols = (2, n + int(np.prod(shape)))
    names = cfg["features"]["all"]
    x = np.stack([np.broadcast_to(features[k], cols) for k in names], axis=-1)
    with (folder / "x_transformer.pkl").open("rb") as f:
        x = pickle.load(f).transform(torch.tensor(x, dtype=torch.float32))
    params = cfg["data_transformations"]["obs_transform_params"]
    tr = ows.QuantileFittedTransformer(**params)
    y = tr.transform(torch.from_numpy(features["y"]))
    gp = model(folder, x[:1, :n], y[:1], cfg, tr)
    q, weights = np.polynomial.hermite.hermgauss(40)
    a, b, c = [params[k] for k in "abc"]
    blocks = []
    with (
        torch.no_grad(),
        gpytorch.settings.memory_efficient(True),
        gpytorch.settings.max_cholesky_size(700),
    ):
        for i in range(n, x.shape[1], 1024):
            posterior = gp.predict_posterior(x[:, :n], y, x[:, i : i + 1024])
            mu, sd = posterior.mean.numpy(), posterior.stddev.numpy()
            speed = sum(
                w * a / (c + np.exp(-b * (mu + np.sqrt(2) * z * sd))) for z, w in zip(q, weights)
            ) / np.sqrt(np.pi)
            blocks.append(speed)
    speed = np.concatenate(blocks, axis=1).reshape((2, *shape))
    if not np.isfinite(speed).all() or speed.min() < 0:
        raise ValueError("invalid speed")
    print("speed", speed.mean(axis=(1, 2)), speed.min(), speed.max())
    save(
        Path("target.npz"),
        speed_m_s=speed,
        domain_sha256=features["domain_sha256"],
        ending_utc=np.array(["2005-01-01T01", "2005-01-01T02"], dtype="datetime64[s]"),
        context=features["context"],
        conditioning="historical_mlwind",
        context_count=np.isfinite(features["y"]).sum(axis=1),
        lag_fill=np.array([2 if features["alternative"] else 1, 0], dtype="i1"),
    )


if __name__ == "__main__":
    if sys.argv[1] == "features":
        features(Path(sys.argv[2]), Path(sys.argv[3]), "--alternative" in sys.argv)
    elif sys.argv[1] == "infer":
        infer(Path(sys.argv[2]))
    else:
        raise SystemExit("expected features or infer")
