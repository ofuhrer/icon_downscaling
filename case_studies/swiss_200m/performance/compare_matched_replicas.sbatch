#!/bin/bash -l
# Exact comparison of two completed matched-domain radiation replicas.
#SBATCH --job-name=hc-rad-compare
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=00:30:00
#SBATCH --no-requeue

set -euo pipefail

left_dir=${COMPARE_LEFT_DIR:?set the left completed run directory}
right_dir=${COMPARE_RIGHT_DIR:?set the right completed run directory}
result_dir=${COMPARE_RESULT_DIR:?set a fresh result directory below the performance root}
validation_dir=${COMPARE_VALIDATION_DIR:?set the coordinator validation directory}
python_exe=${HICAR_STATIC_PYTHON:-/scratch/mch/olifu/icon_hicar/venv_static/bin/python}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance
output_only=${COMPARE_OUTPUT_ONLY:-0}

case "$result_dir" in "$performance_root"/*) ;; *) echo "result directory must be below $performance_root" >&2; exit 2 ;; esac
test ! -e "$result_dir"
case "$output_only" in 0|1) ;; *) echo "COMPARE_OUTPUT_ONLY must be 0 or 1" >&2; exit 2 ;; esac
if [[ "$output_only" -eq 0 ]]; then
  test -f "$left_dir/run.complete"
  test -f "$right_dir/run.complete"
else
  grep -q 'Simulation completed successfully!' "$left_dir/model.out"
  grep -q 'Simulation completed successfully!' "$right_dir/model.out"
fi
test -f "$validation_dir/compare_output_slices_exact.py"
test -f "$validation_dir/compare_restart_states_exact.py"

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short

mapfile -t left_outputs < <(find "$left_dir/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t right_outputs < <(find "$right_dir/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t left_restarts < <(find "$left_dir/restart" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t right_restarts < <(find "$right_dir/restart" -maxdepth 1 -type f -name '*.nc' | sort)
test "${#left_outputs[@]}" -eq 1
test "${#right_outputs[@]}" -eq 1
if [[ "$output_only" -eq 0 ]]; then
  test "${#left_restarts[@]}" -eq 1
  test "${#right_restarts[@]}" -eq 1
fi

mkdir -p "$result_dir/output_slices"
time_count=$("$python_exe" - "${left_outputs[0]}" "${right_outputs[0]}" <<'PY'
import sys
from netCDF4 import Dataset
with Dataset(sys.argv[1]) as left, Dataset(sys.argv[2]) as right:
    assert len(left.dimensions["time"]) == len(right.dimensions["time"])
    print(len(left.dimensions["time"]))
PY
)

comparison_exit=0
for ((index=0; index<time_count; index++)); do
  "$python_exe" "$validation_dir/compare_output_slices_exact.py" \
    "${left_outputs[0]}" "${right_outputs[0]}" \
    --left-time-index "$index" --right-time-index "$index" \
    --output "$result_dir/output_slices/$(printf '%03d' "$index").json" || comparison_exit=1
done
if [[ "$output_only" -eq 0 ]]; then
  "$python_exe" "$validation_dir/compare_restart_states_exact.py" \
    "${left_restarts[0]}" "${right_restarts[0]}" \
    --include-coordinate-variables --output "$result_dir/restart.json" || comparison_exit=1
fi

"$python_exe" - "$result_dir" "$comparison_exit" <<'PY'
import json
import os
from pathlib import Path
import sys

root = Path(sys.argv[1])
reports = [json.loads(path.read_text()) for path in sorted((root / "output_slices").glob("*.json"))]
restart_path = root / "restart.json"
restart = json.loads(restart_path.read_text()) if restart_path.exists() else None
summary = {
    "output_time_count": len(reports),
    "output_equal_by_index": [
        bool(report["bitwise_equal_selected_output_state"]) for report in reports
    ],
    "first_differing_output_index": next(
        (index for index, report in enumerate(reports)
         if not report["bitwise_equal_selected_output_state"]),
        None,
    ),
    "restart_bitwise_equal": (
        bool(restart["bitwise_equal_model_core_state"]) if restart is not None else None
    ),
    "comparison_exit": int(sys.argv[2]),
}
temporary = root / ".summary.json.tmp"
temporary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
os.replace(temporary, root / "summary.json")
PY
touch "$result_dir/comparison.complete"
exit "$comparison_exit"
