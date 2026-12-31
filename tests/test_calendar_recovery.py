import numpy as np
import pytest
from hybrid_wind import calendar_recovery as cr


def test_reject_mismatched_bytes_before_publication(tmp_path):
    dst = tmp_path / "2020-01.npz"
    with pytest.raises(ValueError, match="cannot reproduce"):
        cr.publish(dst, "a" * 64, data=dict(y=np.arange(3)))
    assert not dst.exists() and not dst.with_suffix(".npz.ready").exists()
    assert dst.with_suffix(".npz.partial").exists()


def test_scan_and_copy_without_mutating_source(tmp_path, monkeypatch):
    src = tmp_path / "original"
    src.mkdir()
    plan = src / "days.jsonl"
    plan.write_text("calendar")
    monkeypatch.setattr(cr, "CALENDAR", cr.digest(plan))
    files = [src / f"2019-0{i}.npz" for i in range(1, 5)]
    for p in files[1:]:
        np.savez(p, y=np.arange(3))
    sha = cr.digest(files[1])
    for p in files[2:]:
        p.with_suffix(".npz.ready").touch()
    files[2].write_bytes(b"bad")
    rows = [dict(stations=p.name, stations_sha=sha) for p in files]
    monkeypatch.setattr(cr, "calendar", lambda p: rows)
    assert cr.scan(src)[1] == {
        files[0].name: "missing",
        files[1].name: "unsealed",
        files[2].name: "changed",
    }
    dst = tmp_path / files[0].name
    cr.publish(dst, sha, data=dict(y=np.arange(3)))
    assert cr.digest(dst) == sha
    assert dst.with_suffix(".npz.ready").is_file()
    with pytest.raises(ValueError, match="unused"):
        cr.publish(dst, sha, source=files[-1])
    cr.publish(tmp_path / "days.jsonl", cr.CALENDAR, source=plan)
    assert (tmp_path / "days.jsonl.ready").read_text().strip() == cr.CALENDAR
    plan.write_text("changed")
    with pytest.raises(ValueError, match="unexpected station calendar"):
        cr.scan(src)
