#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-point
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/point_year-$SLURM_JOB_ID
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
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so

umask 077
[[ ${INPUT_SHA:?} =~ ^[a-f0-9]{64}$ && ${SAMPLE_MODE:?} =~ ^(year|pilot)$ ]]
file=$s/hybrid-db4cad5/$INPUT_SHA.npz
test -f "$file.ready"
printf '%s\n' "$INPUT_SHA" "$SAMPLE_MODE" >> sources
op=${POINT_MODE:-run}
if [[ "$op" == buffered ]]; then
    echo buffered >> sources
elif [[ "$op" != run ]]; then
    exit 2
fi
"$py" -u -m hybrid_wind.point_year "$op" "$s" "$file" "$SAMPLE_MODE"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
mv sample.partial.sha256 sample.sha256
