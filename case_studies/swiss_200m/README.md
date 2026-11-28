# Switzerland 200 m R&D case

Follow the [CSCS walkthrough](../../docs/balfrin-quickstart.md) for the
same workflow on the smaller Alpine bridge grid.

`REFERENCE_SETUP.md` is the scientific specification and
`config/hicar_swiss_200m.nml.in` is the executable namelist template. The
evaluated configuration uses 80 levels to 15 km, native hourly hicarprep
forcing on exact HHL/HFL, regular full-domain relaxation, fixed alpha 1,
Sx/TPI on, Noah-MP, and terrain-corrected 600 s radiation. National RRTMGP
production currently uses synchronous OpenACC execution with deferred uploads
disabled; asynchronous execution produced placement-dependent non-finite
winter state despite passing shorter autumn qualifications.

Two four-season campaigns found neither Sx setting consistently better than
native REA-L/interpolation-only. Sx-off reduces common-regime over-damping but
loses the Sx-on autumn vector advantage. The completed campaign used CPU RRTMG
and was only numerically restart-reproducible; production `0b9b0cb6` also
qualifies GPU RTE-RRTMGP v1.9.3 with bitwise one-node and 12-node restart gates.

Maintained scripts build HICAR, prepare atmospheric/land input, render the
namelist, run restartable segments, retrieve SwissMetNet data, and compare
HICAR with stations and REA-L. New experiments should be small one-factor diffs
from the reference and must recreate their runtime/inputs because Balfrin
scratch is intentionally empty.

## One-factor sensitivities

Keep a reference run with the same initial state, forcing, topology, and
output cadence. Set one campaign JSON option per candidate.

| Option | Candidate | Reference |
| --- | --- | --- |
| `sx_dmax` | `300.0` m with Sx enabled | `600.0` m with Sx enabled. Use the existing Sx-off case as an additional control. |
| `rrtmgp_diagnose_pressure` | `true` to log layer pressure diagnostics | `false` |
| `rrtmgp_pressure_floor` | `true` to test the radiation-only safeguard and log adjusted layers | `false` |
| `output_deflate_level` | `1` for lossless shuffle and deflate on output files | `0` |
| `batch_advection` | `true` to batch passive scalars in the first two RK3 stages | `false` |

The renderer exposes matching flags. Model segments check the rendered
namelist before launching the integration. For a pressure case, begin with
diagnostics alone and check `model.out` for the number of thin and
non-monotone layers before testing the floor. Batched advection applies to
third-order horizontal and vertical advection with constant-z diffusion off.
It uses extra device scratch; compare wall time, peak memory, and decoded
fields on the same topology.

To measure compression on a closed wind-climatology output file, run
`validation/compact_wind_climatology_output.py INPUT OUTPUT` with distinct
paths. The JSON report includes size, copy time, and decoded-value check
time. Compare native writer time separately before selecting a campaign
compression level.


## Hourly wind campaign

The hourly profile validates every closed record. Only the initial cold-start
record carries the intentional wind fill mask. Use
`max_sustained_wind_speed_ms` for the 10 m and 50 m maxima of ten-minute
means. The legacy `max_wind_speed_ms` option still applies to instantaneous
wind output. National evaluation sends the hourly profile to the hourly
SwissMetNet reader and writes one wind report per season.

The Linard hourly-wind configuration uses a separate campaign root and
requires forcing with `target_mass_vertical_coordinate=authoritative_static_HFL`.
It pins HICAR `195b96bb`, which fixes hourly interval accounting and samples
10 m wind after the surface-layer calculation. The segment launcher uses
NCCL sockets on Linard's `hsn0` and checks the capacity of every assigned GPU
before integration.

The campaign's compact archive runs on closed output after segment validation.
It keeps the same grid and all hourly wind statistics inside Switzerland plus
5 km, retains surface diagnostics every six hours, and uses CF int16 wind
packing at 0.01 m/s with shuffle and deflate. For a different grid, use
`validation/prepare_wind_archive_mask.py` with a closed grid sample and a
Swiss-only RFC 7946 GeoJSON boundary. The production mask uses swisstopo
swissBOUNDARIES3D January 2020, layer `tlm_landesgebiet`, filtered to `ICC=CH`.
See the [campaign archive and cleanup workflow](../../orchestration/README.md).

## Optional comparisons

Use `validation/compare_hicar_rea_l_to_smn.py` for the evaluation output
profile, or `validation/compare_wind_climatology_to_smn.py` for hourly wind
output. Pass the closed model outputs, the case runtime domain, observations
and the matching REA-L reference files. The observation retrieval and native
ICON station sampling jobs are in `scripts/`.
