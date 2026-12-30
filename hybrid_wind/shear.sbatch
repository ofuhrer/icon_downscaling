#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-shear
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
work=$s/hybrid/shear-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${AREA:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=$SLURM_CPUS_PER_TASK
if [[ $AREA == swiss ]]; then
    (( SLURM_CPUS_PER_TASK >= 8 ))
else
    [[ $AREA == cha ]]
fi
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
case "$AREA" in
    cha) hours=(313) ;;
    swiss) hours=(986 313 4718) ;;
esac
"$py" -V
"$py" -u -m hybrid_wind.shear "$s" "$AREA" "${hours[@]}"
sha256sum shear-*.npz > files.sha256
