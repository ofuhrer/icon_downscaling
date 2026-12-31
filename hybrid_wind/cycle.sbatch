#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-cycle
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
gp_threads=$SLURM_CPUS_PER_TASK
if [[ ${1:-} == --pipeline ]]; then
    shift
    [[ $1 == --joint || $1 == --directional ]]
    case "$SLURM_JOB_PARTITION/$SLURM_CPUS_PER_TASK" in
        pp-long/6|pp-long/8|normal-shared/8) ;;
        *) exit 2 ;;
    esac
    # Two BLAS threads changed the station posterior and the final winds.
    gp_threads=4
    echo "station inference threads $gp_threads"
else
    [[ "$SLURM_JOB_PARTITION" == pp-short ]]
fi
s=$SCRATCH/icon_hicar
work=$s/data/cycle-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${BEGIN:?}" "${INTERVALS:?}" > sources
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=$REPO_ROOT
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
unset CYCLE_RESTART_DIR
if [[ -n ${RESTART_JOB:-} ]]; then
    [[ $RESTART_JOB =~ ^[0-9]+$ && -n ${STATIONS_SHA:-} ]]
    export CYCLE_RESTART_DIR=$s/data/cycle-$RESTART_JOB
fi
if [[ -n ${STATIONS_SHA:-} ]]; then
    export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
    for sha in "$STATIONS_SHA" "${FROZEN_SHA:?}"; do
        [[ $sha =~ ^[a-f0-9]{64}$ ]]
        test -f "$REPO_ROOT/$sha.npz.ready"
        echo "$sha  $REPO_ROOT/$sha.npz" | sha256sum -c -
        echo "$sha" >> sources
    done
    if [[ -n ${CYCLE_RESTART_DIR:-} ]]; then
        cmp sources "$CYCLE_RESTART_DIR/sources"
        test -f "$CYCLE_RESTART_DIR/cycle.npz.ready"
        (cd "$CYCLE_RESTART_DIR" && sha256sum -c cycle.sha256)
        cp "$CYCLE_RESTART_DIR/cycle.npz" cycle.partial.npz
        expected=$(cut -d" " -f1 "$CYCLE_RESTART_DIR/cycle.sha256")
        echo "$expected  cycle.partial.npz" | sha256sum -c -
        mv cycle.partial.npz cycle.npz
        touch cycle.npz.ready
    else
        "$py" -m hybrid_wind.history points "$REPO_ROOT/$STATIONS_SHA.npz"
    fi
else
    weights=$s/data/hybrid-6033298/weights.npz
    test -f "$weights.ready"
    ln -s "$weights" weights.npz
fi
if [[ -z ${CYCLE_RESTART_DIR:-} ]]; then
    for stage in fetch decode; do
        date -u
        uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.cycle "$stage" "$BEGIN" "$INTERVALS"
    done
fi
date -u
test -f cycle.npz.ready
sha256sum cycle.npz > cycle.partial.sha256
mv cycle.partial.sha256 cycle.sha256
"$py" -m hybrid_wind.history sample cycle.npz
if [[ -n ${STATIONS_SHA:-} ]]; then
    export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so HC=. RESULTS=.
    export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
    export OPENBLAS_NUM_THREADS=$gp_threads OMP_NUM_THREADS=$gp_threads
    g=$s/hybrid/withhold-6033154/grid.npz
    test -f "$g.ready"
    echo "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07  $g" | sha256sum -c -
    inputs=("$REPO_ROOT/$STATIONS_SHA.npz" "$REPO_ROOT/$FROZEN_SHA.npz" "$g")
    if [[ ${1:-} == --directional ]]; then
        [[ $gp_threads == 4 && $INTERVALS == 24 ]]
        inference_path=${2:?}
        if [[ ${COUPLED_CUDA:-0} == 1 ]]; then
            [[ $SLURM_JOB_PARTITION == normal-shared && ${SLURM_GPUS_ON_NODE:?} == 1 ]]
            inference_path=$inference_path:${GPU_DEPS:?}
        else
            [[ $SLURM_JOB_PARTITION == pp-long ]]
        fi
        PYTHONPATH=$inference_path COORDINATOR_COMMIT=${STREAM_REV:?} "$py" -u -m hybrid_wind.corridor_stream predict
        test ! -e posterior.npz
        if [[ ${STOP_AFTER_GP:-0} == 0 ]]; then
            test -f candidate.npz.ready
            sha256sum candidate.npz > candidate.partial.sha256
            mv candidate.partial.sha256 candidate.sha256
        else
            test ! -e candidate.npz
        fi
        exit 0
    elif [[ ${1:-} == --joint ]]; then
        # Keep the weather/model sources pinned. Record the inference driver separately.
        PYTHONPATH=${2:?} "$py" -u -m hybrid_wind.joint_cycle predict "$work" "$BEGIN" "$2" \
            "${WINDOW_REV:?}" "${WINDOW_SHA:?}" "${inputs[@]}"
    else
        "$py" -u -m hybrid_wind.history predict cycle.npz "${inputs[@]}"
    fi
    if [[ ${STOP_AFTER_GP:-0} != 0 ]]; then
        test ! -e posterior.npz.ready
        echo "deliberate checkpoint stop"
        exit 0
    fi
    sha256sum posterior.npz > posterior.partial.sha256
    sha256sum -c posterior.partial.sha256
    mv posterior.partial.sha256 posterior.sha256
    date -u
fi
