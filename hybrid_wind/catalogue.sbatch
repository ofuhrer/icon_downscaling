#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-catalogue
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=4G
#SBATCH --time=00:30:00
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
set -u
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short ]]
if [[ -n ${SLURM_ARRAY_TASK_ID:-} ]]; then
    [[ -z ${BEGIN:-} && -z ${DAYS:-} && ${CONTROL:-0} == 0 ]]
    (( SLURM_ARRAY_TASK_ID >= 0 && SLURM_ARRAY_TASK_ID < 240 ))
    ( cd "$REPO_ROOT" && echo "${RUNTIME_SHA:?}  runtime.sha256" | sha256sum -c - &&
      sha256sum --quiet -c runtime.sha256 )
    printf -v month '%04d-%02d' "$((2005+SLURM_ARRAY_TASK_ID/12))" "$((1+SLURM_ARRAY_TASK_ID%12))"
    BEGIN=${month}-01T00
    DAYS=$(date -u -d "${month}-01 +1 month -1 day" +%-d)
    work=$SCRATCH/icon_hicar/hybrid/catalogue-${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}
else
    work=$SCRATCH/icon_hicar/hybrid/catalogue-$SLURM_JOB_ID
fi
mkdir "$work"
cd "$work"
printf '%s\n' "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}" "${BEGIN:?}" "${DAYS:?}" "fdb/5.21:v2" > sources
export PYTHONPATH=$REPO_ROOT OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python -u -m hybrid_wind.catalogue "$BEGIN" "$DAYS" "${CONTROL:-0}"
