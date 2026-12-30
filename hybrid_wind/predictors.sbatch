#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-features
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:12:00
#SBATCH --no-requeue
# Narrow archive probe for the first two hours of the requested climatology.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
work=$SCRATCH/icon_hicar/data/hybrid-$SLURM_JOB_ID
mkdir -p "$SCRATCH/icon_hicar/data"
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python "$REPO_ROOT/hybrid_wind/predictors.py"
