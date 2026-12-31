#!/bin/bash
#SBATCH -p pp-long
#SBATCH --job-name=wind-recover
#SBATCH -N1 -n1 -c8
#SBATCH --mem=40G
#SBATCH --time=00:20:00
#SBATCH --no-requeue
set -eo pipefail
ulimit -c 0
umask 077
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7 gcc/12.3.0
set -u
s=$SCRATCH/icon_hicar
[[ $SLURM_JOB_PARTITION == pp-long && $SLURM_CLUSTER_NAME == balfrin ]]
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" pp-long >/dev/null
cd "$REPO_ROOT"
echo "$DRIVER_SHA  driver.sha256"|sha256sum -c -
sha256sum --quiet -c driver.sha256
work=$s/hybrid/endpoint-replay-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work HC=$work RESULTS=$work PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DRIVER_SHA" "$@" >sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=2 NUMBA_NUM_THREADS=2
g++ -std=c++17 -O3 -ffp-contract=off -x c++ -shared -fPIC -o remap.so "$REPO_ROOT/hybrid_wind/remap_probe.cu"
archive=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/directional_stream_v1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
"$py" -u -m hybrid_wind.endpoint_recovery "$s" "$archive"
