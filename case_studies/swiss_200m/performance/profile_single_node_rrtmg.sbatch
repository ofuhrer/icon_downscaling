#!/bin/bash -l
# Isolated one-node RRTMG profile using the existing 701x701 Alpine bridge
# inputs. The immutable campaign directories are read-only inputs.
#SBATCH --job-name=hc-rrtmg-prof
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --time=00:45:00
#SBATCH --exclusive
#SBATCH --no-requeue

set -euo pipefail

: "${PROFILE_RUN_DIR:?set a fresh run directory below the performance scratch root}"
: "${PROFILE_SCRIPT_DIR:?set the directory containing nsys_rank_wrapper.sh}"
profile_with_nsys=${PROFILE_WITH_NSYS:-1}
case "$profile_with_nsys" in 0|1) ;; *) echo "PROFILE_WITH_NSYS must be 0 or 1" >&2; exit 2 ;; esac

performance_root=/scratch/mch/olifu/icon_hicar/rd/performance
case "$PROFILE_RUN_DIR" in
  "$performance_root"/*) ;;
  *) echo "PROFILE_RUN_DIR must be below $performance_root" >&2; exit 2 ;;
esac
test ! -e "$PROFILE_RUN_DIR" || { echo "refusing existing run directory: $PROFILE_RUN_DIR" >&2; exit 2; }

[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module purge || true
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load nvhpc/24.5 cray-mpich-nvhpc/8.1.30 cuda/12.3.0-gcc \
  netcdf-c/4.9.2-nvhpc netcdf-fortran/4.6.1-nvhpc \
  hdf5/1.14.3-nvhpc fftw/3.3.10-gcc

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = short || { echo "expected short partition" >&2; exit 2; }

exe=/scratch/mch/olifu/icon_hicar/rd/reference_setup/build/hicar-gpu-nccl-4a425677/HICAR_gpu
support=/scratch/mch/olifu/icon_hicar/rd/reference_setup/source/coordinator-sxoff-v1/HICAR/run
base_run=/scratch/mch/olifu/icon_hicar/rd/pilot/e89b3f0c/replicate_a/winter/000_20200210_0000_20200210_0200/attempt-1
if [[ "$profile_with_nsys" == 1 ]]; then
  wrapper="$PROFILE_SCRIPT_DIR/nsys_rank_wrapper.sh"
else
  wrapper=/scratch/mch/olifu/icon_hicar/rd/reference_setup/source/coordinator-sxoff-v1/case_studies/swiss_200m/scripts/gpu_rank_wrapper.sh
fi
for path in "$exe" "$base_run/input.nml" "$wrapper"; do
  test -e "$path" || { echo "missing input: $path" >&2; exit 2; }
done
if [[ "$profile_with_nsys" == 1 ]]; then
  command -v nsys
  nsys --version
fi

mkdir -p "$PROFILE_RUN_DIR/output" "$PROFILE_RUN_DIR/restart"
sed \
  -e "s|  end_date = .*|  end_date = '2020-02-10 00:30:00'|" \
  -e "s|  restart_folder = .*|  restart_folder = '$PROFILE_RUN_DIR/restart/'|" \
  -e "s|  restartinterval = .*|  restartinterval = 1|" \
  -e "s|  rad = 'rrtmgp'|  rad = 'rrtmg'|" \
  -e "s|  Sx = .True.|  Sx = .False.|" \
  -e "s|  output_folder = .*|  output_folder = '$PROFILE_RUN_DIR/output/'|" \
  -e "s|  outputinterval = .*|  outputinterval = 1800|" \
  -e "s|  output_vars = .*|  output_vars = 'precipitation', 'psfc', 'taix', 'u10m', 'v10m'|" \
  "$base_run/input.nml" >"$PROFILE_RUN_DIR/input.nml"

for asset in NoahmpTable.TBL rrtmg_support rrtmgp_support mp_support; do
  test -e "$support/$asset" || { echo "missing support asset: $asset" >&2; exit 2; }
  ln -s "$support/$asset" "$PROFILE_RUN_DIR/$asset"
done

export OMP_NUM_THREADS=1
export HICAR_WIND_ADJOINT_PROJECTION=1
export HICAR_WIND_RECYCLE_DIM=0
export NSYS_OUTPUT="$PROFILE_RUN_DIR/nsys-rank0"

cd "$PROFILE_RUN_DIR"
srun --distribution=block:block --cpu-bind=none "$wrapper" "$exe" "$PROFILE_RUN_DIR/input.nml" \
  >"$PROFILE_RUN_DIR/model.out" 2>&1

grep -q 'Simulation completed successfully!' "$PROFILE_RUN_DIR/model.out"
if [[ "$profile_with_nsys" == 1 ]]; then
  test -s "$PROFILE_RUN_DIR/nsys-rank0.nsys-rep"
  nsys stats --force-export=true \
    --report cuda_gpu_kern_sum,cuda_gpu_mem_time_sum,cuda_gpu_mem_size_sum,openacc_sum,cuda_api_sum \
    --format csv "$PROFILE_RUN_DIR/nsys-rank0.nsys-rep" \
    >"$PROFILE_RUN_DIR/nsys-summary.csv"
fi

sha256sum "$exe" >"$PROFILE_RUN_DIR/executable.sha256"
module list 2>"$PROFILE_RUN_DIR/modules.txt"
