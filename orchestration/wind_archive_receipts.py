"""Validate the publication receipt for a completed segment's wind archive."""

import hashlib
import json
from pathlib import Path
import re


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def wind_archive_inventory(attempt: Path) -> tuple[Path, dict]:
    directory = attempt / "archive"
    report_path = attempt / "segment.json"
    ready, receipt = directory / "archive.ready", directory / "archive.json"
    if directory.is_symlink() or any(path.is_symlink() or not path.is_file()
                                     for path in (ready, receipt)):
        raise ValueError(f"{directory}: wind archive lacks a regular publication receipt")
    payload = json.loads(receipt.read_text())
    report = json.loads(report_path.read_text())
    inventory = payload.get("files")
    if (payload.get("schema_version") != 1 or payload.get("status") != "validated"
            or payload["options"]["segment_report_sha256"] != file_sha256(report_path)
            or not isinstance(inventory, dict) or len(inventory) != report["output_files"]):
        raise ValueError(f"{receipt}: archive provenance differs from the segment")
    for name, item in inventory.items():
        path = directory / name
        if (Path(name).name != name or not name.endswith(".nc")
                or path.is_symlink() or not path.is_file()
                or path.stat().st_size != item["archive_bytes"]
                or not all(re.fullmatch(r"[0-9a-f]{64}", item[key])
                           for key in ("source_sha256", "archive_sha256"))):
            raise ValueError(f"{receipt}: invalid archive entry {name!r}")
    return receipt, inventory
