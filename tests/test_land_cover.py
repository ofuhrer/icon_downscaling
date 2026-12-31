import numpy as np
import pytest

from hybrid_wind.land_cover import fractions


def test_mixed_cell_keeps_fractional_cover():
    land = np.array([[16, 15, 24, 19]])
    shares = np.eye(24)[land - 1].transpose(2, 0, 1)
    shares[14, 0, 1] = 0.6
    shares[0, 0, 1] = 0.1
    shares[15, 0, 1] = 0.3
    mask = (land != 16).astype(int)
    ice = shares[23]
    x = fractions(land, mask, ice, shares)
    np.testing.assert_allclose(x["tall"], [[0, 0.7, 0, 0]])
    np.testing.assert_allclose(x["water"], [[1, 0.3, 0, 0]])
    np.testing.assert_array_equal(x["bare"], [[0, 0, 0, 1]])
    with pytest.raises(AssertionError):
        fractions(land, 1 - mask, ice, shares)
    with pytest.raises(AssertionError):
        fractions(land, mask, ice, shares * 0.9)
