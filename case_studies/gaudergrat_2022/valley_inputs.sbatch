#!/bin/bash
#SBATCH -J gg-input
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --time=00:25:00
#SBATCH --mem=24G
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
bash "$REPO_ROOT/scripts/check_slurm_partition.sh" "$SLURM_JOB_PARTITION" >/dev/null
module load python/3.11.7
s="$SCRATCH/icon_hicar"
w="$s/gaudergrat_2022_v1"
study="$REPO_ROOT/case_studies/gaudergrat_2022"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
work="$w/valley-input-$SLURM_JOB_ID"
mkdir "$work"
cd "$work"
"$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python" "$study/valley_native.py"
touch native.ready
for d in 02 03; do
  last=1430
  if [[ $d == 03 ]]; then last=1020; fi
  steps=$(seq 0 10 "$last" | awk '{print ($1%60 ? $1 "m" : $1/60)}' | paste -sd / -)
  cat > "$d.mars" <<EOF
retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,
date=202205$d,time=0000,levtype=sfc,param=500027/500029,step=$steps
EOF
  uenv run --view=rea-l-ch1 fdb/5.21:v2 -- fdb-read --statistics "$work/$d.mars" "$work/$d.grib" > "$d.log" 2>&1
  sha256sum "$d.grib" >>source.sha256
done
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python "$study/valley_surface.py" "$work/02.grib" "$work/03.grib"
touch surface.ready
