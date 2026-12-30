"""Paired reconstruction test at storm hour 986 and archive opening-hour pilot."""

from pathlib import Path
import sys
from time import monotonic

import numpy as np

from .first_day import sector
from .replay import save

STORM = 986


def predictors(raw, hour):
    """Only valid for hours 1 and 2 of the two probe dates."""
    if hour not in (1, 2):
        raise ValueError("probe hour")
    j = hour - 1
    out = {k: raw[k][j] for k in raw.files if k.startswith("NWP_")}
    for suffix in ("10M", "10M_AV", "ml71", "ml80", "pl700", "pl850"):
        out["NWP_WSPEED_" + suffix] = np.hypot(out["NWP_U_" + suffix], out["NWP_V_" + suffix])
    for name, idx in [("p1h", max(0, j - 1)), ("m1h", j + 1)]:
        # Names are from the frozen model. Its m1h uses the following hour.
        out[f"NWP_WSPEED_{name}_10M_AV"] = np.hypot(
            raw["NWP_U_10M_AV"][idx], raw["NWP_V_10M_AV"][idx]
        )
    out.update({k: raw[k].item() for k in raw.files if k.startswith("WRI_")})
    out.update(TIME_cos_hourofday=np.cos(hour), TIME_sin_hourofday=np.sin(hour))
    return out


def station_sx(fields, c, ix):
    # Static lookup by sector only. These are terrain angles, no wind observations.
    az = sector(fields)[: len(ix)]
    observed = sector(c)[:, ix]
    sx = c["NWP_SX_500M_10M"][:, ix]
    values = []
    for j, d in enumerate(az):
        match = sx[observed[:, j] == d, j]
        if len(match) == 0 or np.ptp(match) > 1e-5:
            raise ValueError(("ambiguous or missing terrain sector", j, d))
        values.append(match[0])
    return np.asarray(values)


def expanded(arr, shape):
    if arr.shape == shape:
        return arr
    if arr.shape != tuple(k // 4 for k in shape):
        raise ValueError("unexpected grid")
    return arr.repeat(4, 0).repeat(4, 1)


def matrices(names, c, g, ix, raw, sx, hour, reference=False):
    shape = (len(g["y"]), len(g["x"]))
    fields = predictors(raw, hour)
    n = len(ix)
    stations = np.empty((1, n, len(names)), dtype="f4")
    grid = np.empty((*shape, len(names)), dtype="f4")
    for j, k in enumerate(names):
        if reference or k.startswith("TOPO_"):
            v = c[k][0 if k.startswith("TOPO_") else STORM - 1]
            if k.startswith(("WRI_", "TIME_")):
                sites, world = v.item(), v.item()
            else:
                sites, world = v[ix], expanded(g[k], shape)
        elif k == "NWP_SX_500M_10M":
            sites, world = station_sx(fields, c, ix), sx["sx"][hour - 1]
        elif k.startswith("NWP_"):
            sites = fields[k][:n]
            world = expanded(fields[k][n:].reshape(265, 370), shape)
        else:
            sites, world = fields[k], fields[k]
        stations[0, :, j], grid[:, :, j] = sites, world
    if not (np.isfinite(stations).all() and np.isfinite(grid).all()):
        raise ValueError("missing predictors")
    return stations, grid


def infer(folder, cfg, matrices_, obs):
    import pickle
    import torch
    import gpytorch
    from analysis.wind2020.predict import model, ows

    start = monotonic()
    torch.set_num_threads(4)
    torch.manual_seed(123)
    sites, grid = matrices_
    with (folder / "x_transformer.pkl").open("rb") as f:
        scaler = pickle.load(f)
    x = scaler.transform(torch.from_numpy(sites.copy()))
    params = cfg["data_transformations"]["obs_transform_params"]
    tr = ows.QuantileFittedTransformer(**params)
    y = tr.transform(torch.from_numpy(obs.copy()[None]))
    gp = model(folder, x, y, cfg, tr)
    q, w = np.polynomial.hermite.hermgauss(40)
    a, b, d = [params[k] for k in "abc"]
    result = np.empty(grid.shape[:2], dtype="f4")
    flat = grid.reshape(-1, grid.shape[-1])
    with (
        torch.no_grad(),
        gpytorch.settings.memory_efficient(True),
        gpytorch.settings.max_cholesky_size(700),
    ):
        for i in range(0, len(flat), 1024):
            sl = slice(i, i + 1024)
            xt = scaler.transform(torch.from_numpy(flat[sl].copy())[None])
            p = gp.predict_posterior(x, y, xt)
            mu, sd = p.mean.numpy(), p.stddev.numpy()
            result.ravel()[sl] = (
                sum(wi * a / (d + np.exp(-b * (mu + np.sqrt(2) * z * sd))) for z, wi in zip(q, w))
                / np.sqrt(np.pi)
            )[0]
    if not np.isfinite(result).all() or result.min() < 0:
        raise ValueError("invalid posterior")
    print(
        "inference seconds, mean, maximum",
        monotonic() - start,
        result.mean(),
        result.max(),
        flush=True,
    )
    return result


def run(source, raw_dir, mode):
    import yaml
    import pandas as pd

    folder = source / "sek2020/prod"
    cfg = yaml.safe_load((folder / "model_config.yaml").read_text())
    names = cfg["features"]["all"]
    g = np.load(source / "hybrid/withhold-166ea2d-986/grid.npz")
    c = np.load(source / "sek2020/annual-context.npz")
    date = {"check": "20200211", "early": "20050101"}[mode]
    raw = np.load(raw_dir / (date + ".npz"))
    sx = np.load(raw_dir / (date + "-sx.npz"))
    for key in ("x", "y"):
        np.testing.assert_array_equal(g[key], sx[key])
    ids = raw["ids"]
    ix = [list(c["context"]).index(k) for k in ids]
    if len(set(ids)) != len(ids) or set(ids) & set(c["ids"]):
        raise ValueError("station identities")
    if mode == "check":
        if g["hour"] != STORM or c["t"][STORM - 1] != STORM:
            raise ValueError("reference hour")
        obs = c["y"][STORM - 1, ix]
        ref = matrices(names, c, g, ix, raw, sx, 2, True)
        rec = matrices(names, c, g, ix, raw, sx, 2)
        for j, k in enumerate(names):
            err = abs(ref[1][:, :, j] - rec[1][:, :, j])
            print(
                k,
                "station max, map mean/max, changed",
                abs(ref[0][0, :, j] - rec[0][0, :, j]).max(),
                err.mean(),
                err.max(),
                np.count_nonzero(err),
            )
        v, w = [infer(folder, cfg, m, obs) for m in (ref, rec)]
        delta = abs(w - v)
        print(
            "GP absolute difference mean p95 p99 p999 max",
            delta.mean(),
            np.quantile(delta, [0.95, 0.99, 0.999, 1]),
        )
        save(Path("check.npz"), ref=v, rec=w, ids=ids)
        return
    csv = next((source / "hybrid").glob("smn_corrected*010h0*.csv"))
    data = pd.read_csv(csv, nrows=3)
    np.testing.assert_array_equal(data.datetime[1:], [200501010100, 200501010200])
    obs = data.iloc[1:][ids].to_numpy(dtype="f4")
    obs[(obs <= 0) | (obs > 75)] = np.nan
    counts = np.isfinite(obs).sum(axis=1)
    if counts.min() == 0:
        raise ValueError("empty conditioning network")
    print("counts", counts)
    out = np.stack(
        [infer(folder, cfg, matrices(names, c, g, ix, raw, sx, h), obs[h - 1]) for h in (1, 2)]
    )
    for name, job in [("cha", 6033245), ("swiss", 6033247)]:
        with np.load(source / f"hybrid/lv95-{job}/lv95.npz") as dom:
            x, y = [np.searchsorted(g[k], dom[k]) for k in ("x", "y")]
            np.testing.assert_array_equal(g["x"][x], dom["x"])
            np.testing.assert_array_equal(g["y"][y], dom["y"])
            save(
                Path(name + ".npz"),
                speed_m_s=out[:, y[:, None], x],
                domain_sha256=dom["static_sha256"],
                support=dom["support"],
                ending_utc=np.array(["2005-01-01T01", "2005-01-01T02"], dtype="datetime64[s]"),
                conditioning="historical_mlwind",
                context=ids,
                context_count=counts,
                lag_fill=np.array([1, 0], dtype="i1"),
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
