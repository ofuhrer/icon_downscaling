"""Preflight evaluation years using dates, mast metadata and reporting flags only."""

from pathlib import Path
import sys
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

from .produce import digest
from .replay import save


def annual_sets(ends, usable):
    """Classify completeness by start month of the measured interval."""
    month = (ends - np.timedelta64(1, "h")).astype("datetime64[M]")
    months, counts = np.unique(month, return_counts=True)
    if len(months) != 12 or not np.all(np.diff(months) == np.timedelta64(1, "M")):
        raise ValueError("expected 12 consecutive months")
    fraction = np.stack([usable[month == m].sum(0) / n for m, n in zip(months, counts)])
    return usable.mean(0) >= 0.90, (fraction >= 0.90).all(0), fraction


def run(root, year):
    if year not in (2019, 2020, 2023):
        raise ValueError("unexpected year")
    h = root / "hybrid"
    reserve = h / f"reserve-19851ae/split-{year}.npz"
    flags = h / "network20-ba07284/archive-mask.npz"
    month = h / f"calendar-0494f83/months/{year}-01.npz"
    metadata = h / "stations_metadata.csv"
    installs = h / "installations.csv"
    with (
        np.load(reserve) as plan,
        np.load(flags) as screen,
        np.load(month) as package,
        np.load(root / "sek2020/grid.npz") as geo,
    ):
        ids = plan["ids"]
        context = screen["context"]
        np.testing.assert_array_equal(context, package["ids"])
        np.testing.assert_array_equal(geo["sites"], package["excluded"])
        if (
            not set(ids) <= set(package["excluded"])
            or set(context) & set(package["excluded"])
            or package["mask_sha"] != digest(flags)
        ):
            raise ValueError("invalid station exclusions")
        ends = np.datetime64("2020-01-01T00") + plan["hour"].astype("timedelta64[h]")
        expected = np.arange(
            np.datetime64(f"{year}-01-01T00"),
            np.datetime64(f"{year + 1}-01-01T00"),
            np.timedelta64(1, "h"),
        ) + np.timedelta64(1, "h")
        np.testing.assert_array_equal(ends, expected)
        mask = plan["with_margin"]
        margin = {2019: 0, 2020: 2, 2023: 2}[year]
        np.testing.assert_array_equal(mask, np.arange(len(ends)) < len(ends) - margin)
        rows = np.searchsorted(screen["ending"], ends)
        np.testing.assert_array_equal(screen["ending"][rows], ends)
        reports = screen["active"][rows]
        avail = plan["available"]
        meta = pd.read_csv(metadata).set_index("station").loc[ids]
        m = pd.read_csv(installs)
        # Some installation IDs repeat with different validity windows.
        m = m[
            (m.till_date.fillna("2100") >= str(year))
            & (m.since_date < str(year + 1) + "-01-02")
            & m.installation_id.isin(meta.installation_id)
        ]
        dated = m.set_index("installation_id", verify_integrity=True).loc[meta.installation_id]
        for key, other in [
            ("nat_abbr", meta.index),
            ("height_ag", meta.height_above_ground),
            ("height_on_roof", meta.height_on_roof),
            ("e_coord", meta.x),
            ("n_coord", meta.y),
        ]:
            np.testing.assert_array_equal(dated[key].to_numpy(), np.array(other))
        valid = (ends[:, None] >= meta.since_date.to_numpy(dtype="datetime64[s]")) & (
            ends[:, None] <= meta.till_date.to_numpy(dtype="datetime64[s]")
        )
        day = ends.astype("datetime64[D]")[:, None]
        valid &= (day > dated.since_date.to_numpy(dtype="datetime64[D]")) & (
            day < dated.till_date.fillna("2100").to_numpy(dtype="datetime64[D]")
        )
        good = mask[:, None] & valid & avail
        annual, balanced, fraction = annual_sets(ends, good)
        ground = (meta.height_above_ground.eq(10) & meta.height_on_roof.eq(0)).to_numpy()
        smn = meta.smn.to_numpy()
        dist = cdist(meta[["x", "y"]].to_numpy(), np.c_[package["x"], package["north"]])
        buffered = dist.min(axis=0) >= 10000
        np.testing.assert_array_equal(buffered, np.isin(context, plan["context"]))
        count = reports[:, buffered].sum(1)
        if count[mask].min() < 10:
            raise ValueError("insufficient buffered reports")
        print(
            year,
            "eligible hours, available, dated, sites with reports",
            mask.sum(),
            avail[mask].sum(),
            good.sum(),
            good.any(0).sum(),
        )
        print(
            "buffer, count range, targets near network",
            buffered.sum(),
            count[mask].min(),
            count[mask].max(),
            (dist.min(1) < 10000).sum(),
        )
        for name, g in [
            ("all", np.ones(len(ids), bool)),
            ("10m", ground),
            ("SMN", smn),
            ("10m SMN", ground & smn),
        ]:
            print(
                name,
                "sites, annual90, every_month90, pairs",
                g.sum(),
                (g & annual).sum(),
                (g & balanced).sum(),
                good[:, g].sum(),
            )
        print("below annual90", ids[~annual], "below monthly90", ids[~balanced])
        save(
            Path(f"plan-{year}.npz"),
            ending_utc=ends,
            ids=ids,
            good=good,
            margin=mask,
            ground=ground,
            smn=smn,
            annual=annual,
            balanced=balanced,
            monthly=fraction,
            context=context,
            buffered=buffered,
            count=count,
            inputs=[digest(p) for p in [reserve, flags, month, metadata, installs]],
        )


if __name__ == "__main__":
    run(Path(sys.argv[1]), int(sys.argv[2]))
