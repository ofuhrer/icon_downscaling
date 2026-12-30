#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-catalogue
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
work=$SCRATCH/icon_hicar/hybrid/catalogue-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${BEGIN:?}" "${DAYS:?}" "fdb/5.21:v2" > sources
export PYTHONPATH=$REPO_ROOT OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.catalogue "$BEGIN" "$DAYS" "${CONTROL:-0}"
