"""Matched plan views in the native 32 km HICAR projection, including the boundary blend."""

import argparse
import base64
import csv
import json
from pathlib import Path
import zlib

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
import matplotlib.patheffects as pe
import numpy as np
from pyproj import Transformer

DX = [250, 200, 100, 50]
HOURS = [15, 17, 20, 37]
CASES = [
    ("2 May", "14–15", "Southeastward flow", "The 14:39 scan shows persistent flow across the ridge."),
    (
        "2 May",
        "16–17",
        "Lee reversal",
        "At 16:39 the lidar measured a reversal of the downwind component.",
    ),
    ("2 May", "19–20", "Evening slowdown", "Winds near the crest weakened by the 19:09 scan."),
    (
        "3 May",
        "12–13",
        "Northwestward flow",
        "At 12:39 the incident flow opposed the simulated wind at the crest.",
    ),
]
INK = "#102b39"
MUTED = "#496374"
PALETTE = LinearSegmentedColormap.from_list(
    "alpine",
    [
        (0, "#181232"),
        (0.115, "#323a85"),
        (0.235, "#196da5"),
        (0.34, "#11969f"),
        (0.46, "#5bc7a4"),
        (0.59, "#c7e78e"),
        (0.713, "#ffe374"),
        (0.84, "#f99646"),
        (1, "#be303c"),
    ],
    N=256,
)


def geometry(crs):
    # Fit the LV95 conversion only over this small domain for offline inspection.
    # The static images use PROJ itself. Test the browser polynomial separately.
    tr = Transformer.from_crs(crs, 2056, always_xy=True)

    def basis(x, y):
        return np.stack(
            [x * 0 + 1, x, y, x * x, x * y, y * y, x * x * x, x * x * y, x * y * y, y * y * y],
            axis=-1,
        )

    def coordinates(n):
        a = np.linspace(-1, 1, n)
        x, y = np.meshgrid(a, a)
        return basis(x, y).reshape(-1, 10), np.array(
            tr.transform(x.ravel() * 16000, y.ravel() * 16000)
        ).T

    coef = np.linalg.lstsq(*coordinates(17), rcond=None)[0]
    b, truth = coordinates(146)
    err = np.max(np.linalg.norm(b @ coef - truth, axis=1))
    if err > 0.1:
        raise ValueError(f"LV95 fit error {err} m")
    print(f"Maximum checked projection error {err:.4f} m")
    t = Transformer.from_crs(2056, crs, always_xy=True)
    with np.load("context.npz") as c:
        marks = [["Gaudergrat", 0, 0]]
        for key, name in [("DAV", "Davos"), ("ARO", "Arosa"), ("SLFKL2", "Madrisa")]:
            i = list(c["ids"]).index(key)
            marks.append([name, *t.transform(c["x"][i], c["y"][i])])
    return tr, coef.tolist(), marks


def pack(a):
    assert np.isfinite(a).all() and a.min() >= 0 and a.max() < 65
    return base64.b64encode(zlib.compress(np.rint(a * 1000).astype("<u2").tobytes(), 6)).decode()


def load_fields(dx, cores):
    h = np.load(f"speed-{dx}.npz")
    m = np.load(f"mlwind-{dx}-domain.npz")
    assert Path(f"mlwind-{dx}-domain.ready").exists()
    np.testing.assert_array_equal(m["t"], 20448 + np.array(HOURS))
    np.testing.assert_array_equal(h["hours"], HOURS)
    np.testing.assert_array_equal(h["axis"], np.arange(-16000, 16001, dx))
    # Reproduce the archived central fields, including all overlapping times.
    with np.load(next(cores.glob(f"core-{int(h['job'])}-*.npz"))) as core:
        assert core["model"] == h["revision"]
        j = np.searchsorted(h["axis"], core["axis8"])
        s = np.hypot(core["u10"], core["v10"])
        for idx, hour in enumerate(HOURS):
            i = hour * 12
            expected = ((s[i] + s[i - 12]) * 0.5 + s[i - 11 : i].sum(0)) / 12
            np.testing.assert_allclose(h["speed"][idx][np.ix_(j, j)], expected, atol=1e-6)
        crs = str(core["crs"])
    x, y = np.unique(m["x"]), np.unique(m["y"])
    assert (np.diff(x) == dx).all() and (np.diff(y) == dx).all()
    np.testing.assert_array_equal(
        np.meshgrid(x, y), [m["x"].reshape(len(y), -1), m["y"].reshape(len(y), -1)]
    )
    with np.load(cores / f"mlwind-{dx}.npz") as old:
        n = (4000 // dx) ** 2
        ix = np.searchsorted(x, old["x"][:n]) + len(x) * np.searchsorted(y, old["y"][:n])
        for k in ["full", "withheld"]:
            np.testing.assert_allclose(m[k][:, ix], old[k][HOURS, :n], atol=0.0001)
    arrays = [h["speed"]] + [
        m[k].reshape(4, len(y), len(x)) for k in ["delivered" if dx == 250 else "full", "withheld"]
    ]
    return crs, arrays, [x[0] - dx / 2, y[0] - dx / 2]


def panels(dest, fields, marks, page, pdf):
    date, window, title, comment = CASES[page]
    fig = plt.figure(figsize=(16, 10.05), facecolor="white")

    def label(x, y, t, **kw):
        fig.text(x, y, t, color=kw.pop("color", INK), **kw)

    label(
        0.04,
        0.948,
        "GAUDERGRAT    /    10 M WIND SPEED                                      MAY 2022     •     %02d / 04"
        % (page + 1),
        size=10,
        weight="bold",
        color="#046a6b",
    )
    label(0.04, 0.894, title, size=23, weight="bold")
    label(0.04, 0.857, date + "  ·  " + window + " UTC     /     " + comment, size=11, color=MUTED)
    label(0.675, 0.948, "Hourly mean speed   (m/s)", size=11, weight="bold")
    bar = fig.add_axes([0.675, 0.904, 0.285, 0.021])
    bar.imshow(np.arange(256)[None, :], aspect="auto", cmap=PALETTE, extent=[0, 6, 0, 1])
    bar.set_xticks(range(7), [0, 1, 2, 3, 4, 5, "6+"])
    bar.tick_params(length=0, pad=5, colors=MUTED, labelsize=10)
    bar.set_yticks([])
    bar.spines[:].set_visible(False)
    for col, dx in enumerate(DX):
        left = 0.095 + col * 0.22
        label(left + 0.105, 0.811, f"{dx} m", size=14, weight="bold", ha="center")
        for row, bot in enumerate([0.465, 0.102]):
            ax = fig.add_axes([left, bot, 0.21, 0.21 * 16 / 10.05])
            ax.imshow(
                fields[dx][row][page],
                cmap=PALETTE,
                vmin=0,
                vmax=6,
                origin="lower",
                extent=(-16, 16, -16, 16),
                interpolation="nearest",
            )
            ax.set_axis_off()
            ax.scatter(0, 0, marker="^", s=44, facecolor="white", edgecolor=INK, lw=1.1, zorder=5)
            if col == 0:
                label(
                    0.053,
                    bot + 0.167,
                    ["HICAR", "MLWind"][row],
                    size=16,
                    ha="center",
                    va="center",
                    rotation=90,
                    weight="bold",
                )
                for name, x, y in marks[1:]:
                    ax.scatter(x / 1e3, y / 1e3, facecolor="white", edgecolor=INK, s=16)
                    ax.annotate(
                        name,
                        (x / 1e3, y / 1e3),
                        xytext=(4, 1),
                        textcoords="offset points",
                        color="white",
                        fontsize=8.5,
                        weight="bold",
                        path_effects=[pe.withStroke(linewidth=2.3, foreground=INK)],
                    )
                ax.plot(
                    [-14, -9],
                    [-14, -14],
                    color="white",
                    lw=2,
                    path_effects=[pe.withStroke(linewidth=3.6, foreground=INK)],
                )
                ax.text(
                    -11.5,
                    -13.2,
                    "5 km",
                    ha="center",
                    color="white",
                    size=8,
                    weight="bold",
                    path_effects=[pe.withStroke(linewidth=2.3, foreground=INK)],
                )
    label(
        0.04,
        0.055,
        "▲  Gaudergrat     ·     North up     ·     32 × 32 km per map     ·     HICAR terrain blends over the outer 8 km. Its 50 m run uses an experimental projection correction.",
        size=10,
    )
    label(
        0.04,
        0.025,
        "MLWind uses the full station network. The 250 m field is SEK’s delivered WmeanH. Finer grids use new predictions from the frozen model. Lidar notes describe individual scans.",
        size=9.5,
        color=MUTED,
    )
    pdf.savefig(fig, dpi=1280 / (0.21 * 16))
    stem = f"May{date[0]}-{window[:2]}-{window[-2:]}UTC"
    fig.savefig(dest / f"{stem}.png", dpi=250)
    if page == 0:
        fig.savefig(dest / "Overview.png", dpi=106)
    plt.close(fig)


def build(dest, cores):
    dest.mkdir(exist_ok=True, parents=True)
    fields, items, stats = {}, {}, []
    # Pixel centres at 25 m. Nearest native cell, never smooth speed across cells.
    axis = np.arange(-16000, 16000, 25, dtype=float) + 12.5
    for dx in DX:
        crs, arrays, origin = load_fields(dx, cores)
        if dx == 250:
            projection = crs
            tr, coef, marks = geometry(crs)
            e, n = tr.transform(*np.meshgrid(axis, axis))
        assert crs == projection
        fields[dx] = []
        items[dx] = dict(
            base=origin, shape=[a.shape[1:] for a in arrays], data=[pack(a) for a in arrays]
        )
        for k, (name, a) in enumerate(zip(["HICAR", "MLWind full", "MLWind withheld"], arrays)):
            if k == 0:
                u = (axis + 16000 + dx / 2) // dx
                i, j = np.meshgrid(u.astype(int), u.astype(int))
            else:
                i, j = [np.floor((v - o) / dx).astype(int) for v, o in zip([e, n], origin)]
            assert 0 <= i.min() <= i.max() < a.shape[2] and 0 <= j.min() <= j.max() < a.shape[1]
            pixels = a[:, j, i]
            if k < 2:
                fields[dx].append(pixels)
            for t, frame in enumerate(pixels):
                stats.append(
                    [
                        CASES[t][0],
                        CASES[t][1],
                        name,
                        dx,
                        *[
                            round(float(f), 4)
                            for f in (
                                frame.mean(dtype=float),
                                np.quantile(frame, 0.95),
                                frame.max(),
                                100 * np.mean(frame >= 4),
                            )
                        ],
                    ]
                )
        print(dx, "checked", flush=True)
    with (dest / "Area-statistics.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "date_2022",
                "hour_UTC",
                "source",
                "spacing_m",
                "mean_ms",
                "p95_ms",
                "max_ms",
                "pct_at_least_4_ms",
            ]
        )
        w.writerows(stats)
    with PdfPages(dest / "Gaudergrat-32km.pdf") as pdf:
        for t in range(4):
            panels(dest, fields, marks, t, pdf)
    template = Path(__file__).with_name("snapshots.html")
    colors = {
        k: (c(np.linspace(0, 1, 256))[:, :3] * 255).round().astype(int).tolist()
        for k, c in [
            ("Alpine", PALETTE),
            ("Viridis", plt.cm.viridis),
            ("Inferno", plt.cm.inferno),
            ("Turbo", plt.cm.turbo),
        ]
    }
    data = dict(grids=items, cases=CASES, marks=marks, coef=coef, colors=colors)
    if template.exists():
        (dest / "Explore.html").write_text(
            template.read_text().replace("__DATA__", json.dumps(data, separators=(",", ":")))
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("cores", type=Path)
    args = parser.parse_args()
    build(args.output, args.cores)
