"""Prepare bounded historical or verification windows locally. Emit Slurm commands for inspection."""

import argparse
from datetime import datetime
import hashlib
import io
from pathlib import Path
import re
import subprocess
import tarfile

import numpy as np

from .holdout import SOURCE
from .point_year import CALENDAR, PLANS
from .season_sample import MINIMUM, OPENING, REPLICATION, planned
from .produce import HOUR, START, STOP, digest
from .reconcile import calendar
from .retain_holdout import HICAR

PINNED = (
    SOURCE,
    "4e72e2b26567701a54febc82cfcd4c2c709abbef",
    "34d20d29cae2fa1ff5940ae0dea9a42ff3de0909",
)
PATHS = ["hybrid_wind", "preprocessing", "analysis/wind2020", "scripts/check_slurm_partition.sh"]


def git(*args):
    return subprocess.check_output(["git", *args])


def build(dest):
    head = git("rev-parse", "HEAD").decode().strip()
    if head != git("rev-parse", "origin/main").decode().strip():
        raise ValueError("publish the coordinator first")
    dest.mkdir(mode=0o700)
    checks = []
    for rev in (*PINNED, head):
        if git("rev-parse", rev + ":HICAR").decode().strip() != HICAR:
            raise ValueError("wrong HICAR revision")
        with tarfile.open(fileobj=io.BytesIO(git("archive", rev, *PATHS))) as f:
            for item in f:
                if item.isfile() and item.name.endswith((".py", ".sbatch", ".sh", ".cu")):
                    sha = hashlib.sha256(f.extractfile(item).read()).hexdigest()
                    checks.append(f"{sha}  hybrid-{rev[:7]}/{item.name}\n")
            if rev == head:
                f.extractall(dest, filter="data")
    manifest = dest / "window.sha256"
    manifest.write_text("".join(sorted(checks)))
    print(head, digest(manifest), len(checks))


def request(root, start, n, *, historical=False, replication=False, opening=False):
    if opening:
        if historical or replication or n != 1 or start.date().isoformat() not in OPENING:
            raise ValueError("expected one missing day of the first verification week")
        planned(start.isoformat(timespec="hours"))
    if replication:
        if historical or n != 1 or start.date().isoformat() not in REPLICATION:
            raise ValueError("expected one matched 2023 day")
        planned(start.isoformat(timespec="hours"))
    lo, hi = (
        (START, STOP)
        if historical or replication or opening
        else (datetime(2019, 1, 2), datetime(2020, 1, 1))
    )
    if not 1 <= n <= 7 or not lo <= start <= hi - 24 * n * HOUR or (start - lo) % (24 * HOUR):
        raise ValueError("expected one to seven whole days inside the selected calendar")
    months = root / "calendar-0494f83/months"
    plan = root / f"quality-reserved-747e56d/plan-{start.year}.npz"
    schedule = months / "days.jsonl"
    if (not historical and digest(plan) != PLANS[start.year]) or digest(schedule) != CALENDAR:
        raise ValueError("unexpected plan")
    days = {r["begin"]: r for r in calendar(schedule)}
    if not historical:
        with np.load(plan) as p:
            ids = p["ids"]
            context = p["context"]
            if replication or opening:
                ends = np.datetime64(start, "h") + np.arange(1, 25)
                ix = np.searchsorted(p["ending_utc"], ends)
                np.testing.assert_array_equal(p["ending_utc"][ix], ends)
                if not p["margin"][ix].all() or len(set(ids)) != 48:
                    raise ValueError("invalid transfer window")
            if replication:
                original = plan.with_name("plan-2019.npz")
                if digest(original) != PLANS[2019]:
                    raise ValueError("unexpected reference plan")
                with np.load(original) as prior:
                    np.testing.assert_array_equal(ids, prior["ids"])
                    np.testing.assert_array_equal(context, prior["context"])
    result = []
    for i in range(n):
        day = start + 24 * i * HOUR
        name = day.isoformat(timespec="hours")
        row = days[name]
        path = months / row["stations"]
        sha = row["stations_sha"]
        if digest(path) != sha or not path.with_suffix(".npz.ready").is_file():
            raise ValueError("unverified station data")
        with np.load(path) as a:
            if historical and not result:
                ids = a["excluded"]
                context = a["ids"]
            np.testing.assert_array_equal(context, a["ids"])
            if (
                len(set(context)) != 121
                or len(set(a["excluded"])) != 83
                or a["mask_sha"] != row["mask_sha"]
                or set(a["excluded"]) & set(context)
                or not set(ids) <= set(a["excluded"])
            ):
                raise ValueError("invalid exclusion")
            ends = np.datetime64(day, "h") + np.arange(1, 25)
            ix = np.searchsorted(a["ending_utc"], ends)
            np.testing.assert_array_equal(a["ending_utc"][ix], ends)
            counts = np.isfinite(a["y"][ix]).sum(1)
            if (min(counts), max(counts)) != (row["min_reports"], row["max_reports"]):
                raise ValueError("wrong calendar support")
        result.append((name, sha, ",".join(map(str, counts))))
    return ("NONE" if historical else ",".join(ids)), result


def minimum_request(root):
    """Select by input availability alone. Keep the same excluded evaluation sites."""
    day = datetime.fromisoformat(MINIMUM)
    _, days = request(root, day, 1, historical=True)
    months = root / "calendar-0494f83/months"
    candidates = [r for r in calendar(months / "days.jsonl") if r["min_reports"] <= 17]
    name, sha, counts = days[0]
    if [r["begin"] for r in candidates] != [name] or min(map(int, counts.split(","))) != 17:
        raise ValueError("expected the unique day with 17 reports")
    planned(name)
    plan = root / "quality-reserved-747e56d/plan-2019.npz"
    if digest(plan) != PLANS[2019] or sha != candidates[0]["stations_sha"]:
        raise ValueError("unexpected historical plan")
    with np.load(plan) as p, np.load(months / candidates[0]["stations"]) as m:
        np.testing.assert_array_equal(p["context"], m["ids"])
        ids = p["ids"]
        if len(ids) != 48 or len(set(ids)) != 48 or not set(ids) <= set(m["excluded"]):
            raise ValueError("invalid historical split")
    return ",".join(ids), days


def commands(
    rev,
    sha,
    sites,
    rows,
    mode,
    jobs,
    *,
    anchor="previous",
    shared=False,
    joint=False,
    solver_cpus=None,
):
    historical = sites == "NONE"
    stream = "historical" if historical else "verification"
    dest = "calendar_pilot_27e992e" if historical else "pilot_27e992e"
    if historical and mode == "retain":
        raise ValueError("no held-out extracts in historical mode")
    if anchor not in ("previous", "next"):
        raise ValueError("choose an adjacent anchor")
    if anchor == "next":
        rows = list(reversed(rows))
    allocation = "--mem=24G --time=00:50:00" if shared else "--exclusive --mem=0"
    if mode in ("interrupt", "resume", "bounds", "audit") and not joint:
        raise ValueError("this stage requires joint inference")
    required = {
        "interrupt": 0,
        "resume": 1,
        "bounds": 1,
        "audit": 0,
        "weather": 0,
        "run": 0,
        "preflight": 1,
        "solve": 1,
        "check": 2,
        "finish": 2,
        "retain": 3,
    }
    if mode not in required or len(jobs) != required[mode] or any(j <= 0 for j in jobs):
        raise ValueError("wrong predecessor jobs for stage")
    if not 1 <= len(rows) <= (7 if mode == "run" else 1):
        raise ValueError("resume one day at a time")
    if (
        not re.fullmatch("[a-f0-9]{40}", rev)
        or not re.fullmatch("[a-f0-9]{64}", sha)
        or not re.fullmatch("[A-Z0-9,]+", sites)
    ):
        raise ValueError("invalid runtime selection")
    launcher = []
    if solver_cpus is not None:
        if not (shared and joint and solver_cpus in (2, 8)):
            raise ValueError("explicit CPU selection requires a shared joint window")
        # Preserve the previously qualified inference and packing driver. Only the
        # two-CPU solver submission uses the new wrapper, with the same solver tree.
        from .joint_inventory import DRIVER, MANIFEST

        if solver_cpus == 2:
            launcher = [f"export SOLVE_REV={rev} SOLVE_SHA={sha}"]
            allocation = "--mem=24G --time=00:55:00"
        rev, sha = DRIVER, MANIFEST
    cpus = solver_cpus or 8
    lines = [
        "set -eo pipefail",
        "[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh",
        'module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"',
        f'export REPO_ROOT="$SCRATCH/icon_hicar/hybrid-{rev[:7]}" WINDOW_SHA={sha}',
        f"export WINDOW_REV={rev} JOINT_INFERENCE={int(joint)}",
        f"export TEST_SITES={sites} ANCHOR={anchor} WIND_STREAM={stream}",
        'cd "$REPO_ROOT"',
        "unset CYCLE_JOB BLOCK_JOB HOLDOUT_JOB SOLVE_REV SOLVE_SHA",
        *launcher,
        "submit_wind_stage() {",
        '    local script="$REPO_ROOT/hybrid_wind/window.sbatch"',
        "    if [[ $1 == solve && -n ${SOLVE_REV:-} ]]; then",
        '        script="$SCRATCH/icon_hicar/hybrid-${SOLVE_REV:0:7}/hybrid_wind/window.sbatch"',
        "    fi",
        "    export STAGE=$1; shift",
        "    bash scripts/check_slurm_partition.sh pp-short >/dev/null",
        '    id=$(sbatch -p pp-short --parsable --kill-on-invalid-dep=yes --job-name="w-$STAGE" -o "$REPO_ROOT/window-%j.log" "$@" "$script")',
        "    [[ $id =~ ^[0-9]+$ ]]",
        '    echo "$BEGIN $STAGE $id"',
        "}",
    ]
    for key, job in zip(("CYCLE_JOB", "BLOCK_JOB", "HOLDOUT_JOB"), jobs):
        lines.append(f"export {key}={job}")
    for day, stations, _ in rows:
        stamp = datetime.fromisoformat(day).strftime("%Y/%m/%Y%m%dT%H-24h.nc")
        if mode == "audit":
            continue
        lines.append(f'test -f "$SCRATCH/icon_hicar/hybrid-27e992e/{stations}.npz.ready"')
        if joint:
            from .joint import calibration

            table, _ = calibration(datetime.fromisoformat(day))
            lines.append(f'test -f "$REPO_ROOT/{table}.npz.ready"')
        if mode in ("run", "solve", "weather", "interrupt", "resume"):
            target = Path("/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind") / dest / stamp
            for ext in (".nc", ".nc.ready", ".json", ".edges.json", ".edges.json.ready"):
                lines.append("test ! -e " + str(target.with_suffix(ext)))
    for index, (day, stations, counts) in enumerate(rows):
        lines.append(f"export BEGIN={day} STATIONS_SHA={stations} EXPECTED_COUNTS={counts}")
        if mode in ("interrupt", "resume", "bounds", "audit"):
            lines.append("submit_wind_stage " + mode)
            continue
        if mode in ("run", "weather"):
            lines.append("unset CYCLE_JOB BLOCK_JOB HOLDOUT_JOB")
            lines.append(
                "submit_wind_stage weather" + (" --dependency=afterok:$id" if index else "")
            )
            if mode == "weather":
                continue
            lines.append("export CYCLE_JOB=$id")
        if mode in ("run", "solve"):
            lines.append(
                f"submit_wind_stage solve {allocation} --cpus-per-task={cpus}"
                + (" --dependency=afterok:$CYCLE_JOB" if mode == "run" else "")
            )
            lines.append("export BLOCK_JOB=$id")
        if mode in ("preflight", "check"):
            lines.append("submit_wind_stage " + mode)
        else:
            lines.append(
                "submit_wind_stage finish"
                + (" --dependency=afterok:$BLOCK_JOB" if mode in ("run", "solve") else "")
            )
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="op", required=True)
    sub.add_parser("build").add_argument("dest", type=Path)
    emit = sub.add_parser("emit")
    emit.add_argument("root", type=Path)
    emit.add_argument("driver", type=Path)
    emit.add_argument("start", type=lambda s: datetime.strptime(s, "%Y-%m-%d"))
    emit.add_argument("days", type=int)
    emit.add_argument("mode")
    emit.add_argument("jobs", nargs="*", type=int)
    emit.add_argument("--anchor", choices=["previous", "next"], default="previous")
    emit.add_argument("--joint", action="store_true")
    emit.add_argument("--shared", action="store_true")
    emit.add_argument(
        "--solver-cpus",
        choices=(2, 8),
        type=int,
        help="use frozen joint inference at f65469e with a shared solver allocation",
    )
    emit.add_argument("--historical", action="store_true")
    a = p.parse_args()
    if a.op == "build":
        build(a.dest)
    else:
        manifest = a.driver / "window.sha256"
        hashes = {
            name: sha for sha, name in (line.split() for line in manifest.read_text().splitlines())
        }
        rev = git("rev-parse", "HEAD").decode().strip()
        if hashes.get("hybrid-" + rev[:7] + "/hybrid_wind/window.sbatch") != digest(
            a.driver / "hybrid_wind/window.sbatch"
        ):
            raise ValueError("wrong driver revision")
        print(
            commands(
                rev,
                digest(manifest),
                *request(a.root, a.start, a.days, historical=a.historical),
                a.mode,
                a.jobs,
                anchor=a.anchor,
                shared=a.shared,
                joint=a.joint,
                solver_cpus=a.solver_cpus,
            )
        )
