#!/usr/bin/env bash
# Local, from the private staging directory with the validated core subsets.
set -euo pipefail
study=$(cd "$(dirname "$0")" && pwd)
python=${PY:?set PY to the analysis environment}
root=${1:?output directory}
episodes=${2:?frozen episodes CSV}
observations=${3:?IMIS directory}
shift 3
(( $# > 0 ))
export MPLBACKEND=Agg
mkdir -p "$root"
labels=()
for spec in "$@"; do
    label=${spec%%=*}
    dx=${label#H}
    case "$label" in H250|H200|H100|H50) ;; *) exit 2;; esac
    core=${spec#*=}
    "$python" - "$core" "$dx" <<'PY'
import sys
import numpy as np
with np.load(sys.argv[1]) as d:
    if int(d["dx"])!=int(sys.argv[2]) or int(d["extent"])!=32:
        raise ValueError("Wrong domain or resolution")
    np.testing.assert_array_equal(d["time"], np.arange(0,41*3600+1,300))
PY
    "$python" "$study/beam.py" "$core" gates.csv.gz "$label"
    "$python" "$study/surfaces.py" "$core" "mlwind-$dx.npz" "$episodes" "$root/$label-surface.csv" "$label"
    "$python" "$study/quality.py" "$label-rays.csv.gz" "$episodes" "$root/$label-quality.csv"
    labels+=("$label")
done
"$python" "$study/verify.py" "$episodes" "$root" "${labels[@]}"
"$python" "$study/contrasts.py" "$root"
"$python" "$study/event_skill.py" "$root" "${labels[0]}"
"$python" "$study/crossing_plot.py" "$root"
"$python" "$study/summit.py" "$episodes" "$root" "${labels[@]}"
"$python" "$study/mast_context.py" "$episodes" context.npz "$observations" "$root/mast-context.csv" "$@"
if (( $# > 1 )); then
    "$python" "$study/compare_area.py" "$root/area.csv" "$@"
fi
