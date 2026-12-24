"""Analytic checks for the Gaudergrat observation operator (run from case root)."""
import numpy as np
import pandas as pd
from pyproj import Transformer

from native_flow import unit
from rea780.nested_beam import interpolate


def test_affine():
    # Sloping columns and an off-axis, elevated beam exercise all components.
    e, n = 2779824, 1192219
    x, y = np.array([0., 300., 0.]), np.array([0., 0., 300.])
    lon, lat = Transformer.from_crs(2056, 4326, always_xy=True).transform(e+x, n+y)
    z = 2100. + .4*x + .2*y + np.array([0., 20., 100., 250., 500.])[:, None]
    d = dict(lon=lon, lat=lat, core=np.arange(3), time=np.array([0, 300]), HHL=z)
    for j, k in enumerate("UVW", 1):
        levels = z if k == "W" else .5 * (z[1:] + z[:-1])
        d[k] = j*(.01*x + .02*y + .03*(levels-2100) + .04*d["time"][:, None, None])
    g = pd.DataFrame(dict(e=e+75., n=n+50., z=[2300., 2140., 2600.],
                          e0=e+720., n0=n-320., z0=2260., terrain=2180.))
    out = interpolate(d, g, np.full(3, 120.))
    assert out.asl_linear.isna().tolist() == [False, True, True]
    proj = unit(g)[0] @ [1, 2, 3]
    for field, height, time in (("asl_linear", 2300, 120), ("asl_nearest", 2300, 0),
                                ("agl_linear", 2260, 120)):
        ref = proj * (.75 + 1 + .03*(height-2100) + .04*time)
        np.testing.assert_allclose(out.loc[0, field], ref, atol=.001, rtol=0)


if __name__ == "__main__":
    test_affine()
