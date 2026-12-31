import numpy as np
import pytest

from hybrid_wind.subcell_extract import indices


def test_only_exact_coordinates_on_either_axis_order():
    coords = np.array([[25, 75], [175, 125]])
    for a in (np.arange(25, 250, 50), np.arange(225, 0, -50)):
        np.testing.assert_array_equal(a[indices(a, coords)], coords)
        for bad in [coords - 50, coords + 1, coords + 100]:
            with pytest.raises(ValueError):
                indices(a, bad)
