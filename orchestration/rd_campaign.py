#!/usr/bin/env python3
"""Small filesystem-driven controller for restartable seasonal R&D runs."""

from __future__ import annotations

import argparse
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import time
from typing import Iterator

if __package__:
    from .monthly_checkpoints import monthly_destination, monthly_segments
    from .segment_reports import completed_attempt
else:
    from monthly_checkpoints import monthly_destination, monthly_segments
    from segment_reports import completed_attempt


TIME = "%Y-%m-%dT%H:%M:%S"
ACTIVE_SLURM_STATES = {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING", "SUSPENDED"}
OVERFLOW_PREEMPTION_BACKOFF_SECONDS = 1800


class ControllerLockError(RuntimeError):
    """Raised when another watch controller owns a campaign."""


class SubmissionDeadlineReached(RuntimeError):
    """The campaign has reached its scheduled submission cutoff."""


def submissions_closed(stop_at: datetime | None) -> bool:
    return stop_at is not None and datetime.now(timezone.utc) >= stop_at


def atomic_write_text(path: Path, text: str) -> None:
    """Replace a small controller metadata file without exposing partial text."""
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("w") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class WatchControllerLock(AbstractContextManager["WatchControllerLock"]):
    """Kernel-managed singleton lock for one campaign's watch controller.

    The lock file stays on disk so all controllers acquire the same POSIX
    advisory lock. It also records the last owner for troubleshooting.
    Kernel lock release makes recovery safe after normal exit, exceptions, or
    an ungraceful process death, including when another login node takes over.
    """

    def __init__(self, root: Path, config_path: Path):
        self.root = root
        self.config_path = config_path.resolve()
        self.path = root / "controller.lock"
        self.hostname = socket.gethostname()
        self.pid = os.getpid()
        self._stream = None

    def __enter__(self) -> "WatchControllerLock":
        self.root.mkdir(parents=True, exist_ok=True)
        stream = self.path.open("a+")
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            stream.seek(0)
            owner_text = stream.read().strip()
            stream.close()
            try:
                owner = json.loads(owner_text)
                detail = (
                    f"pid {owner.get('pid', 'unknown')} on "
                    f"{owner.get('host', 'unknown host')} since "
                    f"{owner.get('started_at', 'unknown time')}"
                )
            except (json.JSONDecodeError, TypeError):
                detail = "owner metadata is not yet available"
            raise ControllerLockError(
                f"campaign watch controller already active ({detail}); lock: {self.path}"
            ) from None

        self._stream = stream
        owner = {
            "config": str(self.config_path),
            "host": self.hostname,
            "pid": self.pid,
            "started_at": datetime.now().astimezone().isoformat(),
        }
        try:
            stream.seek(0)
            stream.truncate()
            json.dump(owner, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            self._unlock()
            raise
        return self

    def _unlock(self) -> None:
        if self._stream is None:
            return
        fcntl.flock(self._stream.fileno(), fcntl.LOCK_UN)
        self._stream.close()
        self._stream = None

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self._unlock()


def parse_time(value: str) -> datetime:
    return datetime.strptime(value, TIME)


def stamp(value: datetime) -> str:
    return value.strftime("%Y%m%d_%H%M")


def hours(start: datetime, end: datetime):
    value = start.replace(minute=0, second=0, microsecond=0)
    final = end.replace(minute=0, second=0, microsecond=0)
    if final < end:
        final += timedelta(hours=1)
    while value <= final:
        yield value
        value += timedelta(hours=1)


def segments(start: datetime, end: datetime, length_hours: float):
    value = start
    while value < end:
        following = min(value + timedelta(hours=length_hours), end)
        yield value, following
        value = following


def segment_validation_failure(segment_root: Path) -> Path | None:
    return next(iter(sorted(segment_root.glob("attempt-*/segment.validation_failed"))), None)


def run(command: list[str]) -> str:
    return subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def source_identity(path: Path) -> dict[str, object]:
    commit = run(["git", "-C", str(path), "rev-parse", "HEAD"])
    status = run(["git", "-C", str(path), "status", "--short"])
    digest = hashlib.sha256()
    digest.update(
        subprocess.run(
            ["git", "-C", str(path), "diff", "--binary", "HEAD"],
            check=True,
            stdout=subprocess.PIPE,
        ).stdout
    )
    untracked = run(
        ["git", "-C", str(path), "ls-files", "--others", "--exclude-standard"]
    ).splitlines()
    for relative in sorted(untracked):
        digest.update(relative.encode() + b"\0")
        digest.update((path / relative).read_bytes())
    return {
        "commit": commit,
        "dirty": bool(status),
        "working_tree_sha256": digest.hexdigest(),
    }


def slurm_state(job_file: Path) -> str:
    if not job_file.is_file():
        return "NOT_SUBMITTED"
    job = job_file.read_text().strip()
    active = subprocess.run(
        ["squeue", "-h", "-j", job, "-o", "%T"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout.strip()
    if active:
        return active.splitlines()[0]
    result = subprocess.run(
        ["sacct", "-n", "-X", "-j", job, "-o", "State", "--starttime", "now-7days"],
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    return result.split()[0].split("+")[0] if result else "UNKNOWN"


def slurm_partition(job_file: Path) -> str:
    job = job_file.read_text().strip()
    active = subprocess.run(
        ["squeue", "-h", "-j", job, "-o", "%P"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ).stdout.strip()
    if active:
        return active.splitlines()[0]
    result = subprocess.run(
        ["sacct", "-n", "-X", "-j", job, "-o", "Partition", "--starttime", "now-7days"],
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    return result.split()[0] if result else "unknown"


def active_slurm_jobs() -> dict[str, tuple[str, str]]:
    """Return one consistent snapshot of this user's live Slurm jobs."""
    result = subprocess.run(
        ["squeue", "-h", "-u", os.environ["USER"], "-o", "%i|%T|%P"],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    )
    jobs: dict[str, tuple[str, str]] = {}
    for line in result.stdout.splitlines():
        fields = line.strip().split("|", 2)
        if len(fields) == 3 and fields[1] in ACTIVE_SLURM_STATES:
            jobs[fields[0]] = (fields[1], fields[2])
    return jobs


def submitted_attempt(directory: Path, maximum: int) -> tuple[int, str] | None:
    for attempt in range(maximum, 0, -1):
        job_file = directory / f"attempt-{attempt}.job"
        if job_file.is_file():
            return attempt, slurm_state(job_file)
    return None


def next_model_attempt(
    segment_root: Path, max_attempts: int, *, overflow_enabled: bool, partition: str
) -> tuple[int, int] | None:
    """Return the next run directory number and the number of failed attempts."""
    if not overflow_enabled:
        previous = submitted_attempt(segment_root, max_attempts)
        if previous and previous[1] in ACTIVE_SLURM_STATES:
            return None
        used = previous[0] if previous else 0
        return used + 1, used

    jobs = {
        int(path.stem.removeprefix("attempt-")): path
        for path in segment_root.glob("attempt-*.job")
    }
    if not jobs:
        return 1, 0
    number = max(jobs)
    latest = jobs[number]
    preemption = latest.with_suffix(".preempted")
    if not preemption.is_file():
        state = slurm_state(latest)
        if state in ACTIVE_SLURM_STATES or state == "UNKNOWN":
            return None
        if state == "PREEMPTED" and slurm_partition(latest) == "preemptible":
            atomic_write_text(preemption, latest.read_text())
    if preemption.is_file() and partition == "preemptible":
        if time.time() - preemption.stat().st_mtime < OVERFLOW_PREEMPTION_BACKOFF_SECONDS:
            return None
    failures = sum(not job.with_suffix(".preempted").is_file() for job in jobs.values())
    return number + 1, failures


def validate_partition(partition: str) -> dict[str, str]:
    checker = Path(__file__).resolve().parents[1] / "scripts/check_slurm_partition.sh"
    description = run(["bash", str(checker), partition])
    return dict(item.split("=", 1) for item in description.split() if "=" in item)


def validate_hicar_runtime_assets(config: dict[str, object]) -> None:
    """Reject an incomplete HICAR runtime before allocating model nodes."""
    executable = Path(str(config["hicar_executable"]))
    support = Path(str(config["hicar_support_dir"]))
    required = (
        executable,
        support / "NoahmpTable.TBL",
        support / "rrtmg_support",
        support / "rrtmgp_support",
        support / "mp_support",
    )
    missing = [str(path) for path in required if not path.exists()]
    empty = [
        str(path)
        for path in (executable, support / "NoahmpTable.TBL")
        if path.is_file() and path.stat().st_size == 0
    ]
    if missing or empty:
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if empty:
            details.append("empty: " + ", ".join(empty))
        raise RuntimeError("incomplete HICAR runtime assets (" + "; ".join(details) + ")")


def submit(
    script: Path,
    environment: dict[str, str],
    job_name: str,
    *,
    partition: str,
    sbatch_options: tuple[str, ...] = (),
    stop_at: datetime | None = None,
) -> str:
    validate_partition(partition)
    exports = ["ALL", *(f"{key}={value}" for key, value in environment.items())]
    if submissions_closed(stop_at):
        raise SubmissionDeadlineReached
    return run(
        [
            "sbatch",
            "--parsable",
            "--partition",
            partition,
            "--job-name",
            job_name,
            *sbatch_options,
            "--export=" + ",".join(exports),
            str(script),
        ]
    ).split(";")[0]


@dataclass(frozen=True)
class Season:
    name: str
    start: datetime
    end: datetime
    static: Path
    static_sha256: str | None = None


FORCING_OPTIMIZATION_KEYS = (
    "input_pressure_backend", "input_reuse_pressure_terms", "input_omit_derived_fields",
)
WIND_10M_CEILING_KEY = "max_sustained_wind_speed_10m_ms_by_season"
WIND_MACH_CEILING_KEY = "max_hourly_wind_mach_by_season"
WIND_ITERATIONS_KEY = "wind_iterations_by_season"


def retains_season_definitions(previous: list[dict], selected: list[dict]) -> bool:
    """Check that a nonempty subset preserves the existing ordered definitions."""
    names = {season["name"] for season in selected}
    return bool(selected) and len(names) == len(selected) and selected == [
        season for season in previous if season["name"] in names
    ]


class Campaign:
    def __init__(self, config_path: Path, *, submission_stop_at: datetime | None = None):
        self.config_path = config_path.resolve()
        self.config = json.loads(config_path.read_text())
        self.submission_stop_at = submission_stop_at
        self.root = Path(self.config["root"])
        self.repo = Path(self.config["repo_root"])
        self.forcing = Path(self.config["forcing_dir"])
        self.segment_hours = float(self.config.get("segment_hours", 24))
        self.max_attempts = int(self.config.get("max_attempts", 4))
        self.input_partitions = self.config.get("input_partitions", ["pp-short"])
        self.max_active_inputs = int(self.config.get("max_active_inputs", 2))
        self.input_cpus = int(self.config.get("input_cpus", 4))
        self.input_column_workers = int(self.config.get("input_column_workers", 1))
        self.input_rbf_backend = str(self.config.get("input_rbf_backend", "numpy"))
        if self.input_rbf_backend not in {"numpy", "numba"}:
            raise ValueError("input_rbf_backend must be numpy or numba")
        self.input_rbf_threads = int(self.config.get("input_rbf_threads", 1))
        self.input_pressure_backend = self.config.get("input_pressure_backend", "python")
        self.input_reuse_pressure_terms = self.config.get("input_reuse_pressure_terms", False)
        self.input_omit_derived_fields = self.config.get("input_omit_derived_fields", False)
        if self.input_pressure_backend not in ("python", "numba", "numba-batched"):
            raise ValueError("input_pressure_backend must be python, numba or numba-batched")
        if type(self.input_reuse_pressure_terms) is not bool:
            raise ValueError("input_reuse_pressure_terms must be a boolean")
        if type(self.input_omit_derived_fields) is not bool:
            raise ValueError("input_omit_derived_fields must be a boolean")
        if self.input_rbf_backend != "numba" and (
            self.input_pressure_backend != "python" or self.input_reuse_pressure_terms
        ):
            raise ValueError("Numba pressure integration and pressure-term reuse require input_rbf_backend=numba")
        if self.input_pressure_backend == "numba-batched" and not self.input_reuse_pressure_terms:
            raise ValueError("input_pressure_backend=numba-batched requires input_reuse_pressure_terms")
        self.input_memory = str(self.config.get("input_memory", "64G"))
        self.input_time = str(self.config.get("input_time", "01:00:00"))
        self.input_exclusive = bool(self.config.get("input_exclusive", False))
        self.input_numba_cache = Path(
            self.config.get("input_numba_cache_dir", self.root / "input_numba_cache")
        )
        self.model_nodes = int(self.config.get("model_nodes", 2))
        self.model_gpu_min_memory_mib = self.config.get("model_gpu_min_memory_mib", 0)
        if type(self.model_gpu_min_memory_mib) is not int or self.model_gpu_min_memory_mib < 0:
            raise ValueError("model_gpu_min_memory_mib must be a non-negative integer")
        self.model_time = str(self.config.get("model_time", "06:00:00"))
        self.model_partition = str(self.config.get("model_partition", "preemptible"))
        self.preemptible_overflow = self.config.get("preemptible_overflow", False)
        if type(self.preemptible_overflow) is not bool:
            raise ValueError("preemptible_overflow must be a boolean")
        self.max_preemptible_models = self.config.get(
            "max_preemptible_models", int(self.preemptible_overflow)
        )
        if type(self.max_preemptible_models) is not int or self.max_preemptible_models < 0:
            raise ValueError("max_preemptible_models must be a non-negative integer")
        self.preemptible_overflow = self.max_preemptible_models > 0
        if self.preemptible_overflow and self.model_partition != "normal":
            raise ValueError("preemptible overflow requires model_partition=normal")
        self.radiation_update_interval = float(self.config.get("radiation_update_interval", 600.0))
        self.radiation_scheme = str(self.config.get("radiation_scheme", "rrtmgp")).lower()
        self.acc_synchronous = bool(self.config.get("acc_synchronous", False))
        self.defer_uploads = bool(self.config.get("defer_uploads", False))
        self.gpu_metrics_interval_seconds = int(self.config.get("gpu_metrics_interval_seconds", 0))
        self.output_profile = str(self.config.get("output_profile", "evaluation"))
        self.output_interval = int(self.config.get("output_interval", 600))
        monthly = self.config.get("monthly_restart_archive")
        self.monthly_archive_root = None
        if monthly is not None:
            if (not isinstance(monthly, dict) or not isinstance(monthly.get("root"), str)
                    or not Path(monthly["root"]).is_absolute() or Path(monthly["root"]) == Path("/")):
                raise ValueError("monthly_restart_archive requires an absolute archive root")
            self.monthly_archive_root = Path(monthly["root"])
            self.monthly_archive_deflate = monthly.get("deflate", 1)
            if type(self.monthly_archive_deflate) is not int or self.monthly_archive_deflate not in range(1, 10):
                raise ValueError("monthly_restart_archive deflate must be an integer from 1 to 9")
        archive = self.config.get("wind_archive")
        self.wind_archive = archive
        if archive is not None:
            if (self.output_profile != "wind_climatology" or not isinstance(archive, dict)
                    or not isinstance(archive.get("mask"), str)
                    or not Path(archive["mask"]).is_absolute()):
                raise ValueError("wind_archive requires wind_climatology and an absolute mask path")
            self.archive_step_ms = float(archive.get("wind_step_ms", 0.01))
            self.archive_diagnostic_hours = archive.get("diagnostic_hours", 6)
            self.archive_deflate = archive.get("deflate", 1)
            self.archive_mask_sha256 = archive.get("mask_sha256")
            if (not math.isfinite(self.archive_step_ms) or self.archive_step_ms < 0
                    or type(self.archive_diagnostic_hours) is not int
                    or self.archive_diagnostic_hours not in (1, 2, 3, 4, 6, 8, 12, 24)
                    or type(self.archive_deflate) is not int or self.archive_deflate not in range(1, 10)):
                raise ValueError("invalid wind archive precision, diagnostic cadence or deflate level")
        max_wind_speed = self.config.get("max_wind_speed_ms")
        self.max_wind_speed_ms = None if max_wind_speed is None else float(max_wind_speed)
        max_sustained_wind_speed = self.config.get("max_sustained_wind_speed_ms")
        self.max_sustained_wind_speed_ms = (
            None if max_sustained_wind_speed is None else float(max_sustained_wind_speed)
        )
        self.use_sparse_lbc = bool(self.config.get("use_sparse_lbc", False))
        self.full_season_input_lists = bool(self.config.get("full_season_input_lists", False))
        lookahead = self.config.get("input_lookahead_segments")
        if lookahead is not None and (
            isinstance(lookahead, bool) or not isinstance(lookahead, int)
        ):
            raise ValueError("input_lookahead_segments must be a non-negative integer")
        self.input_lookahead_segments = lookahead
        self.input_lookahead_chains = self.config.get("input_lookahead_chains")
        if self.input_lookahead_chains is not None and (
            type(self.input_lookahead_chains) is not int or self.input_lookahead_chains < 1
        ):
            raise ValueError("input_lookahead_chains must be a positive integer")
        self.streaming_start_records = self.config.get("streaming_start_records")
        if self.streaming_start_records is not None and (
            type(self.streaming_start_records) is not int or self.streaming_start_records < 2
            or self.full_season_input_lists or self.input_lookahead_segments is None
        ):
            raise ValueError("streaming requires at least two starting records and a bounded segment list")
        self.rrtmgp_block_n = self.config.get("rrtmgp_block_n", 256)
        if type(self.rrtmgp_block_n) is not int or self.rrtmgp_block_n < 1:
            raise ValueError("rrtmgp_block_n must be a positive integer")
        self.seasons = []
        for item in self.config["seasons"]:
            static_digest = item.get("static_sha256")
            if static_digest is not None and (
                not isinstance(static_digest, str)
                or len(static_digest) != 64
                or any(character not in "0123456789abcdef" for character in static_digest)
            ):
                raise ValueError("season static_sha256 must be a lowercase SHA-256 digest")
            self.seasons.append(
                Season(
                    item["name"],
                    parse_time(item["start"]),
                    parse_time(item["end"]),
                    Path(item["static"]),
                    static_digest,
                )
            )
        self.max_active_models = int(self.config.get("max_active_models", len(self.seasons)))
        model_fraction = self.config.get("model_max_partition_fraction")
        self.model_max_partition_fraction = (
            None if model_fraction is None else float(model_fraction)
        )
        self.model_partition_target_nodes = self.config.get("model_partition_target_nodes")
        if (
            self.segment_hours <= 0
            or self.max_attempts <= 0
            or self.max_active_inputs <= 0
            or self.input_cpus <= 0
            or self.input_column_workers <= 0
            or self.input_rbf_threads <= 0
            or self.model_nodes <= 0
            or self.max_active_models <= 0
            or self.radiation_update_interval <= 0
            or self.gpu_metrics_interval_seconds < 0
            or self.output_interval <= 0
        ):
            raise ValueError(
                "segment length, attempts, resource counts, and radiation cadence must be positive"
            )
        if not self.input_partitions:
            raise ValueError("input_partitions must not be empty")
        if self.radiation_scheme not in {"rrtmgp", "rrtmg"}:
            raise ValueError("radiation_scheme must be rrtmgp or rrtmg")
        if self.output_profile == "wind_climatology":
            if self.max_wind_speed_ms is not None:
                raise ValueError("wind_climatology requires the sustained wind ceiling")
            if self.output_interval != 3600:
                raise ValueError(
                    "wind_climatology campaigns require output_interval=3600"
                )
            if self.segment_hours != int(self.segment_hours) or any(
                value.minute or value.second or value.microsecond
                for season in self.seasons
                for value in (season.start, season.end)
            ):
                raise ValueError(
                    "wind_climatology campaign segments and season endpoints "
                    "must align to whole UTC hours"
                )
        elif self.max_sustained_wind_speed_ms is not None:
            raise ValueError("the sustained wind ceiling requires wind_climatology output")
        if self.acc_synchronous and self.defer_uploads:
            raise ValueError("acc_synchronous and defer_uploads cannot both be enabled")
        if self.max_wind_speed_ms is not None and (
            not math.isfinite(self.max_wind_speed_ms) or self.max_wind_speed_ms <= 0.0
        ):
            raise ValueError("max_wind_speed_ms must be finite and positive")
        if self.max_sustained_wind_speed_ms is not None and (
            not math.isfinite(self.max_sustained_wind_speed_ms)
            or self.max_sustained_wind_speed_ms <= 0.0
        ):
            raise ValueError("max_sustained_wind_speed_ms must be finite and positive")
        self.wind_10m_ceilings = self.config.get(WIND_10M_CEILING_KEY, {})
        season_names = {season.name for season in self.seasons}
        if not isinstance(self.wind_10m_ceilings, dict) or any(
            name not in season_names
            or self.max_sustained_wind_speed_ms is None
            or type(limit) not in (int, float)
            or not math.isfinite(limit)
            or limit <= self.max_sustained_wind_speed_ms
            for name, limit in self.wind_10m_ceilings.items()
        ):
            raise ValueError(
                f"{WIND_10M_CEILING_KEY} must map configured seasons "
                "to finite ceilings above the shared ceiling"
            )
        self.wind_mach_ceilings = self.config.get(WIND_MACH_CEILING_KEY, {})
        if not isinstance(self.wind_mach_ceilings, dict) or any(
            name not in season_names or self.output_profile != "wind_climatology"
            or type(limit) not in (int, float) or not 0 < limit <= 1
            for name, limit in self.wind_mach_ceilings.items()
        ):
            raise ValueError(f"{WIND_MACH_CEILING_KEY} requires wind_climatology and fractions in (0, 1]")
        self.wind_iterations = self.config.get(WIND_ITERATIONS_KEY, {})
        if not isinstance(self.wind_iterations, dict) or any(
            name not in season_names or type(count) is not int or count < 1
            for name, count in self.wind_iterations.items()
        ):
            raise ValueError(f"{WIND_ITERATIONS_KEY} must map configured seasons to positive integers")
        if self.input_column_workers > self.input_cpus:
            raise ValueError("input_column_workers must not exceed input_cpus")
        if self.input_rbf_threads > self.input_cpus:
            raise ValueError("input_rbf_threads must not exceed input_cpus")
        if self.input_lookahead_segments is not None and self.input_lookahead_segments < 0:
            raise ValueError("input_lookahead_segments must be a non-negative integer")
        if self.input_lookahead_segments is not None and self.full_season_input_lists:
            raise ValueError("bounded input look-ahead requires segment-local input lists")
        if (
            self.model_max_partition_fraction is not None
            and not 0 < self.model_max_partition_fraction <= 1
        ):
            raise ValueError("model_max_partition_fraction must be in (0, 1]")
        if self.model_partition_target_nodes is not None and (
            type(self.model_partition_target_nodes) is not int
            or self.model_partition_target_nodes <= 0
            or self.model_max_partition_fraction is None
        ):
            raise ValueError("model_partition_target_nodes requires a positive integer and a partition fraction")
        self.monthly_windows = {
            season.name: tuple(monthly_segments(season.start, season.end, self.segment_hours))
            for season in self.seasons
        } if self.monthly_archive_root is not None else {}

    def initialize(
        self, *, allow_repo_relocation: bool = False, allow_season_subset: bool = False
    ) -> None:
        if self.wind_archive:
            mask = Path(self.wind_archive["mask"])
            if not mask.is_file():
                raise RuntimeError("wind archive grid mask is missing")
            if self.archive_mask_sha256 is not None:
                with mask.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != self.archive_mask_sha256:
                        raise RuntimeError("wind archive grid mask differs from the campaign configuration")
        self.root.mkdir(parents=True, exist_ok=True)
        self.forcing.mkdir(parents=True, exist_ok=True)
        validate_hicar_runtime_assets(self.config)
        coordinator_source = source_identity(self.repo)
        hicar_source = source_identity(self.repo / "HICAR")
        if coordinator_source["dirty"] or hicar_source["dirty"]:
            raise RuntimeError("campaigns require clean, pinned coordinator and HICAR worktrees")
        provenance = Path(self.config["hicar_build_provenance"])
        if not provenance.is_file() or not Path(f"{provenance}.ready").is_file():
            raise RuntimeError(f"missing complete HICAR build provenance: {provenance}")
        provenance_lines = provenance.read_text().splitlines()
        build = dict(
            line.split("=", 1)
            for line in provenance_lines
            if "=" in line and not line.startswith("---")
        )
        if build.get("source_commit") != hicar_source["commit"]:
            raise RuntimeError("HICAR executable was not built from the pinned submodule commit")
        empty_diff = hashlib.sha256(b"").hexdigest()
        if build.get("source_diff_sha256", empty_diff) != empty_diff:
            raise RuntimeError("campaign executable was built from an uncommitted HICAR patch")
        executable = Path(self.config["hicar_executable"]).resolve()
        recorded_executable = Path(build.get("executable", ""))
        if recorded_executable.resolve() != executable:
            raise RuntimeError("HICAR executable path differs from its build provenance")
        expected_digests = set()
        for line in provenance_lines:
            fields = line.split(maxsplit=1)
            if len(fields) == 2:
                digest, recorded_path = fields
                if len(digest) == 64 and recorded_path.removeprefix("*") == str(recorded_executable):
                    expected_digests.add(digest)
        with executable.open("rb") as stream:
            actual_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if expected_digests != {actual_digest}:
            raise RuntimeError("HICAR executable SHA-256 differs from its build provenance")
        manifest = self.root / "campaign.json"
        if manifest.exists():
            previous = json.loads(manifest.read_text(encoding="utf-8"))
            previous_config = previous.get("config", {})
            operational_keys = {
                "max_attempts", "input_partitions", "max_active_inputs", "input_memory",
                "input_cpus", "input_column_workers",
                "input_time", "input_exclusive", "model_partition", "model_time",
                "max_active_models", "model_max_partition_fraction", "model_partition_target_nodes",
                "gpu_metrics_interval_seconds", "input_lookahead_segments",
                "input_lookahead_chains", "preemptible_overflow",
                "streaming_start_records", "max_preemptible_models",
                WIND_10M_CEILING_KEY,
                WIND_MACH_CEILING_KEY,
                WIND_ITERATIONS_KEY,
                *FORCING_OPTIMIZATION_KEYS,
            }
            if allow_repo_relocation:
                operational_keys.add("repo_root")
            if allow_season_subset and retains_season_definitions(
                previous_config.get("seasons", []), self.config["seasons"]
            ):
                operational_keys.add("seasons")
            changes = sorted(
                key for key in previous_config.keys() | self.config.keys()
                if key not in operational_keys and previous_config.get(key) != self.config.get(key)
            )
            if changes:
                raise RuntimeError(f"campaign configuration differs from its manifest: {changes}")
            if previous.get("hicar_source", {}).get("commit") != hicar_source["commit"]:
                raise RuntimeError("campaign HICAR commit differs from its manifest")
            if previous.get("hicar_executable_sha256", actual_digest) != actual_digest:
                raise RuntimeError("campaign executable SHA-256 differs from its manifest")
        else:
            payload = {
                "config": self.config,
                "coordinator_source": coordinator_source,
                "hicar_source": hicar_source,
                "hicar_build_provenance": str(provenance),
                "hicar_executable_sha256": actual_digest,
            }
            atomic_write_text(manifest, json.dumps(payload, indent=2, sort_keys=True) + "\n")

    def paths(self, season: Season, when: datetime) -> tuple[Path, Path]:
        # LBC products embed the complete runtime-domain hash, including the
        # season-specific land initialization. Never alias products by valid
        # time alone.
        forcing = self.forcing / season.name / f"rea_l_hicar_{stamp(when)}.nc"
        return forcing, forcing.with_suffix(".lbc.nc")

    def input_ready(self, forcing: Path, boundary: Path) -> bool:
        paths = (forcing, boundary) if self.use_sparse_lbc else (forcing,)
        for path in paths:
            if not Path(f"{path}.ready").is_file():
                return False
            try:
                if path.stat().st_size == 0 or not path.is_file():
                    return False
            except FileNotFoundError:
                return False
        return True

    def submit_job(
        self, script: Path, environment: dict[str, str], job_name: str, *,
        partition: str, sbatch_options: tuple[str, ...] = (),
    ) -> str:
        options = {} if self.submission_stop_at is None else {"stop_at": self.submission_stop_at}
        return submit(
            script, environment, job_name, partition=partition,
            sbatch_options=sbatch_options, **options,
        )

    def input_candidates(self, *, bounded: bool = True) -> Iterator[tuple[Season, datetime, Path]]:
        """Yield unbounded or segment-bounded input work in deterministic order."""
        if self.input_lookahead_segments is None or not bounded:
            unique: dict[tuple[str, datetime], tuple[Season, Path]] = {}
            for season in self.seasons:
                for when in hours(season.start, season.end):
                    unique.setdefault((season.name, when), (season, season.static))
            for key in sorted(unique):
                season, static = unique[key]
                yield season, key[1], static
            return

        # Build one ordered, de-duplicated horizon per active season. Adjacent
        # segments share their endpoint forcing record, so preserve it only
        # once. Interleave the season horizons to prevent a long first season
        # from occupying the complete submission cap.
        horizons: list[list[tuple[Season, datetime, Path]]] = []
        for season in self.seasons:
            windows = list(segments(season.start, season.end, self.segment_hours))
            first_incomplete = next(
                (
                    index
                    for index, (start, end) in enumerate(windows)
                    if completed_attempt(
                        self.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
                    )
                    is None
                ),
                None,
            )
            if first_incomplete is None:
                continue
            start, end = windows[first_incomplete]
            frontier = self.root / season.name / f"{first_incomplete:03d}_{stamp(start)}_{stamp(end)}"
            if segment_validation_failure(frontier):
                continue
            final = min(
                len(windows),
                first_incomplete + self.input_lookahead_segments + 1,
            )
            seen: set[datetime] = set()
            horizon: list[tuple[Season, datetime, Path]] = []
            for start, end in windows[first_incomplete:final]:
                for when in hours(start, end):
                    if when not in seen:
                        seen.add(when)
                        horizon.append((season, when, season.static))
            horizons.append(horizon)
            if self.input_lookahead_chains is not None and len(horizons) >= self.input_lookahead_chains:
                break

        for position in range(max((len(item) for item in horizons), default=0)):
            for horizon in horizons:
                if position < len(horizon):
                    yield horizon[position]

    def prepare_inputs(self, *, bounded: bool = True) -> int:
        input_jobs = self.root / "input_jobs"
        input_jobs.mkdir(parents=True, exist_ok=True)
        self.input_numba_cache.mkdir(parents=True, exist_ok=True)
        live_jobs = active_slurm_jobs()
        active_by_partition = {partition: 0 for partition in self.input_partitions}
        counted_jobs: set[str] = set()
        for job_file in input_jobs.glob("*/*/attempt-*.job"):
            job = job_file.read_text().strip()
            live = live_jobs.get(job)
            if live is None or job in counted_jobs:
                continue
            active_by_partition[live[1]] = active_by_partition.get(live[1], 0) + 1
            counted_jobs.add(job)
        per_partition = max(1, self.max_active_inputs // len(self.input_partitions))
        submitted = 0
        for season, when, static in self.input_candidates(bounded=bounded):
            season_name = season.name
            forcing, boundary = self.paths(season, when)
            if self.input_ready(forcing, boundary):
                continue
            directory = input_jobs / season_name / stamp(when)
            directory.mkdir(parents=True, exist_ok=True)
            previous = submitted_attempt(directory, self.max_attempts)
            if previous and previous[1] in ACTIVE_SLURM_STATES:
                continue
            paths = (forcing, boundary) if self.use_sparse_lbc else (forcing,)
            if any(Path(f"{path}.ready").exists() for path in paths):
                if self.input_ready(forcing, boundary):
                    continue
                raise RuntimeError(f"incomplete published forcing record: {forcing}")
            attempt = 1 if previous is None else previous[0] + 1
            if attempt > self.max_attempts:
                raise RuntimeError(f"input {when.strftime(TIME)} failed {self.max_attempts} times")
            if sum(active_by_partition.values()) >= self.max_active_inputs:
                continue
            partition = next(
                (
                    item
                    for item in self.input_partitions
                    if active_by_partition[item] < per_partition
                ),
                None,
            )
            if partition is None:
                continue
            job = self.submit_job(
                self.repo
                / "case_studies/swiss_200m/scripts/produce_hicarprep_target_record_balfrin.sbatch",
                {
                    "REPO_ROOT": str(self.repo),
                    "VALID_TIME": when.strftime(TIME),
                    "HICAR_FORCING_OUTPUT": str(forcing),
                    "HICAR_STATIC_DOMAIN": str(static),
                    "HICAR_STATIC_SHA256": season.static_sha256 or "",
                    "HICARPREP_RBF_WEIGHTS": self.config["rbf_weights"],
                    "HICARPREP_VECTOR_WEIGHTS": self.config.get("vector_weights", ""),
                    "HICARPREP_COLUMN_WORKERS": str(self.input_column_workers),
                    "HICARPREP_RBF_BACKEND": self.input_rbf_backend,
                    "HICARPREP_RBF_THREADS": str(self.input_rbf_threads),
                    "HICARPREP_PRESSURE_BACKEND": self.input_pressure_backend,
                    "HICARPREP_REUSE_PRESSURE_TERMS": "1" if self.input_reuse_pressure_terms else "0",
                    "HICARPREP_OMIT_DERIVED_FIELDS": "1" if self.input_omit_derived_fields else "0",
                    "NUMBA_CACHE_DIR": str(self.input_numba_cache),
                    "HICARPREP_WRITE_LBC": "1" if self.use_sparse_lbc else "0",
                    "HICAR_PYTHON": self.config["python"],
                },
                "hp-" + when.strftime("%m%d%H"),
                partition=partition,
                sbatch_options=(
                    f"--cpus-per-task={self.input_cpus}",
                    f"--mem={self.input_memory}",
                    f"--time={self.input_time}",
                    *(("--exclusive",) if self.input_exclusive else ()),
                ),
            )
            (directory / f"attempt-{attempt}.job").write_text(job + "\n")
            active_by_partition[partition] += 1
            submitted += 1
        return submitted

    def inputs_complete(self) -> bool:
        return all(
            self.input_ready(forcing, boundary)
            for season in self.seasons
            for when in hours(season.start, season.end)
            for forcing, boundary in (self.paths(season, when),)
        )

    def segment_input_plan(
        self, season: Season, segment_root: Path, start: datetime, end: datetime
    ) -> tuple[list[tuple[Path, Path]], Path, Path]:
        """Return the records and list paths used by one model segment."""
        list_start = season.start if self.full_season_input_lists else start
        list_end = season.end if self.full_season_input_lists else end
        records = [self.paths(season, when) for when in hours(list_start, list_end)]
        list_root = self.root / season.name if self.full_season_input_lists else segment_root
        return records, list_root / "forcing.txt", list_root / "lbc.txt"

    def active_model_attempts(self) -> dict[str, str]:
        live_jobs = active_slurm_jobs()
        return {
            job: live_jobs[job][1]
            for job_file in self.root.glob("*/*/attempt-*.job")
            if (job := job_file.read_text().strip()) in live_jobs
        }

    def validate_model_partition_capacity(self) -> None:
        if self.model_max_partition_fraction is None:
            return
        fields = validate_partition(self.model_partition)
        total_nodes = self.model_partition_target_nodes
        if total_nodes is None:
            try:
                total_nodes = int(fields["TotalNodes"])
            except (KeyError, ValueError) as error:
                raise RuntimeError(
                    f"cannot determine node capacity of {self.model_partition}"
                ) from error
        requested = self.model_nodes * self.max_active_models
        allowed = total_nodes * self.model_max_partition_fraction
        if requested > allowed:
            raise RuntimeError(
                f"configured model concurrency requests {requested}/{total_nodes} "
                f"nodes on {self.model_partition}, exceeding the "
                f"{self.model_max_partition_fraction:.0%} limit"
            )

    def submit_segments(self) -> int:
        submitted = 0
        live_models = self.active_model_attempts()
        overflow_active = sum(
            partition == "preemptible" for partition in live_models.values()
        ) if self.preemptible_overflow else 0
        normal_active = len(live_models) - overflow_active
        if normal_active >= self.max_active_models and (
            overflow_active >= self.max_preemptible_models
        ):
            return 0
        self.validate_model_partition_capacity()
        eligible_chains = 0
        for season in self.seasons:
            previous_restart: Path | None = None
            previous_wind_iterations = 2
            wind_iterations = self.wind_iterations.get(season.name, 2)
            for index, (start, end) in enumerate(
                segments(season.start, season.end, self.segment_hours)
            ):
                segment_root = self.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
                segment_root.mkdir(parents=True, exist_ok=True)
                completed = completed_attempt(segment_root)
                if completed:
                    report = json.loads((completed / "segment.json").read_text())
                    previous_restart = Path(report["restart"])
                    previous_wind_iterations = report.get("wind_iterations") or 2
                    continue
                if segment_validation_failure(segment_root):
                    break
                # A chain is intentionally serial; another season may proceed independently.
                if index and previous_restart is None:
                    break
                eligible_chains += 1
                partition = self.model_partition
                if self.preemptible_overflow and eligible_chains > self.max_active_models:
                    if (eligible_chains > self.max_active_models + self.max_preemptible_models
                            or overflow_active >= self.max_preemptible_models):
                        return submitted
                    partition = "preemptible"
                elif normal_active >= self.max_active_models:
                    break
                records, forcing_list, boundary_list = self.segment_input_plan(
                    season, segment_root, start, end
                )
                start_records = self.streaming_start_records
                if any(segment_root.glob("attempt-*/segment.forcing_timeout")):
                    start_records = None
                if not all(
                    self.input_ready(forcing, boundary)
                    for forcing, boundary in records[:start_records]
                ):
                    break
                next_attempt = next_model_attempt(
                    segment_root, self.max_attempts, overflow_enabled=self.preemptible_overflow,
                    partition=partition,
                )
                if next_attempt is None:
                    break
                attempt, failures = next_attempt
                if failures >= self.max_attempts:
                    raise RuntimeError(
                        f"segment {season.name}/{index} failed {self.max_attempts} times"
                    )
                atomic_write_text(forcing_list, "".join(f'"{item[0]}"\n' for item in records))
                if self.use_sparse_lbc:
                    atomic_write_text(boundary_list, "".join(f'"{item[1]}"\n' for item in records))
                else:
                    boundary_list.unlink(missing_ok=True)
                run_dir = segment_root / f"attempt-{attempt}"
                run_dir.mkdir(exist_ok=True)
                environment = {
                    "REPO_ROOT": str(self.repo),
                    "HICAR_EXE": self.config["hicar_executable"],
                    "HICAR_SUPPORT_DIR": self.config["hicar_support_dir"],
                    "HICAR_BUILD_PROVENANCE": self.config["hicar_build_provenance"],
                    "HICAR_STATIC_FILE": str(season.static),
                    "HICAR_STATIC_SHA256": season.static_sha256 or "",
                    "HICAR_FORCING_MASS_VERTICAL_COORDINATE": self.config.get(
                        "forcing_mass_vertical_coordinate", ""
                    ),
                    "HICAR_PYTHON": self.config["python"],
                    "FORCING_FILE_LIST": str(forcing_list),
                    "SPARSE_LBC_FILE_LIST": (str(boundary_list) if self.use_sparse_lbc else ""),
                    "SEGMENT_START": start.strftime(TIME),
                    "SEGMENT_END": end.strftime(TIME),
                    "SEGMENT_RUN_DIR": str(run_dir),
                    "RESTART_INPUT": str(previous_restart or ""),
                    "HICAR_WIND_ITERATIONS": (
                        str(wind_iterations)
                        if season.name in self.wind_iterations or previous_wind_iterations != wind_iterations
                        else ""
                    ),
                    "HICAR_PREVIOUS_WIND_ITERATIONS": (
                        str(previous_wind_iterations)
                        if previous_restart is not None and previous_wind_iterations != wind_iterations
                        else ""
                    ),
                    "OUTPUT_PROFILE": self.output_profile,
                    "OUTPUT_INTERVAL": str(self.output_interval),
                    "HICAR_RADIATION_UPDATE_INTERVAL": str(self.radiation_update_interval),
                    "HICAR_RADIATION_SCHEME": self.radiation_scheme,
                    "HICAR_RRTMGP_BLOCK_N": str(self.rrtmgp_block_n),
                    "HICAR_STREAMING_START_RECORDS": "" if start_records is None else str(start_records),
                    "HICAR_DISABLE_SX": "1" if self.config.get("disable_sx", False) else "0",
                    "HICAR_ALPHA_CONST": str(self.config.get("alpha_const", 1.0)),
                    "HICAR_SX_DMAX": str(self.config.get("sx_dmax", 600.0)),
                    "HICAR_OUTPUT_DEFLATE_LEVEL": str(self.config.get("output_deflate_level", 0)),
                    "HICAR_RRTMGP_DIAGNOSE_PRESSURE": (
                        "1" if self.config.get("rrtmgp_diagnose_pressure", False) else "0"
                    ),
                    "HICAR_RRTMGP_PRESSURE_FLOOR": (
                        "1" if self.config.get("rrtmgp_pressure_floor", False) else "0"
                    ),
                    "HICAR_BATCH_ADVECTION": "1" if self.config.get("batch_advection", False) else "0",
                    "HICAR_MAX_WIND_SPEED_MS": (
                        "" if self.max_wind_speed_ms is None else str(self.max_wind_speed_ms)
                    ),
                    "HICAR_MAX_SUSTAINED_WIND_SPEED_MS": (
                        "" if self.max_sustained_wind_speed_ms is None
                        else str(self.max_sustained_wind_speed_ms)
                    ),
                    "HICAR_MAX_SUSTAINED_WIND_SPEED_10M_MS": str(
                        self.wind_10m_ceilings.get(season.name, "")
                    ),
                    "HICAR_MAX_HOURLY_WIND_MACH": str(self.wind_mach_ceilings.get(season.name, "")),
                    "HICAR_ALLOW_MISSING_RESTART_DOMAIN_PROVENANCE": (
                        "1"
                        if self.config.get("allow_missing_restart_domain_provenance", False)
                        else "0"
                    ),
                    "HICAR_ALLOW_INPUT_SUPERSET": ("1" if self.full_season_input_lists else "0"),
                    "HICAR_ACC_SYNCHRONOUS": ("1" if self.acc_synchronous else "0"),
                    "HICAR_DEFER_UPLOADS": ("1" if self.defer_uploads else "0"),
                    "HICAR_GPU_METRICS_INTERVAL_SECONDS": str(self.gpu_metrics_interval_seconds),
                    "HICAR_GPU_MIN_MEMORY_MIB": str(self.model_gpu_min_memory_mib),
                }
                job = self.submit_job(
                    self.repo
                    / "case_studies/swiss_200m/scripts/run_rea_l_stream_chunk_balfrin.sbatch",
                    environment,
                    f"hc-{season.name[:3]}-{index:03d}-a{attempt}",
                    partition=partition,
                    sbatch_options=(
                        f"--nodes={self.model_nodes}",
                        f"--time={self.model_time}",
                        "--no-requeue",
                    ),
                )
                atomic_write_text(segment_root / f"attempt-{attempt}.job", job + "\n")
                submitted += 1
                if self.preemptible_overflow and partition == "preemptible":
                    overflow_active += 1
                else:
                    normal_active += 1
                if normal_active >= self.max_active_models and (
                    overflow_active >= self.max_preemptible_models
                ):
                    return submitted
                break
        return submitted

    def submit_wind_archive(self) -> bool:
        """Keep at most one CPU archive job in flight for this campaign."""
        if self.wind_archive is None:
            return False
        live = active_slurm_jobs()
        if any(record.read_text().strip() in live
               for record in self.root.glob("*/*/attempt-*/archive_jobs/attempt-*.job")):
            return False
        for season in self.seasons:
            for index, (start, end) in enumerate(segments(season.start, season.end, self.segment_hours)):
                segment_root = self.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
                attempt = completed_attempt(segment_root)
                if attempt is None or (attempt / "archive" / "archive.ready").is_file():
                    continue
                jobs = attempt / "archive_jobs"
                jobs.mkdir(exist_ok=True)
                previous = submitted_attempt(jobs, self.max_attempts)
                if previous and previous[1] in ACTIVE_SLURM_STATES:
                    return False
                number = 1 if previous is None else previous[0] + 1
                if number > self.max_attempts:
                    raise RuntimeError(f"wind archiving failed {self.max_attempts} times: {attempt}")
                job = self.submit_job(
                    self.repo / "case_studies/swiss_200m/scripts/archive_wind_segment_balfrin.sbatch",
                    {
                        "REPO_ROOT": str(self.repo), "HICAR_PYTHON": self.config["python"],
                        "WIND_ARCHIVE_ATTEMPT": str(attempt), "WIND_ARCHIVE_MASK": self.wind_archive["mask"],
                        "WIND_ARCHIVE_STEP_MS": str(self.archive_step_ms),
                        "WIND_ARCHIVE_DIAGNOSTIC_HOURS": str(self.archive_diagnostic_hours),
                        "WIND_ARCHIVE_DEFLATE": str(self.archive_deflate),
                    },
                    f"wa-{season.name[:3]}-{index:03d}-a{number}",
                    partition="pp-long",
                    sbatch_options=(
                        f"--chdir={jobs}", f"--output={jobs}/slurm-%j.out",
                        f"--error={jobs}/slurm-%j.err", "--no-requeue",
                    ),
                )
                atomic_write_text(jobs / f"attempt-{number}.job", job + "\n")
                return True
        return False

    def submit_monthly_checkpoint(self) -> bool:
        if self.monthly_archive_root is None or not any(self.monthly_windows.values()):
            return False
        live = active_slurm_jobs()
        if any(record.read_text().strip() in live
               for record in self.root.glob("*/*/attempt-*/monthly_restart_jobs/attempt-*.job")):
            return False
        for season in self.seasons:
            for index, start, end in self.monthly_windows[season.name]:
                target = monthly_destination(self.monthly_archive_root, season.name, end)
                segment_root = self.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
                attempt = completed_attempt(segment_root)
                if attempt is None or (target / "checkpoint.ready").is_file():
                    continue
                jobs = attempt / "monthly_restart_jobs"
                jobs.mkdir(exist_ok=True)
                previous = submitted_attempt(jobs, self.max_attempts)
                if previous and previous[1] in ACTIVE_SLURM_STATES:
                    return False
                number = 1 if previous is None else previous[0] + 1
                if number > self.max_attempts:
                    raise RuntimeError(f"monthly checkpoint archiving failed {self.max_attempts} times: {attempt}")
                job = self.submit_job(
                    self.repo / "case_studies/swiss_200m/scripts/archive_monthly_restart_balfrin.sbatch",
                    {
                        "REPO_ROOT": str(self.repo), "HICAR_PYTHON": self.config["python"],
                        "MONTHLY_RESTART_ATTEMPT": str(attempt),
                        "MONTHLY_RESTART_DESTINATION": str(target),
                        "MONTHLY_RESTART_DEFLATE": str(self.monthly_archive_deflate),
                    },
                    f"mr-{season.name[:3]}-{end:%Y%m}-a{number}",
                    partition="pp-long",
                    sbatch_options=(
                        f"--chdir={jobs}", f"--output={jobs}/slurm-%j.out",
                        f"--error={jobs}/slurm-%j.err", "--no-requeue",
                    ),
                )
                atomic_write_text(jobs / f"attempt-{number}.job", job + "\n")
                return True
        return False

    def status(self) -> dict:
        result = {}
        for season in self.seasons:
            total = complete = archived = 0
            blocked = None
            for index, (start, end) in enumerate(
                segments(season.start, season.end, self.segment_hours)
            ):
                total += 1
                root = self.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
                attempt = completed_attempt(root)
                complete += attempt is not None
                if attempt is None and blocked is None:
                    blocked = segment_validation_failure(root)
                if self.wind_archive is not None and attempt:
                    archived += (attempt / "archive" / "archive.ready").is_file()
            result[season.name] = {"complete_segments": complete, "total_segments": total}
            if blocked is not None:
                result[season.name]["validation_blocker"] = str(blocked)
            if self.wind_archive is not None:
                result[season.name]["archived_segments"] = archived
            if self.monthly_archive_root is not None:
                windows = self.monthly_windows[season.name]
                result[season.name].update(
                    expected_monthly_checkpoints=len(windows),
                    archived_monthly_checkpoints=sum(
                        (monthly_destination(self.monthly_archive_root, season.name, end)
                         / "checkpoint.ready").is_file()
                        for _, _, end in windows
                    ),
                )
        return result

    def complete(self) -> bool:
        completed_key = "complete_segments" if self.wind_archive is None else "archived_segments"
        return all(
            item[completed_key] == item["total_segments"]
            and item.get("archived_monthly_checkpoints") == item.get("expected_monthly_checkpoints")
            for item in self.status().values()
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument(
        "--watch", action="store_true", help="poll and retry until all chains finish"
    )
    parser.add_argument(
        "--inputs-only",
        action="store_true",
        help="prepare forcing but do not submit model segments",
    )
    parser.add_argument("--poll-seconds", type=int, default=60)
    args = parser.parse_args()
    campaign = Campaign(args.config)

    def operate() -> int:
        campaign.initialize()
        while True:
            # --inputs-only retains its established meaning of preparing the full
            # campaign. A bounded horizon advances only through completed model
            # segments and would otherwise stall forever in inputs-only mode.
            campaign.prepare_inputs(bounded=not args.inputs_only)
            if not args.inputs_only:
                campaign.submit_wind_archive()
                campaign.submit_monthly_checkpoint()
                campaign.submit_segments()
            print(json.dumps(campaign.status(), indent=2, sort_keys=True), flush=True)
            done = campaign.inputs_complete() if args.inputs_only else campaign.complete()
            if done or not args.watch:
                return 0
            time.sleep(args.poll_seconds)

    # One-shot commands retain their existing composable behavior. Only a
    # persistent reconciler claims exclusive campaign-controller ownership.
    if not args.watch:
        return operate()
    try:
        with WatchControllerLock(campaign.root, campaign.config_path):
            return operate()
    except ControllerLockError as error:
        parser.error(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
