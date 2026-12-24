"""Vector and lidar checks for the paired terrain experiment."""

from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import shapely as sh
from pyproj import Proj, Transformer

from beam import project
from field_compare import AXIS, CRS, FROM_GEO, HOURS, box, overlap, square
from valley_report import observations
from verify import match, evaluate


def vector_fields(root, out, data):
    grid = box(*square(AXIS), 250)
    sites = sh.points(data["px"], data["py"])
    weights, sampled = {}, {}

    def remap(name, geom, uv):
        w = overlap(geom, grid)
        assert uv.shape == (18, 2, len(geom)) and np.isfinite(uv).all()
        weights[name] = (w @ uv.reshape(36, -1).T).T.reshape(18, 2, 64, 64)
        ii, jj = sh.STRtree(geom).query(sites, predicate="intersects")
        for site in ("WFJ", "DAV"):
            k = int(np.flatnonzero(data["ids"] == site).item())
            j = jj[ii == k].item()
            sampled[name, site] = uv[:, :, j]
        # A mean vector cannot have a greater speed than the mean scalar.
        assert (norm(weights[name]) - data[name]).max() < 1.0e-5

    icons = []
    for day in (2, 3):
        with np.load(root / f"icon/relaxmay{day}_d04.npz") as d:
            sl = slice(0, 9) if day == 2 else slice(9, None)
            np.testing.assert_array_equal(d["time"][12::12], HOURS[sl] * 3600)
            xy = np.column_stack(FROM_GEO.transform(d["vlon"], d["vlat"]))
            if day == 2:
                base = [d[k] for k in ("cells", "tri", "uuid")]
                vertices = xy
            np.testing.assert_array_equal(vertices, xy)
            for k, v in zip(("cells", "tri", "uuid"), base):
                np.testing.assert_array_equal(d[k], v)
            wind = np.stack([d["u10"], d["v10"]], axis=1).astype(float)
            icons.extend(
                [
                    (0.5 * (wind[t] + wind[t + 12]) + wind[t + 1 : t + 12].sum(0)) / 12
                    for t in range(0, 108, 12)
                ]
            )
    remap("R127", sh.polygons(vertices[base[1]]), np.stack(icons))

    for tag, mode in [("C100", "on"), ("O100", "off")]:
        with np.load(out / f"pair/{mode}/speed-100.npz") as d:
            x, y = square(d["axis"])
            ij = (abs(x) <= 8200) & (abs(y) <= 8200)
            lon, lat = Transformer.from_crs(CRS, 4326, always_xy=True).transform(x[ij], y[ij])
            theta = np.deg2rad(Proj(CRS).get_factors(lon, lat).meridian_convergence)
            assert np.max(abs(theta)) < np.deg2rad(0.1)
            u, v = d["vector"].reshape(18, 2, -1)[:, :, ij].transpose(1, 0, 2)
            a, b = np.cos(theta), np.sin(theta)
            remap(tag, box(x[ij], y[ij], 100), np.stack([a * u + b * v, a * v - b * u], axis=1))
    return weights, sampled


def norm(a):
    return np.hypot(a[:, 0], a[:, 1])


def angle(a, b):
    return np.degrees(np.arctan2(abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]), (a * b).sum(axis=1)))


def direction(root, out):
    with np.load(out / "paired.npz") as d:
        vectors, sampled = vector_fields(root, out, d)
        tpi = d["tpi"]
    scores, station = [], []
    for a, b in combinations(vectors, 2):
        u, v = vectors[a], vectors[b]
        for threshold in (0.5, 1.0, 2.0):
            fast = (norm(u) >= threshold) & (norm(v) >= threshold)
            for zone, mask in [
                ("all", np.ones_like(tpi, bool)),
                ("low", tpi <= -100),
                ("high", tpi >= 100),
            ]:
                for day, s in [(0, slice(None)), (2, slice(0, 9)), (3, slice(9, None))]:
                    f = fast[s][:, mask]
                    angles = angle(u[s], v[s])[:, mask]
                    ang = angles[f]
                    shared = np.logical_and.reduce(
                        [norm(field[s])[:, mask] >= threshold for field in vectors.values()]
                    )
                    scores.append(
                        dict(
                            run1=a,
                            run2=b,
                            day=day,
                            zone=zone,
                            threshold=threshold,
                            fraction=f.mean(),
                            n=len(ang),
                            median=np.median(ang),
                            common_fraction=shared.mean(),
                            common_median=np.median(angles[shared]),
                            common_within45=np.mean(angles[shared] <= 45),
                            within45=np.mean(ang <= 45),
                            opposed=np.mean(ang > 90),
                            vector_error=norm(u[s] - v[s])[:, mask].mean(),
                        )
                    )
    for site in ("WFJ", "DAV"):
        speed, obs = observations(site, root / "valley")
        b = obs[HOURS - 1]
        assert np.isfinite(b).all()
        for name in vectors:
            a = sampled[name, site]
            for j, h in enumerate(HOURS):
                station.append(
                    dict(
                        site=site,
                        run=name,
                        day=2 + h // 24,
                        end=h % 24,
                        measured=speed[h - 1],
                        obs_norm=norm(b)[j],
                        model_norm=norm(a)[j],
                        error=norm(a - b)[j],
                        angle=angle(a, b)[j] if min(norm(a)[j], norm(b)[j]) >= 1 else np.nan,
                    )
                )
    pd.DataFrame(scores).to_csv(out / "direction.csv", index=False)
    pd.DataFrame(station).to_csv(out / "vectors.csv", index=False)


def lidar(root, out):
    prev = root / "icon/matched"
    episodes = pd.read_csv(prev / "episodes.csv")
    gates = pd.read_csv(root / "gates.csv.gz")
    gates = gates[gates.event.isin(episodes.rhe_clock)]
    frames = []
    for dx in (250, 100):
        inputs, names = None, []
        for mode, prefix in [("on", "C"), ("off", "O")]:
            name = prefix + str(dx)
            names.append(name)
            with np.load(out / f"pair/{mode}/speed-{dx}.npz") as fields:
                job = int(fields["job"])
                # Use archived 250 m control only after verifying its hourly reproduction.
                path = (
                    root / "core-6011061-6011062.npz" if name == "C250" else out / f"core-{job}.npz"
                )
                with np.load(path) as core:
                    d = dict(core)
                assert d["dx"] == dx and d["extent"] == 32
                if name != "C250":
                    assert d["model"] == fields["revision"] and str(d["run"]).endswith(f"run-{job}")
                j = np.searchsorted(fields["axis"], d["axis8"])
                wind = np.hypot(d["u10"], d["v10"])
                for t, a in zip(HOURS * 12, fields["speed"]):
                    np.testing.assert_allclose(
                        a[np.ix_(j, j)],
                        (0.5 * (wind[t] + wind[t - 12]) + wind[t - 11 : t].sum(0)) / 12,
                        atol=2.0e-6,
                    )
            p = project(d, gates)
            cols = ["asl_linear", "asl_nearest", "agl_linear"]
            if inputs is None:
                inputs = p.drop(columns=cols)
            pd.testing.assert_frame_equal(
                inputs[["event", "mode", "gate", "shift", "obs"]],
                p[["event", "mode", "gate", "shift", "obs"]],
            )
            for k in cols:
                inputs[name + "_" + k] = p[k]
        scores, _ = evaluate(match(inputs, names, episodes), names)
        primary = scores[
            (scores["mode"] == "RHE") & (scores["shift"] == 0) & (scores.test == "primary")
        ]
        assert primary.groupby("run").size().eq(17).all() and len(primary) == 51
        frames.append(primary.assign(dx=dx))
    pd.concat(frames).to_csv(out / "ridge.csv", index=False)


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:3])
    direction(root, out)
    lidar(root, out)
