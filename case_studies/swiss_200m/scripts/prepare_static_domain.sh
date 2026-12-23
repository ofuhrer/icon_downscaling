#!/usr/bin/env bash
set -euo pipefail

ROOT=${REPO_ROOT:-$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)}
CASE="$ROOT/case_studies/swiss_200m"
STATIC_DIR=${STATIC_DIR:-${SCRATCH:?Set SCRATCH or STATIC_DIR}/icon_hicar/swiss_200m/static}
OUTPUT="$STATIC_DIR/domain_static_swiss_200m.nc"
EXTERNAL="$STATIC_DIR/domain_external_swiss_200m.nc"
CACHE_DIR="${SCRATCH:-$ROOT/.cache}/icon_hicar/cache/hicar_static_public"
python=${HICAR_PYTHON:-python3}

[[ ${1:-} == "--execute" ]] || { echo "Usage: $0 --execute" >&2; exit 2; }
[[ -s ${BOUNDARY_TOPO:-} ]] || { echo "Set BOUNDARY_TOPO to the closed REA-L HSURF NetCDF" >&2; exit 2; }
for path in "$OUTPUT" "$EXTERNAL"; do
  [[ ! -e "$path" && ! -e "$path.ready" ]] || { echo "Refusing overwrite: $path" >&2; exit 2; }
done
mkdir -p "$STATIC_DIR"
work=$(mktemp -d "$STATIC_DIR/.static.XXXXXX")
trap 'rm -rf "$work"' EXIT
domain=$("$python" -c 'import json, sys
with open(sys.argv[1]) as stream:
    config = json.load(stream)
print(*(float(config[name]) for name in (
    "center_lat", "center_lon", "width_km", "height_km", "dx_m", "topography_blend_width_km"
)))' "${DOMAIN_CONFIG:-$CASE/config/domain.json}")
read -r lat lon width height dx blend <<<"$domain"
"$python" "$ROOT/scripts/prepare_static_inputs.py" \
  --output "$work/source.nc" --center-lat "$lat" --center-lon "$lon" \
  --width-km "$width" --height-km "$height" --dx-m "$dx" \
  --public-sources --static-field-set land-surface --cache-dir "$CACHE_DIR" \
  --boundary-topo-source "$BOUNDARY_TOPO" --topo-blend-width-km "$blend" \
  --topo-blend-shape cosine --write-topo-blend-diagnostics --lu-categories USGS
"$python" "$ROOT/scripts/hicarprep.py" build-domain \
  --source "$work/source.nc" --static "$work/static.nc" --external "$work/external.nc" \
  --epoch-valid-from 2021-01-01T00:00:00Z \
  --nz 80 --model-top-m 15000 --lowest-layer-m 20 --stretch-factor 0.65 \
  --decay-rate-large 2 --decay-rate-small 6 --smooth-window-radius "${SLEVE_RADIUS_CELLS:-5}" --smooth-cycles 10 \
  --minimum-layer-thickness-m 12
mv "$work/static.nc" "$OUTPUT"
mv "$work/external.nc" "$EXTERNAL"
touch "$OUTPUT.ready" "$EXTERNAL.ready"
