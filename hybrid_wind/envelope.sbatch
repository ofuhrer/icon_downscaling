#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-envelope
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=20G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
[[ "$SLURM_CPUS_PER_TASK" == 4 && ( "$ARCHIVE" == calendar_pilot_27e992e || "$ARCHIVE" == pilot_27e992e ) ]]
s=$SCRATCH/icon_hicar
umask 077
work=$s/hybrid/envelope-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export RESULTS=$work
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
unset CYCLE_RESTART_DIR STOP_AFTER_GP
dest=/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/${ARCHIVE:?}
printf '%s\n' "${DAY:?}" "${FIRST:?}" "${COUNT:?}" "$ARCHIVE" >> sources
mode=${INFERENCE_MODE:-separate}
if [[ $mode == joint ]]; then
    [[ $FIRST == 0 && ( $COUNT == 2 || $COUNT == 24 ) ]]
    if [[ $COUNT == 2 ]]; then
        export STOP_AFTER_GP=$COUNT
    elif [[ -n ${MAP_JOB:-} ]]; then
        [[ $MAP_JOB =~ ^[0-9]+$ ]]
        export CYCLE_RESTART_DIR=$s/hybrid/envelope-$MAP_JOB
        test -d "$CYCLE_RESTART_DIR/maps"
        cmp "$CYCLE_RESTART_DIR/sources" <(printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DAY" 0 2 "$ARCHIVE")
    elif [[ -n ${RECOVER_MAP_JOB:-} ]]; then
        # The initial joint replay sealed all maps before daily serialization failed.
        # Recompute hour 24 to exercise serialization after a fresh inference.
        [[ $RECOVER_MAP_JOB =~ ^[0-9]+$ ]]
        prior=$s/hybrid/envelope-$RECOVER_MAP_JOB
        prior_rev=f58bd664e14f008acd6887d71560df336651a214
        cmp "$prior/sources" <(printf '%s\n' "$prior_rev" "$HICAR_COMMIT" "$DAY" 0 24 "$ARCHIVE")
        test ! -e "$prior/posterior.npz"
        export CYCLE_RESTART_DIR=$work/recovery
        mkdir -p "$CYCLE_RESTART_DIR/maps"
        for hour in {01..23}; do
            name=${DAY}T${hour}0000.npz
            for suffix in "" .ready; do
                test -f "$prior/maps/$name$suffix"
                ln -s "$prior/maps/$name$suffix" "$CYCLE_RESTART_DIR/maps/$name$suffix"
            done
        done
        printf '%s %s %s\n' "$prior_rev" "$RECOVER_MAP_JOB" 23 > recovered
    fi
fi
"$py" -u -m hybrid_wind.envelope_replay "$s" "$dest" "$DAY" "$FIRST" "$COUNT" "$mode"
test -f sample.npz.ready
sha256sum sample.npz > sample.partial.sha256
sha256sum -c sample.partial.sha256
mv sample.partial.sha256 sample.sha256
