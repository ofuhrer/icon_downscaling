#!/bin/bash -l
# Add native REA-L direct+diffuse ending-hour shortwave to one station CSV.
#SBATCH --job-name=rea-l-smn-shortwave
#SBATCH --partition=pp-long
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=24G
#SBATCH --time=01:00:00

set -euo pipefail

repo_root=${REPO_ROOT:?}
. "$repo_root/scripts/load_balfrin_site_config.sh"
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"

input=${REA_L_STATION_INPUT:?}
output=${REA_L_STATION_OUTPUT:?}
image=${REA_FDB_IMAGE_OVERRIDE:-${REA_FDB_IMAGE:?}}
python=${HICAR_PYTHON:-python3}
reader_python=${REA_L_READER_PYTHON:-$python}
enricher=${ENRICHER_OVERRIDE:-$repo_root/scripts/enrich_rea_l_station_reference_shortwave.py}

test -s "$input"
test -s "$enricher"
test ! -e "$output"
test ! -e "$output.ready"
mkdir -p "$(dirname "$output")" "$SCRATCH/icon_hicar/tmp"
work=$(mktemp -d "$SCRATCH/icon_hicar/tmp/rea_l_smn_shortwave.XXXXXX")
trap 'rm -rf "$work"' EXIT

mapfile -t dates < <(
  "$python" - "$input" <<'PY'
import csv
from datetime import datetime, timedelta
import sys
with open(sys.argv[1], encoding="utf-8", newline="") as stream:
    rows = csv.DictReader(stream)
    times = sorted({datetime.fromisoformat(row["valid_time"].replace("Z", "+00:00")) for row in rows})
if not times or times[0].hour or times[-1].hour or (times[-1] - times[0]).total_seconds() % 86400:
    raise SystemExit("reference CSV must cover whole 00-UTC days")
value = times[0]
while value < times[-1]:
    print(value.strftime("%Y%m%d"))
    value += timedelta(days=1)
PY
)
test "${#dates[@]}" -gt 0

radiation_args=()
for date in "${dates[@]}"; do
  mars=$work/radiation_${date}.mars
  grib=$work/radiation_${date}.grib
  cat >"$mars" <<EOF
retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,
date=$date,time=0000,levtype=sfc,param=500480/500481,step=0/to/24/by/1
EOF
  uenv run --view=rea-l-ch1 "$image" -- \
    fdb-read --statistics "$mars" "$grib"
  radiation_args+=(--radiation-grib "$grib")
done

uenv run --view=rea-l-ch1 "$image" -- "$reader_python" "$enricher" \
  --input "$input" "${radiation_args[@]}" --output "$output"
