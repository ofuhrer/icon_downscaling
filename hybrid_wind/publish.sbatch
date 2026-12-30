#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-publish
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
work=$s/hybrid/publish-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
umask 077
[[ ${CYCLE_JOB:?} =~ ^[0-9]+$ && ${BLOCK_JOB:?} =~ ^[0-9]+$ ]]
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
dest=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/pilot_27e992e
block=$s/hybrid/block-$BLOCK_JOB
cycle=$s/data/cycle-$CYCLE_JOB
[[ $(head -n 1 "$block/sources") == 27e992e375b83fc085d659046c4973e984ca584c ]]
printf '%s\n' "$block" "$cycle" "$dest" >> sources
"$py" -V
for pass in publish retry;do
    "$py" -u -m hybrid_wind.publish "$block" "$cycle" "$dest"
done
