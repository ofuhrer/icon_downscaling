#!/bin/bash
#SBATCH -J gg-input
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:20:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
s=$SCRATCH/icon_hicar
w=$s/gaudergrat_2022_v1
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
test -e "$w/core-${CORE_ID:?}.ready"
"$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python" "$REPO_ROOT/case_studies/gaudergrat_2022/incoming.py" \
  "$w/32km_${DX_M:?}m" "$w/core-$CORE_ID.npz" "$w/input-$CORE_ID-$SLURM_JOB_ID.npz"
