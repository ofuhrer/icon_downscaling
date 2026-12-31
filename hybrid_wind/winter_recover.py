"""Resume the January pilot locally from previously submitted, independently checked jobs."""

import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

from .produce import digest
from .publish import write_text
from .season_chain import verify
from .window_plan import request
from datetime import datetime
from .season_cost import allocations, case
from .season_sample import JANUARY, JANUARY_FILL, WINTER_WINDOWS

# Actual Slurm submissions, in date order. The prior eleven days have independent sources.
JOBS = {
    JANUARY[first - 1 + i]: (producer + i, reader + i)
    for first, producer, reader, count in (
        (11, 6037223, 6037227, 4),
        (16, 6037243, 6037251, 8),
        (24, 6037268, 6037276, 8),
    )
    for i in range(count)
}
REUSED = dict(
    zip(
        JANUARY[:10],
        (6037122, 6037123, 6037124, 6036602, 6037133, 6037134, 6037135, 6036229, 6036230, 6036239),
        strict=True,
    )
)
REUSED["2019-01-15"] = 6036610
LOGS = "net-driver-cdd79cb"
PREVIOUS = {"half": None, "through23": "half", "january": "through23"}
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "balfrin", "bash -s"]
INIT = """set -e
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
cd "$SCRATCH/icon_hicar"
"""


def files(day):
    for prefix in ("", "trace/"):
        for ext in (".npz", ".sha256", ".npz.ready"):
            yield prefix + day + ext


def edges(day):
    return (day + ".boundary.json", day + ".boundary.json.ready")


def paths(day):
    _, reader = JOBS[day]
    directory = f"hybrid/season-{reader}"
    yield f"{LOGS}/read-{reader}.log"
    for name in ("sources", *files(day), *edges(day)):
        yield f"{directory}/{name}"
    if day == "2019-01-14":
        for name in edges("2019-01-15"):
            yield f"{directory}/{name}"


def unpack(content, names, destination):
    """Only accept the requested small ordinary files, once each."""
    missing = set(names)
    with tarfile.open(fileobj=io.BytesIO(content), mode="r:") as archive:
        for item in archive:
            if not item.isfile() or item.name not in missing or not 0 <= item.size <= 2**20:
                raise ValueError("unexpected readback entry")
            missing.remove(item.name)
            path = destination / item.name
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(item) as source, path.open("xb") as out:
                shutil.copyfileobj(source, out)
    if missing:
        raise ValueError("incomplete readback")


def accounting(text, days):
    records = allocations(text.splitlines())
    expected = {job for day in days for job in JOBS[day]}
    if set(records) != expected:
        raise ValueError("missing or unrelated allocation")
    return records


def fetch(days, folder):
    """Read only. Never submit, cancel or infer failure from a connection error."""
    jobs = ",".join(str(job) for d in days for job in JOBS[d])
    query = f"TZ=UTC sacct -XnP -j {jobs} -o JobID,State,Partition,ExitCode,ElapsedRaw,AllocCPUS,NodeList,AllocTRES%110,Start,End"
    records = subprocess.check_output(SSH, input=(INIT + query).encode(), timeout=60).decode()
    accounting(records, days)
    names = [name for d in days for name in paths(d)]
    command = INIT + "tar -cf - " + " ".join(names)
    content = subprocess.check_output(SSH, input=command.encode(), timeout=120)
    unpack(content, names, folder)
    (folder / "jobs.txt").write_text(records)


def copy(source, dest):
    if source.is_symlink() or not source.is_file() or dest.exists():
        raise ValueError(f"invalid readback file {source}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)


def assemble(h, mode, stage, local):
    days = WINTER_WINDOWS[mode]
    selected = [d for d in days if d in JANUARY_FILL]
    prior = PREVIOUS[mode]
    earlier = [] if prior is None else [d for d in selected if d in WINTER_WINDOWS[prior]]
    new = selected[len(earlier) :]
    logs = stage / "logs"
    folder = stage / "winter-results"
    logs.mkdir()
    folder.mkdir()
    if local is None:
        local = stage.parent / "incoming"
        local.mkdir()
        fetch(new, local)
    current = local / "jobs.txt"
    # A prior cumulative transfer may include the earlier jobs. Check them too.
    records = allocations(current.read_text().splitlines())
    cumulative = len(records) == 2 * len(selected)
    accounting(current.read_text(), selected if cumulative else new)
    older = h / f"cost-data-{prior}"
    if earlier:
        previous = accounting((older / "jobs.txt").read_text(), earlier)
        if cumulative and any(records[j] != r for j, r in previous.items()):
            raise ValueError("previous accounting changed")
        records.update(previous)
    lines = []
    for day in days:
        if day not in JOBS:
            base = h / ("season-results" if day == "2019-01-15" else "opening-results")
            for name in files(day):
                copy(base / name, folder / name)
            if day != "2019-01-15":
                for name in edges(day):
                    copy(base / name, folder / name)
            continue
        producer, reader = JOBS[day]
        source = older if day in earlier else local
        job = f"season-{reader}"
        for path in paths(day):
            if path.startswith(LOGS):
                dest = logs / path
            else:
                name = Path(path).relative_to("hybrid", job)
                dest = folder / job / name if name.name == "sources" else folder / name
            copy(source / path, dest)
        lines.extend(
            line
            for line in (source / "jobs.txt").read_text().splitlines()
            if int(line.split("|", 1)[0]) in (producer, reader)
        )
        sources = folder / job / "sources"
        _, [(begin, sha, counts)] = request(h, datetime.fromisoformat(day), 1)
        if begin != day + "T00" or sources.read_text().splitlines()[3:] != [
            day,
            str(producer),
            sha,
            counts,
        ]:
            raise ValueError("incorrect reader assignment or station calendar")
        audit = case(folder, sources, logs, records)
        if (audit["day"], audit["job"], audit["reader"]) != (day, producer, reader):
            raise ValueError("wrong date or source job")
        if json.loads((folder / (day + ".boundary.json")).read_text())["job"] != producer:
            raise ValueError("boundary from a different producer")
    text = "\n".join(sorted(lines)) + "\n"
    accounting(text, selected)
    (logs / "jobs.txt").write_text(text)
    for day, job in REUSED.items():
        if json.loads((folder / (day + ".boundary.json")).read_text())["job"] != job:
            raise ValueError("wrong archived producer")
    verify(folder, days)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("mode", choices=WINTER_WINDOWS)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--local", type=Path, help="Read a local cost-data directory instead of fetching"
    )
    args = parser.parse_args()
    os.umask(0o077)
    out = args.output
    if out.exists() or out.is_symlink():
        raise ValueError("choose a fresh private output directory")
    with tempfile.TemporaryDirectory(dir=out.parent) as work:
        stage = Path(work) / "checked"
        stage.mkdir()
        assemble(args.root, args.mode, stage, args.local)
        stage.rename(out)
    write_text(out / "jobs.ready", digest(out / "logs/jobs.txt") + "\n")


if __name__ == "__main__":
    main()
