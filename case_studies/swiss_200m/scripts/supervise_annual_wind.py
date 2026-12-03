#!/usr/bin/env python3
"""Run and archive the 2020 Swiss wind campaign."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import json
import os
import shutil
import subprocess
import sys
import time

import numpy as np

WORK = Path.cwd().resolve()
SOURCE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(SOURCE))
from orchestration.cleanup_campaign_payloads import CleanupSafetyError, apply_plan, build_plan, query_active_jobs  # noqa: E402
from orchestration.rd_campaign import (  # noqa: E402
    FORCING_OPTIMIZATION_KEYS, WIND_10M_CEILING_KEY, WIND_ITERATIONS_KEY, WIND_MACH_CEILING_KEY,
    Campaign, SubmissionDeadlineReached,
    WatchControllerLock, active_slurm_jobs, retains_season_definitions, segments,
    source_identity, submissions_closed, validate_partition,
)
from orchestration.wind_archive_receipts import file_sha256, wind_archive_inventory  # noqa: E402
from scripts.evaluate_interpolation_only_wind_control import (  # noqa: E402
    prepared_wind_geometry, sample_prepared_wind_10m,
)
from scripts.restart_transition_provenance import backfill_campaign  # noqa: E402

DURABLE = Path('/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m') / WORK.name
SHARED = WORK.parent / 'seasonal_8day_alpha1_sxoff_rrtmgp_v1'
MASK = WORK.parent / 'production/input/swiss_wind_mask_2020-01_buffer5km.nc'
CONFIG = WORK / 'config.json'


def atomic_json(destination, data):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', prefix=f'.{destination.name}.', dir=destination.parent, delete=False) as handle:
        temporary = Path(handle.name)
        json.dump(data, handle, indent=2, allow_nan=False)
        handle.write('\n')
    temporary.replace(destination)


def month_plan(work: Path):
    for month in range(1, 13):
        evaluation_start = datetime(2020, month, 1)
        evaluation_end = datetime(2020, month + 1, 1) if month < 12 else datetime(2021, 1, 1)
        start = evaluation_start - timedelta(days=2)
        yield {
            'name': evaluation_start.strftime('%Y-%m'),
            'start': start.isoformat(),
            'end': evaluation_end.isoformat(),
            'evaluation_start': evaluation_start.isoformat(),
            'evaluation_end': evaluation_end.isoformat(),
            'static': str(work / 'input/runtime' / f'domain_runtime_swiss_{start:%Y%m%d}_0000.nc'),
        }


@dataclass(frozen=True)
class ClusterAssignment:
    """Month ownership identifies the retained work directory, independent of execution host."""

    campaign: str
    months: dict[str, list[str]]
    cluster: str

    @property
    def primary_work(self):
        return WORK.parent / self.campaign

    @property
    def is_primary(self):
        return self.cluster == 'linard'

    @property
    def metadata(self):
        return DURABLE / 'meta' if self.is_primary else DURABLE / 'meta/balfrin'

    @property
    def document(self):
        return {'campaign': self.campaign, 'months': self.months}

    @classmethod
    def read(cls, path: Path, cluster: str):
        data = json.loads(path.read_text())
        campaign = data['campaign']
        months = data['months']
        if set(months) != {'linard', 'balfrin'} or cluster not in months:
            raise ValueError('The assignment requires Linard and Balfrin')
        if (not isinstance(campaign, str) or not campaign or Path(campaign).name != campaign
                or campaign in ('.', '..')):
            raise ValueError('The assignment campaign must name a single work directory')
        expected = [month['name'] for month in month_plan(WORK)]
        if any(not isinstance(group, list) or not group for group in months.values()):
            raise ValueError('Each cluster must own a nonempty list of months')
        if sorted(months['linard'] + months['balfrin']) != expected:
            raise ValueError('Each month of 2020 must have exactly one owner')
        directory = campaign if cluster == 'linard' else f'{campaign}_balfrin'
        if WORK.name != directory:
            raise ValueError(f'The {cluster} assignment requires work directory {directory}')
        return cls(campaign, months, cluster)

    def check_primary_assignment(self):
        path = DURABLE / 'meta/month_assignment.json'
        if not path.is_file():
            if self.is_primary:
                return
            raise RuntimeError('Linard has not released the assigned months')
        if json.loads(path.read_text()) != self.document:
            raise ValueError(f'Assignment differs from the active campaign: {path}')

    def combine_status(self, status, segment_hours):
        """Expose both shards through the existing annual status path on Linard."""
        peer_path = DURABLE / 'meta/balfrin/status.json'
        if peer_path.is_file():
            peer = json.loads(peer_path.read_text())
            if (peer.get('assignment') != self.document
                    or set(peer.get('months', {})) != set(self.months['balfrin'])):
                raise ValueError(f'Balfrin status does not match the active assignment: {peer_path}')
            return status | peer['months']
        pending = {
            month['name']: {
                'complete_segments': 0,
                'archived_segments': 0,
                'total_segments': len(list(segments(
                    datetime.fromisoformat(month['start']), datetime.fromisoformat(month['end']),
                    segment_hours,
                ))),
            }
            for month in month_plan(self.primary_work) if month['name'] in self.months['balfrin']
        }
        return status | pending


def prepare_plan(build_root: Path):
    build_root = build_root.resolve(strict=True)
    if not (build_root / 'hicar_build_provenance.txt.ready').is_file():
        raise RuntimeError(f'HICAR build has no ready provenance: {build_root}')
    months = list(month_plan(WORK))
    build_path = WORK / 'runtime-build.path'
    if build_path.exists() and build_path.read_text().strip() != str(build_root):
        raise RuntimeError(f'Campaign build changed: {build_path}')
    build_path.write_text(f'{build_root}\n')
    atomic_json(WORK / 'months.json', months)
    (WORK / 'land-dates.txt').write_text(''.join(month['start'] + '\n' for month in months))
    (WORK / 'logs').mkdir(exist_ok=True)


def create_config(assignment=None, *, execution_cluster=None, shared_cluster=False):
    if execution_cluster is None:
        execution_cluster = 'linard' if assignment is None else assignment.cluster
    plan_root = WORK if assignment is None else assignment.primary_work
    build = Path((plan_root / 'runtime-build.path').read_text().strip())
    months = json.loads((plan_root / 'months.json').read_text())
    if assignment is not None:
        selected = set(assignment.months[assignment.cluster])
        months = [month for month in months if month['name'] in selected]
        if {month['name'] for month in months} != selected:
            raise ValueError(f'The campaign plan does not contain all months assigned to {assignment.cluster}')
    for month in months:
        static = Path(month['static'])
        if not (static.is_file() and Path(f'{static}.ready').is_file()):
            raise RuntimeError(f'Land initialization unavailable: {static}')
        checksum, recorded_path = Path(f'{static}.sha256').read_text().strip().split(maxsplit=1)
        if Path(recorded_path) != static:
            raise ValueError(f'Land checksum path mismatch: {static}')
        month['static_sha256'] = checksum
    config = {
        'root': str(WORK / 'run'), 'repo_root': str(SOURCE), 'forcing_dir': str(WORK / 'input/forcing'),
        'forcing_mass_vertical_coordinate': 'authoritative_static_HFL',
        'python': str(SHARED / 'venv/bin/python'),
        'hicar_executable': str(build / 'HICAR_gpu'),
        'hicar_build_provenance': str(build / 'hicar_build_provenance.txt'),
        'hicar_support_dir': str(SHARED / 'runtime_support'),
        'rbf_weights': str(SHARED / 'input/weights/rea_l_to_swiss_200m.nc'),
        'segment_hours': 12, 'max_attempts': 3, 'use_sparse_lbc': False,
        'full_season_input_lists': False, 'input_lookahead_segments': 1, 'input_lookahead_chains': 3,
        'input_partitions': ['postproc'], 'max_active_inputs': 6, 'input_cpus': 12,
        'input_column_workers': 12, 'input_rbf_backend': 'numba', 'input_rbf_threads': 1,
        'input_pressure_backend': 'numba-batched', 'input_reuse_pressure_terms': True,
        'input_omit_derived_fields': True,
        'input_exclusive': True, 'input_memory': '384G', 'input_time': '01:00:00',
        'model_partition': 'normal', 'model_nodes': 11, 'model_gpu_min_memory_mib': 81920,
        'model_time': os.environ.get('HICAR_ANNUAL_MODEL_TIME', '02:00:00'),
        'max_active_models': 2, 'model_max_partition_fraction': 0.5,
        'preemptible_overflow': True, 'streaming_start_records': 8, 'rrtmgp_block_n': 160,
        'acc_synchronous': True, 'defer_uploads': False, 'gpu_metrics_interval_seconds': 10,
        'output_profile': 'wind_climatology', 'output_interval': 3600,
        'radiation_scheme': 'rrtmgp', 'radiation_update_interval': 600, 'alpha_const': 1.0,
        'max_sustained_wind_speed_ms': 60.0, 'disable_sx': False,
        'allow_missing_restart_domain_provenance': False,
        'monthly_restart_archive': {'root': str(DURABLE / 'monthly_checkpoints'), 'deflate': 1},
        'wind_archive': {'mask': str(MASK), 'mask_sha256': 'f86a35b7a6154169ae2ceade4a4af2e2037c4c71064cf184015bde99bf6c6a07',
                         'wind_step_ms': 0.01, 'diagnostic_hours': 6, 'deflate': 1},
        'seasons': months,
    }
    if execution_cluster == 'balfrin':
        config.update(input_lookahead_chains=4, max_preemptible_models=2)
    else:
        config['model_partition_target_nodes'] = 44
    if shared_cluster:
        config.update(max_active_models=1, max_preemptible_models=1,
                      max_active_inputs=3, input_lookahead_chains=2)
    wind_ceilings = WORK / 'sustained-wind-10m-ceilings.json'
    if wind_ceilings.is_file():
        config[WIND_10M_CEILING_KEY] = json.loads(wind_ceilings.read_text())
    mach_ceilings = WORK / 'hourly-wind-mach-ceilings.json'
    if mach_ceilings.is_file():
        config[WIND_MACH_CEILING_KEY] = json.loads(mach_ceilings.read_text())
    wind_iterations = WORK / 'wind-iterations.json'
    if wind_iterations.is_file():
        config[WIND_ITERATIONS_KEY] = json.loads(wind_iterations.read_text())
    return config


def publish_wind(attempt, campaign):
    destination = DURABLE / 'wind' / attempt.relative_to(campaign.root)
    receipt, inventory = wind_archive_inventory(attempt)
    ready = destination / 'archive.ready'
    if ready.is_file():
        if ((destination / 'archive.json').read_bytes() != receipt.read_bytes()
                or any((destination / name).stat().st_size != row['archive_bytes'] for name, row in inventory.items())):
            raise ValueError(f'Durable wind archive differs from its receipt: {destination}')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not destination.exists():
        with TemporaryDirectory(prefix='.wind-partial-', dir=destination.parent) as temporary:
            staging = Path(temporary)
            with (staging / 'archive.json').open('wb') as output:
                output.write(receipt.read_bytes())
            shutil.copyfile(attempt / 'segment.json', staging / 'segment.json')
            for name in inventory:
                with (receipt.parent / name).open('rb') as src, (staging / name).open('wb') as dst:
                    shutil.copyfileobj(src, dst, 8 * 1024**2)
            _verify_wind(staging, receipt, inventory)
            staging.rename(destination)
    else:
        _verify_wind(destination, receipt, inventory)
    ready.touch()


def _verify_wind(directory, receipt, inventory):
    if (directory / 'archive.json').read_bytes() != receipt.read_bytes():
        raise ValueError(f'Wind receipt mismatch: {directory}')
    for name, row in inventory.items():
        if file_sha256(directory / name) != row['archive_sha256']:
            raise ValueError(f'Wind archive checksum mismatch: {directory / name}')


class StationControl:
    def __init__(self, config):
        base = DURABLE.parent / 'evaluation_regular_relaxation_rrtmg_water_alpha1_sxoff_v1/evaluation'
        self.sites = []
        for label in ('DJF', 'MAM', 'JJA', 'SON'):
            report = json.loads((base / label / 'evaluator.json').read_text())
            for site in report['station_mapping']['sites']:
                self.sites.append((site['key'], int(site['hicar_y_index']), int(site['hicar_x_index'])))
        self.sites = sorted(set(self.sites))
        if len(self.sites) < 147:
            raise RuntimeError('Existing station cohort was not recovered')
        self.y = np.asarray([site[1] for site in self.sites], dtype=np.int64)
        self.x = np.asarray([site[2] for site in self.sites], dtype=np.int64)
        self.geometry = {}
        self.months = {month['name']: month for month in config['seasons']}
        path = DURABLE / 'station_control/sites.json'
        evidence = {'method': 'existing locked SwissMetNet HICAR grid cells, linear 10 m interpolation of two mass levels',
                    'fields': ['station_key', 'hicar_y_index', 'hicar_x_index'], 'sites': self.sites,
                    'source': str(base)}
        if path.exists():
            if json.loads(path.read_text())['sites'] != [list(site) for site in self.sites]:
                raise ValueError(f'Station control mapping changed: {path}')
        else:
            atomic_json(path, evidence)

    def sample(self, month_name, valid, forcing):
        month = self.months[month_name]
        if valid < datetime.fromisoformat(month['evaluation_start']):
            return
        destination = DURABLE / 'station_control' / month_name / f'{valid:%Y%m%d_%H%M}.json'
        if destination.exists():
            return
        if not forcing.is_file() or not Path(f'{forcing}.ready').is_file():
            raise ValueError(f'Cannot sample an unready control record: {forcing}')
        if month_name not in self.geometry:
            self.geometry[month_name] = prepared_wind_geometry(forcing, self.y, self.x)
        weight, identity = self.geometry[month_name]
        if identity != month['static_sha256']:
            raise ValueError(f'Control record belongs to another month: {forcing}')
        actual, u, v = sample_prepared_wind_10m(forcing, self.y, self.x, weight, identity)
        if actual.replace(tzinfo=None) != valid or not np.isfinite(u).all() or not np.isfinite(v).all():
            raise ValueError(f'Invalid prepared winds at expected stations: {forcing}')
        atomic_json(destination, {'time_utc': actual.isoformat(), 'static_sha256': identity,
                                  'forcing_manifest': str(Path(f'{forcing}.hicarprep-manifest.json')),
                                  'forcing_manifest_sha256': file_sha256(Path(f'{forcing}.hicarprep-manifest.json')),
                                  'u10m_ms': u.tolist(), 'v10m_ms': v.tolist()})


def maintain(campaign, control, status, *, refill=True):
    for marker in campaign.root.glob('*/[0-9]*_[0-9]*_[0-9]*/attempt-*/archive/archive.ready'):
        publish_wind(marker.parent.parent, campaign)
    backfill_campaign(CONFIG, SOURCE)
    # Archive publication and checkpoint hashing can outlast an active
    # producer. Refill slots before the station sampling and cleanup pass.
    if refill:
        try:
            campaign.prepare_inputs()
            campaign.submit_segments()
        except SubmissionDeadlineReached:
            pass
    try:
        cleaned = cleanup_validated_payloads(campaign, control, status)
    except CleanupSafetyError as error:
        atomic_json(WORK / 'cleanup-blocked.json', {
            'error': str(error),
            'observed_at': datetime.now(timezone.utc).isoformat(),
        })
        print(f'Deferred scratch cleanup ({error})', flush=True)
        return False
    if cleaned:
        (WORK / 'cleanup-blocked.json').unlink(missing_ok=True)
    return cleaned


def cleanup_validated_payloads(campaign, control, status):
    plan = build_plan(campaign, query_active_jobs(), include_archived_wind_output=True)
    if plan['blockers']:
        atomic_json(WORK / 'cleanup-blocked.json', {'blockers': plan['blockers'], 'observed_at': plan['observed_at']})
        print('Cleanup deferred for validated blockers', len(plan['blockers']), flush=True)
        return False
    for target in plan['targets']:
        if target['kind'] == 'forcing':
            control.sample(target['season'], datetime.fromisoformat(target['valid_time']), Path(target['path']))
        elif target['kind'] == 'archived_wind_output':
            publish_wind(Path(target['archive']).parent.parent, campaign)
    for season in campaign.seasons:
        stats = status[season.name]
        if stats['complete_segments'] == stats['total_segments']:
            control.sample(season.name, season.end, campaign.paths(season, season.end)[0])
    if plan['targets']:
        atomic_json(WORK / 'latest-cleanup-plan.json', plan)
        report = apply_plan(campaign, plan, plan['plan_sha256'], query_active_jobs())
        checked = build_plan(campaign, query_active_jobs(), include_archived_wind_output=True)
        retired = {target['path'] for target in plan['targets']}
        if retired.intersection(target['path'] for target in checked['targets']):
            raise RuntimeError('Scratch cleanup re-audit found a retired target still present')
        print('Retired validated scratch payloads', report['deleted_count'], report['deleted_bytes'], flush=True)
    return True


def validated_coverage(months):
    total = 0
    for month in months:
        name = month['name']
        start = datetime.fromisoformat(month['evaluation_start']).replace(tzinfo=timezone.utc)
        end = datetime.fromisoformat(month['evaluation_end']).replace(tzinfo=timezone.utc)
        actual = []
        for marker in (DURABLE / 'wind' / name).glob('*/*/archive.ready'):
            receipt = json.loads(marker.with_name('archive.json').read_text())
            for entry in receipt['files'].values():
                for stamp in entry['hours']:
                    when = datetime.fromisoformat(stamp)
                    if start < when <= end:
                        actual.append(when)
        count = (end - start) // timedelta(hours=1)
        expected = [start + timedelta(hours=i) for i in range(1, count + 1)]
        if sorted(actual) != expected:
            raise ValueError(f'Annual archive coverage mismatch for {name}')
        for stamp in [start, *expected]:
            if not (DURABLE / 'station_control' / name / f'{stamp:%Y%m%d_%H%M}.json').is_file():
                raise ValueError(f'Missing interpolation control endpoint for {name}, {stamp}')
        total += count
    return total


def finish(config, assignment=None):
    if assignment is None:
        total = validated_coverage(config['seasons'])
    else:
        path = DURABLE / 'meta' / assignment.cluster / 'coverage.json'
        identity = {'status': 'validated', 'assignment': assignment.document}
        if path.is_file():
            record = json.loads(path.read_text())
            if any(record.get(key) != value for key, value in identity.items()):
                raise ValueError(f'Coverage does not match the active assignment: {path}')
        else:
            atomic_json(path, {**identity, 'scored_wind_hours': validated_coverage(config['seasons'])})
        if not assignment.is_primary:
            return True
        peer = DURABLE / 'meta/balfrin/coverage.json'
        if not peer.is_file():
            return False
        record = json.loads(peer.read_text())
        if any(record.get(key) != value for key, value in identity.items()):
            raise ValueError(f'Coverage does not match the active assignment: {peer}')
        total = validated_coverage(month_plan(assignment.primary_work))
    if total != 8784:
        raise ValueError(f'Expected 8784 scored hours, observed {total}')
    atomic_json(DURABLE / 'meta/annual_coverage.json', {'status': 'validated', 'scored_wind_hours': total})
    (DURABLE / 'annual.ready').touch()
    return True


def rollover(stop_at=None):
    parent = os.environ['SLURM_JOB_ID']
    validate_partition('pp-long')
    command = ['sbatch', '--parsable', '--job-name=swiss2020-control', '--partition=pp-long',
               '--nodes=1', '--ntasks=1', '--cpus-per-task=2', '--mem=6G', '--time=1-00:00:00',
               '--no-requeue', f'--dependency=afterany:{parent}', f'--chdir={WORK}',
               f'--output={WORK}/logs/controller-%j.out', f'--error={WORK}/logs/controller-%j.err',
               str(SOURCE / 'case_studies/swiss_200m/scripts/supervise_annual_wind.sbatch')]
    if submissions_closed(stop_at):
        raise SubmissionDeadlineReached
    job = subprocess.check_output(command, text=True).strip().split(';')[0]
    path = WORK / 'supervisor.job.partial'
    path.write_text(job + '\n')
    path.replace(WORK / 'supervisor.job')
    print(f'Scheduled controller successor {job}', flush=True)


def validate_month_release(previous, config):
    if not retains_season_definitions(previous['seasons'], config['seasons']):
        raise ValueError('Reassigning months must preserve the retained season definitions')
    selected = {month['name'] for month in config['seasons']}
    root = Path(previous['root'])
    for month in (month['name'] for month in previous['seasons'] if month['name'] not in selected):
        for directory in (
            root / month, root / 'input_jobs' / month, Path(previous['forcing_dir']) / month,
            DURABLE / 'wind' / month, DURABLE / 'monthly_checkpoints' / month,
            DURABLE / 'station_control' / month,
        ):
            if directory.is_symlink() or directory.is_file() or any(
                entry.is_file() or entry.is_symlink() for entry in directory.rglob('*')
            ):
                raise ValueError(f'Cannot release {month}; existing work found under {directory}')


def initialize_campaign(config, assignment=None, *, stop_at=None, shared_cluster=False):
    if (fraction := config.get('model_max_partition_fraction')) is not None:
        partition = config['model_partition']
        total_nodes = config.get('model_partition_target_nodes')
        if total_nodes is None:
            total_nodes = int(validate_partition(partition)['TotalNodes'])
        slots = int(total_nodes * fraction // config['model_nodes'])
        if slots < 1:
            raise RuntimeError(f'{partition} cannot fit one model job within the {fraction:.0%} node limit')
        if shared_cluster and slots < 2:
            raise RuntimeError(f'{partition} cannot fit both shards within the {fraction:.0%} node limit')
        config = {**config, 'max_active_models': min(config['max_active_models'], slots)}
    allow_season_subset = assignment is not None and assignment.is_primary
    if CONFIG.exists():
        previous_config = json.loads(CONFIG.read_text())
        allowed = {
            'repo_root', 'input_partitions', 'max_active_inputs',
            'input_cpus', 'input_column_workers', 'input_memory', 'model_time',
            'max_active_models', 'model_partition_target_nodes', 'max_preemptible_models',
            'input_lookahead_chains',
            WIND_10M_CEILING_KEY,
            WIND_MACH_CEILING_KEY,
            WIND_ITERATIONS_KEY,
            *FORCING_OPTIMIZATION_KEYS,
        }
        if allow_season_subset:
            validate_month_release(previous_config, config)
            allowed.add('seasons')
        changes = sorted(
            key for key in previous_config.keys() | config.keys()
            if key not in allowed and previous_config.get(key) != config.get(key)
        )
        if changes:
            raise ValueError(f'Annual campaign configuration changed: {changes}')
    validate_partition(config['input_partitions'][0])
    with TemporaryDirectory(prefix='.controller-config-', dir=WORK) as temporary:
        staged = Path(temporary) / CONFIG.name
        atomic_json(staged, config)
        Campaign(staged).initialize(
            allow_repo_relocation=True, allow_season_subset=allow_season_subset,
        )
        staged.replace(CONFIG)
    return Campaign(CONFIG, submission_stop_at=stop_at)


def read_submission_stop(path):
    try:
        stop_at = datetime.fromisoformat(path.read_text().strip())
    except FileNotFoundError:
        return None
    if stop_at.utcoffset() is None:
        raise ValueError(f'{path}: the submission cutoff requires an explicit UTC offset')
    return stop_at


def has_active_campaign_jobs(root):
    active = active_slurm_jobs()
    return any(
        record.read_text().strip() in active
        for pattern in (
            '*/*/attempt-*.job',
            'input_jobs/*/*/attempt-*.job',
            '*/*/attempt-*/archive_jobs/attempt-*.job',
            '*/*/attempt-*/monthly_restart_jobs/attempt-*.job',
        )
        for record in root.glob(pattern)
    )


def main():
    global DURABLE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan-build-root', type=Path,
                        help='write the 2020 monthly land plan for this published build and exit')
    parser.add_argument('--assignment', type=Path, help='run the months assigned to this cluster')
    parser.add_argument('--cluster', choices=('linard', 'balfrin'), default='linard')
    parser.add_argument('--shard', choices=('linard', 'balfrin'),
                        help='use a retained shard on Balfrin after a cluster handover')
    parser.add_argument('--share-cluster', action='store_true',
                        help='reserve half the campaign job slots for the other shard on Balfrin')
    args = parser.parse_args()
    if args.plan_build_root is not None:
        prepare_plan(args.plan_build_root)
        return
    if args.cluster == 'balfrin' and args.assignment is None:
        parser.error('Balfrin requires a shared month assignment')
    if (args.shard or args.share_cluster) and args.cluster != 'balfrin':
        parser.error('shard selection and sharing require Balfrin')
    assignment = ClusterAssignment.read(args.assignment, args.shard or args.cluster) if args.assignment else None
    if assignment is not None:
        DURABLE = DURABLE.parent / assignment.campaign
    stop_at = read_submission_stop(DURABLE / 'meta/submission_stop_at')
    config = create_config(assignment, execution_cluster=args.cluster, shared_cluster=args.share_cluster)
    started = time.monotonic()
    with WatchControllerLock(Path(config['root']), CONFIG):
        if assignment is not None:
            assignment.check_primary_assignment()
        campaign = initialize_campaign(config, assignment, stop_at=stop_at, shared_cluster=args.share_cluster)
        control = StationControl(config)
        metadata = DURABLE / 'meta' if assignment is None else assignment.metadata
        if assignment is not None and assignment.is_primary:
            atomic_json(metadata / 'month_assignment.json', assignment.document)
        atomic_json(metadata / 'campaign.json', json.loads((campaign.root / 'campaign.json').read_text()))
        atomic_json(metadata / 'controller.json', {
            'job': os.environ['SLURM_JOB_ID'],
            'coordinator_source': source_identity(SOURCE),
            'input_partitions': config['input_partitions'],
            'max_active_inputs': config['max_active_inputs'],
            'cluster': args.cluster,
            'shard': assignment.cluster if assignment else args.cluster,
            'max_active_models': campaign.max_active_models,
            'model_partition_target_nodes': campaign.model_partition_target_nodes,
            'max_preemptible_models': campaign.max_preemptible_models,
            'model_time': campaign.model_time,
            WIND_10M_CEILING_KEY: campaign.wind_10m_ceilings,
            WIND_MACH_CEILING_KEY: campaign.wind_mach_ceilings,
            WIND_ITERATIONS_KEY: campaign.wind_iterations,
            'submission_stop_at': stop_at.isoformat() if stop_at else None,
            **{key: config[key] for key in FORCING_OPTIMIZATION_KEYS},
        })
        last_maintenance = None
        previous = None
        local_finished = False
        while True:
            if not local_finished and not submissions_closed(stop_at):
                try:
                    campaign.prepare_inputs()
                    campaign.submit_wind_archive()
                    campaign.submit_monthly_checkpoint()
                    campaign.submit_segments()
                except SubmissionDeadlineReached:
                    pass
            closed = submissions_closed(stop_at)
            drained = closed and not has_active_campaign_jobs(campaign.root)
            status = campaign.status()
            published = {'job': os.environ['SLURM_JOB_ID'], 'months': status}
            if stop_at:
                published['submission_stop_at'] = stop_at.isoformat()
                published['submission_state'] = (
                    'stopped' if drained else 'draining' if closed else 'open'
                )
            if assignment is not None:
                published['assignment'] = assignment.document
                if assignment.is_primary:
                    published['months'] = assignment.combine_status(status, campaign.segment_hours)
            if published != previous:
                atomic_json(metadata / 'status.json', published)
                previous = published
            complete = local_finished or campaign.complete()
            now = time.monotonic()
            maintained = local_finished
            if not local_finished and (drained or complete or last_maintenance is None or now - last_maintenance >= 900):
                maintained = maintain(campaign, control, status, refill=not closed)
                last_maintenance = time.monotonic()
            if complete and maintained:
                if finish(config, assignment):
                    return
                local_finished = True
            if drained:
                print(f'Submissions stopped at {stop_at.isoformat()}; submitted jobs drained', flush=True)
                return
            if now - started >= 23 * 3600:
                if not closed:
                    try:
                        rollover(stop_at)
                    except SubmissionDeadlineReached:
                        continue
                return
            delay = 60 if not stop_at or closed else min(
                60, max(0, (stop_at - datetime.now(timezone.utc)).total_seconds())
            )
            time.sleep(delay)


if __name__ == '__main__':
    main()
