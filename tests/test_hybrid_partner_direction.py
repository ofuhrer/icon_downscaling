from datetime import datetime
import numpy as np
import pytest

from hybrid_wind.partner_direction import axis_stats, direction, separation
from hybrid_wind.directions import PARTNER_CHECK, retrieve


def test_partner_axis_can_reverse_and_cross_north():
    angle = np.array([356.0, 4.0, 176.0, 184.0])
    axis, r = axis_stats(angle)
    assert separation(axis, 0) < 1e-6
    assert r == pytest.approx(np.cos(np.radians(8)))
    np.testing.assert_allclose(separation(angle, axis), 4)
    with pytest.raises(ValueError):
        axis_stats(np.array([0.0, 90.0]))
    np.testing.assert_allclose(
        direction(np.array([-1, 0, 0]), np.array([0, -1, 0])), [90, 0, np.nan]
    )


def test_partner_requests_are_bounded():
    for end, hours, stations in [
        (datetime(2021, 1, 1), 8760, PARTNER_CHECK),
        (datetime(2023, 1, 1), 8760, PARTNER_CHECK),
        (datetime(2020, 1, 1), 8760, "BUF"),
    ]:
        with pytest.raises(ValueError, match="partner window"):
            retrieve(end, hours, stations, hourly=True)
