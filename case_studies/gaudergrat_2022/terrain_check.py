"""Check the snapshot valley band against independent terrain and the native hourly fields."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from pyproj import Transformer
from scipy.signal import fftconvolve

from snapshots import CASES, DX, HOURS, INK, MUTED, PALETTE, load_fields


def index(start, step, v, size):
    i = np.floor((v - start) / step + 0.5).astype(int)
    assert i.min() >= 0 and i.max() < size
    return i


def sample(src, east, north):
    i, j = [index(a[0], a[1] - a[0], b, len(a)) for a, b in [(src["x"], east), (src["y"], north)]]
    return j, i


def position(z, radius):
    x = np.arange(-radius, radius + 1)
    kernel = (x[:, None] ** 2 + x**2 <= radius**2).astype(float)
    return z - fftconvolve(z, kernel / kernel.sum(), mode="same")


def describe(speed, tpi, axis):
    low, high = tpi < -100, tpi > 100
    cutoff = np.percentile(speed, 95)
    fast = speed >= cutoff
    i, j = np.unravel_index(speed.argmax(), speed.shape)
    return dict(
        low_pct=100 * low.mean(),
        high_pct=100 * high.mean(),
        low_mean_ms=speed[low].mean(),
        high_mean_ms=speed[high].mean(),
        p95_ms=cutoff,
        fast_pct=100 * fast.mean(),
        low_in_fast_pct=100 * low[fast].mean(),
        high_in_fast_pct=100 * high[fast].mean(),
        peak_ms=speed[i, j],
        peak_east_m=axis[j],
        peak_north_m=axis[i],
        peak_tpi_m=tpi[i, j],
    )


def plot(dest, axis, z, h, m, delivered):
    fig = plt.figure(figsize=(12, 9.4), facecolor="white")
    fig.text(
        0.065,
        0.946,
        "The bright band follows the valley north of Gaudergrat",
        color=INK,
        size=21,
        weight="bold",
    )
    fig.text(
        0.065,
        0.907,
        "2 May 2022    /    14–15 UTC      •      16 km interior, north up      •      Hourly mean wind at 10 m",
        color=MUTED,
        size=12,
    )
    for i, (name, f) in enumerate(
        zip(["Elevation (m)", "HICAR   ·   50 m", "MLWind   ·   50 m"], [z, h, m])
    ):
        left = 0.065 + i * 0.30
        ax = fig.add_axes([left, 0.485, 0.274, 0.350])
        ax.set_title(name, loc="left", color=INK, weight="bold", pad=8, fontsize=13)
        im = ax.imshow(
            f,
            origin="lower",
            extent=[-8.025, 8.025] * 2,
            cmap=PALETTE if i else "cividis",
            interpolation="nearest",
            clim=(0, 6) if i else (700, 2800),
        )
        ax.plot([0, 0], [0, 8], color=INK, lw=2.6)
        ax.plot([0, 0], [0, 8], color="white", lw=1.3, ls="--")
        for y, marker in [(0, "^"), (6, "o")]:
            ax.scatter(
                0, y, marker=marker, s=65, facecolor="white", edgecolor=INK, lw=1.5, zorder=5
            )
        ax.set_axis_off()
        if i != 1:
            bar = fig.colorbar(
                im,
                cax=fig.add_axes(
                    [left if not i else left - 0.30, 0.453, 0.263 if not i else 0.574, 0.013]
                ),
                orientation="horizontal",
            )
            bar.outline.set_visible(False)
            bar.set_ticks(
                range(7) if i else [700, 1400, 2100, 2800],
                labels=["0", "1", "2", "3", "4", "5", "6+ m/s"]
                if i
                else ["700", "1400", "2100", "2800"],
            )
            bar.ax.tick_params(length=0, colors=MUTED, labelsize=10)
    ax = fig.add_axes([0.10, 0.208, 0.839, 0.143])
    terrain = fig.add_axes([0.10, 0.092, 0.839, 0.099])
    fig.text(0.065, 0.375, "North from Gaudergrat", color=INK, weight="bold", size=13)
    k = axis.size // 2
    x = axis[k:] / 1000
    for a in [ax, terrain]:
        a.spines[:].set_visible(False)
        a.set_xlim(0, 8)
        a.tick_params(length=0, colors=MUTED, pad=6)
        a.grid(axis="y", color="#e0e7e9", lw=0.8)
        a.set_axisbelow(True)
        a.axvline(6, ls="--", color=MUTED, lw=1.1)
    ax.set_xticks([])
    ax.set_ylim(0, 6.4)
    ax.set_yticks([0, 2, 4, 6])
    ax.set_ylabel("m/s", rotation=0, labelpad=19, color=MUTED)
    for f, name, c, ls in [
        (h, "HICAR 50 m", "#1655aa", "-"),
        (m, "MLWind 50 m", "#c04b10", "-"),
        (delivered, "SEK 250 m", "#75355f", "--"),
    ]:
        line = f[k:, k]
        ax.plot(
            x,
            line,
            c=c,
            label=name,
            lw=2 if ls == "-" else 1.6,
            ls=ls,
            drawstyle="steps-mid" if ls == "--" else "default",
        )
        ax.scatter(6, line[120], c=c, edgecolors="white", s=58, zorder=4)
    ax.legend(ncol=3, loc="lower right", bbox_to_anchor=(1.02, 1.01), frameon=False, labelcolor=INK)
    terrain.fill_between(x, 600, z[k:, k], color="#c7d9d7")
    terrain.plot(x, z[k:, k], color="#355d65", lw=1.65)
    terrain.set_ylim(600, 2400)
    terrain.set_yticks([1000, 2000])
    terrain.set_ylabel("m ASL", rotation=0, labelpad=12, color=MUTED)
    terrain.set_xlabel("Distance north of Gaudergrat (km)", color=MUTED)
    terrain.text(
        6,
        1740,
        "Valley floor",
        ha="center",
        color=INK,
        bbox=dict(facecolor="white", edgecolor="none", pad=2),
    )
    fig.text(
        0.065,
        0.016,
        "Triangle = Gaudergrat     •     Circle = 6 km north     •     MLWind uses the full network. Both 50 m simulations are experimental.",
        size=10,
        color=MUTED,
    )
    fig.savefig(dest / "Terrain-check.png", dpi=185)
    plt.close(fig)


def save(dest, rows):
    with dest.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main(dest, cores):
    dest.mkdir(exist_ok=True, parents=True)
    axis = np.arange(-8000, 8001, 50)
    x, y = np.meshgrid(axis, axis)
    crs, _, _ = load_fields(50, cores)
    tr = Transformer.from_crs(crs, 2056, always_xy=True)
    east, north = tr.transform(x, y)
    d, g, c = [np.load(f"{f}.npz") for f in ("terrain", "grid", "context")]
    ij = sample(d, east, north)
    z = d["TOPO_DEM"][ij]
    zh = np.load("speed-50.npz")["topo"]
    np.testing.assert_array_equal(np.load("speed-50.npz")["axis"][160:-160], axis)
    for zz in (z, z[::-1], z.T, z[:, ::-1]):
        print(
            "DEM correlation, MAE",
            np.corrcoef(zh[160:-160, 160:-160].ravel(), zz.ravel())[0, 1],
            np.abs(zh[160:-160, 160:-160] - zz).mean(),
        )
    tpi = {r: position(zh, r // 50)[160:-160, 160:-160] for r in [500, 1000, 2000]}
    tpi["SEK"] = position(d["TOPO_DEM"], 20)[ij]
    # Use complete 1 km neighbourhoods inside the original terrain extraction.
    assert all(a.min() >= 20 and a.max() < len(d["x"]) - 20 for a in ij)
    jj, ii = sample(g, east, north)
    np.testing.assert_array_equal(c["t"][HOURS], g["t"][HOURS])
    sx, sy = tr.transform(c["x"], c["y"], direction="INVERSE")
    sites = np.where((abs(sx) < 16000) & (abs(sy) < 16000))[0]
    results, stations, profile = [], [], []
    for dx in DX:
        projection, (h, m, mw), origin = load_fields(dx, cores)
        assert projection == crs
        a = index(-16000, dx, axis, h.shape[-1])
        j, i = (
            index(origin[1] + dx / 2, dx, north, m.shape[-2]),
            index(origin[0] + dx / 2, dx, east, m.shape[-1]),
        )
        for t, hour in enumerate(HOURS):
            hh = h[t][np.ix_(a, a)]
            mm, ww = m[t, j, i], mw[t, j, i]
            when = " ".join(CASES[t][:2]) + " UTC"
            if dx == 250:
                np.testing.assert_array_equal(mm, g["delivered"][hour, jj, ii])
            for name, field in [
                ("HICAR", hh),
                ("SEK delivered" if dx == 250 else "MLWind full", mm),
                ("MLWind withheld", ww),
            ]:
                for r, p in tpi.items():
                    results.append(
                        dict(
                            time=when,
                            dx_m=dx,
                            product=name,
                            terrain="SEK" if r == "SEK" else "HICAR",
                            radius_m=1000 if r == "SEK" else r,
                            correlation_with_hicar=np.corrcoef(hh.ravel(), field.ravel())[0, 1],
                            **describe(field, p, axis),
                        )
                    )
            for k in sites:
                b, col = (
                    index(-16000, dx, sy[k], h.shape[-2]),
                    index(-16000, dx, sx[k], h.shape[-1]),
                )
                q, o = (
                    index(origin[1] + dx / 2, dx, c["y"][k], m.shape[-2]),
                    index(origin[0] + dx / 2, dx, c["x"][k], m.shape[-1]),
                )
                stations.append(
                    dict(
                        time=when,
                        dx_m=dx,
                        site=c["ids"][k],
                        east_m=sx[k],
                        north_m=sy[k],
                        height_m=c["height_above_ground"][k],
                        in_training=c["train"][k],
                        inside_exclusion=np.hypot(sx[k], sy[k]) < 15000,
                        obs_ms=c["obs"][hour, k],
                        hicar_ms=h[t, b, col],
                        mlwind_ms=m[t, q, o],
                        mlwind_exclusion_ms=mw[t, q, o],
                    )
                )
            if dx == 50:
                delivered = g["delivered"][hour, jj, ii]
                if not t:
                    plot(dest, axis, z, hh, mm, delivered)
                for k in range(160, 321):
                    pt = hour, jj[k, 160], ii[k, 160]
                    profile.append(
                        dict(
                            time=when,
                            north_m=axis[k],
                            sek_dem_m=z[k, 160],
                            hicar_dem_m=zh[160 + k, 320],
                            hicar_ms=hh[k, 160],
                            mlwind_ms=mm[k, 160],
                            mlwind_exclusion_ms=ww[k, 160],
                            sek250_ms=delivered[k, 160],
                            nwp_speed_ms=g["NWP_WSPEED_10M_AV"][pt],
                            nwp_u_ms=g["NWP_U_10M_AV"][pt],
                            nwp_v_ms=g["NWP_V_10M_AV"][pt],
                        )
                    )
    for key, rows in [
        ("Terrain-summary", results),
        ("North-profile", profile),
        ("Station-context", stations),
    ]:
        save(dest / f"{key}.csv", rows)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
