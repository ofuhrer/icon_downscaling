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


def test_sealed_extract_requires_marker_and_matching_bytes(tmp_path):
    import numpy as np
    from hybrid_wind.replay import save
    from hybrid_wind.season_read import publish_extract
    from hybrid_wind.daily import sealed

    day = WAVES[0][0]
    path = tmp_path / (day + ".npz")
    save(path, values=np.arange(3))
    src, sha = publish_extract(tmp_path, day)
    assert src == path and len(sha) == 64
    path.write_bytes(b"incomplete")
    with pytest.raises(ValueError, match="digest"):
        sealed(tmp_path, day)
