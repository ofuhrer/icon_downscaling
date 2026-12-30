"""Validate consecutive national production days and take small paired samples."""

from collections import defaultdict
from pathlib import Path

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .operational import locate
from .produce import FIELDS, START, HOUR, digest
from .replay import save


def indices(p, coords):
    if set(p["context"]) & set(coords["excluded"]) or not set(coords["ids"]) <= set(
        coords["excluded"]
    ):
        raise ValueError("invalid test split")
    x, y = p["x"], p["y"]
    np.testing.assert_array_equal(x, np.arange(2474125, 2844000, 250))
    np.testing.assert_array_equal(y, np.arange(1059125, 1324000, 250))
    i, dx = locate(x, coords["e"])
    j, dy = locate(y, coords["n"])
    if not ((dx > 0) & (dy > 0)).all():
        raise ValueError("off grid")
    return j, i


def sample_cycle(cycle, coords, ends):
    weather = sealed(cycle, "cycle")
    posterior = sealed(cycle, "posterior")
    with np.load(weather) as a, np.load(posterior) as p:
        if (
            p["inputs"][0] != digest(weather)
            or p["sources_sha256"] != digest(cycle / "sources")
            or p["policy"] != "observed"
        ):
            raise ValueError("input mismatch")
        for item in [p, a]:
            np.testing.assert_array_equal(item["ending_utc"], ends)
        np.testing.assert_array_equal(p["context"], a["ids"])
        np.testing.assert_array_equal(p["lag_fill"], a["lag_fill"])
        np.testing.assert_array_equal(p["lag_fill"], ends == np.datetime64(START + HOUR))
        j, i = indices(p, coords)
        data = {"gp": p["speed"][:, j, i]}
        for key, source in zip(["rea", "rea_u", "rea_v"], ["WSPEED", "U", "V"]):
            d = a["NWP_" + source + "_10M_AV"][:, len(a["ids"]) :].reshape(len(ends), 265, 370)
            data[key] = d[:, j // 4, i // 4]
        np.testing.assert_allclose(data["rea"], np.hypot(data["rea_u"], data["rea_v"]), atol=1e-6)
        return data, posterior


def published(block):
    (marker,) = (block / "result").glob("*.nc.ready")
    path = marker.with_suffix("")
    m, identity = inspect(path)
    if m.get("forcing") != "direct" or m["kind"] != "historical_mlwind":
        raise ValueError("wrong product")
    return path, m, identity


def match_reference(path, m, identity, reference):
    short, r, reference_id = published(reference)
    start = r["first_hour"] - m["first_hour"]
    n = r["hours"]
    if (
        start < 0
        or start + n > m["hours"]
        or identity[1:] != reference_id[1:]
        or m["inputs"][0] != r["inputs"][0]
        or m["inputs"][1 + start : 2 + start + n] != r["inputs"][1 : 2 + n]
        or m["inputs"][-3:] != r["inputs"][-3:]
    ):
        raise ValueError("incompatible reference")
    with nc.Dataset(short) as a, nc.Dataset(path) as b:
        for k in ["time", "station_support", "context_count", "lag_fill", *FIELDS]:
            small = field(a[k])
            daily = field(b[k], slice(start, start + n)) if k != "station_support" else field(b[k])
            if k in FIELDS:
                print(reference.name, k, "max abs", abs(small - daily).max())
                np.testing.assert_allclose(daily, small, rtol=0, atol=1e-5)
            else:
                np.testing.assert_array_equal(daily, small)


def validate(block, reference, posterior, coords, ends, previous):
    path, m, identity = published(block)
    count = len(ends)
    first = (ends[0] - np.datetime64(START)) // np.timedelta64(1, "h")
    target = block / "target.npz"
    if m["first_hour"] != first or m["hours"] != count or digest(target) != m["inputs"][count + 2]:
        raise ValueError("wrong target or period")
    if previous is not None:
        old_id, old_m, last = previous
        if (
            old_id != identity
            or old_m["inputs"][0] != m["inputs"][0]
            or old_m["inputs"][-3:] != m["inputs"][-3:]
            or old_m["inputs"][old_m["hours"] + 1] != m["inputs"][1]
        ):
            raise ValueError("changed inputs at join")
    else:
        last = None
    if reference is not None:
        match_reference(path, m, identity, reference)
    out = defaultdict(list)
    with np.load(posterior) as p, np.load(target) as t, nc.Dataset(path) as f:
        if (
            t["domain_sha256"] != m["inputs"][0]
            or t["posterior_sha256"] != digest(posterior)
            or f.epsg != 2056
        ):
            raise ValueError("provenance")
        for k in ["x", "y"]:
            np.testing.assert_array_equal(field(f[k]), p[k])
        for k in ["lag_fill", "context_count"]:
            np.testing.assert_array_equal(m[k], p[k])
            np.testing.assert_array_equal(t[k], p[k])
        np.testing.assert_array_equal(t["context"], p["context"])
        np.testing.assert_array_equal(t["ending_utc"], ends)
        np.testing.assert_array_equal(t["speed_m_s"], p["speed"])
        np.testing.assert_array_equal(field(f["station_support"]), t["support"])
        j, i = indices(p, coords)
        if not (t["support"][j, i] == 1).all():
            raise ValueError("outside supported region")
        for h, end in enumerate(ends):
            speed, u, v = [field(f[k], h) for k in FIELDS]
            if (speed < 0).any() or (np.hypot(u, v) > speed + 2e-5).any():
                raise ValueError("invalid wind")
            change = np.mean(abs(speed - last)) if last is not None else None
            if change == 0:
                raise ValueError("frozen wind")
            for label, d in zip(["hybrid", "hybrid_u", "hybrid_v"], [speed, u, v]):
                out[label].append(d[j, i])
            print(end, speed.min(), speed.max(), speed.mean(), change)
            last = speed
        print(
            "maximum residual", field(f["max_flux_error"]).max(), "file bytes", path.stat().st_size
        )
    return out, (identity, m, last), digest(path)


def run(coords_path, root, cycles, blocks, refs):
    if bool(blocks) != bool(refs) or (blocks and not len(cycles) == len(blocks) == len(refs)):
        raise ValueError("need one reference per block")
    previous = None
    results = defaultdict(list)
    sources = []
    with np.load(coords_path) as coords:
        ends = coords["ending_utc"]
        if (
            len(ends) != 24 * len(cycles)
            or ends[0].astype("datetime64[h]").astype(int) % 24 != 1
            or not (np.diff(ends) == np.timedelta64(1, "h")).all()
        ):
            raise ValueError("expected consecutive UTC days")
        for d, cycle in enumerate(cycles):
            window = ends[24 * d : 24 * (d + 1)]
            data, p = sample_cycle(root / "data" / ("cycle-" + cycle), coords, window)
            sources.append(digest(p))
            if blocks:
                extra, previous, sha = validate(
                    root / "hybrid" / ("block-" + blocks[d]),
                    root / "hybrid" / ("block-" + refs[d]),
                    p,
                    coords,
                    window,
                    previous,
                )
                sources.append(sha)
                data.update(extra)
            for k, v in data.items():
                if not np.isfinite(v).all():
                    raise ValueError(k)
                results[k].append(v)
        save(
            Path("samples.npz"),
            ids=coords["ids"],
            ending_utc=ends,
            coords_sha=digest(coords_path),
            sources=sources,
            **{k: np.concatenate(v) for k, v in results.items()},
        )
    print("verified", len(ends), "hours", digest(Path("samples.npz")))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coords_path", type=Path)
    parser.add_argument("root", type=Path)
    for key in ["cycles", "blocks", "refs"]:
        parser.add_argument("--" + key, nargs="+", required=key == "cycles")
    run(**vars(parser.parse_args()))
