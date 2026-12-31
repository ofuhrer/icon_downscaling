"""Compare two closed national 12–13 UTC analyses with and without static HICAR exposure."""

from contextlib import ExitStack
from datetime import datetime
from pathlib import Path
import sys

import netCDF4 as nc
import numpy as np
from scipy.ndimage import binary_erosion

from .analysis import field
from .audit import inspect
from .block import DirectDomain
from .corridor_stream_audit import receipt
from .daily import sealed
from .hicar_atlas import atlas_grid
from .network_projection import stages
from .produce import digest, FIELDS, HOUR, START, period
from .publish import write_text
from .replay import save
from .retain_holdout import HICAR
from .season_read import REPLICA
from .stream_probe import configure

CASES = {
    "2023-01-04": (
        6036803,
        6036804,
        "a87dfe1f83f49795c55e6b459a779814b6ac57f92f3b8229a710eb42cd181e28",
    ),
    "2023-04-19": (
        6036815,
        6036818,
        "1472780077a20c9ebb09ea4088103c7b9dcb378a0ea20112d18d59a40f475985",
    ),
    "2023-07-22": (
        6036816,
        6036819,
        "d125b6853535fa010ad73731482f866398389803f3c545aff710eb515dc7d9dd",
    ),
    "2023-10-27": (
        6036817,
        6036820,
        "52800fdf019eaefce76c8d529fc58c9fc0d122ae46cd287410ab4e8ac3a1a1fb",
    ),
}
INDEX = 12


def response(mask, old, new):
    if old.shape != new.shape or old.shape != (*mask.shape, 3) or not mask.any():
        raise ValueError("unmatched national response")
    d = new[mask] - old[mask]
    if not np.isfinite(d).all():
        raise ValueError("nonfinite response")
    return np.array(
        [
            len(d),
            abs(d[:, 0]).mean(),
            abs(d[:, 0]).max(),
            np.hypot(d[:, 1], d[:, 2]).mean(),
            (abs(d[:, 0]) > 1).sum(),
        ]
    )


def run(s, archive, day):
    k = INDEX
    job, reader, expected = CASES[day]
    src = sealed(s / f"hybrid/season-{reader}", day)
    if digest(src) != expected:
        raise ValueError("wrong station control")
    with np.load(src) as f:
        sites = dict(f)
    rec, wind, _ = receipt(archive / f"job-{job}", day, *REPLICA)
    meta, identity = inspect(wind)
    folder = s / f"hybrid/block-{job}"
    weather = sealed(s / f"data/cycle-{job}", "cycle")
    target = folder / "target.npz"
    start = datetime.fromisoformat(day)
    dates = period(start, 24)
    files = [folder / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates[k : k + 2]]
    dom = DirectDomain(folder / "domain.nc")
    hashes = meta["inputs"]
    if (
        identity[:2] != (REPLICA[0], HICAR)
        or meta["first_hour"] != 1 + (start - START) // HOUR
        or meta["hours"] != 24
        or meta["kind"] != "bounded_trial"
        or digest(weather) != rec["recipe"][0]
        or sites["product_sha"] != rec["wind"]
        or rec["wind"] != digest(wind)
        or len(hashes) != 30
        or [
            dom.digest,
            *map(digest, files),
            digest(target),
            *(dom.provenance[key] for key in ("weights", "donors", "hhl")),
        ]
        != [hashes[0], *hashes[k + 1 : k + 3], *hashes[26:]]
    ):
        raise ValueError("unmatched projected wind or input")
    e, n, factor, mask, j, i = atlas_grid(s / "sek2020_v1", sites["ids"])
    for name, value in [
        ("e", e),
        ("n", n),
        ("recipe", rec["recipe"]),
        ("ending_utc", np.array(dates[1:], dtype="datetime64[s]")),
    ]:
        np.testing.assert_array_equal(sites[name], value)
    if not mask[j, i].all() or not (dom.support[j, i] == 1).all():
        raise ValueError("missing station support")
    with np.load(target) as t, np.load(weather) as w:
        np.testing.assert_array_equal(t["context"], w["ids"])
        for a in (t, w):
            np.testing.assert_array_equal(a["ending_utc"], sites["ending_utc"])
        np.testing.assert_array_equal(t["recipe"], rec["recipe"])
        gp, centre = [t[name][k] for name in ("speed_m_s", "conditional")]
        np.testing.assert_array_equal(np.stack([gp[j, i], centre[j, i]]), sites["targets"][k])
        raw = (
            w["NWP_WSPEED_10M_AV"][k, len(t["context"]) :]
            .reshape(265, 370)
            .repeat(4, 0)
            .repeat(4, 1)
        )
        np.testing.assert_array_equal(raw[j, i], sites["raw"][k])
    with nc.Dataset(wind) as a:
        original = np.stack([field(a[name], k) for name in FIELDS], -1)
        residual = float(a["max_flux_error"][k])
    np.testing.assert_array_equal(original[j, i], sites["wind"][k].T)
    with ExitStack() as stack:
        configure(stack, dom, "cpu")
        left, right = [dom.load(file, d) for file, d in zip(files, dates[k : k + 2], strict=True)]
    pair = np.stack([dom.mesh.at10(w) for w in (left, right)])
    base = np.hypot(pair[:, 0], pair[:, 1]).mean(0)
    out = dict(
        day=day,
        site_sha=expected,
        ids=sites["ids"],
        ending=sites["ending_utc"][k],
        factor=factor[j, i],
    )
    for name, c in [("reference", centre), ("atlas", np.maximum(centre + factor * raw, 0.0))]:
        _, tapered, adjusted = stages(dom, pair, base, gp, c, dom.support.astype("f4"))
        projected = dom.hour(left, right, tapered, 0.75, increments=True)
        value = np.stack([projected[key].astype("f4").astype(float) for key in FIELDS], -1)
        err = projected["max_flux_error"]
        if (
            not 0 <= err <= 1e-9
            or not np.isfinite(value).all()
            or (np.hypot(value[..., 1], value[..., 2]) > value[..., 0] + 2e-5).any()
        ):
            raise ValueError("invalid mass residual or projected wind")
        out[name + "_flux"] = err
        out[name + "_wind"] = value[j, i]
        out[name + "_adjusted"] = adjusted[j, i]
        if name == "reference":
            np.testing.assert_array_equal(value, original)
            np.testing.assert_equal(err, residual)
            pre = adjusted
            print(day, "all archived wind fields and residual match", err, flush=True)
        else:
            out["pre_mae"] = abs(pre[mask] - adjusted[mask]).mean()
            for group, m in [
                ("covered", mask),
                ("edge", mask & ~binary_erosion(mask)),
                ("outside", ~mask),
            ]:
                out[group] = response(m, original, value)
                print(day, group, err, out[group], flush=True)
    save(Path("sample.npz"), **out)
    write_text(Path("sample.sha256"), digest(Path("sample.npz")) + "  sample.npz\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
