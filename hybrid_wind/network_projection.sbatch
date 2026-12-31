#!/bin/bash
#SBATCH -p pp-long
#SBATCH --job-name=wind-net
#SBATCH -N1 -n1 -c8
#SBATCH --mem=24G
#SBATCH --time=00:20:00
#SBATCH --no-requeue
set -eo pipefail
ulimit -c 0
umask 077
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
s=$SCRATCH/icon_hicar
[[ $SLURM_JOB_PARTITION == pp-long && $SLURM_CLUSTER_NAME == balfrin ]]
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" pp-long >/dev/null
cd "$REPO_ROOT"
echo "$DRIVER_SHA  driver.sha256"|sha256sum -c -
sha256sum --quiet -c driver.sha256
work=$s/hybrid/net-project-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work HC=$work RESULTS=$work PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DRIVER_SHA" "$@" >sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=8 NUMBA_NUM_THREADS=8
export TREE_FILE=$s/hybrid-bf5839f/trees.npz DIRECTIONAL_WORKERS=4 DIRECTIONAL_COMPACT_RIM=1
unset CYCLE_RESTART_DIR STOP_AFTER_GP
archive=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind
"$py" -u -m hybrid_wind.network_projection "$s" "$archive" "$@"
sha256sum -c sample.sha256
