"""Trace extreme vertical winds before and after the terrain and mass adjustments."""

from dataclasses import replace
import numpy as np

from preprocessing.hicarprep.vertical import interpolate_interface_w_to_hfl
from .direct import interpolate


def raw(dom, path, state):
    """Repeat vertical interpolation without int2lm slope blending or top damping."""
    with np.load(path) as source:
        w = dom.op.apply(source["W"], backend=dom.backend)
    w = interpolate(dom.geom, w, dom.interfaces, False)
    w = interpolate_interface_w_to_hfl(
        target_hhl_m=dom.interfaces, target_hfl_m=dom.z, interface_w_ms=w
    )
    if not np.isfinite(w).all():
        raise ValueError("bad raw W")
    return replace(state, w=w)


def normal_adjustment(state, raw_w, height, dx):
    """Minimum velocity change for the prescribed change in cross-level flow.

    At a mass point the unnormalized level normal is (-zx,-zy,1).
    Project the vertical-only increment onto that normal before lifting
    the station innovation. Final continuity is still imposed on faces.
    """
    if (
        raw_w.shape != state.w.shape
        or height.shape != raw_w.shape
        or not np.isfinite(dx)
        or dx <= 0
    ):
        raise ValueError("invalid terrain correction geometry")
    sy, sx = np.gradient(height, dx, axis=(1, 2))
    step = (state.w - raw_w) / (1 + sx * sx + sy * sy)
    return replace(state, u=state.u - sx * step, v=state.v - sy * step, w=raw_w + step)


def peaks(arrays):
    return np.maximum.reduce([np.max(abs(w), axis=0) for w in arrays])


def investigate(data, dom, pair, paths, target, stored, masks, j, i):
    from .boundary import replay, summarize

    inside = masks["swiss"]
    alternative = [raw(dom, p, w) for p, w in zip(paths, pair)]
    stages = {"raw": [w.w for w in alternative], "terrain": [w.w for w in pair]}
    normal = [normal_adjustment(w, a.w, dom.z, dom.mesh.dx) for w, a in zip(pair, alternative)]
    stages["normal_input"] = [w.w for w in normal]
    data["cases"] = ["fixed_sides", "raw_w", "normal"]
    speeds = {"gp": target, "remapped": sum(np.hypot(*dom.mesh.at10(w)) for w in pair) * 0.5}
    normal_base = sum(np.hypot(*dom.mesh.at10(w)) for w in normal) * 0.5
    normal_target = target + (normal_base - speeds["remapped"]) * (1 - dom.support.astype("f4"))
    for name, inputs in zip(data["cases"], [pair, alternative, normal]):
        trace = []
        flow, diag = replay(
            dom,
            inputs,
            normal_target if name == "normal" else target,
            "fixed_sides",
            None,
            trace=trace,
        )
        stages[name] = trace
        speeds[name] = flow[0]
        data[name] = flow[:, j, i]
        data[name + "_diagnostics"] = diag
        if name == "fixed_sides":
            np.testing.assert_allclose(flow, stored, atol=2e-5, rtol=0)
            data["restart_error"] = abs(flow - stored).max()
            ref = flow
        data[name + "_stats"] = np.stack([summarize(flow - ref, m) for m in masks.values()])
    p = {k: peaks(v) for k, v in stages.items()}
    data["stages"] = list(stages)
    data["speed_names"] = list(speeds)
    data["w_summary"] = [
        np.percentile(w[inside], [95, 99, 99.9, 100]).tolist()
        + [(w[inside] > a).sum() for a in (20, 40, 60)]
        + [w.max()]
        for w in p.values()
    ]
    data["speed_summary"] = [np.percentile(s[inside], [95, 99, 99.9, 100]) for s in speeds.values()]
    slope = np.hypot(dom.mesh.sx[0], dom.mesh.sy[0])
    data["columns"] = [
        "east",
        "north",
        "elevation",
        "slope_deg",
        *["w_" + k for k in p],
        *["speed_" + k for k in speeds],
    ]
    data["points"] = []
    data["point_names"] = []
    for key, v in {**{"w_" + k: a for k, a in p.items()}, **speeds}.items():
        y, x = np.unravel_index(np.argmax(np.where(inside, v, -np.inf)), v.shape)
        data["point_names"].append(key)
        data["points"].append(
            [
                dom.x[x],
                dom.y[y],
                dom.interfaces[0, y, x],
                np.degrees(np.arctan(slope[y, x])),
                *[a[y, x] for a in [*p.values(), *speeds.values()]],
            ]
        )
    peak = p["fixed_sides"]
    hot = (peak > 40) & inside
    if hot.any():
        data["hot_speeds"] = [np.percentile(s[hot], [0, 50, 95, 100]) for s in speeds.values()]
        data["hot_slope"] = np.percentile(np.degrees(np.arctan(slope[hot])), [0, 50, 95, 100])
        data["normal_hot_change"] = summarize(flow - ref, hot)
    y, x = np.unravel_index(np.argmax(np.where(inside, peak, -np.inf)), peak.shape)
    t, k = np.unravel_index(
        np.argmax(np.abs([w[:, y, x] for w in stages["fixed_sides"]])), (2, dom.levels)
    )
    data["peak_profile"] = [t, k, dom.mesh.agl[k, y, x], *[v[t][k, y, x] for v in stages.values()]]
    print("W summary", data["w_summary"], "profile", data["peak_profile"])
    print("speed summary", data["speed_summary"])
