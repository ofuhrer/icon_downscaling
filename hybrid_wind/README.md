# Diagnostic wind downscaling

The development target is hourly 10 m scalar wind speed and east/north components
at 250 m across Switzerland for 2005–2024. The stretch budget of 5,000 GPU
node-hours implies 103 GPU node-seconds per simulated hour including inference,
analysis, I/O and retries. Account for CPU preparation and storage separately.
Keep 2020 for development. Reserve 2019 and 2023 spatial holdouts for independent
evaluation after checking actual training and observation availability.

## Current status

The national 250 m prototype runs end to end. **Keep it in pilot
use.** Full-year accuracy after the terrain calculation, strong
winds and uncertainty at exposed sites remain unresolved.

- **Archive.** All [240 input months](qualification.md#extending-the-inventory)
  passed the catalogue check. The original historical workflow
  has verified products for 1–4 January 2005 and 31 December 2024.
  It passed an interruption and restart. The other 7,300 historical
  days still require decoding, processing and verification.
- **Validation.** The [24-day 2019 sample](terrain_calibration.md#verified-24-day-sample-and-2019-estimates)
  covers two days in every month. Across 48 sites, hourly speed
  MAE was 1.130 m/s vs 1.259 for the gridded blend and 1.210 for
  MLWind. At 31 well-covered sites the estimated MAE of annual
  means was 0.682 m/s vs 0.674 for MLWind. In the [24 matched 2023
  days](terrain_calibration.md#verified-24-day-replication-in-2023)
  hourly MAE was 1.115 vs 1.257 and 1.180 m/s. The corresponding
  estimated MAE of annual means was 0.709 vs 0.793 for MLWind.
  Across both samples the hybrid detected one of 200 strong valley
  reports. [Matching 23 stations and reporting hours](terrain_calibration.md#how-much-does-annual-station-selection-change-the-comparison)
  reduces the estimated annual-mean MAE advantage over MLWind in
  2023 from 0.083 to 0.007 m/s. The matched panel excludes both
  Mattmark and Flüela.
  A [20-year holdout panel](qualification.md#historical-verification-coverage-and-changes-of-installation)
  is available for independent station checks. Its coverage changes
  markedly over time. On the [sparsest day](terrain_calibration.md#a-national-day-at-minimum-historical-support)
  the directional pilot passed national readback. Four stations
  provided 96 speed observations and no strong winds.
- **Continuous verification.** [1–23 January 2019](terrain_calibration.md#continuous-verification-through-23-january-2019)
  passed 22 midnight checks, including the resumed run.
  Among 46 reporting holdouts, speed MAE was 1.447 m/s vs
  1.524 for the grid blend and 1.456 for point MLWind. The
  hybrid detected 19 of 303 strong valley reports. Keep this
  window separate from the monthly estimates.
  An optional [direction warning](terrain_calibration.md#direction-errors-and-weak-horizontal-vectors)
  passed national readback on 8 January. It missed most errors
  above 90° at measured speeds ≥2.5 m/s.
- **Strong winds.** At 141 of the 200 strong valley reports
  [all four local speeds](terrain_calibration.md#how-many-strong-winds-can-local-reweighting-recover)
  were at or below 8 m/s. The [partner directions](terrain_calibration.md#do-the-two-partner-masts-see-a-persistent-wind-axis)
  show a persistent axis at Mattmark and a roughly 15° shift
  at Flüela from 2019 to 2023 after matching weather classes.
  Retain both sites. Check exposure history before interpreting
  interannual direction changes.
- **Terrain.** The [terrain screen](#terrain-representation-and-uncertainty)
  flags 15.5% of Swiss grid centres. The eight flagged stations had
  roughly twice the hourly speed error of the remaining 40, but
  Mattmark and Flüela Hospiz were unflagged. Keep strong valley
  winds as a separate limitation.
- **Sparse inputs.** [Replaying the 2005 reporting pattern](terrain_calibration.md#speed-uncertainty-when-station-reports-are-missing)
  reduced overall point coverage by less than half a percentage
  point in both transfer years. Local changes were larger. Even
  with actual reports only 36% and 25% of strong valley observations
  fell inside the provisional point limits.
- **Throughput.** [Concurrent processing](terrain_calibration.md#where-more-overlap-could-help)
  reduced a matched CPU run from 1,127 to 642 s. A separate
  [four-GPU test](terrain_calibration.md#four-simultaneous-directional-replays)
  implies roughly 364 elapsed node-hours for 20 years if its
  short rate holds. The [national CPU audit](terrain_calibration.md#national-cpu-cost-including-readback)
  implies about 9,463 allocated CPU-hours plus 1,054 for independent
  readback with one producer per host. The 24-day mix of placements
  implies 11,411 plus 1,048. The 24 days in 2023 with one producer per host
  give 9,229 plus 1,168. Both samples imply a combined 3.56 TB
  for archived surface winds and provisional limits. Allow separately
  for staging, retries and any optional direction flags.

Use the [calendar pilot procedure](#consecutive-verification-pilots)
for historical windows. Keep research variants separate from
the original verification and historical archives.

## First hypothesis

Does a terrain-following diagnostic calculation retain useful wind structure
after introducing a statistical correction? Compare the same 24-level background
with and without 75% MLWind speed adjustment (100 m e-folding depth), against
MLWind and an unconstrained surface blend. Use the 32 km Gaudergrat grid and
the two May 2022 lidar windows. Use the frozen posterior withholding 11 stations
within 15 km. Score WFJ and ARO separately. Only WFJ is outside the training
station set and inside the unblended domain. Both dates occur in training.

Run from the coordinator root with a local copy of domain.nc and the hicarprep
files named YYYYMMDDTHHMMSS.nc from gaudergrat_2022_v1/32km_250m/forcing.
The isolated pilot needs 00–02 UTC on 2 May. The paired run needs 12–21 UTC
on 2 May and 08–17 UTC on 3 May inclusive. Use the existing Gaudergrat
analysis folder containing H250-mast.csv and snapshots/mlwind-250-windows.npz
from the [case study](../case_studies/gaudergrat_2022/rea780/lidar.md).

```sh
python3 -m pytest -q tests/test_hybrid_wind.py
python3 -m case_studies.gaudergrat_2022.hybrid tmp/hybrid/gg tmp/gg22 tmp/hybrid/pilot --pilot
python3 -m case_studies.gaudergrat_2022.hybrid tmp/hybrid/gg tmp/gg22 tmp/hybrid/paired
```

## Interpretation

The initial solver uses the projected local Cartesian grid. It reconstructs
moist density, rotates winds, applies a height-decaying speed adjustment
along the background 10 m vector, then adjusts all face fluxes to enforce
anelastic continuity. The correction norm uses layer-mean thickness. A cosine
transform in x and y and a tridiagonal solve in z give a direct solution.
The lateral transports are held fixed during projection and the top is open.
The conserved face transports differ from interpolated point velocities.
The local metric, upper boundary and wind response in steep terrain need
sensitivity tests before extrapolation to Switzerland.

The 10 m operator interpolates between the first two mass levels or holds the
lowest value if above 10 m. Scalar and vector averages use the two endpoints
of the hour. The ML target is hourly, so adjacent intervals can adjust their
shared endpoint differently. No prognostic momentum, surface exchange or
turbulence evolution is implied. Output speed and components are in m/s,
and max_flux_error is in kg m^-2 s^-1. The Gaudergrat example counts hours
from 2 May 2022 at 00 UTC. The national files use an epoch of
1 January 2005 at 00 UTC. Read time_bounds for the averaging interval.

## Archive workflow

See [qualification evidence](qualification.md) before interpreting a result.
The release target is 7,305 UTC days starting 1 January 2005. The first interval
ends at 01 UTC and the last ends at 00 UTC on 1 January 2025. The current
restart unit is a fixed block of 1–24 hours. Stage closed forcing endpoints,
including the next midnight for a day, and a matching domain.nc. Use the
same immutable block partition, input files and commits on retry.

```sh
python3 -m case_studies.gaudergrat_2022.hybrid_target tmp/hybrid/gg \
    tmp/gg22/snapshots/mlwind-250-windows.npz 2022-05-02T12 2 target.npz
python3 -m hybrid_wind.produce tmp/hybrid/gg output 2022-05-02T12 2 \
    --target target.npz --commit "$(git rev-parse HEAD)" --hicar "$(git rev-parse HEAD:HICAR)"
```

A missing target fails unless --diagnostic is specified instead. Each NetCDF
stores the level count, source commits, input checksums, UTC time bounds, direct
statistical support, closure residual and three hourly surface fields. The driver
checks the temporary file, renames it and publishes a checksum in the ready
marker. Repeating a completed block verifies the hashes. A changed source,
configuration or corrupt output requires a separate destination or investigation.
The driver does not reconcile overlapping blocks or search upstream archives.

On Balfrin use a clean snapshot of a pushed commit. Export REPO_ROOT,
COORDINATOR_COMMIT and HICAR_COMMIT and run the live partition check before
each submission. static.sbatch builds the buffered Swiss geometry, using the
existing native HSURF file. pilot.sbatch uses STATIC_DIR, DAY and INTERVALS
(1 or 2) with the operational MLWind grid. Use pp-short and an exclusive
456 GB CPU node with --mem=0 for national work. The delivered posterior may
include evaluation sites. Its increment tapers within the outer 5 km of its
footprint and vanishes in the external buffer. Keep these engineering tests
separate from verification. prepare.sbatch is the small-domain alternative
using the existing HICAR land initialization for date-specific forcing.

## Release criteria

1. Reproduce available MLWind predictors from raw REA-L where needed, including
   time offsets, station history and missingness. Explicitly test first and last
   hours, leap days, gaps and the 2009–2010 transition. Compare all-site and
   stable-network time series. Quantify uncertainty from changing coverage.
2. Freeze parameters before opening independent 2019 and 2023 results. Exclude
   target stations from training and simultaneous conditioning. Score equal-site
   hourly and annual speed MAE, vector errors, direction above 1 m/s, exceedance
   skill above 8 m/s, and uncertainty coverage by topography and network. Use
   common hours and spatial and temporal blocks. Compare the frozen GP, 75/25
   REA-L blend and matched HICAR where available. The 2020 campaign is a
   development comparator. Reserve an independent short HICAR replay if needed.
3. Require evidence of added skill over the inexpensive blend or a documented
   benefit in direction or physical consistency with acceptable speed error.
   A small residual alone is insufficient. Test upper and lateral boundaries
   and the local Cartesian approximation before interpreting 3D flow.
4. Validate restart and completeness on a short national production sample.
   Time forcing, inference, adjustment, validation, retries and data transfer.
   Report separate CPU and GPU allocation costs and storage. Seek a separate
   production decision before committing resources to the complete archive.

### Boundary reproduction

Use predictors.sbatch for the first three hours of ten-minute components
and the first two hours of surface, model-level and pressure-level fields.
Generate points.npz with `python3 -m hybrid_wind.replay points TMP` in a
private snapshot. TMP contains the gg22, sek2020 and hybrid input folders
described in the qualification notes. replay.sbatch uses the closed raw
files from job 6033129 as a pilot fixture and retrieves a May 2022 check.
For a different attempt, bind the new source path explicitly. Copy the two
validated NPZ subsets to REPLAY. Use separate empty working folders and the
coordinator root on PYTHONPATH. The inference environment needs the approved
SEK production artifacts and obsweatherscale checkout, as for predict.py.

```sh
python3 -m hybrid_wind.first_day features "$TMP" "$REPLAY"
python3 -m hybrid_wind.first_day infer "$TMP/sek2020/prod"
python3 -m hybrid_wind.produce "$TMP/hybrid/early" result 2005-01-01T00 2 \
  --commit "$COORDINATOR_COMMIT" --hicar "$HICAR_COMMIT" --target target.npz
python3 -m hybrid_wind.audit result --start 2005-01-01 --stop 2005-01-01T02
```

Use --alternative on the features step in a fresh folder to test the other lag.
Audit without dates checks the entire archive. It requires unique conditioning
coverage, consistent grid and code revisions, and matching reused forcing hashes
under each static file. It reports replacement lags and input modes separately.
A successful inventory says nothing about forecast accuracy, calibration or
climatic homogeneity. Ready markers without valid data are errors.

### National one-hour comparison

The engineering and verification replays share only meteorological inputs,
geometry and methods. Do not score the delivered operational posterior as
an independent estimate.

1. Use static.sbatch and pilot.sbatch with the national resources above.
   The engineering pilot uses DAY=2020-01-14 and INTERVALS=1.
2. Use withhold.sbatch at c6c617d for the LV95 predictors. From a private
   directory holding the resulting grid.npz, run
   `python3 -m hybrid_wind.withhold infer SOURCE` at 97fcc84 with the
   frozen GP environment. SOURCE holds prod and the annual station inputs.
   Compare all 83 reproduced excluded-site estimates with annual-prod.
3. Publish withheld.npz with a verified checksum and ready marker into a
   private snapshot for pair.sbatch at 2cfba01. Use the validated national
   input folder as PILOT. The job loads the same two REA-L endpoints and
   uses only the separate withheld map for verification. The 75% increment
   is applied before projection or through the compensated column variant.
4. Copy comparison.npz after validation into a fresh analysis directory.
   Run `python3 -m hybrid_wind.score_pair SOURCE WITHHELD COMPARISON` at
   62e5a88. Inspect stations.csv, metrics.csv and sensitivity.csv. The native
   rows take the nearest LV95 cell directly. The cell rows select it through
   the nearest diagnostic cell. Neither blend is projected. Elevated and
   low terrain classes use TPI over 2 km with cutoffs of ±50 m. The paired
   bootstrap resamples occupied 50 km LV95 blocks 5,000 times with seed 2020.
   It tests spatial sampling sensitivity for this hour only.
5. direct.sbatch at d4fff21 is a separate forcing experiment for the same hour,
   using the operational target and the pilot files to isolate numerical
   differences. Start with the local case and use GRID=national only with
   --exclusive --mem=0 --cpus-per-task=8 on a 456 GB pp-short node.
   The pilot fixture paths in these scripts identify the measured jobs.
   Bind replacements to the correct geometry, grid, dates and source versions
   before repeating. Only the production driver publishes hourly NetCDF.

### Native LV95 analysis

Use a fresh archive of the pushed coordinator revision and its HICAR pin.
The batch scripts require REPO_ROOT, COORDINATOR_COMMIT and HICAR_COMMIT.
Live-check pp-short before every submission. For AREA=swiss always override
the small-case allocation with --exclusive --mem=0 --cpus-per-task=8.
The initial experiment uses the private grid and posterior files from the
January comparison above, with both checksums pinned in lv95.sbatch.

1. At ee52908 run lv95.sbatch with AREA=cha. Confirm full support at the
   centre, vertical levels, scalar/vector consistency, mass residual and
   the exact match to the corresponding 129 × 129 native GP cells. Then
   use AREA=swiss. Keep weights.nc, domain.nc, sources and lv95.npz with
   the published ready markers. Reusing these weights requires identical
   source and target grids. This is a wind-only geometry, with no land
   surface model. The national terrain and increment use a cosine taper
   over 10 km. The small domain uses 8 km.
2. At 93a02e0 pass the national lv95.npz as an additional fourth path in
   the score_pair command above. Only the lv95 rows evaluate the aligned
   diagnostic, surface blend and projected analysis. All scores use the
   same hour and withheld IDs.
3. At f1ea93f run block.sbatch in a fresh submission using AREA=cha,
   STATIC_JOB=6033245, BEGIN=2020-01-13T23 and INTERVALS=2. The start format
   is YYYY-MM-DDTHH in UTC. With no HELDOUT_SHA this is a delivered-map
   engineering replay. Use STATIC_JOB=6033247 for AREA=swiss. The job reads
   an endpoint from the new 00 UTC cycle at midnight, checks both cycle
   geometries and publishes the results after validation. It verifies the
   existing block on the second call. If an endpoint or model signature
   changes, start a separate output directory. Retain private endpoints
   during qualification. Their digests are part of the restart signature.
4. For another 2020 evaluation hour set ENDING_HOUR in withhold.sbatch at
   166ea2d. Transfer the validated grid.npz to an empty private directory.
   With the same frozen GP environment and obsweatherscale ec7c312, run
   `python3 -m hybrid_wind.withhold infer SOURCE ENDING_HOUR` with the
   numeric ending hour. Verify the station posterior replay and transfer
   withheld.npz under its SHA-256 digest plus .npz to the job snapshot.
   Validate the temporary copy, rename and create the .npz.ready marker.
5. Run block.sbatch with AREA=swiss, HELDOUT_SHA equal to that digest,
   STATIC_JOB=6033247, INTERVALS=1 and BEGIN one hour before the selected
   ending time. This mode publishes a second, diagnostic-only control.
   Retrieve both NetCDF products and checksum markers. In a fresh analysis
   directory at d7a13fc run
   `python3 -m hybrid_wind.score_block SOURCE WITHHELD PRODUCT CONTROL`.
   PRODUCT and CONTROL are the two NetCDF paths. The scorer checks the
   posterior digest, IDs, timestamps, geometry and forcing. A spatial
   bootstrap is conditional on that weather situation. A single case
   cannot quantify climate skill or generalization to other years.

Use `python3 -m hybrid_wind.support_check SOURCE GRID WITHHELD STATIONS`
at 7f3fc5f to separate station and grid contributions. GRID is grid.npz from
the corresponding predictor job. STATIONS is the stations.csv produced by
score_pair or score_block. The grid-only blend samples the 1 km REA-L speed
predictor used at that 250 m cell. The native_cheap row in the earlier
tables uses station REA-L and a gridded GP. The support comparison records
the three distinct combinations explicitly.

The 24-hour throughput case uses f1ea93f, AREA=swiss, STATIC_JOB=6033247,
BEGIN=2020-02-11T00 and INTERVALS=24 with HELDOUT_SHA unset. This tests
production with a delivered posterior and cannot verify held-out skill.

### Surface shear, vector checks and evaluation masks

From pushed snapshots with the standard partition and provenance checks,
run shear.sbatch at 11c4b9b with AREA=cha, then AREA=swiss on one exclusive
CPU node. These replays use the retained endpoint blocks, predictor grids
and hash-checked held-out maps listed in shear.py. Check files.sha256 after
transfer. Score each national case at 1154e00 in a private working directory.
Use the 313 station table from score_pair with lv95.npz, and the 986 and
4718 tables from score_block. The scalar and vector controls must reproduce
the earlier answers to within 0.00002 m/s.

```sh
python3 -m hybrid_wind.score_shear SOURCE STATIONS shear-986.npz
python3 -m hybrid_wind.score_directions SOURCE DIRECTIONS INSTALLATIONS .
```

Repeat score_shear for all three hours before running score_directions.
SOURCE contains the annual station files. DIRECTIONS is the validated
output of directions.sbatch at 8efcedf, with separate SwissMetNet CSVs
and HICAR vector NPZs. INSTALLATIONS is the dated wind installations CSV.
The observation and historical source data stay outside git.

Run splits.sbatch at aa46e2a on pp-short to audit the training, validation,
test and predictor time axes. The availability file contains finite flags
and identifiers only. At 19851ae run the following commands with absolute
paths. METADATA is stations_metadata.csv from MLWind. Use the frozen GP
environment and obsweatherscale ec7c312. Run the pilot before full inference.
Make the pushed repository importable on PYTHONPATH from the pilot and
full directories. The sparse prefix allows reuse of the network comparison.

```sh
python3 -m hybrid_wind.reserve design INVENTORY METADATA SOURCE
python3 -m hybrid_wind.reserve pilot SOURCE split-2020.npz pilot
(cd pilot && python3 -m analysis.wind2020.predict sparse SOURCE/prod)
python3 -m hybrid_wind.reserve full SOURCE split-2020.npz full
(cd full && python3 -m analysis.wind2020.predict sparse SOURCE/prod)
python3 -m hybrid_wind.network SOURCE full
python3 -m hybrid_wind.sensitivity SOURCE full
```

The reserved split files store hours since 2020-01-01 00 UTC, exact and
one-hour-margin eligibility, site availability and the conditioning IDs
at least 10 km from all 48 targets. The margin is a sensitivity guard for
adjacent predictors. Use 2019 for the first complete independent calendar
year. Freeze model choices and scoring before reading target values.

For an independent local readback of the daily engineering product run
`python3 -m hybrid_wind.day_check DAYFILE 2020-02-11 HELDOUTFILE` at
d686a10 with both NetCDF checksum markers. HELDOUTFILE is the February
hour from job 6033250. The code checks identical driving winds, geometry
and method before computing differences associated with the GP inputs.

### Reconstruct the opening hours and test the predictor boundary

Use pushed snapshots and private working directories for each stage. ROOT
contains sek2020, gg22 and hybrid as in the preceding experiments. RAW and
MAPS are the absolute working directories for the first two stages. Preserve
the 2020 grid.npz from hour 986, both lv95.npz files from jobs 6033245 and
6033247, and the dated station files. Do not publish raw observations.

1. At 537dc40 run `python3 -m hybrid_wind.replay national ROOT` in RAW.
   Stage points.npz in REPO_ROOT with checksum validation and a ready
   marker. Submit replay.sbatch on pp-short with PROBE_DATE=20200211 and
   POINTS_SHA set to its SHA-256. This uses the existing 2005 extraction
   from job 6033129. Transfer the four validated NPZs named by date from
   data/hybrid-JOB to RAW. The SX table comes from the MLWind grid support.
2. At 7a9969e use the frozen GP environment in MAPS. Run
   `python3 -m hybrid_wind.hindcast ROOT RAW check`, inspect the matched
   storm-hour discrepancies, then repeat with `early`. Only the static
   predictors and sector lookup use the 2020 tables in the early case.
   Use the dated installation screen and the same GP station coordinates
   throughout. This experiment supports only the two specified dates.
3. Stage cha.npz and swiss.npz by SHA-256 with ready markers as for the
   held-out blocks. At 7a9969e submit block.sbatch on pp-short with
   BEGIN=2005-01-01T00, INTERVALS=2, HISTORICAL_SHA set to the corresponding
   digest and HELDOUT_SHA unset. First run AREA=cha with STATIC_JOB=6033245.
   Require successful audit before AREA=swiss with STATIC_JOB=6033247 on
   one exclusive CPU node with eight threads and full memory. At fd00137
   use `python3 -m hybrid_wind.hindcast_check ROOT RAW MAPS PRODUCT` with
   the national NetCDF and its checksum marker. Omit PRODUCT for the
   terrain-sector attribution alone.
4. At 9c923dd run `python3 -m hybrid_wind.early_network ROOT` with the
   saved availability inventory from 6033272. Retain early-mask.npz as
   MASK. At a7af130 run transition.sbatch on pp-short. Use its week.npz
   as WEEK. In separate private directories with the frozen GP environment
   run `python3 -m hybrid_wind.transition ROOT WEEK MASK 1` and then
   repeat with 168. The experiment changes the available stations at
   identical dates and weather. It never uses target observations.

For the seasonal extension at f259134 set SEASONAL=1 in transition.sbatch.
Run the same command with the new WEEK file and 672 in a fresh directory.
Check that the first 168 predictions at every site reproduce the pilot.

### Historical reconstruction on Balfrin

Use the frozen GP environment for the export and original implementation
checks. The cluster inference code needs NumPy and SciPy, with the existing
Balfrin netCDF4 and Blosc readers for the static inputs. Keep model weights,
station packages and output under the private project roots. Use absolute
paths for the local ROOT, MASK and MODEL.

1. At be2fa5e run `python3 -m hybrid_wind.portable ROOT/sek2020` in an
   empty directory with the approved model artifacts and obsweatherscale
   on PYTHONPATH. The export writes frozen.npz (MODEL) and compares the
   mean, standard deviation and expected speed with the original posterior.
2. At 62dbb3a run
   `python3 -m hybrid_wind.history pack ROOT MASK 2005-01-01T00 48`
   with the screened early-mask.npz. This creates stations.npz containing
   only the specified UTC hours. The package can span up to 744 intervals
   inside the pre-2010 inventory. Copy this and MODEL to the pushed snapshot
   on Balfrin. Validate both checksums, atomically rename each to SHA.npz,
   then place the corresponding SHA.npz.ready marker. Set STATIONS_SHA and
   FROZEN_SHA to the respective lowercase hexadecimal checksums.
3. Submit cycle.sbatch with the two digests, BEGIN and INTERVALS (1–24).
   The tested pairs were 2005-01-01T00 with 2 and 2005-01-01T22 with 4.
   Set AREA=swiss, check pp-short live and use the standard provenance
   variables for all submissions. This step uses four CPU threads and
   publishes data/cycle-JOB/posterior.npz and posterior.sha256. It uses
   the previously validated static grid from 6033154. The selected
   covariance policy uses reporting stations only.
4. Submit block.sbatch with HISTORY_JOB set to this cycle job number.
   Leave HELDOUT_SHA and HISTORICAL_SHA unset. Use the CHA static grid
   and short test first. For the Swiss domain use STATIC_JOB=6033247,
   AREA=swiss, --exclusive --mem=0 --cpus-per-task=8. Each solver block
   must be a contiguous subset of the posterior hours. For the four-hour
   example use 2005-01-01T22 and 2005-01-02T00 with INTERVALS=2 each.
   Verify both jobs and their checksum markers before reading the pair.
5. For the opening-hour GPyTorch check use history_check at 340011d with
   ROOT and the transferred posterior directory. For adjacent blocks copy
   each private target.npz and result/*.nc{,.ready} into a separate
   BLOCKS/JOB directory, preserving the result subdirectory. Run at c1d3ad2
   `python3 -m hybrid_wind.chain POSTERIOR BLOCKS 2005-01-01T22 4` with
   the posterior.npz and adjacent posterior.sha256. The check requires
   a common endpoint and exact matching target slices.

For an independent weather-input replay, leave both SHA variables unset
in cycle.sbatch. This uses the 21-site weights from 6033298. Run at 62dbb3a
`python3 -m hybrid_wind.cycle_check ROOT/sek2020 SAMPLE MODEL` with its
sample.npz. Jobs 6033393 and 6033402 at a98c05c predated automatic sampling.
The sample for the latter was extracted with `hybrid_wind.history sample`.

In a private local directory run `python3 -m hybrid_wind.variance ROOT MODEL MODE`
at 340011d for pilot, seasonal and year in that order. The seasonal branch
uses the 2010 network replays. The other two use 2020. At c1d3ad2 run
`python3 -m hybrid_wind.uncertainty ROOT/sek2020 MODEL year.npz pilot.npz`.
At 723d3d3 run `python3 -m hybrid_wind.interval_transfer ROOT MODEL` on the
three 2020 native cases. The resulting intervals are research diagnostics.

### Historical station calendar and retries

Use a private working directory for all station material. At ba07284 run
`python3 -m hybrid_wind.archive_network ROOT` with the earlier inventory
and corrected series in place. At 0494f83 run
`python3 -m hybrid_wind.calendar_plan ROOT MASK MONTHS` with that
archive-mask.npz. Repeating verifies the monthly inputs and calendar.
A changed input or an unsealed package requires investigation or a fresh
destination. No jobs are submitted. Each days.jsonl row gives BEGIN,
INTERVALS and the monthly STATIONS_SHA for the pushed cycle snapshot.
Check the calendar marker and digest of the selected file before staging.
Use the same frozen model and publish the packages by verified digest
as in the historical run instructions. The date is the interval start.

At a58a9ca, to repair missing, unsealed or changed monthly station
files under an intact pinned calendar, use a fresh private destination.

```bash
python3 -m hybrid_wind.calendar_recovery "$ROOT" "$MONTHS" "$NEW_MONTHS"
```

This requires the original corrected observations, station metadata,
calibration inputs and sealed reporting mask. It copies intact packages,
regenerates affected months from the observations, checks every byte
digest and publishes the calendar last. Only use a destination after
the final scan has passed. Leave damaged sources untouched. In an
isolated trial, July 2005 was absent, February 2008 lacked a marker
and December 2024 contained incorrect bytes. All 2,184 hours in
these months were recovered exactly. All 240 monthly digests passed
and the historical requests for 24 July 2005, 28 February through
1 March 2008 and 31 December 2024 matched the original calendar.

For hourly GP recovery at 27e992e retain the original cycle directory.
Set RESTART_JOB to its numeric ID in a fresh cycle.sbatch submission
with the original source revisions, interval and station/model digests.
Only reuse a sealed cycle with matching sources. Without one, submit a
fresh cycle. STOP_AFTER_GP is for an isolated interruption test only.
Require a verified posterior and ready marker before submitting the
solver, even when Slurm reports success. A completed solver block can
be rechecked in place with identical produce arguments. The Slurm
wrapper always uses a new directory on resubmission.

For the dated 2020 sensitivity at 36b1356 run
`python3 -m hybrid_wind.network_replay ROOT NETWORK MODEL pilot`
then repeat with all. NETWORK holds archive-mask.npz and context-2020.npz.
At ad3fe5b run `python3 -m hybrid_wind.network_error ROOT/sek2020 comparison.npz`.
For the 2010 transition use cycle_check at b59d2fe with the archived
week.npz as the fourth argument. At 499c999 run archive_edges with the
recovered opening, monthly opening and monthly closing cycle directories,
the two respective calendar packages and the last block directory.

### Dated verification and input audits

Use coordinator e54a281 with HICAR 0294a983 and the local corrected
SwissMetNet series. The [coverage analysis](qualification.md#historical-verification-coverage-and-changes-of-installation)
requires the private calendar from 0494f83, network mask ba07284,
opening measurements 9d1a037, grid 97fcc84, annual quality plans,
8893511 point references and d958877 network predictions. Keep
the snapshot on PYTHONPATH and H set to the absolute tmp/hybrid
directory. Use fresh private working directories.

```bash
set -e
umask 077
for spec in archive_holdouts:holdout-panel-a04ade0 holdout_composition:composition-faa6d83 archive_masts:input-masts-e54a281; do
    base="$H/${spec#*:}"
    mkdir "$base" "$base/pilot" "$base/archive"
    for mode in pilot archive; do
        (cd "$base/$mode" && python3 -m "hybrid_wind.${spec%%:*}" "$H" "$mode")
    done
done
```

In panel.npz, episode indexes the installation arrays including
station, e, n, row and col. Always mask negative episode values
before indexing. Row and column refer to increasing LV95 northing
and easting at 250 m. Quality 0 denotes a positive speed, 1 no
qualifying installation, 2 a missing report, 3 a reported zero
and 4 an out-of-range value. Use quality 0 to match the earlier
verification convention. Retain 3 for the calm sensitivity check.
Never pass these holdout speeds into the conditioning network.
The composition experiment writes scores.csv and effects.csv.
The separate input audit reports station changes in sites.csv
and coverage by year in annual.csv.

### Two-day national verification

Run the pp-short steps on the pushed snapshots with the matching HICAR
pin. At 1c33e10 run `python -m hybrid_wind.daily resume INTERRUPTED RETRY ORIGINAL`
on the opening two-hour cycles, then
`python -m hybrid_wind.daily cycles DAY1 DAY2 REFERENCE` with two
independent daily cycles and the overlapping 22–02 UTC reference cycle.
These arguments are cycle directories. Use archive_checks at b59d2fe
with WRI_projections.txt and the closed work directories to check regime
coverage and logical file sizes excluding symlinks.

For the opening observations at 704b7a9 use directions.sbatch with
SAMPLE_SITES exported in the environment as BRL,BUF,GRE,SCM and pass
the variable by name to Slurm. Use SAMPLE_END=2005-01-01T02 and
SAMPLE_HOURS=2 first, then 2005-01-03T00 and 48. Transfer each private
CSV with samples.sha256 to its own folder. At 9d1a037 run
`python3 -m hybrid_wind.opening prepare ROOT SHORT FULL`.
Stage only the verified coords.npz for sampling.

On a pp-short compute node at 76992c5 in a fresh private output directory run

```sh
python -m hybrid_wind.daily_product COORDS "$SCRATCH/icon_hicar" \
    --cycles 6033440 6033441 --blocks 6033457 6033458 --refs 6033420 6033421
```

Omit both --blocks and --refs for the GP and REA-L control only.
Transfer samples.npz after publication and verify the printed SHA-256.
Run `python3 -m hybrid_wind.opening score observed.npz samples.npz` locally.
At 41cc9f1 run `python3 -m hybrid_wind.vector_control opening observed.npz samples.npz`
and `python3 -m hybrid_wind.vector_control development SHEAR`, where
SHEAR holds the paired vectors and site tables for job 6033270.

### Dense-network development days

These instructions reproduce the 11 February and 15 July 2020 checks.
Use private empty output folders, pushed snapshots, the project module
initialization and a live pp-short authorization check before each job.
The January, February and July development windows are excluded from
the empirical interval fit. Keep the two independent years closed.

1. At 27e992e, run the historical cycle and Swiss solver steps above for
   each day (24 intervals from 00 UTC) using its calendar month and the
   same frozen model. Use the matching cycle ID as HISTORY_JOB.
2. At 704b7a9, retrieve 24 hours of ten-minute observations with
   directions.sbatch. Use the 19 SMN IDs in annual-target.npz as
   SAMPLE_SITES and the closing midnight as SAMPLE_END. Transfer the CSV
   and samples.sha256. Retain only complete, quality-checked sextets
   for vectors. Score corrected hourly observations separately.
3. At 9d0a4e2 use dense.sbatch with BEGIN and TEST_SITES (comma-separated
   Swiss target IDs in annual-target order). Export these variables by
   name. Leave CYCLE_JOB and BLOCK_JOB unset for HICAR. Set CYCLE_JOB
   for GP and REA-L. Set both to include the verified hybrid product.
   Transfer each sample.npz with the ready marker and sample.sha256.
   With local private data under ROOT, run at d555fe5
   `python3 -m hybrid_wind.dense_score ROOT OBS_FOLDER HC_FOLDER WIND_FOLDER`.
   The output contains private station pairs and summary CSVs.
4. At d1b7f5d run `python3 -m hybrid_wind.calibration_sites ROOT` in CAL.
   Stage only locations.npz with the digest and marker convention.
   At c136d60 use intervals.sbatch with LOCATIONS_SHA and CYCLE_JOB
   to reproduce the GP uncertainty. Repeat with BLOCK_JOB to sample
   the matching hybrid. Transfer and verify as in step 3.
5. At 6f49a34 use `python3 -m hybrid_wind.crossday CAL FEB_GP JUL_GP`
   for the GP control. Append FEB_WIND JUL_WIND FEB_SCORE JUL_SCORE
   in a separate output folder for the hybrid check. The first four
   sample folders come from step 4, and the score folders from step 3.
   At 77d58d9 run `python3 -m hybrid_wind.weather_intervals pilot ROOT CAL`
   then repeat with year. In that folder run
   `python3 -m hybrid_wind.weather_intervals verify CAL FEB_GP JUL_GP FEB_WIND JUL_WIND`.
   The empirical multipliers are experimental.

### Pilot storage and reconciliation

At baf4821 use publish.sbatch with the completed BLOCK_JOB and CYCLE_JOB
from 27e992e. It checks the historical binding, copies the closed product
to private project storage, reads it back and repeats the transfer check.
The receipt preserves identification of the GP inputs. A conflict fails
closed. Use another directory for a changed product.

At fe5b925 run the following command on a CPU node. ARCHIVE is the root
of the YYYY/MM layout, PLAN is days.jsonl with the adjacent .ready marker,
and the remaining arguments are full hashes of the frozen model, solver
coordinator and HICAR pin. This command only inspects files.

```sh
python -m hybrid_wind.reconcile ARCHIVE PLAN FROZEN_SHA COORDINATOR_COMMIT HICAR_COMMIT
```

The audit distinguishes time coverage from full days whose calendar
package, source versions, model and grid are compatible. Partial days and
the earlier two-day station package remain useful pilot evidence. Keep
them out of the daily production destination. Never fill a partial day
by writing an overlapping block.

At be8b520 use `python3 -m hybrid_wind.vector_effect FEB_SCORE JUL_SCORE`
to separate magnitude and orientation effects. Repeating crossday at
45314f3 adds the simultaneous residual calculation. Run
`python3 -m hybrid_wind.calibration_coverage ROOT CAL` at d459bec
to check historical availability of the calibration network using
finite flags without accessing reserved verification outcomes.

### Boundary conditions, vertical wind and sparse uncertainty

Use boundary.sbatch with a published direct historical BLOCK_JOB, its
zero-based INDEX, AREA and MODE. Follow the same commit, live pp-short
check and input requirements as for the direct block. It reads the
retained endpoints, target, static grid, weights and original output.
Start with CHA (AREA=cha, 6033411, index 0, four CPUs, 32 GB) before
using the Swiss domain (AREA=swiss, exclusive, --mem=0, eight task
CPUs). The February and July controls are 6033543 index 1 and 6033544
index 13. The production driver retains its default settings. Use a
fresh job directory per run.

- MODE=boundary varies one pressure boundary, level count or face
  metric at a time. The length_scale field is separate from the
  metric station data starting at f9a5b4d.
- MODE=vertical at 061eeb8 compares the unadjusted vertical input
  with the existing terrain blend. At a05f968 it also distributes
  the terrain increment along the local level normal. W summaries
  use the column maximum absolute value over both endpoints. Columns
  give Swiss p95, p99, p99.9 and maximum, counts above 20, 40 and
  60 m/s, then maximum over the full rectangle. Speed summaries give
  Swiss p95, p99, p99.9 and maximum of the hourly scalar fields.
- Check sample.sha256, sample.npz.ready and sources. Run
  `python3 -m hybrid_wind.sensitivity_score boundary JOB_DIR DAY_SCORE`
  against the corresponding dense_score paired.npz folder. This
  compares sample values to the original station extract and requires
  the same national NetCDF hash.

At f9a5b4d run `python3 -m hybrid_wind.early_locations OPENING` in a
new folder for the opening coordinates. Use the resulting locations.npz
for cycles 6033440 and 6033441. For 6033494 and 6033541 use the previous
89-site locations.npz. Run intervals.sbatch without BLOCK_JOB as for
cell_intervals above. The GP now returns leave-one-out multipliers and
report counts. The calibration experiment assumes at least ten valid
reports each hour. Use the results as follows.

```sh
python3 -m hybrid_wind.sensitivity_score early EARLY_LOC OPENING JAN1_GP JAN2_GP
python3 -m hybrid_wind.sensitivity_score dense CAL FEB_SCORE FEB_GP_LOO FEB_GP
python3 -m hybrid_wind.sensitivity_score dense CAL JUL_SCORE JUL_GP_LOO JUL_GP
```

### Independent verification design

At 747e56d run `python3 -m hybrid_wind.verification_plan ROOT 2020`
as a control before repeating for 2019 and 2023, in a fresh output
folder. This reads the reserved flags, installation metadata, January
station identifiers and geometry, and the entire dated availability
mask. It uses no withheld wind values. Keep plan files private.
The temporal mask and valid installation window are separate from
the optional 10 km conditioning buffer. Annual completeness uses the
month in which each one-hour interval starts. The 90% threshold is a
development choice. Report both full-year and every-month sensitivity
alongside paired results across all reporting sites.

### Full-day terrain sensitivity

Use terrain_day.sbatch at 8832924 on a live-checked pp-short partition
with the same exported commit and root variables as boundary.sbatch.
Use these BLOCK_JOB and REFERENCE_JOB combinations in order.

| AREA | Published block | Single-hour reference | Resources |
|---|---:|---:|---|
| cha | 6033411 | 6033597 | 4 CPUs, 32 GB |
| swiss | 6033543 | 6033599 | Exclusive, --mem=0, --cpus-per-task=48 |
| swiss | 6033544 | 6033600 | Exclusive, --mem=0, --cpus-per-task=48 |

Each worker reuses successive endpoint pairs. The Swiss jobs divide
the day into six four-hour chunks. The original field must reproduce
the published 10 m speed and both components within 0.00002 m/s at
every cell and hour. The overlapping single-hour control also checks
both candidate station arrays, vertical extremes and the spatial
change summary. The sample is diagnostic and cannot replace the
three-field daily NetCDF product.

Use a private folder with the original sample.npz, marker, digest
and sources. At 1141d52 run the following command for each Swiss day,
with DAY_SCORE the existing dense_score output and REFERENCE the
corresponding single-hour boundary job folder.

```sh
python3 -m hybrid_wind.terrain_score TERRAIN_DAY DAY_SCORE REFERENCE
```

### Frozen independent comparison

The [evaluation specification](qualification.md#independent-evaluation-freeze)
at e3722b8 fixes the 27e992e model and the 747e56d station plan.
The score reader is a separate revision. Never use reserved outcomes
to select settings. Use private input and output folders. Every
Balfrin job uses a pushed snapshot, explicit source IDs, REPO_ROOT
and a live pp-short authorization check.

1. Use the cycle and block instructions above with the January 2019
   monthly station package and the frozen GP. Use BEGIN=2019-01-01T00,
   INTERVALS=2 for the initial pilot, AREA=swiss and STATIC_JOB=6033247.
   Check the pilot before launching a complete day with INTERVALS=24.
2. At 4130d74 run holdout.sbatch with BEGIN, INTERVALS, CYCLE_JOB,
   BLOCK_JOB and TEST_SITES in station-plan order. Use the same
   ten-minute directions.sbatch request as for 2020, selecting the
   19 SwissMetNet IDs from the plan as SAMPLE_SITES and setting
   SAMPLE_END to the final ending UTC hour and SAMPLE_HOURS to the
   interval count. Export comma-separated lists by variable name.
   Verify the checksums and markers after the jobs finish. The
   initial holdout job accepts two development days and the two
   specified opening windows. At 4e72e2b the reader also accepts
   any complete 2019 UTC day. Inputs must come from 27e992e.
3. In a new scoring folder run the first command for the February
   development day and require agreement with the previous station
   extract. Use the second for the independent pilot. PLAN files
   come from verification_plan. OBS folders contain the ten-minute
   CSV and samples.sha256. SAMPLE folders contain sample.npz,
   sample.npz.ready, sample.sha256 and sources.

```sh
python3 -m hybrid_wind.holdout_score ROOT PLAN2020 FEB_SAMPLE FEB_OBS FEB_SCORE
python3 -m hybrid_wind.holdout_score ROOT PLAN2019 SHORT_SAMPLE SHORT_OBS
```

4. Use prefix_check.sbatch at 30a496f with SHORT_CYCLE, FULL_CYCLE,
   SHORT_BLOCK and FULL_BLOCK. Require terminal success and the
   complete overlapping field checks. Compare the two-hour paired
   sample with the first two rows of the full day. Count these hours
   once. Keep both jobs out of the production archive until the
   calendar and publication checks pass.

### Overlap and HICAR checks

At 72b7989 use the following commands in separate empty folders. The
first checks all target rows against the two-hour pilot. For the second,
run dense.sbatch without a cycle or block, using the target IDs from
the plan in TEST_SITES. It samples two 12-hour segments of 200 m HICAR.
Validate against the previous 11 February 2020 sample by adding
`--control FEB_SCORE` for that case only. For 31 December 2019 use
the December station package, the same 27e992e solver, holdout.sbatch
at 72b7989 and the January 2020 HICAR spin-up segments. Keep the
spin-up flag when reporting results.

```sh
python3 -m hybrid_wind.independent_check ROOT PLAN SAMPLE OBS --prefix SHORT_SCORE
python3 -m hybrid_wind.independent_check ROOT PLAN SAMPLE OBS --hicar DENSE
```

At ba25313, `python3 -m hybrid_wind.annual ROOT PLAN2019 FILES.csv`
requires all 365 verified days. The two CSV columns are sample and
vectors with paths to private holdout and ten-minute observation
folders in UTC order. The command checks the frozen split, sources,
reporting masks and times. It writes equal-site scores, matched site
means, two coverage sensitivities and paired uncertainty for the
hybrid minus gridded blend. The annual command schedules no jobs.

### Station controls and seasonal comparisons

Keep the point controls separate from the terrain-resolved runs.
At db4cad5 use `python3 -m hybrid_wind.point_year prepare ROOT/hybrid`
in a new private folder, with ROOT the local data root used for
the annual reader. This produces INPUTS (inputs.npz) and a marker.
Stage the checked file under hybrid-db4cad5 on Balfrin with its
SHA-256 as the stem and mark it ready after readback. At c176bce
use point_year.sbatch with INPUT_SHA and SAMPLE_MODE=pilot. Return
the marked sample, checksum and sources as PILOT. Use the same
station plan and packages as the national pilot.

In a new private folder at a7e3f15 run the following commands with
the coordinator snapshot on PYTHONPATH. FIVE.csv has the same columns
as the annual manifest. Use the first day of each quarter in 2019
and then 31 December. This fifth day checks the point replay only.
Require agreement on all 120 hours before running the station year.

```sh
python3 -m hybrid_wind.reference_scores quarter ROOT INPUTS PILOT FIVE.csv
python3 -m hybrid_wind.vector_effect quarter.npz
```

Repeat point_year.sbatch with SAMPLE_MODE=year. In a separate
private folder run the following command with YEAR the folder
holding that sample and its checksums.

```sh
python3 -m hybrid_wind.reference_scores year ROOT INPUTS YEAR PILOT
```

Check the time and site masks, number of differing simultaneous
observations and the overlap with PILOT. The replay, observed-only
covariance, dated network and 10 km exclusion all use the same
point predictors. The changes table gives paired block intervals.
The sampling table measures how the choice of days changes the
point blend comparison within this year. It does not estimate
the annual performance of the projected fields.

### Parallel execution checks

At e777d37 replay a retained serial block with parallel_day.sbatch,
using BLOCK_JOB and AREA=cha (two hours) or AREA=swiss (24 hours).
Use two workers on four CPUs for CHA or six workers on one exclusive
CPU node with 48 requested CPUs and all memory for Switzerland.
The check includes restart, input signatures, grid and every output
variable. It excludes the cost of retrieving the original inputs.

At a795396 block.sbatch defaults to one worker. For the parallel
national engineering check set WIND_WORKERS=6, HISTORY_JOB to the
original cycle, and SERIAL_REFERENCE_JOB to the original solver job.
Request the same exclusive resources as for the six-worker replay.
Each worker reads its contiguous endpoints. One parent writes, validates
and marks the NetCDF. Retain the worker count in the signature. Keep
these tests separate from the frozen 27e992e verification and archive.

### Check the REA-L catalogue before retrieving fields

At e764794 run catalogue.sbatch on pp-short with BEGIN at midnight
UTC, DAYS from 1 to 31 and both source hashes as above. For the
one-day control only, set BEGIN=2020-02-11T00, DAYS=1, CONTROL=1.
It compares listed bytes by field family with the 61 retained GRIB
files from jobs 6033494 and 6033543. Use CONTROL=0 otherwise.

The search uses the project REA-L view and production parameter IDs.
It includes the adjacent ten-minute averages, hourly predictors,
full U/V and interface W, and geometry. Within each window each
family requests its dates, levels and steps once. Some model levels
are needed by two families and adjacent windows overlap. Aggregate
record and byte sums measure listed requests, not unique fields.
No values are downloaded by the listing. The producer must still
retrieve, decode and validate the actual records.

Check terminal job status and the SHA-256 in catalogue.json.ready
against catalogue.json. A missing-record report lists parameter,
level and minutes from its cycle for each missing key. It is written
before the job fails. A complete scan requires zero missing keys
and the requested run of continuous dates.

For a full year, use one private report directory per calendar month
and run `python3 -m hybrid_wind.catalogue_check YEAR JAN FEB ... DEC`.
Each folder holds sources, catalogue.json and catalogue.json.ready.
The check requires the correct month lengths, consistent source pins,
the exact count for each family on each date and matching checksums.
The distinct count removes wind levels requested by both branches
and the shared records at each of the eleven joins. Byte totals still
include repeated requests.

### Monthly inventory arrays

At 5dd2f10 submit catalogue.sbatch with one task per zero-based
calendar month. January 2005 is 0 and December 2024 is 239.
Keep BEGIN and DAYS unset. Before deploying, generate runtime.sha256
with relative paths for every file of the pushed snapshot of
hybrid_wind, preprocessing, analysis/wind2020 and the partition
checker. Pass its SHA-256 in RUNTIME_SHA. Each CPU task verifies
the manifest and contents, derives its actual calendar length
and writes to catalogue-ARRAYJOB_TASK. Check terminal status and
each report. Use separate attempts for any failed dates.

Keep the twelve previously qualified 2019 inventories at e764794.
The array wrapper changed after that year. The request code and
data specification stayed identical. At bc23ca2 run
`python3 -m hybrid_wind.catalogue_check archive MONTH_DIR ...`
with all 240 directories in date order. The archive check also
subtracts the 19 shared year boundaries and accounts for the
unavailable lag before 2005. It requires all 175,320 target hours.

### Checking vertical input support

The default direct reader checks every required donor. For an
out-of-range vertical wind, first inspect the original GRIB levels
and their heights using the matching HHL and donor set. For a
potentially irrelevant upper-level excursion, run a short test before
repeating the day. At 4677fc2 set SCOPED_FROZEN=1 in block.sbatch
with the 27e992e GP and the standard single-worker Swiss resources.
This isolates the input preparation revision from the frozen solver.
Give the preparation revision and its REPO_ROOT to the batch wrapper.
It uses the original solver checkout for binding, remapping, solving,
restart and audit. No HICAR forcing reader settings change.

The special reader stages any affected endpoints without ready
markers. vertical_support.py requires the level below every flagged
level to be above the full target geometry everywhere. Its additional
numerical check repeats interpolation with the flagged samples zeroed
in a test copy. Every target value must agree exactly. The accepted
endpoint retains all original values. Nonfinite or missing values,
violations on the interpolation stencil and failed output checks
remain fatal. Save preparation.json and its marker with any such
block. At 34d20d2 pass the full preparation hash as PREPARATION_COMMIT
to publish.sbatch to require the receipt and bind it to the product.
At d4cd13d append each required preparation.json SHA-256 to the
reconcile command. It checks the preserved receipt against both
the expected digest and the actual forcing hashes in the NetCDF.

### Monthly direction controls for 2019

Use the 62ca265 snapshot of vector_month.sbatch with the frozen
2019 plan. Export SAMPLE_SITES as the comma-separated SwissMetNet
IDs in plan order, inherited through the environment. Run month
1 first. Check sample.sha256, sample.npz.ready and sources before
continuing with months 2–12. If the observation CSV already closed
in a failed task, OBS_JOB selects its array ID. The restart checks
the sites, month and ready marker, then records the CSV checksum.
Keep raw reports private.

Run the following at d626002 or later in an empty private folder
with the annual point replay folder as YEAR. Supply twelve monthly
folders and the five original daily observation folders in order.
Use the first day of each quarter and then 31 December. At e60eec8
the second command accepts the resulting annual station archive and
the independent four-day and December comparisons.

```sh
python3 -m hybrid_wind.vector_reference PLAN2019 YEAR \
    JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC \
    JAN1_OBS APR1_OBS JUL1_OBS OCT1_OBS DEC31_OBS
python3 -m hybrid_wind.vector_factors vector_year.npz QUARTER.npz DEC31_PAIRED.npz
```

The annual reader also accepts 365 distinct sample folders with
the same monthly vectors folder repeated by UTC interval **start**
month. The last hour belongs to the preceding day. Use the monthly
path for the reviewed ten vector exclusions in 2019. The checks
fail if the set of mismatches changes. Scalar verification still
uses the original corrected observations.

### Consecutive verification pilots

Use window_plan at 297e0a6 or later, with the current pushed
coordinator on main. Its build checks the HICAR pin, packages
the driver and hashes code in all four snapshots. The other three
snapshots are 27e992e for predictors and the solver, 4e72e2b for
station extraction and 34d20d2 for private NetCDF publication.
Deploy the driver directory under `$SCRATCH/icon_hicar/hybrid-REV`
alongside the other snapshots. REV is the seven-character coordinator
prefix. The chosen neighbouring day must have a verified grid and
predictor receipt, except beyond the two archive ends. Stage monthly
station files by checksum as for the original cycle. Use separate empty paths for each build.

```sh
python3 -m hybrid_wind.window_plan build DRIVER
python3 -m hybrid_wind.window_plan emit ROOT/hybrid DRIVER YYYY-MM-DD 1 run > pilot.sh
bash -n pilot.sh
```

Inspect pilot.sh before submission via `ssh balfrin 'bash -s' < pilot.sh`.
The script checks pp-short live before each submission and prints the
job IDs. The default mode tests one to seven consecutive 2019
days after the opening control. Each day waits for the preceding
finish. Check Slurm terminal status and the stage logs. After any
failure, inspect completed work and resume one day at a time. Replace
`run` in the command above with the appropriate mode and job IDs.

| Mode and arguments | Work |
|---|---|
| weather | Prepare one day and check posterior and neighbouring inputs, then stop |
| preflight CYCLE | Verify weather, posterior, station counts and adjacent predictor overlaps |
| solve CYCLE | Resume from a closed cycle, solve and finish |
| check CYCLE BLOCK | Also verify grid, target and shared midnight winds, without copying |
| finish CYCLE BLOCK | Extract stations, publish and verify both private products |
| retain CYCLE BLOCK HOLDOUT | Reuse a closed station sample, retry publication and retention |

With cd2d15c or later, `--anchor next` starts with the last day in
the requested interval and processes earlier days in reverse order.
It requires the following day's product. The default requires the
preceding day. Whenever both neighbours exist, both are checked for
shifted predictor agreement, common wind input, grid, source and a
nonzero speed change. For example, use `2019-03-31 1 weather --anchor next`
against a closed 1 April. Then reuse the cycle with
`2019-03-31 1 solve CYCLE --anchor next`. The optional `--shared`
requests eight CPUs, 24 GiB and 50 minutes for the serial solver.
It leaves the original numerical code and eight remapping threads in
place. Account for elapsed time and actual Slurm allocations separately.

With 297e0a6 or later, add `--historical` to **every stage** of a
calendar pilot. This mode uses the dated 121-site network for any
one to seven whole UTC days within 2005–2024. It reads the private
calendar directly, skips 2019 station extraction and writes exclusively
under `hybrid_wind/calendar_pilot_27e992e` in the durable root.
Use the 2019 verification mode for the reserved comparison. Omit
`--anchor next` at archive start and include it at the end when
working backwards. Only the interval ending 1 January 2005 at 01 UTC
may use a substitute lag. Require the flag there and nowhere else.
For the opening trial, issue `2005-01-01 1 weather --historical`.
Verify the sealed posterior and reporting counts before resuming
with `2005-01-01 1 solve CYCLE --historical`. Inspect both the daily
receipt and the predictor hashes. Repeat the archive reconciliation
against days.jsonl. Never add the earlier, incompatible pilots to
this destination.

At c077c22 or later run this additional check on a closed historical
pilot between publications. Use the solver environment on pp-short.

```sh
python -m hybrid_wind.restart_check DURABLE_HYBRID_ROOT DAYS.jsonl
```

The reader checks the pinned calendar and runs the full grid audit
once. It expects exactly five files per accepted day plus optional
locks. It verifies both predictor receipts at every adjacent pair
and reports the earliest missing start without submitting work.
If a transfer or partial publication remains, inspect the original
jobs and recover with the original inputs. The window generator
checks all five destination paths before issuing fresh weather or
solve commands. The finish mode can reuse an identical closed grid.

For an existing verified grid without a predictor receipt, use
`python3 -m hybrid_wind.edges ARCHIVE CYCLE_DIR YYYY-MM-DDT00`
on a validated CPU allocation with the original closed cycle.
ARCHIVE is the private pilot_27e992e root. The two hashes include
the station order, UTC boundary and both overlapping hourly fields.
They let the next day check its inputs without reading the previous
scratch file. Fail on absent or conflicting receipts. A receipt
does not replace the daily NetCDF and its integrity checks.

To retain an existing station extract on the same allocation, run
`python3 -m hybrid_wind.retain_holdout DURABLE_HYBRID_ROOT HOLDOUT_DIR`.
This verifies all 3,456 station values against the NetCDF and writes
a checked copy in holdout_27e992e by year, month and UTC start.
Keep the previous scratch inputs until the receipts, samples and
archive reconciliation have passed. Follow the normal job and
retention audit before any cleanup.

### Recover verification from the durable archive

At dcc546d or later, on a live-checked pp-short CPU allocation
with the solver environment, start in a fresh private folder and run

```sh
python -m hybrid_wind.year_samples inventory DURABLE_HYBRID_ROOT DAYS.jsonl
```

Run this check on a closed set between publications. It reads every
2019 daily grid, receipt, predictor boundary and retained sample.
An incomplete publication needs investigation. A wholly absent day
is reported as a gap. Copy selection.json and its SHA-256 ready marker
and only the named private sample directories from holdout_27e992e.
Preserve the YYYY/MM/YYYYMMDDT00 paths beneath SAMPLES and the files
sources, sample.npz, sample.sha256 and sample.npz.ready.

Locally use a new private folder, the same pushed code, the frozen
point and vector controls and ROOT set to the absolute tmp directory.
To check a specific pilot, append `--start 2019-01-01 --days 3` to
the first command below. This writes descriptive scores and paired.npz.
Only a complete year generates annual.csv for the second command.

```sh
python3 -m hybrid_wind.year_samples verify ROOT selection.json SAMPLES
python3 -m hybrid_wind.annual ROOT ROOT/hybrid/quality-reserved-747e56d/plan-2019.npz annual.csv
```

To verify the seasonal pilot at 4169271 or later, use separate
folders for each of the following selections. Use first as a
control before examining second or both. The first and combined
checks require the original quarter-a7e3f15/quarter.npz. They
check all model values and measured speeds exactly and use the
annual reader's 1e−12 m/s tolerance for rotated observations.

```sh
python3 -m hybrid_wind.year_samples quarter ROOT selection.json SAMPLES first
python3 -m hybrid_wind.year_samples quarter ROOT selection.json SAMPLES second
python3 -m hybrid_wind.year_samples quarter ROOT selection.json SAMPLES both
```

At f6a1824 or later the following commands also work. For three,
retain the verified eight-day paired.npz under ROOT/hybrid in
quarter-6034739-both-be98844. It checks every overlapping field
before scoring. The available command includes every verified
day once. Keep its descriptive scores separate from annual results.

```sh
python3 -m hybrid_wind.year_samples quarter ROOT selection.json SAMPLES third
python3 -m hybrid_wind.year_samples quarter ROOT selection.json SAMPLES three
python3 -m hybrid_wind.year_samples available ROOT selection.json SAMPLES
```

### Ten-minute turning control on development days

At a3380bc use the retained 2020 cycles and daily extracts on
Balfrin. From a new private folder on pp-short, use the REA-L
FDB view with the source snapshot on PYTHONPATH. DAY is 20200211
or 20200715. The command reads the existing average GRIB messages.
Transfer the verified sample with sources, ready marker and digest.
Use the paired 2020 score file for the same day.

```sh
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -m hybrid_wind.turning extract "$SCRATCH/icon_hicar" DAY
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256 && mv sample.partial.sha256 sample.sha256
python3 -m hybrid_wind.turning score SAMPLE_DIR PAIRED.npz
```

### Experimental speed uncertainty and station bias

For a national width check, deploy 787ce63 with HICAR 0294a983 as
for the historical cycle. Use the two source IDs and REPO_ROOT with
`hybrid_wind/spread.sbatch` on live-checked pp-short. Set DAY to a
supported control date, FIRST to a zero-based hour and COUNT to the
number of consecutive intervals within the day. Start with 2020-02-11,
1, 1, then 0, 24. Other single-hour controls are 2005-01-01, 0, 1 and
2020-07-15, 13, 1. Check the log, sources, sample digest and ready
marker in `$SCRATCH/icon_hicar/hybrid/spread-JOB`. The private
spread.nc is valid only with the indicated product SHA. Mask unsupported
cells. For scalar speed v and half-width w use [max(0, v − w), v + w].
Do not apply this range to direction or vector components.

For the local checks, ROOT is the absolute private tmp directory with
the retained references above. Use a new private working directory for
each block, with the stated source on PYTHONPATH. Both network commands
share one directory. Retain its year.npz under
`ROOT/hybrid/network-width-1fbb78a` for the later checks. For the grid
test copy the sources, sample.npz and ready marker of cycles 6033440,
6033441, 6033494 and 6033541 to `ROOT/hybrid/inputs-spread/cycle-JOB`.
The reader checks their hashes against the four archived inputs.

```sh
# 1fbb78a
python3 -m hybrid_wind.network_spread "$ROOT" pilot
python3 -m hybrid_wind.network_spread "$ROOT" year
# 1e01c99
python3 -m hybrid_wind.grid_spread "$ROOT/hybrid"
# 0e2a8e3, one folder per year
python3 -m hybrid_wind.exceedance "$ROOT/hybrid" 2020
python3 -m hybrid_wind.exceedance "$ROOT/hybrid" 2019
# 646154e
python3 -m hybrid_wind.persistence "$ROOT/hybrid"
```

In exceedance outputs, days refers to national grid samples and year
to point controls. In bias.csv, positive means overprediction. Group
0 is intermediate, 1 high and 2 valley using the 2 km topographic
position index. The complete flag applies the monthly threshold to
the intersection of the two years. Never use the target station's
residuals from this check as predictors for held-out verification.

### Is the wind maximum displaced relative to the mast?

Use the validated private archive as input on a CPU allocation. At
e42027a use one private working directory per extraction. Export the
pushed snapshot on PYTHONPATH. Supply distinct UTC day starts in
chronological order. The output has 25 cells per site and three fields
per cell (speed, eastward and northward wind). It requires the intact
retained 1 January 2019 coordinates and closed products.

```sh
python -m hybrid_wind.neighbourhood DURABLE_HYBRID_ROOT 2020-02-11 2020-07-15
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256 && mv sample.partial.sha256 sample.sha256
```

Test the two development days first. Then use 1–4 January and
1 April, 1 July and 1 October 2019. Transfer the sealed sample and
sources privately. At 094543d or later, use one local output folder
per comparison. GRID points to withhold-97fcc84/grid.npz. PAIRED is
the exact daily, consecutive or quarterly paired reference.

```sh
python3 -m hybrid_wind.neighbourhood_score GRID SAMPLE_FOLDER PAIRED
```

The reader verifies the cell coordinates, time and all three original
nearest-cell series. In bounds.csv, unresolved counts observed speeds
above 8 m/s when no cell exceeds 8. Too_weak counts the strong winds
that exceed every cell's speed. The two mean columns compare the
observed mean with the range of individual cell means over matched
hours. These are model ranges, without probabilistic interpretation.

### Where does the wind speed change?

Use 4801bff with the original 27e992e scratch blocks and the same
private archive. On pp-short use eight shared CPUs, 24 GiB, one BLAS
thread, eight remap threads and one private folder per invocation.
The trial compares the sparse station columns with a full national
remap at both endpoints of the hour ending 02 UTC. Use the same
sealing and transfer checks as for the neighbourhood extraction.

```sh
python -m hybrid_wind.stages "$SCRATCH/icon_hicar" "$DURABLE_HYBRID_ROOT" trial 6033543
# In a fresh folder, after checking the trial
python -m hybrid_wind.stages "$SCRATCH/icon_hicar" "$DURABLE_HYBRID_ROOT" days 6033543 6033544
# In another folder after validating both development days
python -m hybrid_wind.stages "$SCRATCH/icon_hicar" "$DURABLE_HYBRID_ROOT" days 6033681 6034069 6034086 6034203 6033789 6033879 6033791
```

For each paired reference run locally in a new folder.

```sh
python3 -m hybrid_wind.stage_score SAMPLE_FOLDER PAIRED
```

The reader checks the GP targets and all three final fields exactly.
The first two stages reconstruct the remapped and adjusted winds
before mass balancing. The last reads the published result. In
steps.csv hit and false alarm transitions refer to the previous row
in the same group. Strong-wind means use observed speeds above 8 m/s.

For the pre-projection sensitivity screen at 3c5447f, from a fresh
local folder run `python3 -m hybrid_wind.relaxation ROOT/hybrid`.
The reader requires development trace 6034400 and the original
paired references in febdaily-fe5b925 and juldaily-be8b520.
It writes sensitivity.csv. None of the alternatives is projected.

For the eight-day trace use 4801bff with
`days 6033681 6034069 6033789 6034417 6033879 6034420 6033791 6034423`.
Check the eight product hashes against selection.json, then run
stage_score for each of the first, second and combined paired.npz
files in separate directories. For the local residual test use
3752e5e and the existing 2020 development trace only. Run
`python3 -m hybrid_wind.residual_screen ROOT/hybrid pilot`, verify
the direct station deletions, then repeat in the same directory
with `days`. The experiment screens adjustments before projection.

### Reproduce the 2023 station controls

At 1cd662c use the same procedure as for point_year in 2019.
In a fresh private directory build the dated inputs with
`python3 -m hybrid_wind.point_year prepare ROOT/hybrid 2023`.
Keep the input location in replica-input-1cd662c under ROOT/hybrid.
The local plan deliberately retains a full calendar. The reader
checks its time mask, selects before fetching station predictors
and excludes the last two ending hours. The job chooses the year
from the ordered timestamps and checks the frozen plan digest.
Use the first day of each quarter and 31 December as the pilot.
The last day contributes 22 hours. Verify the sealed 118 hours
and reporting counts before the 8,758-hour run.

At 07183f0 or later run the checks in an empty private folder.
YEAR and PILOT are the folders for 6034530 and 6034528. The second
command also requires the frozen 2019 controls under ROOT/hybrid.

```sh
python3 -m hybrid_wind.reference_scores replica ROOT INPUTS YEAR PILOT
python3 -m hybrid_wind.paired_years ROOT/hybrid YEAR
```

station_means.csv uses the 2023 mask alone. matched_means.csv
uses the intersection of reporting hours from 2019 and 2023.
For the bootstrap, restore the two absent rows with NaN in both
predictions and observations, preserving UTC day boundaries.
The comparison excludes gridded forecasts.

### HICAR initialization

At 336a3db use dense.sbatch as for the 31 December 2019 control.
Use BEGIN=2019-12-30T00 for the earlier day. The cold start at
midnight has no preceding hourly wind. Require a masked initial
record for all three variables and exactly twelve following means.
An ordinary segment contains twelve records. Validate the 31
December replay against 6033688 first. Score each day separately
using independent_check with the appropriate dated holdout sample,
the December observation package and the corresponding dense folder.

### Independent January 2023 national replay

For the 2023 vector reference use vector_month.sbatch at 3762101.
Set EVALUATION_YEAR=2023 and SAMPLE_SITES to the 19 SwissMetNet
IDs in the frozen plan in order. Use array task 1 first, compare
with the independent 1 January extract, then use tasks 2-12%2.
Require the year-month source tag and 22 eligible hours on the
last day. At fa20355 or later run in an empty private directory.

```sh
python3 -m hybrid_wind.vector_reference PLAN2023 YEAR JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC JAN1_OBS DEC31_OBS
```

Keep the sealed 6034530 point sample and vector_year.npz in
ROOT/hybrid/point_year-6034530 and
ROOT/hybrid/vectors-replay-2023-fa20355. For the national
pilot use the pinned 27e992e cycle and block with the January 2023
package and BEGIN=2023-01-01T00. Use two hours first. At 43e9a55
submit holdout.sbatch with the matching 48 test sites, cycle,
block and length. The monthly comparison checks the frozen
weather, report counts, MLWind predictions, eligibility and
observations against the two annual controls. The full day also
requires the overlapping two-hour sample. Use separate private
output folders for each command. JAN is the monthly vector extract.

```sh
python3 -m hybrid_wind.holdout_score ROOT PLAN2023 TWO_HOURS JAN
python3 -m hybrid_wind.independent_check ROOT PLAN2023 DAY JAN --prefix TWO_HOUR_SCORES
```

### Sensitivity to changes in station availability

At ca9724a use the existing 2020 weather and reporting data in
ROOT/sek2020 and the private controls in ROOT/hybrid. Set the
BLAS thread count to one. In the same fresh private directory run
`python3 -m hybrid_wind.network_history ROOT pilot` for 24 hours.
Require exact agreement with the earlier sparse and dated controls
before repeating with `year` for 8,760 non-leap hours. Keep the
20 × 365 × 48 daily means, report counts and two CSV tables private.
The only historical input that changes between rows is the reporting
mask. No observed wind value from another year enters this replay.

### Conditional speed correction

Keep this experiment separate from the 27e992e production pilot.
The [point results](qualification.md#conditional-speed-correction)
test a correction learned on dated reporting stations. The
[national trials](qualification.md#conditional-national-trials)
also apply the 24-level terrain adjustment and projection.

Use a private local directory per experiment, an absolute H pointing
to ROOT/hybrid, a single BLAS thread and the named commits on
PYTHONPATH. Keep the original input folders and evaluation plans.
All paths below the working directories are relative to H. Run
each pilot before its annual comparison. The scripts compare the
overlap exactly. Keep predictions and station tables private.

| Code | Working directory | Invocation after python3 -m |
|---|---|---|
| 2dec268 | conditional-2dec268 | `hybrid_wind.conditional "$H/.." pilot` then `year` |
| 692984b | conditional-check-692984b/pilot | `hybrid_wind.conditional_score "$H" pilot` |
| 692984b | conditional-check-692984b/year | `hybrid_wind.conditional_score "$H" year` |
| 97117fd | conditional-transfer-97117fd | `hybrid_wind.conditional_transfer "$H"` |
| 0006394 | contrasts-0006394 | `hybrid_wind.conditional_contrasts "$H"` |
| 391b7a5 | conditional-sparse-391b7a5 | `hybrid_wind.conditional_sparse "$H" pilot` then `year` |

For the separate 10 km exclusion, use point_year.sbatch at bda478b
with POINT_MODE=buffered, the original INPUT_SHA for each year and
SAMPLE_MODE=pilot. Keep the original inputs from db4cad5 and 1cd662c.
Check both pilots against the existing annual controls before running
SAMPLE_MODE=year. Stage each sample with sources, digest and ready
marker as in the point comparison. In conditional-buffer-8230286,
at 8230286, use the following sequence. P19 and P23 are the pilot
folders and Y19 and Y23 are their annual counterparts.

```sh
python3 -m hybrid_wind.conditional_buffer 2019 "$H" "$P19"
python3 -m hybrid_wind.conditional_buffer 2023 "$H" "$P23"
python3 -m hybrid_wind.conditional_buffer pilot "$H"
python3 -m hybrid_wind.conditional_buffer year "$H"
python3 -m hybrid_wind.conditional_buffer 2019 "$H" "$P19" "$Y19"
python3 -m hybrid_wind.conditional_buffer 2023 "$H" "$P23" "$Y23"
```

For the national replay use conditional_grid.sbatch at 12819e2
with HICAR pin 0294a983. The script requires the original weather,
station files and 27e992e blocks listed in conditional_grid.CASES.
Stage tables.npz from the quarterly evaluation and calibration.npz
from the transfer run as SHA256.npz under REPO_ROOT. Verify each
digest against FOLDS or TRANSFER before atomic rename and creation
of its ready marker. Set COORDINATOR_COMMIT and HICAR_COMMIT to the
full hashes, TEST_SITES to the 48 plan IDs in order, comma separated,
and DAY=2020-02-11. Use SAMPLE_MODE=pilot for the interval 01–02 UTC.
After the checks, use SAMPLE_MODE=day on 2020-02-11, 2020-07-15 and
2023-01-01. Validate pp-short before each submission. The product
has conditioning kind conditional_trial. Keep it in its own private
scratch folder.

At 2d9a25b run the following command for each sample in a fresh
local working directory. Supply the last argument only for the
full February replay. The script checks the archived fields and
independently reconstructs all statistical targets at stations.

```sh
python3 -m hybrid_wind.conditional_grid_score "$H" SAMPLE_FOLDER [FEBRUARY_PILOT_FOLDER]
```

grid.csv gives the equal-site speed, pooled vector and pooled event
metrics for each arm. daily.csv compares the projected candidate
against each alternative using equal-site errors and 50 km spatial
resampling within a day. The target and target_blend arms use the
corrected speed and its 75/25 blend with parent speed respectively.
Both retain parent direction.

Use conditional_domain.sbatch at b017d96 for a separate readback
of the national trials. Set TRIAL_JOB to a sealed job listed in
conditional_domain.JOBS and use the matching coordinator hash.
Run the February pilot first. The script verifies the NetCDF
and target identities, coordinates, time axis and original posterior.
The sample stores sums by hour over cells with station_support
equal to one. Divide the column sums by the total number of
cell-hours for each group. Verify the second February hour
against the pilot before interpreting the field comparison.

### Bounded corrections and uncertainty

Use H for the absolute ROOT/hybrid path from the previous procedures,
a separate private output directory for each group and the pinned
sources in [the experiment report](terrain_calibration.md).
Run the 2020 screen with 46df983 and both commands in one folder.
For the 2019 pre-projection comparison use 5c4cefb and a second folder.

```sh
python3 -m hybrid_wind.increment_screen "$H" pilot
python3 -m hybrid_wind.increment_screen "$H" days

python3 -m hybrid_wind.increment_transfer "$H" january
python3 -m hybrid_wind.increment_transfer "$H" quarters
```

Use bounded_replay.sbatch at bc4a77f with HICAR 0294a983 on
live-checked pp-short. Set REPO_ROOT to the snapshot and supply full
COORDINATOR_COMMIT and HICAR_COMMIT. The inputs are the original
blocks and conditional trial folders listed in conditional_grid.CASES
and bounded_replay.REFERENCE. Start with DAY=2020-02-11 and
SAMPLE_MODE=pilot. After checking this hour use SAMPLE_MODE=day for
the three dates in REFERENCE. Copy the sealed samples with sources
and SHA-256 receipts. In a fresh local folder per job run
`python3 -m hybrid_wind.bounded_score "$H" SAMPLE_FOLDER [PILOT_FOLDER]`.
Supply the last argument only on the full storm day.

For the exposure analysis run strong_ranking at dbaf275 and
valley_exposure at 0714140, each as a module with arguments
`"$H" YEAR` for 2020, 2019 and 2023. For calibration use the
existing quarterly score and transfer outputs. Run these commands
in the indicated private folders with the snapshot on PYTHONPATH.

```sh
# 689e7db in $H/extra-689e7db
python3 -m hybrid_wind.additional_reports "$H" pilot
python3 -m hybrid_wind.additional_reports "$H" year
# 958211d in $H/extra-check-958211d
python3 -m hybrid_wind.additional_score "$H"
# 9dd1e2a in a new folder
python3 -m hybrid_wind.additional_score "$H" standard
# 93be8a6 in $H/mast-transfer-93be8a6
python3 -m hybrid_wind.mast_transfer "$H"
# ed05abe in separate new folders, checking the daily pilots first
python3 -m hybrid_wind.projected_intervals "$H"
python3 -m hybrid_wind.projected_intervals "$H" SAMPLES [EARLIER_SAMPLES]
```

The last command verifies a partial 2019 inventory, reassembles
the original scores and writes bands.csv. When given the earlier
folder, it checks strict containment of the old selection with
identical hashes and scores the extra days separately. It reads
the three retained daily controls for every run. Interval
diagnostics do not alter the archived 10 m fields.

### National uncertainty files

Use [the national tests](terrain_calibration.md#national-uncertainty-files)
to distinguish a separate replay from a shared GP pass. Use
ce20bb2 for the replay and 8979f58 for the shared pass. Both use
HICAR pin 0294a983 and a separate private job directory. Neither
overwrites wind fields or changes the verification stream.

1. Prepare the two expanded calibration files from the procedure
   above. Stage extra-check-958211d/tables.npz and
   mast-transfer-93be8a6/tables.npz in the snapshot as SHA256.npz.
   Check their digests against EXPANDED and ANNUAL in envelope.py,
   install by atomic rename, then create the .npz.ready markers.
   The first file supplies the held-out 2020 quarters. The second
   supplies the transfer fit for all other years.
2. For envelope.sbatch set REPO_ROOT and the two full commit IDs
   as for the earlier national trials. Export TEST_SITES in the
   original 48-site plan order. Set DAY to the UTC interval start
   date as YYYY-MM-DD. Use ARCHIVE=calendar_pilot_27e992e for
   the opening 2005 day and ARCHIVE=pilot_27e992e for 1 January
   2019 and 11 February 2020. These jobs require the closed daily
   product, receipt, original sealed cycle, GP inputs and posterior.
3. Live-check pp-short before **each** submission. For separate
   inference use COUNT=1 and FIRST=1 for the storm or FIRST=0
   for the two January cases. After the one-hour checks use
   FIRST=0 COUNT=24. For INFERENCE_MODE=joint use FIRST=0 and
   COUNT=2 on the storm day to exercise a forced stop after two
   complete checkpoints. For the 24-hour restart pass MAP_JOB
   equal to the two-hour job ID. Omit MAP_JOB on fresh days.
   A shared pass writes four maps per checkpoint and leaves the
   speed-only posterior format unchanged. For the three original
   f58bd66 attempts, RECOVER_MAP_JOB instead of MAP_JOB allows
   recovery of hours 1–23 and fresh inference of hour 24. This
   migration checks the original run ID, source pins, day, archive,
   checkpoint hashes, input identity and calibration. This engineering test
   starts from archived predictors and compares with archived
   winds. The [joint workflow](#joint-weather-and-uncertainty-workflow) below
   integrates these steps with fresh inputs.
4. After successful Slurm completion copy sources, sample.npz,
   sample.npz.ready and sample.sha256 from hybrid/envelope-JOB.
   In a fresh local directory at 86e0fe4 run
   `python3 -m hybrid_wind.envelope_score "$H" JOB_FOLDER [CONTROL_FOLDER]`.
   Omit the control for single hours. Supply the one-hour folder
   for the separate day and the two-hour interruption. Supply the
   separately replayed full day for each joint full day.
5. For a verified joint day use the solver environment on a
   live-checked pp-short CPU allocation at 86e0fe4. ROOT below
   means the private durable hybrid_wind directory. JOINT and
   SEPARATE denote the two complete scratch output folders.
   The second command requires only the retained archive.

```sh
python -m hybrid_wind.envelope_archive ROOT ARCHIVE YYYY-MM-DD --retain JOINT SEPARATE
python -m hybrid_wind.envelope_archive ROOT ARCHIVE YYYY-MM-DD
```

Use the ready-marked envelope.nc under
`ROOT/envelope_8979f58/ARCHIVE/YYYY/MM/YYYYMMDDT00/` with the
corresponding product under `ROOT/ARCHIVE/YYYY/MM/`. Read
speed_lower and speed_upper with NetCDF masking and scaling
enabled. Values are absolute limits in m/s. The time coordinate
marks the end of each hourly interval. The masked rim has no
station interval. The limits concern station wind speed only.

### Joint weather and uncertainty workflow

Use the [bounded window procedure](#consecutive-verification-pilots)
at f65469e and add `--joint --shared` to every stage for that day.
Stage the two calibration tables as in the national uncertainty
procedure. Keep the worker, table and manifest pins fixed through
recovery. The weather stage uses the original 27e992e weather
inputs and model files. The driver runs the combined statistical
calculation and records its full commit, manifest digest, UTC day,
HICAR and solver commits, table and fit in inference.json with
a ready marker. The wind receipt retains the solver pin.

1. Use `weather` then `solve CYCLE` for a staged day, or `run`
   for an uninterrupted dependency chain. For 2005–2024 calendar
   runs include `--historical`. Reserve the default stream for the
   independent 2019 sample. Check terminal job states and logs
   before any manual continuation.
2. To exercise a planned stop after two hours, use `interrupt`
   in place of `weather`. Verify two maps and no sealed posterior.
   Use `resume CYCLE` to copy the checked weather and recover
   only sealed maps into a fresh attempt. Check the recovered
   timestamps, posterior and adjacent day. Then pass the **new**
   cycle ID to `solve`. A failed weather fetch without a valid
   cycle needs fresh weather.
3. The finish publishes winds, predictor receipts, optional
   verification extracts and finally the two bounds. Treat the
   wind-only receipt as incomplete for joint runs. If the winds
   are closed and only the limits remain, run `bounds CYCLE`.
   Keep the original inputs and job IDs until the archive passes
   `audit`. This stage reconstructs the expected signature using
   the deployed driver and reads the durable products without
   cycle, model or table data. Bounds are in
   `ROOT/envelope_window_v1/ARCHIVE/YYYY/MM/YYYYMMDDT00/envelope.nc`
   with the same units and support mask as the independent replay.
4. For the transition pilot only, use 30d7196 for 4 April weather,
   solve and finish. At f65469e run the following in a fresh
   private pp-short directory. ROOT is the durable hybrid_wind
   directory and DRIVER the deployed 30d7196 directory. REV is
   the full 30d7196 hash, SHA the digest of its window.sha256 and
   WRITER the full f65469e hash. Repeat without --inputs to audit.

```sh
python -m hybrid_wind.joint_product ROOT pilot_27e992e 2019-04-04 REV SHA WRITER --inputs CYCLE DRIVER WORK
```

Use the same three pins with `joint_check extract ROOT YYYY-MM-DD
--pins REV SHA WRITER` on a CPU allocation. For days wholly at
f65469e use that revision and its manifest for both operations.
Omit --pins for the independent 1 January 2019 control. Copy the
sealed bounds.npz with its checksum into EXTRACT. After rebuilding
the [station inventory](#recover-verification-from-the-durable-archive),
run `python3 -m hybrid_wind.joint_check score TMP SAMPLES EXTRACT YYYY-MM-DD`
in a fresh private directory. TMP is the absolute tmp folder.
At 3ac5b4f or later the year_samples quarter selector also accepts
`fourth` and `four`. The latter checks the earlier 12 days against
q72-6034987-three-f6a1824/paired.npz.

### Restart with gridded uncertainty

Use the current reader on closed archives, in a fresh private
directory on a validated CPU allocation. These are full readbacks
of the pilot files. Size the allocation for the archived volume.

```sh
python -m hybrid_wind.restart_check ROOT DAYS.jsonl --joint
python -m hybrid_wind.year_samples inventory ROOT DAYS.jsonl --joint
```

The historical check requires verified speed limits for every
accepted wind day before reporting the next gap. The 2019 reader
reports any remaining wind-only days from the original pilots
separately. It requires the 1 January control and all new wind
days to have limits. Both checks require exactly one publication
per paired day in the expected archive. They reject interrupted
transfers, orphan limits and conflicting pins. Each validates the
packed cells, coverage mask, source signature, time, grid and
wind containment. A missing pair of limits on a closed wind
day needs the original cycle. Use the bounds stage above for
joint days. For 1–2 January 2005 and the early verification
pilots, use the separate and joint replay procedure. Preserve
the wind grid and its receipt. The selection file still describes
only the verified station extracts and winds.

For the 2005 masts use the current reader with the original checked coords.npz
from opening-9d1a037. On a CPU allocation use
`python -m hybrid_wind.opening_joint extract ROOT SCRATCH_ROOT COORDS DAY`
where SCRATCH_ROOT ends in icon_hicar. Check DAY=1 and DAY=2 against the
opening controls before DAY=3. Copy sample.npz with the checksum and
marker. The local command is
`python3 -m hybrid_wind.opening_joint score TMP/hybrid EXTRACT DAY`.
Use the archived two-hour and 24-hour SMN samples from jobs
6035049 and 6035050. Each uses BRL,BUF,GRE,SCM starting at
00 UTC on 3 January 2005.

### Two-sided valley exposure

Use the same inputs as the exposure study. Run the pilot, blocked
development and whole-year transfer with 3fec7eb, HICAR 0294a983
and scikit-learn 1.9.0. Start in an empty private folder with
the snapshot on PYTHONPATH and H set to the absolute tmp/hybrid
path. Keep the pilot next to development for exact replay.

```bash
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir pilot development transfer
for mode in pilot development transfer; do
    (cd "$mode" && python3 -m hybrid_wind.corridor_pass "$H" "$mode") || exit 1
done
```

Save the transfer results under `$H/pass-3fec7eb/transfer`.
For the annual comparison use 30fa2f3 and run
`python3 -m hybrid_wind.pass_means "$H"` in a new directory.
It checks both stored prediction digests, original observations,
coordinates and reporting masks, then writes matched.csv.

For [training coverage](terrain_calibration.md#can-a-pass-be-distinguished-from-a-sheltered-valley)
run `python3 -m hybrid_wind.pass_support "$H"` in a fresh directory
with the 969b9b9 snapshot. In neighbours.csv restrict features
to opposite and group by target. Divide sums of strong_K by sums
of reports_K for each lower edge K. In held.csv use individual
site and year rows. In calibration.csv select height ≥2,000 and
tpi below −50. Empty bands have no estimated response.

### Terrain representation and uncertainty

Use HICAR 0294a983 and separate clean snapshots on PYTHONPATH
for each study. Set H to the absolute private tmp/hybrid path.
For the [surface cover test](terrain_calibration.md#does-surface-cover-explain-the-missing-strong-winds)
stage `land_cover.sbatch` at 3f07f0e with the driver layout from
`endpoint_recovery.sbatch`. The two-CPU pp-long job 6037046 used
driver digest
`8b751488d3bd401d209f674e4de9b822682fe9b952e888962c5e74c3f5954112`
and merged domain digest
`92647543d5944ae520f7a92182a0e4ef10594d41389e80ec555a188274d60540`.
Verify cover.sha256 in the private land-cover-6037046 directory.
Run the [exposure loop](#two-sided-valley-exposure) at 16474b2
with `hybrid_wind.surface_fetch` in place of `corridor_pass`.
The cover experiment is independent of the following map.

For the [terrain screen](terrain_calibration.md#where-is-training-terrain-poorly-represented)
use ade2dd9 with `withhold-97fcc84/grid.npz`, the frozen transfer
inputs and the two completed national draws in
`monthly-monthly-401498b` and `replica-631e906`. Use separate
private work directories, single-threaded BLAS and scikit-learn 1.9.0.

```bash
mkdir -p "$H/support-ade2dd9"/{pilot,national}
for mode in pilot national; do
    (cd "$H/support-ade2dd9/$mode" && python3 -m hybrid_wind.terrain_support "$H" "$mode") || exit 1
done
```

Read `national/terrain_support.tif` only after checking the
ready digest. The single float band in EPSG:2056 stores the terrain
distance ratio with −9999 outside Switzerland. Flag values above
one. The file digest was
`2c7f4e78e969fa5ecd33c526aebfde18c7efb4818812c1c6b1abc2e6e3f31ba5`.
The adjacent sites.csv contains private station scores.
In fresh directories run `python3 -m hybrid_wind.terrain_warning "$H"`
at f926b5e and
`python3 -m hybrid_wind.terrain_figure "$H/support-ade2dd9/national"`
at ddcf953. The latter checks every mast against the raster
and produces terrain_support.png. The raster and figure require
rasterio. The figure also requires matplotlib.

### Strong valley winds and partner directions

Use HICAR 0294a983, absolute H pointing to the private hybrid
archive and fresh working directories with the indicated source
on PYTHONPATH. For the [local bounds](terrain_calibration.md#how-many-strong-winds-can-local-reweighting-recover)
use the pilot, development and transfer loop under
[preferred axis](#typical-rea-l-wind-strength-and-preferred-axis)
with corridor_shear at 10d2ef3 and valley_probability at f7ad91c.
Run `python3 -m hybrid_wind.valley_flow "$H" YEAR` at 20322f3 for
2020 then 2019 and 2023. Run valley_ceiling at 016a5d5 with the
same two arguments, replacing YEAR with ten, 2019 and 2023.

At bd33a7d stage valley_levels.sbatch like season_read.sbatch on
pp-long. The driver manifest SHA-256 is
`6718193da9381799c18d7ec85b3d26a780c8207156dea13d2d95d1343e00e68b`.
Pass the reader ID 6037127 for the pilot (6037149) then the 57
distinct reader IDs from the three samples (6037150). Local
levels-6037150/sources records the exact list. The concatenated
daily SHA files in date order hash to
`d39bc39d77ba692d6c1c1e25071fc32a44bf7469a9ac4a1fb259bbaefa6ee911`.
At 1c0b054 run

```sh
python3 -m hybrid_wind.valley_signal "$H" "$H/levels-6037150"
python3 -m hybrid_wind.valley_signal "$H" annual
```

For the [partner comparison](terrain_calibration.md#do-the-two-partner-masts-see-a-persistent-wind-axis)
use directions.sbatch on pp-short. Export REPO_ROOT, COORDINATOR_COMMIT,
HICAR_COMMIT and SAMPLE_SITES=VSMAD,SLFFLU,BUF. Start with
SAMPLE_END=2019-01-10T00 and SAMPLE_HOURS=48. The ten-minute pilot
used f13ae38 (6037170). For the hourly pilot at 8256397 (6037173)
also set SAMPLE_MODE=hourly and DRIVER_SHA to the digest of the
staged driver.sha256. Include the full preprocessing package.
The run used `7c9d8b1409a2fc681982256d027512d0881b007e038ccf339efd846e97b6f59b`.
Repeat for calendar years 2019, 2020 and 2023 ending at 00 UTC
on the following 1 January with 8,760, 8,784 and 8,760 hours.
Keep the three private directions-JOB directories and ready markers
under H. At c6a35ae run

```sh
python3 -m hybrid_wind.partner_direction "$H"
python3 -m hybrid_wind.partner_stability "$H"
```

Check axes.csv and national.csv against fb4919c, then inspect
matched.csv and monthly.csv. The fixed axes are diagnostic only.

### Timing and persistence of strong winds

Use da34dc6, HICAR 0294a983 and the sealed 8893511 predictions.
In a private directory with the source on PYTHONPATH run
`python3 -m hybrid_wind.strong_timing "$H" annual` for annual
station and group counts. For matched national samples use
`python3 -m hybrid_wind.strong_timing "$H" "$SAMPLE" "$SHA" "$YEAR"`
with all 24 checked dates from the chosen year. See the
[timing bounds](terrain_calibration.md#are-the-strong-valley-winds-a-few-hours-early-or-late).

For the [six-hour test](terrain_calibration.md#does-recent-wind-history-help)
use the pilot, development and transfer loop immediately below
with 2aa809b, a fresh private directory and
`hybrid_wind.corridor_persistence` in place of
`hybrid_wind.corridor_axis`. Inspect scores-YYYY.csv and
paired-YYYY.csv in each full run.

### Typical REA-L wind strength and preferred axis

Use the [same pilot and transfer inputs](#two-sided-valley-exposure)
with 3032bb7, HICAR 0294a983 and scikit-learn 1.9.0. Keep the
snapshot on PYTHONPATH and H absolute. In an empty private
`$H/axis-3032bb7` directory run

```bash
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir pilot development transfer
for mode in pilot development transfer; do
    (cd "$mode" && python3 -m hybrid_wind.corridor_axis "$H" "$mode") || exit 1
done
```

From a new folder with 4e88457 on PYTHONPATH run
`python3 -m hybrid_wind.pass_means "$H" --axis`. This also needs
the 3fec7eb transfer files. Check matched.csv for annual means and
sensitivity-YYYY.csv for the two-peak comparison. The rank_hits
column supplies observed counts in hindsight. See the
[verification](terrain_calibration.md#do-typical-rea-l-winds-identify-exposed-sites).

### Terrain transfer and mast sampling

Use the [wind scale outputs](#typical-rea-l-wind-strength-and-preferred-axis)
from 3032bb7 and the 50 m terrain patch from 6036595. Use HICAR
0294a983, scikit-learn 1.9.0 and the same single-thread environment.
Start in a new private directory with H absolute and the 4d72946
snapshot on PYTHONPATH. Keep the result under `$H/scale-terrain-4d72946`.

```bash
mkdir pilot year
for mode in pilot year; do
    (cd "$mode" && python3 -m hybrid_wind.scale_terrain "$H" "$mode") || exit 1
done
```

For the [mast comparison](terrain_calibration.md#reading-projected-wind-at-an-instrument)
use efa4e08 in a separate empty directory. It also needs the
verified January controls from the vector comparison. The fixed
factor uses only model predictions. The hourly factor uses both
directional targets. The pilot must match the January control.

```bash
mkdir pilot interim
(cd pilot && python3 -m hybrid_wind.terrain_sampling "$H" pilot) || exit 1
(cd interim && python3 -m hybrid_wind.terrain_sampling "$H" interim \
    "$H/monthly-eight_months-d281ff4/sample.npz")
```

For the 24-day draw, run `python3 -m hybrid_wind.terrain_sampling
"$H" monthly "$SAMPLE" "$SHA"` from a new sibling of pilot with
the verified full sample path and SHA-256 digest. Compare the
spatial contrasts in pairs.csv, stratified estimates in estimates.csv
and scaled interval coverage in limits.csv. Positive paired differences
mean the mast reading has lower error than the cell.

### Point calibration experiments

At aa19cde use empirical_limits for the direct quantile comparison
and at 9426e48 use altitude for the elevation comparison. Run the
following with each snapshot on PYTHONPATH, in its own empty
private directory. H is the absolute tmp/hybrid folder and MODULE
is the module name. The 2020 run checks the opening quarter
against the pilot. For the limits retain the resulting folders
under quantiles-aa19cde.

```sh
mkdir pilot 2020 2019 2023
(cd pilot && python3 -m "hybrid_wind.$MODULE" "$H" 2020 pilot)
for year in 2020 2019 2023; do
    (cd "$year" && python3 -m "hybrid_wind.$MODULE" "$H" "$year")
done
```

For the [directional upper quantile](terrain_calibration.md#direct-upper-limits-for-the-directional-wind),
use c13f2d9 with HICAR 0294a983 and scikit-learn 1.9.0.
Run from a fresh private directory with the snapshot on PYTHONPATH.
The comparison reads the original 8893511 forecasts and the
expanded tables used by empirical_limits. Keep each year's
upper-YYYY.npz for site-level diagnosis. Count recovered strong
reports where obs exceeds both 8 and upper, and falls at or below
the maximum of direct and speed + 0.01.

```sh
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir pilot development transfer
for mode in pilot development transfer; do
    (cd "$mode" && python3 -m hybrid_wind.corridor_quantile "$H" "$mode") || exit 1
done
```

At 4310ef2 use `python3 -m hybrid_wind.projected_tails "$H"`
for the three control days. In another directory append a verified
2019 sample folder and optionally an earlier one to isolate added
days. The calculation reads archived site distributions and the
original projected speeds. It leaves every product unchanged.

### Check the last calendar day

For 31 December 2024 use the f65469e driver with
`--historical --joint --shared --anchor next`. The required
neighbour is beyond the archive. If 30 December is already
available, the predictor and wind checks still apply. After the
historical restart check with limits, run the following at
b7b5afc on a CPU allocation. It compares the daily last slice
with the separate 23 UTC pilot under pilot_27e992e. Keep the
partial file outside calendar_pilot_27e992e.

```sh
python -m hybrid_wind.archive_edges --final-day ROOT
```

### Test CPU allocation on a closed day

Build a window snapshot at 7050103. Use the manifest, revision,
HICAR pin and REPO_ROOT from that build. Leave SCOPED_FROZEN,
WIND_WORKERS, SERIAL_REFERENCE_JOB, HISTORICAL_SHA and HELDOUT_SHA
unset. For the 3 January 2005 control, export AREA=swiss,
STATIC_JOB=6033247, HISTORY_JOB=6035045 and BEGIN=2005-01-03T00.
Use INTERVALS=1 for each initial comparison and 24 for a
validated allocation. Export INTERVALS. Use the full hashes in
COORDINATOR_COMMIT, HICAR_COMMIT and WINDOW_SHA. Live-check
pp-short before each submission. Set CPUS to the thread count.

```sh
bash scripts/check_slurm_partition.sh pp-short &&
sbatch -p pp-short --cpus-per-task="$CPUS" --mem=24G --time=00:55:00 \
  --no-requeue -o "$REPO_ROOT/cpu-%j.log" \
  "$REPO_ROOT/hybrid_wind/block.sbatch" --cpu-check 6035046
```

The test uses the frozen 27e992e solver, requests fresh REA-L
endpoints, checks restart and compares all variables against
the eight-CPU reference. A short target has a different time
axis. Compare the corresponding arrays exactly and reserve the
whole-file hash comparison for a complete day. Use Slurm
AllocCPUS for cost calculations. Keep these experiments in
scratch and do not pass their IDs to the normal finish stage.

### Reporting network experiment on the projected grid

At 0ca3ede build the window snapshot and stage
network20-ba07284/archive-mask.npz in the driver directory as
archive-mask.npz. Verify MASK in network_grid.py before atomic
publication and creation of the .npz.ready marker. Use the same
driver, HICAR, Slurm and manifest settings as for the CPU test,
with TEST_SITES in the original 48-site order. Set DAY to
2020-02-11 or 2020-07-15 and SAMPLE_MODE to pilot for hour two.
Export both variables. The script requests eight CPUs. Check
that original projection and closure match before extending
to SAMPLE_MODE=day.

```sh
bash scripts/check_slurm_partition.sh pp-short &&
sbatch -p pp-short --no-requeue -o "$REPO_ROOT/net-%j.log" \
  "$REPO_ROOT/hybrid_wind/bounded_replay.sbatch" --network
```

Copy sources, sample.npz, sample.npz.ready and sample.sha256
from hybrid/network-grid-JOB to a private folder after Slurm
completion. Use d57aec2 for local scoring in an empty directory.
PILOT and FULL are the two sample folders. Omit FULL on the first
pass. The reader verifies the complete second hour against PILOT.

```sh
python3 -m hybrid_wind.network_grid_score "$H" PILOT YYYY-MM-DD FULL
```

### Run a joint day with two solver CPUs

Use the window snapshot at d6f271c for the launcher. Retain
f65469e with its original manifest and both calibration tables.
For example, generate the script for 4 January 2005 as follows.

```sh
python3 -m hybrid_wind.window_plan emit tmp/hybrid tmp/hybrid/window-d6f271c \
  2005-01-04 1 run --shared --joint --historical --solver-cpus 2
```

Inspect the emitted script before submission. The weather and
publication stages run at f65469e with four CPUs. The solve
uses the d6f271c wrapper and a second verified manifest, with
the same frozen 27e992e physics and remapping. It requests two
CPUs, 24 GiB and 55 minutes. Keep the same flags for recovery.
For an eight-CPU control use `--solver-cpus 8` to select f65469e
for all three steps. After a failure check terminal status,
retained inputs and publications before any retry. Run the
joint archive checks on the closed set.

For independent 2019 verification use the existing quarter
command at d7fe2e0 or later with `fifth_sixth` or `six`.
The latter checks the first four days in each quarter against
the pinned q96-6035102-four-9426e48/paired.npz.

For eight days per quarter use the same command at 4640f14 or
later with `seventh_eighth` and then `eight`. Keep the pinned
q144-6035149-six-d6f271c/paired.npz in the local hybrid folder.
The eight-day command requires exact agreement on all 24 previous
days. The new contrasts.csv gives equal-site changes in error
for each opening window and for the combined sample. Negative
changes favour the hybrid. The vector and direction summaries in
vectors.csv still pool reports. The 5,000 resamples of 50 km
tiles quantify site sensitivity for these dates only.
At a21e296 or later sites.csv reports means and hourly speed
MAE in m/s. The sample columns use the selected dates and the
year columns use all eligible 2019 hours for observations and
point controls. The point blend uses full-network MLWind with
25% station REA-L. The grid blend uses dated inputs. The
monthly90 flag requires ≥90% eligible hours in each month.

### Monthly restart checks

At 14b78f4 or later, with publishers idle, run the following
commands in private, separate work directories on a live-checked
CPU partition. Use the same pins and calendar as for the full
[archive check](#restart-with-gridded-uncertainty).

```sh
python -m hybrid_wind.restart_check ROOT DAYS.jsonl --joint --month 2005-01
python -m hybrid_wind.year_samples inventory ROOT DAYS.jsonl --joint --month 2019-04
```

Dates refer to the interval start in UTC. Include the last hour
ending at midnight. Check the count of within-month joins and
the separate count of joins across month boundaries. When a day
on the other side is present, both the shifted predictors and
the shared forcing endpoint must agree. The adjacent day does
not enter the coverage count. An empty historical month returns
all days missing. The verification command needs at least one
closed day in that month and produces a local selection.json.
Use separate directories for separate months. A missing date
can be a gap without an adjacent anchor, so check the window
start before resuming. Use unscoped checks for global layout,
consistency across gaps and the final release decision.

### Verify published uncertainty at held-out stations

At cdd5dfa or later, add `--station-bounds` to a joint 2019
inventory. This reads the packed codes while the grid is open
for validation. It uses exactly the station indices verified
against speed, u and v. Run in a fresh private work directory
with publishers idle in the selected scope. The same monthly
option is available. For a full readback use a time allocation
appropriate to the number of published days.

```sh
python -m hybrid_wind.year_samples inventory ROOT DAYS.jsonl --joint --station-bounds
```

Require successful completion. Transfer selection.json, its
ready marker and the bounds directory without changing the
paths. Copy the sealed station samples and sources from the
holdout archive into the same SAMPLES tree as for the
[verification inventory](#recover-verification-from-the-durable-archive).
The independent single-day extraction remains available for
checking agreement on identical dates.

At 68c11e0 or later use one command per empty private folder.
Supply absolute paths. PRIOR is a previously verified selection.json.

```sh
python3 -m hybrid_wind.joint_check series TMP SAMPLES
python3 -m hybrid_wind.joint_check series TMP SAMPLES --prior PRIOR
```

The second command scores only additions and requires unchanged
wind and station hashes on every previous day. The speed and
vector scores use all selected days. For a full year follow
the annual.csv protocol. The original and packed rows in
bounds.csv use only days with published limits. Only the
specified early pilot days can be absent. The analysis groups
use projected speed in m/s. The strong group uses observations
above 8 m/s. Report the distinction because they can produce
very different coverage estimates. Use the separate
projected_tails procedure to include unrounded reconstructions
from the earlier wind-only days.

### Replay with concurrent reads or a single GPU

These are private performance experiments. Keep the release
solver at 27e992e and HICAR at 0294a983. Build the usual
window snapshot at 9bc40f8 for fresh inputs or 4fd9bd3 for the
original retained-input timings. Each manifest includes the
C++/CUDA source. The replay requires a retained 24-hour
historical-MLWind block with a verified NetCDF reference. There
is no publication step. Check the live partition and request
one task on a shared node, 36 GiB, with no requeue. For CPU use
`pp-long`. For CUDA use `normal-shared --gres=gpu:1`. Always
start with one hour. Use two CPUs for the retained-input timings
and four for the fresh pairs. Use separate empty scratch folders
for each invocation.

Run the following in a batch allocation with the Balfrin module
path initialized. Supply REV (seven characters), SHA (the printed
window.sha256 digest), BLOCK (6035336 for July or 6035327 for
January), HOURS, MODE (original, cpu or gpu), ORDER (serial or
stream) and INPUT (retained or fresh). Omit INPUT at 4fd9bd3.
To repeat a pair use the same library and cache, with separate
folders. Use the original mode only on CPU.

```bash
set -eo pipefail
umask 077
module load python/3.11.7 gcc/12.3.0
s=$SCRATCH/icon_hicar
driver=$s/hybrid-$REV
cd "$s"
bash "$driver/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
echo "$SHA  $driver/window.sha256" | sha256sum -c -
sha256sum --quiet -c "$driver/window.sha256"
work=$s/hybrid/check-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
src=$driver/hybrid_wind/remap_probe.cu
if [[ $MODE == gpu ]]; then
    test "$SLURM_JOB_PARTITION" = normal-shared
    module load cuda/12.3.0-gcc
    nvcc -O3 -std=c++17 -arch=sm_80 --fmad=false -shared -Xcompiler=-fPIC -o remap.so "$src"
else
    test "$SLURM_JOB_PARTITION" = pp-long
    g++ -std=c++17 -O3 -ffp-contract=off -x c++ -shared -fPIC -o remap.so "$src"
fi
export HICARPREP_RBF_THREADS=2 NUMBA_CACHE_DIR=$work/cache
export PYTHONPATH=$s/hybrid-27e992e PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
mkdir "$ORDER"
cd "$ORDER"
ln -s ../remap.so .
"$py" -u "$driver/hybrid_wind/profile_solver.py" "$s/hybrid/block-$BLOCK" \
    "$HOURS" "$MODE" "$ORDER" ${INPUT:+"$INPUT"}
```

The original path uses Numba horizontal remapping and NumPy
vertical interpolation. The CPU variant replaces the vertical
part with a column loop. CUDA computes both interpolations in
float64 with the original donor order. Transfers, allocations
and synchronization count inside the interpolation timer.
The CPU still handles terrain adjustment and projection.
All paths use one NetCDF writer. The stream reads the next
endpoint in a single background thread. A fresh stream also
runs the strict FDB extraction subprocess during domain setup
and analysis. It waits for ready markers, checks all endpoint
digests and requires successful extraction and identical static
inputs. On failure inspect fresh/extract.log and discard the
timing. Require all 14 variables to match, including closure.

Use `write_including_compute` for retained replays and
`domain_to_close` for fresh runs. Both include the first
endpoint and file close. Only the latter includes domain setup
and FDB preparation. Neither includes reference checks after
close, station inference or publication. The logged hourly
timers overlap in stream mode. Do not add them.

### Replay with live station analysis

Use 4fca3cc for the first coupled replay. Stage a window snapshot
as for the two-CPU pilot. Keep the 27e992e inputs and code, HICAR
0294a983 and the f65469e driver with the annual calibration table.
The solver opens each GP checkpoint only after the ready marker
and digest agree. It checks the timestamp and joint map values
and later compares each speed field with the final bound target.
The weather process uses four BLAS threads. Another process streams
the native winds to disk. One background thread remaps ahead of the
main thread, which computes the correction and writes NetCDF.
The launcher writes all candidate files in private scratch
directories under the Slurm job ID.
This command requires an existing reference for comparison.

Generate the date-specific parameters locally from the frozen plan.
Use the result line as four positional arguments after the revision
and manifest digest. The last field is the withheld station list.

```sh
python3 - <<'PY'
from hybrid_wind.window_plan import request, Path, datetime
sites, (row,) = request(Path("tmp/hybrid"), datetime(2019, 1, 8), 1)
print(*row, sites)
PY
```

On Balfrin after setting up the module path, select one of
`pp-long` or `normal-shared` and explicitly request one device on
the latter. Use the same arguments for the other runs on the
same day. Start with `interrupt` on each host type. Require a
clean stop after two verified outputs with no daily publication.
For `resume`, append the stopped job ID. Recovery reuses weather
predictors and sealed station maps. It recomputes the wind from
the start of the day. Use `fresh` to measure an unassisted replay.

```bash
rev=4fca3cc9d2ff856069f874a71cc077e6b4b49f94
manifest=cbc1a625ee63bc71c49f1536bb9ed31fd74b325c302124ab772e6468f6d0426a
cd "$SCRATCH/icon_hicar/hybrid-${rev:0:7}"
part=pp-long
gpu=()
if [[ $part == normal-shared ]]; then gpu=(--gres=gpu:1); fi
bash scripts/check_slurm_partition.sh "$part" >/dev/null &&
sbatch -p "$part" --nodes=1 --ntasks=1 --cpus-per-task=8 "${gpu[@]}" \
  --mem=42G --time=00:35:00 --no-requeue --parsable -o "$PWD/day-%j.log" \
  "$PWD/hybrid_wind/stream_day.sh" "$rev" "$manifest" \
  "$BEGIN" "$STATIONS_SHA" "$EXPECTED_COUNTS" "$TEST_SITES" interrupt
```

Use `day-JOB.log` for total timing, `hybrid/block-JOB/weather.log`
and `wind.log` for the individual producers. Inspect closed wind
and limit files only after successful completion. Require agreement
with all reference input hashes, 14 wind variables, adjacent seams
and the 24 pairs of packed limit grids. The NetCDF attributes
record the accelerated driver, mode and compiled library digest.
Those attributes and new receipts make file hashes different.

### CPU allocation and GPU mass balance

Use the same command with a new window revision and its manifest
digest. For 319af67 or 2d8e30e use `fresh` with six or eight CPUs
on pp-long. Both keep four BLAS threads for station inference.
For 2d8e30e use eight CPUs and one GPU on normal-shared, with
`fresh` for GPU remapping or `balance` to also run the 24-layer
terrain adjustment and pressure solve on the GPU. Both use live
wind and weather inputs, an existing reference and private scratch
publication. See the [measurement and limits](terrain_calibration.md#smaller-cpu-allocation-with-four-inference-threads).

For the balance path stage the CPython 3.11 Linux x86-64 wheels
of `cupy-cuda12x==13.6.0` and `fastrlock==0.8.3` in
`$SCRATCH/icon_hicar/gpu-balance-wheels-136`. The batch script
checks both SHA-256 values and extracts them into the job's
private dependency directory. Keep the project NumPy and SciPy.
The smaller c979f94 probe uses the same two wheels and setup,
four CPUs and one GPU. Follow the interpolation replay above
with the CUDA build for both `gpu` and `gpu-balance`, adding
`$work/deps` to PYTHONPATH and setting CUPY_CACHE_DIR to
`$work/cupy` as in the 2d8e30e script. Start on one retained
hour, then compare live six-hour runs with reversed order in
separate allocations. Each invocation needs an empty directory.

Only the private GPU balance probe allows roundoff against a
reference. Check every 10 m component and speed to 1e-5 m/s
absolute, require peak absolute flux residual at most 1e-9
kg m⁻² s⁻¹ and exact equality for the other ten variables.
Record the number and maximum magnitude of changes. Keep the
strict comparisons for CPU and remap-only replays. No balance
probe may supply a new historical or verification day.

### Sensitivity to selection of weather periods

At 2a0646e or later, use `year_samples available --episodes` on a
verified 2019 selection with at least three distinct runs of UTC
days. Pass the same TMP, selection.json and SAMPLES arguments as
for `available`. This groups contiguous days across month boundaries,
reports paired site comparisons separately on each group and repeats
the comparison while dropping each whole group. The reader rejects partial days. They never join December to January or
bridge gaps. The spatial intervals resample occupied 50 km tiles
conditional on each set of dates. The range across omissions is a
sensitivity check. It cannot establish annual confidence limits. The site table
uses full-year observations and point controls to quantify differences
between sampled and annual station means. It never fills missing days
of the projected analysis.

### Blind comparison through durable storage

The bounded 9 January 2019 experiment at bd88827 uses the replay
command above with a freshly built window snapshot. Generate the
four date arguments for 9 January. The driver checks that the frozen
reference has no wind or ready marker for this day. Keep 8 January
available there for the midnight check. No trial writes to the
reference. Enter a new allocation for each row.

| Partition | Slurm CPUs | GPUs | Last argument | Schedule |
|---|---:|---:|---|---|
| pp-long | 8 | 0 | serial | Finish station analysis, then all wind reads, then remap, solve and write in order |
| pp-long | 8 | 0 | pilot | Overlap the same CPU stages and prefetch one state |
| normal-shared | 8 | 1 | pilot | As above with both remaps on CUDA |

Use the same compiled vertical code on both CPU runs. The serial
control keeps the same internal threading as the pipeline. Both
read checkpoints and retain the same validation. Timing includes
two attempts at publishing the wind, uncertainty packing, a frozen
4e72e2b station extract and readback of all three wind fields and
limits. The job writes below the private hybrid wind root in
`stream_pilot_v1/job-JOB`. Treat a directory as incomplete until
`trial.json.ready` matches the receipt. Keep all attempts out of the
frozen year inventory. Duplicate trials represent one weather day.

For comparison at f6d2780 use a separate checked pp-long job with
the verified comparison snapshot on PYTHONPATH, the same Python
environment, one BLAS thread and the following arguments. Supply
the producer revision and window digest, then the serial CPU, streamed
CPU and streamed GPU directories, in that order.

```bash
"$py" -m hybrid_wind.stream_compare \
  bd8882739225f447b9f3b147e63c108cb5601c35 \
  d6aa3cd7caf63d6e59951dabccc5e0b422a05d36fd84a62902f29987d6ea0dcc \
  2019-01-09T00 "$serial" "$cpu" "$gpu"
```

The comparison opens at most two national files at a time. It
checks each trial's own wind and station sample hashes before
comparing fields. File hashes differ because each wind file records
its driver, schedule, kernel and execution mode.

The CPU sizing test at d87bc69 used `fresh` on 8 January
with six and eight CPUs on pp-long. The six-CPU trial gives the
station analysis two threads. The eight-CPU trial gives it four.
Both keep two remapping threads. Only the eight-CPU trial passed.
Keep four threads for station inference. The current driver rejects
the failed configuration before retrieval.

### Flow relative to the terrain

For this point and national sensitivity test use the frozen controls
above. Work privately in a fresh directory for each command. Set
H to the absolute local tmp/hybrid folder. Keep VECLIB_MAXIMUM_THREADS,
OPENBLAS_NUM_THREADS and OMP_NUM_THREADS at one for the point work.
Use scikit-learn 1.9.0 for fitting. Preserve the fitted numeric tables
with the outputs. The cluster inference step uses Numba without sklearn.

* At 4d4de8b use the verified window snapshot on a pp-long CPU job
  with the same SEK_INPUT, BLOSC and Python environment as point_year.
  Set HC and RESULTS to the private work directory, set SEK_GRID as
  for point_year, and run `python -m hybrid_wind.flow_inputs "$SCRATCH/icon_hicar/hybrid"`.
  Job 6035850 read only weather fields from x.zarr. Copy both sealed
  flow files, markers and digests to flow-6035850 under H. The reader
  checks them against annual runs 6033949 and 6034530.
* At 8893511 run both commands below. Retain each directory under H
  as corridor-development-8893511 and corridor-transfer-8893511.
  The first run excludes each 2020 test quarter and a week on either side
  from its fit. The second uses one 2020 fit for both years.
* At ef42fb5 run the 10 km exclusion using the corresponding point
  replays and the conditional-buffer-8230286 deletion reference.
* At 304f6f7 export five models, one for each quarter plus one for
  transfer. Require exact annual agreement before using trees.npz.
  Its SHA-256 is `a1fa46750768bc4c9386771b60be6ba8bdc1a75b70667a7ca73fcde420dcd297`.

```bash
python3 -m hybrid_wind.corridor_score "$H" development
python3 -m hybrid_wind.corridor_score "$H" transfer
python3 -m hybrid_wind.corridor_buffer "$H"
python3 -m hybrid_wind.corridor_trees "$H"
```

Stage trees.npz privately in scratch by validating the digest,
renaming and marking ready. Export TREE_FILE with the absolute path.
Use the frozen daily inputs in conditional_grid.CASES. In an allocated
pp-long CPU job with the verified driver snapshot on PYTHONPATH, the
same data paths as above, GCC-compatible Python 3.11.7 and the solver
environment, first extract the three days at the 48 matched cells.
Set both HICARPREP_RBF_THREADS and NUMBA_NUM_THREADS to the number
of allocated CPUs. Use the same ICON_EXTPAR as conditional_grid.sbatch.

```bash
python -m hybrid_wind.corridor_grid "$SCRATCH/icon_hicar" cells
```

Job 6035853 used bf5839f. Keep those three NPZ files and markers in
corridor-6035853 under H. Check them locally at e57f82b using
`python3 -m hybrid_wind.corridor_check "$H" "$H/corridor-6035853"`.
Use e57f82b for the bounded national replay. Start with one hour.
Set COORDINATOR_COMMIT and HICAR_COMMIT to the full revisions and
write sources with four lines in the order shown below. Retain
only the private sample, its checksums, marker and sources locally.

```bash
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY" "$MODE" >sources
python -u -m hybrid_wind.corridor_grid "$SCRATCH/icon_hicar" "$DAY" "$MODE"
test -f sample.npz.ready && sha256sum sample.npz > sample.partial.sha256 &&
  sha256sum -c sample.partial.sha256 && mv sample.partial.sha256 sample.sha256
```

Pass the local trial folder as the last argument of corridor_check.
Use MODE=pilot for 01–02 UTC on DAY=2020-02-11. Require agreement
with the previously sampled targets and original speed and vectors
before increasing to MODE=day. Keep these experiments separate
from the historical and verification archives.

For the projected daily comparison use corridor_check at 0c77fb9
with the same reference cells and a trial folder containing sources,
sample.npz, its ready marker and sample.sha256. The projected files
come from e57f82b with HICAR 0294a983. Jobs 6035854 and 6035856–6035858
used pp-long with eight allocated CPUs. The read-only spatial job
6035860 ran after all three days on two pp-long CPUs from 0c77fb9.
In a fresh job folder run
`python -m hybrid_wind.corridor_domain "$SCRATCH/icon_hicar"`.
It expects the job directories under hybrid/check-JOB, checks the
repeated hour, and stores daily sums for the Swiss mask with each
run's sample and product checksums. Within-parent and across-parent
edge counts exclude edges touching cells outside the mask.

### Interpolated directional replays and station patches

Use 4d2d260 with the same model, data and resource settings
as the bounded trials above. Append `--linear` to both
`corridor_grid` commands. Store cell results in corridor-6035948,
pilot in corridor-6035949 and trial samples in corridor-6035950
through corridor-6035952. Repeat the local `corridor_check` at
3ddbec9 or later with the new cell directory. The weather tag and
the pinned hashes separate the two interpolation schemes.

Append `--linear` to the `corridor_domain` command at 874b57b. Keep
job 6035953's closed daily files in corridor-6035953 alongside the
earlier corridor-6035860 files. From a new directory using 1858c71
on PYTHONPATH, run

```sh
python3 -m hybrid_wind.corridor_compare "$H" "$H/corridor-6035953"
```

The CSV files contain equal-site speed and pooled vector scores,
spatially paired changes, station details, continuity and speed
interval diagnostics. The two 2020 days use HICAR and held-out
quarter calibration. Reconstruct the envelope around each projected
wind from the same expanded percentiles. No trial publishes limits.

For the sensitivity of the GP itself, use 930561d with four Slurm
CPUs on pp-long and set both OPENBLAS_NUM_THREADS and OMP_NUM_THREADS
to four. Leave the conditioning network fixed. Run from a new
scratch folder with TREE_FILE as above, using separate allocations
for the one-hour pilot and the three 24-hour cases.

```sh
python -m hybrid_wind.corridor_patch "$SCRATCH/icon_hicar" pilot
python -m hybrid_wind.corridor_patch "$SCRATCH/icon_hicar" day
```

Retain the small daily NPZ files and markers in corridor-6036023
and corridor-6036027 respectively. Compare them locally with
`python3 -m hybrid_wind.corridor_patch_score "$H" "$H/corridor-6036027"`.
These jobs use the completed 250 m targets of the interpolated
replays to test the control cells before changing GP inputs.

### National replay with interpolated GP weather

Use b78d894 and HICAR 0294a983 in the bounded replay environment
above, with eight CPUs on pp-long and a private scratch folder
per job. Keep the patch files in hybrid/check-6036027. Set both
HICARPREP_RBF_THREADS and NUMBA_NUM_THREADS to eight. Run
2020-02-11 with MODE=pilot first. Check its scores and the matched
patch predictions before running MODE=day for 2020-02-11,
2020-07-15 and 2023-01-01.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export TREE_FILE="$SCRATCH/icon_hicar/hybrid-bf5839f/trees.npz"
export COORDINATOR_COMMIT=b78d8948dc8be13c642e25122bec68b083ba671e
export HICAR_COMMIT=0294a983bcd7077d8f5ca605cce19d2755deed83
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY" "$MODE" >sources
python -u -m hybrid_wind.corridor_national "$SCRATCH/icon_hicar" "$DAY" "$MODE"
for f in sample evidence; do
  test -f "$f.npz.ready"
  sha256sum "$f.npz" > "$f.partial.sha256"
  sha256sum -c "$f.partial.sha256"
  mv "$f.partial.sha256" "$f.sha256"
done
```

Copy sources, both NPZ files, markers and checksums into
`$H/corridor-JOB`. With the prior interpolated replays and
their audit in H, score each job from a fresh directory using
`python3 -m hybrid_wind.corridor_national_score "$H" "$H/corridor-$JOB"`
at 8f18d61. The pilot used the same scorer at cd93cdc.

After all three days, use two pp-long CPUs and 8f18d61 in a new
scratch folder for `python -m hybrid_wind.corridor_readback "$SCRATCH/icon_hicar"`.
This audit pins pilot 6036039 and days 6036045–47 under
hybrid/check-JOB. It needs the original daily files, trial winds,
targets, limits and sealed evidence. For new job IDs verify the
new input identities and update the audit pins before running it.
Keep the daily audit arrays and markers in corridor-6036049.
Use `corridor_compare.jumps` on each daily `edges` and `vector`
array for the original and trial hourly excesses.

### Isolating the directional correction after projection

The bounded run above stores both its interpolated GP field and
its corrected field. Use the exact first field from each run
and repeat only the solver with the original 75% increment.
Use 8c56058 with HICAR 0294a983 on eight pp-long CPUs and the
same private scratch environment as the national replays. Set
COORDINATOR_COMMIT to 8c5605838704d9b424e93624455091dcbcc6035c.
Use the same four-line sources file and checksum loop, changing
the two names to sample and spatial. Run each line separately
with the corresponding DAY and MODE set for the sources file.

```bash
python -u -m hybrid_wind.corridor_baseline "$SCRATCH/icon_hicar" 2020-02-11 pilot
python -u -m hybrid_wind.corridor_baseline "$SCRATCH/icon_hicar" 2020-02-11 day 6036057
python -u -m hybrid_wind.corridor_baseline "$SCRATCH/icon_hicar" 2020-07-15 day
python -u -m hybrid_wind.corridor_baseline "$SCRATCH/icon_hicar" 2023-01-01 day
```

Check pilot 6036057 first. When repeating, pass the actual pilot
job ID to the February daily run to verify all 14 wind variables.
Transfer each pair of sealed NPZ files with sources into
`$H/corridor-$JOB`. At 4dfb545 or 1dbd422 in a fresh directory for each run,
execute `python3 -m hybrid_wind.corridor_baseline_score "$H" "$H/corridor-$JOB"`.
This uses the earlier national trials and audit 6036049. In
scores.csv, gp denotes the projected interpolated GP and bounded
includes the directional correction. In pairs.csv read the
candidate and control columns together. The bounds are station
reconstructions with outward rounding and a check against the
previously archived trial limits. No new limit grids are written.

### Testing the statistical targets on the 47 selected 2019 days

Use f689a2c with HICAR 0294a983 and the national replay environment
on four pp-long CPUs. Set both BLAS and OpenMP to four threads.
Keep the original selection from hybrid/check-6035650, its daily
weather cycles, the monthly observation files and the transfer
trees. Set COORDINATOR_COMMIT to f689a2cb2c75a4b851e8d8d5ec661ff0ea4f629f.
Use the following commands in a fresh scratch directory.

```bash
s="$SCRATCH/icon_hicar"
root=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind
python -u -m hybrid_wind.corridor_patch "$s" pilot
python -u -m hybrid_wind.corridor_transfer "$s" "$root" pilot
```

Job 6036067 repeated the archived 2020 storm patch byte for byte
and replayed 1 January 2019. Verify against corridor-6036023 and
check the first day locally before running corridor_transfer with
selection in a separate allocation. For each run use the checksum
loop on transfer.npz and retain that file, its ready marker and
transfer.sha256 under corridor-JOB. Locally at 1dbd422, keep the
2019 selection in readback-6035650 and the frozen matched series
in series-6035650-4fca3cc under H. Use a fresh output directory for
each call.

```bash
python3 -m hybrid_wind.corridor_transfer_score "$H" "$H/corridor-6036067"
python3 -m hybrid_wind.corridor_transfer_score "$H" "$H/corridor-6036067" "$H/corridor-$JOB"
```

The GP weather variants are replicated, vectors and all. The
directional correction uses interpolated tree inputs throughout.
The corrected series precede blending, bounding and projection.
Only hybrid is a projected wind in this comparison.
The hindsight_hits column uses the observed number of events per
site and the reporting mask. Use it only to diagnose ranking.

### Projected verification in 2019

At 4d65534 with HICAR 0294a983, use the national replay environment
on eight pp-long CPUs in fresh private scratch folders. Keep both
inference thread variables at four. Retain the trees from bf5839f
and the archive selection in hybrid/check-6035650. The private
9 January reference lives in stream_pilot_v1/job-6035782 and
must remain separate from that selection. Each job needs its own
prepared weather cycle and direct wind endpoints from the original
run. The prior is used to check the experimental interpolation and
the near-boundary taper.

```bash
s="$SCRATCH/icon_hicar"
root=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind
export COORDINATOR_COMMIT=4d65534a3db0d79943f085c479832d74ea8bdb19
export HICAR_COMMIT=0294a983bcd7077d8f5ca605cce19d2755deed83
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY" "$MODE" >sources
python -u -m hybrid_wind.corridor_window "$s" "$root" "$DAY" "$MODE"
```

Use the [national checksum loop](#national-replay-with-interpolated-gp-weather)
for sample and evidence. Copy sources, both NPZ files, markers
and checksums to `$H/corridor-$JOB`. Start with 2019-01-09 in
pilot mode (6036130). Score locally at d6c749b or later from a
fresh output directory per job. Keep the original series under
series-6035782-d87bc69 and series-6035650-4fca3cc, with the two
readbacks under readback-6035782 and readback-6035650. The two
days within the original selection also use the statistical
targets from corridor-6036068 for independent checks.

```bash
python3 -m hybrid_wind.corridor_window_score "$H" "$H/corridor-$JOB"
```

After validating the pilot use day mode with 2019-01-09,
2019-01-08 and 2019-07-07 in separate allocations. At bdb7441
the independent audit uses two pp-long CPUs after successful
completion of 6036131–33. Run from a fresh scratch directory
using `python -m hybrid_wind.corridor_window_audit "$s" "$root"`.
It pins the pilot, producer and job IDs, checks the midnight
forcing and shifted weather inputs and performs the national
wind and packed interval readback. Retain the small daily audit
arrays with markers separately from the verification archive.

### Directional checkpoints and standalone windows

Use a265701 with HICAR 0294a983, the national replay environment
and the same unchanged trees. Set COORDINATOR_COMMIT to
a265701741ec797ad615dfe8f13bce37b3fecf8f. Always use a new
working directory. Keep OPENBLAS_NUM_THREADS and OMP_NUM_THREADS
at four. The restart check uses four pp-long CPUs. In the first
allocation request a controlled stop after two completed hours.

```bash
unset CYCLE_RESTART_DIR
export STOP_AFTER_GP=2
python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2023-01-01
```

A stopped attempt should have two sealed maps and no final
candidate file. In a separate allocation set CYCLE_RESTART_DIR
to the previous work folder. A completed attempt writes
candidate.npz with the ordered hours, counts, lag flags and
the shared input key. It cannot substitute for a frozen
posterior.npz. The restart check reads the earlier national
trial only after generating the new candidate maps.

```bash
unset STOP_AFTER_GP
export CYCLE_RESTART_DIR="$SCRATCH/icon_hicar/hybrid/check-$PRIOR"
python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2023-01-01
```

For the standalone wind and uncertainty test use eight pp-long
CPUs. The final two arguments select the zero-based starting
interval and number of hours within the prepared UTC day.
The inputs are the closed 24-hour weather predictors, the dated
station package, static files, direct wind endpoints and model
files. The driver verifies the outputs against the appropriate
reference only after both products close. Each command belongs
in its own private job directory.

```bash
unset STOP_AFTER_GP CYCLE_RESTART_DIR
python -u -m hybrid_wind.corridor_block "$SCRATCH/icon_hicar" 2023-01-01 1 1
```

After that comparison passes for every wind variable and both
packed bounds, use the same environment and one interval at each
end of the historical calendar.

```bash
python -u -m hybrid_wind.corridor_block "$SCRATCH/icon_hicar" 2005-01-01 0 1
python -u -m hybrid_wind.corridor_block "$SCRATCH/icon_hicar" 2024-12-31 23 1
```

The new target gets its own conditioning label, checkpoint key
and interval recipe. Keep all products under hybrid/check-JOB.
This exercise requires the pre-existing endpoint files for each
day and the archived controls for the post-run comparison.

### Measuring station inference

Use the [standalone environment](#directional-checkpoints-and-standalone-windows)
with four pp-long CPUs, four OpenBLAS and OpenMP threads and the
exact coordinator revision of each trial. Set CHECK_SERIAL=1
only for 1 January 2023. This compares every cell of all five
checkpoint fields with the sealed a265701 maps from 6036143,
in addition to checking the targets and packed bounds against
6036047. The checks run after inference. Use a new directory
per attempt and unset CYCLE_RESTART_DIR for paired timings.

At 00cb96a, compare concurrent interpolation and residual trees
with serial evaluation in the same allocation. The GP uses
four BLAS threads in both cases. This is a three-hour private
test with a deliberate stop before hour four.

```bash
set -e
export CHECK_SERIAL=1 STOP_AFTER_GP=3
unset CYCLE_RESTART_DIR DIRECTIONAL_COMPACT_RIM
for n in 4 1; do
    export DIRECTIONAL_WORKERS=$n
    mkdir "test-$n"
    (cd "test-$n" && python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2023-01-01)
done
```

Compare the last two hours separately from compilation in hour
one. The prep timer covers conditioning and weather interpolation.
GP includes calibration and uncertainty calculations in the main
strips. Taper includes the second GP calculation at the boundary.
Store includes validation and publication of the five fields.
The total also includes the array assembly between these timers.

At f120351, use four workers and shorter boundary strips.
Run the three-hour January test first, with the same source
and comparison settings as above except for the revision.
Use separate fresh work directories for every command.

```bash
unset CYCLE_RESTART_DIR
export DIRECTIONAL_WORKERS=4 DIRECTIONAL_COMPACT_RIM=1
export COORDINATOR_COMMIT=f1203514000b3c2f072aaae705bbf34ada09f73e
STOP_AFTER_GP=3 CHECK_SERIAL=1 python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2023-01-01
```

Check the exit code, all three target differences, packed
limits and five-field comparisons. For the two 2020 checks
compare the national targets and limits with their respective
reference products. Use eight CPUs for the wind block with
both BLAS thread settings still at four.

```bash
unset CHECK_SERIAL STOP_AFTER_GP CYCLE_RESTART_DIR
STOP_AFTER_GP=3 python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2020-02-11
STOP_AFTER_GP=3 python -u -m hybrid_wind.corridor_resume "$SCRATCH/icon_hicar" 2020-07-15
python -u -m hybrid_wind.corridor_block "$SCRATCH/icon_hicar" 2023-01-01 1 1
```

The shorter strips use a separate checkpoint key. If the
encoder comparison fails, retain the failing evidence and
start with the full strips in a new directory. The default
uses full strips and serial weather and tree evaluation.

### National station inference on one GPU

Use the verified snapshot procedure for the national reporting
tests below. Archive hybrid_wind, analysis/wind2020, preprocessing
and scripts/check_slurm_partition.sh from the chosen Git revision.
From the extracted directory create driver.sha256 locally, before
uploading the private snapshot to scratch. Export DRIVER_SHA as
the SHA-256 of the manifest, REPO_ROOT as the absolute staged
directory, COORDINATOR_COMMIT as the full Git revision and
HICAR_COMMIT as 0294a983bcd7077d8f5ca605cce19d2755deed83.

```bash
find hybrid_wind analysis preprocessing scripts -type f -print0 |
    xargs -0 shasum -a 256 | LC_ALL=C sort > driver.sha256
shasum -a 256 driver.sha256
```

After the cluster and usage checks, submit each test from its
staged directory on the R&D cluster. Set PROBE_DATE and the
arguments to match one row below. For a CPU-only allocation use
pp-long and omit --gres. CUDA uses one device and four host
CPUs. All runs use private output directories and stop before
publishing any complete day. The private tests share the
directional checkpoint format and disallow restart inputs.
Keep the files separate from any production or restart path.

```bash
export PROBE_DATE=2023-01-01
unset OMP_WAIT_POLICY
cd "$REPO_ROOT"
bash scripts/check_slurm_partition.sh normal-shared >/dev/null &&
sbatch -p normal-shared --gres=gpu:1 --export=ALL --chdir="$PWD" \
  -o "$PWD/net-%j.log" -e "$PWD/net-%j.err" hybrid_wind/station_probe.sbatch 1 cuda
```

| Revision | Date | Queue | Arguments | Job |
|---|---|---|---|---:|
| c3d3f7a | 2023-01-01 | normal-shared | 1 cuda | 6036415 |
| c3d3f7a | 2023-01-01 | pp-long | 1 threads | 6036416 |
| c3d3f7a | 2023-01-01 | normal-shared | 3 cuda cpu | 6036417 |
| c3d3f7a | 2023-01-01 | pp-long | 3 cpu threads | 6036418 |
| a8f4a7f | 2023-01-01 | pp-long | 1 fused-threads | 6036420 |
| a8f4a7f | 2023-01-01 | normal-shared | 1 fused-cuda | 6036422 |
| 9f18687 | 2020-02-11 | normal-shared | 3 cpu cuda | 6036424 |
| 9f18687 | 2020-07-15 | normal-shared | 3 cuda cpu | 6036425 |
| 9f18687 | 2023-01-01 | normal-shared | 3 fused-cuda cuda | 6036426 |

Set OMP_WAIT_POLICY=PASSIVE for 6036422 and 6036426. The January trials
require sealed serial checkpoints from 6036143. The 2020 cases
use 6036167 and 6036168, respectively. The three-hour comparison
includes startup under "candidate inference seconds". For warm
steps average the final numbers on the second and third "GP mean
max seconds" lines per mode. The GP substeps include the outer
boundary. Do not sum overlapping timers. Require a successful
job and the five-field comparison for each mode before using
the [timings](terrain_calibration.md#accelerating-the-station-posterior).

### Coupled station and wind replay on one GPU

Use bdfb2e0 on the 8–9 January 2019 pair. The trials share
the same directional driver for both partitions. The station
and wind processes on normal-shared use one Slurm device
together. The pp-long driver retains host-only arithmetic.
Use the [directional stream](#streaming-the-directional-targets)
arguments from window_plan.request and the same prepared
dependencies. Keep input preparation at 27e992e and HICAR
at 0294a983. CUDA requires the two pinned wheels described in
the [balance trials](#cpu-allocation-and-gpu-mass-balance).

For this driver, create a local hybrid-bdfb2e0 directory with
the Git archive of hybrid_wind, analysis/wind2020, preprocessing
and scripts/check_slurm_partition.sh. Compute window.sha256 in its
parent, retaining the hybrid-bdfb2e0 prefix on all paths. Move
it into the directory and stage the snapshot below the remote
scratch project root. The launcher checks this manifest and
the f65469e dependencies from that root.

```bash
find hybrid-bdfb2e0 -type f -print0 | xargs -0 shasum -a 256 |
    LC_ALL=C sort > window.sha256
mv window.sha256 hybrid-bdfb2e0/
```

After verifying the R&D cluster and usage, submit from the
remote snapshot. BEGIN, STATIONS_SHA, EXPECTED_COUNTS and
TEST_SITES come from the corresponding date. Use direction-stop
on 8 January first and check that the job has only a partial
wind file, two sealed station maps and no final publication.
Use the resulting job ID only for direction-resume on that
date. For 9 January use direction-fresh on each partition.

```bash
rev=bdfb2e0d71ff788ed0d63596a8e694054572142c
manifest=ea7f28c47486aeb39fe8aae0b7f037cd40c6615f10293d2d63bfae2390ef0b67
cd "$SCRATCH/icon_hicar/hybrid-bdfb2e0"
prior=()
if [[ $MODE == direction-resume ]]; then prior=("$STOP_JOB"); fi
part=normal-shared
gpu=(--gres=gpu:1)
# CPU comparison only
# part=pp-long
# gpu=()
bash scripts/check_slurm_partition.sh "$part" >/dev/null &&
sbatch -p "$part" "${gpu[@]}" -N1 -n1 -c8 --mem=42G --time=00:18:00 \
  --no-requeue --parsable -o "$PWD/day-%j.log" "$PWD/hybrid_wind/stream_day.sh" \
  "$rev" "$manifest" "$BEGIN" "$STATIONS_SHA" "$EXPECTED_COUNTS" \
  "$TEST_SITES" "$MODE" "${prior[@]}"
```

Check all five station fields against 6036229/30 after
wind file close. The GPU launcher permits wind differences
up to 1e−5 m/s and absolute flux residuals up to 1e−9 kg m⁻² s⁻¹.
All ten remaining variables and both packed limits must match
exactly. The CPU launcher compares all 14 variables exactly.
Use the same private directional_stream_v1/job-JOB namespace
as the earlier tests. Never append these repeats to the archive.

For independent durable readback stage 878795d with the same
files using the driver.sha256 procedure of the station tests,
with paths relative to REPO_ROOT. Set COORDINATOR_COMMIT,
HICAR_COMMIT and DRIVER_SHA for this reader. Keep rev and manifest
from the producer. Submit coupled_audit.sbatch on pp-long after
the live partition check with two CPUs. Supply "$rev" "$manifest"
followed by the fresh CPU job alone (6036431), or both GPU
jobs in date order (6036434 and 6036435). See [coupled timings](terrain_calibration.md#sharing-one-gpu-between-inference-and-projection).

### Four simultaneous directional replays

Use [the coupled GPU driver](#coupled-station-and-wind-replay-on-one-gpu)
at bdfb2e0 and HICAR 0294a983. Submit four independent direction-fresh
jobs on normal-shared in order 8, 9, 8, 9 January 2019 with one GPU
and eight CPUs each. Recheck the partition before each submission.
Record node and GPU placement with `scontrol show job -dd JOB` while
running. For each consecutive pair run the 878795d durable reader
above on pp-long, with both jobs required to have succeeded.

For timing, collect the following metadata from the remote project
scratch directory in a private local folder. Set ids to the four
comma-separated job IDs, and j to each job in turn. Save the
accounting output as jobs. Concatenate stat output as times.
Copy each day-JOB.log and the selected inference lines as
weather-JOB.log. Run the calculation locally with fa4ef01 on
PYTHONPATH.

```bash
TZ=UTC sacct -X -j "$ids" -nP -o JobID,Partition,State,ExitCode,NodeList,Start,End,ElapsedRaw,AllocTRES%85
# For each j
stat -c '%Y %n' hybrid/block-$j/2019*T*.npz.ready data/cycle-$j/maps/*.npz.ready data/cycle-$j/candidate.sha256 hybrid/block-$j/target.npz.ready
LC_ALL=C grep -aE '^GP substeps | GP mean max seconds | prep GP taper features trees store seconds ' "hybrid/block-$j/weather.log"
# Local after transfer
python3 -m hybrid_wind.stream_capacity .
```

Report rates only with the two passed readbacks. Compare the two
GPU wind and limit digests for each date. At da07b3b use the
same coupled_audit.sbatch with the updated reader manifest. Pass
the production revision and manifest as before and all four
jobs in submission order. This compares raw NetCDF arrays and
variable metadata for the two runs of each date.
The [four-way test](terrain_calibration.md#four-simultaneous-directional-replays)
repeated two dates to distinguish throughput from run-to-run variation.

### Streaming the directional targets

The CPU reference test at 2a1b371 is limited to 8 and 9 January
2019. It uses the [live station replay](#replay-with-live-station-analysis)
launcher on eight pp-long CPUs. Keep the weather and wind
preparation snapshot at 27e992e, HICAR at 0294a983, the annual
calibration in hybrid-f65469e and trees in hybrid-bf5839f.
The solver and the two-target reader come from 2a1b371.
Generate the station arguments with window_plan.request
separately for each date. Use the committed sources and a
verified window.sha256. The manifest of this experiment also
checks the non-code files in the current snapshot.

Run the first date in direction-stop mode. This prepares the
whole day of weather but reads only the first three direct
wind endpoints. It stops before the third station calculation.
Check the terminal Slurm state, both packed bounds, 14 wind
variables and the absence of a completed product before
launching direction-resume with the completed job ID. Use
direction-fresh for the second date with no restart argument.

```bash
rev=2a1b37129ceb5843d0620fc6c3ed4a95eac7ba98
manifest=319ceb03c7d31116809314b0e710296fa095b89f11aa0028171524a8024a8e95
cd "$SCRATCH/icon_hicar/hybrid-${rev:0:7}"
prior=()
if [[ $MODE == direction-resume ]]; then prior=("$STOP_JOB"); fi
bash scripts/check_slurm_partition.sh pp-long >/dev/null &&
sbatch -p pp-long --nodes=1 --ntasks=1 --cpus-per-task=8 \
  --mem=42G --time=00:35:00 --no-requeue --parsable -o "$PWD/day-%j.log" \
  "$PWD/hybrid_wind/stream_day.sh" "$rev" "$manifest" \
  "$BEGIN" "$STATIONS_SHA" "$EXPECTED_COUNTS" "$TEST_SITES" "$MODE" "${prior[@]}"
```

The cycle and block directories are always new. The restart
uses the closed predictors and the saved five-field checkpoints,
then repeats wind processing from midnight. Each checkpoint
supplies the GP speed and the directional speed to the bounded
update. The separate statistical centre and percentiles are
used to pack the intervals. Both finished products must be
present with a checked pair.json.ready before downstream use.

For 10 January set BEGIN=2019-01-10T00 and MODE=direction-pilot.
Use the same submission above with these replacements before
changing to the driver directory.

```bash
rev=4313d4ad279bc24d1536b47ab3e1aeef9978ab8e
manifest=7f16b733c24daa91942d8e0970ea27323e9f6cb7d6a8ae6f7aaf5e63047ff99b
```

This derives the checkpoint identity from the closed predictors.
The producer records the packed grid hashes for subsequent
readback. Only the first two days have prior reference winds
and interval hashes. Keep all three days under directional_stream_v1
in the durable hybrid_wind directory, separate from the archive.

Use independent pp-long allocations with the standard verified
Python environment and snapshots below. Set `s=$SCRATCH/icon_hicar`
and point `p` to the durable directional_stream_v1 directory.
Run from fresh scratch directories after the relevant producers
succeed. The first check uses only durable products and the
two reference hashes in the audit code.

```bash
# 43a92b6, two CPUs, revision and manifest of the 8–9 January producers
python -m hybrid_wind.corridor_stream_audit "$p/job-6036229" "$p/job-6036230" \
  2a1b37129ceb5843d0620fc6c3ed4a95eac7ba98 \
  319ceb03c7d31116809314b0e710296fa095b89f11aa0028171524a8024a8e95
# 7d5faf6, four CPUs, tree and grid environment as for the directional patches
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 NUMBA_NUM_THREADS=4
export TREE_FILE="$s/hybrid-bf5839f/trees.npz"
python -m hybrid_wind.corridor_stream_sites "$s" "$p" 6036230 6036239
```

The second check needs both original weather cycles and target
files to reconstruct the cheap controls at the 48 test cells.
Transfer the two dated NPZ files with ready markers and verified
checksums. With 46e1f90, run the following locally in an empty
directory. Use absolute paths for the local hybrid data and
the extracted station files. The scorer checks the previous
9 January results before writing scores, pairs, sites and limits
as CSV tables.

```bash
python3 -m hybrid_wind.corridor_stream_score "$LOCAL_HYBRID" "$EXTRACTED"
```

### Eight seasonal CPU pilots

At 28f8372 use the [directional pilot](#streaming-the-directional-targets)
with mode `direction-pilot`, HICAR 0294a983 and the same preparation,
calibration and tree pins. The producer window manifest SHA-256 is
`3c3ffbfe3d73aebe17e7b8c6d9f6ebf4d0dbdf59ff6b305fe0636366d7274e4e`.
Use `season_sample.WAVES` in order, one fresh national day per job.
Use the station arguments from `window_plan.request` for each day.
The first four jobs shared a CPU host. The second four each requested
a distinct idle pp-long host. Neither group required exclusive access.

Use 5c30018 for the independent checks, with driver.sha256 digest
`fad449977ea63ba49b2f30085ab474abdd50046b0ef926a788d68909066adc84`.
Export REPO_ROOT, COORDINATOR_COMMIT, DRIVER_SHA and HICAR_COMMIT
for this reader. From its root, after checking pp-long, submit
`hybrid_wind/season_read.sbatch` with an afterok dependency on
the producer. Pass its day (YYYY-MM-DD), job ID, station digest
and expected counts. Check terminal states, the sources file
and both extract digests before scoring. Keep each day's NPZ,
marker and SHA-256 file in a private local directory and the
corresponding reconstruction files in its trace subdirectory.

For each group, collect jobs, times, day and weather logs as for
[the GPU capacity test](#four-simultaneous-directional-replays).
Use 42f92e0 for timing, c2ac122 for scoring and bb61413 for the
sampling backtest. Use separate output directories with each
snapshot on PYTHONPATH. Set H to the local hybrid data root.

```bash
python3 -m hybrid_wind.season_capacity "$GROUP_LOGS" "$GROUP"  # first or second
python3 -m hybrid_wind.season_score "$H" "$EXTRACTS" both
python3 -m hybrid_wind.season_sampling "$H"
```

The [results](terrain_calibration.md#eight-additional-days-in-2019)
are conditional on these dates. Keep them separate from both the
original 47-day comparison and the historical pilot.

### Monthly verification sample

Follow the [eight pilot procedure](#eight-seasonal-cpu-pilots).
Use the four batches in `season_sample.EXTENSION` at 019a298
with window digest
`0b188a7b5ca32f5b94af8246e103b1c9c28e6cd6b10bf3d068499d59547dbe17`.
The reader at 4cd6bff uses driver digest
`8b8e4e5831fbd5936cf63c8d0e04960c3bba3b9298c375676adbaee20b6bf70a`.
Each producer uses eight pp-long CPUs, each reader four. Bind
each reader to its own producer and each subsequent batch to
success of all four preceding readers. Use fresh job paths
and the original HICAR pin 0294a983. Keep the 2019 validation
network and the original bounded directional model unchanged.

With 401498b on PYTHONPATH and one BLAS thread, run each command
in an empty output directory. Use the combined seasonal folder
including trace files. Use batch1 through batch4 in place of
monthly for preliminary checks. For the 24-day analysis pass
the output sample from the monthly score after confirming the
extracts against their readbacks.

```bash
python3 -m hybrid_wind.monthly_control "$H"
python3 -m hybrid_wind.season_score "$H" "$H/season-results" monthly
python3 -m hybrid_wind.monthly_estimates "$H" "$SAMPLE" "$SAMPLE_SHA"
```

The audited monthly sample SHA-256 is
`6b6e32eadb0fbfa8a235de947067181d9e8af2dcf1fba68150bf649affef12b9`.
Use `python3 -m hybrid_wind.monthly_overlap "$H" full` to compare
the five dates in both projected trials. With 4700267 run
`python3 -m hybrid_wind.monthly_sensitivity "$H" "$SAMPLE"` for
the three full-year controls and all one-day-per-month subsets.
The [mast sampling](#terrain-transfer-and-mast-sampling) and
[vector controls](#vector-controls-at-standard-masts) use this same
verified sample.

The [estimation method](terrain_calibration.md#two-days-per-month-in-2019)
uses the grid winds only on the sampled dates. Keep the sampled
scores separate from the reporting-weighted estimates.

### Continuous January verification

Use the [independent reader procedure](#eight-seasonal-cpu-pilots)
and HICAR 0294a983. At f4b2eb5 use the six days in
`season_sample.OPENING` in two groups, 1–3 then 5–7 January.
Call `window_plan.request(H, start, 1, opening=True)` for each.
Keep the original 24 dates fixed. Use the CPU `direction-pilot`
with one producer per host. Producer manifest and reader pins are
`season_read.FIRST_WEEK` and `season_cost.READERS[FIRST_WEEK]`.
Use reader 857646f. Check the opening four days before extending.

Collect the sealed extracts as for monthly verification in
`$H/opening-results`. Retain the reader sources under season-JOB,
the per-day boundary JSON files and matching ready markers. The
3 January reader also checks the archived 4 January pair. Reuse
the original sealed 4 January station and trace files from
season-results. To add 8–10 January, use the exact producer jobs
in `season_read.ARCHIVED`, the original window station arguments
and reader 6672222 with driver SHA-256
`8cabf61c62c702134e29a3152ef847175ff9eaed98be487134ab319e6bfaba28`.
These jobs only read existing products.

At 041a755 run each command locally from its own empty output
directory with the pinned source on PYTHONPATH. Use the CPU log
procedure for the six fresh days only. Set TEN to sample.npz
from mode ten and SHA to its verified digest.

```bash
python3 -m hybrid_wind.season_score "$H" "$H/opening-results" ten
python3 -m hybrid_wind.season_cost "$H" "$LOGS" week
python3 -m hybrid_wind.monthly_overlap "$H" week
python3 -m hybrid_wind.direction_warning "$H" "$TEN" "$SHA"
```

Use `opening` or `week` with season_score for 4 or 7 days.
The original 47-day series does not cover the last two days
of the ten-day interval. For the optional one-day direction
warning use `direction_mask.sbatch` like the reader, with
driver 041a755 and driver digest
`2f8aa268708d77dd3a7d47e2e83ab01757ee9044c74981b429f632f5e13816a6`.
Pass the date, producer, reader and site SHA-256. Job 6037143
used 2019-01-08, 6036229, 6037139 and
`81e2d2f6e28b971f671965328ceb6f5494669737a6b48d36d6b6346720c559ed`.
Use `daily.sealed` on the mask job folder and stem direction.
Decode little_endian_bits with `np.unpackbits` along the last
axis and bitorder set to little. The grid follows increasing
LV95 northing and easting. The pilot digest was
`2bfa53a1b5ec53bf68761f96ee81a023ae8b62bb245933a41e603e0a1bba9230`.

### Completing January 2019

Use the [continuous procedure](#continuous-january-verification) with
the same HICAR pin 0294a983 and pp-long CPU allocations. Use
`window_plan.build` at f5df63c for hybrid-f5df63c. The manifest hash
is `b17d1a15b6ca3eb5247993a12366367d23ed3c309e38485735149b503e2c7803`.
For each new date use `window_plan.request(H, start, 1)` and
direction-pilot on a separate idle host. Use season_read.sbatch
from cdd79cb with driver manifest
`e91327cc1bbb9be8897f7525905da0b9e48af7ff909983829ef0c60db3fba374`.
Submit each reader afterok with the same station SHA and counts
as its producer. Check the partition before every submission.

| January dates | Producers | Readers | Continuous score mode |
|---|---|---|---|
| 11–14 | 6037223–26 | 6037227–30 | half |
| 16–23 | 6037243–50 | 6037251–58 | through23 |
| 24–31 | 6037268–75 | 6037276–83 | january |

Check each group before extending. In `$H/winter-results` reuse the
station files, traces, checksums and ready markers from the first ten
days and the monthly 15 January draw. Use the first ten boundary
records from opening-results. Reader 6037230 also reads both archived
products of 6036610 and writes the 15 January boundary. Add the
remaining extracts, boundary files and season-JOB/sources as for
the first week. Include only the fresh producer and reader pairs
in the [cost inputs](#accounting-for-national-pilots) for each mode.

At 1a4ef11 use the pinned source on PYTHONPATH, single-threaded
BLAS and a new private output directory per mode. Set H and LOGS
to absolute paths. Run full_months only for complete calendar months.

```sh
python3 -m hybrid_wind.season_cost "$H" "$LOGS" "$MODE"
python3 -m hybrid_wind.season_score "$H" "$H/winter-results" "$MODE"
SHA=$(shasum -a 256 sample.npz | cut -d' ' -f1)
python3 -m hybrid_wind.winter_estimates "$H" sample.npz "$SHA" "$MODE"
if [ "$MODE" = january ]; then
    python3 -m hybrid_wind.full_months "$H" sample.npz "$SHA"
fi
```

The [verified interval](terrain_calibration.md#continuous-verification-through-23-january-2019)
ends at 24 January 00 UTC. The final eight producer and reader
pairs were submitted. Recheck Slurm and retrieve their verified
outputs before scoring the month.

### Recovering the interrupted January readback

Use f2938f0 for local recovery. Keep the original HICAR pin
0294a983. The [January job table](#completing-january-2019) is
fixed in winter_recover.JOBS. This command has no submission or
cancellation path. It requests only the eight remaining pairs
from Slurm for mode january. Missing accounting, an unfinished
job or a connection failure leaves the run unconfirmed. Inspect
the same jobs before deciding how to proceed.

Keep the earlier extracts under opening-results and season-results,
and the cumulative accounting and extracts under cost-data-through23.
Use an absolute H and a new private output directory with the
coordinator snapshot on PYTHONPATH.

```sh
set -e
umask 077
OUT="$PWD/recovered"
python3 -m hybrid_wind.winter_recover "$H" january "$OUT"
test "$(shasum -a 256 "$OUT/logs/jobs.txt" | cut -d' ' -f1)" = "$(cat "$OUT/jobs.ready")"
python3 -m hybrid_wind.season_cost "$OUT" "$OUT/logs" january
python3 -m hybrid_wind.season_score "$H" "$OUT/winter-results" january
SHA=$(shasum -a 256 sample.npz | cut -d' ' -f1)
python3 -m hybrid_wind.winter_estimates "$H" sample.npz "$SHA" january
python3 -m hybrid_wind.full_months "$H" sample.npz "$SHA"
```

For an offline replay of the first 15 or 23 days, use mode half
or through23 in the first four Python commands and add
`--local "$H/cost-data-$MODE"` to winter_recover. Omit full_months.
Each replay checks the producer and reader identity, allocation,
station calendar, product and extract hashes, mass residual and
midnight joins before publishing the recovered directory. A
failed transfer can be retried with the same missing destination.

Both replays reproduced sample.npz and all ten CSV tables byte
for byte. In a separate local simulation of the 16–23 January
transfer, truncating the tar stream and flipping one byte in
the 20 January station extract each left no published directory.
A subsequent intact transfer reproduced all 210 files including
the marker. These checks use archived inputs. Retrieval of the
24–31 January jobs still requires Balfrin connectivity.

### Annual station selection

At b21f4e6 use the pinned samples from terrain_support.SAMPLES,
station forecasts from corridor-transfer-8893511 and the original
grid in sek2020. In a fresh private directory with the source on
PYTHONPATH and H the absolute hybrid data root run
`python3 -m hybrid_wind.annual_population "$H"`. Check contrasts.csv
for each full-year control, sites.csv for the dated blend, composition.csv
for the ordered change in model error gaps and valleys.csv for
observed strong winds retained at each stage. See the
[station selection results](terrain_calibration.md#how-much-does-annual-station-selection-change-the-comparison).
The two annual national samples remain fixed at 24 days each.

### Matched 2023 replication

Run `python3 -m hybrid_wind.matched_changes "$H"` from d0f5e33 in
an empty directory with the source on PYTHONPATH and single-threaded
BLAS. The file `annual.csv` gives matched point scores,
`changes.csv` and `site_changes.csv` give errors in 2023 minus
2019 means, and `sampling.csv` checks how often the sampled target
beats each complete benchmark. See [the paired analysis](terrain_calibration.md#matched-annual-changes-in-2019-and-2023).

Use the 2019 CPU protocol with producer 1bbd54a, reader 89f8d61
and HICAR 0294a983. Restrict `direction-pilot` to the 2023 dates
in `season_sample.REPLICATION`, with counts and station hashes from
`window_plan.request(H, start, 1, replication=True)`. Keep all
fit, projection and uncertainty parameters fixed. Check 4 January
before submitting further dates. Read the two sealed station extracts
per day into a separate folder with a trace subdirectory. With 0694cd5
or later run the score below, using `replica` only after verification
of all 24 dates.

```bash
python3 -m hybrid_wind.season_score "$H" "$H/replica-results" replica_pilot
```

The [4 January check](terrain_calibration.md#first-day-of-the-matched-2023-sample)
used 638 s for production and 102 s for independent reading.
Use `replica_batch1` through `replica_batch6` to score each
four-date group in `season_sample.REPLICA_BATCHES`. The first
group includes the January pilot. Reuse its checked extract.

The scorer reproduced all five monthly 2019 CSVs and the original
sample digest exactly. With both samples independently checked,
pass the 2019 sample, 2023 sample and verified 2023 SHA-256 as three
additional arguments to `matched_changes` for estimates of the change
in projected and gridded blend means. The common coverage restriction
and calendar draw apply to both years.

At 5a22228 or later, use separate output directories for each
comparison. For the [first eight days](terrain_calibration.md#eight-matched-dates-across-four-months)
use `replica_eight` for the seasonal scorer, `eight` for
`wind_timescales` and `--replica-eight-days` for `monthly_estimates`.
These cover January, April, July and October only. At 150c7ee
use the corresponding options `replica_sixteen`, `sixteen` and
`--replica-sixteen-days` for [eight months](terrain_calibration.md#sixteen-matched-dates-across-eight-months).
For all 24 days,
set SAMPLE and SAMPLE_SHA to the [verified 2023 sample](terrain_calibration.md#verified-24-day-replication-in-2023)
and its digest. Use `replica` in the seasonal scorer and `all` in
`wind_timescales`. In separate output directories, run
`python3 -m hybrid_wind.vector_period "$H" "$SAMPLE" "$SAMPLE_SHA"`
and the commands below.

```bash
python3 -m hybrid_wind.monthly_estimates "$H" "$SAMPLE" "$SAMPLE_SHA" --replica
python3 -m hybrid_wind.monthly_sensitivity "$H" "$SAMPLE" "$SAMPLE_SHA"
```

The two missing hours at the end of 2023 reduce December completeness
and receive zero weight in errors. The qualifying 31 stations can differ
between years. Use `matched_changes` to evaluate changes at common sites.

### Recovering an interior forcing endpoint

Use `endpoint_recovery.sbatch` at 905824f with HICAR 0294a983 on
eight pp-long CPUs. Stage the same verified driver layout as
`atlas_projection.sbatch`, setting REPO_ROOT, COORDINATOR_COMMIT,
HICAR_COMMIT and DRIVER_SHA. The driver manifest digest for this
test was
`a927532d3da6c4a3764914226a28f5b77a144f58c9aa232b572930d6ef492859`.
Use a new scratch attempt with the retained inputs and private
wind and limits pair from 6036876. No forecast is published.

Job 6036972 completed in 134 s. Omitting noon on 24 July 2005
blocked the intervals beginning at 11 and 12 UTC. A fresh FDB
retrieval for 12 and 13 UTC reproduced both endpoint files,
donors and vertical grid. All 25 endpoint digests then matched.
With the original station checkpoints, the two national solves
reproduced the three surface fields, both packed limits and
mass residuals exactly. Maximum residuals were 5.63 × 10⁻¹⁴
and 6.13 × 10⁻¹⁴. The check uses the previous receipt as a
reference. It does not recover permanently missing archive
data, infer new source identities or test a joint loss of
forcing and station checkpoints.

### Day with the fewest reporting stations

Use `window_plan.minimum_request(H)` from 727a1ca with HICAR 0294a983.
It checks the complete daily calendar and returns the 48 excluded
station IDs and the date, monthly package digest and 24 hourly counts.
Use the [seasonal CPU procedure](#eight-seasonal-cpu-pilots) for
24 July 2005 only. Stage the checked July station package by digest.
Pass the returned arguments to `stream_day.sh` with `direction-pilot`.
The 48 IDs specify extraction locations even when no instrument reported.
Keep this day separate from both annual draws and the historical
release. The producer digest is
`b1fa33dcbb9f8563b385cea25d04fd5a24c7b23ff962269edbf7cfbb2bcdd3cf`.

Use reader 588f697 with driver digest
`2c78fd72f0f19d863ea2d1c6e4f49ebfe1a76bf2047d9007009f6e0ce59b1331`
and the same counts and monthly digest in `season_read.sbatch`.
Check the sources and both sealed extracts, then store them under
`$H/low-results` as for the [matched sample](#matched-2023-replication).
Use the [dated panel](#dated-verification-and-input-audits) to
verify each reported location in the correct 250 m cell. At b5f05bf
or later run in a fresh directory with one BLAS thread.

```bash
python3 -m hybrid_wind.sparse_day "$H" "$H/low-results"
```

### Accounting for national pilots

At a51bb9f, keep each reader's `season-JOB/sources` next to the
verified station and trace extracts. For one sample at a time
obtain the producer and reader IDs from those files and folder
names. Save UTC allocation records as `jobs.txt` under LOGS.

```bash
TZ=UTC sacct -X -j "$IDS" -Pn -o JobID,State,Partition,ExitCode,ElapsedRaw,AllocCPUS,NodeList,AllocTRES,Start,End
```

Copy only the corresponding reader logs into LOGS, preserving the
`net-driver-REV` subdirectories from project scratch. Run locally
in an empty directory with the pinned sources on PYTHONPATH.

```bash
python3 -m hybrid_wind.season_cost "$H" "$LOGS" 2019
```

Use `eight` for the first eight matched 2023 dates, `2023` for
all 24, or `minimum` for the stress test. The [cost comparison](terrain_calibration.md#national-cpu-cost-including-readback)
uses elapsed seconds times allocated CPUs. Overlap counts include
only producers in that sample on the same node.

### Vector controls at standard masts

Use 28887ad with the [monthly sample](#monthly-verification-sample),
the stored annual point, weather and vector archives, 2020
annual-context, the three HICAR and transfer control dates and
turning-6034114 and turning-6034118. Use one BLAS thread. Set
SAMPLE to the verified sample.npz path and SAMPLE_SHA to its
audited SHA-256. Each module writes into a separate fresh
directory. For the 16-day sample use the [eight-month digest](terrain_calibration.md#first-sixteen-verified-days).
All other supplied samples must cover the full 24-day design.

```bash
python3 -m hybrid_wind.monthly_vectors "$H" "$SAMPLE" "$SAMPLE_SHA"
python3 -m hybrid_wind.monthly_turn "$H" "$SAMPLE" "$SAMPLE_SHA"
python3 -m hybrid_wind.vector_period "$H" "$SAMPLE" "$SAMPLE_SHA"
```

Use contrasts.csv and lengths.csv from monthly_vectors for
all sampled hours. In monthly_turn the linear trend needs
adjacent hours, so years.csv and contrasts.csv exclude the
endpoints. Use year_lengths.csv for all available point
vectors. The period estimates compare represented months
at fixed stations, with day sampling errors separate from
the [spatial comparisons](terrain_calibration.md#vector-skill-at-standard-masts).

### Separating wind errors by timescale

At 37641aa use the same single-threaded environment and checked
24-day 2019 sample as above. Run in a fresh directory.

```bash
python3 -m hybrid_wind.wind_timescales "$H" "$SAMPLE"
```

For the matched comparison append the 2023 sample path, audited
SHA-256 and batch number (1–6) or `all` for all 24 dates. The
paired rows use only common sites and calendar hours with valid
reports in both years. Keep speed and vector masks separate.
See [the error decomposition](terrain_calibration.md#error-by-timescale-and-mast-exposure).
Use `vector_period` from 39ae3a1 or later to reproduce the
one-day-per-month sensitivity checks in `subsets.csv`. The
2023 annual calculation requires the complete 24-date sample
and leaves the final two excluded hours missing.

### Diagnosing terrain effects on station means

Use the archived point predictions at 8893511, both groups
of [seasonal extracts](#eight-seasonal-cpu-pilots) and the
combined sample produced at c2ac122. Keep sample.npz and
its marker in `$H/season-comparison-c2ac122/both`, the
extracts in `$H/season-results` and the January control traces
in `$H/corridor-6036339`. The terrain swap uses the frozen
station GP, archived 2020 weather and reports, and the national
terrain in `$H/withhold-97fcc84/grid.npz`. With snapshot
0376086 on PYTHONPATH, run each module from a separate empty
directory. Run the terrain pilot before the year. Use one
BLAS thread. No cluster allocation or new forecast is needed.

```bash
python3 -m hybrid_wind.season_budget "$H"
python3 -m hybrid_wind.season_attribution "$H"
python3 -m hybrid_wind.prominence_screen "$H"
python3 -m hybrid_wind.terrain_swap "$H" pilot
python3 -m hybrid_wind.terrain_swap "$H" year
```

Use components.csv for the available-hour comparison and
persistence.csv for the common calendar. The paired daily
contrasts in period.csv and attribution.csv cover only four
months. See the [results and limitations](terrain_calibration.md#which-part-of-the-speed-distribution-changes-the-mean).

### Fixed HICAR exposure

Use the archived 2020 native and 1 km HICAR wind statistics and
the REA-L annual atlas in `$H/../sek2020` with the existing
[flow inputs](#flow-relative-to-the-terrain) and verified seasonal
station extracts. Use single-threaded numerical libraries and a
separate fresh output directory per command. For the [point comparison](terrain_calibration.md#does-the-2020-hicar-wind-climatology-transfer)
use ef86a1f and for the [250 m replay](terrain_calibration.md#static-hicar-adjustment-at-250-m)
use 7a8bb89 or 4562e9b. Replace `twelve` with `full` only after
all 24 matched 2023 dates are verified.

```bash
python3 -m hybrid_wind.hicar_exposure "$H" development
python3 -m hybrid_wind.hicar_exposure "$H" transfer
python3 -m hybrid_wind.hicar_atlas "$H" twelve
```

For the pressure solve use source 4562e9b, HICAR 0294a983 and the
[network trial setup](#testing-network-adjustments-in-other-years).
Use driver digest
`ae012751d8202db66f81af45c674d9ee4527432f1bb2f510c1ed48eab6eb8ee2`.
Retain `sek2020_v1`, the archived national outputs, the original
cycle, station targets and forcing endpoints for each day, and
the independent station readbacks. On pp-long with eight CPUs
use `atlas_projection.sbatch 2023-01-04`. Require agreement with
all three archived wind fields and the mass residual before further
cases. Each job checks one hour from 12 to 13 UTC. Retrieve
`sources`, `sample.npz`, `sample.npz.ready` and `sample.sha256` from
the job's `hybrid/atlas-project-JOB` directory. At d107c95 run
`python3 -m hybrid_wind.atlas_projection_score "$H" "$JAN"`
with JAN pointing to the pilot directory. For four seasons append
directories for 19 April, 22 July and 27 October in that order.

### Within-cell terrain experiments

Use the same driver packaging and exported identity variables
as the [seasonal reader](#eight-seasonal-cpu-pilots) with a fresh
live check of pp-short. Use HICAR 0294a983 throughout.
`subcell_extract.sbatch` at b892e60 uses the February 2019
station coordinates and SEK terrain. Retain the verified
patch and marker under `$H/terrain-6036595`. In addition to
the terrain-swap inputs use the original seasonal extracts,
the January samples in corridor-6036246, the patch controls
in corridor-6036027 and the three national replays checked
by corridor_national_score.

Run `subcell_pilot.sbatch` with one of the following arguments.
Each run reads the original weather, verifies both centre
targets and publishes only the 25 targets per station and
hour. Stage each job's NPZ files, markers and samples.sha256
in `$H/subcell-JOB` and check their hashes before use.

| Argument | Revision | Job | Cases |
|---|---|---:|---|
| pilot | 49cbe6d | 6036597 | 5 Feb 2019 |
| rest | 49cbe6d | 6036598 | Seven seasonal days |
| storm | e8963a9 | 6036599 | 9–10 Jan 2019 |
| controls | fcfbe40 | 6036601 | Feb and Jul 2020, Jan 2023 |

With 71b161d on PYTHONPATH, use one BLAS thread and a fresh
output directory per analysis. The first two commands use
the fixed station weather. The last two evaluate the existing
projected wind with grid weather. The source and result hashes
are pinned for the archived runs. New runs require independently
checking their identities before updating those pins.

```bash
python3 -m hybrid_wind.subcell "$H" pilot
python3 -m hybrid_wind.subcell "$H" year
python3 -m hybrid_wind.subcell_score "$H"
python3 -m hybrid_wind.subcell_cases "$H"
```

See [station results](terrain_calibration.md#sampling-the-wind-inside-a-250-m-cell)
for the limits on interpreting the location adjustment.

### Strong-wind diagnostics for the directional pilot

Use the [streaming setup](#streaming-the-directional-targets)
above. Job 6036339 used 5f68801, HICAR 0294a983 and four pp-long
CPUs with HICARPREP_RBF_THREADS and NUMBA_NUM_THREADS set to two.
Keep the verified 6036246 station files, 6036230 and 6036239
block directories and their stored products. In fresh scratch run

```bash
for day in 2019-01-10 2019-01-09; do
  python -m hybrid_wind.corridor_stages "$s" "$p" "$day" || exit 1
done
```

Check both full remaps per day. Transfer the two dated NPZ
files, ready markers and checked SHA-256 sidecars to
corridor-6036339 under H. Use the [point setup](#flow-relative-to-the-terrain)
locally, including the earlier control and 10 km comparisons.
Use one fresh directory per command below. The first three
used c31ebb2. Keep the third directory as event-transfer-c31ebb2
under H. The last command at af5528f also reads point_year-6034856
and point_year-6034857. Repeating the first three with af5528f
reproduced the two stage tables, annual predictions and score
tables byte for byte.

```bash
python3 -m hybrid_wind.corridor_stage_score "$H" "$H/corridor-6036339"
python3 -m hybrid_wind.corridor_events "$H" development
python3 -m hybrid_wind.corridor_events "$H" transfer
python3 -m hybrid_wind.corridor_events "$H" buffer
```

See the [stage comparisons](terrain_calibration.md#where-the-strong-winds-were-lost)
and [annual probability results](terrain_calibration.md#estimating-strong-wind-probability-directly).
The classifier estimates event probabilities at points. No
production model or forecast limits change.

### Exposure and reporting sensitivity

Run locally using the [point setup](#flow-relative-to-the-terrain)
and the original and buffered [event controls](#strong-wind-diagnostics-for-the-directional-pilot).
Use scikit-learn 1.9.0 with single-thread numerical libraries,
the same 2020 calibration and the original 48 test sites.
Keep the event directories under H as event-development-c31ebb2,
event-transfer-c31ebb2 and event-buffer-af5528f. Use an empty
private directory for each mode of the first command. At a623b4f
run pilot, development, transfer and buffer in that order,
saving each directory as mast-MODE-a623b4f under H. The first
quarter must reproduce the reference speed and probability.

```bash
python3 -m hybrid_wind.corridor_exposure "$H" "$MODE"
# f27be6d, separate working directories
python3 -m hybrid_wind.corridor_exposure_score "$H"
python3 -m hybrid_wind.corridor_exposure_sparse "$H"
# bd72c6c, restricted verification subsets
python3 -m hybrid_wind.corridor_mast_score "$H"
```

The scorer checks the quarterly pilot against the annual file.
The sparse experiment checks every dense prediction before
changing the GP network. Retain early.npz and its ready marker
under mast-sparse-f27be6d. With the same frozen 2020 weather,
network20-ba07284, network-width-1fbb78a, corridor-trees-304f6f7
and the calendar-0494f83 monthly packages, run the following.
Keep both station tests at 3346016 together. The year checks
the first 24 hours against the pilot.

```bash
python3 -m hybrid_wind.corridor_station_effect "$H" pilot
python3 -m hybrid_wind.corridor_station_effect "$H" year
# 66493c0, fresh directory
python3 -m hybrid_wind.corridor_history_effect "$H"
```

The final command checks the complete reporting calendar and
replays the 2005 and 2020 controls before the other masks.
history.npz stores annual means by reporting year, method
(GP, dated blend, directional target) and site. The weather
year stays fixed. Use sites.csv for changes and years.csv for
matched report counts. See [exposure](terrain_calibration.md#exposure-network-composition-and-sensor-height)
and [reporting changes](terrain_calibration.md#twenty-reporting-networks-under-fixed-weather).

### Testing network adjustments in other years

For the [transfer and matched change tests](terrain_calibration.md#reporting-changes-under-different-weather)
use the same point setup, thread limits and H as above. At
052f5f9 stage a private git archive of hybrid_wind, analysis/wind2020,
preprocessing and scripts/check_slurm_partition.sh on Balfrin.
Create driver.sha256 over those files relative to that directory.
Export REPO_ROOT pointing to this snapshot, DRIVER_SHA as the
SHA-256 of driver.sha256, and full COORDINATOR_COMMIT and
HICAR_COMMIT for 052f5f9 and 0294a983. Use the existing 27e992e
model, 0ca3ede archive mask, db4cad5 station inputs and the
6033949 and 6034530 point samples under the project scratch root.
Confirm cluster role and check pp-long before each submission.
Set job paths to the snapshot as for other private point jobs.

Run network_transfer.sbatch with argument pilot (6036341). After
a successful pilot, pass year and the absolute path to the pilot
net-transfer-6036341 directory (6036343). Retrieve the sealed annual
outputs and sources as net-transfer-6036343 under H. Check both
SHA-256 files. Locally run each command from a fresh directory.

```bash
# 19c7735, retain as fixed-mask-19c7735
python3 -m hybrid_wind.corridor_history_effect "$H" fixed
# d958877, retain as network-calibration-d958877
python3 -m hybrid_wind.network_transfer_score "$H"
# 626e65f, retain as network-change-626e65f
python3 -m hybrid_wind.network_change "$H"
```

The fixed replay also uses report-sensitivity-3346016/year.npz
in the scoring step. Compare sites.csv from the fixed and
unrestricted histories. Use scores.csv for the hourly transfer
and stations.csv for the 2023 minus 2019 differences. In the last
changes.csv, dated and expansion prefixes indicate which reference
was subtracted. The 2020 multipliers are diagnostics for the point
predictions only. No published winds or interval estimates change.

### Network changes through mass projection

Use 3a23a4d and HICAR 0294a983 for the national sensitivity
test on eight Balfrin pp-long CPUs. Use the same driver setup
and manifest procedure as for [network transfer](#testing-network-adjustments-in-other-years),
including the scripts/check_slurm_partition.sh live check. Use
the retained three directional references 6036131, 6036133 and
6036047, their parent weather and forcing blocks, and the original
private 9 January holdout directory. The launcher enables the
compact rim and four inference threads. It uses the existing
station archive mask in hybrid-0ca3ede, tree table in hybrid-bf5839f
and annual interval calibration in hybrid-f65469e.

Pass the date, zero-based first UTC interval and length to
network_projection.sbatch. Start with 2019-01-09 1 1. Require
exact reproduction of both national target grids, all three
wind fields and the mass residual. For each completed job,
copy only sources, sample.npz, sample.npz.ready and sample.sha256
from hybrid/net-project-JOB to its own net-project-JOB under H.
Retain the local driver.sha256 as net-driver-3a23a4d/driver.sha256.
Use e26aaba in a fresh local working directory with the original
national score inputs, the annual net-transfer-6036343 samples
and single-thread numerical libraries.

```bash
python3 -m hybrid_wind.network_projection_score "$H" "$H/net-project-6036360"
```

After the pilot passes, run the three windows below as separate
jobs. Supply their three result directories together to the
same scorer in a fresh directory. The pilot is included in the
first window. Keep it out of the pooled sample.

| Date | Start | Length | Job |
|---|---:|---:|---:|
| 2019-01-09 | 0 | 4 | 6036364 |
| 2019-07-07 | 10 | 4 | 6036365 |
| 2023-01-01 | 0 | 4 | 6036366 |

At 82f6c27 run both checks as follows. Use the annual point
controls described above for the response comparison.

```bash
windows=("$H/net-project-6036364" "$H/net-project-6036365" "$H/net-project-6036366")
python3 -m hybrid_wind.network_projection_score "$H" "${windows[@]}"
python3 -m hybrid_wind.network_projection_response "$H" "$H/net-project-6036360" "${windows[@]}"
```

The second command checks the repeat and writes signed changes
to effects.csv. In grid.csv, adjusted and projected are mean
absolute speed changes before and after mass projection. The
signed column gives the mean signed change after projection.
See [results and limitations](terrain_calibration.md#station-availability-after-mass-projection).

### Timing the last input

Use f813670 locally. Read existing file metadata and Slurm
accounting on Balfrin. The script checks all 25 wind markers
and 24 station maps per day, the producer checksum and the
target ready marker. Run the following from a clean source
snapshot in an empty output directory with the snapshot on
PYTHONPATH. This requires retention of the original scratch
directories and accounting records.

```bash
set -e
ssh -o BatchMode=yes balfrin 'bash -s' > "metadata" <<'REMOTE'
set -e
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
cd "$SCRATCH/icon_hicar"
jobs=6035782,6035783,6035871,6035872,6035710,6035941,6035895,6035896,6035762,6035943,6036230,6036239
sacct -nX -j "$jobs" -o jobid,partition,state,elapsedraw,alloccpus -P
for j in ${jobs//,/ }; do
  state=posterior
  if [[ $j == 6036230 || $j == 6036239 ]]; then state=candidate; fi
  stat -c '%Y %n' hybrid/block-$j/2019*T*.npz.ready data/cycle-$j/maps/*.npz.ready data/cycle-$j/$state.sha256 hybrid/block-$j/target.npz.ready
done
REMOTE
grep '|' "metadata" > "jobs"
grep '^[0-9]* ' "metadata" > "times"
python3 -m hybrid_wind.stream_tail .
```

See [timing interpretation](terrain_calibration.md#how-much-more-can-the-wind-solver-save).
The last two columns give a conservative margin in seconds
and percent of the allocation at fixed producer speeds.

### Uncertainty with missing reports

Follow the [transfer procedure](#testing-network-adjustments-in-other-years)
at fb73a88 with HICAR 0294a983. Retain net-transfer-6036343 for the
exact replay check. Use `network_transfer.sbatch pilot --moments`
(6036869), then `network_transfer.sbatch year --moments "$SCRATCH/icon_hicar/hybrid/net-transfer-6036869"`
(6036870). Check both years' SHA-256 files, source and pilot pins,
then retrieve each directory into H. From separate empty directories
at 3db9747 with one BLAS thread, run the appropriate command.

```bash
python3 -m hybrid_wind.network_limits "$H" "$H/net-transfer-6036869" pilot
python3 -m hybrid_wind.network_limits "$H" "$H/net-transfer-6036870" year
```

The [point results](terrain_calibration.md#speed-uncertainty-when-station-reports-are-missing)
include counts of newly missed and recovered upper-limit events
relative to actual availability in `limits.csv`. Use `changes.csv`
for paired interval score, coverage and width differences.

### Spatial reporting adjustment

Use the annual network inputs and tree snapshots above. Let H
be the absolute path to the local hybrid data. Set PYTHONPATH
to the named source snapshot for each block and run in fresh
directories. The first step tests one day per quarter and the
second verifies their exact reproduction in the annual run.

```bash
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
# 388b68e
mkdir "$H/atlas-388b68e" && cd "$H/atlas-388b68e"
python3 -m hybrid_wind.network_atlas "$H" pilot
python3 -m hybrid_wind.network_atlas "$H" year
# 85be27b
mkdir "$H/scale-fit-85be27b" && cd "$H/scale-fit-85be27b"
python3 -m hybrid_wind.network_scale "$H"
```

The fit writes tuning.csv and scale.npz before evaluating
the held-out predictions. Inspect scores.csv, paired.csv and
sites.csv for the [transfer results](terrain_calibration.md#spatial-transfer-of-the-reporting-adjustment).
