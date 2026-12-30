# Diagnostic wind downscaling

The development target is hourly 10 m scalar wind speed and east/north components
at 250 m across Switzerland for 2005–2024. The stretch budget of 5,000 GPU
node-hours implies 103 GPU node-seconds per simulated hour including inference,
analysis, I/O and retries. Account for CPU preparation and storage separately.
Keep 2020 for development. Reserve 2019 and 2023 spatial holdouts for independent
evaluation after checking actual training and observation availability.

## First hypothesis

Does a terrain-following diagnostic calculation retain useful wind structure
after introducing a statistical correction? Compare the same 24-level background
with and without 75% MLWind speed adjustment (100 m e-folding depth), against
MLWind and an unconstrained surface blend. Use the 32 km Gaudergrat grid and
the two May 2022 lidar windows. Use the frozen posterior withholding 11 stations
within 15 km. Score WFJ and ARO separately. Only WFJ is outside the training
station set and inside the unblended domain. Both dates occur in training.

Run from the coordinator root with a local copy of domain.nc and the hicarprep
files named YYYYMMDDTHHMMSS.nc from gaudergrat_2022_v1/32km_250m/forcing.
The isolated pilot needs 00–02 UTC on 2 May. The paired run needs 12–21 UTC
on 2 May and 08–17 UTC on 3 May inclusive. Use the existing Gaudergrat
analysis folder containing H250-mast.csv and snapshots/mlwind-250-windows.npz
from the [case study](../case_studies/gaudergrat_2022/rea780/lidar.md).

```sh
python3 -m pytest -q tests/test_hybrid_wind.py
python3 -m case_studies.gaudergrat_2022.hybrid tmp/hybrid/gg tmp/gg22 tmp/hybrid/pilot --pilot
python3 -m case_studies.gaudergrat_2022.hybrid tmp/hybrid/gg tmp/gg22 tmp/hybrid/paired
```

## Interpretation

The initial solver uses the projected local Cartesian grid. It reconstructs
moist density, rotates winds, applies a height-decaying speed adjustment
along the background 10 m vector, then adjusts all face fluxes to enforce
anelastic continuity. The correction norm uses layer-mean thickness. A cosine
transform in x and y and a tridiagonal solve in z give a direct solution.
The lateral transports are held fixed during projection and the top is open.
The conserved face transports differ from interpolated point velocities.
The local metric, upper boundary and wind response in steep terrain need
sensitivity tests before extrapolation to Switzerland.

The 10 m operator interpolates between the first two mass levels or holds the
lowest value if above 10 m. Scalar and vector averages use the two endpoints
of the hour. The ML target is hourly, so adjacent intervals can adjust their
shared endpoint differently. No prognostic momentum, surface exchange or
turbulence evolution is implied. Output speed and components are in m/s,
and max_flux_error is in kg m^-2 s^-1. Each file represents the interval
ending at the specified hour since 2022-05-02 00 UTC.
