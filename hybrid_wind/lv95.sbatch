#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-lv95
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
s=$SCRATCH/icon_hicar
work=$s/hybrid/lv95-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${AREA:?}" > sources
export PYTHONPATH=$REPO_ROOT OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=$SLURM_CPUS_PER_TASK
if [[ $AREA == swiss ]]; then
    (( SLURM_CPUS_PER_TASK >= 8 ))
else
    [[ $AREA == cha ]]
fi
g=$s/hybrid/withhold-6033154/grid.npz
m=$s/hybrid-2cfba01/withheld.npz
test -f "$g.ready" && test -f "$m.ready" || exit 1
echo "97ba3b2e9cb22a2cf6b2e18f4c00dd5ae34c312686adfe4cbb01d8102d137f07  $g" | sha256sum -c -
echo "f6df9e257d292c4bc1ee93a356604682b9f3223f71a96ed03f3b1f74fdd14ee9  $m" | sha256sum -c -
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -u -m hybrid_wind.lv95 weights "$g" "$AREA"
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -m hybrid_wind.direct extract weights.nc
"$py" -u -m hybrid_wind.lv95 run "$g" "$AREA" "$m"
