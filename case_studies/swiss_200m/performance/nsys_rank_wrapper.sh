#!/usr/bin/env bash
# Profile one representative compute rank while preserving the validated
# four-GPU + one CPU-only I/O-rank Balfrin topology.
set -euo pipefail

exe=${1:?missing HICAR executable}
shift
(( $# > 0 )) || { echo "missing HICAR arguments" >&2; exit 2; }
local_id=${SLURM_LOCALID:?missing SLURM_LOCALID}
export MPICH_GPU_SUPPORT_ENABLED=0 MPICH_GPU_MANAGED_MEMORY_SUPPORT_ENABLED=0

if (( local_id == 4 )); then
  export CUDA_VISIBLE_DEVICES=
  exec numactl --physcpubind=1 --membind=0 "$exe" "$@"
fi

case "$local_id" in
  0) cpu=48; numa=3 ;;
  1) cpu=32; numa=2 ;;
  2) cpu=16; numa=1 ;;
  3) cpu=0;  numa=0 ;;
  *) echo "unexpected local rank: $local_id" >&2; exit 2 ;;
esac
export ACC_DEVICE_TYPE=nvidia ACC_DEVICE_NUM=0 CUDA_VISIBLE_DEVICES="$local_id"

if (( local_id == 0 )); then
  : "${NSYS_OUTPUT:?set the Nsight report prefix}"
  exec numactl --physcpubind="$cpu" --membind="$numa" \
    nsys profile \
      --output="$NSYS_OUTPUT" \
      --force-overwrite=false \
      --trace=cuda,openacc,nvtx,osrt \
      --sample=process-tree \
      --cpuctxsw=process-tree \
      --backtrace=dwarf \
      --stats=false \
      "$exe" "$@"
fi

exec numactl --physcpubind="$cpu" --membind="$numa" "$exe" "$@"
