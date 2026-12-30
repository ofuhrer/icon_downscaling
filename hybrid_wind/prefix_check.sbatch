#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-prefix
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/prefix-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
for job in "${SHORT_CYCLE:?}" "${FULL_CYCLE:?}" "${SHORT_BLOCK:?}" "${FULL_BLOCK:?}";do
    [[ $job =~ ^[0-9]+$ ]]
    echo "$job" >> sources
done
"$py" -u -m hybrid_wind.prefix_check "$s/data/cycle-$SHORT_CYCLE" "$s/data/cycle-$FULL_CYCLE" "$s/hybrid/block-$SHORT_BLOCK" "$s/hybrid/block-$FULL_BLOCK"
