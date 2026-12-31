import numpy as np
import pytest
from scipy.spatial.distance import cdist

from hybrid_wind.terrain_support import K, NODATA, publish, ratio, reference
from hybrid_wind.produce import digest


def test_terrain_reference_excludes_self_and_is_invariant_to_units():
    x = np.random.default_rng(2).normal(size=(50, 3))
    x[0] = x[1]
    ref = reference(x)
    s = x.std(0)
    d = cdist(x / s, x / s)
    np.fill_diagonal(d, np.inf)
    expected = np.quantile(np.sort(d, axis=1)[:, K - 1], 0.9)
    np.testing.assert_allclose(ref[2], expected)
    q = np.array([[0.0, 0.1, 0.2], [100.0, 40.0, 10.0]])
    np.testing.assert_allclose(
        ratio(ref, q), np.sort(cdist(q / s, x / s), axis=1)[:, K - 1] / expected
    )
    scale = [0.01, 20.0, 1.0]
    np.testing.assert_array_equal(ratio(ref, q), ratio(reference(x * scale), q * scale))
    with pytest.raises(ValueError):
        ratio(ref, q * np.nan)
    with pytest.raises(ValueError):
        reference(np.ones((12, 3)))


def test_write_mask_and_lv95_axis_order(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    ref = reference(np.random.default_rng(9).normal(size=(30, 3)))
    x = np.array([2500125, 2500375, 2500625])
    y = np.array([1100125, 1100375])
    data = np.array([[0.5, 1.0, NODATA], [2.0, 3.0, 4.0]], dtype="f4")
    dest = tmp_path / "test.tif"
    publish(dest, x, y, data, ref)
    assert dest.with_suffix(".tif.ready").read_text().strip() == digest(dest)
    with rasterio.open(dest) as f:
        assert f.xy(0, 0) == (x[0], y[1])
        assert f.xy(1, 2) == (x[2], y[0])
        assert f.read(1, masked=True).mask[1, 2]
    with pytest.raises(ValueError):
        publish(dest, x, y, data, ref)
