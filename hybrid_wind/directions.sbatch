#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-directions
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/directions-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
if [[ -n ${SAMPLE_END:-} ]]; then
    printf '%s\n' "$SAMPLE_END" "${SAMPLE_HOURS:?}" "${SAMPLE_SITES:-SMN}" >> sources
    if [[ ${SAMPLE_MODE:-samples} == hourly ]]; then
        echo hourly >> sources
        (cd "$REPO_ROOT"; echo "$DRIVER_SHA  driver.sha256" |sha256sum -c -; sha256sum --quiet -c driver.sha256)
    fi
    "$py" -u -m hybrid_wind.directions "${SAMPLE_MODE:-samples}" "$SAMPLE_END" "$SAMPLE_HOURS"
    sha256sum *.csv > samples.partial
    mv samples.partial samples.sha256
else
    "$py" -u -m hybrid_wind.directions "$s/sek2020_v1/grid.npz"
fi
