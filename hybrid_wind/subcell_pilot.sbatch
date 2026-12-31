#!/bin/bash
#SBATCH -p pp-short
#SBATCH -N1 -n1 -c2
#SBATCH --mem=16G
#SBATCH --time=00:14:00
#SBATCH --no-requeue
#SBATCH -J subcell-winds
set -eo pipefail
umask 077
ulimit -c 0
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
[[ $SLURM_JOB_PARTITION == pp-short && $SLURM_CLUSTER_NAME == balfrin ]]
cd "${REPO_ROOT:?}"
bash scripts/check_slurm_partition.sh pp-short >/dev/null
echo "${DRIVER_SHA:?}  driver.sha256" |sha256sum -c -
sha256sum --quiet -c driver.sha256
s=$SCRATCH/icon_hicar
work=$s/hybrid/subcell-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export RESULTS=$work BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
export HC=$work SEK_GRID=$work
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
"$py" -u -m hybrid_wind.subcell_pilot "$s" "${1:?}"
sha256sum 20??-??-??.npz > samples.sha256
