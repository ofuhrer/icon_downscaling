"""Report station support and directional spatial diagnostics. No radial MLWind score."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def common(n, dx):
    """Exact area overlaps for complete square cells on a 4 km LV95 tile."""
    a = np.arange(n) * dx
    b = np.arange(16)[:, None] * 250
    w = np.maximum(0, np.minimum(a + dx, b + 250) - np.maximum(a, b)) / 250
    np.testing.assert_allclose(w.sum(1), 1)
    return w


def events(src):
    data = pd.read_csv(src, parse_dates=["rhe_clock", "rhi_clock"])
    stamp = data.rhe_clock
    use = ((stamp.dt.day == 2) & stamp.dt.hour.between(12, 20)) | (
        (stamp.dt.day == 3) & stamp.dt.hour.between(8, 16))
    e = data[use & data.accepted].copy()
    e["sign"] = np.sign(e.upper_reference).astype(int)
    e["hour"] = ((e.rhe_clock.dt.ceil("h") - pd.Timestamp("2022-05-02")) /
                 pd.Timedelta(hours=1)).astype(int)
    return e


def run(scans, obs, out):
    out.mkdir(parents=True, exist_ok=True)
    e = events(scans)
    e.to_csv(out / "episodes.csv", index=False)
    c = np.load("context.npz")
    checks, scores, rows, compute = [], [], [], []
    times = pd.date_range("2022-05-02", periods=48, freq="h", tz="UTC")
    for src, code in [("PAR2", "SLFPAR"), ("WFJ2", "SLFWFJ"), ("KLO1", "SLFKLO"), ("KLO2", "SLFKL2")]:
        data = pd.read_csv(obs / (src + ".csv"), parse_dates=["measure_date"]).set_index("measure_date")
        rs = data.VW_30MIN_MEAN.resample("h", closed="right", label="right")
        v = rs.mean().where(rs.count() == 2)
        ctx = c["obs"][:, c["ids"] == code].ravel()
        for shift in [-1, 0, 1]:
            diff = v.reindex(times + pd.Timedelta(hours=shift)).values - ctx
            checks.append(dict(imis=src, context=code, shift_h=shift,
                               n=np.isfinite(diff).sum(), mae=np.nanmean(abs(diff))))
    pd.DataFrame(checks).to_csv(out / "clock_check.csv", index=False)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "text.color": "#19303b", "axes.labelcolor": "#19303b", "axes.titlecolor": "#19303b"})
    fig = plt.figure(figsize=(13.5, 7.8))
    gs = fig.add_gridspec(2, 4, left=.068, right=.92, top=.845, bottom=.16, wspace=.18, hspace=.40,
                          height_ratios=[1.12, 1])
    profiles = [fig.add_subplot(gs[1, :2]), fig.add_subplot(gs[1, 2:])]
    fig.text(.067, .94, "Gaudergrat   /   MLWind at four grid spacings", fontsize=21, weight="bold")
    fig.text(.068, .89, "Hourly mean speed at 10 m   ·   11 nearby stations withheld   ·   2 May 2022, 16–17 UTC   ·   4 km square")
    # Through the radar-facing crest on the 300 degree LV95 axis.
    s = np.arange(-750, 751, 5)
    x = 2779824 - s * np.sqrt(.75)
    y = 1192219 + s * .5
    for col, (dx, color) in enumerate(zip([250, 200, 100, 50], ["#7247af", "#d75c26", "#09778b", "#142935"])):
        d = np.load(f"mlwind-{dx}.npz")
        n = 4000 // dx
        assert np.array_equal(d["t"], c["t"])
        w = common(n, dx)
        compute.append(dict(dx=dx, hours=48, targets=n*n+len(d["ids"]), total_s=float(d["total_seconds"]),
                            full_s=float(d["full_seconds"]), withheld_s=float(d["withheld_seconds"])))
        k = np.isin(c["ids"], d["ids"])
        assert np.array_equal(c["ids"][k], d["ids"])
        for run in ["full", "withheld"]:
            native = d[run][:, :n*n].reshape(-1, n, n)
            at = d[run][:, n*n:]
            for index, station in enumerate(d["ids"]):
                for period, h in [("all", np.arange(48)), ("windows", np.r_[13:22, 33:42])]:
                    err = (at - d["obs"])[h, index]
                    scores.append(dict(dx=dx, context=run, period=period, station=station,
                                       mast_m=d["height"][index], roof_m=c["height_on_roof"][k][index],
                                       training_site=d["train"][index], n=np.isfinite(err).sum(),
                                       bias=np.nanmean(err), mae=np.nanmean(abs(err)),
                                       rmse=np.sqrt(np.nanmean(err**2))))
            for support, field, step in [("native", native, dx), ("common", w @ native @ w.T, 250)]:
                np.testing.assert_allclose(field.mean((1, 2)), native.mean((1, 2)), atol=1e-6)
                line = field[:, ((y - 1190000) // step).astype(int), ((x - 2778000) // step).astype(int)]
                for ix, sign in enumerate([-1, 1]):
                    which = e[e.sign == sign]
                    for shift in [0, -1]:
                        h = np.unique(which.hour) + shift
                        profile = line[h].mean(0)[::sign]
                        # Displacement of the highest cell in the central +/- 400 m.
                        pk = (abs(s) <= 400)
                        offsets = s[pk & (profile == profile[pk].max())]
                        row = dict(dx=dx, context=run, support=support, shift_h=shift,
                                   flow="SE" if sign < 0 else "NW", scans=len(which), hours=len(h),
                                   peak_m=offsets.mean(), peak_ms=profile[pk].max())
                        for mid in range(-270, 271, 90):
                            row[str(mid)] = profile[(s >= mid-45) & (s < mid+45)].mean()
                        rows.append(row)
                        if shift == 0 and run == "withheld" and support == "native":
                            ax = profiles[ix]
                            ax.step(s, profile, where="mid", color=color, lw=1.7, label=f"{dx} m")
                            ax.set_title(f"{'2 May   ·   toward SE' if sign < 0 else '3 May   ·   toward NW'}   /   {len(which)} scans, {len(h)} distinct hours",
                                         loc="left", fontsize=11, weight="bold")
            if run == "withheld":
                ax = fig.add_subplot(gs[0, col])
                im = ax.imshow(native[17], origin="lower", extent=[-2,2,-2,2], interpolation="nearest",
                               vmin=1.7, vmax=3.7, cmap="viridis")
                ax.plot((x-2780000)/1000, (y-1192000)/1000, lw=1, color="white", ls="--")
                ax.scatter(-.176,.219, c="white", edgecolor="black", s=30)
                ax.set_title(f"{dx} m", weight="bold", loc="left")
                ax.set(xticks=[], yticks=[])
                for edge in ax.spines.values():
                    edge.set_visible(False)
    for ax in profiles:
        ax.axvline(0, color="#8d9699", lw=1, ls="--")
        ax.set(xlim=(-600,600), xlabel="Along flow from the crest (m)", ylabel="Speed (m/s)")
        ax.grid(axis="y", alpha=.18)
    lo = min(ax.get_ylim()[0] for ax in profiles)
    hi = max(ax.get_ylim()[1] for ax in profiles)
    for ax in profiles:
        ax.set_ylim(lo,hi)
    fig.colorbar(im, cax=fig.add_axes([.933,.535,.011,.30]), label="m/s", extend="both")
    fig.legend(*profiles[0].get_legend_handles_labels(), ncol=4, loc="lower center",
               bbox_to_anchor=(.5,.053), frameon=False)
    fig.text(.067,.030,"Dashed line through crest (dot)   ·   Scan clock as UTC   ·   Direction from Reynolds et al. (2024), EnviDat 481   ·   Scalar profiles only", fontsize=9)
    fig.savefig(out / "mlwind.png", dpi=155)
    for name, data in [("stations", scores), ("transects", rows), ("cost", compute)]:
        pd.DataFrame(data).to_csv(out / (name + ".csv"), index=False, float_format="%.6f")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("scans", type=Path)
    p.add_argument("obs", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    run(a.scans, a.obs, a.output)
