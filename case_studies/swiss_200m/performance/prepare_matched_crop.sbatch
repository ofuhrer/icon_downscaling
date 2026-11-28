#!/bin/bash -l
# Prepare a parameterized national-domain crop for performance experiments.
# The authoritative national runtime file is read-only; output is isolated.
#SBATCH --job-name=hc-perf-crop
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=00:30:00
#SBATCH --no-requeue

set -euo pipefail

source_file=${CROP_SOURCE_FILE:?set the authoritative runtime-domain file}
output_file=${CROP_OUTPUT_FILE:?set a fresh output below the performance root}
crop_script=${CROP_SCRIPT:?set scripts/crop_static_domain.py from the coordinator checkout}
python_exe=${HICAR_STATIC_PYTHON:-/scratch/mch/olifu/icon_hicar/venv_static/bin/python}
performance_root=/scratch/mch/olifu/icon_hicar/rd/performance
x_start=${CROP_X_START:-783}
x_stop=${CROP_X_STOP:-1278}
y_start=${CROP_Y_START:-468}
y_stop=${CROP_Y_STOP:-963}

case "$output_file" in
  "$performance_root"/*) ;;
  *) echo "CROP_OUTPUT_FILE must be below $performance_root" >&2; exit 2 ;;
esac
test -f "$source_file"
test -f "$source_file.ready"
test -f "$crop_script"
test -x "$python_exe"
test ! -e "$output_file"
test ! -e "$output_file.ready"

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short

mkdir -p "$(dirname "$output_file")"
"$python_exe" "$crop_script" \
  --source "$source_file" \
  --output "$output_file" \
  --x-start "$x_start" --x-stop "$x_stop" \
  --y-start "$y_start" --y-stop "$y_stop" \
  --blend-width-km 30

"$python_exe" - "$output_file" "$x_start" "$x_stop" "$y_start" "$y_stop" <<'PY'
import sys
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

path = Path(sys.argv[1])
x_start, x_stop, y_start, y_stop = map(int, sys.argv[2:])
with Dataset(path) as ds:
    assert len(ds.dimensions["x"]) == x_stop - x_start
    assert len(ds.dimensions["y"]) == y_stop - y_start
    assert len(ds.dimensions["level"]) == 80
    for name in ("lat", "lon", "topo", "topo_highres", "topo_driving"):
        values = np.asarray(ds.variables[name][:])
        assert values.shape[-2:] == (y_stop - y_start, x_stop - x_start), (name, values.shape)
        assert np.isfinite(values).all(), name
    assert ds.getncattr("crop_source").endswith(
        f"x[{x_start}:{x_stop}], y[{y_start}:{y_stop}]"
    )
PY

sha256sum "$source_file" >"$output_file.source.sha256"
sha256sum "$output_file" >"$output_file.sha256"
touch "$output_file.ready"
