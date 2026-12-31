#!/bin/bash
# Private historical and verification pilot and replay. Six CPUs are for fresh CPU replays only.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7 gcc/12.3.0
set -u
umask 077
s=$SCRATCH/icon_hicar
cd "$s"
export STREAM_SHA=${2:?} STREAM_REV=${1:?} BEGIN=${3:?} STATIONS_SHA=${4:?} EXPECTED_COUNTS=${5:?} TEST_SITES=${6:?}
[[ $STREAM_REV =~ ^[a-f0-9]{40}$ && $2 =~ ^[a-f0-9]{64}$ && $BEGIN =~ ^(2005|2019|2023)-[01][0-9]-[0-3][0-9]T00$ ]]
[[ $BEGIN == 2019-* || ${7:?} == direction-pilot ]]
[[ $STATIONS_SHA =~ ^[a-f0-9]{64}$ ]]
if [[ $SLURM_CPUS_PER_TASK != 8 ]]; then
    [[ $SLURM_CPUS_PER_TASK == 6 && $SLURM_JOB_PARTITION == pp-long && ${7:?} == fresh ]]
fi
driver=$s/hybrid-${STREAM_REV:0:7}
inference=$s/hybrid-f65469e
export WINDOW_REV=f65469e637ff37d6060df680b86202393123ecb6
export WINDOW_SHA=8db92f62499ff7ef6b4ac08b8608eb80702bcfe5021460ae5ebef7c04aeab43d
export COORDINATOR_COMMIT=27e992e375b83fc085d659046c4973e984ca584c
export HICAR_COMMIT=0294a983bcd7077d8f5ca605cce19d2755deed83
export FROZEN_SHA=388939a5e1b750eaf5533776198f518150dbcacecb2432a0e30cc7685e2ca593
export REPO_ROOT=$s/hybrid-27e992e INTERVALS=24
echo "$2  $driver/window.sha256" | sha256sum -c -
echo "$WINDOW_SHA  $inference/window.sha256" | sha256sum -c -
sha256sum --quiet -c "$driver/window.sha256" "$inference/window.sha256"
bash "$driver/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
unset COUPLED_CUDA GPU_DEPS STOP_AFTER_GP RESTART_JOB PREPARATION_COMMIT CYCLE_RESTART_DIR
schedule=pipeline
directional=0
case ${7:?} in
    direction-*)
        [[ $SLURM_CPUS_PER_TASK == 8 ]]
        if [[ $SLURM_JOB_PARTITION == normal-shared ]]; then
            [[ $7 != direction-pilot ]]
            export COUPLED_CUDA=1
        else
            [[ $SLURM_JOB_PARTITION == pp-long ]]
        fi
        if [[ $7 == direction-pilot ]]; then
            PYTHONPATH=$driver "$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -B -m hybrid_wind.season_sample "$BEGIN"
        else
            [[ $BEGIN == 2019-01-08T00 || $BEGIN == 2019-01-09T00 ]]
        fi
        directional=1
        export DIRECTIONAL_WORKERS=4 DIRECTIONAL_COMPACT_RIM=1 TREE_FILE="$s/hybrid-bf5839f/trees.npz"
        case "$7" in
            direction-stop) export STOP_AFTER_GP=2 ;;
            direction-resume) [[ ${8:?} =~ ^[0-9]+$ ]]; export RESTART_JOB=$8 ;;
            direction-fresh|direction-pilot) ;;
            *) exit 2 ;;
        esac ;;
    interrupt) export STOP_AFTER_GP=2 ;;
    fresh|pilot) ;;
    balance) [[ $SLURM_JOB_PARTITION == normal-shared ]] ;;
    serial) [[ $SLURM_JOB_PARTITION == pp-long ]]; schedule=serial ;;
    resume) [[ ${8:?} =~ ^[0-9]+$ ]]; export RESTART_JOB=$8 ;;
    *) exit 2 ;;
esac
id=$SLURM_JOB_ID
cycle=$s/data/cycle-$id
work=$s/hybrid/block-$id
dest=$s/hybrid/stream-$id
mkdir "$work" "$dest"
cd "$work"
base=$s/hybrid/lv95-6033247
archive=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind
reference=$archive/pilot_27e992e
stamp=$(date -u -d "$BEGIN:00Z" +%Y/%m/%Y%m%dT00)
original=$reference/$stamp-24h.nc
if ((directional)); then
    dest=$archive/directional_stream_v1/job-$id
elif [[ $7 == pilot || $7 == serial ]]; then
    [[ $BEGIN == 2019-01-09T00 && ! -e $original && ! -e $original.ready ]]
    original=-
    dest=$archive/stream_pilot_v1/job-$id
    mkdir -p "$archive/stream_pilot_v1"
    mkdir "$dest"
else
    test -s "$original.ready"
fi
for k in weights.nc domain.nc; do
    test -f "$base/$k.ready"
    ln -s "$base/$k" .
done
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" swiss "$BEGIN 24" "$base" "$cycle" > sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
export PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1 HICARPREP_RBF_THREADS=2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_CACHE_DIR=$work/cache
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
echo "$STREAM_REV $COORDINATOR_COMMIT $HICAR_COMMIT $WINDOW_REV $BEGIN $id $7"
echo "allocated CPUs $SLURM_CPUS_PER_TASK on $SLURM_JOB_NODELIST"
"$py" -V
g++ --version | head -1
src=$driver/hybrid_wind/remap_probe.cu
case "$SLURM_JOB_PARTITION" in
    pp-long) mode=cpu
        g++ -std=c++17 -O3 -ffp-contract=off -x c++ -shared -fPIC -o remap.so "$src" ;;
    normal-shared) mode=gpu
        [[ ${SLURM_GPUS_ON_NODE:?} == 1 ]]
        module load cuda/12.3.0-gcc
        nvcc --version
        if [[ $7 == balance || ${COUPLED_CUDA:-0} == 1 ]]; then
            mode=gpu-balance
            wh=$s/gpu-balance-wheels-136
            mkdir deps
            for pair in cupy_cuda12x:77ba6745a130d880c962e687e4e146ebbb9014f290b0a80dbc4e4634eb5c3b48 \
                        fastrlock:04bb5eef8f460d13b8c0084ea5a9d3aab2c0573991c880c0a34a56bb14951d30; do
                wheels=("$wh"/"${pair%:*}"-*.whl)
                [[ ${#wheels[@]} == 1 ]]
                echo "${pair#*:}  ${wheels[0]}" | sha256sum -c -
                "$py" -m zipfile -e "${wheels[0]}" deps
            done
            export GPU_DEPS=$work/deps CUPY_CACHE_DIR=$work/cupy PYTHONPATH=$REPO_ROOT:$work/deps
        fi
        nvcc -O3 -std=c++17 -arch=sm_80 --fmad=false -shared -Xcompiler=-fPIC -o remap.so "$src" ;;
    *) exit 2 ;;
esac
date -u
if ((directional)); then
    export NUMBA_NUM_THREADS=2
    export TMPDIR=$work
    PYTHONPATH="$driver${GPU_DEPS:+:$GPU_DEPS}" "$py" -u -m hybrid_wind.corridor_stream run "$dest"
    date -u
    exit 0
fi
"$py" -u "$driver/hybrid_wind/stream_day.py" "$cycle" "$original" "$driver" "$inference" "$mode" "$schedule"
date -u
if [[ $7 == interrupt ]]; then
    test ! -e "$cycle/posterior.npz.ready"
    test ! -e "result/${stamp##*/}-24h.nc.ready"
    exit 0
fi
export PYTHONPATH=$inference
"$py" -m hybrid_wind.joint_cycle check "$cycle" "$BEGIN" "$inference" "$WINDOW_REV" "$WINDOW_SHA"
"$py" -m hybrid_wind.window "$reference" "$cycle" "$BEGIN" "$STATIONS_SHA" "$EXPECTED_COUNTS" "$work"
"$py" -m hybrid_wind.audit result --start "$BEGIN" --stop "$(date -u -d "$BEGIN:00Z +24 hours" +%FT%T)"
for pass in publish retry;do
    "$py" -m hybrid_wind.publish "$work" "$cycle" "$dest/pilot_27e992e"
done
"$py" -m hybrid_wind.edges "$dest/pilot_27e992e" "$cycle" "$BEGIN"
mkdir "$work/packing"
"$py" -m hybrid_wind.joint_product "$dest" pilot_27e992e "$BEGIN" "$WINDOW_REV" "$WINDOW_SHA" "$WINDOW_REV" --inputs "$cycle" "$inference" "$work/packing"
"$py" -m hybrid_wind.joint_product "$dest" pilot_27e992e "$BEGIN" "$WINDOW_REV" "$WINDOW_SHA" "$WINDOW_REV"
date -u
export PYTHONPATH=$driver
if [[ $original == - ]]; then
    sample=$s/hybrid/holdout-$id
    reader=4e72e2b26567701a54febc82cfcd4c2c709abbef
    mkdir "$sample"
    (
        cd "$sample"
        export PYTHONPATH=$s/hybrid-${reader:0:7} RESULTS=$sample
        export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
        export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
        export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
        export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
        printf '%s\n' "$reader" "$HICAR_COMMIT" "$BEGIN" 24 "$id" "$id" "$TEST_SITES" > sources
        "$py" -u -m hybrid_wind.holdout "$s" "$cycle" "$work" "$BEGIN" 24
        test -f sample.npz.ready
        sha256sum sample.npz > sample.partial.sha256
        mv sample.partial.sha256 sample.sha256
    )
    "$py" -m hybrid_wind.retain_holdout "$dest" "$sample"
    cd "$s/hybrid"
    mkdir "check-$id"
    cd "check-$id"
    "$py" -m hybrid_wind.year_samples inventory "$dest" "$s/hybrid-fe5b925/days.jsonl" --joint --station-bounds
    "$py" -m hybrid_wind.stream_pilot "$dest" "$work" "$mode" "$schedule"
    date -u
    exit 0
fi
"$py" - "$archive" "$dest" "$BEGIN" <<'PY'
from pathlib import Path
from datetime import datetime
import json,sys
from hybrid_wind.joint_product import process
from hybrid_wind.joint_inventory import VERIFY,DRIVER,MANIFEST
from hybrid_wind.produce import digest
a,b=map(Path,sys.argv[1:3])
start=datetime.fromisoformat(sys.argv[3])
ref=process(a,VERIFY,start,DRIVER,MANIFEST,DRIVER)
def hashes(path):
    if digest(path)!=path.with_suffix(".nc.ready").read_text().strip():
        raise ValueError("changed envelope")
    return json.loads(path.with_suffix(".json").read_text())["hashes"]
new=hashes(b/ref.relative_to(a))
if len(new)!=24 or new!=hashes(ref):
    raise ValueError("different packed limits")
print("24 pairs of packed national grids identical")
PY
