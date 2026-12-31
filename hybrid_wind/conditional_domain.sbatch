#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-domain
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=10G
#SBATCH --time=00:12:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short && $SLURM_CPUS_PER_TASK == 2 ]]
s=$SCRATCH/icon_hicar
umask 077
work=$s/hybrid/domain-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${TRIAL_JOB:?}" > sources
export PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -u -m hybrid_wind.conditional_domain "$s" "$TRIAL_JOB"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256
mv sample.partial.sha256 sample.sha256
