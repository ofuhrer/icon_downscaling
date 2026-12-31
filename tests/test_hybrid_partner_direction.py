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


def test_partner_weather_weights_and_axis_wrap():
    import pandas as pd
    from hybrid_wind.partner_stability import matched

    def frame(month, angle):
        z = np.exp(2j * np.radians(angle))
        return pd.DataFrame(
            dict(angle=angle, month=month, sector=0, speed=1, strong=True, c=z.real, s=z.imag)
        )

    a = frame([1, 1, 2, 3], [179, 179, 179, 90])
    b = frame([1, 2, 2], [1, 1, 1])
    r = matched(a, b)
    assert r["effective"] == 2
    assert r["delta"] == pytest.approx(2)
    with pytest.raises(ValueError):
        matched(a, b.assign(sector=3))
