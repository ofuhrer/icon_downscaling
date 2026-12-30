#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-input
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=112G
#SBATCH --time=00:40:00
#SBATCH --no-requeue
# Short diagnostic pilots from a prebuilt geometry. Keep each dated runtime separate.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
s=$SCRATCH/icon_hicar
jobs=${REPO_ROOT:?}/case_studies/swiss_200m/scripts
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short || "$SLURM_JOB_PARTITION" == pp-long ]]
: "${STATIC_DIR:?}" "${DAY:?}" "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}"
[[ $(date -u -d "$DAY" +%F) == "$DAY" ]]
start=${FIRST_HOUR:-0}
end=${LAST_HOUR:-2}
[[ "$start" =~ ^[0-9]+$ && "$end" =~ ^[0-9]+$ ]]
(( start >= 0 && start < end && end <= 24 ))
work=$s/hybrid/input-$SLURM_JOB_ID
mkdir -p "$s/hybrid"
mkdir "$work"
cd "$work"
export HICAR_PYTHON=$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python
export REA_FDB_IMAGE=fdb/5.21:v2 REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NOAHMP_TABLE=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/runtime_support/NoahmpTable.TBL
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export HICAR_STATIC_TEMPLATE=$STATIC_DIR/domain_static_swiss_200m_terrain_radiation.nc
export HICAR_EXTERNAL_PARAMETERS=$STATIC_DIR/domain_external_swiss_200m.nc
export HICARPREP_RBF_WEIGHTS=$STATIC_DIR/rea_l_weights.nc
test -s "$HICARPREP_RBF_WEIGHTS"
test -s "$HICAR_STATIC_TEMPLATE"
export HICAR_RUNTIME_DOMAIN_OUTPUT=$work/domain.nc
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY $start $end" "$STATIC_DIR" > sources
VALID_TIME=${DAY}T00:00:00 bash "$jobs/prepare_hicarprep_land_balfrin.sbatch" >land.log 2>&1
test -f domain.nc.ready
export HICAR_STATIC_DOMAIN=$work/domain.nc HICARPREP_COLUMN_WORKERS=4
for ((h=start;h<=end;h++)); do
  valid=$(date -u -d "$DAY 00:00 UTC +$h hours" +%FT%T)
  file="$work/${valid//[-:]/}.nc"
  echo "$valid"
  VALID_TIME=$valid HICAR_FORCING_OUTPUT="$file" bash "$jobs/produce_hicarprep_target_record_balfrin.sbatch" >"hour-$h.log" 2>&1
  test -s "$file" && test -f "$file.ready" || exit 1
  printf '%s\n' "$file" >> records.partial
done
mv records.partial records
touch records.ready
