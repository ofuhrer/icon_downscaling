import numpy as np
import pytest

from hybrid_wind.corridor_exposure import ARMS, band, check, sample, skyline, weights
from hybrid_wind.corridor_events import draw


def test_weights_balance_within_groups_and_ignore_empty_sites():
    tpi = np.array([-55, -76, -50, 50, 100, 51, 20, 9])
    smn = np.array([True, False] * 4)
    j = np.repeat(np.arange(8), [1, 8, 3, 2, 5, 4, 0, 7])
    w = weights(j, tpi, smn)
    for v in w.values():
        assert v.sum() == pytest.approx(len(j))
    count = np.bincount(j, weights=w["site"])
    np.testing.assert_allclose(count[count > 0], len(j) / 7)
    for k in (-1, 0, 1):
        select = band(tpi)[j] == k
        for network in (True, False):
            assert w["network"][select & (smn[j] == network)].sum() == pytest.approx(
                select.sum() / 2
            )
    with pytest.raises(ValueError, match="lacks a network"):
        weights(j[1:], tpi, smn)


def test_skyline_is_independent_of_azimuth_origin():
    a = np.arange(32, dtype=float)[:, None] / 32 - 0.5
    s = skyline(a)
    np.testing.assert_array_equal(s, skyline(np.roll(a, 7, axis=0)))
    np.testing.assert_allclose(s[0], [a.mean(), -0.5, 15 / 32, 0.5])
    with pytest.raises(ValueError, match="terrain"):
        skyline(a[1:])


def test_identical_sample_and_standard_height_control():
    z = np.arange(11 * 12, dtype="f4").reshape(4, 3, 11)
    y = np.arange(12, dtype=float).reshape(4, 3)
    z[0, 1, 0] = np.nan
    train = np.array([True, False, True, True])
    fields, obs, j = sample(z, y, train)
    original, event = draw(z, y, train)
    np.testing.assert_array_equal(fields, original)
    np.testing.assert_array_equal(obs > 8, event)
    np.testing.assert_array_equal(j, obs % 3)
    mast = np.array([[10.0, 0.0], [6.0, 0.0], [10.0, 8.0]])
    expected = np.zeros((4, 3, 2))
    common = {k: expected.copy() for k in ARMS}
    common["sensor"][:, 1:, 0] = 3
    check(common, expected, mast)
    common["sensor"][0, 0, 0] = 1
    with pytest.raises(AssertionError):
        check(common, expected, mast)
