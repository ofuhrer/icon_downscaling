#!/bin/bash -l
# Run one restartable R&D segment. The campaign driver retries interrupted
# segments. The validated segment.json is published last.
#SBATCH --job-name=hicar-segment
#SBATCH --partition=preemptible
#SBATCH --nodes=2
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --time=06:00:00
#SBATCH --exclusive
#SBATCH --signal=B:TERM@60

set -euo pipefail

repo_root=${REPO_ROOT:?}
. "$repo_root/scripts/load_balfrin_site_config.sh"
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module purge || true
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load nvhpc/24.5 cray-mpich-nvhpc/8.1.30 cuda/12.3.0-gcc \
  netcdf-c/4.9.2-nvhpc netcdf-fortran/4.6.1-nvhpc \
  hdf5/1.14.3-nvhpc fftw/3.3.10-gcc

bash "$repo_root/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null

exe=${HICAR_EXE:?}
support=${HICAR_SUPPORT_DIR:?}
build_provenance=${HICAR_BUILD_PROVENANCE:?}
static=${HICAR_STATIC_FILE:?}
static_sha256=${HICAR_STATIC_SHA256:-}
mass_vertical_coordinate=${HICAR_FORCING_MASS_VERTICAL_COORDINATE:-}
forcing_list=${FORCING_FILE_LIST:?}
lbc_list=${SPARSE_LBC_FILE_LIST:-}
start=${SEGMENT_START:?}
end=${SEGMENT_END:?}
model_end=${SEGMENT_MODEL_END:-$end}
run=${SEGMENT_RUN_DIR:?}
restart_input=${RESTART_INPUT:-}
profile=${OUTPUT_PROFILE:-evaluation}
output_interval=${OUTPUT_INTERVAL:-600}
radiation_update_interval=${HICAR_RADIATION_UPDATE_INTERVAL:-600.0}
radiation_scheme=${HICAR_RADIATION_SCHEME:-rrtmgp}
rrtmgp_block_n=${HICAR_RRTMGP_BLOCK_N:-256}
streaming_start_records=${HICAR_STREAMING_START_RECORDS:-}
model_debug=${HICAR_MODEL_DEBUG:-0}
disable_sx=${HICAR_DISABLE_SX:-0}
sx_dmax=${HICAR_SX_DMAX:-600.0}
output_deflate_level=${HICAR_OUTPUT_DEFLATE_LEVEL:-0}
sensitivity_args=(--target-dx "${HICAR_TARGET_DX:-200}")
if [[ ${HICAR_ENABLE_THERMAL:-0} == 1 ]]; then
  sensitivity_args+=(--enable-thermal)
fi
if [[ ${HICAR_DISABLE_RELAX_FILTERS:-0} == 1 ]]; then
  sensitivity_args+=(--disable-relax-filters)
fi
if [[ ${HICAR_RRTMGP_DIAGNOSE_PRESSURE:-0} == 1 ]]; then
  sensitivity_args+=(--rrtmgp-diagnose-pressure)
fi
if [[ ${HICAR_RRTMGP_PRESSURE_FLOOR:-0} == 1 ]]; then
  sensitivity_args+=(--rrtmgp-pressure-floor)
fi
if [[ ${HICAR_BATCH_ADVECTION:-0} == 1 ]]; then
  sensitivity_args+=(--batch-advection)
fi
restart_override_check=${HICAR_RESTART_OVERRIDE_CHECK:-0}
wind_iterations=${HICAR_WIND_ITERATIONS:-}
previous_wind_iterations=${HICAR_PREVIOUS_WIND_ITERATIONS:-}
allow_missing_domain_height_provenance=${HICAR_ALLOW_MISSING_RESTART_DOMAIN_PROVENANCE:-0}
alpha_const=${HICAR_ALPHA_CONST:-1.0}
max_wind_speed_ms=${HICAR_MAX_WIND_SPEED_MS:-}
max_sustained_wind_speed_ms=${HICAR_MAX_SUSTAINED_WIND_SPEED_MS:-}
max_sustained_wind_speed_10m_ms=${HICAR_MAX_SUSTAINED_WIND_SPEED_10M_MS:-}
max_hourly_wind_mach=${HICAR_MAX_HOURLY_WIND_MACH:-}
allow_input_superset=${HICAR_ALLOW_INPUT_SUPERSET:-0}
acc_synchronous=${HICAR_ACC_SYNCHRONOUS:-0}
defer_uploads=${HICAR_DEFER_UPLOADS:-0}
gpu_metrics_interval=${HICAR_GPU_METRICS_INTERVAL_SECONDS:-0}
gpu_min_memory=${HICAR_GPU_MIN_MEMORY_MIB:-0}
cfl_reduction=${HICAR_CFL_REDUCTION_FACTOR:-1.6}
renderer="$repo_root/case_studies/swiss_200m/scripts/render_hicar_namelist.py"
wrapper=${HICAR_RANK_WRAPPER:-"$repo_root/case_studies/swiss_200m/scripts/gpu_rank_wrapper.sh"}
python=${HICAR_PYTHON:-python3}

for path in "$exe" "$build_provenance" "$build_provenance.ready" "$static" \
  "$forcing_list" "$renderer" "$wrapper"; do
  test -e "$path" || { echo "missing input: $path" >&2; exit 2; }
done
if test -n "$lbc_list"; then
  test -e "$lbc_list" || { echo "missing input: $lbc_list" >&2; exit 2; }
fi

mkdir -p "$run/output" "$run/restart"
base=$(basename "${static%.nc}")
end_file=${end/T/_}; end_file=${end_file//:/-}
restart="$run/restart/${base}_${end_file}.nc"
if [[ -e "$run/segment.json" || -e "$run/segment.complete" ]]; then
  PYTHONPATH="$repo_root${PYTHONPATH:+:$PYTHONPATH}" "$python" - "$run" <<'PY'
from pathlib import Path
import sys

from orchestration.segment_reports import completed_report

attempt = Path(sys.argv[1])
if completed_report(attempt) is None:
    raise SystemExit(f"{attempt}: an unpublished segment report exists. Use a new run directory.")
PY
  exit 0
fi

restart_args=()
validation_restart_args=()
if test -n "$restart_input"; then
  test -s "$restart_input" || { echo "missing restart input: $restart_input" >&2; exit 2; }
  start_file=${start/T/_}; start_file=${start_file//:/-}
  staged="$run/restart/${base}_${start_file}.nc"
  test -e "$staged" || ln -s "$(realpath "$restart_input")" "$staged"
  restart_args=(--restart-from "${start/T/ }")
  validation_restart_args=(--continued)
fi
restart_override_args=()
wind_iteration_args=()
if [[ -n "$wind_iterations" ]]; then
  wind_iteration_args=(--wind-iterations "$wind_iterations")
fi
if [[ -n "$previous_wind_iterations" ]]; then
  if [[ -z "$restart_input" || -z "$wind_iterations" || "$previous_wind_iterations" == "$wind_iterations" ]]; then
    echo "Wind iteration transition requires a restart and different iteration counts" >&2
    exit 2
  fi
  restart_override_check=1
  validation_restart_args+=(--previous-restart "$restart_input" --previous-wind-iterations "$previous_wind_iterations")
fi
if [[ "$restart_override_check" == 1 ]]; then
  test -n "$restart_input" || {
    echo "HICAR_RESTART_OVERRIDE_CHECK=1 requires RESTART_INPUT" >&2; exit 2;
  }
  restart_override_args=(--restart-override-check)
fi

read -r checkpoint_seconds integration_seconds < <("$python" - "$start" "$end" "$model_end" <<'PY'
from datetime import datetime
import sys
start, checkpoint, model_end = (datetime.fromisoformat(value) for value in sys.argv[1:])
print(int((checkpoint - start).total_seconds()), int((model_end - start).total_seconds()))
PY
)
test "$checkpoint_seconds" -gt 0 || { echo "invalid checkpoint duration" >&2; exit 2; }
test "$integration_seconds" -ge "$checkpoint_seconds" || { echo "invalid model end" >&2; exit 2; }
test $((checkpoint_seconds % output_interval)) -eq 0 || {
  echo "checkpoint duration must be divisible by output interval" >&2; exit 2;
}
test $((integration_seconds % output_interval)) -eq 0 || {
  echo "segment duration must be divisible by output interval" >&2; exit 2;
}
restart_records=$((checkpoint_seconds / output_interval))
debug_args=()
if [[ "$model_debug" == 1 ]]; then
  debug_args=(--model-debug)
fi
sx_args=()
if [[ "$disable_sx" == 1 ]]; then
  sx_args=(--disable-sx)
fi
input_validation_args=()
if [[ "$allow_input_superset" == 1 ]]; then
  input_validation_args=(--allow-input-superset)
fi
restart_provenance_args=()
if [[ "$allow_missing_domain_height_provenance" == 1 ]]; then
  restart_provenance_args=(--allow-missing-domain-height-provenance)
fi
if [[ "$profile" == wind_climatology && -n "$max_wind_speed_ms" ]] ||
   [[ "$profile" != wind_climatology && -n "$max_sustained_wind_speed_ms" ]]; then
  echo "wind ceiling does not match the output profile" >&2
  exit 2
fi
wind_validation_args=()
if test -n "$max_wind_speed_ms"; then
  wind_validation_args=(--max-wind-speed-ms "$max_wind_speed_ms")
fi
if test -n "$max_sustained_wind_speed_ms"; then
  wind_validation_args+=(--max-sustained-wind-speed-ms "$max_sustained_wind_speed_ms")
fi
if test -n "$max_sustained_wind_speed_10m_ms"; then
  wind_validation_args+=(--max-sustained-wind-speed-10m-ms "$max_sustained_wind_speed_10m_ms")
fi
if test -n "$max_hourly_wind_mach"; then
  wind_validation_args+=(--max-hourly-wind-mach "$max_hourly_wind_mach")
fi
static_identity_args=()
if test -n "$static_sha256"; then
  static_identity_args+=(--static-sha256 "$static_sha256")
fi
if test -n "$mass_vertical_coordinate"; then
  static_identity_args+=(--forcing-mass-vertical-coordinate "$mass_vertical_coordinate")
fi
sparse_lbc_args=()
boundary_validation_args=()
if test -n "$lbc_list"; then
  sparse_lbc_args=(--sparse-lbc-file-list "$lbc_list")
  boundary_validation_args=(--boundary-list "$lbc_list")
fi

forcing_render_args=(
  --static-file "$static" "${static_identity_args[@]}"
  --forcing-file-list "$forcing_list"
  "${sparse_lbc_args[@]}"
  --start-date "${start/T/ }"
  --end-date "${model_end/T/ }"
)
streaming_args=()
if [[ -n "$streaming_start_records" ]]; then
  streaming_args=(--streaming-start-records "$streaming_start_records")
fi

"$python" "$renderer" "${forcing_render_args[@]}" "${streaming_args[@]}" \
  --output-profile "$profile" \
  --cfl-reduction-factor "$cfl_reduction" \
  "${wind_iteration_args[@]}" \
  --alpha-const "$alpha_const" \
  --sx-dmax "$sx_dmax" \
  --output-deflate-level "$output_deflate_level" \
  --rrtmgp-block-n "$rrtmgp_block_n" \
  "${sensitivity_args[@]}" \
  "${debug_args[@]}" \
  "${sx_args[@]}" \
  --output-interval "$output_interval" \
  --radiation-scheme "$radiation_scheme" \
  --radiation-update-interval "$radiation_update_interval" \
  --restart-interval "$restart_records" \
  "${restart_args[@]}" \
  "${restart_override_args[@]}" \
  --output-dir "$run/output" \
  --restart-dir "$run/restart" \
  --output "$run/input.nml"

for asset in NoahmpTable.TBL rrtmg_support rrtmgp_support mp_support; do
  test -e "$support/$asset" || { echo "missing HICAR support asset: $asset" >&2; exit 2; }
  test -e "$run/$asset" || ln -s "$support/$asset" "$run/$asset"
done

export OMP_NUM_THREADS=1
# On an exclusive GPU node the rank wrapper binds to physical CPU IDs.
# Clear the allocation’s per-task CPU request, including Slurm 25's TRES
# form, so srun leaves the full node CPU set available to the wrapper.
unset SLURM_CPUS_PER_TASK SLURM_TRES_PER_TASK
nodes=${SLURM_JOB_NUM_NODES:?}
if [[ ${SLURM_CLUSTER_NAME:-} == linard ]] && (( nodes > 1 )); then
  # The default NCCL transport failed to initialize across Linard nodes.
  export NCCL_NET="${NCCL_NET:-Socket}"
  export NCCL_SOCKET_IFNAME="${NCCL_SOCKET_IFNAME:-=hsn0}"
fi
[[ "$gpu_min_memory" =~ ^(0|[1-9][0-9]*)$ ]] || {
  echo "HICAR_GPU_MIN_MEMORY_MIB must be a non-negative integer" >&2
  exit 2
}
if (( gpu_min_memory > 0 )); then
  inventory="$run/gpu_inventory.csv"
  srun --nodes="$nodes" --ntasks="$nodes" --ntasks-per-node=1 --cpu-bind=none \
    bash -e -o pipefail -c '
      node=$(hostname)
      nvidia-smi --query-gpu=index,memory.total --format=csv,noheader,nounits |
        sed "s/^/$node,/"
    ' >"$inventory"
  awk -F, -v nodes="$nodes" -v minimum="$gpu_min_memory" '
    $1 == "" || $2 !~ /^[0-3]$/ || $3 !~ /^ *[0-9]+$/ ||
      ++seen[$1, $2] != 1 || NF != 3 {
      print "Invalid GPU inventory row: " $0 > "/dev/stderr"
      bad = 1
      next
    }
    {
      per_node[$1]++
      if ($3 + 0 < minimum) {
        print "GPU below " minimum " MiB: " $0 > "/dev/stderr"
        bad = 1
      }
    }
    END {
      for (node in per_node) {
        count++
        if (per_node[node] != 4) bad = 1
      }
      if (count != nodes || NR != 4 * nodes || bad) {
        print "GPU inventory failed preflight. See " FILENAME > "/dev/stderr"
        exit 2
      }
    }
  ' "$inventory"
fi
export MPICH_GPU_SUPPORT_ENABLED=0
export MPICH_GPU_MANAGED_MEMORY_SUPPORT_ENABLED=0
export HICAR_WIND_ADJOINT_PROJECTION=1
export HICAR_WIND_RECYCLE_DIM=0
if [[ "$acc_synchronous" == 1 ]]; then
  export NVCOMPILER_ACC_SYNCHRONOUS=1
else
  unset NVCOMPILER_ACC_SYNCHRONOUS
fi
case "$defer_uploads" in
  0)
    unset NVCOMPILER_ACC_DEFER_UPLOADS NVCOMPILER_ACC_DEFER_UPLOADS_THRESHOLD
    ;;
  1)
    [[ "$acc_synchronous" == 0 ]] || {
      echo "HICAR_DEFER_UPLOADS=1 is incompatible with HICAR_ACC_SYNCHRONOUS=1" >&2
      exit 2
    }
    export NVCOMPILER_ACC_DEFER_UPLOADS=1
    export NVCOMPILER_ACC_DEFER_UPLOADS_THRESHOLD=1
    ;;
  *) echo "HICAR_DEFER_UPLOADS must be 0 or 1" >&2; exit 2 ;;
esac
[[ "$gpu_metrics_interval" =~ ^[0-9]+$ ]] || {
  echo "HICAR_GPU_METRICS_INTERVAL_SECONDS must be a non-negative integer" >&2
  exit 2
}

child=
gpu_metrics_child=
stop_gpu_metrics() {
  test -z "$gpu_metrics_child" || kill -TERM "$gpu_metrics_child" 2>/dev/null || true
  wait "$gpu_metrics_child" 2>/dev/null || true
  gpu_metrics_child=
}
terminate() {
  test -z "$child" || kill -TERM "$child" 2>/dev/null || true
  wait "$child" 2>/dev/null || true
  stop_gpu_metrics
  exit 143
}
trap terminate TERM INT
trap stop_gpu_metrics EXIT

cd "$run"
if ! srun --nodes=1 --ntasks=1 --ntasks-per-node=1 --cpu-bind=none \
    "$wrapper" "$exe" --check-nml "$run/input.nml" >"$run/namelist_check.out" 2>&1 ||
   ! grep -Fq 'Namelist options check complete.' "$run/namelist_check.out"; then
  cat "$run/namelist_check.out" >&2
  exit 2
fi
if (( gpu_metrics_interval > 0 )); then
  command -v nvidia-smi >/dev/null || {
    echo "nvidia-smi is required when GPU metrics sampling is enabled" >&2
    exit 2
  }
  metrics="$run/gpu_metrics_first_node.csv"
  (
    printf 'epoch_seconds,node,index,memory_used_mib,memory_total_mib,utilization_gpu_percent\n'
    node=$(hostname)
    while true; do
      epoch=$(date +%s)
      nvidia-smi \
        --query-gpu=index,memory.used,memory.total,utilization.gpu \
        --format=csv,noheader,nounits | sed "s/^/$epoch,$node,/"
      sleep "$gpu_metrics_interval"
    done
  ) >"$metrics" &
  gpu_metrics_child=$!
fi
srun --distribution=block:block --cpu-bind=none "$wrapper" "$exe" "$run/input.nml" \
  >"$run/model.out" 2>&1 &
child=$!
if wait "$child"; then
  :
else
  model_status=$?
  if [[ -n "$streaming_start_records" ]] && grep -qi 'timed out waiting for ready file' "$run/model.out"; then
    touch "$run/segment.forcing_timeout"
  fi
  exit "$model_status"
fi
child=
stop_gpu_metrics

grep -q 'Simulation completed successfully!' "$run/model.out"
grep -q 'HICAR discretely adjoint wind projection enabled' "$run/model.out"
validation_log="$run/.segment-validation.stderr.partial"
if [[ -n "$streaming_start_records" ]] && ! "$python" "$renderer" \
  "${forcing_render_args[@]}" --validate-forcing-only \
  --output-dir "$run/output" --restart-dir "$run/restart" --output "$run/input.nml" \
  2>"$validation_log"; then
  cat "$validation_log" >&2
  mv "$validation_log" "$run/segment.validation_failed"
  exit 42
fi
if "$python" "$repo_root/case_studies/swiss_200m/validation/validate_segment.py" \
  --output-dir "$run/output" --restart "$restart" --start "$start" --end "$model_end" \
  --restart-time "$end" \
  --output-interval "$output_interval" --output-profile "$profile" --forcing-list "$forcing_list" \
  --radiation-scheme "$radiation_scheme" \
  --radiation-update-interval "$radiation_update_interval" \
  --alpha-const "$alpha_const" \
  "${wind_validation_args[@]}" \
  "${wind_iteration_args[@]}" \
  "${boundary_validation_args[@]}" "${validation_restart_args[@]}" \
  "${restart_provenance_args[@]}" \
  "${input_validation_args[@]}" \
  >"$run/.segment.json.partial" 2>"$validation_log"; then
  cat "$validation_log" >&2
else
  validation_status=$?
  cat "$validation_log" >&2
  if (( validation_status == 42 )); then
    mv "$validation_log" "$run/segment.validation_failed"
  fi
  exit "$validation_status"
fi

"$python" - "$run/.segment.json.partial" "$start" "$end" "$model_end" "$static" \
  "$exe" "$restart" "$build_provenance" "$restart_override_check" <<'PY'
import json, pathlib, re, sys
report, start, end, model_end, static, exe, restart, provenance, override = sys.argv[1:]
build = dict(
    line.split("=", 1)
    for line in pathlib.Path(provenance).read_text().splitlines()
    if "=" in line and not line.startswith("---")
)
commit = build.get("source_commit", "")
if re.fullmatch(r"[0-9a-f]{40}", commit) is None:
    raise ValueError(f"invalid source_commit in HICAR build provenance: {commit!r}")
validation = json.loads(pathlib.Path(report).read_text())
validation.update({
    "status": "complete",
    "start": start, "end": end, "model_end": model_end, "hicar_commit": commit,
    "static": static, "executable": exe, "restart": restart,
    "hicar_build_provenance": provenance,
    "restart_override_check": override == "1",
})
pathlib.Path(report).write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
PY
mv "$run/.segment.json.partial" "$run/segment.json"
