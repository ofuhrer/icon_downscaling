"""Independent IMIS directional context for the fixed lidar events. No speed skill at mismatched heights."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer, Geod

ORIGIN = np.array([2779824, 1192219])
AXIS = np.array([-np.sqrt(0.75), 0.5])
EPOCH = pd.Timestamp("2022-05-02", tz="UTC")


def direction(xy):
    tri = Transformer.from_crs(2056, 4326, always_xy=True)
    start = tri.transform(*xy)
    end = tri.transform(*(xy + 100 * AXIS))
    return Geod(ellps="WGS84").inv(*start, *end)[0] % 360


def observed(events, obs, xy, code):
    t = pd.to_datetime(events.rhe_clock, utc=True)
    az = direction(xy)
    rows = []
    for shift in (0, -1):
        end = (t + pd.Timedelta(hours=shift)).dt.ceil("30min")
        measured = obs.reindex(end).reset_index(drop=True)
        theta = measured.DW_30MIN_MEAN
        speed = measured.VW_30MIN_MEAN
        # Direction from true north, wind from azimuth theta. This projection
        # of two half-hour means approximates the mean projected wind.
        comp = -speed * np.cos(np.radians(theta - az))
        assert theta.between(0, 360).all() and speed.between(0, 60).all()
        rows.append(
            pd.DataFrame(
                dict(
                    imis=code,
                    event=events.rhe_clock,
                    flow=np.where(events.sign > 0, "NW", "SE"),
                    sign=events.sign,
                    shift=shift,
                    end=end,
                    axis_deg=az,
                    along_NW_m=(xy - ORIGIN) @ AXIS,
                    cross_m=(xy - ORIGIN) @ np.array([0.5, np.sqrt(0.75)]),
                    speed=speed,
                    from_deg=theta,
                    axis_component=comp,
                    snow_cm=measured.HS,
                    supports_upper=(comp * events.sign) > 0,
                )
            )
        )
    return pd.concat(rows, ignore_index=True)


def model(d, obs, sid, label):
    i = np.flatnonzero(d["station"] == sid).item()
    p0 = np.array([d["sx"][i], d["sy"][i]])
    lv = Transformer.from_crs(str(d["crs"]), 2056, always_xy=True)
    proj = Transformer.from_crs(2056, str(d["crs"]), always_xy=True)
    xy = np.array(lv.transform(*p0))
    a = np.array(proj.transform(*(xy + 100 * AXIS))) - p0
    a /= np.linalg.norm(a)
    along = a[0] * d["mast_u"][:, i] + a[1] * d["mast_v"][:, i]
    t = d["time"]
    assert (np.diff(t) == 300).all()
    out = obs.copy()
    values = []
    for end in ((out.end - EPOCH).dt.total_seconds()).astype(int):
        if end > t[-1] or end - 1800 < t[0]:
            values.append(np.nan)
            continue
        k = np.searchsorted(t, end)
        assert t[k] == end and t[k - 6] == end - 1800
        q = along[k - 6 : k + 1]
        values.append((0.5 * (q[0] + q[-1]) + q[1:-1].sum()) / 6)
    out[label] = values
    return out


def run(a):
    events = pd.read_csv(a.episodes)
    c = np.load(a.context)
    table = []
    for name, sid in [("PAR2", "SLFPAR"), ("WFJ2", "SLFWFJ")]:
        i = np.flatnonzero(c["ids"] == sid).item()
        xy = np.array([c["x"][i], c["y"][i]])
        obs = pd.read_csv(a.obs / (name + ".csv"), parse_dates=["measure_date"]).set_index(
            "measure_date"
        )
        result = observed(events, obs, xy, name)
        result["mast_m"] = c["height_above_ground"][i]
        result["ml_training_site"] = c["train"][i]
        assert result.mast_m.eq(6.5).all()
        for spec in a.core:
            label, src = spec.split("=", 1)
            with np.load(src) as d:
                result = model(d, result, sid, label)
        table.append(result)
    pd.concat(table).to_csv(a.output, index=False, float_format="%.5f")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for name in ("episodes", "context", "obs", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("core", nargs="*")
    run(p.parse_args())
