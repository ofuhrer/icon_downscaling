"""Evaluate development replays on exactly the existing held-out samples."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .daily import sealed
from .interval_transfer import evaluate
from .produce import digest
from .score_directions import angle_error
from .score_pair import spatial_difference


def compare_normal(a, i, control, candidate):
    obs = a["obs"][i]
    measured = a["measured"][i].T
    vector = np.isfinite(measured).all(0)
    good = np.isfinite(obs)
    strong = vector & (measured[0] >= 2.5)
    rows = []
    for label, mask in [
        ("all", good),
        ("high", good & (a["tpi"] > 50)),
        ("valley", good & (a["tpi"] < -50)),
        ("above8", good & (obs > 8)),
        ("vector", vector),
        ("direction", strong),
    ]:
        if not mask.any():
            continue

        def error(flow):
            if label == "vector":
                return np.hypot(*(flow[1:, mask] - measured[1:, mask]))
            if label == "direction":
                return angle_error(*flow[1:, mask], *measured[1:, mask])
            return abs(flow[0, mask] - obs[mask])

        base, alt = map(error, [control, candidate])
        e, n = a["e"][mask], a["n"][mask]
        cols = np.floor(np.column_stack([e, n]) / 50000)
        boot = {}
        if len(np.unique(cols, axis=0)) >= 2:
            boot = spatial_difference(e, n, np.zeros_like(base), alt, base)
        rows.append(dict(group=label, n=mask.sum(), base=base.mean(), normal=alt.mean(), **boot))
    return pd.DataFrame(rows)


def boundaries(folder, day):
    with np.load(sealed(folder, "sample")) as b, np.load(day / "paired.npz") as a:
        if a["product_sha"] != b["product_sha"]:
            raise ValueError("different wind block")
        (i,) = np.flatnonzero(a["ending_utc"] == b["ending_utc"])
        ix = [list(b["ids"]).index(k) for k in a["ids"]]
        ref = b["fixed_sides"][:, ix]
        np.testing.assert_allclose(
            ref, [a[k][i] for k in ("hybrid", "hybrid_u", "hybrid_v")], atol=2e-5, rtol=0
        )
        obs = a["obs"][i]
        uv = a["measured"][i, :, 1:].T
        print(
            "time, max restart difference, heights, regions, counts",
            b["ending_utc"],
            b["restart_error"],
            b["heights"],
            b["regions"],
            b["counts"],
        )
        rows = []
        for k in b["cases"]:
            v = b[k][:, ix]
            delta = abs(v[0] - ref[0])
            stats = b[k + "_stats"][list(b["regions"]).index("swiss")]
            rows.append(
                dict(
                    case=k,
                    speed_change=stats[0, 0],
                    speed_p95=stats[0, 1],
                    speed_max=stats[0, 2],
                    over01=stats[0, 3],
                    over05=stats[0, 4],
                    vector_change=stats[1, 0],
                    vector_p95=stats[1, 1],
                    vector_max=stats[1, 2],
                    n=np.isfinite(obs).sum(),
                    speed_mae=np.nanmean(abs(v[0] - obs)),
                    nvec=np.isfinite(uv).all(axis=0).sum(),
                    vec_error=np.nanmean(np.hypot(*(v[1:] - uv))),
                    high_change=delta[a["tpi"] > 50].mean(),
                    valley_change=delta[a["tpi"] < -50].mean(),
                    closure=b[k + "_diagnostics"][0],
                )
            )
        print(pd.DataFrame(rows).to_string(index=False, float_format=lambda x: f"{x:.5g}"))
        if "normal" in b["cases"]:
            print(compare_normal(a, i, ref, b["normal"][:, ix]).round(5).to_string(index=False))
        print("regional mean absolute speed differences")
        print(
            pd.DataFrame(
                {k: b[k + "_stats"][:, 0, 0] for k in b["cases"]}, index=b["regions"]
            ).round(6)
        )


def scores(p, obs, speed, tpi, keep):
    out = []
    y = obs
    center = speed
    factor = p["loo_factor"][:, None]
    lo, hi = p["lower"][:, keep], p["upper"][:, keep]
    gp = p["gp"][:, keep]
    if np.min(p["loo_count"]) < 10 or len(factor) != len(y) or y.shape != center.shape:
        raise ValueError("unmatched sample")
    half = (hi - lo) * 0.5
    groups = {"all": np.ones(y.shape[1], bool)}
    if tpi is not None:
        groups.update(high=tpi > 50, valley=tpi < -50)
    for name, lower, upper in [
        ("translated", center + lo - gp, center + hi - gp),
        ("symmetric", center - half, center + half),
        ("reporting", center - factor * half, center + factor * half),
    ]:
        for group, use in groups.items():
            mask = np.isfinite(y) & use
            out.append(
                dict(
                    method=name,
                    group=group,
                    **evaluate(y[mask], lower[mask].clip(min=0), upper[mask]),
                )
            )
    print(
        "date, reporting, factor range",
        p["ending_utc"][0],
        np.percentile(p["loo_count"], [0, 100]),
        np.percentile(factor, [0, 50, 100]),
    )
    return pd.DataFrame(out)


def opening(loc, day, *folders):
    with np.load(day / "observed.npz") as obs, np.load(day / "paired/samples.npz") as a:
        if not obs["coords_sha"] == a["coords_sha"] == digest(day / "coords.npz"):
            raise ValueError("different site coordinates")
        np.testing.assert_array_equal(obs["ids"], a["ids"])
        np.testing.assert_array_equal(obs["ending_utc"], a["ending_utc"])
        combined = []
        for i, folder in enumerate(folders):
            sub = slice(24 * i, 24 * (i + 1))
            with np.load(sealed(folder, "sample")) as p:
                if p["locations_sha"] != digest(loc / "locations.npz"):
                    raise ValueError("unexpected input")
                np.testing.assert_array_equal(p["ids"], obs["ids"])
                np.testing.assert_array_equal(p["ending_utc"], a["ending_utc"][sub])
                np.testing.assert_array_equal(p["gp"], a["gp"][sub, 0])
                v = {
                    k: p[k]
                    for k in ("gp", "lower", "upper", "loo_count", "loo_factor", "ending_utc")
                }
                combined.append(v)
                print(
                    scores(v, obs["hourly"][sub], a["hybrid"][sub, 0], None, slice(None)).round(4)
                )
        if len(folders) == 2:
            v = {k: np.concatenate([x[k] for x in combined]) for k in combined[0]}
            print(scores(v, obs["hourly"], a["hybrid"][:, 0], None, slice(None)).round(4))


def dense(loc, day, folder, control):
    with (
        np.load(sealed(folder, "sample")) as p,
        np.load(sealed(control, "sample")) as c,
        np.load(loc / "locations.npz") as geo,
        np.load(day / "paired.npz") as a,
    ):
        if (
            p["locations_sha"] != digest(loc / "locations.npz")
            or p["posterior_sha"] != a["posterior_sha"]
        ):
            raise ValueError("unexpected input")
        for key in c.files:
            np.testing.assert_array_equal(p[key], c[key])
        keep = geo["test"]
        np.testing.assert_array_equal(p["ending_utc"], a["ending_utc"])
        np.testing.assert_array_equal(p["ids"][keep], a["ids"])
        np.testing.assert_array_equal(p["gp"][:, keep], a["gp"])
        np.testing.assert_array_equal(p["loo_count"], a["context_count"])
        print(scores(p, a["obs"], a["hybrid"], a["tpi"], keep).round(4).to_string(index=False))


if __name__ == "__main__":
    {"boundary": boundaries, "early": opening, "dense": dense}[sys.argv[1]](
        *map(Path, sys.argv[2:])
    )
