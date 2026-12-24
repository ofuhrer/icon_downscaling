"""Extract on a CPU allocation and plot the 509 m activation check locally."""
from pathlib import Path
import re
import sys

import numpy as np


def extract(run, path):
    from netCDF4 import Dataset
    from nest500 import CHILD, require

    require((run / "FINISHED").is_dir(), "incomplete integration")
    log = (run / "icon.log").read_text(encoding="latin1")
    data = {}
    for dom, count in [(1, 720), (2, 1080)]:
        pressure = np.array([float(s) for s in re.findall(
            rf"average \|dPS/dt\| = +([\d.]+) Pa/s in domain  {dom}", log)])
        require(len(pressure) == count, (dom, len(pressure)))
        data[f"p{dom}"] = pressure
        print(dom, "peak", pressure.max(), "median final 10 min", np.median(pressure[-count//(12 if dom == 1 else 9):]))
    with Dataset(run / CHILD) as grid, Dataset(run / "out/child_00004000.nc") as d:
        require(d.uuidOfHGrid.lower() == grid.uuidOfHGrid.lower(), "grid identity")
        lon, lat = np.degrees(grid["clon"][:]), np.degrees(grid["clat"][:])
        x = 111.2 * (lon - 9.797038053) * np.cos(np.radians(46.856781515))
        y = 111.2 * (lat - 46.856781515)
        sel = (np.abs(x) < 9) & (np.abs(y) < 9)
        data.update(x=x[sel], y=y[sel], z=d["HSURF"][:][sel], snow=d["H_SNOW"][0][sel])
        near = np.hypot(x, y) < 5
        print("within 5 km", near.sum(), "snow", np.count_nonzero(d["H_SNOW"][0][near]),
              "nearest snow m", d["H_SNOW"][0, np.hypot(x,y).argmin()])
    np.savez(path, **{k: np.asarray(v) for k,v in data.items()})


def plot(path, target):
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    ink, teal, red = "#153646", "#067b79", "#bd4a23"
    with np.load(path) as d:
        fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.4), gridspec_kw={"width_ratios":[1,1.5]})
        fig.subplots_adjust(left=.069, right=.965, top=.745, bottom=.23, wspace=.29)
        fig.text(.065,.902,"Gaudergrat  /  First 90 minutes of the 509 m nest",
                 color=ink, fontsize=19, weight="bold")
        fig.text(.066,.84,"2 May 2022 UTC    ·    REA-L-CH1    ·    One-way nesting    ·    Time-varying SST and sea ice",
                 color=ink, fontsize=11)
        cmap = LinearSegmentedColormap.from_list("alps", ["#183f4a","#398583","#b6c99a","#d3b48e","#f9f6eb"])
        z = a.tricontourf(d["x"],d["y"],d["z"],levels=np.arange(1000,3501,100), cmap=cmap, extend="both")
        a.tricontour(d["x"],d["y"],d["z"],levels=[1500,2000,2500,3000],linewidths=.45,colors=ink,alpha=.6)
        a.scatter(0,0,marker="*",s=170,c=red,edgecolor="white",linewidth=1.2,zorder=3)
        a.set(xlim=(-8,8),ylim=(-8,8),aspect="equal", xlabel="East of centre (km)", ylabel="North of centre (km)",xticks=[-8,-4,0,4,8],yticks=[-8,-4,0,4,8])
        a.set_title("Model terrain around the nest centre",loc="left",fontsize=11,weight="bold",color=ink,pad=10)
        cb = fig.colorbar(z, cax=a.inset_axes([0,-.225,1,.04]), orientation="horizontal", ticks=[1000,1500,2000,2500,3000,3500])
        cb.ax.tick_params(labelsize=8)
        cb.set_label("Height above sea level (m)",size=9)
        b.semilogy(np.arange(1,721)/6,d["p1"],color=teal,lw=1.5,label="D01   1,018 m")
        b.semilogy(30+np.arange(1,1081)/12,d["p2"],color=red,lw=1.6,label="D02      509 m")
        b.axvline(30,ls=":",lw=.9,color=ink)
        b.text(33,2.45,f"Activation peak   {d['p2'].max():.2f} Pa/s",fontsize=10,color=red)
        b.set(xlim=(0,120),ylim=(.004,6),xticks=[0,30,60,90,120],
              xticklabels=["00:00","00:30","01:00","01:30","02:00"],ylabel="Mean |dPS/dt|  (Pa/s, log scale)")
        b.set_title("Domain-mean absolute surface pressure tendency",loc="left",fontsize=11,weight="bold",color=ink,pad=10)
        b.grid(axis="y",which="major",alpha=.25)
        b.legend(frameon=False,loc="upper right",fontsize=9)
        b.text(0,-.235,"D02 is initialized from D01 after the 10-minute snow analysis.\nThe pressure adjustment alone does not establish wind spin-up.",transform=b.transAxes,fontsize=10,color=ink,va="top")
        for ax in (a,b):
            ax.spines[["top","right"]].set_visible(False)
            ax.tick_params(colors=ink,labelsize=9)
        fig.savefig(target,dpi=155)


if __name__ == "__main__":
    {"extract":extract,"plot":plot}[sys.argv[1]](Path(sys.argv[2]),Path(sys.argv[3]))
