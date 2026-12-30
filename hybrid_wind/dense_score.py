"""Match development days at the original holdouts without conditioning on them."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from .daily import sealed
from .produce import digest
from .replay import save
from .score_directions import angle_error, observed
from .vector_control import controls


def reported(folder, ids, ends):
    path = folder / ends[-1].strftime("%Y%m%dT%H.csv")
    if (folder / "samples.sha256").read_text().split() != [digest(path), path.name]:
        raise ValueError("invalid sample digest")
    a = pd.read_csv(path, sep=";").rename(columns={"station": "meas_site"})
    a["time"] = pd.to_datetime(a.termin.astype(str), format="%Y%m%d%H%M%S")
    if set(a.nat_abbr) != set(ids) or a.duplicated(["nat_abbr", "time"]).any():
        raise ValueError("unknown or duplicate report")
    arr = np.full((len(ends), len(ids), 3), np.nan)
    for (name, t), rows in a.groupby(["nat_abbr", a.time.dt.ceil("h")]):
        i = ends.get_loc(t)
        j = list(ids).index(name)
        if len(rows) != 6 or rows[["fkl010z0", "dkl010z0", "dq", "dq.1"]].isna().any().any():
            continue
        arr[i, j] = observed(rows, t)
    return arr


def assemble(root, folder, hc, wind=None):
    src = root / "sek2020"
    geo = src / "grid.npz"
    with (
        np.load(geo) as g,
        np.load(src / "annual-context.npz") as c,
        np.load(src / "annual-target.npz") as a,
        np.load(src / "annual-prod.npz") as m,
        np.load(src / "annualH.npz") as h,
        np.load(sealed(hc, "sample")) as ref,
    ):
        for v in [c["ids"], m["ids"], g["sites"], ref["excluded"]]:
            np.testing.assert_array_equal(v, a["ids"])
        if str(ref["grid_sha"]) != digest(geo) or set(c["context"]) & set(a["ids"]):
            raise ValueError("split or grid")
        mask = (a["smn"] | a["spn"]).astype(bool)
        ids = a["ids"][mask]
        smn = a["smn"][mask].astype(bool)
        np.testing.assert_array_equal(ids, ref["ids"])
        ends = pd.DatetimeIndex(ref["ending_utc"])
        ix = np.asarray((ends - pd.Timestamp("2020-01-01")) // pd.Timedelta(hours=1)) - 1
        np.testing.assert_array_equal(
            ends, pd.date_range(ends[0].normalize() + pd.Timedelta(hours=1), periods=24, freq="h")
        )
        if ix.min() < 0 or ix.max() >= 8784 or len(ids) != 48 or smn.sum() != 19:
            raise ValueError("wrong period or station inventory")
        for t in [a["t"], m["t"], c["t"]]:
            np.testing.assert_array_equal(t[ix], ix + 1)
        np.testing.assert_allclose(ref["hicar"], h["station"][ix, 0][:, mask], atol=1e-5, rtol=0)
        e, n = g["sx"][mask], g["sy"][mask]
        for key, v in zip(["e", "n"], [e, n]):
            np.testing.assert_array_equal(v, ref[key])
        meta = pd.read_csv(root / "hybrid/installations.csv")
        sel = (
            meta[
                meta.nat_abbr.isin(ids[smn])
                & meta.smn
                & (meta.since_date < ends[0].strftime("%Y-%m-%d"))
                & (meta.till_date.fillna("2099") > ends[-1].strftime("%Y-%m-%d"))
            ]
            .set_index("nat_abbr", verify_integrity=True)
            .loc[ids[smn]]
        )
        if not (np.hypot(sel.e_coord - e[smn], sel.n_coord - n[smn]) < 2).all():
            raise ValueError("changed mast")
        ground = np.zeros(len(ids), bool)
        ground[smn] = (sel.height_on_roof.eq(0) & sel.height_ag.eq(10)).to_numpy()
        measured = np.full((24, len(ids), 3), np.nan)
        measured[:, smn] = reported(folder, ids[smn], ends)
        obs = a["obs"][ix][:, mask].astype(float)
        diff = abs(measured[:, :, 0] - obs)
        print(
            "scalar range, pairs, complete vectors, max discrepancy, discrepant",
            np.nanmin(obs),
            np.nanmax(obs),
            np.isfinite(obs).sum(),
            np.isfinite(measured[:, :, 1]).sum(),
            np.nanmax(diff),
            (diff > 0.051).sum(),
        )
        if (diff > 0.051).any():
            raise ValueError("different scalar series")
        check = next((k for k in [313, 986, 4718] if k - 1 in ix), None)
        if check is None:
            raise ValueError("no reference")
        row = list(ix).index(check - 1)
        old = root / "hybrid/directions-6033271" / ends[row].strftime("%Y%m%dT%H.npz")
        with np.load(old) as z:
            np.testing.assert_array_equal(z["sites"], a["ids"])
            for key, k in [("speed", "hicar"), ("east", "hicar_u"), ("north", "hicar_v")]:
                np.testing.assert_allclose(z[key][mask], ref[k][row], atol=1e-6, rtol=0)
        pilot = pd.read_csv(root / "hybrid/shear-6033270/vectors.csv")
        pilot = pilot[pilot.hour == check].set_index("site").loc[ids[smn]]
        np.testing.assert_allclose(
            measured[row, smn], pilot[["obs_scalar", "obs_u", "obs_v"]], atol=1e-6, rtol=0
        )
        print("verified pilot hour", check, "ground", ground.sum())
        result = dict(
            ids=ids,
            smn=smn,
            ground=ground,
            e=e,
            n=n,
            obs=obs,
            measured=measured,
            ending_utc=ref["ending_utc"],
            tpi=c["TOPO_TPI_2000M"][0, -len(mask) :][mask],
            mlwind=m["pred"][ix][:, mask],
            station_rea=a["rea"][ix][:, mask],
            **{k: ref[k] for k in ["hicar", "hicar_u", "hicar_v"]},
        )
        result["point_blend"] = 0.75 * result["mlwind"] + 0.25 * result["station_rea"]
        if wind:
            with np.load(sealed(wind, "sample")) as w:
                for key in ["ending_utc", "ids", "e", "n", "excluded", "grid_sha"]:
                    np.testing.assert_array_equal(ref[key], w[key])
                month = root / "hybrid/calendar-0494f83/months" / ends[0].strftime("%Y-%m.npz")
                if str(w["station_sha"]) != digest(month) or str(w["model_sha"]) != digest(
                    root / "hybrid/portable-be2fa5e/frozen.npz"
                ):
                    raise ValueError("station or model checksum")
                with np.load(month) as package:
                    np.testing.assert_array_equal(package["excluded"], a["ids"])
                    if set(package["ids"]) & set(a["ids"]):
                        raise ValueError("conditioning leak")
                    rows = np.searchsorted(package["ending_utc"], ref["ending_utc"])
                    np.testing.assert_array_equal(package["ending_utc"][rows], ref["ending_utc"])
                    np.testing.assert_array_equal(
                        np.isfinite(package["y"][rows]).sum(1), w["context_count"]
                    )
                result.update({k: w[k] for k in w.files if k not in ref.files})
                result["blend"] = 0.75 * w["gp"] + 0.25 * w["rea"]
        save(Path("paired.npz"), **result)
        return result


def speed_metrics(obs, pred):
    valid = np.isfinite(obs)
    if not np.isfinite(pred[valid]).all() or not valid.any(0).all():
        raise ValueError("incomplete model or empty site")
    err = np.where(valid, pred - obs, np.nan)
    event = (obs > 8) & valid
    detected = (pred > 8) & valid
    hits = int((event & detected).sum())
    misses = int((event & ~detected).sum())
    false = int((~event & detected).sum())
    return dict(
        n=valid.sum(),
        mae=np.nanmean(abs(err), 0).mean(),
        bias=np.nanmean(err, 0).mean(),
        mean_error=abs(np.nanmean(err, 0)).mean(),
        hits=hits,
        miss=misses,
        false=false,
        csi=hits / (hits + misses + false) if hits + misses + false else np.nan,
    )


def score(p):
    tpi = p["tpi"]
    groups = {
        "all": np.ones(len(tpi), bool),
        "high": tpi > 50,
        "valley": tpi < -50,
        "smn": p["smn"],
        "ground": p["ground"],
    }
    rows = []
    for group, s in groups.items():
        for k in ["station_rea", "mlwind", "point_blend", "hicar", "rea", "gp", "blend", "hybrid"]:
            if k in p:
                rows.append(
                    dict(
                        group=group,
                        method=k,
                        sites=s.sum(),
                        **speed_metrics(p["obs"][:, s], p[k][:, s]),
                    )
                )
    scores = pd.DataFrame(rows)
    print(scores[scores.group == "all"].round(4).to_string(index=False))
    scores.to_csv("speed.csv", mode="x", index=False)
    if "gp" not in p:
        return
    models = controls(p["gp"], p["rea_u"], p["rea_v"])
    for k in ["hicar", "hybrid"]:
        if k in p:
            models[k] = (p[k + "_u"], p[k + "_v"])
    speed, x, y = np.moveaxis(p["measured"], -1, 0)
    rows = []
    for group, s in [("smn", p["smn"]), ("ground", p["ground"])]:
        use = np.isfinite(x + y) & s
        wind = use & (np.hypot(x, y) > 1e-6)
        for u, v in models.values():
            if not np.isfinite((u + v)[use]).all():
                raise ValueError("missing prediction")
            wind &= np.hypot(u, v) > 1e-6
        for k, (u, v) in models.items():
            distance = np.hypot(u - x, v - y)[use]
            row = dict(
                group=group,
                method=k,
                n=len(distance),
                vector=distance.mean(),
                rmse=np.sqrt(np.mean(distance**2)),
            )
            for label, sel in [
                ("above1", speed >= 1),
                ("light", (speed >= 1) & (speed < 2.5)),
                ("stronger", speed >= 2.5),
            ]:
                ok = wind & sel
                row[label + "_n"] = ok.sum()
                row[label] = angle_error(u[ok], v[ok], x[ok], y[ok]).mean() if ok.any() else np.nan
            rows.append(row)
    frame = pd.DataFrame(rows)
    print(frame[frame.group == "smn"].round(4).to_string(index=False))
    frame.to_csv("vectors.csv", mode="x", index=False)


if __name__ == "__main__":
    score(assemble(*map(Path, sys.argv[1:])))
