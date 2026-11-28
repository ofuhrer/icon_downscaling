#!/usr/bin/env python3
"""Summarize the exact spatial differences in one NetCDF time slice."""

import argparse
import json

import numpy as np
from netCDF4 import Dataset


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("left")
    parser.add_argument("right")
    parser.add_argument("variable")
    parser.add_argument("--time-index", type=int, required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    with Dataset(args.left) as left_file, Dataset(args.right) as right_file:
        left = np.ma.asarray(left_file.variables[args.variable][args.time_index]).squeeze()
        right = np.ma.asarray(right_file.variables[args.variable][args.time_index]).squeeze()

    if left.shape != right.shape or left.ndim != 2:
        raise ValueError(f"expected matching 2-D slices, got {left.shape} and {right.shape}")

    left_data = np.asarray(left.data)
    right_data = np.asarray(right.data)
    # NaNs compare unequal numerically even when their payloads are identical, so use
    # an exact payload comparison in addition to the encoded missing-value mask.
    mask = np.ma.getmaskarray(left) != np.ma.getmaskarray(right)
    mask |= np.any(
        left_data.view(np.uint8).reshape(left.shape + (left_data.dtype.itemsize,))
        != right_data.view(np.uint8).reshape(right.shape + (right_data.dtype.itemsize,)),
        axis=-1,
    )

    rows, cols = np.nonzero(mask)
    difference = np.abs(left_data.astype(np.float64) - right_data.astype(np.float64))
    row_counts = np.bincount(rows, minlength=left.shape[0])
    col_counts = np.bincount(cols, minlength=left.shape[1])
    top_rows = np.argsort(row_counts)[::-1]
    top_cols = np.argsort(col_counts)[::-1]
    report = {
        "variable": args.variable,
        "time_index": args.time_index,
        "shape": list(left.shape),
        "different_elements": int(mask.sum()),
        "maximum_absolute_difference": float(np.nanmax(difference[mask])) if mask.any() else 0.0,
        "bounding_box": None
        if not mask.any()
        else {"row": [int(rows.min()), int(rows.max())], "column": [int(cols.min()), int(cols.max())]},
        "unique_rows": int(np.unique(rows).size),
        "unique_columns": int(np.unique(cols).size),
        "top_rows": [[int(i), int(row_counts[i])] for i in top_rows[:20] if row_counts[i]],
        "top_columns": [[int(i), int(col_counts[i])] for i in top_cols[:20] if col_counts[i]],
        "samples": [
            {
                "row": int(row),
                "column": int(col),
                "left": float(left_data[row, col]),
                "right": float(right_data[row, col]),
                "absolute_difference": float(difference[row, col]),
            }
            for row, col in zip(rows[:40], cols[:40])
        ],
    }
    with open(args.output, "w", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, sort_keys=True)
        stream.write("\n")


if __name__ == "__main__":
    main()
