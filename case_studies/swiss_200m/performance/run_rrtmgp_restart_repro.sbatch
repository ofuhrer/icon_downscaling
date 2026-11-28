#!/bin/bash -l
# Full-Swiss continuous-versus-restart qualification for GPU RRTMGP.
#SBATCH --job-name=hc-rgp-rst-repro
#SBATCH --partition=short
#SBATCH --nodes=12
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --time=00:45:00
#SBATCH --exclusive
#SBATCH --no-requeue

set -euo pipefail

qualification_root=${RRTMGP_RESTART_ROOT:?set a fresh qualification directory below the performance root}
base_nml=${RRTMGP_BASE_NML:?set the qualified full-Swiss RRTMGP input namelist}
forcing_list=${RRTMGP_FORCING_LIST:?set the validated forcing list}
static_file=${RRTMGP_STATIC_FILE:?set the validated full-Swiss runtime domain}
exe=${HICAR_EXECUTABLE:?set the qualified GPU RRTMGP executable}
expected_exe_sha256=${HICAR_EXPECTED_SHA256:?set the qualified executable SHA-256}
support=${HICAR_SUPPORT_DIR:?set the HICAR runtime support directory}
wrapper=${HICAR_RANK_WRAPPER:?set the five-rank GPU/I-O wrapper}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance
expected_nodes=${RRTMGP_EXPECTED_NODES:-12}

case "$qualification_root" in
  "$performance_root"/*) ;;
  *) echo "qualification root must be below $performance_root" >&2; exit 2 ;;
esac
test ! -e "$qualification_root"
for path in "$base_nml" "$forcing_list" "$static_file" "$static_file.ready" "$exe" "$wrapper"; do
  test -e "$path" || { echo "missing required input: $path" >&2; exit 2; }
done
test ! -e "$base_nml.ready" || test -f "$base_nml.ready"
test "$(sha256sum "$exe" | awk '{print $1}')" = "$expected_exe_sha256"
! grep -q '^[[:space:]]*restart_run[[:space:]]*=' "$base_nml"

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
test "${SLURM_JOB_NUM_NODES:?}" -eq "$expected_nodes"
test "${SLURM_NTASKS_PER_NODE:?}" -eq 5

mkdir -p "$qualification_root/continuous/output" \
  "$qualification_root/continuous/restart" \
  "$qualification_root/split/output" \
  "$qualification_root/split/restart"

for case_dir in "$qualification_root/continuous" "$qualification_root/split"; do
  for asset in NoahmpTable.TBL rrtmg_support rrtmgp_support mp_support; do
    test -e "$support/$asset"
    ln -s "$support/$asset" "$case_dir/$asset"
  done
done

make_namelist() {
  local destination=$1
  local start_date=$2
  local end_date=$3
  local output_dir=$4
  local restart_dir=$5
  local restart_date=${6:-}
  local temporary="${destination}.tmp"

  sed \
    -e "s|  start_date = .*|  start_date = '$start_date'|" \
    -e "s|  end_date = .*|  end_date = '$end_date'|" \
    -e "s|  restart_folder = .*|  restart_folder = '$restart_dir/'|" \
    -e "s|  restartinterval = .*|  restartinterval = 6|" \
    -e "s|  init_conditions_file = .*|  init_conditions_file = '$static_file'|" \
    -e "s|  forcing_file_list = .*|  forcing_file_list = '$forcing_list'|" \
    -e "s|  rad = .*|  rad = 'rrtmgp'|" \
    -e "s|  output_folder = .*|  output_folder = '$output_dir/'|" \
    -e "s|  outputinterval = .*|  outputinterval = 600|" \
    "$base_nml" >"$temporary"
  if [[ -n "$restart_date" ]]; then
    sed -i "/^&restart/a\\  restart_run = .True.\n  restart_date = '$restart_date'\n  override_check = .False." "$temporary"
  fi
  mv "$temporary" "$destination"
}

make_namelist \
  "$qualification_root/continuous/input.nml" \
  "2020-10-01 09:00:00" "2020-10-01 11:00:00" \
  "$qualification_root/continuous/output" "$qualification_root/continuous/restart"
make_namelist \
  "$qualification_root/split/input_segment1.nml" \
  "2020-10-01 09:00:00" "2020-10-01 10:00:00" \
  "$qualification_root/split/output" "$qualification_root/split/restart"
make_namelist \
  "$qualification_root/split/input_segment2.nml" \
  "2020-10-01 10:00:00" "2020-10-01 11:00:00" \
  "$qualification_root/split/output" "$qualification_root/split/restart" \
  "2020-10-01 10:00:00"

export OMP_NUM_THREADS=1
export HICAR_WIND_ADJOINT_PROJECTION=1
export HICAR_WIND_RECYCLE_DIM=0

run_leg() {
  local work_dir=$1
  local namelist=$2
  local log=$3
  (
    cd "$work_dir"
    srun --distribution=block:block --cpu-bind=none \
      "$wrapper" "$exe" "$namelist" >"$log" 2>&1
  )
  grep -q 'Simulation completed successfully!' "$log"
}

run_leg "$qualification_root/continuous" \
  "$qualification_root/continuous/input.nml" \
  "$qualification_root/continuous/model.out"
run_leg "$qualification_root/split" \
  "$qualification_root/split/input_segment1.nml" \
  "$qualification_root/split/model_segment1.out"
test -f "$qualification_root/split/restart/"*2020-10-01_10-00-00.nc
run_leg "$qualification_root/split" \
  "$qualification_root/split/input_segment2.nml" \
  "$qualification_root/split/model_segment2.out"

test "$(find "$qualification_root/continuous/output" -maxdepth 1 -type f -name '*.nc' | wc -l)" -eq 1
test "$(find "$qualification_root/split/output" -maxdepth 1 -type f -name '*.nc' | wc -l)" -eq 2
test "$(find "$qualification_root/continuous/restart" -maxdepth 1 -type f -name '*.nc' | wc -l)" -eq 2
test "$(find "$qualification_root/split/restart" -maxdepth 1 -type f -name '*.nc' | wc -l)" -eq 2

sha256sum "$exe" >"$qualification_root/executable.sha256"
sha256sum "$static_file" >"$qualification_root/static.sha256"
sha256sum "$qualification_root/continuous/input.nml" \
  "$qualification_root/split/input_segment1.nml" \
  "$qualification_root/split/input_segment2.nml" \
  >"$qualification_root/namelists.sha256"
module list 2>"$qualification_root/modules.txt"
touch "$qualification_root/run.complete"
