#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-direct
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=00:20:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/data/direct-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
if [[ ${GRID:-local} == national ]]; then
    (( SLURM_CPUS_PER_TASK >= 8 ))
    weights=$s/hybrid/static-6033118/rea_l_weights.nc
    pilot=$s/hybrid/pilot-6033128
    export NUMBA_CACHE_DIR=$work/cache WIND_BACKEND=numba HICARPREP_RBF_THREADS=8
else
    weights=$s/gaudergrat_2022_v1/32km_250m/static/rea_l_weights.nc
    pilot=$s/hybrid/pilot-6033122
fi
test -f "$pilot/result/20200114T00-01h.nc.ready"
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -m hybrid_wind.direct extract "$weights"
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -u -m hybrid_wind.direct compare "$weights" "$pilot"
