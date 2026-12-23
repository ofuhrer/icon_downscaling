#!/bin/bash
#SBATCH -J gg-plot
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:25:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
s=$SCRATCH/icon_hicar
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so HC=.
export RESULTS=$s/gaudergrat_2022_v1/snapshot-$SLURM_JOB_ID
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export PYTHONPATH=$REPO_ROOT/analysis/wind2020
mkdir "$RESULTS"
cd "$RESULTS"
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -u "$REPO_ROOT/case_studies/gaudergrat_2022/snapshot_inputs.py"
