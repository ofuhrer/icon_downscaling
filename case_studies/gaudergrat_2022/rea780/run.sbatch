#!/bin/bash
#SBATCH --job-name=gg780-icon
#SBATCH --time=00:55:00
#SBATCH --nodes=3
#SBATCH --ntasks=15
#SBATCH --ntasks-per-node=5
#SBATCH --exclusive
#SBATCH --gpus-per-node=4
#SBATCH --no-requeue
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
umask 077
cd "${1:?provide a prepared run directory}"
test -f PREPARED
read -r cycle minutes < cycle
test ! -e FINISHED
workers=12
if [[ -f workers ]]; then read -r workers < workers; fi
[[ $workers == 12 || $workers == 24 ]]
[[ $SLURM_JOB_NUM_NODES -eq $((workers / 4)) && $SLURM_NTASKS -eq $((workers + 3)) ]]
mkdir RUNNING
ulimit -s unlimited
source ./icon.env
export OMP_NUM_THREADS=1
# The last three ranks are the two output ranks and one prefetch rank.
# The archived wrapper binds local ranks 0..3 to GPUs and rank 4 to CPU.
srun --ntasks="$SLURM_NTASKS" --ntasks-per-node=5 --distribution=cyclic:block --cpu-bind=none \
    --kill-on-bad-exit=1 bash ./icon.sh ./icon >icon.log 2>&1
grep -q 'READ 1149 records.*lff' icon.log
grep -q 'READ 2 records.*snow_ana_inc' icon.log
test -s lhn.log
test -s out/lffm00001000
if [[ "$minutes" == 120 ]]; then
  test -s out/lffm00020000
  if grep -q 'dom = 2' icon.namelist; then
    test -s out/child_00020000.nc
  fi
  if grep -q 'dom = 3' icon.namelist; then
    grep -q 'Nest initialization, domain  2 => 3' icon.log
    test -s out/inner_00020000.nc
  fi
fi
if [[ "$minutes" == 1260 ]]; then
  grep -q 'Nest initialization, domain  2 => 3' icon.log
  test -s out/lffm00210000
  test -s out/lfff00210000
  for field in child inner; do
    for ((t=720;t<=1260;t+=5)); do
      printf -v name 'out/%s_00%02d%02d00.nc' "$field" "$((t/60))" "$((t%60))"
      test -s "$name"
    done
  done
fi
if [[ "$minutes" == 1440 ]]; then
  next=$(date -u -d "${cycle:0:8} +1 day" +%Y%m%d00)
  test -s "out/lff$next"
  test -s out/lfff01000000
  test -s out/lffm01000000
  test "$(grep -c 'reading boundary data from file .*lbff.*nc' icon.log)" = 25
fi
mv RUNNING FINISHED
