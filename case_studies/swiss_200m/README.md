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

## Optional comparisons

Use `validation/compare_hicar_rea_l_to_smn.py` for the evaluation output
profile, or `validation/compare_wind_climatology_to_smn.py` for hourly wind
output. Pass the closed model outputs, the case runtime domain, observations
and the matching REA-L reference files. The observation retrieval and native
ICON station sampling jobs are in `scripts/`.
