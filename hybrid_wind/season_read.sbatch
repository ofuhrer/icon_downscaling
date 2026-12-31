#!/bin/bash
#SBATCH -p pp-long
#SBATCH --job-name=season-check
#SBATCH -N1 -n1 -c4
#SBATCH --mem=40G
#SBATCH --time=00:18:00
#SBATCH --no-requeue
set -eo pipefail
ulimit -c 0
umask 077
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
[[ $SLURM_JOB_PARTITION == pp-long && $SLURM_CLUSTER_NAME == balfrin ]]
cd "${REPO_ROOT:?}"
bash scripts/check_slurm_partition.sh pp-long >/dev/null
echo "${DRIVER_SHA:?}  driver.sha256" |sha256sum -c -
sha256sum --quiet -c driver.sha256
s=$SCRATCH/icon_hicar
work=$s/hybrid/season-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work NUMBA_CACHE_DIR=$work/cache PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 NUMBA_NUM_THREADS=4 HICARPREP_RBF_THREADS=2
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DRIVER_SHA" "$@" >sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
p=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/directional_stream_v1
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
export TREE_FILE=$s/hybrid-bf5839f/trees.npz STATIONS_SHA=${3:?} EXPECTED_COUNTS=${4:?}
"$py" -u -m hybrid_wind.season_read "$s" "$p" "$1" "$2"
