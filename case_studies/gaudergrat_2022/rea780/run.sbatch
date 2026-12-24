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
part=${2:-single}
case "$part" in
  single) test ! -f split; mkdir RUNNING ;;
  first)
    read -r t < split
    mkdir RUNNING
    mv icon_master.namelist icon_master.full
    printf -v cutoff '%s-%s-%sT%02d:%02d:00Z' "${cycle:0:4}" "${cycle:4:2}" "${cycle:6:2}" "$((t/60))" "$((t%60))"
    sed -E "/end_datetime_string/s/[0-9-]{10}T[0-9:]{8}Z/$cutoff/" icon_master.full > icon_master.namelist
    grep -q "$cutoff" icon_master.namelist ;;
  testresume)
    mkdir RUNNING
    for f in restart_ATMO_DOM0{1..4}.nc; do test -s "$f"; done
    mv icon_master.namelist icon_master.full
    sed -E 's/^( *lrestart += +)\.FALSE\./\1.TRUE./' icon_master.full > icon_master.namelist ;;
  resume)
    test -f split && test -d CHECKPOINT || exit 1
    mkdir RUNNING
    for f in restart_ATMO_DOM0{1..4}.nc; do test -s "$f"; done
    mv icon_master.namelist icon_master.first
    sed -E 's/^( *lrestart += +)\.FALSE\./\1.TRUE./' icon_master.full | sed '/dt_restart/d' > icon_master.namelist
    grep -Eq '^ *lrestart += +\.TRUE\.' icon_master.namelist
    mv icon.log icon.first
    mv lhn.log lhn.first ;;
  *) exit 2 ;;
esac
if [[ $part == resume || $part == testresume ]]; then
  radar="obs/radardata_${cycle}.grib"
  test -L "$radar" && test -s obs/continuation.grib || exit 1
  mv "$radar" obs/full.grib
  mv obs/continuation.grib "$radar"
fi
ulimit -s unlimited
source ./icon.env
export OMP_NUM_THREADS=1
# The last three ranks are the two output ranks and one prefetch rank.
# The archived wrapper binds local ranks 0..3 to GPUs and rank 4 to CPU.
srun --ntasks="$SLURM_NTASKS" --ntasks-per-node=5 --distribution=cyclic:block --cpu-bind=none \
    --kill-on-bad-exit=1 bash ./icon.sh ./icon >icon.log 2>&1
if grep -qE 'LHN turned off due|CFL number exceeded|average \|dPS/dt\| = *\*|Maximum vertical CFL number .*\*' icon.log; then
  echo "Missing radar or unstable step, withhold FINISHED" >&2
  exit 1
fi
if [[ $part == resume || $part == testresume ]]; then
  grep -q 'points with downscaling' lhn.log
fi
if [[ $part == testresume ]]; then
  test -s out/fine_00020000.nc
  test -s out/lffm00020000
  mv RUNNING FINISHED
  exit 0
fi
if [[ $part == resume ]]; then
  mv icon.log icon.second
  mv lhn.log lhn.second
  cat icon.first icon.second > icon.log
  cat lhn.first lhn.second > lhn.log
fi
grep -q 'READ 1149 records.*lff' icon.log
grep -q 'READ 2 records.*snow_ana_inc' icon.log
test -s lhn.log
test -s out/lffm00001000
if [[ $part == first ]]; then
  read -r t < split
  printf -v tag '00%02d%02d00' "$((t/60))" "$((t%60))"
  test -s "out/lffm$tag"
  for f in restart_ATMO_DOM0{1..4}.nc; do test -s "$f"; done
  mv RUNNING CHECKPOINT
  exit 0
fi
if [[ "$minutes" == 120 ]]; then
  test -s out/lffm00020000
  if grep -q 'dom = 2' icon.namelist; then
    test -s out/child_00020000.nc
  fi
  if grep -q 'dom = 3' icon.namelist; then
    grep -q 'Nest initialization, domain  2 => 3' icon.log
    test -s out/inner_00020000.nc
  fi
  if grep -q 'dom = 4' icon.namelist; then
    grep -q 'Nest initialization, domain  3 => 4' icon.log
    test -s out/fine_00020000.nc
  fi
fi
if [[ "$minutes" == 1260 || "$minutes" == 1020 ]]; then
  grep -q 'Nest initialization, domain  2 => 3' icon.log
  printf -v tag '00%02d0000' "$((minutes/60))"
  test -s "out/lffm$tag"
  test -s "out/lfff$tag"
  fields=(child inner)
  if grep -q 'dom = 4' icon.namelist; then
    grep -q 'Nest initialization, domain  3 => 4' icon.log
    fields+=(fine)
  fi
  for field in "${fields[@]}"; do
    for ((t=minutes-540;t<=minutes;t+=5)); do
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
