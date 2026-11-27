"""Read atomically published segment reports and completed legacy attempts."""

from __future__ import annotations

import json
from pathlib import Path


def completed_report(attempt: Path) -> dict | None:
    path = attempt / "segment.json"
    legacy_complete = (attempt / "segment.complete").is_file()
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"{path}: expected a regular segment report")
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as error:
        if legacy_complete:
            raise ValueError(f"{attempt}: segment.complete lacks a readable segment.json") from error
        # An interrupted legacy writer could leave an unmarked partial report.
        return None
    if isinstance(report, dict) and (legacy_complete or report.get("status") == "complete"):
        return report
    if legacy_complete:
        raise ValueError(f"{path}: expected a JSON object")
    return None


def completed_attempt(segment_root: Path) -> Path | None:
    attempts = [
        attempt for attempt in segment_root.glob("attempt-*")
        if attempt.is_dir() and completed_report(attempt) is not None
    ]
    if len(attempts) > 1:
        raise ValueError(f"{segment_root}: expected at most one completed attempt, found {len(attempts)}")
    return attempts[0] if attempts else None
