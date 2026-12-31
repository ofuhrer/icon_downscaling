#!/bin/bash
#SBATCH --job-name=wind-gp
#SBATCH -N1 -n1 -c4
#SBATCH --mem=24G
#SBATCH --time=00:12:00
#SBATCH --no-requeue
set -eo pipefail
ulimit -c 0
umask 077
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7 gcc/12.3.0
set -u
s=$SCRATCH/icon_hicar
[[ $SLURM_CLUSTER_NAME == balfrin && $SLURM_CPUS_PER_TASK == 4 ]]
[[ $SLURM_JOB_PARTITION == pp-long || $SLURM_JOB_PARTITION == normal-shared ]]
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
cd "$REPO_ROOT"
echo "$DRIVER_SHA  driver.sha256"|sha256sum -c -
sha256sum --quiet -c driver.sha256
work=$s/hybrid/gp-probe-$SLURM_JOB_ID
mkdir "$work"
cd "$work"
export TMPDIR=$work HC=$work RESULTS=$work PYTHONPATH=$REPO_ROOT PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export BLOSC=$s/terrain-radiation-env-v1/lib/libblosc.so
export PROBE_DATE=${PROBE_DATE:-2023-01-01}
echo "date $PROBE_DATE OMP_WAIT_POLICY=${OMP_WAIT_POLICY:-default}"
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$DRIVER_SHA" "$PROBE_DATE" "${OMP_WAIT_POLICY:-default}" "$@" >sources
py=$s/seasonal_8day_alpha1_sxoff_rrtmgp_v1/venv/bin/python
"$py" -V
export NUMBA_CACHE_DIR=$work/cache HICARPREP_RBF_THREADS=4 NUMBA_NUM_THREADS=4
export TREE_FILE=$s/hybrid-bf5839f/trees.npz DIRECTIONAL_WORKERS=4 DIRECTIONAL_COMPACT_RIM=1
unset CYCLE_RESTART_DIR STOP_AFTER_GP
hostname
export STOP_AFTER_GP=${1:?}
shift
[[ $STOP_AFTER_GP == 1 || $STOP_AFTER_GP == 3 ]]
[[ $# == 1 || $# == 2 ]]
if [[ $SLURM_JOB_PARTITION == normal-shared ]]; then
    [[ ${SLURM_GPUS_ON_NODE:?} == 1 && " $* " == *"cuda "* ]]
    module load cuda/12.3.0-gcc
    nvcc --version
    wh=$s/gpu-balance-wheels-136
    mkdir deps
    for pair in cupy_cuda12x:77ba6745a130d880c962e687e4e146ebbb9014f290b0a80dbc4e4634eb5c3b48 \
        fastrlock:04bb5eef8f460d13b8c0084ea5a9d3aab2c0573991c880c0a34a56bb14951d30; do
        wheels=("$wh"/"${pair%:*}"-*.whl)
        [[ ${#wheels[@]} == 1 ]]
        echo "${pair#*:}  ${wheels[0]}" | sha256sum -c -
        "$py" -m zipfile -e "${wheels[0]}" deps
    done
    export CUPY_CACHE_DIR=$work/cupy PYTHONPATH=$REPO_ROOT:$work/deps
else
    [[ " $* " != *"cuda "* ]]
fi
for mode in "$@"; do
    [[ $mode == cpu || $mode == threads || $mode == cuda || $mode == fused-cuda || $mode == fused-threads ]]
    echo "probe mode $mode"
    mkdir "$mode"
    (cd "$mode" && "$py" -u -m hybrid_wind.station_probe "$s" "$mode")
done
