import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_every_slurm_script_names_one_reviewed_partition() -> None:
    allowed = {"debug", "short", "normal", "preemptible", "pp-short", "pp-long"}
    failures = []
    for path in ROOT.rglob("*.sbatch"):
        if ".git" in path.parts or "HICAR" in path.parts:
            continue
        partitions = [
            line.split("=", 1)[1].strip()
            for line in path.read_text(errors="replace").splitlines()
            if line.strip().startswith("#SBATCH --partition=")
        ]
        if len(partitions) != 1 or partitions[0] not in allowed:
            failures.append((str(path.relative_to(ROOT)), partitions))
    assert failures == []


@pytest.mark.parametrize(
    ("groups", "accepted"),
    [("ALL", True), ("s83disp,s83", True), ("s83opr,s83disp,ALLfoo", False), ("", False)],
)
def test_partition_check_uses_exact_group_names(tmp_path: Path, groups: str, accepted: bool) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_text(
        "#!/bin/sh\n"
        'test "$*" = "show partition pp-long -o" || exit 3\n'
        'printf "PartitionName=pp-long AllowGroups=%s TotalNodes=14\\n" "$TEST_GROUPS"\n'
    )
    scontrol.chmod(0o755)
    result = subprocess.run(
        ["bash", str(ROOT / "scripts/check_slurm_partition.sh"), "pp-long"],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "TEST_GROUPS": groups},
        capture_output=True,
        text=True,
    )
    assert result.returncode == (0 if accepted else 2)
    if accepted:
        assert "TotalNodes=14" in result.stdout
    else:
        assert result.stdout == ""


def test_hicarprep_record_is_validated_before_publication() -> None:
    text = (
        ROOT
        / "case_studies/swiss_200m/scripts/produce_hicarprep_target_record_balfrin.sbatch"
    ).read_text()
    assert 'boundary_args=(--boundary "$staged_boundary")' in text
    assert 'validation_boundary_args=(--boundary-file "$staged_boundary")' in text
    assert '--output "$staged_output" "${boundary_args[@]}"' in text
    assert '--forcing-file "$staged_output" "${validation_boundary_args[@]}"' in text
    validation = text.index('--forcing-file "$staged_output"')
    publish_forcing = text.index('mv "$staged_output" "$output"')
    publish_boundary = text.index('mv "$staged_boundary" "$boundary"')
    ready = text.index('touch "$output.ready" "$boundary.ready"', publish_boundary)
    assert validation < publish_forcing < publish_boundary < ready
