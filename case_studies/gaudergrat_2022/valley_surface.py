"""Sample the native REA-L diagnostic, which is independent of the forcing file format."""

from datetime import datetime
from pathlib import Path
import sys

import eccodes as ec
import numpy as np

start = datetime(2022, 5, 2)
ix = np.load("native.npz")["nearest"]
records = {}
for path in sys.argv[1:]:
    with open(path, "rb") as stream:
        while (g := ec.codes_grib_new_from_file(stream)) is not None:
            try:

                def field(k):
                    return ec.codes_get(g, k)

                t = datetime.strptime(
                    f"{field('validityDate')}{field('validityTime'):04d}", "%Y%m%d%H%M"
                )
                minutes = int((t - start).total_seconds() / 60)
                assert field("uuidOfHGrid") == "17643da2574959b644d254a3cd6e2bc0"
                assert field("dataDate") == int(t.strftime("%Y%m%d")) and field("dataTime") == 0
                assert field("stepType") == "instant" and field("units") == "m s-1"
                assert field("numberOfPoints") == 1147980 and field("numberOfMissing") == 0
                name = field("shortName")
                assert field("paramId") == {"U_10M": 500027, "V_10M": 500029}[name]
                assert (minutes, name) not in records
                records[minutes, name] = ec.codes_get_values(g)[ix].astype("f4")
            finally:
                ec.codes_release(g)

times = np.arange(0, 41 * 60 + 1, 10)
assert len(records) == len(times) * 2
uv = np.stack([[records[t, k] for k in ("U_10M", "V_10M")] for t in times])
assert np.isfinite(uv).all()
np.savez_compressed("surface.part.npz", minutes=times, uv=uv)
np.testing.assert_array_equal(np.load("surface.part.npz")["uv"], uv)
Path("surface.part.npz").rename("surface.npz")
print("Validated native surface", uv.shape, uv.min(), uv.max())
