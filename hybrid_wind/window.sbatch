#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-window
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
umask 077
driver=${REPO_ROOT:?}
s=$SCRATCH/icon_hicar
cd "$s"
[[ $SLURM_JOB_PARTITION == pp-short && ${WINDOW_SHA:?} =~ ^[0-9a-f]{64}$ ]]
manifest="$driver/window.sha256"
echo "$WINDOW_SHA  $manifest" | sha256sum -c -
sha256sum --quiet -c "$manifest"
bash "$driver/scripts/check_slurm_partition.sh" pp-short >/dev/null
export HICAR_COMMIT=0294a983bcd7077d8f5ca605cce19d2755deed83
export COORDINATOR_COMMIT=27e992e375b83fc085d659046c4973e984ca584c
export REPO_ROOT=$s/hybrid-27e992e AREA=swiss STATIC_JOB=6033247 INTERVALS=24
export FROZEN_SHA=388939a5e1b750eaf5533776198f518150dbcacecb2432a0e30cc7685e2ca593
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=$driver PYTHONDONTWRITEBYTECODE=1
unset RESTART_JOB STOP_AFTER_GP SCOPED_FROZEN HELDOUT_SHA HISTORICAL_SHA HISTORY_JOB PREPARATION_COMMIT
[[ ${BEGIN:?} =~ ^20[0-9][0-9]-[01][0-9]-[0-3][0-9]T00$ && ${STATIONS_SHA:?} =~ ^[a-f0-9]{64}$ ]]
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
dest=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind
args=()
joint=()
case ${JOINT_INFERENCE:-0} in
    0) ;;
    1)
        [[ ${WINDOW_REV:?} =~ ^[a-f0-9]{40}$ && $driver == "$s/hybrid-${WINDOW_REV:0:7}" ]]
        joint=(--joint "$driver") ;;
    *) exit 2 ;;
esac
case ${WIND_STREAM:?} in
    verification)
        [[ $BEGIN == 2019-* && ${TEST_SITES:?} != NONE ]]
        archive=$dest/pilot_27e992e ;;
    historical)
        [[ ${TEST_SITES:?} == NONE && -z ${HOLDOUT_JOB:-} ]]
        archive=$dest/calendar_pilot_27e992e
        args=(--historical) ;;
    *) exit 2 ;;
esac
echo "$driver $WINDOW_SHA $STAGE $BEGIN $SLURM_JOB_ID $WIND_STREAM"
"$py" -V
check_wind_cycle() {
    [[ ${CYCLE_JOB:?} =~ ^[0-9]+$ ]]
    "$py" -u -m hybrid_wind.window "$archive" "$s/data/cycle-$CYCLE_JOB" \
        "$BEGIN" "$STATIONS_SHA" "${EXPECTED_COUNTS:?}" "$@" --anchor "${ANCHOR:-previous}" "${args[@]}"
    if (( ${#joint[@]} )); then
        "$py" -u -m hybrid_wind.joint_cycle check "$s/data/cycle-$CYCLE_JOB" "$BEGIN" \
            "$driver" "$WINDOW_REV" "$WINDOW_SHA"
    else
        test ! -e "$s/data/cycle-$CYCLE_JOB/inference.json"
    fi
}
publish_bounds() {
    if (( ${#joint[@]} )); then
        local work="$s/hybrid/window-bounds-$SLURM_JOB_ID"
        [[ ${CYCLE_JOB:?} =~ ^[0-9]+$ ]]
        mkdir "$work"
        "$py" -u -m hybrid_wind.joint_product "$dest" "${archive##*/}" "$BEGIN" \
            "$WINDOW_REV" "$WINDOW_SHA" "$WINDOW_REV" \
            --inputs "$s/data/cycle-$CYCLE_JOB" "$driver" "$work"
    fi
}
case "${STAGE:?}" in
    audit)
        (( ${#joint[@]} ))
        "$py" -u -m hybrid_wind.joint_product "$dest" "${archive##*/}" "$BEGIN" \
            "$WINDOW_REV" "$WINDOW_SHA" "$WINDOW_REV" ;;
    bounds)
        (( ${#joint[@]} ))
        publish_bounds ;;
    preflight) check_wind_cycle ;;
    weather|interrupt|resume)
        if [[ $STAGE == interrupt ]]; then
            (( ${#joint[@]} ))
            export STOP_AFTER_GP=2
        elif [[ $STAGE == resume ]]; then
            (( ${#joint[@]} ))
            [[ ${CYCLE_JOB:?} =~ ^[0-9]+$ ]]
            export RESTART_JOB=$CYCLE_JOB
        fi
        if (( ${#joint[@]} )); then
            bash "$driver/hybrid_wind/cycle.sbatch" "${joint[@]}"
        else
            bash "$REPO_ROOT/hybrid_wind/cycle.sbatch"
        fi
        if [[ $STAGE == interrupt ]]; then exit 0; fi
        export CYCLE_JOB=$SLURM_JOB_ID
        check_wind_cycle ;;
    solve)
        check_wind_cycle
        export HISTORY_JOB=$CYCLE_JOB
        if [[ $SLURM_CPUS_PER_TASK == 2 ]]; then
            [[ ${SOLVE_REV:?} =~ ^[a-f0-9]{40}$ && ${SOLVE_SHA:?} =~ ^[a-f0-9]{64}$ ]]
            [[ $JOINT_INFERENCE == 1 && $WINDOW_REV == f65469e637ff37d6060df680b86202393123ecb6 ]]
            launcher="$s/hybrid-${SOLVE_REV:0:7}"
            echo "$SOLVE_SHA  $launcher/window.sha256" | sha256sum -c -
            sha256sum --quiet -c "$launcher/window.sha256"
            echo "shared solver launcher $SOLVE_REV $SOLVE_SHA"
            bash "$launcher/hybrid_wind/block.sbatch" --joint-two
        else
            [[ $SLURM_CPUS_PER_TASK == 8 && -z ${SOLVE_REV:-} ]]
            bash "$REPO_ROOT/hybrid_wind/block.sbatch"
        fi ;;
    check|finish)
        [[ ${BLOCK_JOB:?} =~ ^[0-9]+$ ]]
        check_wind_cycle "$s/hybrid/block-$BLOCK_JOB"
        if [[ $STAGE == check ]]; then exit 0; fi
        if [[ $WIND_STREAM == historical ]]; then
            for pass in publish retry; do
                echo "historical $pass $BEGIN"
                "$py" -u -m hybrid_wind.publish "$s/hybrid/block-$BLOCK_JOB" "$s/data/cycle-$CYCLE_JOB" "$archive"
            done
            "$py" -u -m hybrid_wind.edges "$archive" "$s/data/cycle-$CYCLE_JOB" "$BEGIN"
            publish_bounds
            exit 0
        fi
        if [[ -z ${HOLDOUT_JOB:-} ]]; then
            export REPO_ROOT=$s/hybrid-4e72e2b COORDINATOR_COMMIT=4e72e2b26567701a54febc82cfcd4c2c709abbef
            bash "$REPO_ROOT/hybrid_wind/holdout.sbatch"
            HOLDOUT_JOB=$SLURM_JOB_ID
        fi
        [[ $HOLDOUT_JOB =~ ^[0-9]+$ ]]
        sample="$s/hybrid/holdout-$HOLDOUT_JOB"
        (cd "$sample"; test -e sample.npz.ready; sha256sum -c sample.sha256)
        cmp <(tail -n +2 "$sample/sources") <(printf '%s\n' "$HICAR_COMMIT" "$BEGIN" 24 "$CYCLE_JOB" "$BLOCK_JOB" "${TEST_SITES:?}")
        export REPO_ROOT=$s/hybrid-34d20d2 COORDINATOR_COMMIT=34d20d29cae2fa1ff5940ae0dea9a42ff3de0909
        bash "$REPO_ROOT/hybrid_wind/publish.sbatch"
        "$py" -u -m hybrid_wind.retain_holdout "$dest" "$sample"
        "$py" -u -m hybrid_wind.edges "$dest/pilot_27e992e" "$s/data/cycle-$CYCLE_JOB" "$BEGIN"
        publish_bounds ;;
    *) echo "unknown stage" >&2;exit 2 ;;
esac
