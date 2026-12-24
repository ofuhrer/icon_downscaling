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
case "$HICAR_TARGET_DX" in 50|100|200|250|500|1000) ;; *) exit 2;; esac
export SLEVE_RADIUS_CELLS=$((1000/HICAR_TARGET_DX))
work=$s/gaudergrat_2022_v1/${EXTENT_KM:-32}km_${HICAR_TARGET_DX}m
day=${START_DAY:-02}
case "$day" in 01) work=$work/start01 ;; 02) ;; *) exit 2 ;; esac
unset HICAR_WIND_COLUMN_REFINEMENT
mode=${COLUMN_MODE:-original}
unset HICAR_ENABLE_THERMAL HICAR_THERMAL_TRANSFER HICAR_VALLEY_TRACE HICAR_DISABLE_TPI_FACTOR
case "$mode" in
  tpi-on|tpi-off)
    # 50 m uses a different column solver. Keep it out of this A/B test.
    [[ $HICAR_TARGET_DX != 50 && ${EXTENT_KM:-32} == 32 && $day == 02 ]]
    [[ ${PASSES:-2} == 6 || ( $HICAR_TARGET_DX == 100 && ${PASSES:-2} == 10 ) ]]
    build=$s/gaudergrat_2022_v1/valley-build-6011623
    revision=e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d
    digest=ecd41150ca0aac0962d6cd4709763544d06f411901fc0bcfe60d9c157e6777a6
    test -f "$build/hicar_build_provenance.txt.ready"
    export HICAR_VALLEY_TRACE=1
    if [[ $mode == tpi-off ]]; then export HICAR_DISABLE_TPI_FACTOR=1; fi
    ;;
  valley-off|valley-stock|valley-sync)
    [[ $HICAR_TARGET_DX == 200 && ${EXTENT_KM:-32} == 32 && $day == 02 && ${PASSES:-2} == 6 ]]
    build=$s/gaudergrat_2022_v1/valley-build-6011541
    revision=09350c3c7f52c9950385442cec7f7a019fbad8d9
    digest=32434a15684bd3cf4eae35bf267747c913d9780bbaa98221c5c21ad4663c30bd
    test -f "$build/hicar_build_provenance.txt.ready"
    export HICAR_VALLEY_TRACE=1
    if [[ $mode != valley-off ]]; then export HICAR_ENABLE_THERMAL=1; fi
    if [[ $mode == valley-sync ]]; then export HICAR_THERMAL_TRANSFER=1; fi
    ;;
  original)
    build=$s/swiss2020-stream-qualification.ipX5gi/build
    revision=0294a983bcd7077d8f5ca605cce19d2755deed83
    digest=1a3e6eae2b0f7a8f37907f964109aad7cab9504eee037c5aabb4901a677f698e
    ;;
  enabled|disabled)
    build=$s/gaudergrat_2022_v1/column-build-6011128
    revision=b49efa95c9841bf3c0816cfc63e0b1ca8f7fc2a2
    digest=d5f567e71c84f0ae9b3f107e517cd08191abe76712c1c773171ebe5294028955
    test -f "$build/hicar_build_provenance.txt.ready"
    if [[ $mode == enabled ]]; then export HICAR_WIND_COLUMN_REFINEMENT=1; fi
    ;;
  *) exit 2 ;;
esac
export HICAR_EXE=$build/HICAR_gpu HICAR_BUILD_PROVENANCE=$build/hicar_build_provenance.txt
grep -Fx "source_commit=$revision" "$HICAR_BUILD_PROVENANCE"
grep -Fx 'mode=release' "$HICAR_BUILD_PROVENANCE"
echo "$digest  $HICAR_EXE" | sha256sum -c -
export HICAR_SUPPORT_DIR=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/runtime_support
export HICAR_PYTHON=$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python
export HICAR_STATIC_FILE=$work/domain.nc FORCING_FILE_LIST=$work/forcing-${END_HOUR:-2}.txt
export SEGMENT_START=2022-05-${day}T00:00:00
export SEGMENT_END=$(date -u -d "2022-05-$day 00:00 UTC +${END_HOUR:-2} hours" +%FT%T)
export SEGMENT_RUN_DIR=$work/run-$SLURM_JOB_ID
mkdir "$SEGMENT_RUN_DIR"
cd "$SEGMENT_RUN_DIR"
echo "$mode" > column_mode.txt
if [[ $mode != original ]]; then
  bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
  if [[ $mode == tpi-* ]]; then
    wind_test=adjoint_projection
    echo "2fe6e3efe5ca57b1933686ce0bc1d71f62cba066a21f7cc4a287537f0fa7dceb  $build/tests/HICAR-tester" | sha256sum -c -
  elif [[ $mode == valley-* ]]; then
    wind_test=adjoint_projection
    echo "c79723ddfd88499a69206df552c0da6af3e080a8f5708cba6926767c989207da  $build/tests/HICAR-tester" | sha256sum -c -
  else
    wind_test=column_fluxes
    echo "4e92c2bdfe6e565083c4136fa1bf68605a783d32a99509ed4b8ada145326e46e  $build/tests/HICAR-tester" | sha256sum -c -
  fi
  (
    module purge || exit 1
    module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
    module load nvhpc/24.5 cray-mpich-nvhpc/8.1.30 cuda/12.3.0-gcc \
      netcdf-c/4.9.2-nvhpc netcdf-fortran/4.6.1-nvhpc \
      hdf5/1.14.3-nvhpc fftw/3.3.10-gcc
    export MPICH_GPU_SUPPORT_ENABLED=0 NVCOMPILER_ACC_SYNCHRONOUS=1
    srun -N1 -n1 --ntasks-per-node=1 --cpu-bind=none "$build/tests/HICAR-tester" wind_iterative "$wind_test"
  ) >column_test.log 2>&1
fi
export OUTPUT_PROFILE=lidar OUTPUT_INTERVAL=300
export HICAR_GPU_METRICS_INTERVAL_SECONDS=5 HICAR_ACC_SYNCHRONOUS=1
export HICAR_DISABLE_SX=0 HICAR_ALPHA_CONST=1 HICAR_WIND_ITERATIONS=${PASSES:-2}
[[ $HICAR_WIND_ITERATIONS =~ ^([1-9]|10)$ ]] || exit 2
if (( SLURM_JOB_NUM_NODES > 1 )); then
  # Use the socket path qualified by the Swiss 2020 Balfrin replay.
  export NCCL_NET=Socket NCCL_SOCKET_IFNAME='=hsn0'
  echo "Multi-node NCCL transport $NCCL_NET $NCCL_SOCKET_IFNAME"
fi
echo "$REPO_ROOT" > coordinator.txt
exec bash "$REPO_ROOT/case_studies/swiss_200m/scripts/run_rea_l_stream_chunk_balfrin.sbatch"
