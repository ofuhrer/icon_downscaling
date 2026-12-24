"""Sample actual ICON surface heights on the case's fixed LV95 transect."""
from pathlib import Path
import sys

import numpy as np


def extract(run, ch1, target):
    from netCDF4 import Dataset
    from nest500 import CHILD, GRID_NAME, INNER, FINE, require

    require((run / "FINISHED").is_dir(), "integration unfinished")
    data = {}
    names = [GRID_NAME, CHILD, INNER] + ([FINE] if (run / FINE).exists() else [])
    for j, name in enumerate(names, 1):
        with Dataset(run / name) as grid:
            lon, lat = (np.degrees(grid[k][:].data) for k in ("clon", "clat"))
            uuid = grid.uuidOfHGrid.lower()
        if j == 1:
            z = np.load(ch1)
            require(uuid == "17643da2-5749-59b6-44d2-54a3cd6e2bc0", "CH1")
        else:
            file = {2: "child_00011000.nc", 3: "inner_00011000.nc", 4: "fine_00014000.nc"}[j]
            with Dataset(run / "out" / file) as nc:
                require(nc.uuidOfHGrid.lower() == uuid, file)
                z = nc["HSURF"][:].data
                np.testing.assert_allclose(nc["HHL"][-1], z, atol=1e-4, rtol=0)
        require(z.shape == lon.shape == lat.shape, name)
        sel = (abs(lon - 9.797038053) < 0.065) & (abs(lat - 46.856781515) < 0.045)
        data[f"d{j}"] = np.array([lon[sel], lat[sel], z[sel]])
        print(name, uuid, sel.sum(), z[sel].min(), z[sel].max())
    np.savez(target, **data)


def plot(source, dem, target):
    import matplotlib.pyplot as plt
    from PIL import Image
    from pyproj import Transformer
    from scipy.interpolate import LinearNDInterpolator

    transform = Transformer.from_crs(4326, 2056, always_xy=True)
    s = np.arange(-750, 751, 2)
    e, n = 2779824 - s * np.sqrt(.75), 1192219 + s * .5
    tile = np.asarray(Image.open(dem))
    assert tile.shape == (1500, 1500)
    profiles = {"swissALTI3D   2 m": tile[((1194000-n)/2).astype(int), ((e-2778000)/2).astype(int)]}
    with np.load(source) as d:
        for j, spacing in enumerate(["1,018", "509", "255", "127"][:len(d.files)], 1):
            lon, lat, z = d[f"d{j}"]
            x, y = transform.transform(lon, lat)
            h = LinearNDInterpolator(np.column_stack((x, y)), z)(e, n)
            assert np.isfinite(h).all()
            profiles[f"D0{j}   {spacing} m"] = h
    ink = "#132f3b"
    fig, ax = plt.subplots(figsize=(11.6, 5.7))
    fig.subplots_adjust(left=.09, right=.96, top=.76, bottom=.24)
    fig.text(.085, .906, "Gaudergrat  /  Ridge height at the lidar transect", color=ink,
             weight="bold", fontsize=18)
    fig.text(.086, .844, "2 May 2022    ·    ICON terrain after model initialization    ·    LV95 azimuth 300°",
             color=ink, fontsize=11)
    ax.axvspan(-270, 270, color="#edf3f4")
    ax.axvline(0, color="#7d9198", lw=.9, ls=":")
    ax.axhline(2306, color="#465768", lw=1.2, ls="--")
    ax.text(-745, 2311, "Horizontal lidar beam   2,306 m", fontsize=9, color="#465768")
    for (key, h), color in zip(profiles.items(), [ink, "#84819b", "#077d83", "#cb5826", "#2a5baf"]):
        ax.plot(s, h, color=color, lw=2.25, label=key)
        window = abs(s) <= 270
        print(key, "height at -270, 0, +270", h[np.isin(s, [-270, 0, 270])],
              "central peak", h[window].max(), "at", s[window][h[window].argmax()])
    ax.set(xlim=(-750, 750), ylim=(min(h.min() for h in profiles.values())-15, 2345),
           xticks=[-750, -500, -270, 0, 270, 500, 750], ylabel="Height above sea level (m)",
           xlabel="Distance from the study centre (m)    ·    SE to NW")
    ax.grid(axis="y", alpha=.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=ink)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.21), ncol=len(profiles), frameon=False, fontsize=9.5)
    fig.text(.09, .035, "ICON heights interpolated between cell centres. Shading marks ±270 m.   |   2019 swissALTI3D © swisstopo",
             fontsize=9, color=ink)
    fig.savefig(target, dpi=160)


def clearance(source, rays, target):
    """Compare model and DEM clearance at distinct valid RHE gates used for scoring."""
    import pandas as pd
    from pyproj import Transformer
    from scipy.interpolate import LinearNDInterpolator

    from gates import BINS, select

    transform = Transformer.from_crs(4326, 2056, always_xy=True)
    data = pd.read_csv(rays)
    g = data.query("shift == 0 and mode == 'RHE' and valid and abs(offset) < 315")
    assert g.accepted.all() and g.event.nunique() == 17
    assert g.groupby("gate").event.nunique().eq(17).all()
    g = g.drop_duplicates(["gate", "e", "n", "z", "terrain", "offset", "surface"]).copy()
    assert g.gate.is_unique and not g.duplicated(["e", "n"]).any()
    np.testing.assert_allclose(g.z, 2306)
    g["DEM"] = g.terrain
    with np.load(source) as grids:
        for j in range(1, 5):
            lon, lat, z = grids[f"d{j}"]
            x, y = transform.transform(lon, lat)
            g[f"D0{j}"] = LinearNDInterpolator(np.column_stack((x, y)), z)(g.e, g.n)
    np.testing.assert_allclose(g.D03, g.surface, atol=1e-4, rtol=0)
    rows = []
    for mid in [None, *BINS]:
        sub = g if mid is None else g[select(g, "RHE", mid)]
        for key in ["DEM", "D01", "D02", "D03", "D04"]:
            dz = sub[key] - sub.terrain
            agl = sub.z - sub[key]
            assert len(sub) and np.isfinite(agl).all()
            rows.append(dict(offset_m="all" if mid is None else mid, surface=key, gates=len(sub),
                             median_clearance_m=agl.median(), min_clearance_m=agl.min(),
                             below_10m=int((agl < 10).sum()), median_absolute_error_m=dz.abs().median(),
                             median_bias_m=dz.median()))
    summary = pd.DataFrame(rows)
    summary.to_csv(target, index=False)
    print(summary[summary.offset_m.isin(["all", 0])].round(2).to_string(index=False))


if __name__ == "__main__":
    {"extract": extract, "plot": plot, "clearance": clearance}[sys.argv[1]](*(Path(p) for p in sys.argv[2:]))
