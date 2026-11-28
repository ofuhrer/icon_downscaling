# Restartable R&D campaigns

For one short case, follow the [step-by-step walkthrough](../docs/balfrin-quickstart.md).
Use the controller for restart chains, retries and concurrent Slurm work.

`rd_campaign.py` prepares hourly hicarprep forcing records and runs each
season as serial restart-linked segments. Independent seasons may run in
parallel only when allowed by `max_active_models`. Model partition, global
model concurrency, input concurrency and CPU placement are bounded by the
campaign configuration. `model_max_partition_fraction` fails closed when that
configured concurrency could reserve more than the selected share of a live
partition.

State is only what restart recovery needs:

- `<record>.ready` means an hourly forcing file is complete; sparse experiments
  additionally publish `<record>.lbc.nc.ready`;
- `attempt-N.job` records the Slurm job ID for a submitted attempt;
- `segment.json` is published with `"status": "complete"` after validation
  and identifies the terminal restart. Older reports use a separate
  `segment.complete` marker.

Use the controller and segment runner from the same checkout when resuming
a campaign.

The controller's POSIX lock lives at `controller.lock`, which also records
the last owner's PID and host.

Interrupted or failed attempts use a new directory and are retried up to the
configured bound. A chain advances only from a completed predecessor restart.

After a successor is complete, `scripts/restart_transition_provenance.py`
can atomically publish `restart_transition.json` in that successor attempt.
The compact receipt binds both completed segment reports, the exact restart
symlink target, restart size and SHA-256, and the campaign/attestor source
identities.  The national evaluator accepts this receipt after the consumed
intermediate restart and input symlink are removed, but still requires each
season's final restart. Receipt creation reads the checkpoint once. Repeated
backfill and cleanup validate the retained size and receipt identity without
rereading tens of gigabytes; evaluator validation keeps full payload hashing
as its default while a payload remains present. Backfill all currently
provable transitions with:

```bash
python scripts/restart_transition_provenance.py --campaign-config <source-campaign-config.json>
```

Run once to submit currently eligible work, or watch continuously:

```bash
python orchestration/rd_campaign.py campaign.json
python orchestration/rd_campaign.py campaign.json --watch
```

The JSON configuration supplies `root`, `repo_root`, `forcing_dir`,
`hicar_executable`, `hicar_support_dir`, `hicar_build_provenance`, `python`,
RBF weights, and `seasons` with `name`, `start`, `end`, and the valid-time
runtime-domain file. A season may also carry a preverified lowercase
`static_sha256`; when present it enables receipt-bound publication validation
without rehashing and rereading the static/science arrays for every hour.
Without it, input generation retains the full validator. `use_sparse_lbc`
defaults to false because regular forcing
owns production relaxation; sparse-LBC experiments must opt in explicitly.
`input_rbf_backend` (`numpy` or `numba`) makes the qualified accelerated path
explicit in campaign provenance. Compiled RBF kernels reuse the campaign-local
`input_numba_cache` across hourly worker processes; campaigns
may override it with `input_numba_cache_dir`. `input_rbf_threads` defaults to
one because the full Swiss domain is memory-bandwidth limited; smaller-domain
campaigns may opt into measured threaded RBF scaling.
`input_pressure_backend` selects `python`, `numba`, or `numba-batched`.
Both Numba pressure backends require `input_rbf_backend=numba`. The batched
backend also requires `input_reuse_pressure_terms=true`.
`input_omit_derived_fields=true` skips computing potential temperature and
density for forcing output. These settings apply to newly submitted input jobs.
`radiation_scheme` selects `rrtmgp` or `rrtmg` and is passed through to both
namelist rendering and restart validation. `defer_uploads` defaults to false;
when enabled it opts the NVHPC OpenACC runtime into deferred data uploads with
a one-byte threshold. It cannot be combined with `acc_synchronous` and should
be enabled only after a topology-matched output/restart A/B gate. Each season
has its own forcing cache because records embed the runtime-domain identity.

The Linard national hourly-wind configuration uses `model_partition=normal`,
`max_active_models=1` and `model_max_partition_fraction=0.5`. It requests
16 nodes with four compute ranks and one I/O rank per node, or 36.4% of the
44-node partition. `model_gpu_min_memory_mib=81920` requires every allocated
GPU to have at least 80 GiB. Each attempt records the checked inventory in
`gpu_inventory.csv`. The default of zero leaves this check disabled for other
configurations.

The controller refuses dirty coordinator/HICAR trees and refuses executables
built from an uncommitted HICAR patch. Each completed segment must contain the
exact expected output times, an exact-time terminal restart, the selected
physics recorded in that restart, and every hourly forcing bracket (plus LBC
when selected). A
separate 2 h continuous-versus-1 h segmented comparison is required before a
seasonal campaign. Acceptance is based on finite fields, timing continuity and
perturbation magnitude relative to uninterrupted evolution; bit identity is
not required.

`streaming_start_records` lets a segment start with a contiguous prefix of
published hourly records. The controller writes the complete ordered list
before submission. HICAR waits for the remaining `.ready` markers, and the
launcher validates every forcing record before accepting the segment. After
a forcing timeout, the controller waits for the complete window before retrying.
`input_lookahead_chains` bounds preparation to the earliest unfinished chains.
`preemptible_overflow` defaults to one extra chain on `preemptible` while keeping
the configured `normal` slots. `max_preemptible_models` sets an explicit
overflow count. A confirmed preemption preserves the accepted
checkpoint and delays resubmission to the overflow slot by 30 minutes.

The Swiss 2020 controller can split the year using the tracked
`swiss_2020_wind_cluster_assignment.json` and `HICAR_ANNUAL_ASSIGNMENT`.
Use the existing primary scratch directory on Linard and a sibling suffixed
`_balfrin` on Balfrin. Both use the published build and monthly static inputs
from the primary directory. Each controller keeps its own Slurm job records,
forcing cache, scratch outputs, and logs. Both publish their assigned months
under the annual durable root.

Activate an agreed split by handing off Linard's controller with the assignment
before starting Balfrin. Linard checks that the transferred months have no
existing work and publishes the assignment before Balfrin can start. Linard
merges progress from the two controllers and publishes annual readiness only
after both groups' exact coverage passes. Leave the assignment unset for an
unsplit Linard campaign.

An optional `wind_archive` config publishes each validated hourly wind segment
in `attempt-N/archive/` through one CPU job at a time on `pp-long`. The mask
path and its SHA-256 identify the archive grid coverage. The national profile
keeps Switzerland plus a 5 km buffer, packs hourly wind to CF int16 at
0.01 m/s, retains surface diagnostics at 00, 06, 12 and 18 UTC, and uses
shuffle plus level-1 deflate. Set `wind_step_ms` to zero for a value-exact
archive within the same spatial and temporal coverage.

The worker checks decoded values, masks, timestamps and wind precision
before publishing `archive.json` and `archive.ready`. A campaign with
archiving enabled reports both completed and archived segments.

Set `monthly_restart_archive.root` to the campaign's durable checkpoint
directory to retain the model state at **00 UTC on the first of each
calendar month**. The controller requires every intervening month boundary
to be a segment endpoint and includes due monthly products in campaign
completion. One CPU worker creates a shuffle+deflate NetCDF copy, checks the
metadata and raw bytes of every variable, and publishes the copy and receipt
under `<root>/<season>/<YYYY-MM-DDTHHMMZ>/`. The default deflate level is 1.
Each compressed checkpoint contains the full restart state.

## Rolling payload cleanup

Completed segment outputs and compact hicarprep manifests are sufficient for
evaluation; multi-gigabyte forcing payloads are operational inputs. A forcing
record becomes cleanup-eligible only when its valid time is strictly before
the first incomplete segment of its season. This preserves the endpoint
shared with the next segment. The cleanup planner additionally excludes every
record referenced by a live model or input job and retains each publication
manifest. An intermediate restart becomes eligible only after the completed
successor has a valid transition receipt. The latest completed checkpoint of
every season is always retained, including the final checkpoint of a finished
season. If monthly retention is configured, cleanup keeps a month-boundary
restart until its durable archive is published. Apply checks the archive's
checksum before removing the scratch checkpoint.

Run the tool as a module on an authorized CPU node. Dry-run is the default:

```bash
python -m orchestration.cleanup_campaign_payloads campaign.json \
  --plan-output cleanup-plan.json
```

Review the exact targets and byte count, then provide both the saved plan and
its printed digest:

```bash
python -m orchestration.cleanup_campaign_payloads campaign.json \
  --plan-file cleanup-plan.json --apply PLAN_SHA256
```

Add `--include-archived-wind-output` to the dry run to include original
hourly output backed by a published archive. Apply verifies both payload
checksums before deleting any planned files. The hourly wind evaluator
automatically reads the archive once the original output is retired.

Apply mode authenticates the saved plan, obtains a campaign-local cleanup
lock, and recomputes configuration, filesystem, segment-frontier, receipt, and
Slurm-job safety. It refuses the entire operation if any planned target has
changed. For each accepted record it removes the zero-byte `.ready` marker
before the payload, so an interrupted cleanup never leaves a missing file
advertised as ready. The `.hicarprep-manifest.json` remains as the compact
validated input-generation receipt. For a restart it removes the successor's
staging symlink before the consumed predecessor checkpoint, retaining
`restart_transition.json`; interruption therefore leaves either the original
fully verifiable transition or a resumable receipt-plus-terminal state.
