# Qualification of the Swiss 250 m wind analysis

**Development decision.** Retain the [native Swiss grid](#native-swiss-grid)
with the 24-level solver and incremental reconstruction as the research
control. It removes a second nearest-cell lookup. The [February test](#strong-wind-test)
exposed large positive ridge errors in the unconditioned background. Investigate
surface drag and the height of the background wind before increasing the
statistical correction. The 20-year production remains unqualified.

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

## Boundary hours with station conditioning

The development tests now include both ends of the requested archive. Each
block passed its own checksum and interval audit at 2dc7c09. The first-day
experiment uses a reconstructed posterior and the last uses a delivered grid.
A common historical conditioning policy still needs qualification.

* On 1 January 2005, job 6033129 at 98fb150 retrieved 84 native GRIB messages.
  This covers the first two hours and six ten-minute averages for each of three
  hours for U and V. Job 6033131 at 4c44485 interpolated them to the 1 km
  LV95 parent cells and station locations with barycentric weights in UTM 32N,
  then repeated the experiment for 2 May 2022. In that replay the maximum grid
  differences from the archived hourly U and V averages were 0.00044 and
  0.00054 m/s. Other directly retrieved fields passed the scale checks in
  first_day.py. Nocturnal CAPE_MU had a 0.0021 J/kg discrepancy. The initial
  relative check failed and the near-zero CAPE tolerance was set to 0.01 J/kg.
  This tests the input remap, not full posterior equivalence.
* At 3dc2e14 the reconstructed GP used the hourly 2005 weather regime, 50 m
  terrain with sector-dependent exposure, and the frozen production model.
  Only common context IDs with dated 6–15 m masts within 50 m of the archived
  coordinates were admitted. Of 21 candidate sites 20 and 21 positive observations
  entered the respective hours. The local terrain lookup uses existing static
  values, including station exposure by exact sector recovered from the 2020
  predictors. No 2020 wind observations enter the conditioning. The nearest
  installation and terrain representations still require historical review.
  The mean hybrid speeds were 1.734 and 1.639 m/s. The worst mass residual was
  5.24 × 10⁻¹⁴ kg m⁻² s⁻¹. The two diagnostic-only means above are controls.
* Following the frozen feature convention the predictor named p1h represents
  the previous hour. The missing lag for the first interval was set to the
  current wind, marked by lag_fill=1. Replacing it by the following hour at
  314180e gave a mean absolute difference of 0.012 m/s and a maximum of
  0.389 m/s across the first map. The second map matched exactly. This is
  a sensitivity test, not an uncertainty bound.
* Job 6033126 at 35c6032 prepared 31 December 2024 23 UTC and 1 January
  2025 00 UTC in 431 s. Job 6033136 at 3dc2e14 paired those records with
  the January 2025 WmeanH grid using operational.py. The single hour ending
  at archive hour 175,320 had domain mean 1.936 m/s and residual
  2.54 × 10⁻¹⁴ kg m⁻² s⁻¹. Production and restart verification took
  0.964 and 0.113 s within the 23 s CPU job.

The independent vector calculation at 21ebf05 used the same 18 observed WFJ
hours as the surface test. The REA-L hourly mean components gave mean vector
error 1.741 m/s and direction MAE 36.99 degrees. HICAR gave 1.797 m/s and
36.60 degrees after rotation of run 6011061 and trapezoidal integration of
five-minute output from compact job 6011062. The hybrid at 1.749 m/s and
36.64 degrees has no demonstrated advantage in direction on this sample.

## A second mass correction and a cheaper input path

The Gaudergrat run at 29e83d9 used --increments --compensate. It balances
each endpoint once. A surface speed correction follows the balanced
direction. An opposing flow centred around 500 m AGL cancels the column
integral of each horizontal mass increment. Integration of continuity then
supplies the vertical increment with both boundaries unchanged. A 2 km taper
preserves the side fluxes. The compensated and incremental cases used
identical GP grids and unconditioned fields.

The compensated WFJ speed MAE was 0.942 m/s. Mean vector error was 1.738 m/s
and direction MAE was 36.98 degrees. The ARO speed MAE was 0.350 m/s. Maximum
face residual was 5.1 × 10⁻¹⁴ kg m⁻² s⁻¹. The imposed return circulation is
a structural assumption. Across the 18 hours the mean of the endpoint
volume RMS changes in W was 0.069 m/s, with peak change 2.157 m/s. Validate
the vertical response independently before using this variant in transport.

The paired sensitivity at d4ef00f (`python3 -m hybrid_wind.reduced FORCING RESULT`
on the incremental case) replaced the moist density by 1.225 exp(−z/8500)
in SI units, where z is geometric height in metres above sea level. Across all
18 hours and 129 × 129 cells, absolute speed changes averaged 0.0017 m/s
and reached 0.0214 m/s. Also replacing W by flow tangent to the mass levels
increased those changes to 0.0405 and 0.568 m/s. Retain native W.

Direct reader job 6033221 on pp-short at b7d0d17 used four CPUs and 42 s
on the same 32 km case as job 6033122. It decoded U, V, W and HHL only.
It used the original RBF weights, remapped positive layer thicknesses,
excluded levels buried by target terrain and retained three extra levels
above the analysis for the W boundary treatment. Across both endpoints the
largest difference from the 24-level hicarprep U, V or W was below
5 × 10⁻⁷ m/s. With identical statistical input the mean absolute and maximum
speed changes were 0.0014 and 0.0108 m/s. This is a comparison of fields,
not station skill or a production speedup factor. The jobs differ in I/O,
resource allocation and cache state.

## National pilot

Balfrin pp-short job 6033118 at b633c05 prepared the 412 × 286 km
azimuthal-equidistant domain centred at 46.815° N, 8.225° E. The 30 km outer
terrain blend is included. The grid has 1,649 × 1,145 cells, 250 m spacing and
minimum layer thickness 16.95 m. Static preparation and RBF weights took
28 min 02 s on one exclusive CPU node.

Job 6033128 at 35c6032 on 14 January 2020, 00–01 UTC used the delivered
MLWind grid. The 540 s exclusive CPU allocation included 32 s of setup and
target mapping, 234 and 214 s for the forcing endpoints, 47.16 s for analysis
and validated publication, and 9.21 s for a second invocation verifying
restart. Peak reported batch RSS was 198,739,744 KiB. No GPU was used for
this replay. The 50,397,624-byte NetCDF passed transfer checksum and local
validation. Across the full buffered domain the mean speed was 2.246 m/s,
range 0.022–19.592 m/s. The maximum residual was 7.53 × 10⁻¹⁴ kg m⁻² s⁻¹
or less. The statistical increment had full support in 1,468,680 cells and
partial support in 99,969. Neither quantity measures station proximity.

Reusing endpoints, a simple extrapolation of 224 s per input and 47.16 s
per output gives 10,909 + 2,297 CPU node-hours. Repeating the measured 32 s
setup for every hour would add 1,558. Treat these as single-case scenarios.
They exclude inference, complete early-period reconstruction, retries and
long-term archive I/O. The historical GPU estimate for MLWind mean alone
is 240 GPU node-hours, based on the monthly job estimate. It was not measured
by this pilot. Keeping all 80-level forcing records would require hundreds of
terabytes. Use rolling inputs and multi-hour output blocks in cost trials.

### National wind input experiment

Job 6033222 at d4fff21 repeated the national hour on one exclusive pp-short
node with eight requested CPUs. It used 116,494 donors, 81 HHL interfaces,
241 wind messages per endpoint and the analytic density above. The 166 s
allocation included reading and recomputing the original reference. The
recomputed speed and vector components were checked against job 6033128.
Before projection each wind component matched the reference to within
0.000001 m/s. After projection the absolute speed change averaged 0.00225 m/s
and peaked at 0.06954 m/s. The vector change averaged 0.00317 m/s, with
95th percentile 0.01106 and maximum 0.07125 m/s. The largest residual was
9.13 × 10⁻¹⁴ kg m⁻² s⁻¹.

Geometry extraction took 4.71 s and setup 25.42 s. Reading and decoding
the two wind inputs took 5.49 and 5.06 s, remapping 20.61 and 20.66 s.
At 25.91 s per shared endpoint and 14.70 s per analysis, these operations
alone would take about 1,978 CPU node-hours over 175,320 hours. This
excludes geometry, startup, GP predictors and inference, product validation,
publication, retries and archive transfers. Measure a full daily block before
using either scenario to size an allocation. HICAR pin 0294a983 applies
throughout these national experiments.

## National station comparison

For 14 January 2020, 00–01 UTC, job 6033154 at c6c617d supplied native LV95
predictors. At 97fcc84 the frozen MLWind Gaussian process (GP) used 497
finite observations among 685 eligible context sites. All 83 target IDs
were excluded from conditioning. The maximum absolute discrepancy on
replaying their archived station posterior means was 1.28 × 10⁻⁷ m/s.
Job 6033175 at 2cfba01 applied both corrections to this separate map.
The operational target from the engineering pilot was excluded. The
comparison uses the 19 SwissMetNet and 29 partner sites with observations
in the Swiss split. The code at 62e5a88 checks the input hash and both
nearest-cell selections. The maximum site to diagnostic cell distance was
142.3 m. Terrain position index (TPI) within 2 km is a proxy for terrain
exposure. The low and high classes omit 23 intermediate sites.

| Speed MAE in m/s | All 48 | TPI below −50 m (13) | TPI above +50 m (12) |
|---|---:|---:|---:|
| REA-L | 1.420 | 1.589 | 2.068 |
| HICAR 200 m | 1.294 | 1.740 | 1.838 |
| MLWind at station | 1.317 | 1.226 | 2.068 |
| 75% MLWind at station + 25% REA-L | 1.226 | 1.254 | 1.897 |
| MLWind nearest native cell | 1.369 | 1.197 | 2.317 |
| 75% native cell + 25% REA-L | 1.263 | 1.234 | 2.068 |
| 75% native cell + 25% diagnostic | 1.217 | 1.299 | 1.889 |
| MLWind sampled via diagnostic grid | 1.586 | 1.149 | 3.250 |
| 75% mapped cell + 25% REA-L | 1.430 | 1.198 | 2.768 |
| 75% mapped cell + 25% diagnostic | 1.379 | 1.263 | 2.589 |
| Diagnostic alone | 1.296 | 1.864 | 1.673 |
| Incremental hybrid | 1.329 | 1.249 | 2.623 |
| Compensated hybrid | 1.326 | 1.226 | 2.579 |

The blends are scalar controls evaluated at the sites. In particular 1.217
is an unprojected sensitivity calculation with two separately sampled inputs.
It is not a score for a mass-consistent native-grid solution. The incremental
hybrid improved on the mapped REA-L blend by 0.102 m/s. Against the point
REA-L blend it was better at 27 sites but worse in aggregate by 0.102 m/s.
The 95% spatial bootstrap interval for that difference was −0.081 to +0.279
m/s across 18 occupied blocks, conditional on this single weather situation.

Mapping through the diagnostic grid changed the selected native cell at
22 sites. Mean distance to the source centre grew from 107 to 137 m, with
a maximum of 262 m. The average absolute speed change was 0.264 m/s over
all sites. Only CHA exceeded 8 m/s in observations. Its 15.1 m/s compares
with 12.70 diagnostic, 9.44 station GP, 9.93 native GP, 3.48 mapped GP and
5.93 incremental hybrid. The changed sample explains a large part of the
loss at CHA. It cannot explain the entire error.

The incremental residual was 6.72 × 10⁻¹⁴ kg m⁻² s⁻¹. Despite similar closure
the compensated method changed local vertical wind by up to 15.50 m/s
across the buffered grid. Exclude this variant from production. The subsequent native-grid study below tests the
incremental method on the LV95 lattice. Keep site and grid controls separate. Require multiple
seasons, independent years, direction, extremes, annual means and network
sensitivity before choosing the production method.

## Native Swiss grid

At ee52908 the solver used the MLWind predictor terrain on the native
EPSG 2056 grid. Every statistical prediction is applied at its own cell
centre. Inputs use U, V, W, HHL and analytic density, with the original
24-level projection. The small 129 × 129 CHA grid uses an 8 km outer
terrain and increment taper. The 1,480 × 1,060 Swiss grid uses 10 km.
All 48 station cells are fully supported. A 250 m centre still differs
from a station footprint. This experiment changes the DEM, projection,
perimeter and density together. It measures their combined effect.

Jobs 6033245 and 6033247 on pp-short used exactly the same 14 January
2020 posterior as job 6033175. At CHA the national hybrid rose from
5.93 to 10.32 m/s and diagnostic speed from 12.70 to 12.79 m/s against
15.1 m/s observed. Small and large grid hybrid speeds at CHA differed
by 0.0011 m/s. Both selected the native GP prediction of 9.93 m/s.

| January speed MAE in m/s | All 48 | Low 13 | High 12 |
|---|---:|---:|---:|
| Original hybrid | 1.329 | 1.249 | 2.623 |
| Native diagnostic | 1.378 | 1.987 | 1.712 |
| 75% native GP + 25% native diagnostic | 1.230 | 1.336 | 1.844 |
| Native projected hybrid | 1.190 | 1.318 | 1.945 |
| 75% station GP + 25% REA-L | 1.226 | 1.254 | 1.897 |

At 93a02e0, hybrid MAE dropped from 1.819 to 1.548 m/s for the 22 sites
where the original mapping changed the GP cell and from 0.914 to 0.887
for the other 26. Against the cheap point blend the native hybrid improved
at 33 sites. Its MAE difference was −0.036 m/s with a 95% spatial bootstrap
interval of −0.200 to +0.117. The interval against the original hybrid
was −0.356 to +0.009. Both include zero. Against the native GP alone
the difference was −0.179 with interval −0.299 to −0.046. All three
intervals describe this hour only.

The national experiment used an exclusive CPU node for 311 s including
192.46 s for reusable interpolation weights, 23.23 s for geometry,
17.36 and 17.38 s for remapping and 9.07 and 9.85 s for the diagnostic
and hybrid solves. Maximum hybrid face residual was 5.92 × 10⁻¹⁴
kg m⁻² s⁻¹. The native grid reduces the three-field uncompressed surface
storage estimate to 3.30 TB before coordinates and metadata.

### Restart and compute on LV95

The direct driver reads only wind and geometry from REA-L. It checks
the full donor HHL between UTC cycles and rejects a changed geometry.
Projection uses analytic density and rotates winds into grid coordinates
and back. The two-hour operational replay from 13 January 2020 at 23 UTC
used the next cycle at midnight. The CHA run at 56ea44b, job 6033248,
and national run at f1ea93f, job 6033253, both passed checksum restart,
local validation and interval audit. There were no missing, overlapping
or conflicting hours. Neither delivered-map replay is a holdout test.

The national run took 153 s on an exclusive CPU node. The driver used
95.04 s to compute, validate and publish, then 1.13 s to verify restart.
The allocation included the delivered-map read, FDB extraction, decoding,
startup and audit. Repeating the same two-hour blocks would consume
3,726 CPU node-hours for the archive before GP reconstruction, transfer,
retries or storage management. Static interpolation weights were reused.
Treat this single cold run as a scenario. A daily benchmark must check
the amortized cost. HICAR pin 0294a983 applies to all native-grid jobs.

### Strong-wind test

Hour 986 ends at 02 UTC on 11 February 2020. It maximized mean REA-L
station speed over the 48 Swiss sites in 2020. This selects for a strong
forcing case, including potential REA-L overprediction. Job 6033249 at
166ea2d retrieved predictors. The posterior used 501 reporting sites and
matched the archived point means to within 9.2 × 10⁻⁷ m/s. Job 6033250 at
f1ea93f produced the two checked NetCDFs in 175 s, with identical U/V/W,
terrain, geometry and analytic density. The hybrid file passed restart
and had a maximum residual of 1.95 × 10⁻¹³ kg m⁻² s⁻¹ or less. The control
omits station input. The scores at d7a13fc include all 48 sites.

| February speed MAE in m/s | All 48 | Low 13 | High 12 | Observed above 8 m/s (23) |
|---|---:|---:|---:|---:|
| REA-L | 4.950 | 4.954 | 6.910 | 4.043 |
| HICAR | 5.503 | 3.368 | 10.493 | 6.137 |
| MLWind at station | 2.689 | 2.817 | 3.654 | 3.663 |
| MLWind native cell | 3.032 | 2.882 | 4.925 | 4.409 |
| Cheap point blend | 2.518 | 2.413 | 3.169 | 2.775 |
| Native diagnostic | 6.892 | 3.787 | 15.421 | 6.346 |
| 75% native GP + 25% diagnostic | 2.763 | 2.245 | 4.151 | 2.926 |
| Native projected hybrid | 2.802 | 2.215 | 4.314 | 3.092 |

At the 12 high sites, the diagnostic averaged 26.57 m/s and exceeded
observations at every site. Observations averaged 11.15 m/s and the hybrid
12.30 m/s. At all 48 sites the hybrid bias was +0.071 m/s. Among the 23
observations above 8 m/s it was −2.209 m/s. For that threshold the hybrid
had 17 hits, 6 misses and 7 false alarms (CSI 0.567), versus 18 hits,
5 misses and 4 false alarms (CSI 0.667) for the cheap point blend.
Surface drag and ridge exposure are hypotheses for further testing.
The residual checks do not constrain the amplitude of the surface wind.

### Summer and matched-grid controls

Hour 4718 ends at 14 UTC on 15 July 2020. This is a summer afternoon
development case with no observed exceedance of 8 m/s. Job 6033254 at
166ea2d supplied the predictors. With 510 active context sites the GP
matched archived station predictions to within 1.8 × 10⁻⁷ m/s. Job 6033265
at f1ea93f produced the checked pair in 169 s. The hybrid passed restart
with residual 7.19 × 10⁻¹⁴ kg m⁻² s⁻¹ or less. Its MAE was 1.006 m/s at
low sites and 1.305 at high sites, versus 1.158 and 1.409 for the cheap
point blend. The overall MAE difference of −0.086 had a spatial interval
of −0.162 to +0.016 m/s.

For all three cases support_check.py at 7f3fc5f compared the station and
gridded versions of both predictors. The point blend uses predictors at
the station. The grid blend uses native GP and its corresponding 1 km
parent speed, each sampled once at the chosen 250 m cell. Each blend
assigns 75% to MLWind. Values are MAE in m/s at the same 48 stations.

| 2020 ending UTC | Point blend | Grid blend | Projected hybrid | Hybrid minus grid blend, 95% spatial interval |
|---|---:|---:|---:|---:|
| Jan 14, 01 | 1.226 | 1.275 | 1.190 | −0.085 [−0.168, −0.011] |
| Feb 11, 02 | 2.518 | 2.730 | 2.802 | +0.072 [−0.238, +0.339] |
| Jul 15, 14 | 1.108 | 1.108 | 1.022 | −0.086 [−0.168, −0.003] |

The February gap relative to the point blend is +0.284 m/s with interval
+0.044 to +0.529. Most of that gap disappears when both methods operate
on the grid. The independent diagnostic and hybrid comparisons in July
gave 1.307 and 1.022 m/s, versus 1.173 HICAR, 1.449 REA-L, 1.062 station
GP and 1.069 native GP. A 75% native GP and 25% diagnostic scalar blend
gave 1.060. Keep point and map evaluations separate. The three selected
hours provide no independent annual or directional assessment.
