"""Select and verify monthly HICAR restart archives."""

from datetime import datetime, timedelta
import json
from pathlib import Path
import re

if __package__:
    from .wind_archive_receipts import file_sha256
else:
    from wind_archive_receipts import file_sha256


def month_boundary(value: datetime) -> bool:
    return value.day == 1 and not (value.hour or value.minute or value.second or value.microsecond)


def monthly_destination(root: Path, season: str, end: datetime) -> Path:
    return root / season / end.strftime("%Y-%m-%dT%H%MZ")


def monthly_segments(start: datetime, end: datetime, segment_hours: float):
    """Yield the index and times of segments ending at midnight on the first."""
    boundary = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    step = timedelta(hours=segment_hours)
    while boundary < end:
        boundary = boundary.replace(year=boundary.year + 1, month=1) if boundary.month == 12 else (
            boundary.replace(month=boundary.month + 1)
        )
        if boundary > end:
            break
        count, remainder = divmod(boundary - start, step)
        if remainder and boundary != end:
            raise ValueError(f"segment cadence misses the calendar-month checkpoint at {boundary.isoformat()}")
        index = count if remainder else count - 1
        yield index, start + index * step, boundary


def checkpoint_archive_receipt(
    destination: Path, report_path: Path, *, source_sha256: str | None = None,
    require_ready: bool = True,
) -> dict:
    receipt_path = destination / "checkpoint.json"
    ready = destination / "checkpoint.ready"
    if destination.is_symlink() or receipt_path.is_symlink():
        raise ValueError(f"{destination}: expected a regular checkpoint archive")
    if require_ready and (ready.is_symlink() or not ready.is_file()):
        raise ValueError(f"{destination}: checkpoint archive is unready")
    try:
        payload = json.loads(receipt_path.read_text())
        report = json.loads(report_path.read_text())
        filename = Path(report["restart"]).name
        archived = destination / filename
        if (payload["schema_version"] != 1 or payload["status"] != "validated"
                or payload["segment_report_sha256"] != file_sha256(report_path)
                or payload["restart_time"] != report["end"] or payload["filename"] != filename
                or archived.is_symlink() or not archived.is_file()
                or archived.stat().st_size != payload["archive_bytes"]
                or (source_sha256 is not None and payload["source_sha256"] != source_sha256)
                or not all(re.fullmatch(r"[0-9a-f]{64}", payload[key])
                           for key in ("source_sha256", "archive_sha256"))):
            raise ValueError("checkpoint receipt does not match the segment")
    except (KeyError, TypeError, ValueError, OSError) as error:
        raise ValueError(f"{destination}: invalid checkpoint archive: {error}") from error
    return payload
