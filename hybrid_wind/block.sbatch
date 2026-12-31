#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-block
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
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
cpu_reference=
shared_joint=0
if [[ $# == 1 && $1 == --joint-two ]]; then
    [[ $SLURM_CPUS_PER_TASK == 2 && $AREA == swiss && $INTERVALS == 24 ]]
    [[ ${HISTORY_JOB:?} == "${CYCLE_JOB:?}" && $HISTORY_JOB =~ ^[0-9]+$ && $STATIC_JOB == 6033247 ]]
    [[ $COORDINATOR_COMMIT == 27e992e375b83fc085d659046c4973e984ca584c && $REPO_ROOT == "$s/hybrid-27e992e" ]]
    [[ ${JOINT_INFERENCE:?} == 1 && ${SCOPED_FROZEN:-0} == 0 && ${WIND_WORKERS:-1} == 1 ]]
    shared_joint=1
elif (( $# )); then
    # Isolated allocation experiment. Only the launcher and reader use the new tree.
    [[ $# == 2 && $1 == --cpu-check && $2 =~ ^[0-9]+$ ]]
    [[ $AREA == swiss && $STATIC_JOB == 6033247 && ${HISTORY_JOB:?} =~ ^[0-9]+$ ]]
    [[ ${WIND_WORKERS:-1} == 1 && ${SCOPED_FROZEN:-0} == 0 && -z ${SERIAL_REFERENCE_JOB:-} ]]
    [[ $INTERVALS == 1 || $INTERVALS == 24 ]]
    [[ $SLURM_CPUS_PER_TASK =~ ^(1|2|4|8)$ && $HICAR_COMMIT == 0294a983bcd7077d8f5ca605cce19d2755deed83 ]]
    driver=$REPO_ROOT
    revision=${COORDINATOR_COMMIT:?}
    [[ $revision =~ ^[0-9a-f]{40}$ && $driver == "$s/hybrid-${revision:0:7}" ]]
    cd "$s"
    echo "${WINDOW_SHA:?}  $driver/window.sha256" | sha256sum -c -
    sha256sum --quiet -c "$driver/window.sha256"
    cpu_reference=$s/hybrid/block-$2
    COORDINATOR_COMMIT=27e992e375b83fc085d659046c4973e984ca584c
    REPO_ROOT=$s/hybrid-27e992e
    cmp "$cpu_reference/sources" <(printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" swiss "$BEGIN 24" "$s/hybrid/lv95-6033247" "$s/data/cycle-$HISTORY_JOB")
    echo "allocation check $revision $WINDOW_SHA $SLURM_JOB_ID $SLURM_CPUS_PER_TASK $cpu_reference"
fi
work=$s/hybrid/block-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
if [[ ${SCOPED_FROZEN:-0} == 1 ]]; then
    [[ ${HISTORY_JOB:?} =~ ^[0-9]+$ && ${WIND_WORKERS:-1} == 1 && $AREA == swiss ]]
    prep_root=$REPO_ROOT
    prep_commit=${COORDINATOR_COMMIT:?}
    COORDINATOR_COMMIT=27e992e375b83fc085d659046c4973e984ca584c
    REPO_ROOT=$s/hybrid-27e992e
    [[ $(head -n1 "$s/data/cycle-$HISTORY_JOB/sources") == "$COORDINATOR_COMMIT" ]]
fi
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${AREA:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=$SLURM_CPUS_PER_TASK
if [[ $AREA == swiss ]]; then
    [[ -n $cpu_reference ]] || (( shared_joint || SLURM_CPUS_PER_TASK >= 8 ))
else
    [[ $AREA == cha ]]
fi
: "${BEGIN:?}" "${INTERVALS:?}" "${STATIC_JOB:?}"
workers=${WIND_WORKERS:-1}
if [[ $workers != 1 ]]; then
    [[ $workers =~ ^[2-6]$ && ${HISTORY_JOB:?} =~ ^[0-9]+$ ]]
    (( INTERVALS % workers == 0 && SLURM_CPUS_PER_TASK >= workers ))
    if [[ $AREA == swiss ]];then
        (( SLURM_CPUS_PER_TASK >= 8 * workers ))
    fi
    export HICARPREP_RBF_THREADS=$((SLURM_CPUS_PER_TASK/workers))
    export NUMBA_NUM_THREADS=$HICARPREP_RBF_THREADS
fi
base=$s/hybrid/lv95-$STATIC_JOB
test -s "$base/lv95.npz" && test -f "$base/lv95.npz.ready" || exit 1
test "$(tail -1 "$base/sources")" = "$AREA"
printf '%s\n' "$BEGIN $INTERVALS" "$base" >> sources
for file in weights.nc domain.nc; do
    test -f "$base/$file.ready"
    ln -s "$base/$file" "$file"
done
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
date -u
if [[ -n ${HISTORY_JOB:-} ]]; then
    [[ $HISTORY_JOB =~ ^[0-9]+$ && -z ${HELDOUT_SHA:-} && -z ${HISTORICAL_SHA:-} ]]
    src=$s/data/cycle-$HISTORY_JOB
    test -f "$src/posterior.npz.ready"
    (cd "$src" && sha256sum -c posterior.sha256)
    printf '%s\n' "$src" >> sources
    "$py" -m hybrid_wind.history bind "$src/posterior.npz" "$BEGIN" "$INTERVALS"
elif [[ -n ${HELDOUT_SHA:-} ]]; then
    [[ $AREA == swiss && $INTERVALS == 1 && -z ${HISTORICAL_SHA:-} ]]
    file="$REPO_ROOT/$HELDOUT_SHA.npz"
    test -f "$file.ready"
    echo "$HELDOUT_SHA  $file" | sha256sum -c -
    "$py" -m hybrid_wind.holdout_target "$file" "$BEGIN"
elif [[ -n ${HISTORICAL_SHA:-} ]]; then
    [[ $HISTORICAL_SHA =~ ^[a-f0-9]{64}$ ]]
    file="$REPO_ROOT/$HISTORICAL_SHA.npz"
    test -f "$file.ready"
    echo "$HISTORICAL_SHA  $file" | sha256sum -c -
    "$py" -c 'import numpy as np,sys
with np.load(sys.argv[1]) as a:
    if str(a["conditioning"]) != "historical_mlwind" or "support" not in a:
        raise ValueError("expected historical posterior on LV95")' "$file"
    ln -s "$file" target.npz
else
    "$py" -u -m hybrid_wind.operational domain.nc /store_new/mch/msclim/mlwind/1_deliverables/output-dataset "$BEGIN" "$INTERVALS" target.npz
fi
date -u
if [[ ${SCOPED_FROZEN:-0} == 1 ]]; then
    PYTHONPATH=$prep_root uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.direct scoped weights.nc "$BEGIN" "$INTERVALS"
    "$py" -u "$prep_root/hybrid_wind/vertical_support.py" "$BEGIN" "$INTERVALS" "$prep_commit" "$COORDINATOR_COMMIT"
else
    uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.direct block weights.nc "$BEGIN" "$INTERVALS"
fi
date -u
worker_args=()
if [[ $workers != 1 ]]; then worker_args=(--workers "$workers"); fi
for pass in write verify; do
    "$py" -u -m hybrid_wind.produce . result "$BEGIN" "$INTERVALS" --direct --target target.npz --commit "$COORDINATOR_COMMIT" --hicar "$HICAR_COMMIT" "${worker_args[@]}"
done
end=$(date -u -d "${BEGIN}:00Z + $INTERVALS hours" +%FT%T)
"$py" -m hybrid_wind.audit result --start "$BEGIN" --stop "$end"
du -sh result
date -u
if [[ -n $cpu_reference ]]; then
    PYTHONPATH=$driver "$py" -u -m hybrid_wind.cpu_check "$cpu_reference" "$INTERVALS"
fi
if [[ -n ${SERIAL_REFERENCE_JOB:-} ]]; then
    [[ $SERIAL_REFERENCE_JOB =~ ^[0-9]+$ && $workers != 1 ]]
    "$py" -u - "$s/hybrid/block-$SERIAL_REFERENCE_JOB" "$workers" <<'PY'
import os
from pathlib import Path
import sys
from hybrid_wind.parallel_day import compare, published

compare(published(Path(sys.argv[1])), published(Path.cwd()), os.environ["COORDINATOR_COMMIT"], int(sys.argv[2]))
PY
fi
if [[ -n ${HELDOUT_SHA:-} ]]; then
    "$py" -u -m hybrid_wind.produce . diagnostic "$BEGIN" 1 --direct --diagnostic --commit "$COORDINATOR_COMMIT" --hicar "$HICAR_COMMIT"
fi
