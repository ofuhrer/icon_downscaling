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


def test_five_points_preserve_equal_mass_ranks_and_flat_cell():
    from hybrid_wind.subcell import quadrature

    a = np.stack([np.arange(25), np.arange(25)[::-1], np.ones(25)])
    ix = quadrature(a)
    np.testing.assert_equal(ix[0], [2, 7, 12, 17, 22])
    np.testing.assert_equal(ix[2], ix[0])
    np.testing.assert_equal(np.take_along_axis(a, ix, 1).mean(1), a.mean(1))
    with pytest.raises(ValueError):
        quadrature(a[:, :24])
