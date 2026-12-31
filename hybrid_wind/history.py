"""Prepare private station inputs and run the native historical GP on a CPU node."""

from datetime import datetime
from pathlib import Path
import sys
import os
import hashlib
from functools import partial
from time import monotonic

import numpy as np

from .replay import save
from .first_day import sector
from .portable import Frozen
from .produce import digest, period


def pack(root, mask, start, n):
    # At most one month of screened context data per private input.
    if not 1 <= n <= 744:
        raise ValueError("expected 1 to 744 hourly intervals")
    data = station_data(root, mask, start, n)
    save(Path("stations.npz"), **data)
    count = np.isfinite(data["y"]).sum(1)
    print("station counts", count.min(), count.max())


def station_data(root, mask, start, n):
    import pandas as pd

    t = np.datetime64(start, "s") + np.arange(1, n + 1) * np.timedelta64(1, "h")
    with np.load(mask) as a:
        ids = a["context"]
        rows = np.searchsorted(a["ending"], t)
        np.testing.assert_array_equal(a["ending"][rows], t)
        good = a["active"][rows]
    path = next((root / "hybrid").glob("smn_corrected*010h0*.csv"))
    obs = pd.read_csv(path, nrows=int(rows[-1]) + 2, usecols=["datetime", "param_short", *ids])
    if not obs.pop("param_short").eq("fkl010h0").all():
        raise ValueError("unexpected variable")
    obs.index = pd.to_datetime(obs.pop("datetime").astype(str), format="%Y%m%d%H%M")
    y = np.asfortranarray(obs.loc[pd.to_datetime(t), ids].to_numpy(dtype="f4"))
    y[~good] = np.nan
    if (
        not np.array_equal(np.isfinite(y), good)
        or np.any((y <= 0) | (y > 75))
        or not good.any(1).all()
    ):
        raise ValueError("inconsistent station mask")
    with (
        np.load(root / "gg22/context.npz") as ctx,
        np.load(root / "sek2020/annual-context.npz") as c,
    ):
        ii = [list(ctx["ids"]).index(k) for k in ids]
        ix = [list(c["context"]).index(k) for k in ids]
        if set(ids) & set(c["ids"]) or len(set(ids)) != len(ids):
            raise ValueError("station leak or duplicate")
        angles = sector(c)[:, ix]
        values = c["NWP_SX_500M_10M"][:, ix]
        table = np.empty((len(ids), 72), dtype="f4")
        for j, a in np.ndindex(table.shape):
            v = values[angles[:, j] == a, j]
            if len(v) == 0 or np.ptp(v) > 1e-5:
                raise ValueError("missing sector")
            table[j, a] = v[0]
        topo = {k: c[k][0, ix] for k in c.files if k.startswith("TOPO_")}
        return dict(
            ending_utc=t,
            ids=ids,
            y=y,
            sx=table,
            x=ctx["x"][ii],
            north=ctx["y"][ii],
            excluded=c["ids"],
            mask_sha=digest(mask),
            **topo,
        )


def points(path):
    from .replay import weights

    with np.load(path) as c:
        e, n = np.meshgrid(np.arange(2474500, 2844000, 1000), np.arange(1059500, 1324000, 1000))
        save(
            Path("points.npz"),
            ids=c["ids"],
            e=np.r_[c["x"], e.ravel()],
            n=np.r_[c["north"], n.ravel()],
        )
    weights(Path("points.npz"))


def sample(cycle):
    with np.load(cycle) as a:
        n = len(a["ids"])
        save(
            Path("sample.npz"),
            **{k: a[k][:, :n] if k.startswith("NWP_") else a[k] for k in a.files},
        )


def directional_hours(window, n):
    if window is None:
        return range(n)
    start, count = window
    if not 0 <= start < start + count <= n:
        raise ValueError("directional hours outside the weather cycle")
    return range(start, start + count)


def predict(
    file,
    stations,
    model,
    grid,
    *,
    width_hours=None,
    correction=None,
    joint_table=None,
    weather_grid=None,
    directional_trees=None,
    directional_window=None,
):
    """Optionally replay selected hours with GP uncertainty and no changes to the cycle."""
    if weather_grid is not None and width_hours is None:
        raise ValueError("alternative weather is restricted to isolated replays")
    if joint_table is not None and (correction is not None or width_hours is not None):
        raise ValueError("joint inference is separate from interval replays")
    if correction is not None and width_hours is None:
        raise ValueError("a trial correction requires isolated replay hours")
    if directional_window is not None and directional_trees is None:
        raise ValueError("a directional window requires the matching predictors")
    if directional_trees is not None:
        if joint_table is None or weather_grid is not None:
            raise ValueError("directional checkpoints require joint inference")
        from .corridor_maps import DirectionalMaps, checked_maps
        from .corridor_national import interpolate

        workers = int(os.environ.get("DIRECTIONAL_WORKERS", "1"))
        if workers not in {1, 4}:
            raise ValueError("use one or four directional workers")
        weather_grid = partial(interpolate, workers=workers)
    from analysis.wind2020.extract import B, chunk
    from .exposure import select
    from .checkpoint import restore, store

    gp = Frozen(model)
    root = B / "full_grid/switzerland/.support/sx_500m.zarr"
    x, y = chunk(root, "x"), chunk(root, "y")
    np.testing.assert_array_equal(chunk(root, "azimuth"), np.arange(0, 360, 5))
    table = chunk(root, "SX_RADIUS500")[:, np.argsort(y)]
    inputs = [digest(k) for k in (file, stations, model, grid)]
    prior = os.environ.get("CYCLE_RESTART_DIR")
    stop_after = int(os.environ.get("STOP_AFTER_GP", "0"))
    identity = inputs + [
        hashlib.sha256(np.ascontiguousarray(table)).hexdigest(),
        digest(
            file.parent / "sources"
            if width_hours is not None or joint_table is not None
            else Path("sources")
        ),
        "observed",
    ]
    with np.load(file) as a, np.load(stations) as c, np.load(grid) as g:
        np.testing.assert_array_equal(g["x"], x)
        np.testing.assert_array_equal(g["y"], np.sort(y))
        np.testing.assert_array_equal(a["ids"], c["ids"])
        if len(set(c["ids"])) != len(c["ids"]) or set(c["ids"]) & set(c["excluded"]):
            raise ValueError("invalid station split")
        t = a["ending_utc"]
        rows = np.searchsorted(c["ending_utc"], t)
        np.testing.assert_array_equal(c["ending_utc"][rows], t)
        obs = c["y"][rows]
        n = obs.shape[1]
        sites = np.empty((len(t), n, len(gp.names)), dtype="f4")
        # 1 km meteorology is shared by 4x4 cells. Only terrain varies below 1 km.
        coarse = {}
        terrain = {}
        for j, k in enumerate(gp.names):
            if k.startswith("TOPO_"):
                sites[:, :, j] = c[k]
                terrain[j] = g[k]
            elif k == "NWP_SX_500M_10M":
                sx_col = j
            elif k.startswith("NWP_"):
                v = a[k]
                sites[:, :, j] = v[:, :n]
                coarse[j] = v[:, n:].reshape(len(t), 265, 370)
            else:
                sites[:, :, j] = a[k][:, None]
                coarse[j] = a[k][:, None, None]
        az = sector(a)
        sites[:, :, sx_col] = c["sx"][np.arange(n), az[:, :n]]
        out = np.empty((len(t), len(y), len(x)), dtype="f4")
        if not 0 <= stop_after < len(t):
            raise ValueError("invalid checkpoint test limit")
        hours = directional_hours(directional_window, len(t))
        if directional_window is not None and stop_after:
            raise ValueError("use a full day for checkpoint interruption tests")
        save_key = identity
        map_shape = out.shape[1:]
        correction_time = 0.0
        checkpoint_time = 0.0
        if joint_table is not None:
            from .joint import FIELDS, checked, table_key

            save_key = table_key(t, joint_table, identity)
            with np.load(joint_table) as tables:
                correction = tables[save_key[-1]]
            map_shape = (len(FIELDS), *map_shape)
            extra = np.empty((len(FIELDS) - 1, *out.shape[1:]), dtype="f4")
            shadows = {name: extra[j : j + 1] for j, name in enumerate(FIELDS[1:])}
            if directional_trees is not None:
                candidate = DirectionalMaps(directional_trees, save_key, g, c, workers=workers)
                save_key = candidate.key
                map_shape = (len(FIELDS) + 1, *out.shape[1:])
        if correction is not None:
            from .conditional import correct
            from .variance import intervals
        if width_hours is not None:
            from .cell_intervals import calibrate
            from .variance import intervals

            hours = np.asarray(width_hours, dtype=int)
            if (
                prior
                or stop_after
                or hours.ndim != 1
                or not hours.size
                or (hours[0] < 0 or hours[-1] >= len(t) or np.any(np.diff(hours) != 1))
            ):
                raise ValueError("expected a contiguous interval replay of a closed cycle")
            scale = calibrate(gp, sites[hours], obs[hours])
            width = np.empty((len(hours), len(y), len(x)), dtype="f4")
            shadows = {}
            if correction is not None:
                shadows = {k: np.empty_like(width) for k in ("conditional", "lower", "upper")}
        for index, h in enumerate(hours):
            if stop_after and h == stop_after:
                print("checkpoint test stopped before", t[h], flush=True)
                return
            if prior:
                saved = restore(Path(prior) / "maps", t[h], save_key, map_shape)
                if saved is not None:
                    if directional_trees is not None:
                        out[h] = checked_maps(saved)[0]
                    else:
                        out[h] = saved if joint_table is None else checked(saved)[0]
                    store(Path("maps"), t[h], save_key, saved)
                    print("recovered", t[h], flush=True)
                    continue
            start = monotonic()
            context = gp.condition(sites[h], obs[h], "observed")
            fine = {}
            if weather_grid is None:
                terrain[sx_col] = select(table, az[h, n:].reshape(265, 370))
            else:
                fine, terrain[sx_col] = weather_grid(gp.names, coarse, table, h)
                if fine.keys() != {j for j, v in coarse.items() if v.shape[1] != 1}:
                    raise ValueError("incomplete interpolated weather")
            if np.max(abs(terrain[sx_col])) > 90:
                raise ValueError("terrain")
            ready = monotonic()
            for row in range(0, len(y), 32):
                sl = slice(row, row + 32)
                shape = out[h, sl].shape
                mat = np.empty((*shape, len(gp.names)), dtype="f4")
                for j, v in terrain.items():
                    mat[:, :, j] = v[sl]
                for j, v in coarse.items():
                    if v.shape[1] == 1:
                        mat[:, :, j] = v[h, 0, 0]
                    elif j in fine:
                        mat[:, :, j] = fine[j][sl]
                    else:
                        mat[:, :, j] = v[h, row // 4 : row // 4 + 8].repeat(4, 0).repeat(4, 1)
                speed, mu, sd = gp.predict(context, mat.reshape(-1, len(gp.names)))
                out[h, sl] = speed.reshape(shape)
                if correction is not None:
                    tick = monotonic()
                    rea = mat[..., gp.names.index("NWP_WSPEED_10M_AV")].ravel()
                    tpi = mat[..., gp.names.index("TOPO_TPI_2000M")].ravel()
                    location, spread = correct(correction, speed, rea, tpi, mu, sd)
                    for k, vals in zip(
                        ("conditional", "lower", "upper"),
                        (gp.moments(location, spread)[0], *intervals(gp, location, spread)),
                        strict=True,
                    ):
                        shadows[k][index if joint_table is None else 0, sl] = vals.reshape(shape)
                    correction_time += monotonic() - tick
                if width_hours is not None:
                    lower, upper = intervals(gp, mu, sd)
                    width[index, sl] = (upper - lower).reshape(shape) * (
                        0.5 * scale["loo_factor"][index]
                    )
            if width_hours is None:
                tick = monotonic()
                payload = (
                    out[h]
                    if joint_table is None
                    else checked(np.concatenate([out[h : h + 1], extra]))
                )
                if directional_trees is not None:
                    payload = candidate.update(
                        payload, gp, context, terrain, coarse, fine, sx_col, table, az[h, n:], h
                    )
                    out[h] = payload[0]
                saving = monotonic()
                store(Path("maps"), t[h], save_key, payload)
                stored = monotonic()
                checkpoint_time += stored - tick
                if directional_trees is not None:
                    print(
                        t[h],
                        "prep GP taper features trees store seconds",
                        ready - start,
                        tick - ready,
                        *candidate.times,
                        stored - saving,
                        flush=True,
                    )
            print(
                t[h],
                "GP mean max seconds",
                out[h].mean(),
                out[h].max(),
                monotonic() - start,
                flush=True,
            )
        if width_hours is not None:
            return dict(speed=out[hours], width=width, identity=identity, **scale, **shadows)
        if joint_table is not None:
            print("correction, checkpoint seconds", correction_time, checkpoint_time, flush=True)
        if directional_trees is not None:
            save(
                Path("candidate.npz"),
                ending_utc=t[hours],
                context=c["ids"],
                context_count=np.isfinite(obs[hours]).sum(1),
                lag_fill=a["lag_fill"][hours],
                identity=save_key,
            )
            return
        save(
            Path("posterior.npz"),
            x=x,
            y=np.sort(y),
            ending_utc=t,
            context=c["ids"],
            context_count=np.isfinite(obs).sum(1),
            lag_fill=a["lag_fill"],
            speed=out,
            policy="observed",
            inputs=inputs,
            exposure_sha256=identity[4],
            sources_sha256=identity[5],
        )


def bind(source, start, n):
    import netCDF4 as nc

    path = Path("domain.nc")
    ends = np.array(period(start, n)[1:], dtype="datetime64[s]")
    with np.load(source) as a, nc.Dataset(path) as f:
        rows = np.searchsorted(a["ending_utc"], ends)
        np.testing.assert_array_equal(a["ending_utc"][rows], ends)
        if (
            f.epsg != 2056
            or str(a["policy"]) != "observed"
            or f.predictors_sha256 != a["inputs"][3]
        ):
            raise ValueError("incompatible posterior")
        x, y = [np.searchsorted(a[k], f[k][:]) for k in ("x", "y")]
        for j, k in [(x, "x"), (y, "y")]:
            np.testing.assert_array_equal(a[k][j], f[k][:])
        save(
            Path("target.npz"),
            conditioning="historical_mlwind",
            ending_utc=ends,
            context=a["context"],
            context_count=a["context_count"][rows],
            lag_fill=a["lag_fill"][rows],
            speed_m_s=a["speed"][np.ix_(rows, y, x)],
            support=np.asarray(f["support"][:], dtype="f4"),
            domain_sha256=digest(path),
            posterior_sha256=digest(source),
            policy=a["policy"],
        )


if __name__ == "__main__":
    op = sys.argv[1]
    args = sys.argv[2:]
    if op == "pack":
        pack(Path(args[0]), Path(args[1]), datetime.fromisoformat(args[2]), int(args[3]))
    elif op == "bind":
        bind(Path(args[0]), datetime.fromisoformat(args[1]), int(args[2]))
    else:
        {"predict": predict, "points": points, "sample": sample}[op](*map(Path, args))
