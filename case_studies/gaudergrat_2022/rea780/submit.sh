#!/bin/bash
# Run on Balfrin in a coordinator checkout or a git archive preserving the tree.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
set -u
umask 077
here=$(cd "$(dirname "$0")" && pwd)
check=$here/../../../scripts/check_slurm_partition.sh
root=${SCRATCH:?}/icon_hicar/gg_replay_780
mkdir -p "$root"
cd "$root"
case "${1:-} ${2:-}" in
    "check 02"|"check 03"|"run 02"|"run 03")
        run=$root/replay$2
        [[ -f $run/PREPARED && ! -e $run/RUNNING && ! -e $run/FINISHED ]]
        [[ $(<"$run/cycle") == "202205${2}00 1440" ]]
        opts=()
        if [[ $1 == check ]]; then opts+=(--test-only); fi
        bash "$check" short >/dev/null
        sbatch -p short "${opts[@]}" --output="$root/job-%j.log" "$here/run.sbatch" "$run"
        ;;
    "verify 02"|"verify 03"|"verify-start 02"|"verify-start 03")
        run=$root/replay$2
        if [[ $1 == verify-start ]]; then run=$root/startup$2; fi
        test -d "$run/FINISHED"
        bash "$check" pp-short >/dev/null
        sbatch -p pp-short --nodes=1 --ntasks=1 --cpus-per-task=4 --mem=16G --time=00:10:00 \
            --job-name=gg780 --output="$root/job-%j.log" <<JOB
#!/bin/bash
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
umask 077
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python "$here/verify.py" "$run"
JOB
        ;;
    "forcing 02"|"forcing 03"|"prepare ")
        args=(replay.py)
        resources=(--time=00:10:00 --cpus-per-task=4 --mem=16G)
        if [[ $1 == forcing ]]; then
            args=(forcing.py "202205${2}00")
            resources=(--time=00:38:00 --exclusive --cpus-per-task=128 --mem=0)
        fi
        bash "$check" pp-short >/dev/null
        sbatch -p pp-short --nodes=1 --ntasks=1 --job-name=gg780 --no-requeue \
            --output="$root/job-%j.log" "${resources[@]}" <<JOB
#!/bin/bash
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
umask 077
cd "$here"
"${REA_PYTHON:-$SCRATCH/icon_hicar/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python}" ${args[*]}
JOB
        ;;
    *) echo "Usage: bash submit.sh {forcing|check|run|verify|verify-start} {02|03}  or  bash submit.sh prepare" >&2; exit 2 ;;
esac
