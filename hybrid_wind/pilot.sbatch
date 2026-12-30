#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-250
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --time=00:50:00
#SBATCH --no-requeue
# One or two periods. Use --exclusive --mem=0 for the national grid.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
s=$SCRATCH/icon_hicar
jobs=${REPO_ROOT:?}/case_studies/swiss_200m/scripts
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short || "$SLURM_JOB_PARTITION" == pp-long ]]
: "${STATIC_DIR:?}" "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${DAY:?}"
[[ $(date -u -d "$DAY" +%F) == "$DAY" ]]
n=${INTERVALS:-2}
[[ $n == 1 || $n == 2 ]]
export HICAR_PYTHON=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
export REA_FDB_IMAGE=fdb/5.21:v2 REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HICARPREP_COLUMN_WORKERS=12
export HICARPREP_RBF_BACKEND=numba HICARPREP_PRESSURE_BACKEND=numba-batched
export HICARPREP_REUSE_PRESSURE_TERMS=1 HICARPREP_OMIT_DERIVED_FIELDS=1
export HICARPREP_RBF_WEIGHTS=$STATIC_DIR/rea_l_weights.nc
static=$STATIC_DIR/domain_static_swiss_200m.nc
test -s "$HICARPREP_RBF_WEIGHTS"
test -f "$static.ready"
work=$s/hybrid/pilot-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export NUMBA_CACHE_DIR=$work/cache
export PYTHONPATH=$REPO_ROOT
ln -s "$static" domain.nc
export HICAR_STATIC_DOMAIN=$work/domain.nc
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY $n" "$STATIC_DIR" > sources
date -u
"$HICAR_PYTHON" -V
"$HICAR_PYTHON" -m hybrid_wind.operational domain.nc /store_new/mch/msclim/mlwind/1_deliverables/output-dataset "${DAY}T00" "$n" target.npz
for ((h=0; h<=n;h++)); do
    valid=$(date -u -d "$DAY 00:00 UTC +$h hours" +%FT%T)
    file="$work/${valid//[-:]/}.nc"
    date -u
    VALID_TIME=$valid HICAR_FORCING_OUTPUT="$file" bash "$jobs/produce_hicarprep_target_record_balfrin.sbatch" >"hour-$h.log" 2>&1
    test -s "$file" && test -f "$file.ready" || exit 1
done
date -u
for pass in write verify; do
    "$HICAR_PYTHON" -m hybrid_wind.produce . result "${DAY}T00" "$n" --target target.npz --commit "$COORDINATOR_COMMIT" --hicar "$HICAR_COMMIT"
done
du -sh result
date -u
