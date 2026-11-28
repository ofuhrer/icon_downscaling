from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from case_studies.swiss_200m.validation.sample_rea_l_native_at_smn import (
    ending_hour_means_from_running_means,
)
from preprocessing.hicarprep.icon_atmosphere import grib_step_hours, running_average_end_step
from scripts.enrich_rea_l_station_reference_shortwave import derive_shortwave


@pytest.mark.parametrize(("value", "expected"), (("0m", 0), ("60m", 1), (24, 24)))
def test_end_step_accepts_earthkit_duration_renderings(value, expected):
    assert grib_step_hours(value) == expected


def test_running_average_recovery_preserves_ending_hour_means():
    start = datetime(2020, 1, 15, tzinfo=timezone.utc)
    hourly = [np.asarray([float(hour), 2.0 * hour]) for hour in range(1, 25)]
    running = {start: np.zeros(2)}
    accumulated = np.zeros(2)
    for hour, values in enumerate(hourly, start=1):
        accumulated += values
        running[start + timedelta(hours=hour)] = accumulated / hour

    recovered = ending_hour_means_from_running_means(
        running, [start + timedelta(hours=hour) for hour in range(25)]
    )

    assert np.array_equal(recovered[start], np.zeros(2))
    for hour, expected in enumerate(hourly, start=1):
        assert np.allclose(recovered[start + timedelta(hours=hour)], expected)


def test_running_average_recovery_rejects_material_negative_flux():
    start = datetime(2020, 1, 15, tzinfo=timezone.utc)
    times = [start, start + timedelta(hours=1)]
    with pytest.raises(ValueError, match="derived ending-hour shortwave"):
        ending_hour_means_from_running_means(
            {times[0]: np.zeros(1), times[1]: np.asarray([-2.0])}, times
        )


def test_direct_and_diffuse_are_summed_after_interval_recovery():
    start = datetime(2020, 1, 15, tzinfo=timezone.utc)
    sampled = {}
    direct_total = np.zeros(2)
    diffuse_total = np.zeros(2)
    for hour in range(25):
        if hour:
            direct_total += np.asarray([10.0 + hour, 20.0 + hour])
            diffuse_total += np.asarray([2.0, 4.0])
        sampled[(start, hour, "ASWDIR_S")] = direct_total / max(hour, 1)
        sampled[(start, hour, "ASWDIFD_S")] = diffuse_total / max(hour, 1)

    result = derive_shortwave(sampled, [start])

    assert np.allclose(result[start + timedelta(hours=7)], [19.0, 31.0])
    assert np.allclose(result[start + timedelta(hours=24)], [36.0, 48.0])


def test_grib_running_average_rejects_a_moving_window():
    class Field:
        def metadata(self, key):
            return {
                "stepType": "avg", "startStep": "60m", "endStep": 2,
                "dataDate": 20200115, "dataTime": 0,
                "validityDate": 20200115, "validityTime": 200,
            }[key]

    with pytest.raises(ValueError, match="must start at step 0"):
        running_average_end_step(Field())
