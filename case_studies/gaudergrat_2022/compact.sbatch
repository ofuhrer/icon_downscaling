#!/bin/bash
#SBATCH -J gg-core
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=12G
#SBATCH --time=00:20:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
s=$SCRATCH/icon_hicar
w=$s/gaudergrat_2022_v1
work=$w/${EXTENT_KM:-32}km_${DX_M:-200}m
case "${START_DAY:-02}" in 01) work=$work/start01 ;; 02) ;; *) exit 2 ;; esac
run=$work/run-${RUN_ID:?}
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" "$REPO_ROOT/case_studies/gaudergrat_2022/compact.py" \
  "$run" "${CONTEXT:-$w/ml-6010852/context.npz}" "$w/core-$RUN_ID-$SLURM_JOB_ID.npz"
