#!/bin/bash -l
# Run one isolated daylight radiation experiment; Slurm nodes may be overridden.
#SBATCH --job-name=hc-rad-match
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --time=00:45:00
#SBATCH --exclusive
#SBATCH --no-requeue

set -euo pipefail

run_dir=${RADIATION_RUN_DIR:?set a fresh run directory below the performance root}
scheme=${RADIATION_SCHEME:?set rrtmg or rrtmgp}
static_file=${RADIATION_STATIC_FILE:?set a validated runtime domain}
base_nml=${RADIATION_BASE_NML:?set a national-reference input.nml}
forcing_dir=${RADIATION_FORCING_DIR:?set the existing autumn forcing directory}
exe=${HICAR_EXECUTABLE:-/scratch/mch/olifu/icon_hicar/rd/reference_setup/build/hicar-gpu-nccl-4a425677/HICAR_gpu}
expected_exe_sha256=${HICAR_EXPECTED_SHA256:-}
support=${HICAR_SUPPORT_DIR:-/scratch/mch/olifu/icon_hicar/rd/reference_setup/source/coordinator-sxoff-v1/HICAR/run}
wrapper=${HICAR_RANK_WRAPPER:-/scratch/mch/olifu/icon_hicar/rd/reference_setup/source/coordinator-sxoff-v1/case_studies/swiss_200m/scripts/gpu_rank_wrapper.sh}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance
preserve_output_vars=${RADIATION_PRESERVE_OUTPUT_VARS:-0}
start_date=${RADIATION_START_DATE:-2020-10-01 09:00:00}
end_date=${RADIATION_END_DATE:-2020-10-01 11:00:00}
require_restart=${RADIATION_REQUIRE_RESTART:-1}
append_horizontal_sw=${RADIATION_APPEND_HORIZONTAL_SW:-0}

case "$scheme" in rrtmg|rrtmgp) ;; *) echo "invalid RADIATION_SCHEME: $scheme" >&2; exit 2 ;; esac
case "$preserve_output_vars" in 0|1) ;; *) echo "RADIATION_PRESERVE_OUTPUT_VARS must be 0 or 1" >&2; exit 2 ;; esac
case "$require_restart" in 0|1) ;; *) echo "RADIATION_REQUIRE_RESTART must be 0 or 1" >&2; exit 2 ;; esac
case "$append_horizontal_sw" in 0|1) ;; *) echo "RADIATION_APPEND_HORIZONTAL_SW must be 0 or 1" >&2; exit 2 ;; esac
case "$run_dir" in "$performance_root"/*) ;; *) echo "run directory must be below $performance_root" >&2; exit 2 ;; esac
test ! -e "$run_dir"
for path in "$static_file" "$static_file.ready" "$base_nml" "$exe" "$wrapper"; do
  test -e "$path" || { echo "missing required input: $path" >&2; exit 2; }
done
if [[ -n "$expected_exe_sha256" ]]; then
  test "$(sha256sum "$exe" | awk '{print $1}')" = "$expected_exe_sha256"
fi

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

mkdir -p "$run_dir/output" "$run_dir/restart"
cat >"$run_dir/forcing.txt" <<EOF
"$forcing_dir/rea_l_hicar_20201001_0800.nc"
"$forcing_dir/rea_l_hicar_20201001_0900.nc"
"$forcing_dir/rea_l_hicar_20201001_1000.nc"
"$forcing_dir/rea_l_hicar_20201001_1100.nc"
"$forcing_dir/rea_l_hicar_20201001_1200.nc"
EOF
while IFS= read -r forcing_file; do
  forcing_file=${forcing_file#\"}
  forcing_file=${forcing_file%\"}
  test -f "$forcing_file"
  test -f "$forcing_file.ready"
done <"$run_dir/forcing.txt"

sed_args=(
  -e "s|  start_date = .*|  start_date = '$start_date'|" \
  -e "s|  end_date = .*|  end_date = '$end_date'|" \
  -e "s|  restart_folder = .*|  restart_folder = '$run_dir/restart/'|" \
  -e "s|  restartinterval = .*|  restartinterval = 12|" \
  -e "s|  init_conditions_file = .*|  init_conditions_file = '$static_file'|" \
  -e "s|  forcing_file_list = .*|  forcing_file_list = '$run_dir/forcing.txt'|" \
  -e "s|  rad = .*|  rad = '$scheme'|" \
  -e "s|  output_folder = .*|  output_folder = '$run_dir/output/'|" \
  -e "s|  outputinterval = .*|  outputinterval = 600|"
)
if [[ "$preserve_output_vars" -eq 0 ]]; then
  sed_args+=(
    -e "s|  output_vars = .*|  output_vars = 'rsds', 'lwtr', 'swtb', 'swtd', 'psfc', 'taix', 'u10m', 'v10m'|"
  )
fi
sed "${sed_args[@]}" "$base_nml" >"$run_dir/input.nml"
if [[ "$append_horizontal_sw" -eq 1 ]]; then
  sed -i "/  output_vars = /s|$|, 'shortwave_direct_horizontal', 'shortwave_diffuse_horizontal'|" \
    "$run_dir/input.nml"
fi
if [[ "$scheme" == rrtmgp ]]; then
  sed -i "/  update_interval_rad = /a\\  rrtmgp_block_N = 256" "$run_dir/input.nml"
fi

for asset in NoahmpTable.TBL rrtmg_support rrtmgp_support mp_support; do
  test -e "$support/$asset" || {
    echo "missing HICAR support asset: $support/$asset" >&2
    exit 2
  }
  ln -s "$support/$asset" "$run_dir/$asset"
done

export OMP_NUM_THREADS=1
export HICAR_WIND_ADJOINT_PROJECTION=1
export HICAR_WIND_RECYCLE_DIM=0
cd "$run_dir"
srun --distribution=block:block --cpu-bind=none "$wrapper" "$exe" "$run_dir/input.nml" \
  >"$run_dir/model.out" 2>&1

grep -q 'Simulation completed successfully!' "$run_dir/model.out"
test "$(find "$run_dir/output" -maxdepth 1 -type f -name '*.nc' | wc -l)" -ge 1
test "$(find "$run_dir/restart" -maxdepth 1 -type f -name '*.nc' | wc -l)" -eq "$require_restart"
sha256sum "$exe" >"$run_dir/executable.sha256"
sha256sum "$static_file" >"$run_dir/static.sha256"
sha256sum "$run_dir/input.nml" >"$run_dir/input.sha256"
module list 2>"$run_dir/modules.txt"
touch "$run_dir/run.complete"
