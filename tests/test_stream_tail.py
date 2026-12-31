import pytest
from hybrid_wind.stream_tail import tail


def test_producer_bound():
    wind = list(range(25))
    maps = list(range(5, 29))
    assert tail(wind + maps + [31, 35], 100) == (-4, 23, 3, 5, 5.0)
    assert tail([t + 10 for t in wind] + maps + [31, 35], 100) == (6, 23, 3, 2, 2.0)
    for invalid in [maps[::-1] + [31, 35], maps + [27, 35], maps + [31, 30], maps + [31]]:
        with pytest.raises(ValueError):
            tail(wind + invalid, 100)
