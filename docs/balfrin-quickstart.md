# Run one ICON-HICAR case on MeteoSwiss CSCS

Run two hours from 2020-02-10 00 UTC on the regional Alpine bridge grid at
200 m. Run each block in Bash on the current MeteoSwiss R&D cluster and check
the job succeeds before continuing. The example uses Linard. You need
REA-L-CH1 FDB access and scratch space for the build, input fields, output
and restart.

## Set up the case

```bash
ssh linard
cd "$SCRATCH/icon_hicar/icon_downscaling"
./scripts/bootstrap_externals.sh
export REPO_ROOT="$PWD" HICAR_COORDINATOR_ROOT="$PWD"
. scripts/load_balfrin_site_config.sh
jobs="$REPO_ROOT/case_studies/swiss_200m/scripts"
work=$(mktemp -d "$SCRATCH/icon_hicar/alpine-bridge-20200210.XXXXXX")
export TMPDIR="$work/tmp"
mkdir -p "$TMPDIR"
ulimit -c 0
export REA_FDB_IMAGE=fdb/5.21:v2
```

Use your checkout path in the `cd` command. If you use another R&D cluster,
check `uenv image find fdb` for an installed REA-L image with the `rea-l-ch1`
view and set `REA_FDB_IMAGE` accordingly.

Use this function to check live partition access, submit a job and wait for
it. Slurm writes the logs in the case directory. Check your other jobs with
`squeue --me --array -p pp-short,short,short-shared` before using those queues.
Keep at most two outstanding jobs across them.

```bash
submit() {
  local partition="$1" info groups
  shift
  info=$(scontrol show partition "$partition" -o) || return
  groups=$(sed -n 's/.* AllowGroups=\([^ ]*\).*/\1/p' <<<"$info")
  case ",$groups," in
    *,ALL,*|*,s83,*) ;;
    *) printf 'Partition %s does not allow group s83\n' "$partition" >&2; return 1 ;;
  esac
  sbatch --wait --partition="$partition" --chdir="$work" \
    --output="$work/slurm-%j.out" --error="$work/slurm-%j.err" "$@"
}

export HICAR_PYTHON="$work/venv/bin/python"
submit pp-short --time=00:15:00 --wrap='
  set -e
  [ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
  module use "$USER_ENV_ROOT/modules"
  module load python/3.11.7
  python3 -m venv "$(dirname "$(dirname "$HICAR_PYTHON")")"
  "$HICAR_PYTHON" -m pip install -r "$REPO_ROOT/requirements/balfrin-preemptible.txt" rasterio==1.4.4
'

export HICAR_BUILD_ROOT="$work/build"
HICAR_SOURCE_ROOT="$REPO_ROOT/HICAR" \
HICAR_EXPECTED_COMMIT="$(git rev-parse HEAD:HICAR)" HICAR_BUILD_VARIANT=gpu-nccl \
  submit pp-short "$jobs/build_hicar_balfrin.sbatch"
export HICAR_SUPPORT_DIR="$REPO_ROOT/HICAR/run"
```

If you have a completed build and Python environment, point the variables
at those instead. A new build fetches the Noah-MP, radiation and microphysics
assets into `HICAR/run`. Use a fresh `HICAR_BUILD_ROOT` for a build retry.

## 1. Generate constant fields

Fetch the REA-L terrain for the boundary blend and outer terrain-horizon mesh.
If you already have a REA-L `HSURF` NetCDF with `lat_1` and `lon_1` in degrees
covering the domain and 20.2 km on all sides, set `BOUNDARY_TOPO` to that file
and skip the retrieval.

```bash
export BOUNDARY_TOPO="$work/rea_l_hsurf.nc"
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
submit pp-short --time=00:15:00 --wrap='
  set -e
  printf "%s\n" "retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,date=20200210,time=0000,levtype=sfc,param=500007,step=0" > hsurf.mars
  uenv run --view=rea-l-ch1 "$REA_FDB_IMAGE" -- fdb-read --statistics hsurf.mars hsurf.grib
  uenv run --view=rea-l-ch1 "$REA_FDB_IMAGE" -- python "$REPO_ROOT/scripts/hicarprep.py" \
    decode-icon-terrain --grib hsurf.grib --icon-extpar "$ICON_EXTPAR" \
    --valid-time 2020-02-10T00:00:00Z --output "$BOUNDARY_TOPO"
'
```

Build the target terrain, grid, soil and land cover from the regional domain
JSON. The first run downloads and regrids public terrain and land datasets.
The terrain job adds horizons and sky-view factors.

```bash
export STATIC_DIR="$work/static"
export DOMAIN_CONFIG="$REPO_ROOT/case_studies/alpine_bridge_200m/config/domain.json"
submit pp-long --ntasks=1 --cpus-per-task=8 --mem=128G --time=04:00:00 \
  "$jobs/prepare_static_domain.sh" --execute

submit pp-short --cpus-per-task=4 --time=01:00:00 \
  "$jobs/setup_terrain_radiation_environment_balfrin.sh"
export HICAR_TERRAIN_PYTHON="$SCRATCH/icon_hicar/terrain-radiation-env-v1/bin/python"
export EGM2008_GRID="$SCRATCH/icon_hicar/cache/proj/us_nga_egm08_25.tif"
BASE_STATIC="$STATIC_DIR/domain_static_swiss_200m.nc" \
DRIVING_TOPOGRAPHY="$BOUNDARY_TOPO" TERRAIN_RADIATION_DIR="$STATIC_DIR" \
  submit pp-long --cpus-per-task=16 --mem=64G --time=00:30:00 \
    "$jobs/prepare_terrain_radiation_geometry_balfrin.sbatch"
```

Reuse `static/domain_static_swiss_200m_terrain_radiation.nc` and
`static/domain_external_swiss_200m.nc` for other dates on this grid. See the
[terrain geometry notes](../case_studies/swiss_200m/terrain-radiation.md).

## 2. Generate the initial state

Prepare soil, snow and skin state for the 00 UTC start from REA-L. The job
builds scalar interpolation weights if needed and combines the land state and
constant fields into `domain.nc`.

```bash
export SEGMENT_START=2020-02-10T00:00:00 SEGMENT_END=2020-02-10T02:00:00
export HICAR_RUNTIME_DOMAIN_OUTPUT="$work/domain.nc"
export HICARPREP_RBF_WEIGHTS="$STATIC_DIR/rea_l_weights.nc"
VALID_TIME="$SEGMENT_START" \
HICAR_STATIC_TEMPLATE="$STATIC_DIR/domain_static_swiss_200m_terrain_radiation.nc" \
HICAR_EXTERNAL_PARAMETERS="$STATIC_DIR/domain_external_swiss_200m.nc" \
NOAHMP_TABLE="$HICAR_SUPPORT_DIR/NoahmpTable.TBL" \
  submit pp-short "$jobs/prepare_hicarprep_land_balfrin.sbatch"
```

HICAR cold-starts the atmosphere from the first record in the next step.

## 3. Generate boundary conditions

Generate one record per hour from the start through the end, inclusive. Each
record contains the target-grid atmosphere and water temperature. The list
has one quoted absolute path per line, in time order. Rerun the block to
resume missing hours.

```bash
export FORCING_FILE_LIST="$work/forcing.txt"
mkdir -p "$work/forcing"
(
  set -e
  : > "$FORCING_FILE_LIST"
  for hour in 00 01 02; do
    record="$work/forcing/20200210T${hour}0000.nc"
    VALID_TIME="2020-02-10T$hour:00:00" HICAR_FORCING_OUTPUT="$record" \
    HICAR_STATIC_DOMAIN="$HICAR_RUNTIME_DOMAIN_OUTPUT" HICARPREP_COLUMN_WORKERS=4 \
      submit pp-short --mem=128G \
        "$jobs/produce_hicarprep_target_record_balfrin.sbatch"
    printf '"%s"\n' "$record" >> "$FORCING_FILE_LIST"
  done
)
```

## 4. Run the simulation

```bash
export SEGMENT_RUN_DIR="$work/run"
HICAR_EXE="$HICAR_BUILD_ROOT/HICAR_gpu" \
HICAR_BUILD_PROVENANCE="$HICAR_BUILD_ROOT/hicar_build_provenance.txt" \
HICAR_STATIC_FILE="$HICAR_RUNTIME_DOMAIN_OUTPUT" \
HICAR_ACC_SYNCHRONOUS=1 HICAR_DISABLE_SX=1 \
  submit short --nodes=2 --time=01:00:00 --no-requeue \
    "$jobs/run_rea_l_stream_chunk_balfrin.sbatch"
```

The job renders `run/input.nml` and writes `run/segment.json` after checking
output times, fields and the terminal restart. Read `run/model.out` for
progress and failures. Find native output in `run/output/` and the checkpoint
in `run/restart/`. Set `SEGMENT_RUN_DIR` to a new path before retrying a failed
simulation so you can still inspect the previous attempt.

## 5. Post-process if the question calls for it

Use the native NetCDF and `segment.json` to inspect a pilot. For a scientific
comparison, choose the analysis and reference observations that match the
output cadence. See the [Swiss case evaluation guidance](../case_studies/swiss_200m/README.md).
For restart-linked segments or multiple seasons, use the same job scripts via
the [campaign controller](../orchestration/README.md).
