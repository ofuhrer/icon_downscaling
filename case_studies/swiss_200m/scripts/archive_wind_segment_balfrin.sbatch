#!/bin/bash -l
#SBATCH --job-name=hicar-wind-archive
#SBATCH --partition=pp-long
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=00:30:00

set -euo pipefail
ulimit -c 0
repo=${REPO_ROOT:?}
. "$repo/scripts/load_balfrin_site_config.sh"
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
bash "$repo/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null

attempt=${WIND_ARCHIVE_ATTEMPT:?}
exec "${HICAR_PYTHON:?}" "$repo/case_studies/swiss_200m/validation/archive_wind_climatology_output.py" \
    "$attempt" "$attempt/archive" --mask "${WIND_ARCHIVE_MASK:?}" \
    --wind-step-ms "${WIND_ARCHIVE_STEP_MS:-0.01}" \
    --diagnostic-hours "${WIND_ARCHIVE_DIAGNOSTIC_HOURS:-6}" \
    --deflate "${WIND_ARCHIVE_DEFLATE:-1}"
