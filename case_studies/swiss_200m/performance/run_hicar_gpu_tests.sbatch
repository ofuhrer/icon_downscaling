#!/bin/bash -l
# Run a clean GPU HICAR unit-test executable on one assigned A100.
#SBATCH --job-name=hc-gpu-tests
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:1
#SBATCH --time=00:20:00
#SBATCH --no-requeue

set -euo pipefail

tester=${HICAR_TEST_EXECUTABLE:?set the clean HICAR-tester executable}
result_dir=${HICAR_TEST_RESULT_DIR:?set a fresh result directory below the performance root}
test_work_dir=${HICAR_TEST_WORK_DIR:?set a HICAR run directory beside populated tests/Test_Cases}
test_suite=${HICAR_TEST_SUITE:-}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance

case "$result_dir" in "$performance_root"/*) ;; *) exit 2 ;; esac
test -x "$tester"
test -d "$test_work_dir"
test -d "$test_work_dir/../tests/Test_Cases"
test ! -e "$result_dir"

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
test "$partition_name" = short

mkdir -p "$result_dir"
export MPICH_GPU_SUPPORT_ENABLED=0
export MPICH_GPU_MANAGED_MEMORY_SUPPORT_ENABLED=0
cd "$test_work_dir"
test_args=()
if [[ -n "$test_suite" ]]; then
  test_args=(-v "$test_suite")
fi
srun "$tester" "${test_args[@]}" >"$result_dir/test.out" 2>"$result_dir/test.err"
if [[ ! -s "$result_dir/test.out" && ! -s "$result_dir/test.err" ]]; then
    echo "Test executable produced no output" >&2
    exit 2
fi
sha256sum "$tester" >"$result_dir/tester.sha256"
touch "$result_dir/tests.complete"
