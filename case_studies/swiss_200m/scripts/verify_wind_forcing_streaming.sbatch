#!/bin/bash -l
# Run a small model comparison with the last forcing publication delayed.
#SBATCH --partition=normal
#SBATCH --nodes=11
#SBATCH --ntasks-per-node=5
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:4
#SBATCH --time=00:35:00
#SBATCH --exclusive

set -euo pipefail
ulimit -c 0
repo=${REPO_ROOT:?}
run=${SEGMENT_RUN_DIR:?}
tail_record=${HICAR_STREAM_TEST_TAIL:?}
test -L "$tail_record" && test -s "$tail_record"
test ! -e "$tail_record.ready"
test "$(tail -n 1 "$FORCING_FILE_LIST")" = "\"$tail_record\""
mkdir -p "$run"

(
  deadline=$((SECONDS + 900))
  while (( SECONDS < deadline )); do
    if [[ -s "$run/model.out" ]] &&
       grep -Fq 'HICAR: waiting for input publication marker' "$run/model.out" &&
       grep -Fq "$tail_record.ready" "$run/model.out"; then
      sleep 5
      touch "$tail_record.ready"
      date -u +'%FT%TZ' >"$run/stream-release.log"
      exit 0
    fi
    sleep 2
  done
  echo "Did not observe HICAR waiting for $tail_record.ready" >&2
  exit 1
) &
publisher=$!
trap 'kill "$publisher" 2>/dev/null || true' EXIT
bash "$repo/case_studies/swiss_200m/scripts/run_rea_l_stream_chunk_balfrin.sbatch"
wait "$publisher"
test -s "$run/stream-release.log"
