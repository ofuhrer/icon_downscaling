#!/usr/bin/env python3
"""Rasterize an official Swiss polygon and metric border buffer on an exact HICAR grid."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import netCDF4
import numpy as np
from pyproj import Transformer
import shapely
from shapely.ops import transform

from archive_wind_climatology_output import HORIZONTAL, grid_digest, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model_output", type=Path)
    parser.add_argument("boundary_geojson", type=Path, help="Swiss territory only, RFC 7946")
    parser.add_argument("output", type=Path)
    parser.add_argument("--boundary-source", required=True)
    parser.add_argument("--buffer-m", type=float, default=5000)
    args = parser.parse_args()
    if not np.isfinite(args.buffer_m) or args.buffer_m < 0 or args.output.exists():
        parser.error("need a finite non-negative buffer and a new output file")
    boundary = json.loads(args.boundary_geojson.read_text())
    swiss = shapely.union_all([
        shapely.make_valid(shapely.geometry.shape(item["geometry"])) for item in boundary["features"]
    ])
    if swiss.is_empty or not swiss.is_valid or swiss.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError("expected a valid Swiss territory polygon")
    to_lv95 = Transformer.from_crs(4326, 2056, always_xy=True).transform
    swiss = transform(to_lv95, swiss)
    if not 4.0e10 < swiss.area < 4.3e10:
        raise ValueError("boundary area does not match Swiss territory")
    buffered = swiss.buffer(args.buffer_m)
    with netCDF4.Dataset(args.model_output) as model:
        lat, lon = model["lat"][:], model["lon"][:]
    x, y = to_lv95(lon, lat)
    keep = shapely.intersects_xy(buffered, x, y)
    if not 0 < np.count_nonzero(keep) < keep.size:
        raise ValueError("boundary and grid do not overlap as expected")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as stage:
        temp = Path(stage) / args.output.name
        with netCDF4.Dataset(temp, "w") as mask:
            for dim, length in zip(HORIZONTAL, keep.shape):
                mask.createDimension(dim, length)
            mask.createVariable("archive_mask", "i1", HORIZONTAL, zlib=True)[:] = keep
            mask.setncatts({
                "grid_sha256": grid_digest(lat, lon), "boundary_source": args.boundary_source,
                "boundary_geojson_sha256": sha256(args.boundary_geojson), "buffer_m": args.buffer_m,
            })
        temp.rename(args.output)


if __name__ == "__main__":
    main()
