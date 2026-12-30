"""Independent station sets for development of hybrid uncertainty estimates."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd

from .replay import save
from .operational import locate


def prepare(root):
    folder = root / "hybrid"
    with (
        np.load(root / "gg22/context.npz") as all_sites,
        np.load(root / "sek2020/annual-context.npz") as c,
        np.load(root / "sek2020/annual-target.npz") as test,
        np.load(root / "sek2020/grid.npz") as g,
        np.load(folder / "network20-ba07284/archive-mask.npz") as mask,
    ):
        train = all_sites["ids"][all_sites["train"]]
        targets = test["ids"]
        use = (test["smn"] | test["spn"]).astype(bool)
        ids = targets[use]
        np.testing.assert_array_equal(c["ids"], targets)
        np.testing.assert_array_equal(g["sites"], targets)
        context = c["context"]
        if (
            len(train) != 529
            or len(set(context) - set(train)) != 156
            or len(ids) != 48
            or set(targets) & (set(context) | set(train))
            or set(mask["context"]) - set(context)
        ):
            raise ValueError("wrong split")
        candidates = np.setdiff1d(context, np.union1d(train, mask["context"]))
        # The documented wind sensor and the GP metadata must agree on both days.
        m = pd.read_csv(folder / "installations.csv")
        metadata = pd.read_csv(folder / "stations_metadata.csv").set_index(
            "station", verify_integrity=True
        )
        m = m[
            m.nat_abbr.map(metadata.installation_id).eq(m.installation_id)
            & m.nat_abbr.isin(candidates)
            & (m.smn | m.spn)
            & m.height_ag.between(6, 15)
            & (m.since_date < "2020-02-11")
            & (m.till_date.fillna("2099") > "2020-07-16")
        ].set_index("nat_abbr", verify_integrity=True)
        meta = metadata.loc[m.index]
        dx, dy = m.e_coord - meta.x, m.n_coord - meta.y
        cal = meta[np.hypot(dx, dy) < 2]
        e = np.r_[g["sx"][use], cal.x]
        n = np.r_[g["sy"][use], cal.y]
        names = np.r_[ids, cal.index.to_numpy(dtype=str)]
        if (
            len(names) <= len(ids)
            or set(names) & (set(mask["context"]) | set(train))
            or len(set(names)) != len(names)
        ):
            raise ValueError("calibration leakage")
        i, edge_x = locate(np.arange(2474125, 2844000, 250), e)
        j, edge_y = locate(np.arange(1059125, 1324000, 250), n)
        if np.min([edge_x, edge_y]) < 5000 or len(set(zip(i, j))) != len(names):
            raise ValueError("edge or shared cell")
        ix = np.array([list(context).index(k) for k in names[len(ids) :]])
        tpi = c["TOPO_TPI_2000M"][0, np.r_[len(context) + np.flatnonzero(use), ix]]
        print(
            "conditioning candidates, validation subset, unused, calibration",
            len(context),
            len(set(context) - set(train)),
            len(candidates),
            len(ix),
        )
        save(
            Path("locations.npz"),
            ids=names,
            e=e,
            n=n,
            excluded=np.r_[targets, names[len(ids) :]],
            tpi=tpi,
            test=np.arange(len(names)) < len(ids),
        )
        for date in ["2020-02-11", "2020-07-15"]:
            h = int((np.datetime64(date) - np.datetime64("2020-01-01")) / np.timedelta64(1, "h"))
            hours = np.arange(1, 25) + h
            np.testing.assert_array_equal(c["t"][hours - 1], hours)
            np.testing.assert_array_equal(test["t"][hours - 1], hours)
            obs = np.column_stack((test["obs"][hours - 1][:, use], c["y"][hours - 1][:, ix]))
            for label, sub in [
                ("calibration", obs[:, len(ids) :]),
                ("evaluation", obs[:, : len(ids)]),
            ]:
                z = tpi[len(ids) :] if label == "calibration" else tpi[: len(ids)]
                print(
                    date,
                    label,
                    "sites, valid pairs, high and low pairs",
                    np.isfinite(sub).any(0).sum(),
                    np.isfinite(sub).sum(),
                    np.isfinite(sub[:, z > 50]).sum(),
                    np.isfinite(sub[:, z < -50]).sum(),
                )
            save(
                Path(date + ".npz"),
                ids=names,
                obs=obs,
                ending_utc=np.datetime64("2020-01-01T00:00:00") + hours.astype("timedelta64[h]"),
            )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
