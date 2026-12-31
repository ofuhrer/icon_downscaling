#!/bin/bash
#SBATCH -p pp-long
#SBATCH --job-name=wind-cover
#SBATCH -N1 -n1 -c2
#SBATCH --mem=12G
#SBATCH --time=00:10:00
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
work=$s/hybrid/land-cover-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work HC=$work RESULTS=$work PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DRIVER_SHA" "$@" >sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
"$py" -u -m hybrid_wind.land_cover "$s"
sha256sum -c cover.sha256
