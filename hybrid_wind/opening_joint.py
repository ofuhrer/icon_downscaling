"""Check a historical joint product against four withheld January 2005 masts."""

import json
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np

from .analysis import field
from .daily import sealed
from .daily_product import indices, sample_cycle
from .edges import binding, product, read
from .envelope import NAMES
from .envelope_archive import audit, signature
from .joint_product import process
from .produce import digest, START, HOUR
from .publish import write_text
from .replay import save

DRIVER = "f65469e637ff37d6060df680b86202393123ecb6"
MANIFEST = "8db92f62499ff7ef6b4ac08b8608eb80702bcfe5021460ae5ebef7c04aeab43d"
COORDS = "4574b2611ce319b1bb39035e6862a9ff588b52f7c35541d45508a3541299a76b"
MONTH = "8cdb3a5232b29bc1afdfece634aa82568597830b7023a1944e377f0d234a2424"
ARCHIVE = "calendar_pilot_27e992e"


def extract(root, scratch, coords, day):
    if (
        day not in (1, 3)
        or digest(coords) != COORDS
        or not coords.with_suffix(".npz.ready").is_file()
    ):
        raise ValueError("wrong evaluation window or masts")
    start = START + (day - 1) * 24 * HOUR
    ends = np.datetime64(start, "s") + np.arange(1, 25) * np.timedelta64(1, "h")
    wind = product(root / ARCHIVE, start)
    read(wind, start)
    if day == 1:
        path = root / "envelope_8979f58" / ARCHIVE / "2005/01/20050101T00/envelope.nc"
        if audit(path, wind, signature(wind, start)) != json.loads(
            path.with_suffix(".json").read_text()
        ):
            raise ValueError("unverified first-day limits")
    else:
        path = process(root, ARCHIVE, start, DRIVER, MANIFEST, DRIVER)
    link = binding(wind, start)
    cycle = scratch / "data" / link["cycle"]
    rec = json.loads(wind.with_suffix(".json").read_text())
    with np.load(coords) as a:
        sites = dict(ids=a["ids"], excluded=a["excluded"], e=a["e"][0], n=a["n"][0])
    values, post = sample_cycle(cycle, sites, ends)
    if (
        rec["posterior_sha256"] != digest(post)
        or rec["station_sha256"] != MONTH
        or digest(sealed(cycle, "cycle")) != link["weather"]
    ):
        raise ValueError("wrong dated GP inputs")
    with np.load(post) as p, nc.Dataset(wind) as w, nc.Dataset(path) as b:
        j, i = indices(p, sites)
        for k in ("x", "y", "lag_fill", "context_count"):
            np.testing.assert_array_equal(p[k], field(w[k]))
        if not (field(w["station_support"])[j, i] == 1).all():
            raise ValueError("unsupported mast")
        for k, name in zip(("speed", "u", "v"), ("hybrid", "hybrid_u", "hybrid_v"), strict=True):
            values[name] = np.stack([field(w[k], ix)[j, i] for ix in range(24)])
        bounds = np.stack(
            [np.stack([b[k][ix].filled(np.nan)[j, i] for ix in range(24)]) for k in NAMES]
        )
        if not ((bounds[0] <= values["hybrid"]) & (values["hybrid"] <= bounds[1])).all():
            raise ValueError("invalid mast interval")
        save(
            Path("sample.npz"),
            ids=sites["ids"],
            ending_utc=ends,
            wind=rec["sha256"],
            bounds=bounds,
            coords=COORDS,
            counts=p["context_count"],
            envelope=digest(path),
            **values,
        )
    sha = digest(Path("sample.npz"))
    write_text(Path("sample.sha256"), sha + "  sample.npz\n")
    print(day, sha, rec["sha256"], digest(path))


def measurements(h, ids, ends):
    import pandas as pd
    from .opening import sample

    path = h / "smn_corrected-vals_fkl010h0_2005-2025.csv"
    installs = h / "installations.csv"
    if (
        digest(path) != "1befa18e5b9f01aafecdd005d2ede4c4cc8bd7b42cfa8cd60725bd076e1d5781"
        or digest(installs) != "35f4e5d2f4670f9ab91c96039e1539859080f32e8ba6d38b0ea01860f5f134dd"
    ):
        raise ValueError("changed measurements")
    m = pd.read_csv(installs)
    m = (
        m[
            m.nat_abbr.isin(ids)
            & (m.since_date < "2005-01-01")
            & (m.till_date.fillna("2099") > "2005-01-04")
        ]
        .set_index("nat_abbr", verify_integrity=True)
        .loc[ids]
    )
    with np.load(h / "opening-9d1a037/coords.npz") as a:
        np.testing.assert_array_equal(m.e_coord, a["e"][0])
        np.testing.assert_array_equal(m.n_coord, a["n"][0])
    np.testing.assert_array_equal(m.height_ag, [10, 15, 10, 10])
    if not m.height_on_roof.eq(0).all():
        raise ValueError("mast changed")
    c = pd.read_csv(path, nrows=73).iloc[49:]
    np.testing.assert_array_equal(pd.to_datetime(c.datetime.astype(str), format="%Y%m%d%H%M"), ends)
    y = c[ids].to_numpy(dtype=float)
    if not c.param_short.eq("fkl010h0").all() or not ((y >= 0) & (y <= 75)).all():
        raise ValueError("invalid hourly measurements")
    parts = []
    for job, sha in [
        (6035049, "34031eaf9bf0fcfbaf74f10ebfbd6f25fb0b7670c68737fa927a1bebcb3c2104"),
        (6035050, "0f8a229fd5ec6cc2587bed4416778f94c08d4e1506276b731b23d7f870ad11fe"),
    ]:
        folder = h / f"directions-{job}"
        (file,) = folder.glob("*.csv")
        if digest(file) != sha or (folder / "samples.sha256").read_text().split() != [
            sha,
            file.name,
        ]:
            raise ValueError("wrong ten-minute series")
        df = pd.read_csv(file, sep=";", dtype={"dkl010z0": float, "dq.1": float}).rename(
            columns={"station": "meas_site"}
        )
        df["time"] = pd.to_datetime(df.termin.astype(str), format="%Y%m%d%H%M%S")
        parts.append(df.sort_values(["nat_abbr", "time"]).reset_index(drop=True))
    short, full = parts
    pd.testing.assert_frame_equal(short, full[full.time <= ends[1]].reset_index(drop=True))
    if len(full) != 576 or full.meas_site.nunique() != 4:
        raise ValueError("unexpected sampling")
    z = np.array(
        [
            [
                sample(
                    full[
                        (full.nat_abbr == site)
                        & (full.time > t - pd.Timedelta(hours=1))
                        & (full.time <= t)
                    ],
                    t,
                )
                for site in ids
            ]
            for t in pd.DatetimeIndex(ends)
        ]
    )
    np.testing.assert_allclose(z[:, :, 0], y, rtol=0, atol=0.051)
    print("max six-sample speed difference", np.max(abs(z[:, :, 0] - y)))
    return y, z


def score(h, folder, day):
    from .interval_transfer import evaluate
    from .vector_control import controls, compare

    base = h / "opening-9d1a037"
    month = h / "calendar-0494f83/months/2005-01.npz"
    obs = base / "observed.npz"
    prior = base / "paired/samples.npz"
    if (
        digest(month) != MONTH
        or digest(base / "coords.npz") != COORDS
        or digest(obs) != "f486bd406f754b397d4dfab0fcd7870a19a40c8817a5aa0ce4f03d9f21db6696"
        or digest(prior) != "b0c5202fbe1acf1966e415c9d8eb5325e769e91a55d073297f28d1a015806217"
    ):
        raise ValueError("wrong comparison")
    with np.load(sealed(folder, "sample")) as d, np.load(obs) as o, np.load(month) as m:
        ends = d["ending_utc"]
        if (
            day not in (1, 3)
            or d["coords"] != COORDS
            or set(d["ids"]) & set(m["ids"])
            or not set(d["ids"]) <= set(m["excluded"])
        ):
            raise ValueError("station leakage or wrong day")
        ix = slice((day - 1) * 24, day * 24)
        np.testing.assert_array_equal(ends, m["ending_utc"][ix])
        np.testing.assert_array_equal(d["counts"], np.isfinite(m["y"][ix]).sum(1))
        np.testing.assert_array_equal(d["ids"], o["ids"])
        if day == 1:
            with np.load(prior) as old:
                for k in ("hybrid", "hybrid_u", "hybrid_v", "gp", "rea", "rea_u", "rea_v"):
                    np.testing.assert_array_equal(d[k], old[k][:24, 0])
            y, z = o["hourly"][:24], o["measured"][:24]
        else:
            y, z = measurements(h, d["ids"], ends)
        print("report range", d["counts"].min(), d["counts"].max(), "speed pairs", y.size)
        models = controls(d["gp"], d["rea_u"], d["rea_v"])
        models["hybrid"] = d["hybrid_u"], d["hybrid_v"]
        speed = dict(
            rea=d["rea"], gp=d["gp"], blend=0.75 * d["gp"] + 0.25 * d["rea"], hybrid=d["hybrid"]
        )
        for label, mask in [("all", np.ones(4, bool)), ("10m", o["ground"])]:
            print(
                label, "speed MAE", {k: float(abs(v - y)[:, mask].mean()) for k, v in speed.items()}
            )
            compare(
                label,
                *np.moveaxis(z[:, mask], -1, 0),
                {k: (u[:, mask], v[:, mask]) for k, (u, v) in models.items()},
            )
            print(
                label,
                "interval",
                evaluate(y[:, mask].ravel(), *(v[:, mask].ravel() for v in d["bounds"])),
            )


if __name__ == "__main__":
    {"extract": extract, "score": score}[sys.argv[1]](*map(Path, sys.argv[2:-1]), int(sys.argv[-1]))
