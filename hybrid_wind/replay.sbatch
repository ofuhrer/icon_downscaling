#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-replay
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:15:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/data/hybrid-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" > sources
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
uenv_cmd=(uenv run --view=rea-l-ch1 fdb/5.21:v2 --)
export PROBE_DATE=${PROBE_DATE:-20220502}
if [[ $PROBE_DATE == 20200211 ]]; then
    test -f "$REPO_ROOT/points.npz.ready"
    echo "${POINTS_SHA:?}  $REPO_ROOT/points.npz" | sha256sum -c -
    echo "$POINTS_SHA" >> sources
fi
"${uenv_cmd[@]}" python "$REPO_ROOT/hybrid_wind/predictors.py"
"$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" "$REPO_ROOT/hybrid_wind/replay.py" weights "$REPO_ROOT/points.npz"
for src in "$work" "$s/data/hybrid-6033129";do
    test -f "$src/input.ready"
    "${uenv_cmd[@]}" python "$REPO_ROOT/hybrid_wind/replay.py" extract "$src"
done
if [[ $PROBE_DATE == 20200211 ]]; then
    export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so HC=. RESULTS=.
    export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
    export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
    export PYTHONPATH=$REPO_ROOT
    "$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python" -u -m hybrid_wind.exposure
fi
