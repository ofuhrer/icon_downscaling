#!/bin/bash -l
# Convert a potentially large Nsight report and emit bounded summary tables on
# a CPU/post-processing node rather than a Balfrin login node.
#SBATCH --job-name=hc-nsys-stats
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --no-requeue

set -euo pipefail
: "${NSYS_REPORT:?set the Nsight .nsys-rep input}"
: "${NSYS_STATS_DIR:?set a fresh output directory}"
test -s "$NSYS_REPORT"
test ! -e "$NSYS_STATS_DIR" || { echo "refusing existing stats directory: $NSYS_STATS_DIR" >&2; exit 2; }

[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module purge || true
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load nvhpc/24.5

partition_name=${SLURM_JOB_PARTITION:?}
partition=$(scontrol show partition "$partition_name" -o)
case "$partition" in
  *AllowGroups=ALL*|*AllowGroups=s83*) ;;
  *) echo "$partition_name is not currently allowed for group s83" >&2; exit 2 ;;
esac
test "$partition_name" = pp-short || { echo "expected pp-short partition" >&2; exit 2; }

mkdir -p "$NSYS_STATS_DIR"
report_base="$NSYS_STATS_DIR/profile"
nsys export --type sqlite --output "$report_base.sqlite" "$NSYS_REPORT"
nsys stats \
  --report cuda_api_gpu_sum,cuda_gpu_kern_sum,cuda_gpu_mem_time_sum,cuda_gpu_mem_size_sum,openacc_sum,cuda_api_sum,osrt_sum \
  --format csv "$report_base.sqlite" >"$NSYS_STATS_DIR/summary.csv"
python3 -c 'import sqlite3, sys; db=sqlite3.connect(sys.argv[1]); print("\n".join(row[0] for row in db.execute("select name from sqlite_master where type=\"table\" order by name")))' \
  "$report_base.sqlite" >"$NSYS_STATS_DIR/sqlite-tables.txt"
if [ -n "${NSYS_CPU_SUMMARIZER:-}" ]; then
  python3 "$NSYS_CPU_SUMMARIZER" "$report_base.sqlite" >"$NSYS_STATS_DIR/cpu-samples.csv"
fi
