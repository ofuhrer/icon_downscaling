"""Read station weather covariates for the two transfer years, without any target observations."""

from pathlib import Path
import sys

import numpy as np

from .daily import sealed
from .holdout import station_values
from .point_year import selection
from .produce import digest
from .publish import write_text
from .replay import save
from .splits import axis

FIELDS = (
    "WSPEED_10M_AV",
    "U_10M_AV",
    "V_10M_AV",
    "U_ml71",
    "V_ml71",
    "WSPEED_ml71",
    "SX_500M_10M",
)
POINTS = {
    2019: ("6033949", "f8ef4244be5a5c1f11072c655e071361bde944b4c27ca693a4582343253cd869"),
    2023: ("6034530", "5a4071bea8f806437331fee03ee1253375c07ca6059318f4873cd4c66f4451d2"),
}


def collect(h, year):
    from analysis.wind2020.extract import B, chunk

    job, sha = POINTS[year]
    point = sealed(h / ("point_year-" + job), "sample")
    if digest(point) != sha:
        raise ValueError("wrong year reference")
    with np.load(point) as f:
        ids, ends = f["ids"], f["ending_utc"]
        full = np.arange(f"{year}-01-01T01", f"{year + 1}-01-01T01", dtype="datetime64[h]")
        np.testing.assert_array_equal(ends, full[np.concatenate(selection(full, "year", year))])
        folder = B / "stations/x.zarr"
        stations = chunk(folder, "station")
        t = axis(folder, chunk)
        if len(np.unique(stations)) != len(stations) or np.any(np.diff(t) <= 0):
            raise ValueError("ambiguous station or time")
        cols = np.array([list(stations).index(k) for k in ids])
        requested = (ends - np.datetime64("2020-01-01T00")) // np.timedelta64(1, "h")
        rows = np.searchsorted(t, requested)
        np.testing.assert_array_equal(t[rows], requested)
        data = {k: station_values(folder, "NWP_" + k, chunk, rows, cols) for k in FIELDS}
        np.testing.assert_array_equal(data["WSPEED_10M_AV"], f["station_rea"])
        if len(ids) != 48 or any(not np.isfinite(x).all() for x in data.values()):
            raise ValueError("missing predictors")
    name = Path(f"flow{year}.npz")
    save(name, ids=ids, ending=ends, reference=sha, **data)
    write_text(name.with_suffix(".sha256"), digest(name) + "  " + name.name + "\n")
    print(year, len(ends), digest(name), flush=True)


if __name__ == "__main__":
    for y in POINTS:
        collect(Path(sys.argv[1]), y)
