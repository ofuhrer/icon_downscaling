from datetime import datetime
import pytest
from hybrid_wind.endpoint_recovery import gaps
from hybrid_wind.produce import digest, period


def test_gaps_do_not_reindex_the_next_hour(tmp_path):
    dates = period(datetime(2005, 7, 24), 5)
    files = [tmp_path / d.strftime("%Y%m%dT%H%M%S.npz") for d in dates]
    for p in files:
        p.write_text(p.name)
    hashes = list(map(digest, files))
    for i in (0, 1, 3, 4):
        files[i].with_suffix(".npz.ready").touch()
    assert gaps(tmp_path, dates, hashes) == ({2: "unsealed", 5: "unsealed"}, [1, 2, 4])
    files[2].with_suffix(".npz.ready").touch()
    files[5].with_suffix(".npz.ready").touch()
    assert gaps(tmp_path, dates, hashes) == ({}, [])
    files[0].write_text("changed")
    files[3].rename(tmp_path / "unavailable")
    assert gaps(tmp_path, dates, hashes) == ({0: "changed", 3: "missing"}, [0, 2, 3])
    with pytest.raises(ValueError):
        gaps(tmp_path, dates[::2], hashes[::2])
