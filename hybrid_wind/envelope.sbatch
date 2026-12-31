#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-envelope
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=20G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
[[ "$SLURM_CPUS_PER_TASK" == 4 && ( "$ARCHIVE" == calendar_pilot_27e992e || "$ARCHIVE" == pilot_27e992e ) ]]
s=$SCRATCH/icon_hicar
umask 077
work=$s/hybrid/envelope-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
unset CYCLE_RESTART_DIR STOP_AFTER_GP
dest=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/${ARCHIVE:?}
printf '%s\n' "${DAY:?}" "${FIRST:?}" "${COUNT:?}" "$ARCHIVE" >> sources
"$py" -u -m hybrid_wind.envelope_replay "$s" "$dest" "$DAY" "$FIRST" "$COUNT"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256
mv sample.partial.sha256 sample.sha256
