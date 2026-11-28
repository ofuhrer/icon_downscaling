#!/bin/bash -l
# Validate and mark a completed model run after wrapper-only bookkeeping failure.
#SBATCH --job-name=hc-rgp-rst-final
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --time=00:20:00
#SBATCH --no-requeue

set -euo pipefail

qualification_root=${RRTMGP_RESTART_ROOT:?set the completed qualification directory}
exe=${HICAR_EXECUTABLE:?set the qualified GPU RRTMGP executable}
static_file=${RRTMGP_STATIC_FILE:?set the validated full-Swiss runtime domain}
python_exe=${HICAR_STATIC_PYTHON:-/scratch/mch/olifu/icon_hicar/venv_static/bin/python}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance

case "$qualification_root" in "$performance_root"/*) ;; *) exit 2 ;; esac
test ! -e "$qualification_root/run.complete"

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short

for log in "$qualification_root/continuous/model.out" \
  "$qualification_root/split/model_segment1.out" \
  "$qualification_root/split/model_segment2.out"; do
  grep -q 'Simulation completed successfully!' "$log"
done
mapfile -t continuous_outputs < <(find "$qualification_root/continuous/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t split_outputs < <(find "$qualification_root/split/output" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t continuous_restarts < <(find "$qualification_root/continuous/restart" -maxdepth 1 -type f -name '*.nc' | sort)
mapfile -t split_restarts < <(find "$qualification_root/split/restart" -maxdepth 1 -type f -name '*.nc' | sort)
test "${#continuous_outputs[@]}" -eq 1
test "${#split_outputs[@]}" -eq 2
test "${#continuous_restarts[@]}" -eq 2
test "${#split_restarts[@]}" -eq 2

"$python_exe" - "${continuous_outputs[0]}" "${split_outputs[0]}" "${split_outputs[1]}" <<'PY'
import sys
from netCDF4 import Dataset
expected = (13, 7, 6)
observed = []
for path in sys.argv[1:]:
    with Dataset(path) as dataset:
        observed.append(len(dataset.dimensions["time"]))
if tuple(observed) != expected:
    raise SystemExit(f"unexpected output time counts: {observed} != {expected}")
PY

sha256sum "$exe" >"$qualification_root/executable.sha256"
sha256sum "$static_file" >"$qualification_root/static.sha256"
sha256sum "$qualification_root/continuous/input.nml" \
  "$qualification_root/split/input_segment1.nml" \
  "$qualification_root/split/input_segment2.nml" \
  >"$qualification_root/namelists.sha256"
touch "$qualification_root/run.complete"
