#!/bin/bash -l
#SBATCH -J gg-wind
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --exclusive
#SBATCH --no-requeue
#SBATCH --time=00:30:00
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
ulimit -c 0
s=$SCRATCH/icon_hicar
export HICAR_TARGET_DX=${DX_M:-200}
case "$HICAR_TARGET_DX" in 50|100|200|250) ;; *) exit 2;; esac
export SLEVE_RADIUS_CELLS=$((1000/HICAR_TARGET_DX))
work=$s/gaudergrat_2022_v1/${EXTENT_KM:-32}km_${HICAR_TARGET_DX}m
day=${START_DAY:-02}
case "$day" in 01) work=$work/start01 ;; 02) ;; *) exit 2 ;; esac
build=$s/swiss2020-stream-qualification.ipX5gi/build
export HICAR_EXE=$build/HICAR_gpu HICAR_BUILD_PROVENANCE=$build/hicar_build_provenance.txt
grep -Fx 'source_commit=0294a983bcd7077d8f5ca605cce19d2755deed83' "$HICAR_BUILD_PROVENANCE"
grep -Fx 'mode=release' "$HICAR_BUILD_PROVENANCE"
echo "1a3e6eae2b0f7a8f37907f964109aad7cab9504eee037c5aabb4901a677f698e  $HICAR_EXE" | sha256sum -c -
export HICAR_SUPPORT_DIR=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/runtime_support
export HICAR_PYTHON=$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python
export HICAR_STATIC_FILE=$work/domain.nc FORCING_FILE_LIST=$work/forcing-${END_HOUR:-2}.txt
export SEGMENT_START=2022-05-${day}T00:00:00
export SEGMENT_END=$(date -u -d "2022-05-$day 00:00 UTC +${END_HOUR:-2} hours" +%FT%T)
export SEGMENT_RUN_DIR=$work/run-$SLURM_JOB_ID
mkdir "$SEGMENT_RUN_DIR"
cd "$SEGMENT_RUN_DIR"
export OUTPUT_PROFILE=lidar OUTPUT_INTERVAL=300
export HICAR_GPU_METRICS_INTERVAL_SECONDS=5 HICAR_ACC_SYNCHRONOUS=1
export HICAR_DISABLE_SX=0 HICAR_ALPHA_CONST=1 HICAR_WIND_ITERATIONS=${PASSES:-2}
[[ $HICAR_WIND_ITERATIONS =~ ^[1-9][0-9]?$ ]] || exit 2
if (( SLURM_JOB_NUM_NODES > 1 )); then
  # Use the socket path qualified by the Swiss 2020 Balfrin replay.
  export NCCL_NET=Socket NCCL_SOCKET_IFNAME='=hsn0'
  echo "Multi-node NCCL transport $NCCL_NET $NCCL_SOCKET_IFNAME"
fi
echo "$REPO_ROOT" > coordinator.txt
exec bash "$REPO_ROOT/case_studies/swiss_200m/scripts/run_rea_l_stream_chunk_balfrin.sbatch"
