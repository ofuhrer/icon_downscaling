from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path

import pytest

from case_studies.swiss_200m.scripts import supervise_annual_wind as annual
import scripts.restart_transition_provenance as restart_provenance
from orchestration.cleanup_campaign_payloads import (
    ActiveJob,
    CleanupSafetyError,
    apply_plan,
    build_plan,
)
from orchestration.rd_campaign import Campaign, hours, segments, stamp
from orchestration.monthly_checkpoints import monthly_destination
from orchestration.segment_reports import completed_attempt
from orchestration.wind_archive_receipts import file_sha256
from scripts.restart_transition_provenance import (
    publish_receipt,
    receipt_path,
    validate_receipt,
)


def configured_campaign(tmp_path: Path, *, full_season_input_lists: bool = False) -> Campaign:
    config = {
        "root": str(tmp_path / "campaign"),
        "repo_root": str(tmp_path / "source"),
        "forcing_dir": str(tmp_path / "forcing"),
        "python": "python3",
        "hicar_executable": "HICAR_gpu",
        "hicar_support_dir": "run",
        "hicar_build_provenance": "build.txt",
        "rbf_weights": "weights.nc",
        "full_season_input_lists": full_season_input_lists,
        "segment_hours": 1,
        "use_sparse_lbc": False,
        "seasons": [
            {
                "name": "winter",
                "start": "2020-01-01T00:00:00",
                "end": "2020-01-01T04:00:00",
                "static": str(tmp_path / "static.nc"),
                "static_sha256": "a" * 64,
            }
        ],
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    campaign = Campaign(path)
    campaign.root.mkdir(parents=True)
    (campaign.root / "campaign.json").write_text(
        json.dumps({"coordinator_source": {"commit": "c" * 40}}), encoding="utf-8"
    )
    return campaign


def write_manifest(campaign: Campaign, when: datetime, payload: bytes = b"forcing") -> Path:
    season = campaign.seasons[0]
    forcing, _ = campaign.paths(season, when)
    forcing.parent.mkdir(parents=True, exist_ok=True)
    forcing.write_bytes(payload)
    Path(f"{forcing}.ready").touch()
    digest = "b" * 64
    manifest = Path(f"{forcing}.hicarprep-manifest.json")
    manifest.write_text(
        json.dumps(
            {
                "schema": "hicarprep-target-forcing-manifest-v1",
                "status": "PASS",
                "valid_time": when.strftime("%Y-%m-%dT%H:%M:%S"),
                "forcing_file": str(forcing),
                "forcing_sha256": digest,
                "output": {"path": str(forcing), "sha256": digest},
                "static": {"path": str(season.static), "sha256": "a" * 64},
            }
        ),
        encoding="utf-8",
    )
    return forcing


def complete_segment(campaign: Campaign, index: int) -> Path:
    season = campaign.seasons[0]
    start, end = list(segments(season.start, season.end, campaign.segment_hours))[index]
    root = campaign.root / season.name / f"{index:03d}_{stamp(start)}_{stamp(end)}"
    attempt = root / "attempt-1"
    attempt.mkdir(parents=True)
    payload = {
        "end": end.strftime("%Y-%m-%dT%H:%M:%S"),
        "forcing_records": len(list(hours(start, end))),
        "restart": str(attempt / "restart" / f"checkpoint-{stamp(end)}.nc"),
        "restart_time": end.strftime("%Y-%m-%dT%H:%M:%S"),
        "start": start.strftime("%Y-%m-%dT%H:%M:%S"),
        "status": "complete",
    }
    (attempt / "segment.json").write_text(json.dumps(payload), encoding="utf-8")
    terminal = Path(payload["restart"])
    terminal.parent.mkdir(parents=True)
    terminal.write_bytes(f"restart-{index}".encode())
    if index:
        previous_start, previous_end = list(
            segments(season.start, season.end, campaign.segment_hours)
        )[index - 1]
        previous_root = (
            campaign.root
            / season.name
            / f"{index - 1:03d}_{stamp(previous_start)}_{stamp(previous_end)}"
        )
        previous = completed_attempt(previous_root)
        assert previous is not None
        previous_report = json.loads((previous / "segment.json").read_text(encoding="utf-8"))
        previous_terminal = Path(previous_report["restart"])
        (attempt / "restart" / previous_terminal.name).symlink_to(previous_terminal)
        publish_receipt(
            previous,
            attempt,
            season=season.name,
            predecessor_index=index - 1,
            successor_index=index,
            campaign_commit="c" * 40,
            attestor_commit="d" * 40,
        )
    return attempt


def populate(campaign: Campaign) -> list[Path]:
    season = campaign.seasons[0]
    return [write_manifest(campaign, when) for when in hours(season.start, season.end)]


def test_raw_wind_cleanup_checks_archive_bytes_before_unlink(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    attempt = complete_segment(campaign, 0)
    report = attempt / "segment.json"
    report.write_text(json.dumps(json.loads(report.read_text()) | {
        "output_profile": "wind_climatology", "output_files": 1,
    }))
    raw = attempt / "output" / "wind.nc"
    archived = attempt / "archive" / raw.name
    raw.parent.mkdir()
    archived.parent.mkdir()
    raw.write_bytes(b"uncompressed")
    archived.write_bytes(b"packed")
    (archived.parent / "archive.json").write_text(json.dumps({
        "schema_version": 1, "status": "validated",
        "options": {"segment_report_sha256": file_sha256(report)},
        "files": {raw.name: {
            "source_bytes": raw.stat().st_size, "archive_bytes": archived.stat().st_size,
            "source_sha256": file_sha256(raw), "archive_sha256": file_sha256(archived),
        }},
    }))
    (archived.parent / "archive.ready").touch()
    assert not build_plan(campaign, [])["targets"]
    plan = build_plan(campaign, [], include_archived_wind_output=True)
    assert [item["path"] for item in plan["targets"]] == [str(raw)]
    archived.write_bytes(b"broken")
    with pytest.raises(CleanupSafetyError, match="archive or original payload changed"):
        apply_plan(campaign, plan, plan["plan_sha256"], [])
    assert raw.is_file()
    archived.write_bytes(b"packed")
    apply_plan(campaign, plan, plan["plan_sha256"], [])
    assert not raw.exists()
    assert archived.read_bytes() == b"packed"


def test_monthly_restart_stays_raw_until_archive_is_verified(tmp_path: Path) -> None:
    configured = configured_campaign(tmp_path)
    config = configured.config
    config["seasons"][0].update(start="2019-12-31T23:00:00", end="2020-01-01T03:00:00")
    config["monthly_restart_archive"] = {"root": str(tmp_path / "monthly"), "deflate": 1}
    configured.config_path.write_text(json.dumps(config))
    campaign = Campaign(configured.config_path)
    first = complete_segment(campaign, 0)
    successor = complete_segment(campaign, 1)
    report_path = first / "segment.json"
    report = json.loads(report_path.read_text())
    source = Path(report["restart"])
    waiting = build_plan(campaign, [])
    assert waiting["targets"] == []
    assert any(item["reason"] == "awaiting_monthly_checkpoint_archive"
               for item in waiting["retained_restarts"])

    root = monthly_destination(tmp_path / "monthly", "winter", datetime(2020, 1, 1))
    root.mkdir(parents=True)
    archived = root / source.name
    archived.write_bytes(b"packed")
    (root / "checkpoint.json").write_text(json.dumps({
        "schema_version": 1, "status": "validated", "filename": source.name,
        "segment_report_sha256": file_sha256(report_path), "restart_time": report["end"],
        "archive_bytes": archived.stat().st_size, "archive_sha256": file_sha256(archived),
        "source_sha256": file_sha256(source),
    }))
    (root / "checkpoint.ready").touch()
    plan = build_plan(campaign, [])
    assert [item["path"] for item in plan["targets"]] == [str(source)]
    archived.write_bytes(b"broken")
    with pytest.raises(CleanupSafetyError, match="monthly checkpoint archive changed"):
        apply_plan(campaign, plan, plan["plan_sha256"], [])
    assert source.is_file()
    archived.write_bytes(b"packed")
    apply_plan(campaign, plan, plan["plan_sha256"], [])
    assert not source.exists()
    assert archived.read_bytes() == b"packed"
    assert receipt_path(successor).is_file()


def test_plan_prunes_only_strictly_before_first_incomplete_start(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    complete_segment(campaign, 1)

    plan = build_plan(campaign, [])

    forcing_targets = [item for item in plan["targets"] if item["kind"] == "forcing"]
    assert [Path(item["path"]) for item in forcing_targets] == forcing[:2]
    assert plan["summary"]["blocked_count"] == 0
    assert plan["summary"]["target_count"] == 3
    assert plan["frontiers"][0]["first_incomplete_start"] == "2020-01-01T02:00:00"
    # The shared 02:00 endpoint belongs to both the completed predecessor and
    # the next incomplete segment, so it is deliberately retained.
    assert forcing[2].is_file() and Path(f"{forcing[2]}.ready").is_file()


def test_completed_season_can_prune_its_terminal_forcing_endpoint(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    for index in range(4):
        complete_segment(campaign, index)

    plan = build_plan(campaign, [])

    assert [
        Path(item["path"]) for item in plan["targets"] if item["kind"] == "forcing"
    ] == forcing
    assert plan["frontiers"][0]["first_incomplete_start"] is None


def test_live_model_reference_blocks_even_a_past_record(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    attempt = complete_segment(campaign, 0)
    complete_segment(campaign, 1)
    (attempt.parent / "forcing.txt").write_text(f'"{forcing[0]}"\n', encoding="utf-8")
    (attempt.parent / "attempt-1.job").write_text("123\n", encoding="utf-8")

    plan = build_plan(campaign, [ActiveJob("123", "COMPLETING", "hc-win-000-a1")])

    assert [
        item["path"] for item in plan["targets"] if item["kind"] == "forcing"
    ] == [str(forcing[1])]
    assert plan["blockers"] == [
        {"path": str(forcing[0]), "reason": "referenced_by_live_model"}
    ]


def test_live_input_producer_target_blocks_cleanup(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    complete_segment(campaign, 1)
    job = campaign.root / "input_jobs/winter/20200101_0100/attempt-1.job"
    job.parent.mkdir(parents=True)
    job.write_text("234\n", encoding="utf-8")

    plan = build_plan(campaign, [ActiveJob("234", "RUNNING", "hp-010101")])

    assert [
        item["path"] for item in plan["targets"] if item["kind"] == "forcing"
    ] == [str(forcing[0])]
    assert plan["blockers"] == [
        {"path": str(forcing[1]), "reason": "target_of_live_producer"}
    ]


def test_unmapped_campaign_like_job_fails_closed(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    populate(campaign)

    with pytest.raises(CleanupSafetyError, match="has no job record"):
        build_plan(campaign, [ActiveJob("999", "PENDING", "hc-win-003-a1")])


def test_noncontiguous_complete_chain_fails_closed(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    populate(campaign)
    first = complete_segment(campaign, 0)
    complete_segment(campaign, 1)
    (first / "segment.json").unlink()

    with pytest.raises(CleanupSafetyError, match="non-contiguous"):
        build_plan(campaign, [])


def test_manifest_is_required_and_bound_to_static_and_path(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    Path(f"{forcing[0]}.hicarprep-manifest.json").unlink()

    with pytest.raises(CleanupSafetyError, match="publication manifest"):
        build_plan(campaign, [])


def test_ready_marker_must_be_empty(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    Path(f"{forcing[0]}.ready").write_text("not a marker", encoding="utf-8")

    with pytest.raises(CleanupSafetyError, match="ready marker is not empty"):
        build_plan(campaign, [])


def test_apply_revalidates_digest_and_deletes_marker_before_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    plan = build_plan(campaign, [])
    events: list[tuple[str, bool, bool]] = []
    original_unlink = Path.unlink

    def observed_unlink(path: Path, *args, **kwargs):
        events.append((path.name, forcing[0].exists(), Path(f"{forcing[0]}.ready").exists()))
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", observed_unlink)
    result = apply_plan(campaign, plan, plan["plan_sha256"], [])

    assert result["deleted_count"] == 1
    assert events[0] == (forcing[0].name + ".ready", True, True)
    assert events[1] == (forcing[0].name, True, False)
    assert not forcing[0].exists()
    assert not Path(f"{forcing[0]}.ready").exists()
    assert Path(f"{forcing[0]}.hicarprep-manifest.json").is_file()


def test_apply_repairs_safe_stale_marker_without_missing_payload_failure(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    forcing[0].unlink()
    plan = build_plan(campaign, [])

    result = apply_plan(campaign, plan, plan["plan_sha256"], [])

    assert result["deleted_count"] == 0
    assert result["marker_only_repair_count"] == 1
    assert result["marker_only_repair_paths"] == [str(forcing[0])]
    assert not Path(f"{forcing[0]}.ready").exists()
    assert Path(f"{forcing[0]}.hicarprep-manifest.json").is_file()


def test_apply_rejects_tampered_plan_and_changed_payload(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    complete_segment(campaign, 0)
    plan = build_plan(campaign, [])

    tampered = json.loads(json.dumps(plan))
    tampered["targets"][0]["path"] = str(tmp_path / "outside.nc")
    with pytest.raises(CleanupSafetyError, match="digest mismatch"):
        apply_plan(campaign, tampered, plan["plan_sha256"], [])

    forcing[0].write_bytes(b"changed-size")
    with pytest.raises(CleanupSafetyError, match=r"changed \(bytes, mtime_ns\)"):
        apply_plan(campaign, plan, plan["plan_sha256"], [])
    assert forcing[0].is_file()


def test_apply_rejects_new_live_reference_after_dry_run(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    forcing = populate(campaign)
    attempt = complete_segment(campaign, 0)
    plan = build_plan(campaign, [])
    (attempt.parent / "forcing.txt").write_text(f'"{forcing[0]}"\n', encoding="utf-8")
    (attempt.parent / "attempt-1.job").write_text("345\n", encoding="utf-8")

    with pytest.raises(CleanupSafetyError, match="live cleanup recheck found blockers"):
        apply_plan(
            campaign,
            plan,
            plan["plan_sha256"],
            [ActiveJob("345", "SUSPENDED", "hc-win-000-a1")],
        )
    assert forcing[0].is_file()


def test_apply_rejects_config_change_after_dry_run(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    populate(campaign)
    complete_segment(campaign, 0)
    plan = build_plan(campaign, [])
    payload = json.loads(campaign.config_path.read_text(encoding="utf-8"))
    payload["input_lookahead_segments"] = 2
    campaign.config_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CleanupSafetyError, match="config changed"):
        apply_plan(campaign, plan, plan["plan_sha256"], [])


def test_annual_cleanup_uses_published_config_after_handoff(tmp_path, monkeypatch) -> None:
    previous = configured_campaign(tmp_path)
    previous.config["input_rbf_backend"] = "numba"
    previous.config_path.write_text(json.dumps(previous.config))
    updated = {
        **previous.config, "input_partitions": ["postproc"], "max_active_inputs": 6,
        "input_cpus": 12, "input_column_workers": 12, "input_memory": "384G",
        "input_pressure_backend": "numba-batched", "input_reuse_pressure_terms": True,
        "input_omit_derived_fields": True,
    }
    monkeypatch.setattr(annual, "WORK", tmp_path)
    monkeypatch.setattr(annual, "CONFIG", previous.config_path)
    monkeypatch.setattr(annual, "validate_partition", lambda partition: None)
    monkeypatch.setattr(Campaign, "initialize", lambda self, **kwargs: None)

    resumed = annual.initialize_campaign(updated)
    plan = build_plan(resumed, [])

    assert resumed.config == updated
    assert plan["campaign_config"] == str(previous.config_path)
    assert plan["campaign_config_sha256"] == file_sha256(previous.config_path)


@pytest.mark.parametrize(("live_nodes", "target_nodes", "expected_slots"), [(42, None, 1), (44, None, 2), (42, 44, 2)])
def test_annual_resume_fits_normal_partition_budget(
    tmp_path, monkeypatch, live_nodes, target_nodes, expected_slots
) -> None:
    previous = configured_campaign(tmp_path)
    config = {
        **previous.config,
        "input_partitions": ["postproc"],
        "model_partition": "normal",
        "model_nodes": 11,
        "max_active_models": 2,
        "model_max_partition_fraction": 0.5,
    }
    previous.config_path.write_text(json.dumps(config))
    if target_nodes is not None:
        config["model_partition_target_nodes"] = target_nodes
    monkeypatch.setattr(annual, "WORK", tmp_path)
    monkeypatch.setattr(annual, "CONFIG", previous.config_path)
    monkeypatch.setattr(annual, "validate_partition", lambda _: {"TotalNodes": str(live_nodes)})
    monkeypatch.setattr(Campaign, "initialize", lambda self, **kwargs: None)

    resumed = annual.initialize_campaign(config)

    assert resumed.max_active_models == expected_slots
    assert json.loads(previous.config_path.read_text())["max_active_models"] == expected_slots


def test_annual_submission_stop_uses_explicit_offset_and_tracks_drain(tmp_path, monkeypatch) -> None:
    cutoff = tmp_path / "submission_stop_at"
    assert annual.read_submission_stop(cutoff) is None
    cutoff.write_text("2026-11-30T07:00:00\n")
    with pytest.raises(ValueError, match="explicit UTC offset"):
        annual.read_submission_stop(cutoff)
    cutoff.write_text("2026-11-30T07:00:00+01:00\n")
    assert annual.read_submission_stop(cutoff).isoformat() == "2026-11-30T07:00:00+01:00"

    job = tmp_path / "2020-02/segment/attempt-1/archive_jobs/attempt-1.job"
    job.parent.mkdir(parents=True)
    job.write_text("12345\n")
    monkeypatch.setattr(annual, "active_slurm_jobs", lambda: {"12345": ("PENDING", "pp-long")})
    assert annual.has_active_campaign_jobs(tmp_path)
    monkeypatch.setattr(annual, "active_slurm_jobs", lambda: {"99999": ("RUNNING", "normal")})
    assert not annual.has_active_campaign_jobs(tmp_path)


def test_annual_assignment_reuses_shared_inputs_and_waits_for_linard(tmp_path, monkeypatch) -> None:
    assignment_path = annual.SOURCE / "case_studies/swiss_200m/config/swiss_2020_wind_cluster_assignment.json"
    primary = tmp_path / "swiss_200m_wind_2020_monthly_v2"
    secondary = tmp_path / f"{primary.name}_balfrin"
    durable = tmp_path / "durable"
    monkeypatch.setattr(annual, "DURABLE", durable)
    monkeypatch.setattr(annual, "WORK", secondary)
    assignment = annual.ClusterAssignment.read(assignment_path, "balfrin")
    with pytest.raises(RuntimeError, match="Linard has not released"):
        assignment.check_primary_assignment()
    annual.atomic_json(durable / "meta/month_assignment.json", assignment.document)
    assignment.check_primary_assignment()
    months = list(annual.month_plan(primary))
    annual.atomic_json(primary / "months.json", months)
    build = tmp_path / "shared-build"
    (primary / "runtime-build.path").write_text(str(build) + "\n")
    for month in months:
        static = Path(month["static"])
        static.parent.mkdir(parents=True, exist_ok=True)
        static.touch()
        Path(f"{static}.ready").touch()
        Path(f"{static}.sha256").write_text(f'{"1" * 64}  {static}\n')
    config = annual.create_config(assignment)
    assert config["root"] == str(secondary / "run")
    assert config["hicar_executable"] == str(build / "HICAR_gpu")
    assert [month["name"] for month in config["seasons"]] == assignment.months["balfrin"]
    assert config["max_preemptible_models"] == 2
    assert config["input_lookahead_chains"] == 4
    assert config["input_pressure_backend"] == "numba-batched"
    assert all(Path(month["static"]).is_relative_to(primary) for month in config["seasons"])
    monkeypatch.setenv("HICAR_ANNUAL_MODEL_TIME", "03:00:00")
    assert annual.create_config(assignment)["model_time"] == "03:00:00"

    def shared_config(shard, work):
        monkeypatch.setattr(annual, "WORK", work)
        retained = annual.ClusterAssignment.read(assignment_path, shard)
        return annual.create_config(retained, execution_cluster="balfrin", shared_cluster=True)

    original = shared_config("balfrin", secondary)
    migrated = shared_config("linard", primary)
    for config, work, shard in (
        (original, secondary, "balfrin"),
        (migrated, primary, "linard"),
    ):
        assert config["root"] == str(work / "run")
        assert [month["name"] for month in config["seasons"]] == assignment.months[shard]
        assert "model_partition_target_nodes" not in config
        assert config["max_active_models"] == 1
        assert config["max_preemptible_models"] == 1
        assert config["max_active_inputs"] == 3


def test_annual_shared_cluster_requires_room_for_both_normal_workers(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(annual, "validate_partition", lambda _: {"TotalNodes": "42"})
    config = {
        "model_partition": "normal",
        "model_nodes": 11,
        "model_max_partition_fraction": 0.5,
        "max_active_models": 1,
    }
    with pytest.raises(RuntimeError, match="cannot fit both shards"):
        annual.initialize_campaign(config, shared_cluster=True)


def test_month_release_refuses_existing_forcing_jobs(tmp_path, monkeypatch) -> None:
    months = list(annual.month_plan(tmp_path))
    previous = {"root": str(tmp_path / "run"), "forcing_dir": str(tmp_path / "forcing"), "seasons": months}
    config = {**previous, "seasons": months[:3] + months[7:]}
    april = tmp_path / "run/2020-04/000_20200330_0000_20200330_1200"
    april.mkdir(parents=True)
    monkeypatch.setattr(annual, "DURABLE", tmp_path / "durable")
    annual.validate_month_release(previous, config)
    attempt = tmp_path / "run/input_jobs/2020-04/20200330_0000/attempt-1.job"
    attempt.parent.mkdir(parents=True)
    attempt.write_text("12345\n")
    with pytest.raises(ValueError, match="Cannot release 2020-04"):
        annual.validate_month_release(previous, config)


def test_split_publishes_annual_ready_only_after_both_shards(tmp_path, monkeypatch) -> None:
    assignment_path = annual.SOURCE / "case_studies/swiss_200m/config/swiss_2020_wind_cluster_assignment.json"
    primary = tmp_path / "swiss_200m_wind_2020_monthly_v2"
    durable = tmp_path / "durable"
    monkeypatch.setattr(annual, "DURABLE", durable)
    monkeypatch.setattr(annual, "WORK", primary)
    linard = annual.ClusterAssignment.read(assignment_path, "linard")
    months = list(annual.month_plan(primary))
    configs = {cluster: {"seasons": [month for month in months if month["name"] in names]}
               for cluster, names in linard.months.items()}

    def scored_hours(selected):
        return sum((datetime.fromisoformat(month["evaluation_end"])
                    - datetime.fromisoformat(month["evaluation_start"])).days * 24 for month in selected)

    monkeypatch.setattr(annual, "validated_coverage", scored_hours)
    assert not annual.finish(configs["linard"], linard)
    assert not (durable / "annual.ready").exists()
    assert set(linard.combine_status({}, 12)) == set(linard.months["balfrin"])
    monkeypatch.setattr(annual, "WORK", tmp_path / f"{primary.name}_balfrin")
    balfrin = annual.ClusterAssignment.read(assignment_path, "balfrin")
    assert annual.finish(configs["balfrin"], balfrin)
    assert not (durable / "annual.ready").exists()
    monkeypatch.setattr(annual, "WORK", primary)
    assert annual.finish(configs["linard"], linard)
    assert json.loads((durable / "meta/annual_coverage.json").read_text())["scored_wind_hours"] == 8784
    assert (durable / "annual.ready").is_file()


def test_annual_maintenance_schedules_jobs_before_cleanup(tmp_path, monkeypatch) -> None:
    campaign = configured_campaign(tmp_path)
    stages = []
    monkeypatch.setattr(annual, "WORK", tmp_path)
    monkeypatch.setattr(annual, "backfill_campaign", lambda *args: stages.append("receipts"))
    monkeypatch.setattr(campaign, "prepare_inputs", lambda: stages.append("forcing"))
    monkeypatch.setattr(campaign, "submit_segments", lambda: stages.append("models"))

    def jobs_for_cleanup():
        stages.append("cleanup audit")
        return []

    monkeypatch.setattr(annual, "query_active_jobs", jobs_for_cleanup)
    status = {"winter": {"complete_segments": 0, "total_segments": 4}}

    assert annual.maintain(campaign, None, status)
    assert stages == ["receipts", "forcing", "models", "cleanup audit"]


def test_annual_maintenance_defers_cleanup_when_receipt_is_missing(tmp_path, monkeypatch) -> None:
    campaign = configured_campaign(tmp_path)
    monkeypatch.setattr(annual, "WORK", tmp_path)
    monkeypatch.setattr(annual, "backfill_campaign", lambda *args: None)
    monkeypatch.setattr(campaign, "prepare_inputs", lambda: None)
    monkeypatch.setattr(campaign, "submit_segments", lambda: None)
    monkeypatch.setattr(annual, "query_active_jobs", lambda: [])

    def unattested_transition(*args, **kwargs):
        raise CleanupSafetyError("restart transition is not durably attested")

    monkeypatch.setattr(annual, "build_plan", unattested_transition)
    assert not annual.maintain(campaign, None, {})
    report = json.loads((tmp_path / "cleanup-blocked.json").read_text())
    assert report["error"] == "restart transition is not durably attested"


def test_full_season_input_lists_are_not_cleanup_eligible(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path, full_season_input_lists=True)

    with pytest.raises(CleanupSafetyError, match="segment-local"):
        build_plan(campaign, [])


def test_restart_plan_requires_receipt_and_preserves_latest_checkpoint(
    tmp_path: Path, monkeypatch
) -> None:
    campaign = configured_campaign(tmp_path)
    first = complete_segment(campaign, 0)
    second = complete_segment(campaign, 1)
    first_restart = Path(json.loads((first / "segment.json").read_text())["restart"])
    second_restart = Path(json.loads((second / "segment.json").read_text())["restart"])
    original_digest = restart_provenance.digest

    def reject_restart_reread(path):
        if Path(path).suffix == ".nc":
            raise AssertionError(f"cleanup reread attested restart payload: {path}")
        return original_digest(path)

    monkeypatch.setattr(restart_provenance, "digest", reject_restart_reread)

    plan = build_plan(campaign, [])

    restarts = [item for item in plan["targets"] if item["kind"] == "restart"]
    assert [item["path"] for item in restarts] == [str(first_restart)]
    assert plan["retained_restarts"] == [
        {
            "bytes": second_restart.stat().st_size,
            "path": str(second_restart),
            "reason": "latest_completed_checkpoint",
            "season": "winter",
        }
    ]
    assert receipt_path(second).is_file()


def test_restart_plan_refuses_missing_or_corrupt_receipt(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    complete_segment(campaign, 0)
    second = complete_segment(campaign, 1)
    receipt = receipt_path(second)
    original = receipt.read_text(encoding="utf-8")
    receipt.unlink()
    with pytest.raises(CleanupSafetyError, match="not durably attested"):
        build_plan(campaign, [])

    receipt.write_text(original.replace("hicar.restart-transition/v1", "unknown"))
    with pytest.raises(CleanupSafetyError, match="not durably attested"):
        build_plan(campaign, [])


def test_restart_apply_removes_payload_and_input_link_but_retains_receipt(
    tmp_path: Path,
) -> None:
    campaign = configured_campaign(tmp_path)
    first = complete_segment(campaign, 0)
    second = complete_segment(campaign, 1)
    first_restart = Path(json.loads((first / "segment.json").read_text())["restart"])
    second_restart = Path(json.loads((second / "segment.json").read_text())["restart"])
    receipt = receipt_path(second)
    receipt_payload = json.loads(receipt.read_text(encoding="utf-8"))
    input_link = Path(receipt_payload["restart"]["successor_input_link"]["path"])
    plan = build_plan(campaign, [])

    result = apply_plan(campaign, plan, plan["plan_sha256"], [])

    assert result["deleted_paths"] == [str(first_restart)]
    assert result["restart_links_removed"] == [str(input_link)]
    assert result["restart_receipts_retained"] == [str(receipt)]
    assert not first_restart.exists() and not os.path.lexists(input_link)
    assert second_restart.is_file() and receipt.is_file()
    validate_receipt(
        receipt,
        first,
        second,
        season="winter",
        predecessor_index=0,
        successor_index=1,
        campaign_commit="c" * 40,
    )
    assert not [item for item in build_plan(campaign, [])["targets"] if item["kind"] == "restart"]


def test_live_model_restart_reference_blocks_restart_cleanup(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    first = complete_segment(campaign, 0)
    second = complete_segment(campaign, 1)
    first_restart = Path(json.loads((first / "segment.json").read_text())["restart"])
    job_file = second.parent / "attempt-1.job"
    job_file.write_text("456\n", encoding="utf-8")
    (second.parent / "forcing.txt").write_text("", encoding="utf-8")

    plan = build_plan(campaign, [ActiveJob("456", "COMPLETING", "hc-win-001-a1")])

    assert not [item for item in plan["targets"] if item["kind"] == "restart"]
    assert {"path": str(first_restart), "reason": "referenced_by_live_model"} in plan[
        "blockers"
    ]


def test_missing_latest_restart_always_fails_closed(tmp_path: Path) -> None:
    campaign = configured_campaign(tmp_path)
    latest = complete_segment(campaign, 0)
    restart = Path(json.loads((latest / "segment.json").read_text())["restart"])
    restart.unlink()

    with pytest.raises(CleanupSafetyError, match="latest completed checkpoint"):
        build_plan(campaign, [])
