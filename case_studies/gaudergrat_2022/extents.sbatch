#!/bin/bash
#SBATCH -J gg-dem
#SBATCH --time=00:08:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=6G
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
s=$SCRATCH/icon_hicar
w=$s/gaudergrat_2022_v1
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" "$REPO_ROOT/case_studies/gaudergrat_2022/extents.py" \
  "$w/terrain-$SLURM_JOB_ID.npz" "$w"
