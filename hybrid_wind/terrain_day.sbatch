#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-terrain
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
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
work=$s/hybrid/terrain_day-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${AREA:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc

if [[ $AREA == swiss ]];then
    workers=6
    (( SLURM_CPUS_PER_TASK >= 48 ))
else
    [[ $AREA == cha ]]
    workers=2
fi
export NUMBA_CACHE_DIR=$work/cache
export HICARPREP_RBF_THREADS=$((SLURM_CPUS_PER_TASK/workers))
export NUMBA_NUM_THREADS=$HICARPREP_RBF_THREADS
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
[[ ${BLOCK_JOB:?} =~ ^[0-9]+$ && ${REFERENCE_JOB:?} =~ ^[0-9]+$ ]]
printf '%s\n' "$BLOCK_JOB" "$REFERENCE_JOB" "$workers" >> sources
"$py" -V
"$py" -u -m hybrid_wind.terrain_day "$s" "$AREA" "$BLOCK_JOB" "$REFERENCE_JOB" "$workers"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
mv sample.partial.sha256 sample.sha256
