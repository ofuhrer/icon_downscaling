"""Replay 2020 with a sparse conditioning network. No 2005 values used as targets."""

from pathlib import Path
import argparse
import csv

import numpy as np


def sparse(source, corrected, dest):
    with corrected.open(newline="") as f:
        rows = csv.reader(f)
        names = next(rows)
        counts = np.zeros(len(names) - 3, int)
        for i, row in enumerate(rows):
            if i == 0:
                continue
            if i > 8760:
                break
            if (np.datetime64("2005-01-01T00") + np.timedelta64(i, "h")) != np.datetime64(
                f"{row[1][:4]}-{row[1][4:6]}-{row[1][6:8]}T{row[1][8:10]}:{row[1][10:]}"
            ):
                raise ValueError("unexpected 2005 time axis")
            counts += np.array([x not in ("NA", "") for x in row[3:]])
        if i < 8760:
            raise ValueError("missing 2005 data")
    keep = np.array(names[3:])[counts >= 0.9 * 8760]
    with np.load(source / "annual-context.npz") as data:
        nc = len(data["context"])
        ids = data["ids"]
        if set(ids) & set(data["context"]):
            raise ValueError("target in context")
        idx = np.flatnonzero(np.isin(data["context"], keep))
        if len(idx) < 2:
            raise ValueError("insufficient common stations")
        print("eligible", len(keep), "retained", len(idx))
        d = dict(context=data["context"][idx], ids=ids, y=data["y"][:, idx], t=data["t"])
        print(
            "hourly context min/mean",
            np.isfinite(d["y"]).sum(1).min(),
            np.isfinite(d["y"]).sum(1).mean(),
        )
        for k in data.files:
            if k not in d:
                a = data[k]
                d[k] = a if a.shape[1] == 1 else a[:, np.r_[idx, nc : nc + len(ids)]]
    dest.mkdir(exist_ok=False)
    np.savez(dest / "sparse-context.npz", **d)


def compare(source, dest):
    tgt = np.load(source / "annual-target.npz")
    base = np.load(source / "annual-context.npz")
    mask = (tgt["smn"] | tgt["spn"]).astype(bool)
    y = tgt["obs"][:, mask].astype(float)
    rea = tgt["rea"][:, mask]
    z = base["TOPO_TPI_2000M"][0, -len(mask) :][mask]
    np.testing.assert_array_equal(tgt["ids"], base["ids"])
    np.testing.assert_array_equal(tgt["t"], np.arange(1, 8785))
    for key, path in [("full", source / "annual-prod.npz"), ("sparse", dest / "sparse-prod.npz")]:
        p = np.load(path)
        for k in ["t", "ids"]:
            np.testing.assert_array_equal(tgt[k], p[k])
        ml = p["pred"][:, mask]
        for method, values in [("ml", ml), ("blend", 0.75 * ml + 0.25 * rea)]:
            if not np.isfinite(values).all():
                raise ValueError("bad prediction")
            for group, sel in [
                ("all", np.ones(len(z), bool)),
                ("TPI>50m", z > 50),
                ("TPI<-50m", z < -50),
            ]:
                if not sel.any():
                    continue
                err = (values - y)[:, sel]
                gt, pred = y[:, sel] > 8, values[:, sel] > 8
                print(
                    key,
                    method,
                    group,
                    sel.sum(),
                    "hourly MAE, annual MAE, CSI>8, mean wind",
                    *(
                        round(x, 4)
                        for x in [
                            np.nanmean(abs(err), axis=0).mean(),
                            abs(np.nanmean(err, axis=0)).mean(),
                            (gt & pred).sum() / ((gt | pred) & np.isfinite(err)).sum(),
                            np.nanmean(
                                np.where(np.isfinite(err), values[:, sel], np.nan), 0
                            ).mean(),
                        ]
                    ),
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--corrected", type=Path)
    args = p.parse_args()
    if args.corrected:
        sparse(args.source, args.corrected, args.dest)
    else:
        compare(args.source, args.dest)
