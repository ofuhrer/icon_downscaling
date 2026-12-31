import pytest
from hybrid_wind.season_sample import WAVES, PILOTS, planned


def test_frozen_draws_and_cpu_control():
    assert WAVES == (
        ("2019-02-05", "2019-05-16", "2019-08-10", "2019-11-30"),
        ("2019-02-09", "2019-05-14", "2019-08-31", "2019-11-06"),
    )
    assert len(PILOTS) == 9
    for day in PILOTS:
        planned(day + "T00")
    for invalid in (
        "2019-01-08T00",
        "2019-02-05T12",
        "2019-02-05",
        "2019-05-17T00",
        "2020-11-30T00",
    ):
        with pytest.raises(ValueError):
            planned(invalid)
