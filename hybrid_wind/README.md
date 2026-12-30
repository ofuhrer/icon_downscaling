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

## Archive workflow

See [qualification evidence](qualification.md) before interpreting a result.
The release target is 7,305 UTC days starting 1 January 2005. The first interval
ends at 01 UTC and the last ends at 00 UTC on 1 January 2025. The current
restart unit is a fixed block of 1–24 hours. Stage closed forcing endpoints,
including the next midnight for a day, and a matching domain.nc. Use the
same immutable block partition, input files and commits on retry.

```sh
python3 -m case_studies.gaudergrat_2022.hybrid_target tmp/hybrid/gg \
    tmp/gg22/snapshots/mlwind-250-windows.npz 2022-05-02T12 2 target.npz
python3 -m hybrid_wind.produce tmp/hybrid/gg output 2022-05-02T12 2 \
    --target target.npz --commit "$(git rev-parse HEAD)" --hicar "$(git rev-parse HEAD:HICAR)"
```

A missing target fails unless --diagnostic is specified instead. Each NetCDF
stores the level count, source commits, input checksums, UTC time bounds, direct
statistical support, closure residual and three hourly surface fields. The driver
checks the temporary file, renames it and publishes a checksum in the ready
marker. Repeating a completed block verifies the hashes. A changed source,
configuration or corrupt output requires a separate destination or investigation.
The driver does not reconcile overlapping blocks or search upstream archives.

On Balfrin use a clean snapshot of a pushed commit. Export REPO_ROOT,
COORDINATOR_COMMIT and HICAR_COMMIT and run the live partition check before
each submission. static.sbatch builds the buffered Swiss geometry, using the
existing native HSURF file. pilot.sbatch uses STATIC_DIR, DAY and INTERVALS
(1 or 2) with the operational MLWind grid. Use pp-short and an exclusive
456 GB CPU node with --mem=0 for national work. The delivered posterior may
include evaluation sites. Its increment tapers within the outer 5 km of its
footprint and vanishes in the external buffer. Keep these engineering tests
separate from verification. prepare.sbatch is the small-domain alternative
using the existing HICAR land initialization for date-specific forcing.

## Release criteria

1. Reproduce available MLWind predictors from raw REA-L where needed, including
   time offsets, station history and missingness. Explicitly test first and last
   hours, leap days, gaps and the 2009–2010 transition. Compare all-site and
   stable-network time series. Quantify uncertainty from changing coverage.
2. Freeze parameters before opening independent 2019 and 2023 results. Exclude
   target stations from training and simultaneous conditioning. Score equal-site
   hourly and annual speed MAE, vector errors, direction above 1 m/s, exceedance
   skill above 8 m/s, and uncertainty coverage by topography and network. Use
   common hours and spatial and temporal blocks. Compare the frozen GP, 75/25
   REA-L blend and matched HICAR where available. The 2020 campaign is a
   development comparator. Reserve an independent short HICAR replay if needed.
3. Require evidence of added skill over the inexpensive blend or a documented
   benefit in direction or physical consistency with acceptable speed error.
   A small residual alone is insufficient. Test upper and lateral boundaries
   and the local Cartesian approximation before interpreting 3D flow.
4. Validate restart and completeness on a short national production sample.
   Time forcing, inference, adjustment, validation, retries and data transfer.
   Report separate CPU and GPU allocation costs and storage. Seek a separate
   production decision before committing resources to the complete archive.

### Boundary reproduction

Use predictors.sbatch for the first three hours of ten-minute components
and the first two hours of surface, model-level and pressure-level fields.
Generate points.npz with `python3 -m hybrid_wind.replay points TMP` in a
private snapshot. TMP contains the gg22, sek2020 and hybrid input folders
described in the qualification notes. replay.sbatch uses the closed raw
files from job 6033129 as a pilot fixture and retrieves a May 2022 check.
For a different attempt, bind the new source path explicitly. Copy the two
validated NPZ subsets to REPLAY. Use separate empty working folders and the
coordinator root on PYTHONPATH. The inference environment needs the approved
SEK production artifacts and obsweatherscale checkout, as for predict.py.

```sh
python3 -m hybrid_wind.first_day features "$TMP" "$REPLAY"
python3 -m hybrid_wind.first_day infer "$TMP/sek2020/prod"
python3 -m hybrid_wind.produce "$TMP/hybrid/early" result 2005-01-01T00 2 \
  --commit "$COORDINATOR_COMMIT" --hicar "$HICAR_COMMIT" --target target.npz
python3 -m hybrid_wind.audit result --start 2005-01-01 --stop 2005-01-01T02
```

Use --alternative on the features step in a fresh folder to test the other lag.
Audit without dates checks the entire archive. It requires unique conditioning
coverage, consistent grid and code revisions, and matching reused forcing hashes
under each static file. It reports replacement lags and input modes separately.
A successful inventory says nothing about forecast accuracy, calibration or
climatic homogeneity. Ready markers without valid data are errors.
