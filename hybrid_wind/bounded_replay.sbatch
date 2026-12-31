#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-bounded
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=24G
#SBATCH --time=00:55:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short && $SLURM_CPUS_PER_TASK == 8 ]]
s=$SCRATCH/icon_hicar
umask 077
case "${1:-}" in
    "") experiment=bounded; module_name=bounded_replay ;;
    --network)
        experiment=network-grid
        module_name=network_grid
        cd "$s"
        [[ $REPO_ROOT == "$s/hybrid-${COORDINATOR_COMMIT:0:7}" ]]
        echo "${WINDOW_SHA:?}  $REPO_ROOT/window.sha256" | sha256sum -c -
        sha256sum --quiet -c "$REPO_ROOT/window.sha256" ;;
    *) exit 2 ;;
esac
work=$s/hybrid/$experiment-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${DAY:?}" "${SAMPLE_MODE:?}" > sources
export PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=8 NUMBA_NUM_THREADS=8
unset CYCLE_RESTART_DIR STOP_AFTER_GP
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
"$py" -u -m "hybrid_wind.$module_name" "$s" "$DAY" "$SAMPLE_MODE"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256
mv sample.partial.sha256 sample.sha256
