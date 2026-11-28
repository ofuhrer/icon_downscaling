#!/bin/bash -l
#SBATCH --job-name=hicar-monthly-restart
#SBATCH --partition=pp-long
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=00:45:00

set -euo pipefail
ulimit -c 0
repo=${REPO_ROOT:?}
. "$repo/scripts/load_balfrin_site_config.sh"
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load gcc/12.3.0 netcdf-c/4.8.1-gcc
bash "$repo/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
export TMPDIR="$PWD"
cd "$repo"
exec "${HICAR_PYTHON:?}" -m orchestration.archive_restart_checkpoint \
    "${MONTHLY_RESTART_ATTEMPT:?}" "${MONTHLY_RESTART_DESTINATION:?}" \
    --deflate "${MONTHLY_RESTART_DEFLATE:-1}"
