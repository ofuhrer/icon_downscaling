#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-vector
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=00:10:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/vector_month-${SLURM_ARRAY_JOB_ID:?}_${SLURM_ARRAY_TASK_ID:?}
umask 077
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
test -r "$BLOSC"
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
month=${SLURM_ARRAY_TASK_ID:?}
(( month >= 1 && month <= 12 ))
year=${EVALUATION_YEAR:-2019}
[[ $year == 2019 || $year == 2023 ]]
tag=$month
if [[ $year == 2023 ]]; then tag=$year-$month; fi
printf '%s\n' "$tag" "${SAMPLE_SITES:?}" >> sources
if [[ -n ${OBS_JOB:-} ]]; then
    [[ $OBS_JOB =~ ^[0-9]+$ ]]
    prior=$s/hybrid/vector_month-${OBS_JOB}_$month
    cmp <(tail -n +2 "$prior/sources") <(tail -n +2 sources)
    printf '%s\n' "$prior" "$(head -1 "$prior/sources")" >> sources
    export ANALYSIS_OBS_SOURCE=$prior
else
    unset ANALYSIS_OBS_SOURCE
fi
"$py" -u -m hybrid_wind.vector_month "$month" "$year"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
mv sample.partial.sha256 sample.sha256
