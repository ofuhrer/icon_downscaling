#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-cycle
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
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
work=$s/data/cycle-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${BEGIN:?}" "${INTERVALS:?}" > sources
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=$REPO_ROOT
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
weights=$s/data/hybrid-6033298/weights.npz
test -f "$weights.ready"
ln -s "$weights" weights.npz
for stage in fetch decode; do
    date -u
    uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.cycle "$stage" "$BEGIN" "$INTERVALS"
done
date -u
