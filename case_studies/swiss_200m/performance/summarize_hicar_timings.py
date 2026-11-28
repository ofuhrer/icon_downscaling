#!/usr/bin/env python3
"""Summarize HICAR timing tables from successful model logs."""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import statistics


TIMING = re.compile(
    r"\s*([^:]+):\s+([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*$"
)
KEYS = {
    "total",
    "init",
    "input",
    "output",
    "physics",
    "microphysics",
    "advection",
    "radiation",
    "LSM",
    "PBL",
    "forcing",
    "wind bal",
    "halo-exchange(send)",
    "halo-exchange(retrieve)",
    "halo-exchange(wait)",
    "winds",
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    rows: list[dict[str, object]] = []
    for path in sorted(args.root.glob("*/*/attempt-*/model.out")):
        contents = path.read_text(errors="replace")
        if "Simulation completed successfully!" not in contents:
            continue
        row: dict[str, object] = {
            "event": path.parts[-4],
            "segment": path.parts[-3].split("_")[0],
        }
        for line in contents.splitlines():
            match = TIMING.match(line)
            if match and match.group(1).strip() in KEYS:
                row[match.group(1).strip()] = tuple(map(float, match.groups()[1:]))
        if "total" in row:
            rows.append(row)

    print(
        "event segment total radiation rad_share rad_rank_spread "
        "advection adv_share adv_rank_spread halo_wait output total_rank_spread"
    )
    for row in rows:
        total = row["total"][0]  # type: ignore[index]
        radiation = row["radiation"][0]  # type: ignore[index]
        advection = row["advection"][0]  # type: ignore[index]
        radiation_rank_spread = row["radiation"][2] - row["radiation"][1]  # type: ignore[index]
        advection_rank_spread = row["advection"][2] - row["advection"][1]  # type: ignore[index]
        rank_spread = row["total"][2] - row["total"][1]  # type: ignore[index]
        print(
            row["event"],
            row["segment"],
            f"{total:.3f}",
            f"{radiation:.3f}",
            f"{100 * radiation / total:.2f}",
            f"{radiation_rank_spread:.3f}",
            f"{advection:.3f}",
            f"{100 * advection / total:.2f}",
            f"{advection_rank_spread:.3f}",
            f"{row['halo-exchange(wait)'][0]:.3f}",  # type: ignore[index]
            f"{row['output'][0]:.3f}",  # type: ignore[index]
            f"{rank_spread:.3f}",
        )

    print("summary metric median min max")
    for key in ("total", "radiation", "advection", "halo-exchange(wait)", "output"):
        values = [row[key][0] for row in rows]  # type: ignore[index]
        print(key, f"{statistics.median(values):.3f}", f"{min(values):.3f}", f"{max(values):.3f}")
    shares = [100 * row["radiation"][0] / row["total"][0] for row in rows]  # type: ignore[index]
    print(
        "radiation_share",
        f"{statistics.median(shares):.2f}",
        f"{min(shares):.2f}",
        f"{max(shares):.2f}",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
