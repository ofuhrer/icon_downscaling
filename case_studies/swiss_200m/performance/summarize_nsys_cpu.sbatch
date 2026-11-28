#!/bin/bash -l
# Query an existing Nsight SQLite export on a CPU/post-processing node.
#SBATCH --job-name=hc-nsys-cpu
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:20:00
#SBATCH --no-requeue

set -euo pipefail
: "${NSYS_SQLITE:?set the Nsight SQLite input}"
: "${NSYS_CPU_SUMMARIZER:?set summarize_nsys_cpu.py}"
: "${NSYS_CPU_OUTPUT:?set a fresh output CSV}"
test -s "$NSYS_SQLITE"
test -s "$NSYS_CPU_SUMMARIZER"
test ! -e "$NSYS_CPU_OUTPUT" || { echo "refusing existing output: $NSYS_CPU_OUTPUT" >&2; exit 2; }

[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short || { echo "expected pp-short partition" >&2; exit 2; }

python3 "$NSYS_CPU_SUMMARIZER" "$NSYS_SQLITE" >"$NSYS_CPU_OUTPUT"
