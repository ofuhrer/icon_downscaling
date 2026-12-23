#!/bin/bash
#SBATCH -J gg-native
#SBATCH -N 1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=48G
#SBATCH --time=00:55:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
export USER_ENV_ROOT=${USER_ENV_ROOT:-/mch-environment/v8}
module use "$USER_ENV_ROOT/modules"
module load python/3.11.7
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
s=$SCRATCH/icon_hicar
w=$s/gaudergrat_2022_v1
export REA_FDB_IMAGE=fdb/5.21:v2 REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
export ICON_ATMOSPHERE_CYCLE_TIME=0000 ICON_MISSING_QI_POLICY=source-absent-zero
export ICON_ATMOSPHERE_RANGE_SUPPORT_WEIGHTS=$w/32km_200m/static/rea_l_weights.nc
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export TMPDIR=$w/native-$SLURM_JOB_ID
mkdir "$TMPDIR"
cd "$TMPDIR"
# First bring up 3 May at noon. Cover both bracketing hours for either clock.
case "${SAMPLE:-pilot}" in
  pilot) hours=(36) ;;
  remaining) hours=(33 34 35 37 12 13 14 15 16 17 18 19 20) ;;
  *) exit 2 ;;
esac
for h in "${hours[@]}"; do
  export ICON_ATMOSPHERE_OUTPUT=$TMPDIR/column-$h.nc
  export ICON_ATMOSPHERE_VALID_TIME=$(date -u -d "2022-05-02 00:00 UTC +$h hours" +%FT%TZ)
  export ICON_ATMOSPHERE_CYCLE_DATE=$(date -u -d "$ICON_ATMOSPHERE_VALID_TIME" +%Y%m%d)
  export ICON_ATMOSPHERE_STEP_HOURS=$((h % 24))
  echo "$ICON_ATMOSPHERE_VALID_TIME"
  bash "$REPO_ROOT/case_studies/swiss_200m/scripts/decode_rea_l_atmosphere_balfrin.sbatch" >decode-$h.log 2>&1
  test -f "$ICON_ATMOSPHERE_OUTPUT.ready"
  "$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python" "$REPO_ROOT/case_studies/gaudergrat_2022/native_column.py" "$h"
done
touch "$TMPDIR.ready"
