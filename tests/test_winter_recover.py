import io
import subprocess
import tarfile

import pytest

from hybrid_wind import winter_recover as reader


def archive(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as f:
        for name in files:
            info = tarfile.TarInfo(name)
            info.size = 2
            f.addfile(info, io.BytesIO(b"ok"))
    return out.getvalue()


def record(job, state="COMPLETED"):
    return f"{job}|{state}|pp-long|0:0|12|8|nid001226|billing=8,cpu=8,node=1|2026-12-31T19:19:22|2026-12-31T19:19:34\n"


def test_jobs_and_prior_sources_are_disjoint():
    assert set(reader.REUSED).isdisjoint(reader.JOBS)
    assert sorted(reader.REUSED.keys() | reader.JOBS.keys()) == list(reader.JANUARY)
    assert set(reader.JOBS) == reader.JANUARY_FILL
    assert len({j for pair in reader.JOBS.values() for j in pair}) == 40
    assert reader.JOBS["2019-01-31"] == (6037275, 6037283)
    assert "hybrid/season-6037230/2019-01-15.boundary.json" in reader.paths("2019-01-14")


@pytest.mark.parametrize("members", [["a"], ["a", "a"], ["a", "b", "extra"], ["../a", "b"]])
def test_rejects_nonexact_transfer(tmp_path, members):
    with pytest.raises(ValueError):
        reader.unpack(archive(members), ["a", "b"], tmp_path)


@pytest.mark.parametrize(
    "account",
    [
        record(6037268),
        record(6037268) + record(6037276, "RUNNING"),
        record(6037268) + record(6037277),
        record(6037268) * 2,
    ],
)
def test_never_fetch_unconfirmed_jobs(monkeypatch, tmp_path, account):
    calls = []

    def remote(cmd, *, input, timeout):
        calls.append(input)
        return account.encode()

    monkeypatch.setattr(subprocess, "check_output", remote)
    with pytest.raises(ValueError):
        reader.fetch(["2019-01-24"], tmp_path)
    assert len(calls) == 1 and b"sacct" in calls[0]
    assert not list(tmp_path.iterdir())


def test_exact_remote_selection_and_timeout(monkeypatch, tmp_path):
    day = "2019-01-24"
    calls = []

    def remote(cmd, *, input, timeout):
        calls.append(input)
        assert b"sbatch" not in input and b"scancel" not in input
        if b"sacct" in input:
            assert b"6037268,6037276" in input
            return (record(6037268) + record(6037276)).encode()
        assert input.decode().split("tar -cf - ")[1].split() == list(reader.paths(day))
        if len(calls) == 2:
            raise subprocess.TimeoutExpired(cmd, timeout)
        return archive(list(reader.paths(day)))

    monkeypatch.setattr(subprocess, "check_output", remote)
    with pytest.raises(subprocess.TimeoutExpired):
        reader.fetch([day], tmp_path)
    assert not list(tmp_path.iterdir())
    reader.fetch([day], tmp_path)
    assert calls[:2] == calls[2:]
    for name in reader.paths(day):
        assert (tmp_path / name).read_bytes() == b"ok"
