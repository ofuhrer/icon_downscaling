#!/bin/bash -l
#SBATCH --partition=pp-long
set -euo pipefail
ulimit -c 0
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
work=${SLURM_SUBMIT_DIR:?}
s="$SCRATCH/icon_hicar"
export REPO_ROOT="$work/source"
shared="$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1"
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
mapfile -t dates < "$work/land-dates.txt"
index=${SLURM_ARRAY_TASK_ID:?}
export VALID_TIME="${dates[$index]}"
export HICAR_STATIC_TEMPLATE="$shared/input/terrain/domain_static_swiss_200m_terrain_radiation.nc"
export HICAR_EXTERNAL_PARAMETERS="$shared/input/terrain/domain_external_swiss_200m.nc"
date=${VALID_TIME:0:10}
export HICAR_RUNTIME_DOMAIN_OUTPUT="$work/input/runtime/domain_runtime_swiss_${date//-/}_0000.nc"
export HICARPREP_RBF_WEIGHTS="$shared/input/weights/rea_l_to_swiss_200m.nc"
export NOAHMP_TABLE="$shared/runtime_support/NoahmpTable.TBL"
export HICAR_PYTHON="$shared/venv/bin/python"
export REA_FDB_IMAGE_OVERRIDE=fdb/5.21:v2
bash "$REPO_ROOT/case_studies/swiss_200m/scripts/prepare_hicarprep_land_balfrin.sbatch"
test -s "$HICAR_RUNTIME_DOMAIN_OUTPUT" && test -f "$HICAR_RUNTIME_DOMAIN_OUTPUT.ready"
sha256sum "$HICAR_RUNTIME_DOMAIN_OUTPUT" > "$HICAR_RUNTIME_DOMAIN_OUTPUT.sha256.partial"
mv "$HICAR_RUNTIME_DOMAIN_OUTPUT.sha256.partial" "$HICAR_RUNTIME_DOMAIN_OUTPUT.sha256"
