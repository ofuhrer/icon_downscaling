#!/bin/bash
#SBATCH -J gg-prep
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=100G
#SBATCH --time=01:00:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
export USER_ENV_ROOT=${USER_ENV_ROOT:-/mch-environment/v8}
module use "$USER_ENV_ROOT/modules"
module load python/3.11.7
set -u
ulimit -c 0
export HICAR_COORDINATOR_ROOT=${REPO_ROOT:?}
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
jobs=$REPO_ROOT/case_studies/swiss_200m/scripts
s=$SCRATCH/icon_hicar
export REA_FDB_IMAGE=fdb/5.21:v2 REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
export HICAR_PYTHON=${HICAR_PYTHON:-$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python}
export HICAR_TERRAIN_PYTHON=$s/terrain-radiation-env-v1/bin/python
export EGM2008_GRID=$s/cache/proj/us_nga_egm08_25.tif
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NOAHMP_TABLE=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/runtime_support/NoahmpTable.TBL
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
extent=${EXTENT_KM:-32}
case "$extent" in 32|48|64) ;; *) exit 2;; esac
export HICAR_TARGET_DX=${DX_M:-200}
case "$HICAR_TARGET_DX" in 50|100|200|250|500|1000) ;; *) exit 2;; esac
export SLEVE_RADIUS_CELLS=$((1000/HICAR_TARGET_DX))
work=$s/gaudergrat_2022_v1/${extent}km_${HICAR_TARGET_DX}m
export STATIC_DIR=$work/static
day=${START_DAY:-02}
case "$day" in
  02) ;;
  01) test -e "$STATIC_DIR/domain_static_swiss_200m_terrain_radiation.nc.ready"
      test -s "$STATIC_DIR/rea_l_weights.nc"
      work=$work/start01 ;;
  *) exit 2 ;;
esac
export TMPDIR=$work/tmp/$SLURM_JOB_ID
mkdir -p "$STATIC_DIR" "$TMPDIR" "$work/forcing"
cd "$work"
exec 9>prep.lock
flock -n 9
export BOUNDARY_TOPO=$STATIC_DIR/hsurf.nc DOMAIN_CONFIG=$work/domain.json
echo "source $REPO_ROOT job $SLURM_JOB_ID work $work"
if ! test -s "$BOUNDARY_TOPO"; then
  echo 'retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,date=20220502,time=0000,levtype=sfc,param=500007,step=0' > "$TMPDIR/hsurf.mars"
  uenv run --view=rea-l-ch1 "$REA_FDB_IMAGE" -- fdb-read "$TMPDIR/hsurf.mars" "$TMPDIR/hsurf.grib"
  uenv run --view=rea-l-ch1 "$REA_FDB_IMAGE" -- python "$REPO_ROOT/scripts/hicarprep.py" decode-icon-terrain \
    --grib "$TMPDIR/hsurf.grib" --icon-extpar "$ICON_EXTPAR" --valid-time 2022-05-02T00:00:00Z --output "$TMPDIR/hsurf.nc"
  test -s "$TMPDIR/hsurf.nc"
  mv "$TMPDIR/hsurf.nc" "$BOUNDARY_TOPO"
  touch "$BOUNDARY_TOPO.ready"
fi
echo "{\"center_lat\":46.856781515,\"center_lon\":9.797038053,\"width_km\":$extent,\"height_km\":$extent,\"dx_m\":$HICAR_TARGET_DX,\"topography_blend_width_km\":8}" > "$TMPDIR/domain.json"
if test -e "$DOMAIN_CONFIG"; then cmp "$DOMAIN_CONFIG" "$TMPDIR/domain.json"; else mv "$TMPDIR/domain.json" "$DOMAIN_CONFIG"; fi
export BASE_STATIC=$STATIC_DIR/domain_static_swiss_200m.nc
if ! test -e "$BASE_STATIC.ready"; then bash "$jobs/prepare_static_domain.sh" --execute; fi
export HICAR_STATIC_TEMPLATE=$STATIC_DIR/domain_static_swiss_200m_terrain_radiation.nc
if ! test -f "$HICAR_STATIC_TEMPLATE.ready"; then
  DRIVING_TOPOGRAPHY=$BOUNDARY_TOPO TERRAIN_RADIATION_DIR=$STATIC_DIR bash "$jobs/prepare_terrain_radiation_geometry_balfrin.sbatch"
fi
export HICAR_EXTERNAL_PARAMETERS=$STATIC_DIR/domain_external_swiss_200m.nc
export HICARPREP_RBF_WEIGHTS=$STATIC_DIR/rea_l_weights.nc HICAR_RUNTIME_DOMAIN_OUTPUT=$work/domain.nc
VALID_TIME=2022-05-${day}T00:00:00 bash "$jobs/prepare_hicarprep_land_balfrin.sbatch"
export HICAR_STATIC_DOMAIN=$work/domain.nc HICARPREP_COLUMN_WORKERS=4
maxjobs=${PARALLEL_HOURS:-1}
end=${END_HOUR:-2}
[[ $maxjobs =~ ^[1-4]$ && $end =~ ^[1-9][0-9]?$ ]]
((maxjobs * HICARPREP_COLUMN_WORKERS <= SLURM_CPUS_PER_TASK))
((end <= 48))
pids=()
finish_batch() {
  local pid rc=0
  for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
  pids=()
  return "$rc"
}
for ((h=0;h<=end;h++)); do
  valid=$(date -u -d "2022-05-$day 00:00 UTC +$h hours" +%FT%T)
  record="$work/forcing/${valid//[-:]/}.nc"
  echo "$valid $(date -u)"
  # Separate per-hour logs keep FDB and uenv messages from clobbering job output.
  (
    VALID_TIME=$valid HICAR_FORCING_OUTPUT=$record bash "$jobs/produce_hicarprep_target_record_balfrin.sbatch"
    test -f "$record.ready"
  ) >"$TMPDIR/hour-$h.log" 2>&1 &
  pids+=("$!")
  printf '"%s"\n' "$record" >> "$TMPDIR/forcing.txt"
  if (( ${#pids[@]} == maxjobs )); then finish_batch; fi
done
finish_batch
test "$(wc -l < "$TMPDIR/forcing.txt")" -eq "$((end+1))"
if test -e "$work/forcing-$end.txt"; then
  cmp "$TMPDIR/forcing.txt" "$work/forcing-$end.txt"
else
  mv "$TMPDIR/forcing.txt" "$work/forcing-$end.txt"
fi
touch "$work/forcing-$end.txt.ready"
du -sh "$STATIC_DIR" domain.nc forcing
