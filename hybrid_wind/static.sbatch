#!/bin/bash
#SBATCH --partition=pp-short
#SBATCH --job-name=wind-static
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --exclusive
#SBATCH --mem=0
#SBATCH --time=00:55:00
#SBATCH --no-requeue
# Static-only, no Noah or radiation initialization. National buffered 250 m pilot.
set -eo pipefail
[ ! -f /etc/profile.d/modules.sh ] || . /etc/profile.d/modules.sh
module use "${USER_ENV_ROOT:-/mch-environment/v8}/modules"
module load python/3.11.7
set -u
s=$SCRATCH/icon_hicar
bash "${REPO_ROOT:?}/scripts/check_slurm_partition.sh" "${SLURM_JOB_PARTITION:?}" >/dev/null
[[ "$SLURM_JOB_PARTITION" == pp-short || "$SLURM_JOB_PARTITION" == pp-long ]]
: "${COORDINATOR_COMMIT:?}" "${HICAR_COMMIT:?}"
export HICAR_PYTHON=$s/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export BOUNDARY_TOPO=$s/gaudergrat_2022_v1/32km_250m/static/hsurf.nc
export ICON_EXTPAR=/oprusers/osm/opr.inn/data/ICON_INPUT/ICON-CH1-EPS/external_parameter_icon_grid_0001_R19B08_mch_tuned.nc
export STATIC_DIR=$s/hybrid/static-$SLURM_JOB_ID
export DOMAIN_CONFIG=$STATIC_DIR/domain.json SLEVE_RADIUS_CELLS=4
test -s "$BOUNDARY_TOPO" && test -f "$BOUNDARY_TOPO.ready" || exit 1
mkdir -p "$s/hybrid"
mkdir "$STATIC_DIR"
cd "$STATIC_DIR"
printf '%s\n' "$COORDINATOR_COMMIT" "$HICAR_COMMIT" "$BOUNDARY_TOPO" > sources
echo '{"center_lat":46.815,"center_lon":8.225,"width_km":412,"height_km":286,"dx_m":250,"topography_blend_width_km":30}' > domain.json
date -u
bash "$REPO_ROOT/case_studies/swiss_200m/scripts/prepare_static_domain.sh" --execute
date -u
domain=$STATIC_DIR/domain_static_swiss_200m.nc
test -s "$domain" && test -f "$domain.ready" || exit 1
"$HICAR_PYTHON" "$REPO_ROOT/scripts/hicarprep.py" build-weights --icon-grid "$ICON_EXTPAR" --static "$domain" --output weights.partial.nc
"$HICAR_PYTHON" - <<'PY'
from netCDF4 import Dataset
import numpy as np
with Dataset("domain_static_swiss_200m.nc") as f:
    assert f["topo"].shape == (1145,1649)
    for key in ["x","y"]:
        np.testing.assert_allclose(np.diff(f[key][:]),250)
    assert np.isfinite(f["topo"][:]).all()
    print("terrain",f["topo"][:].min(),f["topo"][:].max())
    print("min dz",np.diff(f["HHL"][:],axis=0).min())
with Dataset("weights.partial.nc") as f:
    print("weights",list(f.variables))
    for v in f.variables.values():
        a=v[:]
        assert not np.ma.is_masked(a) and np.isfinite(a).all()
PY
mv weights.partial.nc rea_l_weights.nc
touch rea_l_weights.nc.ready
date -u
