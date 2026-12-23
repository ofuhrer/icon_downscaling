#!/bin/bash
#SBATCH -J gg-cost
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=2G
#SBATCH --time=00:05:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
cd "$SCRATCH/icon_hicar/gaudergrat_2022_v1"
python "$REPO_ROOT/case_studies/gaudergrat_2022/costs.py" "$@"
