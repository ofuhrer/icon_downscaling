#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-intervals
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=12G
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
work=$s/hybrid/intervals-$SLURM_JOB_ID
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
[[ ${CYCLE_JOB:?} =~ ^[0-9]+$ && ${LOCATIONS_SHA:?} =~ ^[0-9a-f]{64}$ ]]
input="$REPO_ROOT/$LOCATIONS_SHA.npz"
test -f "$input.ready"
echo "$LOCATIONS_SHA  $input" | sha256sum -c -
args=("$s" "$input" "$s/data/cycle-$CYCLE_JOB")
if [[ -n ${BLOCK_JOB:-} ]];then
    [[ $BLOCK_JOB =~ ^[0-9]+$ ]]
    args+=("$s/hybrid/block-$BLOCK_JOB")
fi
printf '%s\n' "${args[@]}" >> sources
"$py" -u -m hybrid_wind.cell_intervals "${args[@]}"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
mv sample.partial.sha256 sample.sha256
