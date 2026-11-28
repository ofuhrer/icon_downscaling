#!/bin/bash -l
# Exact output, join-checkpoint, and endpoint comparison for restart qualification.
#SBATCH --job-name=hc-rgp-rst-cmp
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=00:30:00
#SBATCH --no-requeue

set -euo pipefail

qualification_root=${RRTMGP_RESTART_ROOT:?set the completed qualification directory}
result_dir=${RRTMGP_RESTART_RESULT:?set a fresh result directory below the performance root}
validation_dir=${COMPARE_VALIDATION_DIR:?set the coordinator validation directory}
python_exe=${HICAR_STATIC_PYTHON:-/scratch/mch/olifu/icon_hicar/venv_static/bin/python}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance

case "$qualification_root" in "$performance_root"/*) ;; *) exit 2 ;; esac
case "$result_dir" in "$performance_root"/*) ;; *) exit 2 ;; esac
test -f "$qualification_root/run.complete"
test ! -e "$result_dir"
test -f "$validation_dir/compare_output_slices_exact.py"
test -f "$validation_dir/compare_restart_states_exact.py"

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short

mapfile -t continuous_outputs < <(find "$qualification_root/continuous/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t split_outputs < <(find "$qualification_root/split/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t continuous_restarts < <(find "$qualification_root/continuous/restart" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t split_restarts < <(find "$qualification_root/split/restart" -maxdepth 1 -type f -name '*.nc' | sort)
test "${#continuous_outputs[@]}" -eq 1
test "${#split_outputs[@]}" -eq 2
test "${#continuous_restarts[@]}" -eq 2
test "${#split_restarts[@]}" -eq 2

mkdir -p "$result_dir/output_slices" "$result_dir/restarts"
read -r continuous_times split_first_times split_second_times < <(
  "$python_exe" - "${continuous_outputs[0]}" "${split_outputs[0]}" "${split_outputs[1]}" <<'PY'
import sys
from netCDF4 import Dataset
with (Dataset(sys.argv[1]) as continuous,
      Dataset(sys.argv[2]) as split_first,
      Dataset(sys.argv[3]) as split_second):
    print(len(continuous.dimensions["time"]),
          len(split_first.dimensions["time"]),
          len(split_second.dimensions["time"]))
PY
)
test "$continuous_times" -eq 13
test "$split_first_times" -eq 7
test "$split_second_times" -eq 6

comparison_exit=0
for ((index=0; index<split_first_times; index++)); do
  "$python_exe" "$validation_dir/compare_output_slices_exact.py" \
    "${continuous_outputs[0]}" "${split_outputs[0]}" \
    --left-time-index "$index" --right-time-index "$index" \
    --output "$result_dir/output_slices/$(printf '%03d' "$index").json" || comparison_exit=1
done
for ((right_index=0; right_index<split_second_times; right_index++)); do
  left_index=$((split_first_times + right_index))
  "$python_exe" "$validation_dir/compare_output_slices_exact.py" \
    "${continuous_outputs[0]}" "${split_outputs[1]}" \
    --left-time-index "$left_index" --right-time-index "$right_index" \
    --output "$result_dir/output_slices/$(printf '%03d' "$left_index").json" || comparison_exit=1
done

for index in 0 1; do
  label=endpoint
  [[ "$index" -eq 0 ]] && label=join
  "$python_exe" "$validation_dir/compare_restart_states_exact.py" \
    "${continuous_restarts[$index]}" "${split_restarts[$index]}" \
    --include-coordinate-variables \
    --output "$result_dir/restarts/${label}.json" || comparison_exit=1
done

"$python_exe" - "$result_dir" "$comparison_exit" <<'PY'
import json
import os
from pathlib import Path
import sys

root = Path(sys.argv[1])
outputs = [json.loads(path.read_text()) for path in sorted((root / "output_slices").glob("*.json"))]
join = json.loads((root / "restarts/join.json").read_text())
endpoint = json.loads((root / "restarts/endpoint.json").read_text())
summary = {
    "output_time_count": len(outputs),
    "output_equal_by_index": [
        bool(report["bitwise_equal_selected_output_state"]) for report in outputs
    ],
    "first_differing_output_index": next(
        (index for index, report in enumerate(outputs)
         if not report["bitwise_equal_selected_output_state"]),
        None,
    ),
    "join_restart_bitwise_equal": bool(join["bitwise_equal_model_core_state"]),
    "join_restart_compared_variables": join["schema"]["compared_variable_count"],
    "endpoint_restart_bitwise_equal": bool(endpoint["bitwise_equal_model_core_state"]),
    "endpoint_restart_compared_variables": endpoint["schema"]["compared_variable_count"],
    "comparison_exit": int(sys.argv[2]),
}
temporary = root / ".summary.json.tmp"
temporary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
os.replace(temporary, root / "summary.json")
PY
touch "$result_dir/comparison.complete"
exit "$comparison_exit"
