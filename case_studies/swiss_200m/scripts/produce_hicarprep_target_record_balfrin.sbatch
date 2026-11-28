#!/bin/bash -l
# Produce one hourly hicarprep forcing record and, when explicitly requested,
# its sparse-LBC companion. Native inputs are job-local; .ready files protect
# concurrent campaign readers.
#SBATCH --job-name=hicarprep-record
#SBATCH --partition=pp-short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=64G
#SBATCH --time=01:00:00

set -euo pipefail

repo_root=${REPO_ROOT:?}
. "$repo_root/scripts/load_balfrin_site_config.sh"
[ -f /etc/profile.d/modules.sh ] && . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"

bash "$repo_root/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null

valid=${VALID_TIME:?Use YYYY-MM-DDTHH:MM:SS}
output=${HICAR_FORCING_OUTPUT:?}
static=${HICAR_STATIC_DOMAIN:?}
weights=${HICARPREP_RBF_WEIGHTS:?}
vector_weights=${HICARPREP_VECTOR_WEIGHTS:-}
python=${HICAR_PYTHON:-python3}
column_workers=${HICARPREP_COLUMN_WORKERS:-1}
rbf_backend=${HICARPREP_RBF_BACKEND:-numpy}
rbf_threads=${HICARPREP_RBF_THREADS:-1}
pressure_backend=${HICARPREP_PRESSURE_BACKEND:-python}
reuse_pressure_terms=${HICARPREP_REUSE_PRESSURE_TERMS:-0}
omit_derived_fields=${HICARPREP_OMIT_DERIVED_FIELDS:-0}
write_lbc=${HICARPREP_WRITE_LBC:-0}
trusted_static_digest=${HICAR_STATIC_SHA256:-}
if ! [[ "$column_workers" =~ ^[1-9][0-9]*$ ]]; then
  echo "HICARPREP_COLUMN_WORKERS must be a positive integer" >&2
  exit 2
fi
if test -n "${SLURM_CPUS_PER_TASK:-}" && (( column_workers > SLURM_CPUS_PER_TASK )); then
  echo "HICARPREP_COLUMN_WORKERS exceeds SLURM_CPUS_PER_TASK" >&2
  exit 2
fi
if [[ "$rbf_backend" != numpy && "$rbf_backend" != numba ]]; then
  echo "HICARPREP_RBF_BACKEND must be numpy or numba" >&2
  exit 2
fi
case "$pressure_backend:$rbf_backend" in
  python:*|numba:numba|numba-batched:numba) ;;
  *)
    echo "HICARPREP_PRESSURE_BACKEND must be python, numba or numba-batched" >&2
    echo "Numba pressure backends require HICARPREP_RBF_BACKEND=numba" >&2
    exit 2
    ;;
esac
if [[ "$reuse_pressure_terms" != 0 && "$reuse_pressure_terms:$rbf_backend" != 1:numba ]]; then
  echo "HICARPREP_REUSE_PRESSURE_TERMS must be 0 or 1 with HICARPREP_RBF_BACKEND=numba" >&2
  exit 2
fi
if [[ "$omit_derived_fields" != 0 && "$omit_derived_fields" != 1 ]]; then
  echo "HICARPREP_OMIT_DERIVED_FIELDS must be 0 or 1" >&2
  exit 2
fi
if [[ "$pressure_backend" = numba-batched && "$reuse_pressure_terms" != 1 ]]; then
  echo "The batched pressure backend requires HICARPREP_REUSE_PRESSURE_TERMS=1" >&2
  exit 2
fi
column_args=()
test "$reuse_pressure_terms" = 0 || column_args+=(--reuse-pressure-terms)
test "$omit_derived_fields" = 0 || column_args+=(--omit-derived-fields)
if ! [[ "$rbf_threads" =~ ^[1-9][0-9]*$ ]]; then
  echo "HICARPREP_RBF_THREADS must be a positive integer" >&2
  exit 2
fi
if test -n "${SLURM_CPUS_PER_TASK:-}" && (( rbf_threads > SLURM_CPUS_PER_TASK )); then
  echo "HICARPREP_RBF_THREADS exceeds SLURM_CPUS_PER_TASK" >&2
  exit 2
fi
export HICARPREP_RBF_THREADS="$rbf_threads"
if [[ "$write_lbc" != 0 && "$write_lbc" != 1 ]]; then
  echo "HICARPREP_WRITE_LBC must be 0 or 1" >&2
  exit 2
fi
boundary=${output%.nc}.lbc.nc
manifest=${output}.hicarprep-manifest.json
recovery="$repo_root/scripts/hicarprep_pair_recovery.sh"
icon_extpar=${ICON_EXTPAR:-/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc}
image=${REA_FDB_IMAGE_OVERRIDE:-${REA_FDB_IMAGE:?REA_FDB_IMAGE is required}}
uenv_bin=${UENV_BIN:-/usr/bin/uenv}

if test -n "$trusted_static_digest"; then
  [[ "$trusted_static_digest" =~ ^[0-9a-f]{64}$ ]] || {
    echo "HICAR_STATIC_SHA256 must be a lowercase SHA-256 digest" >&2
    exit 2
  }
fi

validate_record() {
  local boundary_args=()
  test "$write_lbc" = 0 || boundary_args=(--boundary-file "$boundary")
  if test -f "$manifest" && test -n "$trusted_static_digest"; then
    "$python" "$repo_root/case_studies/swiss_200m/validation/validate_forcing.py" \
      --forcing-file "$output" "${boundary_args[@]}" --static-file "$static" \
      --expected-valid-time "$valid" --mode publication --manifest "$manifest" \
      --expected-static-sha256 "$trusted_static_digest"
  else
    "$python" "$repo_root/case_studies/swiss_200m/validation/validate_forcing.py" \
      --forcing-file "$output" "${boundary_args[@]}" --static-file "$static" \
      --expected-valid-time "$valid"
  fi
}

quarantine_record() {
  local quarantine
  quarantine="$(dirname "$output")/.unpublished/$(basename "${output%.nc}").${SLURM_JOB_ID:-$$}"
  mkdir -p "$quarantine"
  for candidate in "$output" "$boundary" "$manifest"; do
    test ! -e "$candidate" || mv -- "$candidate" "$quarantine/"
  done
}

if test "$write_lbc" = 1; then
  test -f "$recovery" || { echo "missing pair recovery helper: $recovery" >&2; exit 2; }
  . "$recovery"
  pair_state=$(hicarprep_recover_pair "$output" "$boundary")
  if test "$pair_state" = ready; then
    validate_record
    exit 0
  fi
  if test "$pair_state" = complete_unmarked; then
    validate_record
    touch "$output.ready" "$boundary.ready"
    exit 0
  fi
else
  if test -e "$output.ready"; then
    test -f "$output" || { echo "ready-marked forcing is missing: $output" >&2; exit 2; }
    validate_record
    exit 0
  fi
  if test -f "$output"; then
    if validate_record; then
      touch "$output.ready"
      exit 0
    fi
    quarantine_record
  fi
fi
for path in "$static" "$weights" "$icon_extpar" "$uenv_bin"; do
  test -e "$path" || { echo "missing input: $path" >&2; exit 2; }
done

cycle_date=${valid:0:10}; cycle_date=${cycle_date//-/}
step=${valid:11:2}
mkdir -p "$(dirname "$output")" "$SCRATCH/icon_hicar/tmp"
work=$(mktemp -d "$SCRATCH/icon_hicar/tmp/hicarprep.XXXXXX")
staging=
trap 'rm -rf "$work"; if test -n "$staging"; then rm -rf "$staging"; fi' EXIT
staging=$(mktemp -d "$(dirname "$output")/.hicarprep.XXXXXX")
native="$work/icon_native.nc"
surface_grib="$work/skt.grib"
target_sst="$work/target_sst.nc"
staged_output="$staging/$(basename "$output")"
staged_boundary="$staging/$(basename "$boundary")"
staged_manifest="$staging/$(basename "$manifest")"

REPO_ROOT="$repo_root" \
ICON_ATMOSPHERE_OUTPUT="$native" \
ICON_ATMOSPHERE_CYCLE_DATE="$cycle_date" \
ICON_ATMOSPHERE_CYCLE_TIME=0000 \
ICON_ATMOSPHERE_STEP_HOURS="$((10#$step))" \
ICON_ATMOSPHERE_VALID_TIME="${valid}Z" \
ICON_MISSING_QI_POLICY=source-absent-zero \
ICON_ATMOSPHERE_RANGE_SUPPORT_WEIGHTS="$weights" \
bash "$repo_root/case_studies/swiss_200m/scripts/decode_rea_l_atmosphere_balfrin.sbatch"

cat > "$work/skt.mars" <<EOF
retrieve,
  class=rd,
  stream=reanl,
  expver=r001,
  model=icon-rea-l-ch1,
  type=cf,
  date=$cycle_date,
  time=0000,
  levtype=sfc,
  param=502336,
  step=$((10#$step))
EOF
"$uenv_bin" run --view=rea-l-ch1 "$image" -- \
  fdb-read --statistics "$work/skt.mars" "$surface_grib"
message_count=$("$uenv_bin" run --view=rea-l-ch1 "$image" -- \
  grib_count "$surface_grib" | tail -n 1)
test "$message_count" = 1
"$uenv_bin" run --view=rea-l-ch1 "$image" -- python \
  "$repo_root/case_studies/swiss_200m/validation/package_rea_l_target_sst.py" \
  --surface-grib "$surface_grib" --icon-extpar "$icon_extpar" \
  --static "$static" --weights "$weights" --valid-time "${valid}Z" \
  --output "$target_sst"

vector_args=()
test -z "$vector_weights" || vector_args=(--vector-weights "$vector_weights")
boundary_args=()
validation_boundary_args=()
published_boundary_args=()
if test "$write_lbc" = 1; then
  boundary_args=(--boundary "$staged_boundary")
  validation_boundary_args=(--boundary-file "$staged_boundary")
  published_boundary_args=(--published-boundary-path "$boundary")
fi
receipt_args=()
validation_mode_args=()
if test -n "$trusted_static_digest"; then
  receipt_args=(--manifest "$staged_manifest" --static-sha256 "$trusted_static_digest")
  validation_mode_args=(
    --mode publication --manifest "$staged_manifest" --expected-static-sha256 "$trusted_static_digest"
    --published-forcing-path "$output" "${published_boundary_args[@]}"
  )
fi
"$python" "$repo_root/scripts/hicarprep.py" prepare-hicar-forcing \
  --icon-state "$native" --static "$static" --weights "$weights" \
  --target-sst "$target_sst" "${vector_args[@]}" \
  --output "$staged_output" "${boundary_args[@]}" "${receipt_args[@]}" \
  --column-workers "$column_workers" \
  --rbf-backend "$rbf_backend" --pressure-backend "$pressure_backend" "${column_args[@]}"
"$python" "$repo_root/case_studies/swiss_200m/validation/validate_forcing.py" \
  --forcing-file "$staged_output" "${validation_boundary_args[@]}" \
  --static-file "$static" --expected-valid-time "$valid" \
  "${validation_mode_args[@]}"
if test -f "$staged_manifest"; then
  mv "$staged_manifest" "$manifest"
fi
if ! mv "$staged_output" "$output"; then
  quarantine_record
  exit 1
fi
if test "$write_lbc" = 1; then
  if ! mv "$staged_boundary" "$boundary"; then
    quarantine_record
    exit 1
  fi
  touch "$output.ready" "$boundary.ready"
else
  touch "$output.ready"
fi
