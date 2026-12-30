"""Experimental station-speed intervals on an existing national analysis grid."""

from datetime import datetime
import json
import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .daily import sealed
from .daily_product import indices
from .edges import binding, product
from .history import predict
from .holdout import SOURCE
from .produce import digest
from .publish import write_text
from .retain_holdout import HICAR

STEP = 0.005
FILL = 65535
METHOD = "Experimental 90% station speed interval, simultaneous leave-one-out GP scale"
CASES = {
    "2005-01-01": (6033583, "a688e1544e0d1e5f89d6f11cef30102c2b2b58d3808a45d8907da9612402723f"),
    "2020-02-11": (6033587, "7dcfcc24060cb29a2abb43539ee246e1e32079b66e430804b5f145117ada11be"),
    "2020-07-15": (6033588, "4f2f1b1c8e0b7b5128fcafe54d0fd035d2979cfbc3f81891a93f40b263049f94"),
}


def pack(width, support):
    if (
        width.ndim != 3
        or width.shape[1:] != support.shape
        or not np.isfinite(width).all()
        or (width <= 0).any()
        or not ((0 <= support) & (support <= 1)).all()
        or not (support == 1).any()
    ):
        raise ValueError("invalid spread or support")
    codes = np.rint(width.astype(float) / STEP)
    if (codes >= FILL).any() or (codes < 1).any():
        raise ValueError("width outside packing range")
    codes[:, support != 1] = FILL
    return codes.astype("u2")


def write(path, source, hours, codes, scale, signature):
    with nc.Dataset(path, "w") as f:
        f.signature = signature
        f.epsg = 2056
        f.method = METHOD
        f.createDimension("time", len(hours))
        f.createDimension("bounds", 2)
        for k in ("y", "x"):
            f.createDimension(k, len(source[k]))
            coord = f.createVariable(k, "f8", k)
            coord.units = "m"
            coord[:] = field(source[k])
        t = f.createVariable("time", "i4", "time")
        t.units = source["time"].units
        t.calendar = source["time"].calendar
        t.bounds = "time_bounds"
        t[:] = source["time"][hours]
        f.createVariable(t.bounds, "i4", ("time", "bounds"))[:] = source[t.bounds][hours, :]
        for k in ("context_count", "lag_fill"):
            f.createVariable(k, "i4", "time")[:] = source[k][hours]
        f.createVariable("loo_factor", "f8", "time")[:] = scale
        v = f.createVariable(
            "speed_half_width",
            "u2",
            ("time", "y", "x"),
            fill_value=FILL,
            zlib=True,
            complevel=2,
            chunksizes=(1, min(256, len(f["y"])), min(256, len(f["x"]))),
        )
        v.units = "m s-1"
        v.long_name = "Experimental 10 m station speed prediction interval half-width"
        v.comment = "Use [max(0,speed-half_width),speed+half_width] with the linked hourly speed. Full station support only. Coverage varies by terrain and weather. Excludes direction."
        v[:] = codes
        v.scale_factor = STEP


def verify(path, source, hours, signature, width, scale):
    with nc.Dataset(path) as f:
        if (
            f.signature != signature
            or f.epsg != source.epsg
            or f.method != METHOD
            or f["time"].units != source["time"].units
            or f["time"].calendar != source["time"].calendar
            or f["speed_half_width"].units != "m s-1"
            or f["speed_half_width"].scale_factor != STEP
        ):
            raise ValueError("wrong interval metadata")
        for k in ("x", "y"):
            np.testing.assert_array_equal(f[k][:], source[k][:])
        for k in ("time", "time_bounds", "context_count", "lag_fill"):
            np.testing.assert_array_equal(f[k][:], source[k][hours])
        np.testing.assert_array_equal(f["loo_factor"][:], scale)
        valid = field(source["station_support"]) == 1
        peak = 0.0
        if len(f["time"]) != len(hours):
            raise ValueError("wrong number of intervals")
        for i in range(len(hours)):
            decoded = f["speed_half_width"][i]
            np.testing.assert_array_equal(np.ma.getmaskarray(decoded), ~valid)
            peak = max(peak, float(abs(decoded.data[valid] - width[i, valid]).max()))
        if not np.isfinite(peak) or peak > STEP / 2 + 1.0e-10:
            raise ValueError("packing error")
        return peak


def store(path, source, hours, signature, width, scale):
    marker = path.with_suffix(".nc.ready")
    new = not path.exists()
    if marker.exists() and (new or marker.read_text().strip() != digest(path)):
        raise ValueError("damaged spread file")
    current = path.with_suffix(".partial.nc") if new else path
    if new:
        write(
            current, source, hours, pack(width, field(source["station_support"])), scale, signature
        )
    error = verify(current, source, hours, signature, width, scale)
    sha = digest(current)
    if new:
        os.replace(current, path)
    write_text(marker, sha + "\n")
    print("created", new, "bytes", path.stat().st_size, "max packing error", error, sha, flush=True)
    return new


def replay(root, archive, date, first, count):
    start = datetime.strptime(date, "%Y-%m-%d")
    if not 0 <= first < first + count <= 24:
        raise ValueError("invalid interval hours")
    h = np.arange(first, first + count)
    path = product(archive, start)
    m, ident = inspect(path)
    b = binding(path, start)
    r = json.loads(path.with_suffix(".json").read_text())
    if (
        ident[:2] != (SOURCE, HICAR)
        or r["grid_sha256"] != ident[2]
        or m["hours"] != 24
        or m["inputs"][26] != r["target_sha256"]
        or m["kind"] != "historical_mlwind"
    ):
        raise ValueError("unexpected wind product")
    cycle = root / "data" / b["cycle"]
    post = sealed(cycle, "posterior")
    weather = sealed(cycle, "cycle")
    code = root / ("hybrid-" + SOURCE[:7])
    stations = code / (r["station_sha256"] + ".npz")
    model = code / (r["model_sha256"] + ".npz")
    grid = root / "hybrid/withhold-6033154/grid.npz"
    if (
        digest(post) != r["posterior_sha256"]
        or digest(weather) != b["weather"]
        or not all(k.with_suffix(".npz.ready").exists() for k in (stations, model, grid))
    ):
        raise ValueError("unverified GP inputs")
    job, reference = CASES[date]
    location = root / "hybrid" / f"intervals-{job}"
    sample = sealed(location, "sample")
    coords = Path((location / "sources").read_text().splitlines()[3])
    if digest(sample) != reference:
        raise ValueError("wrong interval control")
    with np.load(post) as p, np.load(sample) as s, np.load(coords) as c, nc.Dataset(path) as f:
        if (
            digest(coords) != s["locations_sha"]
            or s["posterior_sha"] != r["posterior_sha256"]
            or p["policy"] != "observed"
            or f.epsg != 2056
        ):
            raise ValueError("wrong interval sample")
        np.testing.assert_array_equal(s["ids"], c["ids"])
        np.testing.assert_array_equal(s["ending_utc"], p["ending_utc"])
        np.testing.assert_array_equal(
            p["ending_utc"],
            np.datetime64("2005-01-01T00") + f["time"][:].data.astype("timedelta64[h]"),
        )
        for k in ("x", "y", "context_count", "lag_fill"):
            np.testing.assert_array_equal(p[k], field(f[k]))
        j, i = indices(p, c)
        tick = monotonic()
        result = predict(weather, stations, model, grid, width_hours=h)
        print("inference seconds", monotonic() - tick, flush=True)
        np.testing.assert_array_equal(
            result["identity"],
            [*p["inputs"], p["exposure_sha256"].item(), p["sources_sha256"].item(), "observed"],
        )
        np.testing.assert_array_equal(result["speed"], p["speed"][h])
        np.testing.assert_array_equal(result["loo_count"], p["context_count"][h])
        scale = np.asarray(result["loo_factor"])
        np.testing.assert_allclose(scale, s["loo_factor"][h], atol=1.0e-6, rtol=0)
        exact = (s["upper"][h] - s["lower"][h]) * (s["loo_factor"][h, None] / 2)
        width = result["width"]
        error = abs(width[:, j, i] - exact)
        np.testing.assert_allclose(width[:, j, i], exact, atol=2.0e-5, rtol=0)
        support = field(f["station_support"]) == 1
        print(
            "exact GP cells",
            result["speed"].size,
            "supported cells per hour",
            support.sum(),
            "paired widths",
            error.size,
            "supported",
            support[j, i].sum(),
            "max difference",
            error.max(),
            "half-width quantiles",
            np.quantile(width[:, support], [0, 0.5, 0.95, 1]),
            flush=True,
        )
        sig = json.dumps(
            dict(
                product=r["sha256"],
                posterior=r["posterior_sha256"],
                grid=ident[2],
                revision=os.environ["COORDINATOR_COMMIT"],
                hicar=HICAR,
                first=first,
                count=count,
                control=reference,
            ),
            sort_keys=True,
        )
        output = Path("spread.nc")
        for repeat in (False, True):
            tick = monotonic()
            if store(output, f, h, sig, width, scale) == repeat:
                raise ValueError("unexpected restart")
            print("store and verify seconds", monotonic() - tick)
        with nc.Dataset(output) as g:
            saved = np.stack([g["speed_half_width"][k].filled(np.nan)[j, i] for k in range(count)])
            np.testing.assert_allclose(
                saved[:, support[j, i]], exact[:, support[j, i]], atol=STEP / 2 + 2.0e-5, rtol=0
            )
            np.testing.assert_array_equal(
                np.isfinite(saved), np.broadcast_to(support[j, i], saved.shape)
            )
            from .replay import save

            save(
                Path("sample.npz"),
                ids=s["ids"],
                ending_utc=p["ending_utc"][h],
                half_width=saved,
                exact=exact,
                product_sha=r["sha256"],
                spread_sha=digest(output),
            )


if __name__ == "__main__":
    root, archive, date, first, count = sys.argv[1:]
    replay(Path(root), Path(archive), date, int(first), int(count))
