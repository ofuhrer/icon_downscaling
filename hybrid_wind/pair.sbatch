#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-holdout
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=112G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
# No forcing preparation. Only run against a verified pilot and withheld target.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/pair-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${PILOT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
test -f "$PILOT/result/20200114T00-01h.nc.ready"
test -f "$REPO_ROOT/withheld.npz.ready"
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -u -m hybrid_wind.pair "$PILOT" "$REPO_ROOT/withheld.npz"
