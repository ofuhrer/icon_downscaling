#!/bin/bash -l
#SBATCH --partition=pp-long
set -euo pipefail
ulimit -c 0
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
cluster=$(scontrol show config | awk -F= '/^ClusterName/ {gsub(/ /,"",$2); print $2}')
[[ "$cluster" == linard || ( "$cluster" == balfrin && -n ${HICAR_ANNUAL_ASSIGNMENT:-} ) ]]
work=${SLURM_SUBMIT_DIR:?}
cd "$work"
source_root=${HICAR_ANNUAL_SOURCE:-$work/source}
bash "$source_root/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
export REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
export SBATCH_CHDIR="$work"
export SBATCH_OUTPUT="$work/logs/%x-%j.out" SBATCH_ERROR="$work/logs/%x-%j.err" SBATCH_PROPAGATE=CORE
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
args=(--cluster "$cluster")
test -z "${HICAR_ANNUAL_ASSIGNMENT:-}" || args+=(--assignment "$HICAR_ANNUAL_ASSIGNMENT")
test -z "${HICAR_ANNUAL_SHARD:-}" || args+=(--shard "$HICAR_ANNUAL_SHARD")
if [[ ${HICAR_ANNUAL_SHARE_CLUSTER:-0} == 1 ]]; then
  args+=(--share-cluster)
fi
exec "$SCRATCH/icon_hicar/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -u \
  "$source_root/case_studies/swiss_200m/scripts/supervise_annual_wind.py" "${args[@]}"
