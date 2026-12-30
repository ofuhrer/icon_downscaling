# Qualification of the Swiss 250 m wind analysis

**Development decision.** Retain the 24-level solver and incremental reconstruction as
the research control. No national skill claim or full archive allocation. Speed skill
has yet to justify the extra computation over the inexpensive statistical baseline.

## Surface skill and mass closure

The 32 km Gaudergrat grid has 129 × 129 cells, 250 m spacing and an 8 km terrain
blend at its edges. The test uses 18 UTC intervals ending at 13–21 on 2 May and
09–17 on 3 May 2022. The frozen MLWind posterior excludes the 11 nearby
conditioning sites. WFJ is outside the training sites and in the interior. ARO was
in training and lies in the rim. The dates belong to a training year. These two
samples do not establish out-of-year or national performance.

| Mean absolute speed error in m/s | WFJ | ARO |
|---|---:|---:|
| MLWind at the native station cell | 0.898 | 0.282 |
| REA-L hourly speed from the station predictors | 1.161 | 0.506 |
| 75% MLWind + 25% REA-L | 0.931 | 0.315 |
| HICAR 250 m | 1.165 | 1.022 |
| Diagnostic projection without station input | 1.117 | 0.598 |
| 75% collocated MLWind + 25% diagnostic after projection | 0.922 | 0.329 |
| Hybrid with centred face reconstruction | 1.050 | 0.346 |
| Hybrid with incremental reconstruction | 0.975 | 0.348 |
| Incremental hybrid with slope-following speed increments | 0.976 | 0.347 |

All hybrids lift a 75% hourly speed increment along the background flow with
100 m decay depth and calm-wind damping before mass adjustment. The collocated
MLWind errors are 0.898 and 0.298 m/s. The incremental calculation transfers
only the pressure correction back to cell centres and avoids smoothing the initial
wind. The final variant preserves cross-interface velocity during the statistical
update by changing physical vertical velocity along slopes. Neither variant beats
the cheap blend on this sample.

At WFJ the incremental hybrid reduced mean horizontal vector error from 1.777 to
1.749 m/s and direction MAE from 36.98 to 36.64 degrees versus the unconditioned
diagnostic. All 18 observed hourly vectors from six ten-minute samples had magnitude
at least 1 m/s. The largest incremental hybrid face-flux residual was below
5.7 × 10⁻¹⁴ kg m⁻² s⁻¹. This checks discrete continuity only. The method lacks
time-dependent dynamics, independent direction observations as input, and
validated transport trajectories.

Reproduce with the README commands and the same inputs. Coordinator 0f80155
gave the centred reference. At e1d4191 the reference station CSV was identical.
Use --increments for the second reconstruction and add --tangent at e7edd4f
for the last row and the REA-L baseline. Score with
`python3 -m case_studies.gaudergrat_2022.hybrid_check FORCING ARCHIVE RESULT`.
The HICAR pin for these cases is 0294a983.

A separate HICAR development probe on Balfrin debug, job 6033111, started
from ae562a9 and 0294a983 with wind_only changed to true in the national
namelist and the Gaudergrat lidar output interval changed from 300 to 3600 s.
The 32 km grid used 250 m spacing, six passes and original columns from
00 to 02 UTC on 2 May. All horizontal 3D and 10 m outputs were frozen despite
first-level input U and V changes reaching 3.63 and 4.25 m/s in the first hour.
Exclude this shortcut from cost and skill comparisons.

## Historical station support

At 683c39e, coverage.py checked 175,320 ending hours in the corrected
SwissMetNet fkl010h0 series against installations.csv and excluded every test
ID in the 2020 target split. The minimum number of available reports was 36.
Screening for positive speeds through 75 m/s, finite location, 6–15 m masts
and dates strictly within installation validity left a minimum of 30. Average
counts were 36.36 in 2005 and 124.44 in 2020. Only eight IDs passed 90%
coverage in each individual year. This screen omits exact zeros and change
dates. Roof exposure, actual installation moves and regional gaps still matter.
No local corrected series covered the Gaudergrat domain in 2005.

To isolate sensitivity to the changing network, hold the 2020 weather, station
targets, features and production GP fixed. Restrict the 685 context IDs to those
having at least 90% raw corrected availability in 2005. This separate proxy
uses 25 IDs and a mean of 24.91 contemporaneous 2020 observations per hour.
It does not simulate 2005 weather or the real 2005 reporting pattern.

| 2020 method | Hourly MAE | MAE of annual means | CSI above 8 m/s |
|---|---:|---:|---:|
| MLWind, full network | 1.203 | 0.744 | 0.229 |
| MLWind, sparse network | 1.252 | 0.766 | 0.209 |
| 75% MLWind + 25% REA-L, full | 1.162 | 0.734 | 0.247 |
| Same blend, sparse | 1.199 | 0.745 | 0.236 |

Errors are in m/s on 403,919 matched station-hours at 48 Swiss sites, weighted
equally by site. CSI pools events. Thinning raised MLWind hourly MAE at 41 sites.
The mean increase was 0.049 m/s with a 95% temporal bootstrap interval of
0.045–0.052, conditional on these sites. The calculation used 2,000 paired
resamples of seven-day circular blocks shared across stations. Across all
8,784 predicted hours, site annual means shifted by −0.082 to +0.345 m/s.
Five absolute changes exceeded 0.2 m/s. A network change can thus affect a
climatology even if the driving meteorology is identical.

At 5d50b30 use network.py SOURCE REPLAY --corrected CSV with the existing
annual-context, annual-prod and annual-target NPZs in SOURCE. In REPLAY run
analysis/wind2020/predict.py sparse /absolute/path/to/prod with obsweatherscale
ec7c312, PyTorch 2.6.0 and GPyTorch 1.15.1. Run network.py SOURCE REPLAY
and sensitivity.py SOURCE REPLAY at 60d7cdb for the tables and uncertainty.

## Processing and archive boundary

Balfrin pp-short job 6033116 at 5021e40 prepared the three REA-L endpoints
starting at 00 UTC on 1 January 2005 in 194 s on eight CPUs, with existing
Gaudergrat geometry and 2021 external fields extrapolated backward. The
two-hour local diagnostic product at 8df4799 had domain means 1.651 and
1.596 m/s and a maximum change of 3.506 m/s. This tests the beginning of the
archive without spin-up. No station correction was supplied. The separate
2 May 2022 12–14 UTC withheld-MLWind block matched the incremental results for
speed, eastward and northward wind exactly after float32 conversion. Both
blocks passed checksum restart. This does not verify continuous FDB coverage.

The full 1,649 × 1,145 buffered grid requires 3.97 TB in decimal units for
three uncompressed float32 hourly fields before coordinates, support, metadata,
uncertainty and temporary forcing. Archive daily blocks and recycle forcing
only after validation. Repeated endpoint preparation and the 80-level
HICAR input pipeline require separate accounting.

Balfrin pp-short job 6033122 at d3e0495 used the bare static 32 km grid,
12 allocated CPU cores and one operational MLWind interval ending 14 January
2020 at 01 UTC. Elapsed time was 329 s, including 23 s before the first
forcing record, 119 and 184 s for the two hicarprep endpoints, 0.74 s to
produce a 465 KiB NetCDF and 0.098 s for restart verification. Domain mean
speed was 2.023 m/s, with face residual 3.41 × 10⁻¹⁴ kg m⁻² s⁻¹. The
delivered target is for engineering tests only. FDB and cold-start costs
in this short run cannot be scaled by grid-cell count.
