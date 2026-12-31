import pytest
from hybrid_wind.season_cost import allocations, audit_log


def test_single_successful_cpu_allocation():
    line = (
        "1|COMPLETED|pp-long|0:0|110|8|nid001|cpu=8,node=1|2026-12-31T00:00:00|2026-12-31T00:01:50"
    )
    assert allocations([line])[1]["seconds"] == 110
    for old, new in [("110", "109"), ("COMPLETED", "RUNNING"), ("cpu=8", "cpu=8,gres/gpu=1")]:
        with pytest.raises(ValueError):
            allocations([line.replace(old, new)])
    with pytest.raises(ValueError):
        allocations([line, line])


def test_require_hashes_for_both_files_and_both_extracts():
    lines = [
        "day w l",
        "wind bytes, limit bytes, max residual 100 20 1e-13",
        "checked forecast and stages day 1 x t",
    ]
    args = ["day", 1, "w", "l", "x", "t"]
    assert audit_log(lines, *args)["wind"] == 100
    for k in range(2, 6):
        bad = args.copy()
        bad[k] = "wrong"
        with pytest.raises(ValueError):
            audit_log(lines, *bad)
    with pytest.raises(ValueError):
        audit_log(lines + lines, *args)
