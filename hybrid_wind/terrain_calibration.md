# Wind corrections over complex terrain

**Keep the directional model in pilot use.**
The [24 national days in 2019](#verified-24-day-sample-and-2019-estimates)
and [24 matched dates in 2023](#verified-24-day-replication-in-2023)
show lower hourly speed MAE than the grid blend. The advantage over
MLWind on those days is uncertain. Both years expose large errors for strong winds
at specific valley sites. No variant has a verified annual projected
field. Treat station uncertainty and climatological trends separately
from hourly speed skill.

Use the [frozen protocol](qualification.md#independent-evaluation-freeze)
and [conditional GP](qualification.md#conditional-speed-correction). The
48 target IDs are excluded throughout. Development uses 2020. The 2019
and 2023 samples are outside the calibration period, but earlier results
were available when designing these experiments. The new comparisons are
retrospective. Speed errors in m/s weight reporting sites equally.
Vector errors average paired Euclidean distances within each site
and give the reporting sites equal weight. Count
events where hourly mean speed exceeds 8 m/s. High and valley refer to
2 km topographic position index (TPI) above +50 and below −50 m at the
station. Neither class establishes instrument exposure.

## Bounding the statistical correction

Let B be the remapped background speed before the station update, G the
dated GP speed and C the [calibrated mean](qualification.md#fitting-and-development).
With a nominal 75% update toward a target T, the speed becomes
(B + 3T)/4. Choose T = (4C − B)/3, clipped to the segment between G
and C. The update goes only as far toward C as needed when the background
already contributes in that direction. The actual model retains calm
damping, vertical decay, boundary taper and the 3D projection. Its final
speed can differ from C.

At 46df983 the development screen used existing columns from 6034400.
Before projection the parallel speed update is linear in the target.
Recover the response from the original before/after values, rejecting
degenerate denominators. On 11 February, MAE was 2.558 for G, 2.723 for
C and 2.574 bounded. On 15 July the values were 0.921, 0.889 and 0.886.
Two alternatives using the parent anomaly or limiting the background to
the predictive interval raised storm error on strong winds from 3.154 to
3.945 and 3.736.

At 5c4cefb the same **pre-projection** calculation on the first two days
of each 2019 quarter gave MAE 1.363, 1.362 and 1.333 on 8,772 pairs.
Hits were 84, 118 and 98 of 439, with 120, 182 and 138 false alarms.
Valley hits were 2, 6 and 3 of 78. On 1–4 January the three MAEs were
1.687, 1.731 and 1.659. These samples overlap on 1–2 January and agree
exactly there.

### Three national replays

Use bc4a77f and HICAR 0294a983 with the original controls 6033543,
6033544 and 6034626 and calibrated targets from 6034841, 6034842 and
6034849. Pilot 6034885 covered 01–02 UTC on the storm day. The full
day reproduced the pilot's station winds, domain summary and closure
exactly. All three full days passed repeat publication, input identity
and audit. Read with bounded_score at ed05abe or its identical source
at cf50617. Each triple below is **original / calibrated / bounded**.
The gridded blend is 75% of the original dated GP and 25% REA-L.

| UTC day | Pairs | Blend speed MAE | Projected speed MAE | Projected vector error | Hits / false alarms |
|---|---:|---:|---|---|---|
| 2020-02-11 | 1,145 | 2.499 | 2.527 / 2.672 / 2.543 | 3.048 / 3.102 / 3.073 | 189/129 · 199/157 · 192/134 |
| 2020-07-15 | 1,123 | 0.980 | 0.887 / 0.859 / 0.857 | 1.442 / 1.376 / 1.395 | 0/0 · 0/0 · 0/0 |
| 2023-01-01 | 1,034 | 1.611 | 1.493 / 1.435 / 1.436 | 1.950 / 1.751 / 1.843 | 30/1 · 41/7 · 35/6 |

The bounded change from the original in equal-site MAE was +0.015
[−0.001, +0.036], −0.031 [−0.057, −0.007] and −0.057 [−0.096, −0.026].
These are 95% spatial intervals from 5,000 resamples of 50 km tiles
conditional on each day's weather. Against the calibrated storm field
the change was −0.130 [−0.253, −0.007]. The gridded blend still led
during the storm on scalar MAE. Bounded mean vector error beat the
gridded blend all three days. HICAR led on the July vectors at 1.268.
Direction MAE for winds ≥1 m/s changed from 27.45° to 27.30°, 37.81°
to 37.84° and 42.27° to 42.09° against the original projection.

| Job | Elapsed s on 8 CPUs | Peak m/s | Max mass residual kg m⁻² s⁻¹ | Interior mean change m/s | Mean absolute change m/s |
|---|---:|---:|---:|---:|---:|
| 6034888 | 971 | 44.09 | 1.55 × 10⁻¹³ | +0.027 | 0.042 |
| 6034889 | 986 | 14.29 | 8.74 × 10⁻¹⁴ | −0.090 | 0.151 |
| 6034890 | 995 | 20.51 | 7.09 × 10⁻¹⁴ | −0.079 | 0.137 |

Changes are relative to the original across 1,372,000 untapered cells
per hour including areas outside Switzerland. The first calibrated
storm field had a +0.267 m/s interior shift. These replays used 6.56
allocated CPU-hours and zero GPUs. They reused the weather and both
statistical fields. Exclude them from end-to-end cost extrapolation.

## Wind direction relative to the terrain

### Station predictions over whole years

The [experiment at 8893511](README.md#flow-relative-to-the-terrain)
tests whether the direction of flow relative to the surrounding
terrain helps distinguish exposed valleys from sheltered ones. Run the
same dated GP and learn a correction in m/s with 48 shallow regression
trees. No coordinates, station names or site climatologies enter the
trees. Each fit samples the same 400,000 available station-hours for all
three predictor sets. The 121 possible conditioning stations use leave-one-out
predictions. The additional 268 can supply training responses but never
condition the simultaneous wind analysis. The 83 excluded IDs include
all 48 evaluation sites.

1. Use dated GP speed, REA-L 10 m speed, 500 m and 2 km TPI and elevation.
2. Add speed at REA-L model level 71.
3. Add the archived 500 m exposure and four wind-relative angles. For
   each of 32 directions take the steepest signed elevation angle on
   the 250 m DEM at distances 250 to 3,000 m in 250 m steps. Interpolate
   angles along the upwind, downwind and two perpendicular directions.
   At each of 10 m and model level 71 use the cross-flow minus along-flow
   average and the upwind minus downwind angle. Dampen both contrasts
   below 1 m/s. The calculation treats east and north components as
   parallel to the LV95 axes, neglecting local grid convergence.

Hold out each 2020 quarter and a week either side for development.
For transfer fit once on 2020 after excluding the first week and
the two end hours, with the existing calendar gaps. Draw from
3,055,433 eligible responses. Evaluate 2019 and 2023 unchanged.
The comparisons are retrospective. Previous diagnostics on those
sites and years influenced the choice of predictors. The response
model never trained on the evaluation IDs or transfer years.
The underlying MLWind network and simultaneous observed inputs
retain their [previous limitations](qualification.md#independent-evaluation-freeze).

Equal-site MAE in m/s on matched reports. Each entry gives hourly
MAE followed by the MAE of station means over the available hours.
The blocked 2020 values pool four different fits. HICAR is the
200 m comparison on the same development hours. The comparison
below concerns point forecasts before gridding and projection.

| Model | 2020 development | 2019 transfer | 2023 transfer |
|---|---:|---:|---:|
| Reports | 402,681 | 396,835 | 396,519 |
| HICAR | 1.367 / 0.906 | — | — |
| Point MLWind | 1.201 / 0.743 | 1.261 / 0.740 | 1.219 / 0.745 |
| Dated 75% GP, 25% REA-L | 1.183 / 0.735 | 1.266 / 0.765 | 1.231 / 0.766 |
| Expanded residual table | 1.076 / 0.570 | 1.162 / 0.605 | 1.115 / 0.586 |
| Scalar predictors | 1.065 / 0.572 | 1.145 / 0.602 | 1.103 / 0.595 |
| Add wind speed aloft | 1.062 / 0.568 | 1.143 / 0.595 | 1.103 / 0.590 |
| Add directional predictors | 1.054 / 0.552 | 1.124 / 0.569 | 1.086 / 0.570 |

Most of the error reduction against point MLWind was already
present with scalar predictors. The additional directional terms
reduced hourly MAE against the model with wind speed aloft by
0.019 m/s in 2019 and 0.016 in 2023. The paired 95% intervals for
trial minus control were [−0.039, −0.004] and [−0.033, −0.003].
Use 5,000 joint draws of 50 km tiles and circular seven-day blocks.
The corresponding intervals for changes in annual-mean error
both included zero. Against MLWind the full correction improved
hourly MAE at 42 and 39 of 48 sites, and annual means at 37 and
38 sites.

### Excluding nearby observations

At ef42fb5 remove all context and calibration stations within
10 km of any test mast. Reconstruct the GP offsets used in training
and refit the same trees. Apply them to the already verified
buffered GP estimates for the transfer years. This leaves 98
possible context and 182 additional calibration stations, with
2,205,429 eligible 2020 responses. The exclusion covers residual
training and GP conditioning. It cannot remove any influence on
the original pretrained MLWind weights. The MLWind comparator
keeps its full reporting network.

| Year | Buffered blend hourly / mean MAE | Buffered correction hourly / mean MAE | Hourly change vs buffered blend, 95% interval | Station mean change vs buffered blend, 95% interval |
|---|---:|---:|---:|---:|
| 2019 | 1.276 / 0.767 | 1.149 / 0.603 | −0.127 [−0.170, −0.084] | −0.164 [−0.235, −0.098] |
| 2023 | 1.240 / 0.765 | 1.102 / 0.573 | −0.138 [−0.173, −0.102] | −0.193 [−0.243, −0.137] |

The correction with nearby reports removed still beat full-network
point MLWind on both measures. For the 31 sites in each year reporting
at least 90% of each month, station mean MAE was 0.534 vs 0.674 m/s
for MLWind in 2019 and 0.615 vs 0.793 in 2023. Keeping REA-L direction
fixed at the 19 vector sites reduced pooled vector error from 1.949
to 1.781 and from 1.910 to 1.742 m/s against the corresponding buffered
blend. This isolates speed skill. It cannot establish a directional
improvement.

### The strong-wind limitation

With the standard reporting network, counting wind speeds above
8 m/s in the 13 valleys gives the following point results.

| Year | Observed | REA-L hits / false alarms | Dated blend | Directional correction |
|---|---:|---:|---:|---:|
| 2019 | 2,410 | 1,234 / 4,050 | 137 / 565 | 90 / 341 |
| 2023 | 1,907 | 702 / 3,569 | 82 / 409 | 46 / 257 |

On the 1,417 strong Mattmark hours in 2019, mean observed speed
was 11.75 m/s. REA-L gave 7.65, the dated GP 2.99 and the new
correction 4.50. REA-L detected 578 with 122 false alarms. The
correction detected none. Selecting the highest 1,417 corrected
values among reporting hours would recover 979. This diagnostic
uses the observed event count in hindsight. It demonstrates partial
skill in ranking hours despite a severe local amplitude error.
In 2023 the correction detected only six of 1,386 events. At
Flüela Hospiz the corresponding counts were 42/441 and 30/214.
The additional predictors improve average speed but leave the
event frequency unreliable. The cause of the local bias remains
unresolved. Do not transfer uncertainty limits from the frozen
model to these new predictions without calibration.

### Transfer from station coordinates to the grid

At 304f6f7 the portable numeric tree tables reproduced every
held-out station prediction in the three years exactly. Job
6035853 at bf5839f sampled the national predictor grids using
the frozen 2020 storm and summer days and the 2023 control.
Use nearest 250 m cells and the parent 1 km weather at each cell.
Compute the rays using the local gridded DEM elevation. The
directional target reduced speed MAE relative to the original dated GP from 2.506 to 2.459 m/s in February, 1.022
to 0.867 in July and 1.704 to 1.420 on 1 January 2023.

A better target can still lead to a worse analysis. Apply
the [same column response](#bounding-the-statistical-correction)
at e57f82b to the two 2020 days with stage traces from 6034400.
Before mass projection, the ordinary 75% update toward the new
target increased February MAE from 2.558 to 2.641 m/s and false
alarms from 145 to 165. The bounded target gave 2.556 m/s with
146 false alarms. It raised valley MAE from 2.714 to 2.771.
July MAE changed from 0.921 to 0.840 with the ordinary update
and 0.844 with the bounded one. Use the bounded update for the
national trial. Retain the existing model for verification.

### Bounded directional correction after projection

Job 6035854 at e57f82b tested 01–02 UTC in the February storm.
Job 6035860 at 0c77fb9 checked all 14 variables of the repeated hour
against the complete day and found exact agreement. HICAR remained
at 0294a983 throughout. The comparison used the same direct wind
inputs and frozen GP as the original analysis. Only the target
changed. Keep the original target within 12 cells of the domain rim
and ramp the correction to full strength by cell 40, where the
original support reaches one. All Swiss cells had full support.

Each pair is the original result followed by the bounded trial.
Speed MAE weights stations equally. Vector and angular errors pool
individual reports at the 19 vector sites. Direction uses observed
hourly speed at least 1 m/s and nonzero observed mean vectors.

| Day | Speed pairs | Speed MAE (m/s) | Vector error (m/s) | Direction MAE (°) | Hits / false alarms |
|---|---:|---:|---:|---:|---|
| 11 February 2020 | 1,145 | 2.527 → 2.528 | 3.048 → 3.051 | 27.45 → 27.44 | 189/129 → 190/129 |
| 15 July 2020 | 1,123 | 0.887 → 0.821 | 1.442 → 1.368 | 37.81 → 37.81 | 0/0 → 0/0 |
| 1 January 2023 | 1,034 | 1.493 → 1.424 | 1.950 → 1.830 | 42.27 → 42.13 | 30/1 → 32/2 |

The paired 95% spatial intervals for change in speed MAE were
[−0.028, +0.031], [−0.099, −0.032] and [−0.110, −0.031] m/s
using 5,000 draws of 50 km tiles conditional on each day. The
trial improved on the original at 26, 35 and 31 sites respectively.
Against a cheap 75% corrected-target and 25% REA-L blend, projection
and the bounded adjustment together changed speed MAE by +0.011,
−0.055 and −0.004 m/s. Only the July interval excluded zero.
Equal-site vector errors fell by 0.268, 0.144 and 0.128 m/s against
that cheap control, with all three spatial intervals below zero.

The overall results obscure remaining problems. February valley
speed MAE rose from 2.660 to 2.716 m/s and vector error from 3.065
to 3.214. Both models detected 10 of 49 events, with false alarms
increasing from 22 to 24. Both missed all five January valley events.
July speed MAE rose from 1.086 to 1.118 m/s at high-TPI sites.

### Spatial continuity and cost

Check all 660,634 Swiss cells at 0c77fb9. Mean absolute differences
between adjacent 250 m speeds increased within 1 km parent cells and
across their boundaries. The excess jump across a parent boundary
is the mean across 329,091 such neighbouring pairs minus the mean
across 987,533 pairs internal to parent cells. Each pair is counted
once along east or north. Values below are m/s, averaged over the
day. The signed change in speed is trial minus original.

| Day | Mean change | Within parent | Across boundary | Excess jump |
|---|---:|---:|---:|---:|
| February | −0.038 | 0.766 → 0.784 | 0.877 → 0.905 | 0.111 → 0.122 |
| July | −0.237 | 0.211 → 0.233 | 0.228 → 0.266 | 0.017 → 0.033 |
| January | −0.189 | 0.368 → 0.392 | 0.397 → 0.440 | 0.029 → 0.048 |

The excess jump increased in **all 72 hours**. This is a spatial
continuity warning. It does not establish the true physical gradient.
The next test isolates interpolation of the new predictors.

The three pp-long jobs on eight CPUs took 786, 782 and 782 s
(6035856–6035858), or 5.22 allocated CPU-hours in total. Each
spent 21–23 s building static rays and 86–92 s evaluating the
correction over 24 hours including compilation. Peak batch RSS
was under 14 GiB. The largest absolute flux residual was
1.54 × 10⁻¹³ kg m⁻² s⁻¹. The jobs included repeat
publication checks and audits in scratch, reused saved wind
inputs and GP maps and omitted uncertainty generation and durable
transfer. These times cannot replace the end-to-end estimate.

### Interpolating wind components for the directional correction

At 4d2d260, replace the replicated winds in the residual trees
with bilinear interpolation at 250 m cell centres. Recompute
speed from U and V for hourly 10 m wind and model level 71.
Use the interpolated instantaneous 10 m vector to select the
500 m exposure. Preserve the archived station GP, including its
replicated weather, as well as the fitted trees, static terrain,
forcing, boundary treatment and numerical solver. Use HICAR
0294a983 throughout. The 48-cell check (6035948) agreed exactly
with every target sampled from the subsequent national replays.

After storm pilot 6035949, daily jobs 6035950–52 took 770, 762
and 766 s on eight pp-long CPUs, or 5.11 allocated CPU-hours in
total using saved inputs. The maximum mass residual was
1.53 × 10⁻¹³ kg m⁻² s⁻¹. Independent readback 6035953 at 874b57b
matched all 14 variables of the repeated storm hour and checked
the original GP and forcing against both trials.

Each entry is the excess speed jump in m/s across 1 km boundaries
relative to other adjacent pairs. The interpolation removed 46%,
29% and 39% of the **additional** excess introduced by the trees.
The excess remained above the original in all 72 hours and below
the replicated trial in all 72. In each daily average the largest
of the four offsets was still the parent boundary.

| Day | Original hybrid | Replicated correction | Interpolated correction |
|---|---:|---:|---:|
| 11 Feb 2020 | 0.1107 | 0.1216 | 0.1165 |
| 15 Jul 2020 | 0.0170 | 0.0334 | 0.0287 |
| 1 Jan 2023 | 0.0290 | 0.0481 | 0.0407 |

At 1858c71 compare equal-site hourly speed MAE in m/s for the
same 3,302 observations. The two 2020 dates are development
cases with the respective quarter excluded from tree fitting.
January 2023 is a transfer case. HICAR is available only in 2020.

| Day | Point MLWind | Point blend | Grid blend | HICAR | Original hybrid | Replicated | Interpolated |
|---|---:|---:|---:|---:|---:|---:|---:|
| February | 2.171 | 2.365 | 2.499 | 4.352 | 2.527 | 2.528 | 2.527 |
| July | 0.980 | 0.942 | 0.980 | 0.896 | 0.887 | 0.821 | 0.819 |
| January | 1.516 | 1.476 | 1.611 | — | 1.493 | 1.424 | 1.421 |

The improvement from interpolation alone was at most 0.0033 m/s.
Only the July 95% spatial interval excluded zero. Against the
original hybrid, changes were −0.001 [−0.028, +0.029], −0.068
[−0.102, −0.034] and −0.072 [−0.114, −0.033] m/s. Pooled vector
errors were 3.049, 1.367 and 1.831 m/s, with direction MAE 27.48°,
37.79° and 42.15°. These three days cannot establish annual skill.

Apply the same expanded statistical percentiles at station cells,
changing only the projected speed used in the envelope. These are
unpacked reconstructions. Overall coverage changed from 86.1%
to 86.3%, 93.4% to 94.9% and 88.0% to 88.8%. The nominal 90%
envelope still missed **34 of 54** valley speeds above 8 m/s,
all on the high side. February valley MAE rose from 2.660 to
2.711 m/s. Hits remained 10 of 49 and false alarms rose to 24.
Mattmark had 24 misses and Kesch had 22 false alarms. A uniform
increase in valley speed would aggravate the latter error. July
high-TPI MAE rose from 1.086 to 1.119 m/s. Keep this variant
experimental.

### Interpolating the GP weather predictors

At 930561d, jobs 6036023 and 6036027 tested 17 × 17 cell
patches around each of the 48 matched cells. Each patch has
four edges at each offset along both axes on each of 17 lines.
Count overlapping patches separately. The three days used the
same dated conditioning reports, statistical model, terrain and
interpolated tree predictors as above. Only the GP prediction
locations received different weather inputs. Check the original
GP within 2e-5 m/s at all 13,872 patch entries per hour and
use its archived values for the control. Corrected controls
matched exactly. At cd5be03 the repeated pilot hour matched
exactly in all three variants.

The vector variant interpolates U and V at 10 m (instantaneous
and hourly), model levels 71 and 80, 700 and 850 hPa. Recompute
speeds and the directional lookup for local exposure. The full
variant also interpolates all remaining gridded NWP predictors,
including Z0, temperature, W and the preceding and following
hour's scalar speeds. Keep static 250 m predictors fixed.

These results are for the **directional target before the
bounded update and pressure projection**. The jump is the
patch mean across minus within 1 km parents. The error is
equal-site speed MAE at the actual matched cells. Units are m/s.
Columns give replicated GP weather, vectors only and full
interpolation in that order.

| Day | Excess jump | Speed MAE |
|---|---|---|
| February | 0.1691 → 0.1253 → 0.0157 | 2.459 → 2.441 → 2.445 |
| July | 0.0490 → 0.0349 → 0.0087 | 0.863 → 0.857 → 0.847 |
| January | 0.0604 → 0.0377 → 0.0076 | 1.420 → 1.412 → 1.424 |

Full interpolation reduced the mean excess by 82–91% in the
patches, with reductions in all 72 hours. With the archived
2020 column responses, the bounded pre-projection MAE fell from
2.556 to 2.547 in February and 0.842 to 0.830 in July.
Storm valley hits fell from 13 to 12 of 49 with 32 false alarms
in both cases. This does not resolve the exposed valley issue.
The small January transfer penalty warrants checking against
the vector variant. The patch sample alone cannot establish
national continuity or final skill.

### National winds with all GP weather interpolated

At b78d894 with HICAR 0294a983 the [national replay](README.md#national-replay-with-interpolated-gp-weather)
combined full weather interpolation at GP prediction cells with
the bounded directional correction and 24-level pressure solve.
The GP fit, dated station reports, forcing and support taper stayed
fixed. The outermost two rows and columns use the nearest parent
centre along the affected axis. Both targets retain the original
values within 12 cells of the domain edge. All 660,634 Swiss cells
have full support. Predictions at the 48 matched cells agreed with
the patch test within 0.000002 m/s across all 72 hours.

After the 01–02 UTC storm pilot (6036039), jobs 6036045–47
ran 11 February 2020, 15 July 2020 and 1 January 2023 respectively.
At 8f18d61 independent readback 6036049 reproduced all 14 pilot
variables and both packed speed limits exactly. All daily files
passed checks on time, source identity, support, station extraction,
vector magnitude and limit containment. Peak mass residual was
1.61 × 10⁻¹³ kg m⁻² s⁻¹.

For each hour subtract the mean absolute speed difference over
987,533 neighbouring pairs within parents from the mean over
329,091 pairs crossing 1 km boundaries. For vectors use the norm
of the component differences. The table gives daily mean signed
excess in m/s, original hybrid → full trial. Reductions compare
the means of the **absolute hourly excesses** to avoid cancellation.

| Day | Speed excess | Reduction | Vector excess | Reduction |
|---|---:|---:|---:|---:|
| February | +0.11066 → −0.00285 | 97.4% | +0.09565 → −0.00144 | 98.2% |
| July | +0.01699 → +0.00412 | 75.7% | +0.01375 → +0.00315 | 77.1% |
| January | +0.02897 → −0.00347 | 88.0% | +0.02380 → −0.00270 | 88.6% |

Both absolute excesses fell in every hour. Within-parent speed
differences increased from 0.766 to 0.805, 0.211 to 0.237 and
0.368 to 0.404 m/s. The fields thus retain fine-scale variation.
July still had its largest jump at the parent boundary in 23 hours.
These diagnostics measure grid alignment, independent of whether
the smaller-scale variation is realistic.

Scores at 8f18d61 use the same withheld sites and baselines as
above. Speed MAE weights sites equally. Vector error and direction
MAE pool eligible reports, with observed speed ≥1 m/s for direction.
All changes below compare the original hybrid to the full trial.
The 95% intervals resample paired spatial blocks within each day.

| Day | Reports | Speed MAE (m/s) | 95% interval for change (m/s) | Vector error (m/s) | Direction MAE | Hits / false alarms above 8 m/s |
|---|---:|---:|---:|---:|---:|---:|
| February | 1,145 | 2.527 → 2.526 | [−0.054, +0.053] | 3.048 → 3.060 | 27.45° → 27.53° | 189 / 129 → 185 / 124 |
| July | 1,123 | 0.887 → 0.810 | [−0.109, −0.043] | 1.442 → 1.361 | 37.81° → 37.79° | 0 / 0 → 0 / 0 |
| January | 1,034 | 1.493 → 1.428 | [−0.120, −0.015] | 1.950 → 1.853 | 42.27° → 42.16° | 30 / 1 → 34 / 5 |

Isolating GP interpolation against the already interpolated tree
inputs gives speed MAE changes of −0.001, −0.009 and +0.007 m/s.
Only July's spatial interval excludes zero. Most of the station
gain was already present before changing the GP. Relative to the
dated grid blend, equal-site vector error fell by 0.271, 0.301
and 0.392 m/s, with all three spatial intervals below zero.
Point MLWind had lower speed error during the storm. The two 2020
dates are development cases and January is one transfer day.

On the storm day, valley speed MAE rose from 2.660 to 2.725 m/s.
Valley hits fell from 10 to 8 of 49 and false alarms rose from 22
to 27. Both versions missed all five January valley events. At
high-TPI sites MAE changed by −0.046, +0.009 and +0.013 m/s.

The nominal 90% speed limits use the expanded calibration and
outward rounding at 0.005 m/s. Packed coverage was 86.3%, 95.3%
and 88.7%, with mean widths of 9.12, 4.35 and 5.24 m/s.
Of 3,302 observations, 2,975 were inside, 192 below and 135 above.
The intervals contained 300 of 374 speeds above 8 m/s and only
**20 of 54 strong valley winds**. All 34 valley misses exceeded
the upper limit. These conditional counts describe tail behaviour.
The overall coverage cannot justify using the limits for warnings.

The three eight-CPU pp-long jobs took 970, 958 and 966 s, or
6.43 allocated CPU-hours in total. GP prediction with uncertainty
took 197–206 s per day and the solve with retry and audit took
611–613 s. These private trials reused prepared inputs and omitted
archive retrieval and durable transfer. They cannot update the
end-to-end streaming estimate. Keep the original verification
series fixed.

### Separating interpolation from the bounded correction

At 8c56058 with HICAR 0294a983, [repeat the national solve](README.md#isolating-the-directional-correction-after-projection)
using the identical saved interpolated GP field and removing
only the bounded correction. Retain the 75% speed increment,
support taper, hourly forcing and pressure projection. The
01–02 UTC storm pilot 6036057 passed, and job 6036059 reproduced
all 14 pilot variables exactly. Jobs 6036059–61 passed restart
and readback with peak mass residual 1.68 × 10⁻¹³ kg m⁻² s⁻¹ or
less. They took 688, 684 and 684 s on eight pp-long CPUs each
(4.57 allocated CPU-hours together). The jobs reused the GP
fields and did not produce new national uncertainty files.

At 1dbd422, compare the same matched reports with and without
the correction. Speed MAE weights stations equally. Intervals
are paired 95% spatial intervals for corrected minus uncorrected
MAE. Vector error and direction MAE pool individual reports.

| Day | Original speed MAE | Interpolated GP only | With correction | Interval for correction | Vector error, GP → corrected | Direction MAE, GP → corrected |
|---|---:|---:|---:|---:|---:|---:|
| 11 Feb 2020 | 2.527 | 2.530 | 2.526 | [−0.031, +0.024] | 3.066 → 3.060 | 27.50° → 27.53° |
| 15 Jul 2020 | 0.887 | 0.881 | 0.810 | [−0.105, −0.037] | 1.438 → 1.361 | 37.81° → 37.79° |
| 1 Jan 2023 | 1.493 | 1.498 | 1.428 | [−0.115, −0.031] | 1.969 → 1.853 | 42.25° → 42.16° |

Units are m/s except for direction. Interpolation alone reduced
mean absolute hourly boundary excess by 96%, 87% and 86% for
speed and 97%, 85% and 88% for vectors relative to the original.
Both diagnostics improved in all 72 hours. The bounded correction
accounts for most of the station gain in July and January. It
lowered speed error at 36 and 30 sites respectively. Both days
also showed lower equal-site vector error at 15 of 19 sites.

The storm exposed two different errors. Interpolation alone
reduced valley hits from 10 to 8 of 49, with both lost hits at
Flüela Hospiz (8.16 → 7.91 and 8.12 → 7.74 m/s). It also raised
false alarms from 22 to 25. The bounded correction left the
eight hits unchanged and added two false alarms at Kesch.
Valley speed MAE rose from 2.660 to 2.684 to 2.725 m/s.
All three variants missed 24 of 24 events at Mattmark. The
reconstructed GP-only limits and the packed corrected limits
both covered just 20 of 54 strong valley winds across all days.
Removing the correction would sacrifice seasonal accuracy with
little benefit for event detection.

### Statistical targets on 47 days in 2019

At f689a2c with HICAR 0294a983, [job 6036067](README.md#testing-the-statistical-targets-on-the-47-selected-2019-days)
repeated the earlier storm patch byte for byte and tested 1 January
2019. Job 6036068 repeated that day exactly and reconstructed the
targets on the [same five periods](#independent-comparison-over-47-days)
as the original verification. The replay took 345 s on four
pp-long CPUs using retained weather. At all 48 cells and 1,128
hours, the replicated GP matched the archived control within
0.00002 m/s. Keep the dated conditioning, 2020 transfer trees,
site coordinates and interpolated tree inputs fixed. No fitting
used the 2019 observations at these sites.

Results at 1dbd422 use 51,383 matched reports. Equal-site hourly
speed MAE in m/s is shown below. Only the original hybrid has been
projected. The corrected targets are the direct tree predictions
before bounding, blending or pressure adjustment. The 17 ground
masts are at 10 m. This subset overlaps both terrain groups.

| Prediction | All 48 | High TPI, 12 | Valleys, 13 | Ground, 17 |
|---|---:|---:|---:|---:|
| Point MLWind | 1.259 | 1.913 | 1.246 | 1.145 |
| Point blend | 1.250 | 1.948 | 1.194 | 1.063 |
| Grid blend | 1.324 | 2.153 | 1.211 | 1.089 |
| Original projected hybrid | 1.264 | 2.075 | 1.160 | 1.014 |
| Interpolated GP | 1.355 | 2.188 | 1.254 | 1.182 |
| Corrected, replicated GP weather | 1.210 | 2.166 | 1.104 | 0.919 |
| Corrected, GP vectors interpolated | 1.206 | 2.157 | 1.100 | 0.917 |
| Corrected, all GP weather interpolated | 1.201 | 2.143 | 1.094 | 0.922 |

At fixed interpolation, the correction reduced error at 39 of
48 sites. The change was −0.153 m/s with a paired 95% spatial
interval of [−0.209, −0.101] using 5,000 resamples of 50 km tiles.
Omitting each period in turn gave −0.163 to −0.147 m/s. Interpolating
all GP weather in the corrected prediction contributed a smaller
−0.0090 [−0.0182, −0.0003] m/s relative to replicated inputs.
Against point MLWind the corrected target improved at 36 sites,
but the spatial interval for the change included zero
(−0.057 [−0.147, +0.054] m/s). The same holds against the
original projected hybrid (−0.063 [−0.124, +0.024] m/s).
These exploratory comparisons reuse previously examined dates.

The fully interpolated, corrected target had a high-site bias of
−1.116 m/s and detected 396 of 1,860 high-site events above 8 m/s.
It detected **4 of 302** valley events with nine false alarms.
On those events the mean observed speed was 10.94 m/s, compared
with 4.12 for the interpolated GP and 4.95 after correction.
Even supplying the true number of events per site and ranking
reporting hours in hindsight gave 155 hits, versus 157 for the
GP and 160 for the grid blend. Mattmark had zero actual hits
out of 133 and 78 by hindsight rank. All four actual valley hits
were at Flüela Hospiz. The high-site loss and valley misses
limit what can be inferred from the overall MAE gain.

### Projected comparison on three days in 2019

After the 9 January pilot (6036130), jobs 6036132, 6036131
and 6036133 ran the [national comparison](README.md#projected-verification-in-2019)
at 4d65534 with HICAR 0294a983. The candidate interpolates
all GP weather predictors and applies the frozen bounded
directional correction before projection. Compare with the
original archived analysis on identical hours. No refitting
used these dates. January 8 and July 7 occur in the 47-day
selection. January 9 is outside it but has already been
examined for the original model. These are retrospective
checks with no additional HICAR overlap.

At a265701 the speed score is mean absolute hourly error in
m/s with equal weight per reporting site. The interval for
candidate minus original uses 5,000 paired draws of 50 km
tiles, conditional on the day's weather. The last column
gives pooled mean vector error at 19 sites in m/s.

| Day | Sites | Point MLWind | Grid blend | Original | Candidate | Change [95%] | Vector, original → candidate |
|---|---:|---:|---:|---:|---:|---|---|
| 8 Jan | 46 | 1.896 | 2.101 | 2.058 | 2.014 | −0.044 [−0.081, −0.005] | 2.508 → 2.464 |
| 9 Jan | 46 | 2.104 | 2.236 | 2.196 | 2.177 | −0.019 [−0.062, +0.016] | 2.744 → 2.690 |
| 7 Jul | 45 | 1.219 | 1.363 | 1.279 | 1.277 | −0.002 [−0.029, +0.029] | 2.086 → 2.065 |

Only 8 January shows a clear reduction in speed error against
the original. Point MLWind has the lowest speed MAE of these
four on each date, with all three paired intervals against the
candidate including zero. At high TPI sites the candidate's
speed MAE changed by +0.023, −0.001 and −0.002 m/s. Changes
in mean absolute direction error were under 0.05° overall
on each date for observed speeds of at least 1 m/s.

Both projections detected 6 of 71 valley station hours above
8 m/s. All six occurred on 8 January, five at Flüela Hospiz
and one at Mattmark. The candidate missed all 33 events on
9 January, including 24 at Mattmark. Valley false alarms fell
from 31 to 30. The candidate's nominal 90% limits covered
2,867 of 3,255 reports (88.1%) against 2,890 for the original.
They covered only 23 of 71 strong valley reports, with all
48 misses above the upper limit. Retain the experimental label.

The three eight-CPU pp-long jobs took 1,025, 979 and 970 s
respectively (6.61 allocated CPU-hours together). They used
prepared inputs and included comparison with the old product,
retry and private publication. These timings cannot replace
the streaming measurements for the original analysis.

Independent readback at bdb7441 (6036134, 91 s on two CPUs)
verified the midnight wind endpoint and shifted predictors for
8–9 January, repeated the pilot's 14 variables and packed bounds
exactly, and checked the national products for all 72 hours.
The largest mass residual was 1.29 × 10⁻¹³ kg m⁻² s⁻¹ or less.
The mean absolute hourly excess in neighbour differences across
1 km parent boundaries relative to within-parent differences
fell by 97.6%, 98.1% and 91.6% for speed and 97.6%, 97.5%
and 91.7% for vectors. Both measures fell in every hour.
This is a marked improvement in spatial continuity. The
observations show much smaller changes in station skill.

### Restarting the directional candidate

The [standalone driver](README.md#directional-checkpoints-and-standalone-windows)
at a265701 with HICAR 0294a983 computes interpolated predictions
and the near-edge transition from prepared predictors. It needs
the replicated GP only within 40 cells of the outer boundary.
It no longer needs to produce a separate control forecast first.
Each sealed checkpoint holds five float32 maps, about 31.4 MB
per hour or 0.75 GB per day of transient data. They comprise
the GP and directional targets plus the statistical centre
and lower and upper percentiles used in the speed envelope.
The identity includes the dated station inputs, weather,
calibration, tree file, exposure grid and source revision.

The first two hours of 1 January 2023 exposed a numerical
sensitivity in the outer transition. At 131318b job 6036138
failed comparison. Evaluating the border in smaller batches
changed GP values by at most 0.000002 m/s in the first
hour, but a tree threshold amplified a difference to 0.01471
m/s. All fully supported cells matched. Matching the native
batch sizes alone (5788fb1, 6036140) reduced the largest target
difference across both hours to 0.000004 m/s. Retaining the
original cell positions in the single-precision encoder and
subsetting afterwards eliminated the remaining differences.

At a265701, job 6036141 stopped deliberately after two hours.
Both targets matched throughout the entire domain and both
grids of packed limits matched on the reference winds.
Job 6036143 recovered those two hours and computed the other
22. Both targets matched exactly in every cell across all 24
hours. Recomputing both limits on the reference winds reproduced
every packed value. The four-CPU jobs took 117 and 526 s with
startup and verification. The daily maps occupied 753 MB.

The 24 hourly station computations took 491.5 s in total
(20.5 s per hour) on prepared predictors, excluding startup
and recovery. In the 22 resumed steps, 194.6 of 447.6 s fell
inside the checkpoint timer. This includes the outer transition,
tree evaluation, validation and storage. Profile these separately
before assuming an asynchronous writer will save that time.
The candidate needs a new concurrent test with the wind solver.
This restart exercise used the existing projected winds.

Separately, 6036142 computed the second interval from the
closed predictors and wind endpoints. With 120 station reports
it reproduced all 14 wind variables and both packed limits of
the earlier 6036047 trial exactly. The eight-CPU job took 144 s
including startup, publication and retry.

The same candidate ran on the first and last hours of the
historical calendar from the prepared predictors. Each job
used eight pp-long CPUs, checked the forcing digests and station
metadata against the original analysis, verified mass closure
and repeated both wind and limit publication in private scratch.

| Ending UTC | Job | Cycle / wind inputs | Reports | Previous hour | Peak mass residual (kg m⁻² s⁻¹) | Elapsed (s) |
|---|---:|---|---:|---|---:|---:|
| 2005-01-01 01 | 6036144 | 6034304 / 6034339 | 20 | Current hour substituted | 8.84 × 10⁻¹⁴ | 131 |
| 2025-01-01 00 | 6036145 | 6035151 / 6035152 | 119 | Available | 5.95 × 10⁻¹⁴ | 128 |

These tests cover interval 1 and interval 175,320. They check
the handling of the archive boundary and the sparse early network.
They do not measure accuracy at the two dates or extend historical
coverage. Retrieval, durable transfer and shared production
concurrency are outside these timings.

### Cost of station inference

At a265701, job 6036151 profiled the first three national
hours of 1 January 2023 on four pp-long CPUs with prepared
predictors. The taper at the outer boundary took 20.04 s
over the three hours. Writing and verifying all three map
checkpoints took just 0.33 s. The one-time terrain angle
calculation alone took 20.02 s. The profile includes cold
imports and compilation. Use the separate [paired
timings](README.md#measuring-station-inference) for speed.

On this grid the network normally evaluates 47,360 cells per
32-line strip. In 29 strips only the first and last 40 cells
of each line contribute to the boundary calculation. The
reference evaluates the network on all positions to preserve
single-precision rounding. Repeated identical feature rows at
00cb96a (6036153 and 6036164) exposed a repeating 12-row
pattern and a distinct final four rows per 5,920 on this
four-thread CPU setup. This behavior can depend on the
numerical library and hardware.

Job 6036152 at 00cb96a repeated the three hours twice on
nid001232 with four allocated pp-long CPUs, HICAR 0294a983
and the same four BLAS threads. The concurrent arm ran first.
It distributes independent interpolations and tree rows across
four workers and skips interpolations of speeds subsequently
derived from vector components. Both arms exactly reproduced
all five fields of 6036143 and both packed limits on the
reference winds. Times in seconds are means for hours 2 and 3.

| Execution | Prep | Main GP and limits | Boundary | Tree inputs | Trees | Store | Whole step |
|---|---:|---:|---:|---:|---:|---:|---:|
| Serial prep and trees | 1.67 | 9.86 | 6.32 | 0.59 | 1.77 | 0.11 | 20.40 |
| Concurrent prep and trees | 0.84 | 9.60 | 6.18 | 0.59 | 0.58 | 0.12 | 17.96 |

The 12% saving for warm steps reverses for this short run
including startup. With preparation of the model and static
terrain, inference took 89.7 s concurrent and 83.8 s serial.
The first tree evaluation including compilation took 11.64 s
concurrent and 2.31 s serial. The job took 224 s including
checks. This ordering cannot separate cold filesystem caches
from the effect of worker count.

At f120351 the optional shorter strips retain 40 cells on each
side plus eight padding positions, skipping 1,392 unused positions
per line. They preserve the observed 12-row pattern and the
covariance order. Each hour compares both encoder outputs for
the first such strip against the original layout before accepting
any shorter-strip results. This check samples one strip. The
independent comparison below covers the full grid. A separate
restart identity prevents reusing the full-strip checkpoints.

Job 6036165 used the same host, four workers and the shorter
strips. Both targets and all three interval inputs matched
6036143 exactly in every cell for all three January hours.
Both packed bounds matched 6036047 on the reference winds.
Mean boundary time for hours 2 and 3 fell from 6.18 to 2.92 s.
The main GP and interval step took 9.82 s and the complete step
14.84 s. Elapsed time fell by 17% versus the concurrent
full strips and 27% versus the serial 20.40 s. These comparisons
cross job boundaries on a shared host. Including initialization,
the three hours of inference took 75.65 s. The entire allocation
took 122 s. Whole-job timings include imports and comparison.

The same settings reproduced the first three hours of 11 February
and 15 July 2020 (6036167 on nid001231 and 6036168 on nid001229,
119 s per job). Both target maps matched exactly in every cell,
as did the limits packed using the 6036045 and 6036046 reference
winds. Warm steps averaged 14.82 and 14.65 s, respectively. The
GP and interval step alone took 9.79 and 9.69 s. All three
dates used previously examined weather and prepared predictors.

Job 6036166 on eight CPUs reran the entire second interval on
1 January 2023 from prepared inputs through pressure projection,
wind and limit publication and retry. All 14 wind variables
and both packed bounds matched 6036047 exactly with 120 reports.
Peak mass residual was 6.71 × 10⁻¹⁴ kg m⁻² s⁻¹. The 141 s job
included cold startup. It did not overlap the producers or
measure archive retrieval or durable transfer.

### Accelerating the station posterior

The [station trials](README.md#national-station-inference-on-one-gpu)
at c3d3f7a and 9f18687 kept the four-thread single-precision
encoder on the host. The CUDA path evaluated covariance between
grid cells and reporting sites, posterior mean increments, the
triangular solve, variance reduction and both 40-node quadratures
in double precision. It used CUDA 12.3 and CuPy 13.6.0 on one
PG506-232 with four Slurm CPUs on normal-shared. Conditioning,
interpolation, residual trees, calibration, noise, quantiles
and checkpoint writing remained on the host. The tests include
device transfers and synchronization.

Jobs 6036415 and 6036416 passed the first January hour on GPU
and threaded CPU. For the three-hour pairs, each mode ran in
a fresh process within a single allocation on nid001065.
Inputs were prepared. Warm times average the second and third
hours of the complete station calculation through checkpoint
publication. The three-hour inference time includes predictor
setup, terrain angles and first-use compilation inside the
inference routine. It excludes interpreter and CUDA setup
before the routine and independent checks afterwards. Later
processes could reuse cached files. Jobs 6036424 and 6036425
started together on the same node. Job 6036426 overlapped both.

| UTC date | Job | First mode | CPU warm (s/h) | CUDA warm (s/h) | CPU inference (s/3 h) | CUDA inference (s/3 h) |
|---|---:|---|---:|---:|---:|---:|
| 1 January 2023 | 6036417 | CUDA | 14.81 | 6.48 | 67.61 | 52.88 |
| 11 February 2020 | 6036424 | CPU | 16.02 | 7.52 | 78.00 | 50.85 |
| 15 July 2020 | 6036425 | CUDA | 16.93 | 7.41 | 76.49 | 60.03 |

All 70,596,000 float32 station map values per method matched
the stored controls across nine hours. These are GP and directional
speeds, centre and two quantiles per cell. Using the archived
projected winds also reproduced both packed limits in every hour.
The controls were the January serial run and the February and
July compact runs above. Equality is for stored values. It does
not establish equality of internal double-precision calculations.

Across six warm hours per method, steps averaged 15.92 s on CPU
and 7.14 s with CUDA, a 2.23× speedup. Total inference across
the three short runs fell from 222.10 to 163.76 s (26%).
The GPU distribution and quadrature timers combined took
0.16–0.19 s per warm hour including transfers. The CPU encoder
on the CUDA path took 3.64–4.36 s, versus 5.43–6.51 s for the
same encoder on the CPU path. This variation and the shared
host limit what we can attribute to the device alone.

On pp-long, job 6036418 ran the CPU control first, then
distributed cross covariance over four threads. Warm covariance
fell from 2.85 to 2.63 s but whole steps rose from 15.40 to
16.08 s. The first arm also paid for cold tree compilation.
Job 6036420 overlapped part of this comparison on nid001225.
All five maps and the packed limits matched. There is no
demonstrated overall benefit from this CPU change.

At a8f4a7f the alternative host encoder gathered feature
columns in parallel and combined the bias and activation in
place. BLAS shapes stayed fixed. Its January first-hour checks
passed on CPU and GPU (6036420 and 6036422). Cold steps took
42.41 and 17.34 s respectively. The GPU job used passive OpenMP
waiting. At 9f18687, 6036426 compared both CUDA variants with
passive waiting on the same January hours. Running the modified
encoder first gave 5.97 vs 7.00 s per warm hour, with encoder
time 2.55 vs 3.46 s. Both matched all five fields and packed
limits. The ordinary CUDA arm also spent 1.25 s on the device
distribution in hour two vs 0.12 s in hour three. Some of the
total difference is unrelated to the encoder. Keep the original
encoder as the three-date reference.

Slurm recorded 808 s with one GPU and 368 s on CPU-only
nodes for the nine jobs, all with four allocated CPUs. This
experiment used 0.224 GPU-hours and 1.31 allocated CPU-hours
including comparisons. These are shared allocations.

These private probes stop before daily assembly. They do not
measure weather retrieval, wind projection, restart or durable
publication. The [coupled experiment](#sharing-one-gpu-between-inference-and-projection)
below tests these operations together.

### Streaming the directional correction through publication

The [CPU pilot](README.md#streaming-the-directional-targets)
uses eight pp-long CPUs per day with HICAR 0294a983 and
27e992e preparation. The 3D wind reader and weather retrieval
run concurrently. The weather process continues with station
inference on four threads using the short strips above. The
solver prefetches the next wind state. It reads both station
targets in order and applies the bounded correction before
pressure projection. NetCDF writing stays on the solver thread.
Daily checks, interval packing and transfer follow file close.

Job 6036194 at 2a1b371 stopped after two hours on 8 January
2019. Both hours matched the reference for all 14 variables
and both packed limits. Only the partial wind file and restart
inputs were available, with no daily publication. The 195 s
allocation is separate from the recovery below. Recovery
reuses the weather and two verified station maps, then repeats
the wind calculations from midnight. The 9 January run started
from scratch. Both use the 4d65534 comparisons above as
references. The 10 January run at 4313d4a derives checkpoint
identity directly from live inputs without prior projected winds.

Timing includes 24 hourly intervals per row. Through close
starts at producer launch and waits for both producers. Job
time includes setup, verification, durable publication to a
private directory and repeat transfer checks. Queueing and
separate readback jobs are excluded. Waits include reading and
checking the station maps. They are already in the elapsed time.

| January 2019 | Job | Host | First map (s) | Other 23 maps (s) | Through close (s) | Job (s) | CPU-h |
|---|---:|---|---:|---:|---:|---:|---:|
| 8, resumed | 6036229 | nid001226 | 0.13 | 5.96 | 721.7 | 831 | 1.85 |
| 9, fresh replay | 6036230 | nid001226 | 123.08 | 5.12 | 792.3 | 884 | 1.96 |
| 10, new | 6036239 | nid001227 | 63.41 | 2.05 | 491.6 | 565 | 1.26 |

On 10 January the 24 station steps totalled 342.2 s, including
234.6 s for GP estimation and intervals. The 24 wind steps
totalled 445.2 s including station waits. Their combined time
exceeds 491.6 s through close because they overlap. The wind
steps include the next input, target adjustment and projection.
These timers stop before field assignment. The first station
wait includes input verification. Even removing the remaining
23 waits and reads entirely would save about 0.4% of time
through close on this run. Faster station inference can still
help at startup or with a faster solver, as the [GPU tests
of the earlier analysis](#coupled-gpu-balance-with-live-station-inference)
illustrate.

Both replays started about three seconds apart on the same shared
host. The new day ran on another host with 117–119 reporting
inputs per hour and no lag fills. Weather, host load, restart
and reference checks differ. This comparison cannot isolate
contention, establish a speedup against a serial version of the
directional model or measure its GPU cost. Keep the original
workflow's budget separate. For a throughput estimate repeat
fresh days with controlled host placement and concurrent jobs.

Both replays matched all 14 wind variables, all 25 wind input
hashes and 24 packed grid pairs per date exactly. Independent
readback at 43a92b6 (6036231, two CPUs, 52 s) verified both
stored days and their shared wind endpoint and shifted weather
predictors without producer scratch. Job 6036246 at 7d5faf6
(four CPUs, 88 s) checked the 9–10 January join, read both
products and rebuilt the controls. On 10 January only the
producer hashes were available for the interval comparison.
Across the three days, wind and limit files together occupied
491.1, 489.0 and 486.6 MB respectively. The maximum mass residual
was 1.29 × 10⁻¹³ kg m⁻² s⁻¹ or less.

### Sharing one GPU between inference and projection

At bdfb2e0 the [directional driver](README.md#coupled-station-and-wind-replay-on-one-gpu)
used the 27e992e preparation and 0294a983 HICAR pins. The
station producer and the wind process shared one GPU per job.
The CPU version used the same driver. Both processed live
REA-L inputs and four-thread station encoders. No historical
day was added. These are replays of two development days.

Job 6036430 stopped after the first two hours of 8 January 2019.
It took 172 s, matched both packed pairs, all five hourly
station fields and all three surface fields exactly, and left
two checkpoints and an unpublished partial file. The recovery
verified the weather and both maps and recomputed the wind
from midnight. Count the stop separately from recovery.

| Day | Mode | Job | Through close (s) | Full job (s) | Allocated CPU-h | Single GPU-h |
|---|---|---:|---:|---:|---:|---:|
| 8 January | GPU recovery | 6036434 | 287.8 | 391 | 0.869 | 0.109 |
| 9 January | Fresh CPU | 6036431 | 528.9 | 623 | 1.384 | 0 |
| 9 January | Fresh GPU | 6036435 | 367.6 | 471 | 1.047 | 0.131 |

All jobs used eight Slurm CPUs. Through close starts at producer
launch. Full job times also include startup, compilation, input
and restart checks, verification against the CPU reference, packing
and durable publication with a repeat transfer check. The GPU
jobs additionally checked every station map against 6036229/30.
Queue time and independent readback are separate. Peak batch RSS
for 9 January was 16.36 GiB on CPU and 14.82 GiB on GPU.

For the only fresh pair the GPU job saved 24.4% of elapsed time
(1.32× throughput). The CPU job ran on nid001225. Both GPU
jobs started simultaneously on nid001065 with a separate device
each. The different hosts and concurrent load limit attribution.
The stop plus recovery cost 563 GPU-seconds in total. Do not
compare recovery alone with a fresh day.

| 9 January | Station steps (s) | Warm station step (s/h) | First station wait and read (s) | Other 23 (s) | Wind steps including waits (s) |
|---|---:|---:|---:|---:|---:|
| CPU | 349.2 | 14.34 | 98.49 | 2.64 | 476.5 |
| GPU | 240.6 | 9.93 | 73.31 | 66.59 | 304.9 |

Station and wind steps overlap. On GPU the wait and read total
was 38% of time through close. The last wind endpoint preceded
the last station map by 100 s. Using the same [timestamp bound](#how-much-more-can-the-wind-solver-save),
only about 16 s could still be saved by accelerating the wind
loop alone at fixed producer rates. The corresponding CPU
figures were 312 and 57 s. For recovery the last wind input
arrived one second after the last station map.

On 9 January, station maps 2–13 took 12.14 s each on average
while the other job was also producing station maps. Its station
checksum was written between maps 13 and 14. Maps 15–24 then
averaged 7.38 s. The same subsets on CPU averaged 14.25 and
14.58 s. The other job was still processing winds and publication
for some of the later hours. This suggests sensitivity to shared
load. The timings cannot isolate the cause or predict scaling
to four simultaneous jobs.

Across the 48 simulated hours on GPU all five station fields,
the 10 m speed, and both packed bounds matched the CPU controls.
Four eastward and nine northward component values differed by
at most 5.97 × 10⁻⁸ m/s. All 48 flux diagnostics changed within
roundoff. Peak GPU residual was 1.64 × 10⁻¹³ kg m⁻² s⁻¹ or less.

Independent durable readback at 878795d used two pp-long CPUs
per job. Job 6036457 (54 s) confirmed the CPU replay. Job
6036458 (65 s) checked the GPU pair against the original
durable CPU files, including the midnight endpoint, weather
halos, fields and packed grids. The first CPU audit 6036440
at cc4fc81 stopped after hashing the packed fields because it
also expected a packed hash in the older receipt. The corrected
reader checks both files and the new receipt against the pinned
daily hash. No producer rerun or data changes were needed.

Linear scaling of 9 January to 7,305 days gives 956 individual
GPU-hours and 7,646 host CPU-hours versus 10,113 CPU-hours on
pp-long. This would occupy 239 GPU node-hours under ideal
four-way packing at the measured speed. Only two simultaneous
jobs were tested and one was a recovery. No billing equivalence
is implied. The 489 MB daily file pair scales to 3.57 TB.
These projections exclude staging space, independent audits
and exceptional retries. Retain the original historical cost
estimate and the CPU path for exact reproduction. A shared
GPU is a viable candidate for further pilots when the measured
roundoff is acceptable. The model still requires independent
annual and strong-wind qualification.

### Where more overlap could help

For 9 January 2019, keep the [schedule test](#blind-comparison-on-9-january-2019)
separate from the [directional comparison](#sharing-one-gpu-between-inference-and-projection).
They use different station models and acceptance checks. Rates below divide
86,400 seconds by one full allocation time. They assume immediate restarts
and exclude queueing.

| Test | Execution | Seconds per simulated day | Simulated days per wall day |
|---|---|---:|---:|
| Schedule | Serial CPU | 1,127 | 77 |
| Schedule | Concurrent CPU | 642 | 135 |
| Schedule | Concurrent with one GPU for remapping | 526 | 164 |
| Directional | Concurrent CPU | 623 | 139 |
| Directional | Concurrent with one GPU for station posterior, remapping and balance | 471 | 183 |

In the directional comparison, time through wind file close fell
by 161.3 s. The other work increased from 94.1 to 103.4 s.
That remainder includes initialization, checks and publication.
It cannot all be hidden by writing concurrently. In separate
[wind trials](#full-day-performance-comparison), even eliminating
all warm step work outside the main analysis would have saved
at most 2.8% on CPU and 1.7% with GPU remapping. A separate
[station profile](#cost-of-station-inference) measured 0.33 s
to store and verify three hours of maps.

At fixed producer rates, removing the final 16 s of wind work
would improve 471 s to about 455 s at best, or 190 simulated
days per wall day. Preserve ordered writes. Target the time to
the first station map and the host work during inference, then
measure independent fresh days together on normal-shared.
Against the 623 s CPU reference the break-even slowdown per GPU
job is 32%. Against the historical 9,408 CPU-hour budget, eight
host CPUs per job leave about 580 s per day, or 23% above 471 s.
The latter calculation charges only host CPU time. Record GPU
time, queue delays and readback costs separately. Neither figure
is a measurement of multi-job capacity.

### Four simultaneous directional replays

All [four fresh replays](README.md#four-simultaneous-directional-replays)
started at 13:58:26 UTC on 31 December 2026 on normal-shared,
node nid001065. Slurm assigned GPU indices 0–3 respectively
and disjoint groups of eight CPUs, IDs 0–31. These jobs used
bdfb2e0, preparation 27e992e and HICAR 0294a983, as in the
earlier pair. They fetched inputs independently. Repeating
each date allows reproducibility checks and may favor caches.

| Job | January 2019 | Through close (s) | Full allocation (s) | First station wait and read (s) | Other 23 total (s) | Warm station step (s/h) |
|---|---|---:|---:|---:|---:|---:|
| 6036506 | 8 | 607.6 | 718 | 63.55 | 5.20 | 18.23 |
| 6036507 | 9 | 607.6 | 716 | 63.96 | 5.62 | 18.61 |
| 6036508 | 8 | 609.6 | 717 | 63.65 | 5.67 | 18.88 |
| 6036509 | 9 | 609.4 | 717 | 63.65 | 5.47 | 18.31 |

At fa4ef01, the common overlap was 716 s, elapsed time 718 s
and total allocation 2,868 GPU-seconds and 22,944 CPU-seconds.
This is **481 simulated days per wall day** averaged over the
batch. Against 6036435 at 471 s this gives 2.62 times the
throughput or 66% of ideal four-way scaling. That earlier run
overlapped a recovery. It was not an isolated hardware baseline.
The two 9 January jobs averaged 716.5 s each, 52% longer than
6036435 and 15% longer than the 623 s CPU job.

The warm station steps in 6036507 and 6036509 averaged 18.46 s
against 9.93 s in 6036435. The encoder alone rose from 5.92 to
11.89 s. Device distribution and moments together rose from 0.39
to 0.79 s. The wind loop also slowed. For hours 2–24 its step
timer minus the nested station wait and read rose from 5.75 to
17.93 s per hour on 9 January. This includes input waits, target
adjustment and writing. These timers overlap across processes.

The last 3D endpoint was available 257–276 s before the last
station map. All four wind loops spent less than six seconds
waiting for and reading maps 2–24 together. At fixed producer
rates, the [timestamp bound](#how-much-more-can-the-wind-solver-save)
leaves 46–49 s for further wind-only savings. At this concurrency
the earlier inference bottleneck no longer explains throughput
by itself. Test CPU placement and resource contention across
both processes before assuming gains from more GPU kernels.

Scaling the measured batch rate to 7,305 days gives **364 elapsed
node-hours** (15.2 days on one four-GPU node without gaps),
**1,455 individual GPU-hours** and **11,639 allocated host CPU-hours**.
The first uses the last finish, the other two sum allocations.
This is a capacity projection and says nothing about billing.
Host CPU time exceeds the staged estimate of 9,408 hours by
24%. Keep the existing budget until different dates and repeated
batches quantify throughput. Include queueing, staging, separate
readback and retries in an operational cost study.

**Verification.** Both independent readbacks on pp-long at
878795d (6036511 and 6036512, 64 s each) verified CPU references,
wind and packed limits, weather halos and the midnight forcing
join. Both pairs reproduced every speed and packed value. For
each pair, 13 vector components differed from CPU by at most
5.97 × 10⁻⁸ m/s. Peak residual was below 1.64 × 10⁻¹³ kg m⁻² s⁻¹.
All five station fields matched the references during production.

At da07b3b job 6036513 (44 s on two pp-long CPUs) checked
the different wind and limit file digests against the receipts.
For both dates all 14 wind variables and all nine variables
in the limits files matched bit for bit between GPU repetitions,
including fill codes. Variable metadata matched. Only the global
stream_library digest of the compiled remapper and the linked
limit signature changed. Whole-file digests remain necessary
for integrity checks within each run. No new validation dates
were added.

### Verification on 10 January 2019

This day is new to the projected comparison. It is adjacent to
the January storm and the point data have been examined in the
annual controls. There is no new HICAR comparison. Keep this
pilot separate from the 47 days and the historical archive.
The station check reconstructed both interpolated targets
within 9.54 × 10⁻⁷ m/s at all 48 withheld cells on both days.
At 46e1f90 the 9 January observations, winds, targets and limits
matched the archived samples exactly. The replicated GP agreed
within 9.54 × 10⁻⁷ m/s.

On 10 January, 45 sites supplied 1,036 quality-controlled
reports. The table gives equal-site speed MAE and pooled mean
vector error at 19 stations, both in m/s. Hits and false alarms
count station-hours above 8 m/s. The grid blends retain REA-L
direction and use 25% REA-L speed with 75% replicated GP or
75% interpolated and corrected target. Point controls use
station predictors. The point blend uses the same 75% weight
on MLWind. Point predictions supply speed only.

| Method | Speed MAE | High TPI (10 sites) | Valley (12 sites) | Vector error | Hits of 76 | False alarms |
|---|---:|---:|---:|---:|---:|---:|
| REA-L | 1.758 | 2.902 | 1.275 | 2.237 | 28 | 53 |
| Grid blend | 1.404 | 2.751 | 1.182 | 2.438 | 0 | 0 |
| Corrected grid blend | 1.327 | 2.709 | 1.059 | 2.233 | 6 | 5 |
| Point MLWind | 1.356 | 2.335 | 1.484 | — | 0 | 0 |
| Point blend | 1.331 | 2.303 | 1.291 | — | 0 | 0 |
| Projected candidate | 1.369 | 2.682 | 1.255 | 2.218 | 0 | 11 |

The candidate reduced speed MAE against REA-L by 0.389 m/s.
Against the grid blend and point MLWind the changes were
−0.036 [−0.172, +0.073] and +0.013 [−0.172, +0.198] m/s.
Vector error declined at 15 of 19 sites against the grid blend
with a mean change of −0.220 [−0.410, −0.016] m/s. Direction
MAE was 42.34° versus 44.67° on 328 reports at observed speeds
of at least 1 m/s. The 95% intervals use 5,000 paired draws of
50 km tiles and reflect site sampling on this day alone.

All 76 strong observations came from six sites. Their mean
was 10.19 m/s against 5.31 m/s for the candidate. Its maximum
at these times and sites was 7.35 m/s. Of 26 strong valley
reports, ROE supplied 17, COM eight and VSMAD one. The corrected
grid blend detected six and REA-L detected 22. The candidate's
nominal 90% limits covered 935 of 1,036 observations (90.3%),
including 22 of 26 strong valley reports but only 20 of 50
strong high-site reports. All 34 strong misses lay above the
upper bound. Diagnose where the signal is lost between the
raw input, statistical correction and final projection before
expanding the pilot. A single day cannot establish annual skill.

### Eight additional days in 2019

[These pilots](README.md#eight-seasonal-cpu-pilots) test the
directional model on days outside the original 47-day sample.
At 28f8372, NumPy default_rng(2019) selected two dates without
replacement in each of February, May, August and November.
These four months had no dates in the earlier selection. The
dates were fixed before the new national runs. Point predictions
for this year had already been examined. The statistical update
was fitted on 2020 and excludes the 48 verification sites from
both calibration and contemporaneous inputs. This does not
establish independence of all underlying predictors.

All producers used eight shared pp-long CPUs per date and
HICAR pin 0294a983. They retained the 27e992e preparation,
f65469e calibration and bf5839f trees. The four-CPU reader
at 5c30018 checked the products, the 25 input endpoints,
the station fields and the local reconstruction of the wind
before projection. Its January control 6036520 reproduced
the two previous 10 January extracts byte for byte. Attempt
6036519 stopped before extraction with a missing path variable.

At 42f92e0 the timings below include startup, live input
retrieval, computation, output checks and repeat private
publication. The readback jobs are separate. Warm timers are
means over hours 2–24. The wind timer subtracts the nested
station wait and read. It still includes other input waits.
The two processes overlap.

| CPU placement | One shared host | Four shared hosts |
|---|---:|---:|
| Date in Feb, May, Aug, Nov respectively | 5, 16, 10, 30 | 9, 14, 31, 6 |
| Producer jobs in month order | 6036515–18 | 6036525–28 |
| Readbacks in month order | 6036521–24 | 6036529–32 |
| Allocation per day (s) | 1,303 | 561–566 |
| Time for four simultaneous days (s) | 1,303 | 566 |
| Allocated CPU-hours for four days | 11.58 | 5.01 |
| Warm station step (s/h) | 28.6–29.3 | 14.3–14.5 |
| Warm wind step less station wait (s/h) | 41.7–41.9 | 15.5–15.6 |
| First station wait and read (s) | 92.4–93.7 | 53.4–56.7 |
| Remaining 23 waits and reads combined (s) | 6.9–8.3 | 1.8–2.2 |

All first-group jobs ran on nid001225. The second group ran
on nid001226, 1227, 1229 and 1230. The last wind endpoint
preceded the last station map by 519–551 s and 248–255 s
respectively. Warm station checkpoint writes averaged under
0.42 s each. Both station inference and wind work slowed on
the common host. The four-host batch delivered 611 simulated
days per wall day against 265 on one host, with the same
32 allocated CPUs. The batches differ in dates, concurrent
load, starting time and resources available on each host.
They do not isolate the cause of the slowdown or provide a
matched comparison to the four-GPU batch. Straight-line
scaling gives 9,152 versus 21,152 allocated CPU-hours for
7,305 days. Keep the staged estimate separate.

Together the eight independent readbacks used 1.027 CPU-hours.
The paired daily files totalled 3,894,890,568 bytes. That scales
to 3.56 TB at this compression rate. The peak flux residual was
below 9.50 × 10⁻¹⁴ kg m⁻² s⁻¹. Station reconstructions agreed
with the gridded statistical fields to within 1.91 × 10⁻⁶ m/s.

At c2ac122 the speed comparison used 8,762 reports at 48 sites
and the vector comparison used 3,644 at 19. Weight sites equally.
Changes are projected minus control with paired 95% intervals
from 5,000 resamples of 50 km tiles conditional on these dates.
The projected model scored 1.102 m/s speed MAE and 1.619 m/s
mean vector error. Both grid blends use 25% REA-L speed and
keep its direction. The corrected blend substitutes the new
cell estimate for the original GP in the remaining 75%.

| Metric and control | Control error (m/s) | Sites improved | Change (m/s) | Spatial interval |
|---|---:|---:|---:|---:|
| Speed, grid blend | 1.217 | 37/48 | −0.114 | −0.154 to −0.078 |
| Speed, corrected grid blend | 1.120 | 24/48 | −0.018 | −0.052 to +0.016 |
| Speed, point MLWind | 1.182 | 33/48 | −0.080 | −0.167 to +0.009 |
| Speed, point blend | 1.135 | 29/48 | −0.033 | −0.108 to +0.054 |
| Speed, directional point model | 1.037 | 18/48 | +0.066 | +0.008 to +0.136 |
| Speed, adjusted before projection | 1.108 | 28/48 | −0.006 | −0.023 to +0.011 |
| Vector, grid blend | 1.872 | 17/19 | −0.252 | −0.363 to −0.155 |
| Vector, corrected grid blend | 1.710 | 15/19 | −0.091 | −0.189 to −0.012 |
| Vector, adjusted before projection | 1.638 | 16/19 | −0.019 | −0.049 to +0.005 |

Against either grid blend the angular MAE fell from 37.30° to
36.19° at observed speeds ≥1 m/s and 23.65° to 21.89° at
≥2.5 m/s. Both spatial intervals for the difference include
zero. The vector benefit over the corrected grid blend cannot
be attributed solely to the final pressure projection.

For the 347 station-hours above 8 m/s, hits fell from 211 in
the background to 112 after statistical adjustment and 105
after projection. False alarms fell from 321 to 39 to 33.
The projection removed eight hits and added one. Two dates,
9 February and 14 May, accounted for 97 of the final 105 hits.
The 13 valley sites had no hits in 24 observed events after
adjustment or projection. Their speed MAE was 0.925 m/s versus
1.085 for MLWind. The 12 high-TPI sites had 79 hits in 266
events and MAE 1.890 versus 1.792 for MLWind. Nominal 90%
limits covered 91.9% overall and 212/347 (61.1%) above 8 m/s.
These days add no HICAR comparison or annual result.

### How much can a sample say about a period mean?

At bb61413, `season_sampling` drew 5,000 samples of whole days
without replacement for each design. Retain 31 sites with at
least 90% reporting every month of 2019. For each site, estimate
the target's signed mean error by starting with the known
period error of the dated point blend (75% GP and 25% REA-L).
Add the sampled target-minus-blend error totals expanded by
the ratio of available days to sampled days per stratum, divided
by the site's full valid report count. Preserve the same
observation gaps. Compare with the expanded sample alone.

| Known target | Strata | Days sampled | Error of estimated site biases, sample only → with blend (m/s) |
|---|---|---:|---:|
| Directional point model, 2019 | 12 months | 12 | 0.154 → 0.041 |
| Same | 12 months | 24 | 0.108 → 0.029 |
| Same | 12 months | 48 | 0.074 → 0.020 |
| Original projected hybrid, 47 days | 5 contiguous periods | 5 | 0.221 → 0.060 |
| Same | 5 contiguous periods | 10 | 0.147 → 0.040 |
| Same | 5 contiguous periods | 20 | 0.088 → 0.024 |

The errors above are mean absolute deviations from known site
biases across draws and sites. They measure sampling error,
not the accuracy of the winds. Applying an absolute value
to each estimated bias can still inflate the score. The eight
new dates give zero representation to eight months, so these
backtests do not justify an annual estimate for the projected
directional model.

### Two days per month in 2019

At 019a298, continue the same random draw for the remaining
eight months, in the order January, April, July, October, March,
June, September, December. Preserve the original eight dates.
This gives 24 distinct days. The dates were selected before
running the additional directional fields. Some have already
been studied with the earlier solver and all have station
controls. The sample is independent of the 2020 statistical
fit but has been used in model development. Keep this distinction
when interpreting spatial or temporal transfer.

Use the same 31 stations with at least 90% valid observations
in every start month. For each site, start with the exact mean
error of the dated point blend over valid reports. For each
sampled day sum the paired difference between projected and
blend errors over those reports. Multiply each month's two-day
sum by the number of days in that month divided by two. Sum
over months, divide by the site's full valid count and add to
the known blend error. Apply the same calculation to hourly
absolute errors. Use the common dates across stations to
estimate the standard error of group averages, preserving
spatial dependence. For a month with N days and contributions
a and b already divided by the valid count, its estimated
variance contribution is N(N−2)(a−b)²/4. This accounts for
sampling days without replacement. It excludes station selection,
input uncertainty and the choice of model.

At fc9d47e the [sampling check](README.md#monthly-verification-sample)
applied these exact calendar dates to known station series.
Each year has 31 eligible sites. The membership may differ.
In 2020 omit the unavailable 29 February. In both 2020 and
2023 exclude the last two unavailable hours. The first error
column compares estimated and known signed site biases. The
last two compare model and observed means. All units are m/s.

| Year | Known target | Mean absolute sampling error | Largest site error | Known MAE of means | Estimated MAE of means |
|---|---|---:|---:|---:|---:|
| 2019 | Directional point | 0.024 | 0.147 | 0.547 | 0.544 |
| 2019 | MLWind | 0.054 | 0.262 | 0.674 | 0.679 |
| 2020 | Directional point | 0.020 | 0.058 | 0.429 | 0.425 |
| 2020 | MLWind | 0.039 | 0.122 | 0.581 | 0.570 |
| 2020 | HICAR | 0.089 | 0.354 | 0.912 | 0.926 |
| 2023 | Directional point | 0.026 | 0.092 | 0.613 | 0.612 |
| 2023 | MLWind | 0.042 | 0.298 | 0.793 | 0.779 |

The aggregate score can be close even when individual biases
have substantial sampling error. Taking absolute values can
also inflate the aggregate. As a second check, subtract the
estimated sampling variance from each squared bias before
averaging. Preserve negative estimates if they occur. The
time series above have different relationships with the dated
blend. Their sampling errors cannot be assigned to the
national projected fields without checking those fields.

#### First sixteen verified days

Jobs 6036602–05 and 6036610–13 at 019a298 added January,
April, July and October. Readers 6036606–09 and 6036614–17
at 4cd6bff verified all eight products and reconstructions.
Each new day used eight CPUs for 571–648 s and four for
104–163 s of readback. These figures exclude queue time.
The final two batches add March, June, September and December.

At d281ff4 combine these dates with the first eight in the
other four months. Use `season_score` mode `eight_months` and
`monthly_estimates` with `--eight-months`. The sample SHA-256
is `8f2c8371641f3f54b1406dbee54a95a5ee2f43ff80d7667c9d45c3acf5f41b10`.
On 17,401 reports at 48 sites, hourly MAE was 1.071 m/s
vs 1.198 for the grid blend, 1.158 for MLWind, 1.119 for the
point blend and 1.010 for the directional point fit. The 95%
spatial interval for the difference vs the grid blend was
[−0.162, −0.094] m/s. All three point comparisons included zero.
At 19 sites vector error fell from 1.837 to 1.581 m/s vs
the grid blend. The difference in direction MAE at observed
speeds of at least 1 m/s was −0.81° [−2.93°, +1.10°].
These intervals condition on the selected days.

The projected speeds detected 163 of 583 strong reports
with 61 false alarms. Only one of 47 strong valley reports
was detected. The provisional limits contained 92.1% of
all reports and 60.9% of strong reports. On the two dates also
in the original 47 days, 4 January and 6 October, the directional
revision reduced speed MAE from 1.364 to 1.286 m/s and equal-site
vector error from 1.874 to 1.773 m/s. Strong hits fell from
25 to 23 of 114 and false alarms rose from 18 to 20.
Use `monthly_overlap "$H" first` at a65c59a for this matched test.

Across the eight represented months only, at 31 sites with
179,671 valid hours the estimated MAE of projected site means
was 0.675 m/s vs 0.674 for MLWind and 0.540 for the directional
point fit using the complete series for those months. Estimated
group bias was −0.180 m/s with day-sampling SE 0.019.
The median site SE was 0.039 and maximum 0.253 m/s. Estimated
biases at Corvatsch and Chasseral were −2.955 and −2.550 m/s
with SEs 0.077 and 0.099. Applying the estimator to the known
directional point series gave 0.032 m/s mean absolute sampling
error. These are partial-period results.

#### Verified 24-day sample and 2019 estimates

The remaining pp-long producers 6036618–21 and 6036626–29 at
019a298 used eight CPUs for 567–655 s per day. Independent readers
6036622–25 and 6036630–33 at 4cd6bff used four CPUs for 108–138 s.
The dates were 12 and 17 March, 21 and 28 June, 28 and 30 September,
3 and 26 December. All eight readbacks passed. At 401498b verify
source revisions, dates, station digests, hourly counts and both
extraction hashes for each additional day. The full sample digest
is `6b6e32eadb0fbfa8a235de947067181d9e8af2dcf1fba68150bf649affef12b9`.
Use the same solver and HICAR pin 0294a983 throughout.

**Direct verification.** Over 24 days the 48 sites provided 26,246
speed reports. Each site has equal weight in MAE. Count strong
winds strictly above 8 m/s across all matched reports. There
were 1,017 such observations including 80 at valley sites.

| Method | Speed MAE (m/s) | Strong hits | False alarms | Valley hits |
|---|---:|---:|---:|---:|
| Projected directional | 1.130 | 308 | 93 | 1 |
| Gridded blend | 1.259 | 214 | 71 | 3 |
| Point MLWind | 1.210 | 194 | 76 | 1 |
| Directional point | 1.071 | 296 | 85 | 1 |

Projected minus gridded blend MAE was −0.130 [−0.164, −0.098] m/s.
Against MLWind it was −0.081 [−0.163, +0.006]. The directional
point model led the projected field by 0.059 [0.004, 0.126].
These 95% spatial ranges condition on the selected dates.
At the 12 high sites speed MAE was 1.910 vs 1.811 for MLWind.
The projected field detected 256 of 824 strong high-site reports.

At all 19 vector sites the projected model reduced vector error
relative to the gridded blend. The equal-site mean on 10,939 pairs
fell from 1.926 to 1.666 m/s. Direction MAE at observed speed
≥1 m/s fell from 39.03° to 38.33°, a change of −0.70°
[−2.59°, +0.95°]. On the five dates shared with the original
47-day trial, the directional revision reduced speed MAE from
1.286 to 1.212 and vector error from 1.817 to 1.730 m/s.
It gained two hits for one more false alarm in 220 events.

The provisional 90% interval covered 91.5% overall, 62.0% on strong
reports and only 18/80 in strong valley winds. All 386 misses on
strong winds exceeded the upper bound. The additional eight days
contained 33 strong valley observations with no projected hits.

**Estimated annual errors.** The 31 sites with ≥90% coverage each
month provide 269,826 valid station-hours over 2019. Full series
are available for the point controls. The other rows use the
stratified estimator above with the dated point blend. The last
column is MAE of estimated station means. Standard errors on hourly
MAE quantify day selection only. All units are m/s.

| Prediction | Hourly MAE | MAE of means |
|---|---:|---:|
| Dated point blend | 1.181 | 0.710 |
| Point MLWind | 1.181 | 0.674 |
| Directional point | 1.056 | 0.547 |
| Gridded blend | 1.256 ± 0.013 | 0.827 |
| Corrected gridded blend | 1.165 ± 0.016 | 0.747 |
| Projected directional | 1.127 ± 0.015 | 0.682 |
| Projected with fixed mast factor | 1.082 ± 0.011 | 0.570 |
| Projected with hourly mast factor | 1.058 ± 0.011 | 0.519 |

The projected cell had lower estimated absolute mean bias than
MLWind at 16 of 31 sites. Bias exceeded 1 m/s in magnitude at
seven. Estimated signed errors at Corvatsch, Chasseral and Pilatus
were −3.068, −2.456 and −2.168 m/s with day-sampling standard
errors of 0.065, 0.082 and 0.045. The mean signed bias across
31 sites was −0.173 ± 0.014. Reconstructing the known directional
point biases from the same days gave 0.024 m/s mean absolute
sampling error.

At 4700267 use each of the dated blend, directional point and MLWind
as a full-year control. The projected estimate ranges from 1.125
to 1.133 for hourly MAE and 0.682 to 0.687 for MAE of means.
For each control enumerate all 4,096 subsets taking one of the two
dates per month, using the same dates for every site. All subsets
gave lower hourly MAE than the complete MLWind series. With the
dated blend, the central 95% of subset scores for MAE of means
span 0.662–0.704. Only 934 of 4,096 gave lower error than MLWind.
These overlapping subsets test sensitivity to the available days.
Their range is not a confidence interval for the 24-day estimate.

**Surface controls and station sampling.** Estimated annual mean
vector error at 12 standard masts was 1.527 m/s vs 1.529 for
the corrected gridded blend with within-hour cancellation. The
paired difference was −0.002 ± 0.006 m/s. At all 19 vector sites
it was −0.058 ± 0.010 m/s. A full-year directional point series
with cancellation gave 1.505 m/s at the 12 standard masts.

The [hourly mast reading](#reading-projected-wind-at-an-instrument)
on the 24 dates reduced speed MAE from 1.130 to 1.089 m/s and
vector error from 1.666 to 1.616 m/s. It raised strong detections
from 308 to 409 and false alarms from 93 to 236. Strong valley
hits rose from one to two and false alarms from six to 15. The
scaled intervals covered 80.2% of strong reports and 24/80 in
strong valley winds. Keep the mast reading diagnostic. The
national field is unchanged, and a full 2019 projected series
remains unverified.

#### Matched annual changes in 2019 and 2023

At d0f5e33 compare identical UTC month, day and hour at each held-out
station. Exclude the last two hours in both years for the 2023 training
margin. Of 376,654 paired reports at 48 stations, 199,838 remain at
23 sites with at least 90% paired coverage in every month. Give each
site equal weight. This is a retrospective check of **point predictions**
on all eligible hours. No national projection enters these scores.

| Point method | Hourly MAE 2019 / 2023 | MAE of station means 2019 / 2023 | MAE of change |
|---|---:|---:|---:|
| REA-L | 1.348 / 1.315 | 0.637 / 0.661 | 0.082 |
| MLWind | 1.207 / 1.176 | 0.691 / 0.708 | 0.109 |
| 75% MLWind + 25% REA-L | 1.133 / 1.112 | 0.658 / 0.676 | 0.096 |
| 75% dated GP + 25% REA-L | 1.170 / 1.141 | 0.671 / 0.681 | 0.095 |
| Directional point | 1.063 / 1.023 | 0.538 / 0.537 | 0.107 |

All columns are in m/s. The last measures absolute error in each
station's 2023 minus 2019 mean, averaged across stations. Assuming
zero change gives 0.165 m/s. Site biases can cancel across years.
The directional model has the smallest errors in the two individual
means but underestimates speed by 0.278 and 0.232 m/s on average.
REA-L has larger errors in the means and the smallest error in their
change. Two years cannot establish long-term trend skill.

**Can two days per month resolve that ranking?** Treat the directional
point series as a target with known full-year scores. Estimate signed
mean errors by expanding its daily differences from a complete reference
within each month. Use each station's exact matched-hour count. Difference
the estimates across years before taking absolute values. The selected
dates give 0.103 m/s using the dated blend and 0.139 using MLWind.
The corresponding mean absolute errors in reconstructing station changes
are 0.033 and 0.086 m/s.

For each sample size draw 5,000 sets without replacement within months
(seed 2023), sharing dates across years and sites. Use the dated blend
as reference. Compare sampled directional scores to complete controls.

| Days per year | Central 95% of sampled MAE (m/s) | Lower MAE than MLWind | Lower MAE than 75% MLWind + 25% REA-L |
|---:|---:|---:|---:|
| 24 | 0.093–0.138 | 36.7% | 4.9% |
| 48 | 0.096–0.125 | 46.0% | 3.0% |
| 96 | 0.098–0.118 | 58.1% | 0.7% |
| 192 | 0.102–0.113 | 74.8% | 0% |

The known advantage over MLWind is only 0.0021 m/s. Even the largest
sample often reverses it. Sampling noise also inflates the average
absolute error to 0.1134 at 24 days. These frequencies describe
calendar sampling in this point experiment. Use the matched national
sample for hourly and terrain diagnostics. Reserve close rankings of
annual changes for substantially more complete projected records.

#### First day of the matched 2023 sample

Keep the 2019 model and dates fixed. At 0694cd5, the 24 dates
contain 25,796 usable speed observations in 2023, including 120
strong valley reports. The two years share 24,634 reporting hours
by site and calendar time across 48 sites. These are observation
counts for the planned sample.

On 4 January 2023 producer 6036803 at 1bbd54a used eight pp-long
CPUs for 638 s. Reader 6036804 at 89f8d61 used four for 102 s,
giving 1.53 allocated CPU-hours together. HICAR pin 0294a983.
The reader verified both files (488,494,220 bytes together),
all 24 pairs of uncertainty limits, the station forecasts and
the reconstruction before projection. Peak mass residual was
7.56 × 10⁻¹⁴ kg m⁻² s⁻¹. At 1b05b11 the score sample SHA-256 is
`48f85b1bcb1cfec9c4d714d2e59f6cde7e4a9d3b72ddcddcac191380b8feb4f7`.

Across 1,124 reports at 48 sites, projected hourly MAE was
1.122 m/s vs 1.291 gridded blend, 1.176 MLWind, 1.150 for
75% MLWind plus 25% station REA-L and 1.008 directional point.
Only the comparison with the gridded blend clearly favoured
projection among these controls. At 12 high sites it scored
2.436 vs 1.993 for MLWind. At 19 vector sites the mean vector
error fell from 1.951 for the grid blend to 1.595 m/s. Direction
MAE for speeds ≥1 m/s was 44.45° vs 44.12° for the grid blend.

All 63 reports above 8 m/s occurred at high sites. The background
detected 47 with 26 false alarms. After the station update, 18
hits and no false alarms remained. Projection lost two further
hits. Provisional limits covered 1,029 of 1,124 reports and
45 of 63 strong winds. This day tests the processing chain and
high-site behaviour. It contains no strong valley winds.

#### Four matched dates across seasons

At eaebb28 combine 4 January with 19 April, 22 July and
27 October 2023. Producer 1bbd54a jobs 6036815–17 each took
570 s on eight shared CPUs. Independent reader 89f8d61 jobs
6036818–20 passed in 113, 120 and 120 s on four CPUs. Retain
HICAR pin 0294a983. The combined sample SHA-256 is
`c0e1f5445c2f9705b65ef789cfed378a21ea9f1f148ec92b01c0cf6dea97e6cf`.
The four producers and readers consumed 5.72 allocated CPU-hours
in total. There were no GPUs.

On 4,278 reports at 48 stations, speed MAE was 1.087 m/s
vs 1.217 for the gridded blend, 1.121 MLWind, 1.119 for 75%
MLWind plus 25% station REA-L and 1.034 directional point.
Only the grid blend had clearly higher error under 50 km spatial
resampling. High-site MAE was 1.859 vs 1.589 for MLWind.
Mean vector error on 1,824 reports at 19 sites fell from 1.927
for the gridded blend to 1.649 m/s. Direction MAE above or at
1 m/s changed by −1.0° [−3.2°, +1.0°].

The remapped wind had 105 hits above 8 m/s and 134 false
alarms. After the station update these counts fell to 48 and
four. Projection gave 44 hits and five false alarms. All 19
strong valley reports came from Mattmark dam. The background
detected three and the station update removed all three. The
limits covered 92.2% overall, 103 of 155 strong reports and
three of the 19 at Mattmark. No other valley contributed strong
reports to test on these dates.

**Paired comparison.** Match exactly 4,082 speed reports by
calendar hour and station across both years, leaving 47 sites.
Projected speed MAE was 1.058 vs 1.130 m/s for MLWind in 2019
and 1.096 vs 1.121 in 2023. The ranking reversed under squared
error in both years. Spatial ranges for those MSE contrasts
include zero.

All 19 vector stations reported in every hour of both samples.
The four sites identified in the [2019 analysis](#error-by-timescale-and-mast-exposure)
again had the largest average gain as a group. The table gives
projected minus corrected surface vector error in m/s after
accounting for within-hour cancellation. Negative favours projection.

| Sites | 2019 | 2023 |
|---|---:|---:|
| All 19 | −0.032 | −0.104 |
| BUF, COV, PIL and ROE | −0.276 | −0.342 |
| Other 15 | +0.033 | −0.041 |
| 12 standard masts | +0.028 | −0.046 |

Relative to the wind after station adjustment, projection alone
lowered mean vector error at the 12 masts by 0.013 and 0.011 m/s.
The advantage over the inexpensive corrected surface model is
sensitive to the dates at standard masts. These four days cannot
establish annual rankings.

#### National CPU cost including readback

At a51bb9f [join each successful Slurm allocation](README.md#accounting-for-national-pilots)
to the two file hashes, two extract hashes, measured byte counts
and mass residual from its independent reader. All producers used
eight pp-long CPUs per day. Readers used four and reconstructed the
winds before projection. These include development diagnostics.
No job in this comparison used a GPU.

| Daily sample | Days | Producer seconds/day | Reader seconds/day | Production CPU-hours | Readback CPU-hours |
|---|---:|---:|---:|---:|---:|
| 2019, all | 24 | 703.0 | 129.2 | 37.49 | 3.44 |
| 2019, one producer per host | 20 | 583.0 | 129.9 | 25.91 | 2.89 |
| 2019, four simultaneous producers on one host | 4 | 1,303.0 | 125.8 | 11.58 | 0.56 |
| 2023, one producer per host | 24 | 568.5 | 143.9 | 30.32 | 3.84 |

One producer per host refers to overlapping jobs in the sample.
Other loads are unknown. At the 20-day rate the 7,305 days would
use **9,463 allocated CPU-hours for production and 1,054 for
readback**. The mixed 24-day rate gives 11,411 plus 1,048.
At the one-host four-producer rate the producer alone would use
21,152 CPU-hours. These are separate placement scenarios. Dates
and load vary together. The totals omit the failed reader 6036519,
queueing, retries, static preparation and any extra archive management.

The 24 wind and limit pairs in 2019 used 9,961,025,635 and 1,731,199,005
bytes respectively. Scaling the daily means gives 3.032 TB for
the hourly surface winds and 0.527 TB for limits, **3.56 TB total**
before staging or replication. The 24-level diagnostic state is
transient. At 631e906 the 24 matched 2023 pairs scale to
3.031 TB for winds and 0.524 TB for limits. Production and
readback scale to 9,229 and 1,168 allocated CPU-hours. The
maximum mass residual was below 1.44 × 10⁻¹³ kg m⁻² s⁻¹
over both sets. This audit supports the storage budget and makes
placement a material assumption in CPU estimates.

#### Eight matched dates across four months

At 1760076 add 15 January, 15 April, 17 July and 6 October to
the first four dates. Producer 1bbd54a and reader 89f8d61 with
HICAR 0294a983 alternated jobs 6036828–35. All four readbacks
passed. Together these additional days took 5.73 allocated CPU-hours.
The combined sample SHA-256 is
`035ba57312f9e3febf2cba70f8b128541b8ec2b096e52a644b611fa85d442fce`.

At 48 sites (8,604 reports), equal-site speed MAE was 1.119 m/s
versus 1.251 for the grid blend and 1.158 for MLWind. The paired
spatial 95% ranges for those differences were [−0.174, −0.089]
and [−0.125, +0.040] m/s. At 12 high sites the hybrid trailed
MLWind (1.887 versus 1.649). It detected 103/335 strong winds with
16 false alarms. The 42 strong valley reports came from Mattmark
(34) and Flüela Hospiz (8). Station adjustment removed six hits
and 31 false alarms there. Neither the final wind nor MLWind
detected any of the 42. The 90% limits covered 92.7% overall,
65.4% of strong winds and 5/42 strong valley reports.

On 8,100 common station-hours per year, the hybrid reduced speed
MSE versus the grid blend by 0.285 in 2019 and 0.342 m²/s² in 2023.
The station mean term contributed 0.204 and 0.320 respectively.
Within-day gains were small and spatially uncertain. Against the
corrected surface vector with cancellation the four previously
identified sites gained 0.234 and 0.405 m/s. At the 12 standard
masts the hybrid lost 0.008 and gained 0.018 m/s respectively.

At 5a22228 the monthly estimator reproduced all 2019 annual score,
station and sensitivity CSVs byte for byte. For January, April, July
and October 2023 alone, the 31 sites passing every monthly coverage
cut had 90,886 valid reports. Estimated hourly speed MAE was
1.113 ± 0.012 m/s (day sampling SE) versus 1.223 for MLWind.
Estimated MAE of four-month means was 0.691 versus 0.787 m/s, with
a hybrid mean bias of −0.302 m/s. These estimates cover only those
four months. Annual inference requires the full 24-day sample.

#### Sixteen matched dates across eight months

At 150c7ee the February, May, August and November pairs passed
readback (6036836–51, same pins). Use `replica_sixteen` with
sample digest
`51f5a7bdaa606c66c18764edec7d6c9d9e9d94221583a7bfed5ac7be619e8936`.
Each of eight months now has both preselected dates. March,
June, September and December have no weight in this comparison.

**Direct comparison.** On 17,306 reports at 48 sites in 2023,
hybrid speed MAE was 1.139 m/s, versus 1.279 for the grid blend
and 1.188 for MLWind. Paired spatial 95% ranges for changes were
[−0.183, −0.100] and [−0.135, +0.030] m/s. At high sites MLWind
led by 0.261 m/s. Vector error over 7,265 reports at 19 sites fell
from 2.010 to 1.718 m/s versus the grid blend. Direction MAE
changed by −0.15° [−1.52°, +1.48°] above or at 1 m/s and
−1.13° [−2.40°, −0.04°] above or at 2.5 m/s.

**Strong winds.** The hybrid detected 180 of 714 strong reports,
with 47 false alarms. Its limits covered 92.4% overall and 62.0%
of strong reports. All 83 strong valley reports were missed by
the station update, projected wind, grid blend and MLWind. The
remapped background detected 12 with 86 false alarms. Of the
83, the projected limits covered 8/59 at Mattmark, 0/16 at
Flüela Hospiz, 6/6 at ROE and 2/2 at COM. The background had
six hits at Mattmark, none at Flüela Hospiz and six at the
other two sites combined. Weakening the station adjustment alone
cannot recover the 71 events already missed in the background.

**Common reporting hours.** On 16,430 common station-hours per
year, the hybrid reduced speed MSE against the grid blend by
0.278 and 0.381 m²/s² in 2019 and 2023. Station mean differences
accounted for 0.216 and 0.354. Within-day changes were small and
spatially uncertain. At 12 standard masts the change in vector
error versus the corrected surface blend with cancellation was
+0.003 and −0.007 m/s. At BUF, COV, PIL and ROE the corresponding
changes were −0.287 and −0.404 m/s.

**Eight-month estimates.** On the respective 31 stations meeting
the monthly threshold, estimated 2023 hourly MAE was 1.137 ± 0.014
m/s versus 1.236 for MLWind. MAE of period means was 0.714 versus
0.793 m/s. For 2019 the estimates were 1.114 ± 0.019 versus 1.169
and 0.675 versus 0.675 m/s. The errors use 179,534 and 179,671
reported hours in 2023 and 2019 respectively. The uncertainties are
day sampling SEs. Different station sets qualify, so these figures
cannot diagnose year-to-year change.

#### Verified 24-day replication in 2023

At 631e906 all 24 dates passed independent readback. Jobs
6036852–67 finished the eight dates in March, June, September
and December. Producer 1bbd54a, reader 89f8d61 and HICAR 0294a983
were unchanged. Run [the matched protocol](README.md#matched-2023-replication)
with `replica` and sample SHA-256
`80866377ccf7298972f1c5038229f6f6124881f11e94e25cae60b06fc7d2d283`.
The two years now have two corresponding dates per month. Neither
national series covers a whole year. The samples are retrospective.

**Direct comparison on 25,796 reports at 48 sites.** All speed
errors are in m/s. For each reference, the interval concerns
projected minus reference hourly MAE, resampling spatial blocks
with these dates fixed. A negative difference favours projection.

| Reference | MAE | Difference and spatial 95% interval |
|---|---:|---:|
| Grid blend | 1.257 | −0.142 [−0.180, −0.103] |
| MLWind point | 1.180 | −0.065 [−0.149, +0.016] |
| Corrected grid blend | 1.144 | −0.029 [−0.064, +0.006] |
| Directional point | 1.049 | +0.066 [+0.020, +0.129] |
| Station update before projection | 1.115 | +0.0001 [−0.019, +0.022] |
| Projected 250 m wind | 1.115 | — |

The projected gain over the grid blend is clear. The directional
point estimate had smaller error than the projected cell in both
years. They use different terrain and weather sampling. Comparing
the same cells immediately before and after projection gives
little evidence of an hourly speed gain from the pressure solve.
At 12 high-TPI sites MLWind led with 1.712 versus 1.961.

**Strong winds.** The projected field detected 221/995 reports
above 8 m/s, with 54 false alarms. Provisional 90% limits covered
92.45% overall, 61.71% for strong reports and 21/120 for strong
valley hours. At the 13 valley sites the remapped background had
21 hits and 103 false alarms. The station update removed both
the hits and the false alarms. Projection recovered none.
Mattmark and Flüela Hospiz
contributed 82 and 30 of the 120 strong hours. Neither MLWind
nor the grid blend detected any of the 120. The sampled 2019
and 2023 results together give one projected hit in 200 valley
hours, heavily concentrated at a few sites.

**Timescales and vectors.** On 24,634 common station-hours per
year, speed MSE fell by 0.307 and 0.349 m²/s² against the grid
blend in 2019 and 2023. Station mean errors accounted for 0.263
and 0.311 of those reductions. Within-day changes of +0.008 and
−0.010 were spatially uncertain. Across 10,867 paired vectors
at 19 sites in 2023, mean vector error was 1.660 versus 1.957
for the grid blend. Direction MAE changed by −0.32° [−1.81°,
+1.38°] for measured speeds ≥1 m/s and −1.24° [−2.54°, −0.12°]
for speeds ≥2.5 m/s.

Against the corrected surface blend with within-hour cancellation,
vector error fell by 0.079 m/s. The gain was 0.367 at the four
sites identified in 2019 (BUF, COV, PIL, ROE) and 0.003 across
the remaining 15. At 12 standard masts the projected estimate
of annual mean vector error was 1.499 versus 1.503 m/s, a paired
change of −0.004 ± 0.008 m/s. Against the same cell immediately
before projection the corresponding change was −0.010 ± 0.002.
These uncertainties are standard errors from date sampling only.

**Estimated annual scalar scores.** Pair the national sample with the
full dated blend on 269,625 reports at 31 sites meeting the monthly
coverage criterion. The two excluded hours at the end of December
count against completeness. Estimated hourly MAE was 1.122 ± 0.010
versus 1.229 for MLWind. MAE of station means was 0.709 versus 0.793,
compared with 0.682 versus 0.674 in 2019. The 2023 mean signed
error was −0.306 m/s. The complete directional point series gave
0.613 MAE of means in 2023. Changing the full-year control gave
projected estimates of 0.709–0.724. All 4,096 subsets selecting
one date per month beat MLWind for 2023 hourly and annual mean
MAE under all three controls. The subsets overlap and only test
sensitivity to these dates.

Each year has its own eligible sites. At the 23 common sites the
estimated MAE of the 2023 minus 2019 change in annual means was
0.088 using the dated blend as control and 0.142 using MLWind.
The exact MLWind MAE was 0.109. This reversal precludes ranking
the projected change. Retain the daily pilots for verification
and require further qualification before a climatological run.

### How much does annual station selection change the comparison?

At b21f4e6 compare the hybrid with MLWind using the original
two national days per month in each year. Recompute each station's
signed bias and hourly MAE from the full dated point blend and
weighted hourly error differences on the 24 days. Weight each
sampled hour by half its month's length in days. Divide by each
station's exact eligible report count and give stations equal
weight. The complete point MLWind series needs no expansion.
The separate calculation reproduced the original annual scores
within 1e−10 m/s at every site. Changes in signed station errors
matched the [paired change analysis](#matched-annual-changes-in-2019-and-2023)
within 2e−15 m/s.

All entries below are **hybrid minus MLWind** in m/s. Negative
values favor the hybrid. The last two columns compare absolute
errors of individual station means averaged over stations. These
are estimated annual errors. The projected sample has 576 hours
per year. The complete station and point series determine report
eligibility and the denominators.

| Selection | Sites | Hourly 2019 | Hourly 2023 | Means 2019 | Means 2023 |
|---|---:|---:|---:|---:|---:|
| ≥90% in every month of the given year | 31 per year | −0.0541 | −0.1070 | +0.0081 | −0.0833 |
| Eligible separately in both years | 25 | −0.0858 | −0.0894 | −0.0315 | −0.0442 |
| Eligible on joint calendar, each year's own hours | 23 | −0.0703 | −0.0694 | −0.0020 | −0.0072 |
| Same 199,838 station-hours in each year | 23 | −0.0695 | −0.0695 | −0.0011 | −0.0071 |

The 2023 minus 2019 contrast in the annual-mean error gap was
−0.0913 m/s. Restricting both years to the same 25 eligible sites
reduced that contrast to −0.0127. Requiring ≥90% joint coverage
in every month also removed SLFKE2 and SLFSC3. On the resulting
23 sites the contrast was −0.0052. Matching hours within those
sites changed it by less than 0.001. This ordered comparison
shows sensitivity to station selection. It does not establish
a change in forecast skill over time.

At matched sites and hours the estimated MAEs of station means
were 0.6903 vs 0.6914 in 2019 and 0.7010 vs 0.7080 in 2023.
Changing the full-year estimation control among dated blend,
directional point and MLWind reversed the ranking in each year.
For the dated blend, 95% intervals from 5,000 paired resamples of
16 occupied 50 km tiles were [−0.163, +0.162] and [−0.171, +0.162].
The hourly contrasts with MLWind also spanned zero. Against the
gridded blend, estimated hourly gains were 0.133 and 0.147 m/s
and gains on station means were 0.136 and 0.152. All four paired
spatial intervals against the gridded blend excluded zero. These
intervals condition on sampled dates and omit day-sampling error.

**Coverage of extremes.** Count observed station-hours above
8 m/s across the 13 valley holdouts over each available year.
The original annual panels included 520/2,410 in 2019 and
1,881/1,907 in 2023. The final matched panel retains five valley
sites and only 480 and 281 such reports. Both Mattmark and Flüela
drop out. Report the all-site extreme scores alongside any matched
annual result. These counts describe observations and do not
measure annual projected hits.

**Check on completed months.** Using the two known 2019 point
series (directional and MLWind) as separate targets, replace each
calendar month in order in the two-day estimates. For every one
of the 12 prefixes the weighted hourly reconstruction matched
the monthly replacement calculation within 1e−10 m/s on the 31
sites. At 12 months both reproduced exact point errors and the
day-sampling variance vanished. The verified 23-day January file
was rejected as an incomplete month. Keep it outside the annual
replacement calculation.

### Ten consecutive days in January 2019

The [continuous verification](README.md#continuous-january-verification)
covers 1 January 00 UTC through 11 January 00 UTC, with hourly
means labelled by interval end. HICAR was pinned to 0294a983.
At f4b2eb5, producers 6037122–24 and 6037133–35 filled six days
around the archived 4 January draw. Independent readers
6037127–29 and 6037136–38 used 857646f. At 48d4d68 the first
96 hours passed before the second group ran. The original 2019
monthly sample reproduced byte for byte.

Retain 6036602 with reader 6036606 for 4 January. Readers
6037139–41 at 6672222 rechecked 6036229, 6036230 and 6036239
for 8–10 January, including the resumed run and the original
storm extracts. The 240-hour sample at 041a755 has SHA-256
`b2f432501d330c4d5f165a546c8bd5b8f9cf84834ef4f573c620b5c907d31392`.
All nine joins matched on time, domain, grid, method, shared 3D
input, static weights, shifted predictors and remapped endpoint
vectors at the 48 held-out cells. Both shorter samples reproduced
exactly inside the ten days. This checks the common inputs at
midnight. Consecutive hourly means can differ.

**Speed.** KALTB and SLFGUT had no eligible reports. The other
46 stations contributed 10,630 reports. Give stations equal weight
for MAE in m/s and count hits and false alarms above 8 m/s by
report. High and valley groups use 2 km TPI above 50 m and below
−50 m respectively. There were 894 strong reports, 215 in valleys.

| Stage or control | All | High (11) | Valley (12) | Hits / false alarms | Valley hits / false alarms |
|---|---:|---:|---:|---:|---:|
| Remapped model levels | 2.850 | 5.452 | 2.392 | 675 / 1,772 | 163 / 432 |
| Station adjustment | 1.666 | 3.154 | 1.641 | 191 / 407 | 22 / 125 |
| After projection | 1.652 | 3.138 | 1.634 | 166 / 310 | 14 / 92 |
| Gridded blend | 1.712 | 3.091 | 1.717 | 130 / 242 | 23 / 135 |
| Point MLWind | 1.618 | 2.806 | 1.747 | 114 / 175 | 8 / 54 |

Paired 95% spatial intervals for projected minus control speed MAE
were [−0.158, +0.028] for the blend and [−0.102, +0.188] for
MLWind. On 7,403 reports from 1–7 January the directional revision
reduced speed MAE from 1.597 to 1.555 versus the original projected
hybrid. It detected 112 instead of 114 of 601 strong hours, with
199 instead of 196 false alarms. The station update still accounts
for most of the loss of strong valley winds. The provisional 90%
limits covered 89.2% overall, 52.3% of strong winds and 55.3% of
strong valley winds. All 426 misses on strong winds were above the
upper bound.

**Vectors.** At 19 sites with 4,560 pairs the equal-site mean
vector error fell from 2.478 m/s for the gridded blend to 2.176
for the hybrid, a change of −0.302 [−0.413, −0.211]. Direction
MAE at observed speeds ≥1 m/s fell from 37.81° to 36.99°. At
≥2.5 m/s it rose from 24.86° to 27.07°. Both angular intervals
included zero. The [experimental direction warning](#direction-errors-and-weak-horizontal-vectors)
flagged 90 of 2,104 reports in the higher speed group and caught
18 of 78 reversals. The storm window overlaps the monthly draw on
4 January. Keep its scores separate from the random monthly
estimates. No full-year ranking follows.

**Cost.** The six new days took 570–575 s each on eight pp-long
CPUs and 104–130 s on four CPUs for readback. The corresponding
allocations were 7.63 and 0.79 CPU-hours. Stored winds and limits
used 2.488 and 0.444 GB. Maximum mass residual was
1.41 × 10⁻¹³ kg m⁻² s⁻¹. The three extra archive checks each
took 127 s on four CPUs, adding 0.42 CPU-hours. These timings
exclude the earlier runs and the separate direction mask pilot.

### Continuous verification through 23 January 2019

[Extending the winter pilot](README.md#completing-january-2019)
with f5df63c and reader cdd79cb gave 552 consecutive hourly
intervals including the resumed 8 January and archived 15 January
products. The same 48 holdouts and calibration apply. At 1a4ef11
the three wind fields matched all daily extracts and all 22 joins
passed. The first 15 days and both old monthly draws reproduced
exactly. The sample SHA-256 is
`6c41e56b57d9a37b23104e7a195547ab8c6252a659d1a3a4699b0f5850d39616`.
The 12 new days cost 15.40 allocated CPU-hours and 2.28 for
independent readback, with 5.84 GB for winds and limits and
maximum mass residual 1.30 × 10⁻¹³ kg m⁻² s⁻¹ or less.

At the 46 reporting stations (24,198 reports), speed MAE was
1.447 m/s for the hybrid, 1.524 for the grid blend and 1.456 for
point MLWind. Paired 95% spatial intervals for hybrid minus
control were [−0.148, −0.013] and [−0.115, +0.111] respectively.
At 19 SwissMetNet sites vector error improved from 2.273 to
1.992 m/s against the blend. Direction error above the 2.5 m/s
cut was 28.77° versus 28.27°. In valleys, hits / false alarms
went from 224/644 before station adjustment to 29/154 after it
and 19/110 after projection on 303 strong reports. Provisional
90% limits covered 89.6% of reports and 49.0% above 8 m/s.

**Day selection.** Keep the 31 stations with ≥90% of reports in
each calendar month. Using the dated blend on every eligible
hour, expand the daily difference from the blend for every
possible pair of days. Use the same pair at every site and
the complete point MLWind error. Over the first 15 days all
105 pairs ranked hourly speed models as in the continuous
sample (MLWind 1.597, hybrid 1.671, grid blend 1.802 m/s).
Through 23 January the corresponding scores were 1.418, 1.434
and 1.549. Now 105 of 253 pairs reversed the hybrid comparison
with MLWind. None reversed the grid comparison. These overlapping
pairs measure sensitivity to the selected dates. They are not
independent trials or a confidence interval. Wait for the full
month before replacing the sampled January term in the annual
calculation.

### Direction errors and weak horizontal vectors

At e7b39f6, compare the hybrid hourly mean vector at 250 m with
its parent REA-L surface vector. Flag a vector length below 1 m/s
or a turn greater than 45°. Use the length of the mean vector,
which can be smaller than mean scalar speed. Both inputs are
available at inference. To evaluate the flag, count a direction
error above 90° against measured wind as a reversal. Pool matched
reports at the 19 vector sites. The observed scalar speed threshold
is used only for verification. No eligible vectors in these two
samples had undefined directions.

| Draw and observed minimum | Reversals among flagged | Among unflagged | Share of reversals flagged |
|---|---:|---:|---:|
| 2019, 1 m/s | 474/1,542 | 428/6,289 | 52.5% |
| 2023, 1 m/s | 425/1,470 | 468/5,965 | 47.6% |
| 2019, 2.5 m/s | 61/248 | 83/3,564 | 42.4% |
| 2023, 2.5 m/s | 57/249 | 105/3,382 | 35.2% |

For measured speeds ≥2.5 m/s, weak hybrid vectors alone identified
83 of 306 reversals in 355 flagged reports. Large turns added
35 reversals in another 142 reports. A turn does not identify
which model is closer. In those same speed subsets, among all
turns above 45°, the hybrid corrected 31 and 41 REA-L reversals
and introduced 20 and 16 respectively. Replacing the hybrid
direction with REA-L on those hours would increase reversal counts.

The extra information in the turn is uncertain. At 8cce6ab match
each large turn to smaller turns at the same site in the same
0.5 m/s bins of both predicted vector lengths. Weight each matched
large turn equally. With the 2.5 m/s observation threshold, reversal
rates were 23.1% versus 11.2% on 78 matched large turns in 2019,
but 21.8% versus 31.1% on 87 in 2023. The two samples share sites.
Keep the combined flag experimental. It misses most reversals at
the higher speed threshold and gives no calibrated probability.

On 11 February 2020 the hybrid, HICAR and REA-L had 10, 11 and
10 reversals on 370 matched reports ≥2.5 m/s. On 15 July they
had 4, 4 and 3 on 119 reports. These two development days do
not establish a ranking.

At 041a755 on Balfrin, job 6037143 (four pp-long CPUs, 35 s)
read the resumed 8 January 2019 winds and original weather.
A zero or near-zero parent vector (≤10⁻⁶ m/s) also triggers
the flag. Bit packing round-tripped all 37,651,200 cells and
hours. Of these 5,081,097 were flagged, including 188 of 1,152
held-out cell-hours. The full-support area had 13.15% flagged.
The local unpack reproduced all 1,152 flags from the independent
vector extracts. The side file used 4,729,424 bytes, about
34.55 GB for 7,305 daily files at this size. This optional
diagnostic is outside the wind and interval budget. It has
no effect on the wind solution or the speed intervals.

### Vector skill at standard masts

At a0ef0d6 and 8c83215, on the [16 verified dates](#first-sixteen-verified-days),
retain 17 non-rooftop 10 m stations for scalar speed and the
12 with verified six-sample vectors for vector and angle errors.
Use equal site weights. Assign the station REA-L direction to
the directional point prediction. Grid blends take their direction
from the parent cell. The corrected blend uses 75% directional
cell speed and 25% REA-L speed. These statistical controls use
the same dated reporting network as the hybrid.

| Method | Speed MAE, 6,406 reports | Mean vector error, 4,603 reports | Bias of vector length |
|---|---:|---:|---:|
| Original gridded blend | 0.984 | 1.599 | +0.360 |
| Corrected gridded blend | 0.821 | 1.367 | +0.031 |
| Corrected gridded blend with cancellation | 0.821 | 1.326 | −0.055 |
| Directional point | 0.809 | 1.357 | +0.067 |
| Directional point with cancellation | 0.809 | 1.304 | −0.030 |
| Projected hybrid | 0.830 | 1.329 | −0.008 |

All values are m/s. Speed MAE vs point MLWind (1.042)
improved at 15 of 17 masts. Compared to the corrected blend
without cancellation, the hybrid gained 0.038 m/s vector error.
Averaging the six orders of factor substitution assigns 0.008
to speed, 0.032 to a shorter hourly vector and −0.002 to
direction. These are diagnostic substitutions. The total
improvement from the last projection and reconstruction alone
was 0.014 m/s relative to its own adjusted input. Direction
MAE above or at 1 m/s was 36.16° vs 35.83° at the point and
36.89° for the grid blends. Neither spatial contrast resolves
a gain over REA-L direction.

**Cancellation controls.** The magnitude of a time-averaged
wind vector can be smaller than the average scalar speed.
Apply a multiplier only to the two statistical wind components.
The scalar prediction and direction stay fixed. At b5a1d75,
a linear trend between neighbouring hourly REA-L vectors
supplied six centred subinterval estimates. With verified
ten-minute REA-L controls on the 22 interior hours of 15 July
2020, the mean estimated fraction was 0.989 vs 0.950 measured
from the six REA-L samples. On 11 February it was 0.999 vs
0.995. There were 1,056 cell-hours per day.

At 51b592d estimate the ratio from 868,054 REA-L predictor
pairs at 121 context sites in 2020. Omit February, July, the
first week and the final two hours. No wind observations enter
this ratio. For mean vector V and instantaneous endpoint E,
use the pair E and 2V−E. Divide the length of V by the mean
of their lengths. Average the fractions in 0.25 m/s bins of
REA-L mean vector length, pooling 10 m/s and above. Interpolate
between bin means, anchoring zero at calm. The July mean fraction
was 0.940 and February 0.994. Absolute fraction errors (0.043
and 0.005) were slightly larger than with the linear trend
(0.040 and 0.004). This is a statistical estimate of cancellation.

| Held-out point vectors, 12 standard sites | Reports | Vector error before → after | Vector length bias before → after |
|---|---:|---:|---:|
| 2019 | 104,818 | 1.559 → 1.505 | +0.020 → −0.075 |
| 2023 available hours | 104,727 | 1.531 → 1.476 | +0.041 → −0.053 |

The annual comparisons use point controls only. Against speeds
above 8 m/s, vector error at the ten reporting standard sites
rose from 3.817 to 3.829 in 2019 and 4.012 to 4.023 in 2023.
The proxy reduces average vector error mainly in light winds.
It can make a negative bias worse. Keep it as a control.

**Date and site sensitivity.** On the 16 dates, projected minus
corrected grid vector error after cancellation was +0.003 m/s
at the 12 masts. The 95% spatial interval was [−0.011, +0.017].
Omitting one month at a time gave −0.004 to +0.014. Across all
19 vector stations the corresponding contrast was −0.048
[−0.119, +0.010]. The point control with cancellation gave
a contrast of +0.025 [−0.011, +0.064] at the 12 masts. On the
two 2020 development days the hybrid vs HICAR vector errors
were 2.549 vs 2.787 in February and 1.294 vs 1.231 in July
at these masts. Both spatial intervals included zero.

At 28887ad estimate the eight represented months using
[paired monthly expansion](#two-days-per-month-in-2019) with
the complete point vector control after cancellation. At 12
standard masts (69,802 vector reports), estimated vector error
was 1.511 m/s for the hybrid vs 1.509 for the corrected grid
control with cancellation. Their paired difference had day
sampling SE 0.008 m/s. Mean vector length bias was −0.050 vs
−0.097 m/s. Across all 19 stations (110,551 reports), the
estimated vector errors were 1.742 vs 1.790, paired SE 0.011.
Day sampling errors condition on fixed sites. They exclude
spatial uncertainty. Reconstructing the known unscaled point
control yielded mean absolute sampling error 0.006 m/s across
19 sites. This closely related control cannot validate the
absolute sampling error of the hybrid.

Retain the mass-consistent projection for the national 3D
pilots. Include the corrected surface blend with cancellation
when evaluating the extra cost of the solve. The surface
control has no vertically resolved transport or mass constraint.
The comparisons are retrospective. No annual projected ranking
or production timing for the new control follows.

### Error by timescale and mast exposure

At e7ddfe9 split each station's mean squared error into three
additive parts. First take the squared mean error over the period.
Then measure the variance of daily mean errors about that site
mean, weighting days by report count. The remainder is the mean
squared hourly departure from each day's mean error. Midnight
closes the previous UTC day. Keep gaps and use identical reports
within each comparison. For vectors sum the two component losses.
Average across sites with equal weights. This describes the source
of squared error. It does not remove biases from the forecasts.

**Point predictions.** At 48 sites the directional model lowered
total speed MSE relative to MLWind by 0.353 m²/s² in 2019 and
0.293 in 2023. Reductions in the squared site means of the errors
account for 0.289 and 0.283 respectively. Within-day MSE rose by
0.026 and 0.025, with both spatial intervals crossing zero.
The RMS amplitude of within-day fluctuations was 64% of observed
in both years against 56% for MLWind. Greater amplitude alone
does not ensure better timing.

On the 402,681 development reports in 2020, within-day speed MSE
was 1.182 for the blocked directional point model, 1.178 for
MLWind, 1.167 for 75% MLWind plus 25% REA-L and 1.822 for
HICAR. The point model beat HICAR on this measure at 46 of 48
sites. Use the [development limitations](#station-predictions-over-whole-years).
There is no matched HICAR field for the 2023 trial.

**National sample.** On the 24 verified 2019 dates these are
direct MSEs in m²/s². The first term measures bias over the
sample, so it is sensitive to which days were drawn.

| Speed prediction | Site | Between days | Within days | Total |
|---|---:|---:|---:|---:|
| Remapped model levels | 1.565 | 2.027 | 2.400 | 5.992 |
| After station update | 0.841 | 0.680 | 1.314 | 2.835 |
| After projection | 0.875 | 0.677 | 1.319 | 2.872 |
| Original grid blend | 1.149 | 0.732 | 1.315 | 3.196 |
| 75% point MLWind + 25% station REA-L | 0.910 | 0.655 | 1.257 | 2.821 |
| Point MLWind | 0.945 | 0.693 | 1.241 | 2.879 |

The station update provided most of the gain over the remapped
wind. Compared to the original grid blend, the projected wind
lowered total MSE by 0.325 [0.158, 0.529] but changed within-day
MSE by +0.004 [−0.040, +0.047]. Within-day speed MSE exceeded the
point blend by 0.063 [0.014, 0.108]. The ranges use 5,000 paired
resamples of 50 km tiles, conditional on the selected dates.

**Vectors.** Use the corrected grid blend with the [within-hour
cancellation factor](#vector-skill-at-standard-masts). Across
19 sites the projected vector MSE was 4.822 vs 5.323. The reduction
of 0.502 comprised 0.088 in site bias, 0.330 between days and
0.084 within days. At the 12 standard masts the reduction was
only 0.093 [0.010, 0.189]. The spatial intervals for the
within-day gain included zero in both groups.

At 39ae3a1 the 2019 estimated annual mean vector error at standard
masts improved by 0.0023 m/s with a day sampling SE of 0.0063.
Across all 4,096 one-day-per-month subsets, projection beat
the corrected surface control in 2,588 at standard masts and
4,096 over all 19 sites. Relative to its own input after the
station adjustment, projection lowered estimated vector error by
0.0128 m/s at standard masts and won in all subsets. These are
sensitivity checks on the available days at fixed sites.

At 37641aa freeze the four largest 2019 estimated gains against
the corrected surface model for replication. BUF, PIL and ROE
have recorded heights of 15, 7.57 and 12 m respectively. COV
has nonzero roof height. On the 24 sampled days mean vector
error fell by 0.295 m/s at these four stations and rose by
0.006 at the other 15. The selection was made after inspecting
2019. A height effect cannot be separated from terrain and local
exposure with this comparison.

### Which part of the speed distribution changes the mean?

At 6a1bb3c, split each hourly speed into its value capped at
8 m/s and its positive excess above 8 m/s. Apply the split to
predictions and observations separately, on the same valid
hours. The signed contributions sum to each station's mean
bias. Absolute errors of the two parts need not add because
they can offset. This accounts for false alarms as well as
misses. The excess contribution is different from the full
error on hours with observed wind above 8 m/s.

| Point model, all 48 sites | Bias | Capped contribution | Excess contribution | MAE of station means | MAE of capped means |
|---|---:|---:|---:|---:|---:|
| Directional 2019 | −0.078 | +0.033 | −0.111 | 0.569 | 0.480 |
| Directional 2023 | −0.061 | +0.031 | −0.092 | 0.570 | 0.490 |
| MLWind 2019 | +0.089 | +0.207 | −0.118 | 0.740 | 0.641 |
| MLWind 2023 | +0.119 | +0.218 | −0.098 | 0.745 | 0.651 |
| Directional 2020 development | −0.052 | +0.030 | −0.082 | 0.552 | 0.478 |
| HICAR 200 m at stations, 2020 development | −0.320 | −0.336 | +0.016 | 0.906 | 0.845 |

Values in m/s weight stations equally after averaging over
available reports at each station. The 2020 comparison uses the available development
hours with blocked fits. It is separate from transfer testing.
On the [joint calendar](qualification.md#are-mean-biases-persistent-across-independent-years)
of 199,838 pairs at 23 sites, the directional model's capped
mean errors kept the same sign at 22 sites (Pearson r = 0.992).
Even matching the observed mean excess perfectly at every site
while leaving the capped component unchanged would leave MAE
of 0.412 and 0.429 m/s against 0.538 and 0.537 originally.
These are arithmetic diagnostics, not corrected predictions.

Annual point errors differ even among summits. In 2019 the
−3.073 m/s error at Corvatsch comprised −2.587 capped and
−0.486 excess. At Chasseral the −2.313 m/s error comprised
−0.779 capped and −1.534 excess. At Mattmark the two parts
were −1.455 and −0.762 m/s, but at Kesch they were +2.235 and
+0.010 m/s. Changing the tail alone cannot address these
opposing errors. Site exposure and measurement height remain
potential confounders.

### Station to grid changes on the eight days

At 6747b14 separate the directional point estimate from the
nearest cell estimate. First change the underlying GP to the
grid with replicated parent weather, then interpolate the GP
weather. Next add the change in statistical residual (corrected
speed minus GP) from point to cell. These three changes sum
to the difference of the corrected predictions. Then apply
the bounded update to the model column, followed by projection
and velocity reconstruction. These are changes in mean speed
in m/s, not changes in MAE. The first step changes several
predictors together.

| Sample | Parent GP minus point GP | Interpolation | Residual change | Column update relative to cell target | Projection | Net |
|---|---:|---:|---:|---:|---:|---:|
| All 48 | −0.091 | −0.015 | −0.012 | +0.147 | −0.100 | −0.071 |
| 12 high sites | −0.367 | −0.062 | −0.039 | +0.356 | −0.160 | −0.272 |
| 13 valleys | +0.010 | −0.020 | −0.008 | +0.038 | −0.125 | −0.105 |
| Pilatus | −2.020 | +0.032 | −0.261 | +1.045 | −0.131 | −1.334 |
| Corvatsch | −0.587 | −0.006 | −0.176 | +0.883 | −0.164 | −0.050 |

Across all sites, the signed excess bias went from +0.111 m/s
in the remapped background to −0.064 after station adjustment
and −0.067 after projection. By contrast, the capped component
went from +0.425 to +0.002 to −0.096. Almost all the additional
mean reduction in the last step was in the capped component.

**Four-month inference.** Restrict to the 31 sites meeting
90% coverage in each month of 2019. For February, May, August
and November there were 88,693 valid reports over 120 days.
Use the [dated blend estimator](#how-much-can-a-sample-say-about-a-period-mean)
for bias and hourly MAE. For a paired change the proxy cancels.
Average each day's contributions across sites after dividing
by each site's total valid period count. For month size N and
the two sampled daily contributions a, b, sum N(a+b)/2 across
months. Estimate variance by summing N(N−2)(a−b)²/4. Each
month has only one degree of freedom. Standard errors measure
day sampling alone and are imprecise. Do not interpret them
as spatial or annual uncertainty.

| Estimated change (m/s) | All 31 | 7 high sites | 7 valleys |
|---|---:|---:|---:|
| Corrected cell minus point speed | −0.141 ± 0.023 | −0.642 ± 0.102 | +0.054 ± 0.019 |
| Projection minus adjusted speed | −0.088 ± 0.019 | −0.159 ± 0.055 | −0.123 ± 0.022 |
| Projected minus point speed | −0.065 ± 0.039 | −0.287 ± 0.087 | −0.092 ± 0.034 |
| Projected minus point hourly MAE | +0.085 ± 0.038 | +0.340 ± 0.119 | −0.023 ± 0.020 |

The ± values are one estimated standard error. On a known
control, the eight-day estimator gave −0.126 m/s bias and
1.022 m/s hourly MAE for the directional point model versus
−0.137 and 1.012 on all available hours in these four months.
For the projected model the estimates were −0.191 and 1.107.
No estimates extend to the eight unsampled months.

### Replacing station terrain under identical weather

[Local replay](README.md#diagnosing-terrain-effects-on-station-means)
at 0376086 uses 2020 development weather and the dated GP,
without the directional trees or projection. Retain the reports
available from the same 121 context stations. At each of the
48 withheld stations, replace only static predictors with those
of the nearest 250 m cell. Hold all other predictors fixed,
including wind-dependent exposure. The 24-hour pilot recovered
the archived station GP to 9.79 × 10⁻⁹ m/s. Over 8,758 available
timestamps the largest difference was 3.40 × 10⁻⁷ m/s or less.
The quality mask selects 402,681 reports, including 101,373
at 12 high sites.

The query in this experiment used the station predictor
coordinates already snapped to 50 m. At SLFNAS the survey
northing lies 0.176 m south of a 250 m boundary, but the
snapped point lies north of it. The other 47 cells agree.
Using survey coordinates in the [subcell replay](#sampling-the-wind-inside-a-250-m-cell)
changes overall hourly MAE from 1.2789 to 1.2794 and MAE
of station means from 0.8366 to 0.8381 m/s. Neither the high
nor valley group changes.

At ab330e9 the first 16 combinations grouped both TPI scales.
At 7fbce4d the 32 combinations separated five predictor groups.
These are horizontal coordinates, elevation and its difference
from model elevation, the two slope derivatives together,
2 km TPI, and 500 m TPI. For each metric average the marginal
effect across all 120 replacement orders. This shares interaction
effects and sums to the total change. Intermediate combinations
are sensitivity tests and can describe inconsistent terrain.

| Static predictors, 12 high sites | Hourly MAE | MAE of means | Hits out of 12,023 | False alarms |
|---|---:|---:|---:|---:|
| Station | 1.708 | 1.051 | 3,033 | 522 |
| Nearest cell | 1.910 | 1.361 | 2,553 | 389 |
| Cell with station 2 km TPI | 1.941 | 1.411 | 2,455 | 381 |
| Cell with station 500 m TPI | 1.736 | 1.097 | 2,745 | 349 |
| Cell with both station TPIs | 1.735 | 1.093 | 2,780 | 365 |
| Cell with bilinear 500 m TPI | 2.147 | 1.721 | 1,037 | 326 |

Across 48 stations the original and nearest-cell terrain gave
hourly MAE of 1.231 and 1.279 m/s. Restoring just the station
500 m TPI gave 1.235. At the high sites this recovered 86%
of the 0.202 m/s hourly penalty. Averaging over all substitution
orders attributed +0.225 m/s to the 500 m TPI and −0.015 to the
2 km TPI. Other effects partly cancel. The 500 m term accounts
for −1.531 m/s of the −1.482 m/s mean change at Pilatus but
+1.119 m/s of the +0.862 m/s change at SLFROA. The signed mean
effect across the high sites (−0.058 m/s) masks these differences.

At 0376086 retain the nearest-cell static values except for
bilinear interpolation of 500 m TPI at the station coordinate.
The 32 original combinations reproduced the prior results.
For 20/48 stations including 11/12 high sites, the station
predictor lies outside the range of the four bracketing cell
centres. No convex combination of those cells can reproduce
it. At Pilatus the station value was 97.87 m, the nearest cell
22.16 m, the maximum 22.16 m and the bilinear value 1.08 m.
Mean absolute TPI error at high sites rose from 29.23 to
37.46 m under interpolation. In valleys the same operation
reduced wind MAE from 1.2286 to 1.2059 m/s.

These tests isolate the predictor mismatch under fixed station
weather. They do not identify the source DEM or prove that a
point value represents a 250 m area mean. Replacing terrain with
station values is a diagnostic only. Before revising the solver,
check how the two terrain products define TPI and whether a
finer DEM can recover within-cell relief without using withheld
station data. Compare the cell average and the prediction at
the instrument separately. Retain the current grid for now.

### Sampling the wind inside a 250 m cell

At b892e60, job 6036595 extracted 11 × 11 patches of 50 m
terrain around the 48 verification cells. Elevation, both
prominence indices and both 2 km slope derivatives matched
the stored grid centre and the snapped station predictors
exactly. This agrees with nearest-point terrain sampling in
mlwind-preprocessing c5047e95. The contrast comes from
location within the cell, even when the data source is identical.

At e5f08e5, repeat the [fixed-weather test](#replacing-station-terrain-under-identical-weather)
on the central 5 × 5 points, keeping the parent model elevation
fixed and recomputing the terrain height difference. The original
station control reproduced the hourly GP within 3.40 × 10⁻⁷ m/s.
These are 2020 development results. The area reference is the
mean of 25 modelled speeds. It has no independent measurement.

| Static terrain | Speed MAE at 48 sites | 12 high sites | 13 valley sites | High hits / false alarms |
|---|---:|---:|---:|---:|
| At instrument, parent model height | 1.224 | 1.684 | 1.244 | 3,065 / 468 |
| At cell centre | 1.279 | 1.910 | 1.229 | 2,553 / 389 |
| Average inputs before prediction | 1.257 | 1.872 | 1.193 | 2,096 / 388 |
| Average 25 predictions | 1.272 | 1.921 | 1.198 | 1,496 / 202 |
| Average five predictions | 1.274 | 1.919 | 1.204 | 1,540 / 215 |

Use ranks 3, 8, 13, 18 and 23 in ascending order of 500 m
prominence. Against the 25-point mean over all model times,
the five-point mean differs by 0.020 m/s in mean absolute
terms vs 0.123 at the centre. At high sites the differences
are 0.040 vs 0.373 m/s. Approximating a modelled area mean
more closely does little for agreement with high instruments.

**Station sampling after the national solve.** Given the 25
local directional speed targets x, scale the cell's hourly
speed and both horizontal components at point i by
`(x[i] + 0.5) / (mean(x) + 0.5)`, with speeds in m/s. The
offset damps calm-wind contrasts. Take the closest 50 m
location inside the station's surveyed cell. Keep the weather,
skyline, sector exposure and model elevation at 250 m. No
observation at the withheld instrument enters this calculation.
Direction stays fixed and the 25-point mean reproduces the
cell quantities within 6 × 10⁻¹⁵ m/s. This does not establish
50 m mass continuity or recalibrate the speed limits.

At 49cbe6d, jobs 6036597–98 replayed the eight seasonal
days. At a163942, mean hourly absolute error fell from
1.102 to 1.036 m/s, with 30 of 48 sites improving. The
paired difference was −0.066 m/s (95% spatial resampling
interval −0.134 to −0.005 conditional on the dates).
High sites improved from 1.890 to 1.605 (11 of 12).
Valleys deteriorated from 0.925 to 0.945, with no hits in
24 strong reports either way. Equal-site vector error at 19
sites fell from 1.619 to 1.555 m/s. The directional point
model gave 1.037 m/s speed MAE. These dates informed the
diagnosis, so the comparison is retrospective.

**Five additional dates with the same formula.** Job 6036599
at e8963a9 replayed January 2019. Job 6036601 at fcfbe40
used the original blocked 2020 trees and 2023 transfer trees.
The largest centre error was 2.87 × 10⁻⁶ m/s or less. At
71b161d compare the unchanged cell with the instrument estimate.
Speed MAEs use equal station weights. Vector errors here pool
valid station-hours. Hits require observed and predicted speed
strictly above 8 m/s. Each arrow runs from cell to instrument.

| Date | Speed MAE (m/s) | Hits / observed | False alarms | Vector error (m/s) | MLWind speed MAE | Point blend MAE | HICAR speed MAE / vector error |
|---|---:|---:|---:|---:|---:|---:|---:|
| 9 Jan 2019 | 2.177 → 2.192 | 21 → 26 / 109 | 31 → 66 | 2.690 → 2.560 | 2.104 | 2.203 | — |
| 10 Jan 2019 | 1.369 → 1.323 | 0 → 8 / 76 | 11 → 19 | 2.218 → 2.087 | 1.356 | 1.331 | — |
| 11 Feb 2020 | 2.526 → 2.574 | 185 → 201 / 286 | 124 → 156 | 3.060 → 3.007 | 2.171 | 2.365 | 4.352 / 3.433 |
| 15 Jul 2020 | 0.810 → 0.797 | 0 → 0 / 3 | 0 → 0 | 1.361 → 1.340 | 0.980 | 0.942 | 0.896 / 1.268 |
| 1 Jan 2023 | 1.428 → 1.287 | 34 → 37 / 85 | 5 → 12 | 1.853 → 1.662 | 1.516 | 1.476 | — |

High-site speed MAE fell on every date. Valley MAE rose
on every date. On 9–10 January the operator recovered 13
additional high-site hits at the cost of 43 extra false
alarms overall. It missed all 59 strong valley reports and
raised valley false alarms from 2 to 21. All five daily spatial
intervals for overall speed MAE changes include zero. HICAR
was available for the two development days only. Those
contrasts cannot establish the annual ranking.

Keep this [operator](README.md#within-cell-terrain-experiments)
for diagnosing instrument representativeness. Use the unchanged
250 m projection for the primary national verification. No
new 50 m wind archive or national cost estimate follows from
these small station calculations.

### Moving the wind scale correction to cell terrain

At 4d72946 repeat the [blocked 2020 fits](#do-typical-rea-l-winds-identify-exposed-sites).
Each original point prediction, including both new variants, reproduced
exactly over 8,758 timestamps. The 24-hour pilot also reproduced.
Use the 250 m cell containing the surveyed mast. First replace the
eight static inputs to the GP while retaining the original terrain
seen directly by the regression trees. Then update elevation, both
prominence indices and the 32 horizon angles in the trees. Retain
station weather, wind-dependent 500 m exposure, the reference wind
scale and reports throughout. The intermediate combination separates
two effects in this order only. There is no weather interpolation,
column adjustment or projection in this test.

On 31 sites with ≥90% valid reports in each calendar month, score
269,709 matched 2020 reports. Errors are in m/s with equal station
weights. Include the missing leap day and two final hours in the
coverage denominator. These are development scores.

| Prediction | Hourly MAE | MAE of means | Hits / false alarms above 8 m/s |
|---|---:|---:|---:|
| HICAR 200 m | 1.293 | 0.912 | 4,144 / 4,535 |
| Point MLWind | 1.060 | 0.581 | 2,607 / 605 |
| Dated point blend | 1.042 | 0.591 | 2,782 / 791 |
| Original directional at point | 0.920 | 0.429 | 3,366 / 852 |
| With scale at point | 0.908 | 0.392 | 3,785 / 943 |
| With scale and cell terrain in GP only | 0.973 | 0.527 | 3,049 / 445 |
| Original directional with cell terrain throughout | 0.987 | 0.558 | 2,611 / 406 |
| With scale and cell terrain throughout | 0.972 | 0.534 | 3,060 / 452 |

For the model with scale, changing terrain increased MAE of means
by 0.142 [0.025, 0.293] m/s in the paired tile and week bootstrap.
The first step contributed 0.136 m/s. At Pilatus bias changed from
−0.218 to −1.937 m/s. Adding scale to the cell model reduced MAE of
means by 0.025 [−0.004, 0.062] m/s. Omitting Chasseral and Pilatus
reduced this gain to 0.006 m/s. Across all 48 sites on available
hours, scale added 461 hits, including 498 at Chasseral alone.
In valleys hits fell from 34 to 23 of 1,774 and false alarms from
146 to 121. Retain the original national pilot.

### Reading projected wind at an instrument

At efa4e08 compare two ways of translating the unchanged projected
cell wind to a mast. Multiply speed, east and north components and
both provisional interval endpoints by (P + 0.5) / (C + 0.5), using
m/s. This preserves direction. Unlike the 25-point calculation, the
denominator refers to the cell centre. Neither method preserves
a 25-point mean or supplies a new mass-consistent grid.

- **Fixed.** P and C are GP means at station and cell terrain from
  8,590 training-period hours starting 8 January 2020. Include all
  model hours regardless of target reporting. Weather is identical
  in both calculations. Factors range from 0.812 to 1.488.
- **Hourly.** P and C are the directional point and interpolated
  cell targets for the hour under evaluation. Their difference
  also includes weather and exposure changes. Neither uses the
  held-out observation. This method requires a separate point
  prediction. Both methods use the existing projected product
  without the experimental wind scale predictors.

On 16 sampled days in eight months of 2019 there were 17,401 speed
reports at 48 sites and 7,291 vectors at 19 sites. MAE and mean
vector error use equal station weights and m/s. Pool counts for
observed and predicted speeds above 8 m/s.

| Reading | Hourly speed MAE | Vector error | Hits / 583 | False alarms | Valley hits / 47 | Valley false alarms |
|---|---:|---:|---:|---:|---:|---:|
| Unchanged cell | 1.071 | 1.581 | 163 | 61 | 1 | 6 |
| Fixed | 1.049 | 1.541 | 172 | 71 | 2 | 14 |
| Hourly | 1.018 | 1.521 | 235 | 122 | 2 | 15 |

Relative to the unchanged cell, the hourly reading reduced vector
error by 0.060 [0.010, 0.148] m/s across 19 sites and by 0.017
[−0.003, 0.038] at the 12 standard masts. Its speed MAE reduction
was 0.052 [−0.006, 0.126] across 48 sites. These 95% spatial ranges
condition on the sampled days. Of the 72 additional net hits, 70
came from the 12 high sites. On 9–10 January outside the draw,
the hourly reading detected one of 59 strong valley reports with
seven false alarms. On 1 January 2023 it missed all five.

The [eight-month estimator](#two-days-per-month-in-2019) at 31
sites gave MAE of station means of 0.675, 0.569 and 0.505 m/s for
cell, fixed and hourly readings. At Pilatus the estimated bias
changed from −2.086 to −0.828 and +0.319 m/s. At Corvatsch it
went from −2.955 to −2.429 and −1.774. Estimated hourly MAE
fell by 0.050 and 0.081 m/s with day-sampling standard errors
0.009 and 0.024. The two 31-site cohorts in 2019 and 2020 use
year-specific coverage checks.

On the sampled days the nominal 90% limits covered 92.1%, 92.8%
and 93.5% overall. For strong reports coverage rose from 60.9%
to 70.7% and 81.6% as mean width rose from 9.35 to 9.95 and
11.34 m/s. In strong valley winds the hourly limits covered just
24 of 47. Keep these as retrospective station diagnostics.
The results do not validate uncertainty at unsampled grid cells
or establish a full-year ranking.

### Does the 2020 HICAR wind climatology transfer?

At ef86a1f, [reuse the 2020 simulations](README.md#fixed-hicar-exposure)
to estimate how strongly the local terrain modifies REA-L wind.
At each of 48 excluded stations, use the nearest 200 m HICAR
cell and, separately, the HICAR speed averaged over the nearest
Swiss 1 km cell. Calculate the ratio of mean HICAR to mean REA-L
10 m speeds in eight sectors of level 71 wind. Interpolate linearly
between sector centres for fitting and prediction, with equal weights
in calm conditions. Add 168 hours at the location's overall mean
to each sector numerator and denominator. Multiply the current
REA-L speed by this ratio. The static control uses one ratio across
all directions.

These ratios use simulated winds alone. The 2020 development check
excludes each quarter and a week either side. Transfer fixes all
coefficients on 8,590 hours of 2020, excluding the first week,
29 February and the final two hours. These experiments follow earlier
inspection of the transfer sites and years. They provide no direct
HICAR simulation of 2019 or 2023.

**Point results.** Each entry is hourly speed MAE / MAE of station
means in m/s, with equal site weights on matched reporting hours.
The first four rows combine 75% point MLWind and 25% of the named
field. The final row adds one quarter of the difference between
the two sector-based HICAR estimates to the directional model and
clips at zero.

| Method | 2020 blocked | 2019 transfer | 2023 transfer |
|---|---:|---:|---:|
| REA-L | 1.159 / 0.733 | 1.236 / 0.748 | 1.202 / 0.754 |
| HICAR estimate, 1 km | 1.137 / 0.676 | 1.211 / 0.689 | 1.174 / 0.694 |
| HICAR estimate, 200 m | 1.123 / 0.650 | 1.198 / 0.664 | 1.158 / 0.667 |
| Static HICAR estimate, 200 m | 1.123 / 0.651 | 1.198 / 0.663 | 1.160 / 0.669 |
| Directional | 1.054 / 0.552 | 1.124 / 0.569 | 1.086 / 0.570 |
| Directional with HICAR difference | 1.041 / 0.526 | 1.111 / 0.537 | 1.072 / 0.545 |

With actual hourly HICAR, the 2020 MLWind blend gave 1.123 / 0.651.
Similar aggregate scores do not imply that individual hours match.
In 2019 and 2023, the 200 m estimate reduced hourly MAE relative to
the 1 km estimate in the blend by 0.012 and 0.015 m/s. The paired
95% intervals for the difference from the static estimate included
zero in both years. The comparison includes differences in sampling
locations and aggregation as well as fine terrain.

For the directional prediction, adding the HICAR difference changed
MAE of station means by −0.032 [−0.053, −0.011] and −0.026
[−0.051, −0.003] m/s (5,000 paired draws of 50 km tiles and circular
seven-day blocks). High-site hits rose from 4,950 to 5,852 and
from 4,704 to 5,538, with 483 and 438 additional false alarms.
Valley hits fell from 90 to 41 and from 46 to 33, with 213 and
134 fewer false alarms. Mattmark gained no hits. These are point
scores before any terrain adjustment or projection.

#### Static HICAR adjustment at 250 m

At 7a8bb89 use the archived annual mean speed grids for 2020,
including leap day. Take the nearest native HICAR value at each
Swiss 250 m centre and subtract the bilinearly interpolated 1 km
HICAR mean. Divide by the interpolated 1 km REA-L mean and multiply
by 0.25. Normalize interpolation weights over available neighbours.
Add this fixed factor times hourly cell REA-L to the directional
centre before bounding. Preserve the GP, endpoint quadrature,
vertical decay and 75% update. The factor was available at
659,895 of 660,634 Swiss centres, including all 48 test cells.
Use zero outside this support. Its 1st and 99th percentiles
were −0.079 and +0.089. The atlas has a national boundary, so
check changes at its edge separately.

Use 23 of the 24 sampled 2019 dates, omitting 26 December to leave
seven days before HICAR initialization on 30 December. At 631e906 include all
24 verified 2023 dates. The archived station update reproduced
to 1e−9 m/s before changing the target. The point experiment and
this test differ in climate period, spatial sampling and direction
dependence. For each year the following changes are paired against
the original at the same stage and dates.

| Sample | Reports | Centre MAE change | MAE change after update, spatial 95% interval | Sites improved after update | Strong hits / false alarms before → after change |
|---|---:|---:|---:|---:|---:|
| 2019 | 25,175 | −0.0196 | −0.0061 [−0.0112, −0.0019] | 34/48 | 319 / 121 → 323 / 120 |
| 2023 | 25,796 | −0.0212 | −0.0076 [−0.0138, −0.0032] | 35/48 | 254 / 82 → 268 / 81 |

The bounded station update retains only part of the improvement
at the statistical centre. Strong valley hit counts were unchanged
at 2/75 and 0/120. Pressure projection is excluded from these rows.

#### What survives mass projection?

At 4562e9b with HICAR 0294a983, job 6036947 checked the 12–13 UTC
interval on 4 January 2023. Jobs 6036948–50 then checked the same
interval on 19 April, 22 July and 27 October. The first attempt
6036946 at ee0f0c2 stopped before calculation because the analysis
module imported pandas. Separating the grid calculation reproduced
all the local results byte for byte. The four successful jobs used
eight pp-long CPUs each for 79, 94, 94 and 94 s, or 0.80 allocated
CPU-hours in total with prepared inputs. These times exclude the
original HICAR campaign. Use the daily pilots for production
throughput measurements.

Every control reproduced speed, both components and the peak mass
residual exactly across the whole national grid. The scorer at
d107c95, run at 150c7ee for all four cases, independently checked
the 48 station cells and pre-projection calculations. The largest modified mass residual was below
7.0 × 10⁻¹⁴ kg m⁻² s⁻¹. Across covered cells, mean absolute speed
change was 0.04696 m/s before projection and 0.04349 afterwards.
Mean vector change after projection was 0.04381 m/s. Outside the
atlas, mean absolute speed change through pressure coupling was
0.00006 m/s and the maximum was 0.06824 m/s.

At the 6,412 covered cells directly bordering unsupported cells,
mean absolute speed change reached 0.06296 m/s. Three of four
changes greater than 1 m/s occurred on this edge, including the
maximum of 1.123 m/s. Terrain and interpolation support both vary
there. This concentration warrants a boundary check before wider use.

Weight reports equally for these four hours. On 180 speed reports,
MAE fell from 1.1932 to 1.1827 m/s before projection and from 1.1881
to 1.1793 after projection. The projected changes by date were
−0.0023, −0.0056, −0.0099 and −0.0179 m/s. Mean vector error on
76 reports fell from 1.8458 to 1.8323 m/s. Only nine speed reports
exceeded 8 m/s. Retain the original directional pilot for the
monthly verification. The atlas adjustment has a small positive
signal, unresolved edge behaviour and no demonstrated benefit for
strong valley winds. It has no independently qualified limits.

### Retaining more background wind on prominent terrain

At 258feab, revise the bounded speed target only where the
remapped background is higher. Add 20% of the positive gap
capped at 5 m/s, multiplied by a linear ramp from zero at
2 km grid TPI of 50 m to one at 200 m. Thus the target changes
by at most 1 m/s. Hold the 75% update and vertical taper fixed.
Use 6034841 for the grid TPI, the archived development traces,
6036339 for 9–10 January and the eight seasonal traces. On all
ten 2019 dates the analytic increment agreed with a direct
two-endpoint calculation to within 10⁻⁹ m/s. These retrospective
estimates precede pressure projection.

| Day | Speed MAE, original → trial (m/s) | Extra hits | Extra false alarms |
|---|---:|---:|---:|
| 11 February 2020 | 2.547 → 2.591 | 4 | 13 |
| 15 July 2020 | 0.830 → 0.832 | 0 | 0 |
| 9 January 2019 | 2.220 → 2.234 | 2 | 9 |
| 10 January 2019 | 1.379 → 1.389 | 0 | 6 |
| Eight seasonal dates | 1.108 → 1.095 | 3 | 16 |

On the eight days, high-site MAE improved by 0.055 m/s,
but false alarms at those sites rose from 15 to 31. Pooled
vector error improved on each test, but only CHA, COV and
PIL contributed changed vector estimates. Do not advance
this variant to a national solve. The station-to-cell loss
and the point model bias require separate treatment.

### Where the strong winds were lost

Job 6036339 at 5f68801 (HICAR 0294a983, four pp-long CPUs,
160 s) traced 9–10 January at 48 cells using all 25 original
3D endpoints per day. Remapping the two lowest mass levels
at station cells agreed with full remapping at both opening
endpoints of each day to within 7.11 × 10⁻¹⁵ m/s. The first
attempt (6036334 at 2665295) incorrectly assumed rotation
preserved speed to 10⁻⁹ m/s. The smoothed sine and cosine can
have non-unit norm. Apply the bounded update in grid coordinates
and invert that rotation before scoring. The model is unchanged.

At c31ebb2, use the same cells and rotation factors with
6034400 for the 2020 development dates. Recover the linear
response to the target as in [the earlier experiment](#bounding-the-statistical-correction).
The background here comes from model levels. REA-L surface
wind is a separate predictor. Each entry below is hits / false
alarms above 8 m/s. The last column gives mean predicted speed
in m/s on the observed strong hours at each of the three steps.

| Date | Events | Remapped | After station update | After projection | Mean speed on events |
|---|---:|---:|---:|---:|---|
| 9 Jan 2019 | 109 | 97 / 234 | 21 / 41 | 21 / 31 | 11.05 → 6.14 → 6.02 |
| 10 Jan 2019 | 76 | 51 / 110 | 0 / 17 | 0 / 11 | 9.04 → 5.50 → 5.31 |
| 11 Feb 2020 | 286 | 241 / 398 | 198 / 146 | 185 / 124 | 16.35 → 9.52 → 9.07 |
| 15 Jul 2020 | 3 | 0 / 0 | 0 / 0 | 0 / 0 | 6.18 → 5.37 → 5.45 |

On 10 January the background missed 25 events. The station
update removed all 35 remaining high-site hits and 16 valley
hits. On those 76 events the GP averaged 4.26 m/s, the directional
target 4.81 and the bounded target 4.29. All three targets
remained below threshold. The update removed 93 false alarms.
Projection removed seven more and added one. On 9 January the
station update also accounted for every lost hit. During the
February storm both stages lost hits.

**Sensitivity before projection.** Move the bounded target
halfway toward the background where the background is faster.
Taper this change linearly from zero at 4 m/s to full strength
at 8 m/s. In a second test replace the background in this rule
with the smaller of remapped and REA-L surface speed. The two
inputs share forcing. The table shows extra hits / extra false
alarms against the usual update, then equal-site speed MAE in
m/s for the usual update and each alternative.

| Date | Remapped alone | Both inputs | MAE, usual → remapped → both |
|---|---:|---:|---|
| 9 Jan 2019 | 39 / 118 | 24 / 77 | 2.220 → 2.630 → 2.486 |
| 10 Jan 2019 | 30 / 31 | 9 / 9 | 1.379 → 1.555 → 1.461 |
| 11 Feb 2020 | 31 / 182 | 27 / 142 | 2.547 → 3.866 → 3.276 |
| 15 Jul 2020 | 0 / 0 | 0 / 0 | 0.830 → 0.836 → 0.833 |

Neither rule warrants a national projection. Requiring both
inputs recovered seven valley hits for one extra false alarm
on 10 January, but added 50 valley false alarms for 16 additional
hits in February. The alternative columns only describe the
station update. A changed pressure solution would also respond
to increments in neighbouring cells.

### How many strong winds can local reweighting recover?

For each of the 13 sites with 2 km TPI below −50 m, count hours
with measured speed strictly above 8 m/s. These are station-hours,
often repeated within a storm. Keep the January window separate
because it overlaps the seasonal sample.

At 016a5d5 replay the national cell update from the 25 endpoints.
The archived pre-projection speeds agree within 1e−9 m/s. At fixed
target the component increment is linear in adjustment strength.
At fixed strength the components are affine in target speed.
The mean of the two endpoint norms is convex in either variable
separately. Check the corners for an optimistic bound before
pressure adjustment. Allow strength from zero through the archived
75% with the same vertical decay. Then also allow the target to
range between the smallest and largest of the dated GP, directional
cell prediction and parent REA-L. A separate scalar bound takes
the largest of those three speeds and the remapped background.

| Sample | Observed | Background | Adjusted | Projected | Best strength | Also vary target | Scalar bound |
|---|---:|---:|---:|---:|---:|---:|---:|
| 24 days in 2019 | 80 | 25 | 2 | 1 | 25 | 32 | 32 |
| 24 days in 2023 | 120 | 21 | 0 | 0 | 21 | 25 | 27 |
| 1–10 January 2019 | 215 | 163 | 22 | 14 | 163 | 173 | 174 |

The adjustment suppresses real wind in January. Across the monthly
samples even the best local scalar blend could recover only 59/200.
The bounds do not constrain a new pressure solve or new predictors.
Among the remaining 141 reports, interpolating surface components
to the grid cell recovered none. Instantaneous level 80 crossed
the threshold twice and level 71 did so 47 times. Taking either
level recovered 47 with 1,247 false alarms in 13,657 eligible hours.
Mattmark and Flüela accounted for 93 of the 94 still missed. In
January either level recovered 34 of 41 with 693 false alarms.

A separate station-coordinate check at 1c0b054 uses four surface
speeds (dated GP, directional point model, REA-L and point MLWind)
and level 71. Use all eligible hours in each year, excluding leap day
in 2020 and the last two hours in 2020 and 2023. No projected
national annual winds enter this check.

| Year | Strong valley reports | All four ≤8 | Also level 71 ≤8 | Of those, at the two sites |
|---|---:|---:|---:|---:|
| 2019 | 2,410 | 1,176 | 491 | 469 |
| 2020 | 1,774 | 1,196 | 765 | 753 |
| 2023 | 1,907 | 1,205 | 713 | 694 |

The two sites account for 1,916/1,969 (97.3%) of this subset.
In 2020 HICAR crossed 8 m/s on 119 of all 1,774 strong reports
but on none of these 765. Rechecking the original HICAR, station
and predictor arrays gave a maximum of 5.01 m/s there.
This selection is retrospective and does not diagnose sensor error.

### Can vertical wind information improve the station correction?

Keep the same 400,000 draws, 48 holdouts and blocked splits as
the directional point control. At 10d2ef3 add vector difference
length, relative speed difference and normalized dot and cross
products of hourly surface and instantaneous level 71 winds.
All-site hourly MAE changed from 1.0536 to 1.0540 m/s in 2020,
1.1235 to 1.1244 in 2019 and 1.0864 to 1.0853 in 2023. All paired
50 km / seven-day intervals for hourly and annual-mean MAE
differences included zero.

At 20322f3 retain some positive excess of raw surface speed over
the original point prediction. Ramp from zero to full weight over
4–8 m/s and TPI 0 to −50 m. Test agreement in direction and speed
between the two levels. At f7ad91c replace agreement with a ramp
over 25–75% predicted exceedance probability. Compare the general
classifier with classifiers trained where raw speed exceeded 4 m/s.
Each cell gives equal-site valley hourly MAE in m/s and pooled
hits / false alarms. Years 2019 and 2023 were previously examined.

| Point variant | 2020 | 2019 | 2023 |
|---|---:|---:|---:|
| Original | 1.0521 · 52/248 | 1.1195 · 90/341 | 1.0349 · 46/257 |
| Four additional predictors | 1.0586 · 57/226 | 1.1304 · 90/294 | 1.0407 · 51/239 |
| Aligned winds | 1.0754 · 217/710 | 1.1600 · 354/1282 | 1.0775 · 217/1018 |
| No alignment requirement | 1.1685 · 578/2488 | 1.3134 · 1234/4059 | 1.2185 · 702/3574 |
| General classifier | 1.0617 · 161/494 | 1.1384 · 198/867 | 1.0508 · 90/683 |
| Fast subset | 1.0621 · 154/519 | 1.1401 · 233/921 | 1.0528 · 110/711 |
| Fast subset with both levels | 1.0604 · 157/499 | 1.1384 · 244/896 | 1.0516 · 120/697 |

The aligned rule gained 104 hits with 11 extra false alarms at
Mattmark in 2019. At the 11 sites outside the pair it gained 97
with 839 extra false alarms. In 2023 the corresponding gains were
95/5 and 58/689. Retain the original model and all evaluation sites.

### Do the two partner masts see a persistent wind axis?

Compare hourly archive directions directly against model bearings.
Keep these results separate from vector averages of six ten-minute
pairs at the SwissMetNet holdouts. The installations listed for all
three years are Mattmark dam (10 m, 2,200 m elevation) and Flüela
Hospiz (6.5 m, 2,390 m). An hourly report does not resolve the flow
across a 250 m cell. We do not adjust mast height or use either site's
reports as predictors.

On 8–9 January 2019 the ten-minute query returned 277 records at
Mattmark and none at Flüela. Mattmark's available-sample hourly
means agreed with the reference within 0.051 m/s. The hourly query
returned all 144 records including the control Buffalora. These
records repeated exactly in the annual retrieval. For all three years
the archive speeds matched the original eligible targets at all three
sites within 2e−6 m/s. Twelve strong reports had no direction. Keep
them in speed scores. This checks data handling, not instrument accuracy.

At fb4919c double the meteorological angles, take the circular mean
then halve to estimate a two-way axis. For an exploratory transfer
test freeze the axis from strong reports after the first ten days of
2019. Count directions within 22.5° of either end of that axis.
The last column uses REA-L at the station on the same hours.

| Site | Year | Strong with direction | Year's own axis | Observed along fixed axis | REA-L along fixed axis |
|---|---:|---:|---:|---:|---:|
| Mattmark | 2019 | 1,417 | 162.7° | 1,368 | 782 |
| Mattmark | 2020 | 1,178 | 161.5° | 1,081 | 519 |
| Mattmark | 2023 | 1,376 | 162.4° | 1,330 | 598 |
| Flüela | 2019 | 441 | 128.6° | 346 | 272 |
| Flüela | 2020 | 396 | 139.8° | 288 | 276 |
| Flüela | 2023 | 213 | 151.7° | 116 | 135 |

At Mattmark, 3,779/3,971 strong directions follow 162.8°/342.8°
versus 1,899/3,971 for REA-L. The axis also captures most moderate
winds. Alignment alone cannot predict strong flow. At Flüela, the
2019 axis (127.4°/307.4°) transfers less well. The 2019 counts include
the fitting period.

At c6a35ae compare observed speeds ≥2.5 m/s with REA-L ≥1 m/s.
Within each month match by 30° REA-L sector, REA-L speed class
(edges 1, 2.5, 5 and 8 m/s) and observed class (≤8 or >8).
Weight each shared cell by the smaller count in the two years.
This controls some sampling differences and does not pair exact storms.
For 2019 versus 2023, Mattmark shifted +0.85° (weight 2,917 across
11 months). Flüela shifted +14.87° (weight 2,232). All 12 monthly
contrasts at Flüela were positive, from +11.0° to +21.0°. The
2019 to 2020 shifts were +0.77° and +4.65° respectively. Station
codes were unchanged. Review instrument orientation and exposure
history before interpreting trends. Neither a hardware change nor
a climatic shift is established by this comparison.

For measured speed >8 m/s on the two national monthly samples,
compare average absolute bearing errors and mean speeds on hours
with directions for every method.

| Site and year | Hours | REA-L → projected error | Observed | Background → adjusted → projected speed (m/s) |
|---|---:|---:|---:|---:|
| Mattmark 2019 | 40 | 43.6° → 34.3° | 11.96 | 6.84 → 4.34 → 4.11 |
| Mattmark 2023 | 81 | 41.2° → 32.0° | 10.18 | 6.24 → 4.22 → 4.06 |
| Flüela 2019 | 12 | 75.0° → 94.6° | 9.44 | 2.70 → 2.42 → 2.31 |
| Flüela 2023 | 30 | 41.7° → 44.9° | 9.07 | 2.29 → 2.16 → 1.91 |

At Mattmark, better direction coexists with a large speed deficit
already present before the station adjustment. At Flüela, even the
direction result depends on the sample. In the separate January
window the projected error was 12.8° against 18.6° for REA-L on
22 strong hours. Retain both sites and report them separately.
Do not tune a correction to these holdouts.

### Are the strong valley winds a few hours early or late?

At da34dc6 use [the same annual point series](#station-predictions-over-whole-years)
and the actual hourly HICAR comparison in 2020. Count hours strictly
above 8 m/s at the 13 valley sites. For the three-hour allowance,
maximize one-to-one matches within ±3 hours at the same site, never
crossing a gap in valid reports. A single predicted hour can match
only one observed hour. For the unrestricted ceiling sum the smaller
of the two strong-hour counts at each site. Even perfect timing
cannot exceed that ceiling without changing the local frequency.
The last column instead selects each site's highest predicted
speeds in hindsight, using the **observed** number of strong reports.
It requires unavailable information and scores exact hours.

| Year and method | Observed | Hits | False alarms | Within 3 h | Ceiling at fixed frequency | Hits given observed counts |
|---|---:|---:|---:|---:|---:|---:|
| 2019 directional point | 2,410 | 90 | 341 | 119 | 146 | 1,384 |
| 2019 REA-L | 2,410 | 1,234 | 4,050 | 1,377 | 1,688 | 1,435 |
| 2020 directional point | 1,774 | 52 | 248 | 54 | 92 | 935 |
| 2020 HICAR | 1,774 | 119 | 692 | 126 | 131 | 935 |
| 2020 REA-L | 1,774 | 578 | 2,480 | 639 | 876 | 948 |
| 2023 directional point | 1,907 | 46 | 257 | 55 | 106 | 1,045 |
| 2023 REA-L | 1,907 | 702 | 3,569 | 808 | 1,083 | 993 |

Mattmark illustrates the importance of local calibration. In 2020
HICAR had 24 hits and one false alarm there against 1,179 observed
strong hours. It reached 25 hits with the timing allowance and 721
with the observed frequency. At Kesch it had one hit and 209 false
alarms. Even excluding Mattmark and Flüela Hospiz, the directional
model could match at most 82/552 valley hours in 2019 and 37/307 in
2023 by moving existing exceedances within each site. Observations
at the two exceptional sites alone cannot explain the full deficit.
These are model and instrument comparisons. They do not isolate
exposure, height or representativeness errors.

On the 24 projected 2019 days, the same timing test raised valley
hits from 1 to 2 out of 80. The remapped background went from 25
to 27, with 106 exact-hour false alarms. Matching respects breaks
between the sampled days. These are the actual 250 m cells.

### Does recent wind history help?

In 2019, 2020 and 2023 respectively, 1,654, 1,119 and 1,158 observed
valley hours above 8 m/s belonged to runs of at least six consecutive
strong reports. At 2aa809b extend the original 11 predictors with
two features each from the 10 m and level 71 REA-L vectors. Use the
mean vector length (average of hourly magnitudes) and the magnitude
of the mean vector divided by that first feature floored at 1 m/s.
Use the current and five preceding available consecutive hours,
resetting at calendar gaps. No observed speeds enter these additions.

Keep the same 400,000 training responses per fit, seven-day buffers
around each withheld development quarter and frozen 2020 fit for
transfer. All original point predictions and the new first-quarter
pilot reproduced exactly. Arrows show original and extended results.

| Year | Equal-site hourly MAE, m/s | MAE of site means, m/s | Valley hits | Valley false alarms |
|---|---:|---:|---:|---:|
| 2020 development | 1.054 → 1.050 | 0.552 → 0.550 | 52 → 54 | 248 → 230 |
| 2019 transfer | 1.124 → 1.120 | 0.569 → 0.561 | 90 → 95 | 341 → 383 |
| 2023 transfer | 1.086 → 1.084 | 0.570 → 0.563 | 46 → 48 | 257 → 288 |

All three paired 95% hourly MAE intervals included zero. The change
in the error of site means was clearer in 2019 (−0.009 m/s,
interval −0.018 to −0.001) than in 2023 (−0.007, −0.018 to +0.0005).
Mattmark hits stayed at zero in 2019 and six in 2023. Keep the
original candidate. Adding a six-hour dependency has little support
from these retrospective tests. No new projected fit was run.

### Estimating strong-wind probability directly

At c31ebb2 use a separate classifier for the chance that hourly
speed exceeds 8 m/s at a point. The [directional regression](#station-predictions-over-whole-years)
and projected wind stay fixed. Use identical 2020 calibration
draws and masks, replacing the residual fit by binary log loss
with no class weighting. Compare the first five predictors with
all eleven. Development holds out one quarter and seven days
either side, in addition to the station exclusions. Transfer
uses one fit on 400,000 examples (10,996 events) and the same
48 test sites in both years. These are retrospective comparisons.
The earlier limitations on the underlying MLWind model still apply.

The alternative probability estimates shift the original GP
distribution to the dated 75% GP / 25% REA-L blend or to the
directional speed, or use the earlier conditional location
and scale fit. For each entry the first number is mean Brier
score across sites and the second is mean absolute station
frequency error in percentage points. Compute annual frequencies
on matched reporting hours. Lower is better for both.

| Probability model | 2020 blocked | 2019 | 2023 |
|---|---:|---:|---:|
| Shift to blend | 0.02592 / 3.39 | 0.03281 / 3.91 | 0.02949 / 3.76 |
| Shift to directional speed | 0.02493 / 3.00 | 0.03133 / 3.49 | 0.02802 / 3.38 |
| Conditional distribution | 0.02447 / 2.54 | 0.03126 / 3.18 | 0.02757 / 2.97 |
| Direct, scalar predictors | 0.02453 / 2.24 | 0.03082 / 2.84 | 0.02726 / 2.58 |
| Direct, all predictors | 0.02438 / 2.22 | 0.03011 / 2.68 | 0.02685 / 2.44 |

Against the shifted blend, the full classifier reduced site
frequency error at 40 and 42 sites in 2019 and 2023. Changes
were −1.22 [−1.64, −0.87] and −1.32 [−1.68, −0.98] percentage
points. Brier changes were −0.00269 [−0.00621, −0.00023] and
−0.00264 [−0.00626, −0.00033]. Paired 95% intervals use 5,000
draws of 50 km tiles and seven-day blocks. Both metrics improve
against the shifted directional speed in both years. Intervals
against the conditional and scalar models include zero.

At af5528f the [10 km exclusion](#excluding-nearby-observations)
left 98 possible conditioning and 182 additional training sites.
Repeat training and inference with only these stations. Brier
scores were 0.03048 and 0.02693 versus 0.03301 and 0.02959 for
the equally restricted shifted blend. Site frequency error fell
from 3.96 to 2.87 and 3.80 to 2.54 percentage points. All four
paired intervals against this blend exclude zero.

**Remaining bias.** With the standard network the 2019 and
2023 sums of probabilities were 14,603 and 13,724 for 19,053
and 17,638 observed events. At high sites the sums were only
9,943 and 9,426 against 14,752 and 14,143. At Mattmark they
were 305 and 326 against 1,417 and 1,386. A 50% probability
threshold detected just 124 of 2,410 and 64 of 1,907 valley
events with 471 and 404 false alarms. This model improves some
point probability scores while substantially underestimating
exposed-site frequency. Keep it experimental. Test calibration
across exposure groups and network densities before considering
any gridded probability product or changes to the mean wind.

### Exposure, network composition and sensor height

Chasseral (CHA) and Piz Corvatsch (COV) account for **69% and
67%** of the net shortfall in strong-wind counts at 12 high-TPI
sites in 2019 and 2023. This uses observed counts minus summed
probabilities from the direct classifier above. These two sites
were identified after examining the errors. At COV the expected
count was 213 against 1,930 observed in 2019. The recorded mast
and roof heights there are 6.5 and 18.17 m. Chasseral is the
only high site in the 17-site non-rooftop 10 m subset.

At a623b4f the 2020 transfer training draw contained 26,551
reports from 24 high SwissMetNet sites and 97,416 from 94
high partner sites. Speeds above 8 m/s occurred in 12.5% and
4.6% respectively. The three high SwissMetNet evaluation sites
had a 29.0% rate in 2019 and 30.4% in 2023. Stations in each
network differ in terrain and instrumentation. These rates do
not establish a network effect.

[Repeat both the regression and the classifier](README.md#exposure-and-reporting-sensitivity)
on the same 400,000 draws per fit. Retain the calendar and site
exclusions. Each alternative changes one aspect of the original
fit. Give each sampled station equal total weight, or give the two
networks equal weight within each of the three TPI classes while
preserving class totals. Alternatively add the minimum, maximum
and mean of the 32 horizon angles and the fraction below horizontal,
or add the recorded mast and roof heights. Evaluate the height fit
twice, once with recorded metadata and once with a 10 m non-rooftop
setting everywhere. The former is a station diagnostic only.

At f27be6d, both original predictions matched exactly across all
years and exclusion tests. Each cell below gives equal-site speed
MAE / MAE of station means in m/s across 48 held-out sites on
matched reports. These are point estimates before projection.

| Change | 2020 blocked | 2019 transfer | 2023 transfer |
|---|---:|---:|---:|
| Original directional fit | 1.054 / 0.552 | 1.124 / 0.569 | 1.086 / 0.570 |
| Equal station weights | 1.051 / 0.552 | 1.122 / 0.570 | 1.086 / 0.575 |
| Equal network weights within class | 1.050 / 0.539 | 1.135 / 0.577 | 1.091 / 0.561 |
| Absolute horizon features | 1.048 / 0.557 | 1.121 / 0.563 | 1.085 / 0.574 |
| Observed installation | 1.038 / 0.521 | 1.114 / 0.539 | 1.079 / 0.547 |
| Fixed 10 m | 1.080 / 0.567 | 1.158 / 0.587 | 1.119 / 0.574 |

Balancing the networks raised high-site expected counts from
9,943 to 10,908 and 9,426 to 10,311 against 14,752 and 14,143
observed. Across all stations the Brier score rose from 0.03011
to 0.03058 and 0.02685 to 0.02711. Thresholding the corresponding
speed predictions added 251 and 156 hits but 1,013 and 606 false
alarms. None of the alternatives improved both Brier score and
station frequency MAE decisively against the original across
the two years.

**Standard 10 m masts.** At bd72c6c score only the 17 non-rooftop
10 m sites, with 144,577 and 146,034 transfer reports. The two
height predictions coincide here. The same metrics apply.

| Prediction | 2020 blocked | 2019 transfer | 2023 transfer |
|---|---:|---:|---:|
| Point REA-L | 1.086 / 0.591 | 1.134 / 0.561 | 1.126 / 0.569 |
| Point MLWind | 1.133 / 0.755 | 1.183 / 0.796 | 1.159 / 0.781 |
| Dated blend | 1.057 / 0.680 | 1.126 / 0.746 | 1.099 / 0.715 |
| HICAR 200 m | 1.111 / 0.890 | — | — |
| Original directional fit | 0.898 / 0.515 | 0.946 / 0.556 | 0.917 / 0.503 |
| Height fit at 10 m | 0.892 / 0.484 | 0.943 / 0.526 | 0.917 / 0.480 |

For the height fit the reduction in hourly MAE against the
dated blend was 0.182 m/s in each transfer year. Against
MLWind it was 0.240 and 0.242 m/s. Paired 95% intervals exclude
zero for these four comparisons. Changes in station mean MAE
against the original directional fit were −0.030 [−0.077, +0.025]
and −0.023 [−0.071, +0.037] m/s. Use the same 5,000 draws of
50 km tiles and circular seven-day blocks. Excluding Chasseral
reversed the small hourly advantage to losses of 0.009 and
0.012 m/s. With the 10 km training and conditioning exclusion,
hourly MAE at the 17 masts increased by 0.010 and 0.012 m/s.
At the ten high sites other than CHA and COV the fixed setting
also increased hourly error, by 0.062 and 0.027 m/s with the
standard network. Keep the existing directional fit. The single
high standard mast cannot validate a general height adjustment.


### Can a pass be distinguished from a sheltered valley?

At 3fec7eb add six static features to the directional residual
model. From the station coordinates, sample the 250 m DEM along
32 rays. Calculate mean height relative to the local DEM along
each ray separately for 0.5–2 km and 2.25–8 km. At each scale
choose the opposing pair with the lowest higher side. Retain
that height, the absolute difference between sides and the
mean height across the perpendicular pair minus the mean along
the selected pair. These are straight-line exposure measures.
A separate fit adds only the existing model elevation difference.

Keep the original sample, predictors and tree settings. The
quarterly 2020 validation excludes the test quarter and seven
days on either side. The first quarter reproduced its pilot.
Both transfer years use the same 400,000 drawn reports from
8,590 hours in 2020. All original predictions were reproduced
exactly at the 48 withheld sites. These are point speeds before
projection. MAE averages the per-site errors equally. Errors
are in m/s. Events require observed speed above 8 m/s.

| Year | Predictors added | Hourly MAE | MAE of site means | Valley MAE | Valley hits / false alarms |
|---|---|---:|---:|---:|---:|
| 2020 | None | 1.054 | 0.552 | 1.052 | 52 / 248 |
| 2020 | Opposite slopes | 1.049 | 0.543 | 1.055 | 48 / 188 |
| 2020 | Elevation difference | 1.053 | 0.553 | 1.056 | 52 / 260 |
| 2019 | None | 1.124 | 0.569 | 1.120 | 90 / 341 |
| 2019 | Opposite slopes | 1.118 | 0.539 | 1.136 | 70 / 127 |
| 2019 | Elevation difference | 1.125 | 0.571 | 1.125 | 93 / 354 |
| 2023 | None | 1.086 | 0.570 | 1.035 | 46 / 257 |
| 2023 | Opposite slopes | 1.079 | 0.539 | 1.046 | 38 / 131 |
| 2023 | Elevation difference | 1.088 | 0.575 | 1.040 | 51 / 270 |

With opposite slopes, the changes in MAE of site means were
−0.030 [−0.072, +0.013] and −0.032 [−0.078, +0.011] m/s
in 2019 and 2023. Both paired 95% ranges include zero, as do
the hourly changes. The calculation resamples 50 km tiles and
seven-day blocks together 5,000 times. High-site hourly MAE
fell by 0.034 and 0.026 m/s, but MAE at the 17 non-rooftop
10 m sites rose by 0.014 and 0.012. Kesch alone accounted for
193 of 214 and 113 of 126 net reductions in valley false alarms.
At Mattmark hits stayed at zero of 1,417 events and six of 1,386.
Keep the original directional model for the projection trials.

**Matched annual means.** At 30fa2f3 use the [common calendar](qualification.md#are-mean-biases-persistent-across-independent-years)
for the two transfer years. Match each station by UTC month,
day and hour, require ≥90% joint availability in every month,
and retain the full December denominator. This selects 23 sites
and 199,838 paired hours per year. All entries are mean absolute
errors of site means or of the change between them in m/s.

| Point prediction | 2019 | 2023 | Change from 2019 to 2023 |
|---|---:|---:|---:|
| MLWind | 0.691 | 0.708 | 0.109 |
| REA-L at stations | 0.637 | 0.661 | 0.082 |
| Dated GP / REA-L blend | 0.671 | 0.681 | 0.095 |
| Original directional | 0.538 | 0.537 | 0.107 |
| Opposite slopes | 0.489 | 0.495 | 0.101 |
| Elevation difference | 0.532 | 0.533 | 0.106 |

Opposite slopes improved mean speed at 14 and 13 of 23 sites.
COV gained the most at 0.375 and 0.357 m/s. All three directional
variants retained the same sign of bias across years at 22 sites.
Mattmark, Kesch and Flüela Hospiz failed the joint coverage cut.
These point estimates cannot establish projected annual skill
or the accuracy of longer-term trends.

**Training coverage.** At 969b9b9 use all eligible calibration
rows, before subsampling. Rank the 389 training sites by Euclidean
distance from each test site in elevation, both TPI values and
the six new features, standardized by training standard deviations.
Pool eligible reports at the ten closest sites. The table gives
the percentage of observed hourly speeds over 8 m/s within
each REA-L 10 m speed band, lower edge included. Compare 2020
on identical calendar windows. The 2019 and 2023 rows use their
respective full transfer periods.

| Site or group | Reports in 6–10 m/s | 6–7 | 7–8 | 8–9 | 9–10 |
|---|---:|---:|---:|---:|---:|
| Mattmark terrain neighbours, 2020 | 1,960 | 13.4 | 35.9 | 51.3 | 72.6 |
| Mattmark, 2020 | 800 | 51.1 | 64.7 | 79.1 | 84.1 |
| Mattmark, 2019 | 1,144 | 47.0 | 64.7 | 71.8 | 84.1 |
| Mattmark, 2023 | 1,205 | 49.6 | 56.4 | 64.6 | 79.1 |
| Kesch terrain neighbours, 2020 | 9,163 | 0.2 | 0.2 | 0.7 | 1.3 |
| Kesch, 2020 | 1,197 | 0 | 0 | 0 | 0 |

None of Mattmark's ten closest terrain neighbours reached 2,000 m
in the DEM. One had no reports in these bands and Simplon-Dorf (SIM)
contributed 1,514 of the 1,960. Across all 21 training sites with
DEM elevation ≥2,000 m and TPI below −50 m, only 695 of 15,525
reports in these bands exceeded 8 m/s. At Mattmark alone the count
was 492 of 800 in 2020. Kesch had just one exceedance in 3,290
reports in these bands over the two transfer years.

This comparison conditions on the forcing, independently of the
observed event. It diagnoses a lack of similar responses in the
sample, without distinguishing unresolved flow, local exposure or
sensor effects. The ten neighbours describe the terrain sample.
The actual tree model uses many other stations and predictors.

### Does surface cover explain the missing strong winds?

Job 6037046 at 3f07f0e with HICAR 0294a983 used two pp-long CPUs
for 31 s. The merged 200 m input from 14 January 2020 contained
2021 WorldCover fractions. Terrain alone in 6037043 lacked the
glacier field. The merged grid matched the frozen comparison
topography, land mask, coordinates and glacier fractions. Retain
fractional coverage since 2,300,371 cells had multiple classes.
Hold this land cover fixed across weather years. It cannot describe
historical changes in glaciers, shorelines or vegetation.

At 16474b2 add the fractions of trees plus built-up area, water,
snow or ice, and bare or sparse vegetation to the directional
point regression. Use a 500 m disc around the terrain predictor
coordinates. For the next two variants also average over an annulus
from 500 m to 2 km. Compare an isotropic mean with upwind weights
proportional to the fourth power of the positive cosine of the
angle to the source direction. Interpolate between 16 directions
using the REA-L 10 m mean vector. Below 1 m/s blend linearly back
to the isotropic mean at calm. As for the horizon predictors,
ignore local grid convergence.

Repeat the 400,000-observation draws with identical tree settings
and exclusions. The original point series reproduced exactly for
all three years. The first withheld 2020 quarter reproduced in the
four-quarter run. The following errors in m/s give equal weight
to each reporting site. Each transfer-year cell gives hourly MAE,
followed by hits / false alarms above 8 m/s at the 13 valley sites.

| Predictor addition | 2020 blocked MAE | 2019 MAE and valley hits / false alarms | 2023 MAE and valley hits / false alarms |
|---|---:|---:|---:|
| None | 1.054 | 1.124, 90 / 341 | 1.086, 46 / 257 |
| Local disc | 1.057 | 1.131, 88 / 359 | 1.093, 46 / 269 |
| Disc and annulus | 1.059 | 1.132, 77 / 283 | 1.094, 36 / 220 |
| Disc and upwind annulus | 1.055 | 1.133, 86 / 306 | 1.095, 40 / 246 |

At Mattmark the upwind variant changed annual bias from −2.217 to
−2.462 m/s in 2019 and −1.867 to −2.083 in 2023. Only the local
disc had a consistently positive lower bound for the overall hourly
MAE increase in both transfer years. The other paired 95% ranges
included zero. These features do not justify a new national solve.

### Where is training terrain poorly represented?

At ade2dd9 replay the frozen 2020 transfer draw to identify the
379 calibration sites actually sampled out of 389 available. Each
contributes one point in the space of 2 km TPI, 500 m TPI and
elevation. Divide each coordinate by its training standard deviation
(143.31, 28.55 and 926.35 m). For each site find the Euclidean
distance to its tenth nearest other site. The 90th percentile of
these distances is 0.68023. Map the distance of each Swiss 250 m
cell to its tenth training neighbour, divided by that reference.
The rule uses neither errors nor wind measurements to choose a
cutoff. The choice of variables and neighbourhood is exploratory.

The [LV95 raster](README.md#terrain-representation-and-uncertainty)
flags 102,562 of 660,634 centres (15.5%) above one. All 48
surveyed stations read back the expected cell value. Eight cells
were flagged. Six stations exceed the same threshold when scored
with instrument terrain instead. Use cell terrain to assess the
national field. Speed MAE weights sites equally. Coverage pools
reported hours and uses the original provisional 90% intervals.
Both years have 24 days and the same sites.

| Sites | 2019 MAE (m/s) | 2023 MAE (m/s) | 2019 coverage | 2023 coverage |
|---|---:|---:|---:|---:|
| Flagged (8) | 2.009 | 2.125 | 86.8% | 86.7% |
| Other (40) | 0.954 | 0.913 | 92.5% | 93.5% |
| High TPI, flagged (7) | 2.203 | 2.344 | 85.3% | 86.1% |
| High TPI, other (5) | 1.499 | 1.424 | 89.4% | 91.7% |

Much of this split coincides with prominent terrain. The high-site
comparison is small. The same geographic errors can recur with
different weather. Neither year independently replicates spatial
transfer to new sites. Mattmark and Flüela Hospiz had ratios 0.77
and 0.50, yet the model missed all 112 strong reports at those two
sites in the 2023 sample. Keep the raster as a description of
terrain representation. It cannot establish reliability at a
particular location or calibrate a prediction interval.

**Using the forcing as an additional upper limit.** At f926b5e
leave speed, direction and the lower bound unchanged. Increase
the upper limit to at least the smaller of the uncorrected REA-L
10 m speed and the remapped model-level background, rounded up to
0.005 m/s. These inputs share forcing. The change widened 196 and
167 intervals in 2019 and 2023, bringing an additional 4 and 6
observations inside. Strong valley coverage went from 18 to 20 of
80 reports and from 21 to 22 of 120. Using the background alone
included 53 and 57 additional strong reports across all terrain,
but widened 1,071 and 1,130 intervals. For each variant, including
the REA-L-only alternative, the overall paired 95% spatial interval
for the change in equal-site interval score included zero. Keep
the original limits provisional.

### Do typical REA-L winds identify exposed sites?

At 3032bb7 add three predictors to the directional point regression.
For each site take the root mean square (RMS) length of the hourly
REA-L 10 m vectors, its ratio to the corresponding level 71 RMS,
and the current 10 m scalar speed divided by the surface RMS.
The axis variant also uses the strength of the preferred surface
axis and the alignment of both current winds with it. Average the
cosine and sine of twice the wind angle with squared speed weights.
The length of that pair measures anisotropy. Dot the pair with
the current doubled-angle unit vector at each level, attenuating
by squared speed below 1 m/s. Opposite directions score equally.

Estimate each reference from 2020 training weather alone, including
REA-L at test coordinates. Hold out each 2020 quarter plus a week
on both sides for the development check. Both transfer years use
the same 8,590 training hours and 400,000 sampled reports. No
observations at the 48 test stations enter the fit. The original
predictions reproduced exactly, as did the first-quarter pilot.
These are station predictions before the 250 m projection.
The transfer years have been examined repeatedly during research.

| Year | Added predictors | Hourly MAE | MAE of site means | Valley MAE | Valley hits / false alarms |
|---|---|---:|---:|---:|---:|
| 2020 | None | 1.054 | 0.552 | 1.052 | 52 / 248 |
| 2020 | Scale | 1.049 | 0.530 | 1.074 | 42 / 231 |
| 2020 | Scale and axis | 1.047 | 0.533 | 1.071 | 43 / 172 |
| 2019 | None | 1.124 | 0.569 | 1.120 | 90 / 341 |
| 2019 | Scale | 1.118 | 0.536 | 1.146 | 68 / 244 |
| 2019 | Scale and axis | 1.121 | 0.545 | 1.144 | 66 / 275 |
| 2023 | None | 1.086 | 0.570 | 1.035 | 46 / 257 |
| 2023 | Scale | 1.082 | 0.544 | 1.057 | 40 / 197 |
| 2023 | Scale and axis | 1.083 | 0.548 | 1.053 | 43 / 216 |

All errors use equal site weights and m/s. Use available hours per
site here. For scale alone, the 48-site changes in MAE of means
were −0.033 [−0.071, +0.004] and −0.027 [−0.067, +0.008] m/s in
2019 and 2023. All hourly and mean changes include zero under the
same paired 50 km and seven-day resampling as the terrain test.

**Influence of two peaks.** The 4e88457 sensitivity check selected
Chasseral and Pilatus after inspecting the results. Scale alone
added 682 and 743 hits above 8 m/s there in 2019 and 2023, with
238 and 304 additional false alarms. The other 46 sites lost 118
and 114 hits, avoided 200 and 199 false alarms and had slightly
higher hourly MAE in both years. Ranking hours with the true event
count supplied separately at each site changed total hits across
48 sites by only +30 and −29. The extra threshold crossings at
two peaks give little evidence for better timing elsewhere.

**Matched means.** On the same 23 sites and 199,838 paired hours
per year as the pass test, scale alone reduced MAE of means from
0.538 to 0.472 in 2019 and 0.537 to 0.479 in 2023. Without the
two peaks the respective changes were 0.449 to 0.417 and 0.450
to 0.427. MAE of the change between years stayed at 0.107 across
all 23 sites. The calendar cut excludes Mattmark, Flüela Hospiz
and Kesch. Retain scale as a candidate for point climatology.
Keep the national pilot unchanged. Neither variant recovered
strong valley winds.

### Twenty reporting networks under fixed weather

At f27be6d, apply the 2005 reporting mask to 2020 inputs and
repeat the four held-out quarters. Only the GP conditioning
changes. The original directional fit reproduces the dense
reference. Hourly MAE across 402,681 matched reports rises
from 1.054 to 1.074 m/s with the early mask. Site mean MAE
rises from 0.552 to 0.565 m/s. The high-site expected count
falls from 7,783 to 7,746 for 12,023 observed strong winds.
Network density alone explains little of this shortfall.

Use all 8,758 modelled hours per site for the following
comparisons, regardless of target reporting. The mean absolute
change in annual speed at 48 sites is 0.0245 m/s. Ricken
(MMRIC) is the only site above 0.1 m/s in absolute value.
Its metadata record a 2 m mast and 13 m roof height.

At 3346016, toggle Ebnat-Kappel (EBK), the nearest conditioning
station at 4.73 km. Its first available archive interval ends
at 00 UTC on 2 July 2010. Use its 8,729 available reports in
the fixed weather year. Verify both reference predictions
exactly, then compare with and without EBK. On the 29 hours
without a report, each pair remains identical. Means cover
all eligible hours. MAE uses Ricken's reporting hours only.

| Conditioning | Ricken mean (m/s) | Hourly MAE (m/s) |
|---|---:|---:|
| 2020 | 1.9892 | 1.218 |
| 2020 without EBK | 2.2585 | 1.434 |
| 2005 mask | 2.2651 | 1.439 |
| 2005 mask plus EBK | 1.9894 | 1.222 |

At 66493c0 verify every hourly presence flag against the 240
monthly station packages over 175,320 intervals. Repeat the
experiment with each year's actual presence flags intersected
with reporting stations in 2020. Match by UTC interval start,
omitting 29 February and the last two hours in every year.
No observations from another year enter the 2020 calculation.
Use the same 2020 quarter fits throughout. The 2005 mask uses
17–33 simultaneous reports against 109–120 in 2020.


For each site, measure the range across the 20 annual means
and the largest absolute change between adjacent masks. Fit a
linear slope against reporting year, scaled to ten years. Columns
are in m/s except the slope in m/s per decade. The first column
averages the absolute difference between each site's last and
first five-mask averages.

| Target | Mean absolute difference | Median range | Maximum range | Maximum step | Median absolute slope | Maximum absolute slope |
|---|---:|---:|---:|---:|---:|---:|
| GP | 0.0137 | 0.0125 | 0.2032 | 0.1180 | 0.0031 | 0.1193 |
| Dated blend | 0.0103 | 0.0094 | 0.1524 | 0.0885 | 0.0023 | 0.0895 |
| Directional | 0.0195 | 0.0167 | 0.2803 | 0.1503 | 0.0053 | 0.1645 |

Ricken has all three maxima for each method. Its directional
mean falls from 2.267 to 1.994 m/s between the first and last
five masks. EBK contributes in 4,178 hours in the 2010 replay
and 8,566 in 2011. The Ricken mean drops by 0.150 m/s between
those masks. Its fitted slope of −0.165 m/s per decade is the
only one above 0.05 in absolute value for this target. GRVIT
is the only other site with a range above 0.1 m/s (0.101).
These estimates measure sensitivity to changing station availability
under one year's weather. They cannot establish a historical wind
trend. Before using the series for trends, compare a fixed network
with the evolving network under multiple years of actual weather
and test whether the shifts persist in projected national fields.

### Reporting changes under different weather

[Repeat the network comparison](README.md#testing-network-adjustments-in-other-years)
at the 48 withheld points. Predictions precede the mass projection.
Keep the same 2020 calibration split as above. The 2019 and 2023
weather is independent of calibration, although both transfer
years have already been examined during development. These are
retrospective sensitivity tests.

**Constant membership.** Select the 19 of 121 conditioning stations
reporting for more than half of each of the 20 calendar years,
using availability only. At least 12 report in every archive hour.
Keep their actual gaps. At 19c7735 repeat the twenty-mask test above
under 2020 weather. The median range across masks falls from
0.01667 to 0.00028 m/s. The maximum falls from 0.28032 at Ricken
to 0.02655 at SLFEL2. Ricken's own range becomes 0.00099 m/s.
Nine sites originally exceeded a 0.05 m/s range, none now do.
This stabilizes membership at a cost in hourly skill.

**Transfer.** At 052f5f9 with HICAR 0294a983, Balfrin pp-long
pilot 6036341 used 120 hours in 2019 and 118 in 2023. The
annual job 6036343 reproduced every pilot value and report count
exactly. They used four CPUs for 45 and 117 s respectively, for
point replays only. The annual job checked the original GP predictions
to 1e−8 m/s on all 8,760 and 8,758 eligible hours. Keep the final
two 2023 intervals excluded. With 2019 and 2023 weather respectively,
the actual network provided 112–120 and 106–121 reports per hour.
Restricting reports to those also available at the matching UTC
interval in 2005 leaves 17–33 and 16–33. Constant membership leaves
17–19 and 15–19. No observations from 2005 enter these estimates.

At d958877 the directional model reproduced both annual references
exactly. For each site, compute a multiplier from the ratio of mean
2020 predictions with the actual network to those under the 2005
reporting pattern, using all 8,758 model hours and quarter-specific
fits. Multiply each sparse hourly estimate in the two transfer years
by that same site factor. This uses no target observations. The
shift column measures the mean absolute difference of site means
against the actual network over **all model hours**. MAEs use only
hours with verification observations, 396,835 and 396,519 reports,
giving equal weight to each site. All speeds are in m/s.

| Weather | Network | Shift | Hourly MAE | MAE of means | Hits >8 m/s | False alarms |
|---|---|---:|---:|---:|---:|---:|
| 2019 | Actual | 0 | 1.124 | 0.569 | 5,683 | 1,972 |
| 2019 | Fixed 19 | 0.0312 | 1.145 | 0.583 | 5,367 | 1,792 |
| 2019 | 2005 | 0.0289 | 1.144 | 0.582 | 5,414 | 1,801 |
| 2019 | 2005 adjusted | 0.0068 | 1.139 | 0.571 | 5,438 | 1,802 |
| 2023 | Actual | 0 | 1.086 | 0.570 | 5,243 | 1,714 |
| 2023 | Fixed 19 | 0.0275 | 1.105 | 0.575 | 5,069 | 1,553 |
| 2023 | 2005 | 0.0257 | 1.104 | 0.575 | 5,096 | 1,569 |
| 2023 | 2005 adjusted | 0.0076 | 1.102 | 0.574 | 5,088 | 1,567 |

The fixed network increases hourly MAE by 0.021 [0.010, 0.034]
and 0.018 [0.009, 0.030] m/s. Valley hits fall from 90 to 57 and
46 to 35. Removing EBK alone from the actual network raises
Ricken's all-hour mean by 0.299 and 0.248 m/s. Under the 2005
pattern the Ricken shifts are +0.306 and +0.261 m/s. The multiplier
reduces these to +0.023 and −0.031. No adjusted site shifts by more
than 0.052 m/s. Agreement with the denser model can still increase
error against observations.

**Observed changes.** At 626e65f compare 2023 minus 2019 means
on matched UTC hours at each station. Of 376,654 paired reports
at 48 sites, 199,838 are at 23 sites with at least 90% paired
coverage in every month. Simulate network growth by imposing
2005 availability in 2019 only. The adjusted case applies the
2020 multiplier to that sparse year. Each cell gives MAE of
changes in m/s. The final rows use the original point baselines.

| Network or method | All 48 | Monthly coverage subset |
|---|---:|---:|
| Actual each year | 0.1575 | 0.1069 |
| Simulated expansion | 0.1736 | 0.1146 |
| Adjusted expansion | 0.1619 | 0.1105 |
| Fixed 19 both years | 0.1608 | 0.1106 |
| Point MLWind | 0.1530 | 0.1090 |
| Dated blend | 0.1551 | 0.0948 |
| Point REA-L | 0.1688 | 0.0822 |
| No change | 0.2149 | 0.1651 |

Relative to simulated expansion, adjustment improves 28 of 48
sites. The MAE difference is −0.0118 [−0.0277, −0.0007] m/s.
Omitting Ricken gives −0.0048 [−0.0121, +0.0024]. The monthly
coverage subset gives −0.0041 [−0.0117, +0.0024]. All intervals
use 5,000 paired draws of 50 km tiles and circular seven-day blocks
with the same calendar draws for both years. These quantify sampling
sensitivity conditional on the two years. Ricken has only 5,778
paired hours. Its observed change was +0.371 m/s against −0.482
under simulated expansion, −0.144 after adjustment and −0.147
using actual networks. The adjustment leaves the sign error intact.

Retain actual reports for hourly analysis. Use the fixed network
as a sensitivity control. Test these network effects on projected
grid winds before applying any adjustment or interpreting trends.
A point multiplier alone cannot establish a physically consistent
vector adjustment or homogeneous climate series.

### Station availability after mass projection

[Replay the bounded directional candidate](README.md#network-changes-through-mass-projection)
at 3a23a4d with HICAR 0294a983. Keep each hour's weather,
terrain, 24 levels, wind endpoints, calibration, 75% update
and pressure solver fixed. Limit the conditioning observations
to those available at matching 2005 UTC intervals, or use
the fixed 19 stations from the annual comparison. Keep actual
gaps in both cases. Compare with the retained full network on
the same grid. No site-specific multiplier is applied.

The pilot on 9 January 2019, 01–02 UTC, reproduced both original
statistical targets across the whole grid, all three projected
wind fields and the maximum mass residual exactly. Job 6036360
took 216 s on eight pp-long CPUs. For the 2005 pattern Ricken
changed by +0.321 m/s immediately before projection and +0.323
afterwards. The corresponding changes for fixed membership
were +0.308 and +0.310. In this hour there were 119, 21 and 19
reports in the actual, 2005 and fixed cases.

In each four-hour replay, verify input hashes against the original
day. Recalculate both restricted networks, reuse the verified
actual-network targets and winds, and repeat the pilot hour as
part of the first window. At e26aaba check the station cells,
envelopes and counts against the independent national readbacks
and annual point masks. At 1570492 compare each station-hour
with its point counterpart. The 48 test stations remain excluded.

These retrospective windows are unusually sensitive. For each
window, rank the average absolute point speed change under the
2005 reporting pattern across the 48 sites against all 365
windows with the same UTC start time in that year. The ranks
are at the 94.5th, 75.9th and 83.3rd percentiles respectively.
The test measures a physical response under selected conditions.
It cannot establish annual bias or trend homogeneity.

The repeated pilot matched all extracted fields and national
diagnostics exactly. Count it once. The three windows used eight
pp-long CPUs each. Including the pilot, these experiments took
2.89 allocated CPU-hours with prepared inputs. They compare
networks and do not measure production throughput. The largest
absolute flux residual was 1.24e−13 kg m⁻² s⁻¹ or less.

| UTC start | Job | Job s | Reports actual / 2005 / fixed | Ricken before → after (m/s) |
|---|---:|---:|---|---:|
| 2019-01-09 00 | 6036364 | 384 | 119 / 21 / 19 | +0.333 → +0.335 |
| 2019-07-07 10 | 6036365 | 381 | 119 / 20 / 19 | +0.258 → +0.256 |
| 2023-01-01 00 | 6036366 | 318 | 119–120 / 20–21 / 19 | +0.163 → +0.154 |

Ricken values are signed changes for the 2005 pattern relative
to actual availability. The following grid values are mean
**absolute** changes in m/s over 16,464,000 cell-hours. Use
the 1,372,000 cells with full support, including cells outside
the Swiss border. The pre-projection operator applies the
bounded update with endpoint scaling, calm damping, depth
decay, interpolation and rotation. Both projected winds use
the original mass solver.

| Stage | 2005 pattern | Fixed 19 |
|---|---:|---:|
| Interpolated GP | 0.08240 | 0.08258 |
| Directional target | 0.09217 | 0.09237 |
| Bounded target | 0.09486 | 0.09505 |
| Adjusted before projection | 0.06956 | 0.06970 |
| After projection | 0.06839 | 0.06854 |

Projection reduced the mean absolute sensitivity by only 1.7%
for the 2005 pattern. It fell from 0.05362 to 0.05017 in valleys
and rose from 0.03910 to 0.03954 at high-TPI cells. The final
signed change across the full interior was −0.00849 m/s and the
mean vector difference was 0.06692 m/s. Of the 275,055 cell-hours
above 8 m/s in the actual simulation, 18,780 moved below or onto
the threshold and 2,426 other cell-hours moved above. These are
model differences. Verification requires observations.

At all 48 station cells over all 12 hours, the 2005 pattern
changed speed by 0.08276 m/s before and 0.08162 m/s after
projection in mean absolute terms. The mean absolute difference
between the signed changes was 0.00440 m/s. All 145 changes
at least 0.1 m/s in magnitude retained their sign. The mean
absolute wind direction difference between runs was 0.088°
over 531 pairs with both vector magnitudes at least 1 m/s.

**Verification.** Use 538 matched speed reports with equal
weight per reporting site. Vector errors are pooled. Direction
errors use 201 observations of speed at least 1 m/s with valid
vectors. At 82f6c27 the blend uses 1 km REA-L directions, as in
the original controls. These windows have no HICAR overlap.

| Method | Speed MAE (m/s) | Vector error (m/s) | Direction MAE (°) | Hits above 8 m/s out of 44 | False alarms |
|---|---:|---:|---:|---:|---:|
| Actual network | 1.610 | 2.369 | 35.979 | 9 | 11 |
| 2005 pattern | 1.628 | 2.375 | 35.982 | 10 | 11 |
| Fixed 19 | 1.627 | 2.373 | 35.982 | 10 | 11 |
| Grid blend | 1.699 | 2.634 | 37.664 | 8 | 8 |
| Point MLWind | 1.526 | — | — | 11 | 7 |
| Grid REA-L | 2.471 | 2.816 | 37.664 | 25 | 67 |

Actual availability gave the lowest hourly MAE of the three
network options in each window. All three missed all 13 strong
valley observations. Their experimental 90% limits covered 489,
492 and 492 of 538 observations respectively. Each covered
only 26 of 44 strong observations, with all 18 misses above
the upper limit. Keep the actual network. Test adjustments
upstream of projection against same-weather dense controls
before applying them to historical winds.

### A national day at minimum historical support

The [calendar check](README.md#day-with-the-fewest-reporting-stations)
found one hour ending at 04 UTC on 24 July 2005 with only 17
reports in the 121-site conditioning network. The other 23 hours
had 18. Keep the frozen directional model, actual dated reports
and identical exclusions. This stress test selected on availability
is separate from the random samples. At 727a1ca job 6036876 used
535 s on eight pp-long CPUs. Reader 588f697 job 6036877 used 164 s
on four, or 1.37 allocated CPU-hours combined. HICAR pin 0294a983.
The daily pair used 488,262,421 bytes. Peak mass residual was
7.03 × 10⁻¹⁴ kg m⁻² s⁻¹ or less. The independent reader verified
the two packed bounds across the grid, checked speed and vectors
and reproduced the station targets within 4.77 × 10⁻⁷ m/s.

At b5f05bf, scored at a51bb9f, all 96 corrected observations from
the four available SwissMetNet sites matched the dated installation
and grid cell. Entries are speed MAE in m/s, signed projected bias
and counts within the nominal 90% limits.

| Site | Height | REA-L | Grid blend | Remapped | After station update | Projected | Bias | Within |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BRL | 10 m | 0.668 | 0.899 | 0.606 | 0.796 | 0.788 | +0.278 | 21/24 |
| BUF | 15 m | 0.661 | 1.332 | 0.454 | 0.909 | 0.862 | +0.829 | 21/24 |
| GRE | 10 m | 0.579 | 0.669 | 0.478 | 0.470 | 0.468 | −0.010 | 24/24 |
| SCM | 10 m | 0.591 | 0.760 | 0.572 | 0.572 | 0.571 | −0.076 | 23/24 |
| All | mixed | 0.625 | 0.915 | 0.528 | 0.687 | 0.672 | +0.255 | 89/96 |
| Standard | 10 m | 0.613 | 0.776 | 0.552 | 0.613 | 0.609 | +0.064 | 68/72 |

The adjustment increased MAE particularly at BUF. Even at standard
masts, the remapped background had the smallest MAE. At the minimum
hour the hybrid overpredicted all four reports by an average of
0.650 m/s. The largest measured speed over the day was 5.1 m/s.
This verifies execution with sparse inputs. The small calm sample
cannot establish an early-archive skill ranking or strong-wind
performance. Only scalar observations were available for this test.

### Speed uncertainty when station reports are missing

At fb73a88 and 3db9747 with HICAR 0294a983, [retain the GP moments](README.md#uncertainty-with-missing-reports)
for the same four network experiments. CPU pilot 6036869 (238 hours)
and annual replay 6036870 (17,518 hours) reproduced the speeds and
report counts from 6036343 exactly. The original uncalibrated limits
matched to 1e−8 m/s. Use the frozen expanded 2020 calibration and
envelope of the corrected interval and its translation to the directional
**point** estimate. The table pools valid reports at 48 excluded stations.
The 2005 mask removes reports from each year's actual weather. No 2005
wind values enter the comparison.

| Year | Network | Reports | 90% coverage | Mean width (m/s) | Coverage above 8 m/s | Strong valley coverage |
|---|---|---:|---:|---:|---:|---:|
| 2019 | Actual | 396,835 | 91.66% | 4.924 | 70.50% | 36.39% |
| 2019 | 2005 mask | 396,835 | 91.25% | 4.967 | 70.06% | 35.68% |
| 2023 | Actual | 396,519 | 92.01% | 4.921 | 72.49% | 25.01% |
| 2023 | 2005 mask | 396,519 | 91.77% | 4.968 | 72.24% | 24.44% |

In 5,000 paired draws of 50 km tiles and seven-day blocks, the 95%
ranges for overall coverage changes included zero in both years.
The interval score (width plus 20 times the distance outside, lower
is better) rose by 0.056 [0.022, 0.104] and 0.044 [0.011, 0.086] m/s.
Fixing the network at 19 sites also raised the score by 0.060 and
0.046 m/s. At Ricken alone the 2005 mask lowered coverage from 81.44%
to 74.39% and from 97.33% to 95.15%. Report local sensitivity separately.

The strong valley subsets contain 2,410 and 1,907 reports. Selecting
on observed speed changes the expected coverage. The low fractions
describe missed events and do not by themselves test nominal calibration.
Even with current reports, 1,533 and 1,430 strong valley observations
exceeded the upper limit. Thinning added only 17 and 11 net upper misses.
Sparse conditioning alone cannot explain the strong-wind deficit.
These replays do not measure uncertainty after projection.

### Spatial transfer of the reporting adjustment

At 388b68e the [2020 atlas](README.md#spatial-reporting-adjustment)
reproduced the 48 reference sites in both networks for a pilot
of 24 hours per quarter and then all 8,758 paired hours. GP
tolerance was 1e−8 m/s and directional speeds matched exactly.
The 489 calibration locations within the terrain grid exclude
all 48 evaluation sites. The 121 potential reporters remain
in the calibration set. The other 368 locations determined
the tuning score by leave-one-out prediction.

At 85be27b fit the log ratios of actual to sparse annual
estimates for both speed targets. Of 108 Gaussian kernel fits,
the lowest directional mean absolute shift in tuning was 0.00826
versus 0.01799 m/s without adjustment. The selected fit used
east, north and elevation scales of 10.93 km, 6.11 km and 231 m,
a diagonal term of 0.25 and no topographic position terms.
Final predictions were clipped to the training range and revert
toward unity far from anchors. Directional factors at the 48
sites ranged from 0.870 to 1.048. No verification observations
entered the fit. These sites have been used in development.

| Weather | Mean absolute shift from actual availability, before → after | Hourly MAE, before → after | Annual mean MAE, before → after | Hits above 8 m/s, before → after |
|---|---:|---:|---:|---:|
| 2019 | 0.02889 → 0.01006 | 1.14372 → 1.13917 | 0.58170 → 0.57245 | 5,414 → 5,402 |
| 2023 | 0.02572 → 0.01179 | 1.10437 → 1.10254 | 0.57473 → 0.57697 | 5,096 → 5,057 |

Speeds are in m/s. As in the direct multiplier trial, shifts
use all model hours. Errors use the same 396,835 and 396,519
paired reports and equal site weights. Even excluding Ricken
the shifts fell from 0.02299 to 0.01020 and 0.02071 to 0.01096.
No remaining absolute shift exceeded 0.1 m/s. Ricken changed
from +0.306 to +0.003 and +0.261 to −0.051 m/s.

For annual mean MAE the 95% paired intervals for the change
were [−0.0262, +0.0026] and [−0.0055, +0.0128] m/s using
5,000 resamples of 18 spatial tiles and seven-day blocks.
False alarms increased by four and two. The adjustment reduces
sensitivity to observing network changes but has no clear
annual accuracy benefit. Retain available reports. Keep this
point experiment out of the production stream pending evidence
of better observed skill. The 2005 mask was imposed on later
weather. Actual 2005 performance, projected winds and trend
fidelity remain untested for this adjustment.

## Which stations account for the strong winds?

At 0714140 the 13 valley sites split into five at station elevation
≥2,000 m and eight below. For the five upper sites the calibrated point
model's hourly MAE exceeded that of the dated blend in each year.
Two stations, Mattmark dam (VSMAD, 10 m mast) and Flüela Hospiz
(SLFFLU, 6.5 m), account for most events in this group.

| Year | All valley events | VSMAD events / hits | SLFFLU events / hits | Combined share | SLFKE2 events / expected |
|---|---:|---:|---:|---:|---:|
| 2019 | 2,410 | 1,417 / 0 | 441 / 51 | 77% | 8 / 816 |
| 2020 | 1,774 | 1,179 / 0 | 396 / 45 | 89% | 1 / 623 |
| 2023 | 1,907 | 1,386 / 4 | 214 / 39 | 84% | 0 / 776 |

Hits threshold the calibrated mean. Expected counts sum exceedance
probabilities on reported hours. Kesch (SLFKE2) shows the opposite
frequency error to Mattmark. These differences do not identify the
cause. Site exposure, height, unresolved terrain and measurement
effects remain confounded.

At dbaf275, rank each site's hours by exceedance probability and
select as many as the rounded sum of probabilities over all eligible
hours, without using the target reporting mask. In 2019 this changed
valley hits / false alarms from 118 / 614 to 637 / 2,174. In 2023 it
changed 55 / 422 to 429 / 2,256. Even supplying the observed count and
reporting mask in hindsight only recovered 1,359 and 1,012 hits by
probability rank. Ranking REA-L speed with the same hindsight gave
1,435 and 993. Both site frequency and timing need work. The hindsight
test cannot supply production winds.

## Extending calibration without extending the historical network

Keep the same dated network of 121 possible contemporaneous reports.
At 689e7db predict 268 further Swiss sites as calibration targets.
All were outside the conditioning and exclusion lists. The 48-hour
pilot matched exactly in the 2020 replay. There were 2,068,816 usable
additional residuals at 259 active sites. Only one original context cell
had DEM elevation ≥2,000 m and TPI below −50 m. Of 20 such additional
cells, 19 reported 162,923 values and none had a 10 m mast. DEM
elevation here differs from the station metadata criterion above.

At 958211d and 9dd1e2a hold out each 2020 quarter plus a seven-day
margin. Compare the original deletion calibration, its expansion and a
subset of the combined sample restricted to non-rooftop 10 m masts
(115 active, 983,032 reports). At 93be8a6 train once for transfer,
dropping the first 2020 week. This gives 1,026,064, 3,055,433 and
964,385 residuals respectively. Reproduce the original calibration and
all retained point predictions, bounds and event probabilities exactly
before scoring alternatives. No projection enters this comparison.

| Year | Calibration | Hourly MAE | MAE of site means | Bias at 17 standard masts | High-site bias | Hits / false alarms | 90% coverage |
|---|---|---:|---:|---:|---:|---|---:|
| 2020 | Original | 1.116 | 0.610 | −0.014 | −0.154 | 5,662 / 2,864 | 86.3% |
| 2020 | Expanded | 1.076 | 0.570 | −0.153 | −0.515 | 4,659 / 1,707 | 89.6% |
| 2020 | Standard | 1.097 | 0.592 | −0.100 | −0.354 | 4,623 / 1,723 | 86.4% |
| 2019 | Original | 1.209 | 0.660 | +0.013 | −0.063 | 7,216 / 4,925 | 85.3% |
| 2019 | Expanded | 1.162 | 0.605 | −0.143 | −0.487 | 5,775 / 2,574 | 89.0% |
| 2019 | Standard | 1.185 | 0.639 | −0.077 | −0.302 | 5,979 / 3,122 | 85.5% |
| 2023 | Original | 1.163 | 0.633 | +0.051 | −0.123 | 6,890 / 4,109 | 86.4% |
| 2023 | Expanded | 1.115 | 0.586 | −0.108 | −0.538 | 5,424 / 2,143 | 89.8% |
| 2023 | Standard | 1.140 | 0.613 | −0.042 | −0.359 | 5,655 / 2,549 | 86.6% |

Expanded minus original hourly MAE was −0.039 [−0.063, −0.012] in
2020, −0.047 [−0.075, −0.015] in 2019 and −0.047 [−0.073, −0.016]
in 2023. Respectively 34, 35 and 36 of 48 sites improved. Paired
95% intervals use 5,000 joint draws of spatial tiles and circular
seven-day blocks. For the MAE of annual means, Brier score and
interval score all three intervals include zero. Event critical
success fell from 0.301 to 0.267 in 2019 and 0.317 to 0.274 in 2023.
Do not replace the central estimate on aggregate MAE alone.

For context, on the same 402,681 development pairs in 2020, hourly
MAE / MAE of station means was 1.367 / 0.906 for HICAR at 200 m,
1.201 / 0.743 for full-network point MLWind and 1.183 / 0.735 for
the dated point blend. Original calibrated point minus HICAR was
−0.251 [−0.387, −0.118] and −0.296 [−0.474, −0.097]. The comparison
excludes leap day by interval start and the last two hours. HICAR
and MLWind reproduce both daily controls. The statistical methods
use other observations at the valid time. These results cannot
establish annual skill for projected winds or unobserved terrain.

## Can the extra observations help quantify uncertainty?

At cf50617 and ed05abe retain the original projected speed H.
For each station cell, use the grid TPI and grid REA-L speed
to evaluate the corresponding 2020 calibration table. The
development days use the excluded-quarter fits. Other years use
the fixed transfer fits. Verify the GP mean against the archived
grid and all 48 station indices against the daily replays.
Apply the fit to the latent mean and standard deviation. Convert
back to physical speed to obtain mean C and percentiles L and U
at 5% and 95%.

The translated interval adds H − C to both bounds and clips at zero.
The envelope takes the lower of the original and translated lower
bounds and the higher of the two upper bounds. It accounts for the
displacement by the projected wind and always contains H. This is
a heuristic interval evaluated against a 90% target. It has no
coverage guarantee. Compare with the original GP shifted to H and
the symmetric leave-one-out (LOO) interval where archived.
Pool reports and score width plus 20 times the distance outside
the interval in m/s. Smaller scores are better.

| Sample | Pairs | Original shifted coverage | Expanded shifted coverage | Expanded envelope coverage | Envelope width | Score, original → envelope |
|---|---:|---:|---:|---:|---:|---:|
| 11 Feb 2020 | 1,145 | 70.9% | 73.4% | 86.1% | 9.17 | 19.60 → 12.98 |
| 15 Jul 2020 | 1,123 | 94.6% | 84.7% | 93.4% | 4.43 | 5.43 → 4.73 |
| 1 Jan 2023 | 1,034 | 84.2% | 78.0% | 88.0% | 5.33 | 8.83 → 7.27 |
| Initial 16 days, 2019 | 17,358 | 85.4% | 80.9% | 90.3% | 5.17 | 8.88 → 6.93 |
| Three added days, 2019 | 3,296 | 88.0% | 81.6% | 91.6% | 5.33 | 7.47 → 6.27 |
| All 19 days, 2019 | 20,654 | 85.8% | 81.0% | 90.5% | 5.19 | 8.66 → 6.82 |

On the three new days alone, high-site coverage was 90.2% and
124/156 strong reports were inside the envelope. Over all 19 days,
the symmetric LOO interval covered 82.2% overall and 60.7% at high
sites. Its mean width was 4.07 and score 8.97. The expanded envelope
covered 84.3% at high sites and 92.7% in valleys. Of 1,079 observed
strong winds, 397 exceeded its upper bound. This last subset conditions
on the observed outcome, so its 63.2% inclusion is a tail diagnostic.
The improvement in aggregate score warrants testing the envelope on
more weather regimes. The [national replay](#national-uncertainty-files)
stores these limits separately. This comparison concerns speed only.

## Twelve days across four quarters

Run the third day of April, July and October 2019 with the existing
3 January control. Driver 5c4cefb used 27e992e for the solver and GP,
4e72e2b for station extraction, 34d20d2 for private publication and
HICAR 0294a983. Daily closure was below 10⁻¹³ kg m⁻² s⁻¹ for the
three new days. At dcc546d readback 6034987 checked all 19 published
days, 14 midnight joins and 65,664 sampled grid values in 73 s on two
CPUs. The SHA-256 of selection.json is
`59f0975401e31f2a8018cccb31439c9b721716184177863f5ac59d9c085531cb`.

At f6a1824 the three-day windows matched all fields on the original
eight days. The eight-day score files and paired sample were identical
byte for byte. The combined inventory reproduced all 28 fields of the
16-day control. The verification reader now handles the plan hash as a
scalar both before and after serialization. The interval reader
reproduced the combined station archive and all three score files.

| 2019 sample | Speed pairs | MLWind | Point blend | Gridded blend | Frozen hybrid | Hybrid hits / events | False alarms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Day 3 of each quarter | 4,345 | 1.320 | 1.330 | 1.440 | 1.360 | 90 / 264 | 56 |
| Days 1–3 of each quarter | 13,117 | 1.323 | 1.335 | 1.409 | 1.349 | 175 / 703 | 165 |
| All retained days | 20,654 | 1.318 | 1.314 | 1.388 | 1.337 | 241 / 1,079 | 237 |

MAEs use 48 withheld sites. The hybrid improved on the matched
gridded blend at 35 sites across the 12 days. Differences by
three-day window were −0.015, −0.111, −0.032 and −0.078 m/s
in calendar order. Point controls use a larger station network.
Over 12 days the 17 standard masts gave MAE 1.112 vs 1.176 for
the blend. High-site bias was −0.614 vs −0.968 m/s. The hybrid
detected 5/118 valley events with 42 false alarms versus 7/118
and 67 for the gridded blend.

| Sample | Vectors | Mean vector error, blend → hybrid | Direction MAE ≥1 m/s | Direction MAE ≥2.5 m/s |
|---|---:|---:|---:|---:|
| Day 3 of each quarter | 1,820 | 2.274 → 2.087 | 40.84° → 39.34° | 29.40° → 26.74° |
| Days 1–3 of each quarter | 5,466 | 2.181 → 2.005 | 40.72° → 40.32° | 29.61° → 28.60° |
| All retained days | 8,658 | 2.162 → 1.964 | 40.43° → 40.10° | 28.55° → 27.33° |

The 19 days cover 1–7 January, 31 March–3 April, 1–3 July,
1–3 October and 30–31 December. They include the 12 days above.
These five windows overrepresent winter. Only 8/167 strong valley
winds were detected with 67 false alarms. These are descriptive
scores. The 2019 reference year still lacks 346 days. The newer
calibrated and bounded projections have no role in this sample.

## Updated production estimate

Add these shared-CPU days to the [previous nine](qualification.md#shared-cpu-planning-sample).
All jobs finished on pp-short. Seconds are Slurm elapsed times. Each
new finish includes verification-specific work such as station extraction.

| UTC day | Weather job / s on 4 CPUs | Solve job / s on 8 CPUs | Verification finish job / s on 4 CPUs |
|---|---|---|---|
| 2019-04-03 | 6034893 / 434 | 6034894 / 950 | 6034895 / 95 |
| 2019-07-03 | 6034896 / 433 | 6034897 / 949 | 6034898 / 95 |
| 2019-10-03 | 6034899 / 430 | 6034900 / 956 | 6034901 / 82 |

Over 12 days, weather and inference averaged 431.1 s and the solve
averaged 1,017 s. Retain 53.5 s for a historical finish on four CPUs
using the two 2005 days. The resulting projection over 7,305 days is
3,499 + 16,509 + 434 ≈ **20,400 allocated shared CPU-hours and zero
GPU node-hours**. Serial elapsed time would be about 127 days before
queueing. The 23 full pilot days total 9,546,653,630 NetCDF bytes,
or about **3.03 TB** scaled to 20 years for speed and both components.

Allow about 16 GB scratch per active day. Keep separate budgets for
verification, optional interval fields, network preparation, exceptional
input recovery and sustained I/O. The 346 outstanding 2019 days alone
would need about 968 CPU-hours at the historical rate plus validation
and about 144 GB of NetCDF. These figures describe the frozen model.
Neither the remaining year nor full production has been submitted.

## National uncertainty files

The [reproduction procedure](README.md#national-uncertainty-files)
keeps the original speed and components fixed. At ce20bb2, replay
the original GP on the resolved predictor grid and apply the expanded
table. For 2020 exclude the evaluation quarter with its time margin.
Use the fixed transfer table otherwise. At each of 1,372,000 cells
with full station support, take the envelope of statistical and
translated bounds as above. The support mask describes the taper
at the domain boundary. It conveys no guarantee of nearby instruments.

Pack the lower bound down and the upper bound up to 0.005 m/s steps
using two unsigned 16-bit variables. Mask the rim with code 65535.
Each stored bound moves outward by at most one step relative to the
grid calculation. Independent site calculations use higher precision,
with a 0.00004 m/s allowance in the endpoint comparison. Restart
checks compare decoded values, axes, lag flags, station counts,
source identity, mask and digest. Test a renamed file with the ready
marker missing, mismatched inputs and corrupt markers locally.

| Day | One-hour job | Separate day job | Elapsed s, 4 CPUs | Eligible reports per hour | Paired observations | Coverage before → after packing | Packed mean width, m/s |
|---|---|---|---:|---|---:|---|---:|
| 2005-01-01 | 6034992 | 6034995 | 246 | 20–21 | 96 | 87.50 → 87.50% | 3.795 |
| 2019-01-01 | 6034993 | 6034996 | 374 | 117–119 | 1,046 | 91.01 → 91.11% | 5.194 |
| 2020-02-11 | 6034991 | 6034994 | 348 | 118–119 | 1,145 | 86.11 → 86.20% | 9.177 |

The full days reproduced all 37,651,200 original GP speeds each and
the packed pilot hour exactly, including the mask. Site reconstructions
at 2e33851 through 86e0fe4 use the earlier independent GP samples, with
four early masts and 48 later candidates. The first interval in 2005
had the expected replacement lag. That day tests operation under
sparse reporting. Its four sites give little evidence about the rest
of Switzerland. On 1 January 2019, 34 of 58 observed winds above 8 m/s
exceeded the upper bound even after packing. On 11 February 2020 the
corresponding count was 55 of 286. Interpret aggregate coverage
alongside the reliability limitations above.

The separate replays produced 72.87, 72.64 and 86.73 MB. Their
mean multiplied by 7,305 gives 565 GB for both limits or about
**3.60 TB** with the three 10 m wind variables. A separate pass
at the measured rate would add about 2,619 shared CPU-hours to
20,443 for the winds, approximately **23,100 shared CPU-hours,
zero GPU node-hours**. This includes rechecking input identities
and repeat publication to scratch. Archive readback, validation,
exceptional retries and long-run contention remain separate.
The estimate rests on three dates, including two January days.

### Sharing inference and recovering checkpoints

At f58bd66, compute the wind estimate and the calibration maps
in the same GP pass. Four float32 maps per hour need about 602 MB
of scratch per day, 452 MB more than the speed checkpoints alone.
The storm pilot 6035001 stopped after two hours by design. It
matched the overlapping hour of 6034991. Job 6035006 recovered
both hours and computed the remaining 22.

All three first attempts sealed 24 checkpoints and then failed
before publication. A local variable for the calibrated location
had overwritten the weather input used to save the lag flag.
At 8979f58, validate and reuse the first 23 checkpoints and
recompute the final hour to test the fix with fresh inference.
The daily GP files matched the original SHA-256 digests. At
86e0fe4 the packed lower and upper maps matched the independent
replay for every hour and grid cell, including the masked rim.
HICAR stayed at 0294a983 and the wind analysis at 27e992e.

| Day | Initial job | Recovery job | Recovery elapsed s, 4 CPUs | Archive job |
|---|---:|---:|---:|---:|
| 2005-01-01 | 6035008 | 6035010 | 52 | 6035013 |
| 2019-01-01 | 6035007 | 6035011 | 43 | 6035014 |
| 2020-02-11 | 6035006 | 6035012 | 53 | 6035014 |

Correction alone took 32–38 seconds on the two fresh January
days. The recovery times omit the first 23 hours of inference.
Measure a fresh uninterrupted day with the production driver
before crediting the shared pass with any cost saving.

At 86e0fe4 the archive jobs checked the full-day controls,
published the three files under the private envelope_8979f58
directory and verified an immediate retry skipped each copy.
Job 6035015 then read only the durable products, metadata and
receipts. All file and hourly map hashes matched. Across the
72 hours all 98,784,000 supported cell-hours contained the
projected speed within the recorded limits. This checks file
integrity and construction. Only comparisons with observations
measure predictive coverage. The three NetCDF files total
232,235,708 bytes, excluding metadata files.

## Can empirical residual tails improve wind-speed limits?

Use the same 121 conditioning sites, 268 extra calibration sites,
48 withheld sites and forecast coordinates as the expanded fit.
At 2fdf8d8 replace its Gaussian residual quantiles with empirical
5th and 95th percentiles. Accumulate trilinear weights in 480 bins
of width 0.025 from −6 to +6 in standardized latent residuals.
Put outliers in the end bins and add 100 standard-normal prior
observations per lattice node. Invert the piecewise linear CDF
at each node and interpolate the two quantiles to each prediction.

On 100,901 paired observations in the opening quarter of 2020,
the upper miss count rose from 5,151 to 8,486. Lower misses fell
from 6,722 to 5,534. The four-quarter blocked test confirmed this
pattern. At aa19cde add a third method using the empirical lower
limit alone, keeping the original expanded upper limit. Choose
this option on 2020 before running either transfer year. All
three approaches keep the same conditional mean. The annual
calculations below concern points before the 3D projection.

| Year | Pairs | Coverage, existing / empirical / lower only | Width, m/s | Interval score, m/s |
|---|---:|---|---|---|
| 2020 blocked | 402,681 | 89.59 / 88.33 / 90.79% | 4.55 / 3.98 / 4.62 | 5.954 / 5.988 / 5.928 |
| 2019 transfer | 396,835 | 89.00 / 87.61 / 90.31% | 4.75 / 4.16 / 4.83 | 6.313 / 6.397 / 6.272 |
| 2023 transfer | 396,519 | 89.76 / 88.34 / 90.94% | 4.75 / 4.16 / 4.83 | 6.194 / 6.232 / 6.162 |

Each 2020 quarter excludes itself and a week on either side from
the fit. Both transfer years used the same 3,055,433 residuals
excluding the opening week of 2020. The two transfer tables matched
byte for byte. Weighted training counts agreed with the moment fit
at every lattice node. Scores above pool station-hours. With equal
site weights, the change for the lower limit alone was −0.043
[−0.099, +0.014] m/s in 2019 and −0.039 [−0.088, +0.013] in
2023. These are paired 95% intervals from 5,000 joint draws of
50 km tiles and circular seven-day blocks. Both include zero.
Using both empirical limits reduced high-site coverage from 88.63
to 84.17% and 89.72 to 85.20% respectively.

At 4310ef2, using only the new lower endpoint in the envelope
around the archived projected wind raised storm coverage from
86.11 to 87.77% on 11 February 2020. On the original 19 days of
2019 it increased coverage from 90.50 to 91.57%, reducing lower
misses from 1,051 to 830. Mean width rose by 0.075 m/s. The
interval score fell by just 0.006 m/s. All 397 upper misses
among observed strong winds remained. Keep the existing endpoints
for national pilots and prioritize the upper tail.

## Direct upper limits for the directional wind

At c13f2d9 the baseline is the expanded envelope around the
directional **point** speed, before terrain projection and packing.
Hold that speed and the lower bound fixed. Fit the 95th percentile
of observed speed minus GP speed on the same 400,000 training draws
and 11 predictors used by the directional correction. Add GP speed
back and keep the upper bound at least 0.01 m/s above the point
forecast. Compare replacing 25, 50, 75 or 100% of the original
upper bound, or widening only where the new bound is higher.

The 48 test sites stayed outside fitting. Each 2020 quarter excluded
itself and one week either side from residual training. The first
quarter exactly reproduced the pilot. For 2019 and 2023, reuse one
fit from 8,590 hours of 2020. These years have been examined during
development. Treat results as transfer checks. All methods use
the same valid observations within a year.

The 90% interval score is width plus 20 times distance outside the
interval, zero penalty inside. Lower is better. Select the lowest
mean site score in 2020 subject to no more upper misses when
observed wind exceeds 8 m/s, at most 5% wider intervals and
absolute coverage error within the larger of one percentage
point or the control error. The control won. The following are
diagnostic comparisons, with pooled coverage and counts.

| Year | Valid pairs | Strong | Upper misses, control / 25% / full / widen | Coverage, control / widen | Mean site score, control / widen (m/s) |
|---|---:|---:|---|---|---|
| 2020 | 402,681 | 15,464 | 4,795 / 5,342 / 7,431 / 4,770 | 91.95 / 92.00% | 5.934 / 5.932 |
| 2019 | 396,835 | 19,053 | 5,620 / 6,308 / 8,980 / 5,531 | 91.66 / 91.73% | 6.262 / 6.252 |
| 2023 | 396,519 | 17,638 | 4,853 / 5,474 / 7,895 / 4,820 | 92.01 / 92.06% | 6.097 / 6.094 |

A 25% replacement lowered mean site score by 0.074 and 0.085 m/s
in the transfer years but added 688 and 621 strong upper misses.
Widening alone added 0.011 and 0.009 m/s of mean width and recovered
89 and 33 strong reports. Adding the same mean width uniformly
recovered 17 and 24. The selective gains were highly localized.
COV supplied 87 and 31 recoveries, respectively. Only two of
2,963 missed strong valley reports were recovered across both years.
The paired site score changes for selective widening were −0.0092
[−0.0312, +0.0016] and −0.0028 [−0.0121, +0.0034] m/s, using
5,000 draws of 50 km tiles and seven-day blocks.

The control covered 87.42% and 88.52% when the point forecast
exceeded 5 m/s, versus 92.11% and 92.37% otherwise. Yet 3,745 of
5,620 and 3,417 of 4,853 strong upper misses occurred with forecasts
at or below 5 m/s. Limiting a correction to high forecast speeds
would miss most of the problem. Observed strong winds alone cannot
establish calibration because selection depends on the outcome.

On one local thread, predicting the extra quantile from prepared
features took 0.340 and 0.344 s for 420,480 and 420,384 rows.
These timings exclude feature construction and transfer and say
little about national GPU performance. Keep the current limits
and avoid adding a second tree model to the station stage.

## Does elevation explain the high-valley misses?

At 9426e48, divide each calibration residual between two fits by
terrain elevation. The upper weight rises linearly from zero at
1,500 m to one at 2,500 m. Shrink each node toward the pooled
expanded fit with 100 equivalent observations. Recombine the
two conditional moments using the same weights at prediction
time. Verify that the sum of the training counts and the pooled
moments recover the original calibration. Elevation comes from
the model DEM. No station identity or observed site mean enters
the correction. Of 389 possible training sites, 21 have TPI
below −50 m and DEM height ≥2,000 m. Five test sites meet both
criteria. The development and transfer time splits above apply.

| Upper valley sites | Hourly MAE, m/s | MAE of site means, m/s | Hits / events | False alarms | 90% coverage |
|---|---|---|---|---|---|
| 2020 blocked | 1.667 → 1.648 | 1.262 → 1.245 | 47 → 56 / 1,598 | 220 → 245 | 76.62 → 76.12% |
| 2019 transfer | 1.822 → 1.800 | 1.366 → 1.343 | 46 → 57 / 1,916 | 468 → 504 | 74.68 → 74.07% |
| 2023 transfer | 1.647 → 1.616 | 1.171 → 1.145 | 36 → 41 / 1,626 | 272 → 298 | 77.19 → 76.64% |

Arrows compare the pooled expanded point model with the elevation
variant. The entire net gain in hits at these five sites came from
Flüela Hospiz in each year. Mattmark retained zero hits in 2019 and
three in 2023. Its annual bias worsened from −2.927 to −2.967 m/s
and from −2.503 to −2.552 m/s. Across all 48 test sites the change
in hourly MAE was below 0.001 m/s in magnitude in all three years.
In 2019 the variant lost 56 hits overall and added 177 false alarms.
In 2023 it lost 73 and added 118. Keep it out of national inference.
These are retrospective point estimates, with no additional 3D run.

## Joint daily pilots and four days per quarter

The [joint driver](README.md#joint-weather-and-uncertainty-workflow)
uses one GP pass for speed and interval maps. It leaves the 27e992e
solver and its inputs fixed. All pilots used HICAR pin 0294a983,
the dated 121-site candidate network and shared pp-short CPUs.
The April cycle and solve used driver 30d7196. At f65469e the
remaining days included bound publication in the finish job.
Each solve included repeat output verification and a 24-hour audit.

| UTC start | Weather and GP, job / s | Solve, job / s | Finish, job / s | Speed and vectors, bytes | Bounds, bytes |
|---|---|---|---|---:|---:|
| 2019-04-04 | 6035017 / 438 | 6035021 / 1,118 | 6035022 / 153, 6035098 / 53 | 414,956,485 | 73,185,332 |
| 2019-07-04 | 6035023 / 493 | 6035024 / 1,184 | 6035025 / 101 | 415,189,362 | 71,590,499 |
| 2019-10-04 | 6035026 / 207, 6035043 / 364 | 6035053 / 1,129 | 6035054 / 100 | 413,421,328 | 76,426,257 |
| 2005-01-03 | 6035045 / 375 | 6035046 / 1,120 | 6035047 / 71 | 413,419,390 | 76,094,008 |

The April control 6035019 ran the original 27e992e GP in a fresh
directory with the same sealed predictors, sources, grid, station
package and four threads. Both daily posterior SHA-256 values were
`5d61a60f217117fa5d376b713892b612cbf6d740179461f2915cb3b06e3a9936`.
Fresh calibration took 34.35 s inside the joint weather stage.
The separate publication 6035098 read those checkpoints without
rerunning the GP. At 6035105, recomputing the packed file from
the same checkpoints in a fresh directory skipped the transfer
and gave the same checksum. The October run deliberately stopped
after two checkpoints. Its fresh attempt recovered both hours,
computed the remaining 22 and passed the full-day checks. Each
day verified 37,651,200 GP values against its checkpoints.

All four days shared a wind endpoint and both shifted predictors
with the preceding day. Mean absolute changes across midnight were
0.291, 0.185, 0.167 and 0.228 m/s respectively. Across 96 hours
the maximum reported mass residual was 1.13 × 10⁻¹³ kg m⁻² s⁻¹
rounded upward. This tests the numerical constraint. It does
not validate the modeled vertical winds.

### Independent 2019 verification

At f65469e audit jobs 6035099, 6035100 and 6035101 checked the
three 2019 files after publication. The archive inventory 6035102
verified 22 days, 17 joins and 76,032 station values for speed and
both components. Its selection SHA-256 was
`6e9ee1fd79e7d9198241bf36023ef0a37f2a2a0bb53cd7878547b7f73ddf45e0`.
Verification at 9426e48 used the extended selection code from
3ac5b4f. All 19 previous station and product hashes matched.
The 16-day quarterly sample reproduced all fields for the first
three days of each quarter. Day four in January was already in the
archive. Only April, July and October added new days.

| Selection | Speed pairs | Speed MAE, MLWind / blend / hybrid | Vectors | Mean vector error, blend → hybrid | Direction MAE ≥1 m/s | Direction MAE ≥2.5 m/s |
|---|---:|---|---:|---|---|---|
| Fourth days | 4,336 | 1.286 / 1.394 / 1.347 | 1,810 | 2.118 → 1.919 | 40.01° → 38.80° | 27.94° → 25.68° |
| Days 1–4 of each quarter | 17,453 | 1.315 / 1.407 / 1.350 | 7,276 | 2.166 → 1.984 | 40.55° → 39.96° | 29.25° → 27.96° |
| All 22 days | 23,917 | 1.307 / 1.379 / 1.327 | 10,012 | 2.144 → 1.947 | 40.27° → 39.88° | 28.57° → 27.24° |

Speed MAE in m/s weights 48 reporting sites equally. MLWind is
the point control. The blend uses the dated gridded GP and REA-L.
Vectors use the 19 SwissMetNet sites. The 16-day hybrid detected
241 of 948 winds above 8 m/s with 224 false alarms. The gridded
blend detected 123 with 179 false alarms. In valleys the hybrid
detected just 6 of 148 with 48 false alarms, versus 10 with 76
for the blend. On all 22 days the hybrid detected 8 of 185 valley
events with 69 false alarms. This sample still overweights winter.
The annual comparison lacks 343 days.

### Uncertainty and early observations

The joint archive checks recovered all 1,152 station-hour pairs
per 2019 day. Local reconstructions from held-out cell GP moments
matched the stored bounds to the expected outward rounding.
Use cell TPI in the statistical calculation and station TPI in
the verification groups. The January control 6035020 reproduced
the earlier overall 91.11% coverage. The old envelope_score
diagnostic classified valleys by cell TPI. SLFAR2 and SLFTU3
cross the −50 m threshold when using the mast location, raising
the January valley sample from 192 to 240. Overall scores are
unchanged.

| Joint day | Valid speed pairs | Packed coverage | Mean width, m/s | Outside below / above |
|---|---:|---:|---:|---|
| 2019-04-04 | 1,022 | 86.30% | 5.92 | 104 / 36 |
| 2019-07-04 | 1,109 | 92.34% | 4.24 | 65 / 20 |
| 2019-10-04 | 1,132 | 90.55% | 5.25 | 61 / 46 |
| 2005-01-03 | 96 | 93.75% | 4.21 | 6 / 0 |

Pooled packed coverage for the three new 2019 days was 89.83%.
The unrounded reconstruction for all 22 days covered 90.40%
of 23,917 observations, 84.84% at high sites and 92.60% in
valleys. Of 1,227 observed strong winds, 436 exceeded the upper
limit. This is a diagnostic conditional on the outcome. Moving
only the lower endpoint increased coverage to 91.51% and
changed the pooled interval score from 6.728 to 6.718 m/s.
The 22-day result uses station reconstructions. Full gridded
bounds were retained for only four of those days.

In the historical stream, 6035103 at ccc2162 verified 72 hours,
two joins and three daily winds. The first gap begins 4 January
2005 at 00 UTC, with 7,302 days remaining. The 3 January run
used 21 reports each hour. At the four excluded masts, 6035051
reproduced all first-day GP, REA-L and hybrid controls before
the 3 January extraction. A two-hour DWH query 6035049 agreed
with the full day 6035050. Six ten-minute samples per hour
reproduced corrected scalar speeds within 0.05 m/s. One hour
at SCM lacked a complete direction series.

| 3 January 2005 | REA-L | Gridded blend | Hybrid |
|---|---:|---:|---:|
| Speed MAE, 96 pairs, m/s | 0.649 | 0.729 | 0.582 |
| Vector error, 95 pairs, m/s | 1.136 | 1.302 | 1.077 |
| Direction MAE ≥2.5 m/s, 25 pairs | 11.37° | 11.37° | 14.29° |
| Speed MAE at three 10 m masts, m/s | 0.490 | 0.643 | 0.558 |

BRL, GRE and SCM measured at 10 m. BUF measured at 15 m.
Removing BUF reverses the ranking against REA-L. Four masts
in light winds cannot establish national skill in the early years.

### Cost of joint production

Weather and finishing used four CPUs, solving used eight, and
the separate April packing job used two. The one uninterrupted
historical day used 2.98 shared CPU-hours. The uninterrupted
July verification day used 3.29, including station extraction.
The April stages used 3.17 and the October interruption and
recovery together used 3.25. None required GPUs. Independent
control runs, audits and station scoring are additional costs.

For planning, use the three uninterrupted weather stages (435.3 s),
all 16 shared solves including the previous 12 (1,047.2 s), and
the only integrated historical finish (71 s). Scaling by CPU
count over 7,305 days gives **21,100 shared CPU-hours and zero
GPU node-hours**, or about 131 serial days before queueing.
Scaling the single historical day alone gives 21,800 CPU-hours.
The finish estimate is particularly uncertain. The sample mixes
early and dense reporting, and several runs shared one node.
Do not infer a measured saving over the earlier separate-pass
estimate from these different timing samples.

The 27 pilot wind files scale to 3.03 TB. The four joint bounds
files total 297,296,096 bytes and scale to another 0.54 TB.
Allow **about 3.6 TB** for both products plus metadata, packaging
and independent validation storage. The 343 remaining 2019 days
would require roughly 1,000 shared CPU-hours and 168 GB with
verification finishes averaging 100.5 s, before exceptional
retries, observation checks or sustained I/O effects.

### Recovering missing historical limits

At 1f73ae7, check 6035125 rejected the historical archive before
recovery. Its three verified wind days concealed a missing gridded
interval on 2 January 2005. The check identified cycle 6034517.
Use HICAR pin 0294a983 throughout. No new winds were needed.

Separate inference at ce20bb2 used 6035117 for the opening hour
and 6035120 for all 24 hours. Joint inference at 8979f58 used
6035121 for all 24 hours. The two full replays took 243 and 234 s
on four CPUs respectively. Both reproduced all 37,651,200 GP
values. Before retention, job 6035146 matched the first hour
against the separate day and all 24 packed grid hashes against
the joint day. The joint NetCDF was 80,001,460 bytes with SHA-256
`cd70bdfaf139cebc03ec19fe2e2e7a6f82eaffa197b6a098a9c07d4dc7cf940a`.
Readback 6035147 verified 72 consecutive hours of wind and limits,
two midnight joins and no remaining interval gaps on those days.

At d7fe2e0 the four-mast check for 2 January reproduced all earlier
speeds and components at the same coordinates. All 24 hours had
21 conditioning reports. Among 96 withheld observations, the
nominal 90% interval covered 91, with two below and three above.
Mean width was 5.67 m/s. Speed MAE was 1.218 m/s hybrid, 1.297
gridded blend and 1.458 REA-L. Mean vector error was 2.005 m/s
hybrid and 2.179 blend. At the three 10 m masts alone the hybrid
speed MAE was 1.252 m/s versus 1.270 blend. The limits covered
68 of 72 observations. The fourth mast was at 15 m.

## Reporting changes after mass projection

How much of the local wind change could reflect changing station
coverage? At 0ca3ede use the published 27e992e analyses for
11 February and 15 July 2020, with HICAR pin 0294a983. Hold the
forcing, predictors, station values, model and support fixed.
Retain conditioning observations only where the station also
reported at the corresponding 2005 UTC interval start. Match by
month, day and hour, omitting 29 February. No 2005 wind values
enter the calculation.

On the hour ending at 02 UTC, 6035183 and 6035184 reproduced the
original GP map, projected speed, both wind components and mass
residual exactly before reducing the network. Jobs 6035185 and
6035186 repeated those reduced-network hours exactly within the
full-day runs. Each took 1,095 s on eight CPUs with retained
forcing. Maximum flux residual was below 1.72 × 10⁻¹³ kg m⁻² s⁻¹.
Local checks at d57aec2 matched the dense fields at all 48
withheld sites to the original station files.

### Changes to the fields

Positive changes mean stronger winds with fewer reports.
Hourly results weight each of 32,928,000 supported cell-hours
equally per day. Daily differences use the absolute change in
the 24-hour mean at each of 1,372,000 fully supported cells.
This region includes terrain outside Switzerland. Values are
in m/s unless marked otherwise.

| Quantity | February storm | July |
|---|---:|---:|
| Hourly reports, original → reduced | 118–119 → 21 | 118–120 → 18–20 |
| Mean absolute GP change | 0.172 | 0.042 |
| Mean signed projected change | −0.058 | +0.008 |
| Mean absolute projected change | 0.128 | 0.029 |
| Mean vector difference magnitude | 0.127 | 0.028 |
| Hourly absolute changes above 1 m/s | 2.34% | 0.032% |
| Median absolute daily mean change | 0.010 | 0.002 |
| 95th percentile | 0.509 | 0.085 |
| 99th percentile | 0.976 | 0.175 |
| Maximum | 4.567 | 1.129 |
| Daily mean changes above 0.1 m/s | 24.08% | 3.78% |

Over the storm day, 453,751 cell-hours moved from above 8 m/s
to at most 8 m/s, while 136,666 crossed in the other direction.
These are changes between model runs. At stations there were
286 observed events, of which 189 were detected with the original
network and 175 after thinning. False alarms were 129 and 130.
Both configurations missed all three July events.

| Day | Speed pairs | Equal-site speed MAE, original → reduced | Vector pairs | Mean vector error, original → reduced |
|---|---:|---:|---:|---:|
| 11 February | 1,145 | 2.527 → 2.556 | 451 | 3.048 → 3.089 |
| 15 July | 1,123 | 0.887 → 0.904 | 456 | 1.442 → 1.462 |

The small average change in station MAE coexists with substantial
local shifts. For a climatological product, retain the hourly
report counts and masks and test local trend sensitivity against
a fixed network. These two development days establish weather
dependence in the comparison. They cannot quantify trend bias,
instrument changes or a long-term error distribution.

## Six days per quarter and the closing calendar day

At f65469e run three two-day chains. The next weather stage
depends on successful publication of the previous day. Use the
same joint inference driver for 31 December 2024 working
backwards from the archive boundary. Keep solver 27e992e and
HICAR 0294a983 fixed. Slurm elapsed times below are seconds.
Weather and publication used four CPUs each. The first seven
solves used eight CPUs. The final solve used two.

| UTC day | Weather job / s | Solve job / s | Finish job / s | Independent limits check |
|---|---|---|---|---|
| 2019-04-05 | 6035111 / 423 | 6035112 / 1,416 | 6035113 / 102 | 6035118 |
| 2019-04-06 | 6035114 / 562 | 6035115 / 1,340 | 6035116 / 156 | 6035119 |
| 2019-07-05 | 6035126 / 480 | 6035127 / 1,727 | 6035128 / 132 | 6035142 |
| 2019-07-06 | 6035129 / 534 | 6035130 / 831 | 6035131 / 96 | 6035143 |
| 2019-10-05 | 6035132 / 442 | 6035133 / 1,687 | 6035134 / 134 | 6035144 |
| 2019-10-06 | 6035135 / 479 | 6035136 / 1,397 | 6035137 / 98 | 6035145 |
| 2024-12-31 | 6035151 / 540 | 6035152 / 1,600 | 6035153 / 76 | 6035165 |
| 2005-01-04 | 6035242 / 380 | 6035243 / 1,442 | 6035244 / 107 | 6035245 |

### Independent holdouts in 2019

At 1f73ae7 readback 6035149 checked 28 days, 23 joins and
96,768 wind values. The selection digest was
`ee92fee1d7fb440e24804b6f083d57f24948aba88222c01a5c9fcf8791635ff4`.
All 22 previous daily hashes for both grid and stations were
unchanged. At d6f271c the six-day quarterly verification
matched all 16 prior days across every field. Its paired.npz
digest was
`6d49e13af2cbd634b192db490d706cfb3f67da5f409ce09d9ee8ea6e8a2d7078`.
The eight fifth and sixth days include two previously available
January days. The six new days provide 6,530 speed pairs.

Speed MAE weights the 48 sites equally. The point and grid
blends both weight GP speed at 75% and REA-L at 25%. Vector
errors use the 19 SwissMetNet sites. All speeds are in m/s.

| Selection | Speed pairs | Point MLWind | Point blend | Gridded blend | Hybrid | Vector pairs | Mean vector error, gridded blend → hybrid | Direction MAE ≥1 m/s | Direction MAE ≥2.5 m/s |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| Fifth and sixth days | 8,666 | 1.257 | 1.251 | 1.309 | 1.240 | 3,636 | 2.031 → 1.845 | 37.26° → 37.41° | 25.01° → 23.75° |
| First six days per quarter | 26,119 | 1.296 | 1.303 | 1.374 | 1.313 | 10,912 | 2.121 → 1.937 | 39.54° → 39.18° | 28.01° → 26.74° |
| All 28 available days | 30,447 | 1.276 | 1.272 | 1.343 | 1.285 | 12,736 | 2.087 → 1.897 | 39.93° → 39.70° | 28.09° → 26.84° |

On the 24 balanced days, hybrid hits above 8 m/s rose to
310/1,278 from 164 for the gridded blend. False alarms rose
to 279 from 226. At high sites hits increased from 144 to
294 out of 1,009. In valleys they fell from 15 to 8 out of
199. Valley speed MAE improved from 1.290 to 1.231, but
direction MAE at ≥1 m/s increased from 49.79° to 51.20°.
The different rankings between subsets preclude an annual
conclusion. There are still 337 missing days and no new
independent HICAR days in these samples.

Ten of 28 days have full interval grids. For the six new
days all 6,912 station-hour endpoint pairs agreed with the
independent reconstruction to outward rounding below 0.005 m/s.
The packed intervals covered 91.96% of reports, versus 91.72%
before packing. Over all 28 days use the unrounded station
reconstruction, including the 18 days without interval grids.
Coverage was 90.68% overall, 85.81% at high sites, 92.63% in
valleys and 63.89% for observed speeds above 8 m/s. All 503
strong-wind misses were above the upper limit. Mean width was
5.08 m/s overall and 9.79 m/s on strong winds.

### Calendar endpoints and restart

At b7b5afc the independent checks 6035165 and 6035245 matched
the final slice of the daily 31 December file to hour 175,320
from the separate 6033471 pilot. All 14 variables, both driving
endpoints and the 119-report count agreed. The earlier one-hour
file remains outside the historical stream. The last daily
wind product had SHA-256
`7754e51b7c2c1d6eebf451eec7703d6ebcefd5a5ffe23601f9feef84a46d2ef3`.

After the first fresh two-CPU solve on 4 January 2005 the
finish checked the join with 3 January, published, repeated
publication without copying, then wrote the predictor receipt
and packed limits. Readback 6035245 verified five complete days
of winds and limits, 120 hours and three adjacent joins. The
remaining 7,300 days run from 5 January 2005 through
30 December 2024 inclusive. Do not add the separate verification
stream to this coverage.

### Cost with two solver CPUs

At 7050103, first repeat the first hour of 3 January 2005
with fresh forcing and the original GP. The one-thread job
6035148 and two-thread job 6035150 both received two Slurm
CPUs. They took 146 and 134 s and reproduced all 14 variables
exactly. Use two threads for full-day trials. Keep remapping,
solver and production metadata at 27e992e and HICAR at
0294a983. Compare each complete solve against the original
eight-CPU result including restart checks.

| UTC day | Eight-CPU job / s | Two-CPU job / s | Allocated CPU-hours, eight → two | Two-CPU peak batch RSS |
|---|---|---|---:|---:|
| 2005-01-03 | 6035046 / 1,120 | 6035164 / 1,798 | 2.49 → 1.00 | 13.43 GiB |
| 2019-07-04 | 6035024 / 1,184 | 6035240 / 1,341 | 2.63 → 0.75 | 13.19 GiB |

Both full files matched byte for byte. Their SHA-256 digests were
`ba2c74d71057295936e5f355ceff90743befcc4c0c735c92348f200f87c864a3`
and
`fccd8a3dffed079bc4d3e340ec610f48ba85c8696a33bdebe0f464de7c55d14c`.
The two repeat runs include an extra comparison. They used
66% fewer allocated solver CPU-hours together and took 36%
longer. They ran at different times with different levels of
contention. The isolated tests led to one complete new day
using the d6f271c two-CPU launcher and f65469e joint inference
and publication. Its three jobs used 1.34 allocated CPU-hours.

For the 7,305-day estimate use 11 fresh joint weather stages,
three historical finishes and three two-CPU solves including
the replays. The eight-CPU alternative uses 23 solves.
Multiply mean elapsed seconds by CPUs and 7,305/3,600.

| Stage | Mean elapsed seconds | Allocated CPU-hours over 20 years |
|---|---:|---:|
| Weather and GP, four CPUs | 468 | 3,797 |
| Solve, two CPUs | 1,527 | 6,197 |
| Historical finish, four CPUs | 85 | 687 |
| Total, two-CPU solve | 2,080 | 10,681 |
| Alternative solve, eight CPUs | 1,163 | 18,882 |
| Total, eight-CPU solve | 1,716 | 23,367 |

This initial estimate gave 10,700 allocated shared CPU-hours,
zero GPU node-hours and 3.6 TB. See the [revised estimate](#revised-resource-estimate). Serial elapsed
time would be about 176 days before queueing, compared with
145 days for the larger solver. Both use 24 GiB per solve.
No throughput, charging or node-equivalent savings can be inferred
from the CPU reduction alone. The seven new eight-CPU solves
ranged from 831 to 1,727 s. Six shared one node with other work.

The 35 distinct daily wind files total 14,538,667,152 bytes,
excluding the two duplicate opening days in pilot_27e992e.
The 12 interval files in envelope_window_v1 total 868,804,624
bytes. These scale to 3.03 and 0.53 TB separately. Add budgets
for scratch, packaging, validation, preparation and retries.
With eight measured uninterrupted verification finishes averaging
115 s on four CPUs, the 337 missing 2019 days alone imply
about 504 allocated CPU-hours and 164 GB using the two-CPU
solver. The next pilot tested two-day verification chains.

## Seven new days with two solver CPUs

Use d6f271c for the two-CPU launcher, 27e992e for the solver,
0294a983 for HICAR and f65469e for joint weather and finish.
One chain continued January. Three more chained day eight to
day seven automatically. Each day required the previous day
as an anchor. Slurm elapsed times are in seconds.

| UTC day | Weather job / s | Solve job / s | Finish job / s | Independent limits check |
|---|---|---|---|---|
| 2019-01-08 | 6035326 / 430 | 6035327 / 1,113 | 6035328 / 54 | 6035347 |
| 2019-04-07 | 6035329 / 430 | 6035330 / 1,087 | 6035331 / 83 | 6035348 |
| 2019-04-08 | 6035332 / 390 | 6035333 / 899 | 6035334 / 102 | 6035349 |
| 2019-07-07 | 6035335 / 445 | 6035336 / 1,080 | 6035337 / 86 | 6035350 |
| 2019-07-08 | 6035338 / 388 | 6035339 / 1,214 | 6035340 / 84 | 6035351 |
| 2019-10-07 | 6035341 / 445 | 6035342 / 1,105 | 6035343 / 54 | 6035352 |
| 2019-10-08 | 6035344 / 377 | 6035345 / 1,230 | 6035346 / 84 | 6035353 |

The 21 primary jobs took 55 min 25 s from first start to last
finish with up to four chains in parallel. Weather and finish
each used four CPUs. The two-CPU solves requested 24 GiB each
and peaked at 13.68 GiB batch RSS. The seven days used
8.13 allocated CPU-hours plus 0.13 for the seven separate
bounds checks. The 1.16 CPU-hours per simulated day depends
on concurrent load. This short test gives no sustained queue
or file system throughput guarantee.

### Revised resource estimate

Retain both slower two-CPU replays in the planning average.
Using only the eight fresh solves lowers the estimate to 8,969
allocated CPU-hours. Extrapolating the seven new verification
chains alone gives 8,483. The historical finish omits station
extracts. Multiplying each stage mean by its CPU count and
7,305 / 3,600 gives the following planning values.

| Stage | Days | Mean elapsed seconds | Allocated CPU-hours over 20 years |
|---|---:|---:|---:|
| Weather and GP | 18 | 447 | 3,630 |
| Two-CPU solve | 10 | 1,231 | 4,995 |
| Historical finish | 3 | 85 | 687 |
| Total from unrounded inputs | | 1,763 | 9,313 |

Plan for **about 9,300 shared CPU-hours, zero GPU node-hours and
3.56 TB**, or 149 days serially before queueing. The storage
basis is 17,442,483,216 bytes in 42 distinct daily wind files
and 1,378,210,610 bytes in 19 joint interval files. Scaled
separately these give 3.03 TB for speed and components and
0.53 TB for the two limits. Include separate budgets for
staging, scratch, training, independent audits and retries.
Neither CPU node-hours nor charging rates follow directly
from shared CPU-hours. With 15 verification finishes averaging
98 s, the remaining 330 days of 2019 would use about 426
allocated CPU-hours and 161 GB plus validation.

### Independent verification over 32 days

At 1f73ae7 inventory 6035354 verified 120,960 station/grid
values on 35 distinct 2019 days, including 30 adjacent joins.
All 28 earlier pairs of daily hashes matched. The inventory digest
was `658ee5837f21b888ec7ebb99e6cba9cb87f6a1fe37b96eba11d61ef255becdd2`.
At 14b78f4 the first eight days per quarter reproduced all fields
of the earlier 24-day sample. The SHA-256 of paired.npz was
`4ff5f169d7b682bc46fe0991fd6c4f91a1d8d1a829c65ce108892544611c1a1f`.
January 7 was already available. March 31 and December 30–31
are outside the balanced sample.

Use equal weight per site for speed MAE. Pool individual reports
for mean vector error and angular error in this table. The point
controls use the full network with test IDs withheld. The gridded
blend uses the dated GP at 75% and remapped REA-L at 25%, with
REA-L direction. Speeds and vector errors are in m/s.

| Sample | Speed pairs | MLWind | Point blend | Grid blend | Hybrid | Vectors | Grid blend → hybrid | Direction ≥2.5 m/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Days 7–8 each quarter | 8,747 | 1.223 | 1.222 | 1.283 | 1.220 | 3,646 | 1.993 → 1.798 | 24.12° → 23.53° |
| Days 1–8 each quarter | 34,866 | 1.277 | 1.282 | 1.351 | 1.290 | 14,558 | 2.089 → 1.903 | 27.07° → 25.96° |
| All 35 days | 38,133 | 1.265 | 1.262 | 1.331 | 1.271 | 15,926 | 2.066 → 1.879 | 27.09° → 26.04° |

For the 32-day comparison below, average each loss within
site, then average sites equally, including for vectors and
angles. Draw 5,000 paired resamples of the occupied LV95
50 km tiles with replacement, keeping all dates in every
draw. The intervals are the 2.5 and 97.5 percentiles of
hybrid minus control. They describe sensitivity to location
on these dates. They do not cover weather or year selection.

| Metric and control | Sites improved | Tiles | Change | Spatial interval |
|---|---:|---:|---:|---:|
| Speed vs gridded blend | 36/48 | 18 | −0.061 m/s | −0.095 to −0.030 |
| Speed vs point blend | 27/48 | 18 | +0.007 m/s | −0.059 to +0.078 |
| Speed vs MLWind | 30/48 | 18 | +0.013 m/s | −0.050 to +0.084 |
| Vector vs gridded blend | 19/19 | 15 | −0.186 m/s | −0.247 to −0.137 |
| Direction ≥2.5 m/s vs gridded blend | 14/19 | 15 | −0.68° | −1.41° to +0.05° |

Equal-site vector error fell by 0.235, 0.165, 0.147 and
0.198 m/s in the January, April, July and October windows.
All four spatial intervals excluded zero. Equal-site speed
MAE fell by 0.024, 0.093, 0.055 and 0.078 m/s, respectively.
The January speed interval included zero. For the pooled
vector improvement of 0.186 m/s, averaging over the six
orders of replacing the vector factors attributes 0.107 to
speed, 0.056 to within-hour cancellation and 0.023 to
direction. No individual window resolved a direction gain.

Across the 32 days, the hybrid detected 362 of 1,617 speeds
above 8 m/s with 358 false alarms, against 203 hits and
281 false alarms for the grid blend. The 12 high sites
(TPI >50 m) accounted for 340 hybrid hits on 1,275 events.
There the hybrid scored 2.076 m/s speed MAE against 2.144
for the gridded blend and 1.912 for point MLWind. For 13
valley sites (TPI <−50 m), hybrid speed MAE fell from
1.290 to 1.220 m/s against the grid blend, yet it detected
only 14/262 events versus 24/262 for the blend. False
alarms fell from 135 to 97. Neither model reliably identified
strong valley winds.

The seven new daily readbacks checked 8,064 pairs of limits.
The largest outward rounding change was below 0.005 m/s.
Coverage on 7,686 valid reports was 91.62% before packing
and 91.75% after packing. Across all 35 days, 17 have archived
interval grids. Use the unrounded reconstruction for all
38,133 reports to include the other 18 days. Nominal 90%
station intervals covered 90.87% overall, 86.03% at high sites,
92.58% in valleys and 60.58% above 8 m/s. All 665 strong-wind
misses were above the upper limit. Mean widths were 5.04 m/s
overall and 9.61 m/s for strong events. Conditioning on observed
speed is a stress test. It does not imply 90% conditional
coverage is guaranteed. Do not use these limits as warnings.

The dates still exclude 330 days and provide no annual mean
verification of the projected hybrid. The independent HICAR
overlap remains the two December spin-up days. Keep the
frozen solver and existing checks on the verification stream.

### How representative are the sampled means?

At a21e296 the same 32-day paired file and scores reproduced
byte for byte. The station summary sites.csv had SHA-256
`00d90dac2ae519acdd321f3891b1436f346c0e1fe568f7f29e0828245265c520`.
Compare each observed station mean over the sample with the
same station's mean using all its valid 2019 reports. Across
48 sites the signed difference averaged +0.001 m/s, yet the
mean absolute difference was 0.254 m/s. Seven sites differed
by more than 0.5 m/s and one by 1.047 m/s. Restricting to
31 sites with ≥90% reporting every month still gave 0.277 m/s
mean absolute difference.

Hourly speed MAE also changed rank. Across all 48 sites the
point MLWind replay led its 75/25 point blend on the 32 days
(1.277 vs 1.282 m/s), while the point blend led over 396,835
reports for the year (1.236 vs 1.261 m/s). Errors of site means
over the 32 days were 0.733 m/s for MLWind, 0.801 for the
point blend, 0.868 for the gridded blend and 0.790 for the
hybrid. The full-year point errors were 0.740 and 0.748 m/s
respectively. The projected model's annual ranking is unknown.

### Monthly recovery test

With 14b78f4 and HICAR 0294a983, job 6035355 independently
checked January 2005, December 2024 and empty February 2008.
The first two months accounted for all five published historical
days and three joins. The leap month returned 29 missing days.
The unscoped historical readback agreed on 120 covered hours
and the first gap at 5 January 2005. Total time was 58 s on
two CPUs including the unscoped repeat.

Job 6035356 checked January, March, April, July, October and
December 2019 in separate directories. Their union reproduced
the 35 unique daily wind and station hash pairs from 6035354
exactly. There were 29 within-month joins and one shared
March–April join verified from both sides. All 17 published
interval days passed the monthly checks. The six checks took
264 s together versus 170 s for the unscoped inventory, both
on two CPUs. A monthly restart bounds the volume reread for
one affected month. Keep the unscoped audit for global release.

## Reverse verification windows

At 14b78f4 job 6035460 measured the physical scratch allocation
left by the seven two-CPU runs ending on 8 January, April, July
and October. The weather, solver, holdout and packing directories
used 114,768,257,024 bytes in total, 16.08–16.59 GB per day.
Weather averaged 2.41 GB and the solver 13.91 GB. Holding every
attempt until 2024 would use about 120 TB in scratch in addition
to permanent output. Budget for active windows and retries.
Keep the drivers, non-reproducible evidence and files needed
for recovery. Audit exact paths and dependent jobs before
reclaiming validated scratch through a CPU allocation.

For the twelve dates below, 6035464 staged the June and September
station packages. It verified the locked inference and solver
snapshots, hashes of the four adjacent wind files and absence of
the intended products. The run selected the three dates immediately before
31 March, 1 July, 1 October and 30 December 2019. The existing
verification days provide the next-day anchors. This tests the
reverse direction across two more month boundaries and adds
weather from June and September.

### Combined readback

At cdd5dfa job 6035513 reran the January inventory in 50 s on
two CPUs. The eight-day selection matched 6035356 exactly.
It sampled uncertainty at the same verified grid cells as speed
and components during the packed-grid validation. Both January
interval days passed, with 2,304 pairs of limits. The 8 January
extract matched independent readback 6035347 byte for byte.
At 68c11e0, the single-day station file and all four CSVs also
matched the earlier calculation at 14b78f4. The batch calculation
for 1 and 8 January covered 89.79% of 2,145 valid reports.
The six other days lacked published limits and were excluded
from this coverage estimate.

### 30 June vertical input check

Strict solver 6035482 stopped on 30 June 2019 at 21 UTC.
The workflow cancelled the dependent finish, the next two
June days and the waiting inventory. Joint weather 6035481
was complete and retained. At cdd5dfa, jobs 6035558 and
6035559 checked the native W records and matching HHL on the
96,941 donors. The 19 and 20 UTC maxima in absolute value
were 43.34 and 38.54 m/s. At 21 UTC, five values on half
levels 17–21 exceeded 100 m/s, from 9,300 to 10,682 m above
sea level. The peak was +104.81 m/s. The lowest 28 levels
remained within 16.43 m/s. The original 21 UTC GRIB digest
was `39ef5ffee98457a6f0dec4cd0c06f038ff415297955397d56c252a07e69dceda`.

Use cdd5dfa for preparation with the same direct reader and
support test as 4677fc2. Keep the 27e992e solver and HICAR
0294a983. The 20–21 UTC test 6035560 took 154 s on eight
CPUs. The level below the flagged values cleared the highest
target by at least 3,567.9 m across the entire grid. Every
one of 43,926,400 interface values was identical when zeroing
these values in a test copy. The accepted W stayed unaltered.

The eight-CPU daily recovery 6035561 took 1,030 s. All 21
strict endpoint hashes, both one-hour pilot endpoint hashes,
the pilot exception and all three overlapping surface fields
agreed exactly. No further exception arose. Maximum mass
residual was 1.15 × 10⁻¹³ kg m⁻² s⁻¹. Preparation receipt
`1f5d371a28a24ab3a6e0d956b9693369dd9e51237019e1a597ea82445efb6219`
belongs to the published wind file
`2dd92489056d669010a648026b0d8fba90ce3a1e5b27d6d2c3bd5a1db00ea2b8`.
At f65469e job 6035637 verified the July join and published
the wind, station sample and limits. Keep strict checks by
default. This evidence only establishes that the five samples
cannot affect this target grid.

### Hourly storage and the MLWind comparison

The 250 m grid has 1,568,800 cells. Saving 175,320 hours gives
275,042,016,000 values per field, or 1.100 TB per raw float32
field. The published 3.56 TB estimate includes scalar speed and
both horizontal components at 10 m, plus packed uncertainty limits.
The hourly average of the speed differs from the length of the
averaged vector. There are no 3D archives or gusts in this budget.
One multi-year mean map would take only 6.28 MB uncompressed.

In the SEK [inventory](https://meteoswiss.atlassian.net/wiki/spaces/AK/pages/2449604745)
the reported 2.9 TB corresponds to 2.900 TiB in the
[250 m dataset](https://meteoswiss.atlassian.net/wiki/spaces/AK/pages/2404941997).
Jobs 6035635 and 6035639 checked sizes and headers in
`/store_new/mch/msclim/mlwind/1_deliverables/output-dataset`.
Each series has 188 monthly NetCDF files, January 2010 through
August 2025, with identical 137,327 hourly times and float32
payloads at gzip level 3. Use decimal TB below.

| SEK field | On disk, GB | At 175,320 hours, TB |
|---|---:|---:|
| WmeanH | 821.62 | 1.05 |
| WmeanstdH | 755.46 | 0.96 |
| WgustH | 905.07 | 1.16 |
| WguststdH | 706.27 | 0.90 |
| Total | 3,188.41 | 4.07 |

These are output-only estimates at unchanged compression.
The [handover](https://meteoswiss.atlassian.net/wiki/spaces/AK/pages/2405302339)
counts operational inputs and legacy experiments separately.
Job 6035652 measured 7,375,335,514,112 allocated bytes in
`/scratch/mch/illornsj/mlwind/2_operational_input`, of which
7.276 TB was full_grid. Combined outputs and inputs occupied
10.56 TB. The legacy archive scan was incomplete and is excluded.
Hybrid scratch averaged 16.4 GB per day across seven days
(114,768,257,024 bytes). Retaining every daily intermediate would
consume about 120 TB. Size transient storage by the maximum number
of unretired days, including recovery and validation. Verify joins
and retain the required evidence before any cleanup.

At 4fd9bd3 jobs 6035658 and 6035659 ran the c99418f packing
probe on 8 January and 7 July 2019. No products changed. With
hourly chunks and gzip level 3 the three fields alone scaled
to 2.60 TB losslessly or 1.00 TB using 0.005 m/s int16 steps.
Allow another 0.53 TB for existing limits and 0.18 TB for daily
latitude and longitude alone, plus other metadata. These are
two-day estimates. Independent 0.01 m/s rounding made the vector
longer than the speed in 15.35% of cells across the two days.
The constrained packing retained the inequality and bracketed
all supported speeds within the existing limits. Maximum errors
were 0.0025 m/s for speed and below 0.0075 m/s per component.
The maximum direction shift for vectors at least 1 m/s was
0.286 degrees or less. The 8 m/s exceedance classification
changed for 3,221 of 75,302,400 values. Shrinking the few
components outside the limit can bias vector means toward zero.
Keep the original float32 fields pending a scientific decision.

### Where the time goes

Across 6035326–6035346 the mean time per day was 1,597 s.
Weather took 415 s, including 293 s in GP prediction. The solve
took 1,104 s, including 158 s retrieving and preparing the winds
and 817 s in the timed hourly loop. The loop excludes the first
endpoint and the NetCDF writes. The remaining 129 s includes
setup, writes, validation and other overhead. Finishing and
publication took 78 s. These stage times are sequential per day
even where separate days run in parallel.

At 906ee5d replays 6035636 and 6035640 on two allocated CPUs
matched all 14 archived variables for the first hour of 8 January
and first three hours of 7 July 2019. In July, loading and
remapping took 23.2 s of 36.9 s per hour. Horizontal interpolation
took 5.2 s and vertical interpolation 13.1 s inside that load.
The two projections together took 5.5 s inside 13.6 s of analysis.
In January, the analogous timings were 28.8 s of 47.5 s,
5.5 s, 17.1 s and 7.2 s inside 18.5 s. Timers are nested.

### Streaming and GPU remapping

The [replay procedure](README.md#replay-with-concurrent-reads-or-a-single-gpu)
kept the 27e992e solver, HICAR 0294a983, 24-layer physics, station
targets, terrain adjustment, projection and NetCDF writer fixed.
Replay used national blocks 6035336 and 6035327. New kernels ran
with GCC 12.3 or CUDA 12.3 on a single PG506-232 in normal-shared.
The CPU tests used pp-long. Each timed pair ran sequentially in one
allocation. Allocation, transfers and synchronization count against
CUDA. The writer stays on the main thread with projection. The reader
prepares one extra 3D state, using the next pair of endpoints in
strict order. GPU execution here means **only horizontal and vertical
interpolation**. Changes are confined to private experiments.

At 4fd9bd3, the first-hour checks 6035656 and 6035657 reproduced
all 14 archived variables of 7 July 2019. The serial GPU remap took
0.65 s. On CPU, retaining the original horizontal interpolation
and compiling the vertical column loop took 4.68 + 2.40 s.
The timings below use the first six hours. They include reading
the initial endpoint and writing and closing NetCDF. Inputs were
already on scratch. Exclude setup and reference checks.

| 7 July, 2 allocated CPUs | Job | Serial s | Stream s | Elapsed reduction |
|---|---:|---:|---:|---:|
| Original CPU | 6035662 | 349.4 | 278.2 | 20% |
| Compiled CPU vertical | 6035661 | 280.1 | 248.2 | 11% |
| One GPU for both interpolations | 6035660 | 94.6 | 100.8 | −7% |

Only 6035662 ran the stream first. For 6035660 the analysis
time per hour rose from 10.70 to 14.90 s as the next endpoint
was remapped. This outweighed the saved wait. Shared-node load
and host speed also varied substantially. For example, the
original serial hourly loop averaged about 53 s here versus
37 s in the earlier three-hour replay. Avoid interpreting
the difference across nodes as an isolated kernel speedup.

At 9bc40f8, live archive pilots 6035663 and 6035664 passed
on the first July hour. The January comparison below used
four Slurm CPUs and the first six hours of 8 January 2019.
Time starts before launching the strict FDB reader and includes
domain setup, readiness and checksum checks, remapping, projection,
NetCDF close and completion of the reader. The order was stream
first on CPU and serial first on GPU. Each process starts fresh,
but a second process can reuse the compiled Numba cache.

| 8 January, 4 allocated CPUs | Job | Serial s | Stream s | Elapsed reduction |
|---|---:|---:|---:|---:|
| Compiled CPU vertical | 6035665 | 187.3 | 132.0 | 30% |
| One GPU for both interpolations | 6035666 | 156.2 | 93.1 | 40% |

All six-hour trials matched every archived variable exactly.
The streamed CPU reader spent 56.5 s in the extraction loop
but the consumer spent 1.08 s waiting and hashing. The analogous
GPU times were 49.5 and 7.55 s. On GPU, 3.74 s of that wait
occurred at the first endpoint. In the serial runs, analysis
took 9.95 s per hour on CPU and 9.93 s with GPU remapping.
Interpolation fell from 4.87 to 0.62 s, while total elapsed
fell by 17%. Much of the benefit of streaming came from starting
archive preparation early. The preloaded-input GPU result
shows why prefetch alone is an unreliable optimization.

### Full-day performance comparison

At 9bc40f8, both streamed jobs read all 25 wind endpoints for
8 January 2019 from REA-L, verified their digests and reproduced
all 14 variables of 6035327 exactly for all 24 hours. Both had
four Slurm CPUs on two physical cores. The GPU job added one
device. Both used a retained station target and static geometry.
They ran on different shared hosts and at different times.

| Measurement | CPU 6035668 | GPU 6035672 |
|---|---:|---:|
| FDB launch through NetCDF close, s | 466.83 | 326.35 |
| Entire Slurm allocation, s | 500 | 383 |
| Extraction loop inside the pipeline, s | 262.9 | 181.9 |
| Consumer waits plus hashes across 25 inputs, s | 14.24 | 4.99 |
| Mean endpoint load after initialization, s | 14.96 | 5.33 |
| Both interpolations inside that load, s | 9.09 | 0.89 |
| Mean analysis per hour, s | 17.25 | 12.04 |
| Projection inside analysis, s | 7.19 | 4.91 |
| Peak host GiB from Slurm | 16.6 | 15.4 |

The hourly reader and analysis times overlap. Checksum verification
of the archived reference, compilation and output comparison fall
outside the first row but within the allocation. The GPU reduced
the first time by 30% and allocation time by 23%. Differences
in CPU-only extraction and projection indicate that host speed
and contention matter. The comparison cannot isolate the hardware
effect. CUDA remapping averaged under one second per hour, while
the CPU analysis took twelve. Prefetch hid most of the reader
time. There is little evidence for a separate NetCDF writer:
the serial six-hour GPU replay 6035660 spent under two seconds
outside initial load, six loads and six analyses, including
output and all other loop overhead.

The daily profiles constrain the possible gain from overlapping
hourly writes. In the pinned 27e992e writer each step timer
includes field assignment. Subtract the nested `DirectDomain.hour`
time from each step and omit the first step, which must wait for
the second wind state. The remaining 23 steps left 11.45 of
408.0 s on CPU and 4.86 of 281.3 s with GPU remapping for **all**
other work including writes, input waits and target adjustment.
Even hiding this whole remainder would save only 2.8% and 1.7%
of the respective loops at these rates. This excludes file
creation, close and publication. The full-day `Terrain.balance`
calls took 392 and 274 s, about 84% of retrieval through close
in both profiles. Pressure projection alone accounted for 173 and
118 s within those calls. This motivates testing the entire
terrain and balance calculation on the device.

For scale, the original 6035326–6035328 chain took 430 s for
weather and station inference, 1,113 s for the solve with its
checks, and 54 s for verification and publication. Within the
solve, 157 s of retrieval and 823 s of hourly computation
alone exceeded the streamed timings. Replacing those two parts
and retaining the other 133 s as a conservative allowance gives
about 1,084 s per day on CPU or 944 s with one GPU, versus
1,597 s originally. This illustration double-counts some setup
and writing. Neither variant ran the whole production chain.
If independent days can overlap, the 430 s weather stage could
limit throughput once the solve is accelerated. Separate day
preparation from the neighbour checks at release, retain checks
on both sides of a join, and bound the number of staged days.

At the measured allocation time, 7,305 repetitions of the CPU
probe would use 4,058 allocated CPU-hours. Repeating the GPU
probe would use 777 single-GPU hours and 3,109 host CPU-hours.
Those are probe costs only, excluding weather, publication and
retries. At four equally utilized GPUs per node the device
time corresponds to 194 node-hours of capacity. No four-way
scaling or billing equivalence was tested. Retain the existing
production budget until repeated whole-chain trials include
station inference, restart, validation, publication, queueing
and measurements under comparable host contention.

### Concurrent station and wind replay

The [coupled experiment](README.md#replay-with-live-station-analysis)
used 4fca3cc, the 27e992e wind solver, HICAR 0294a983 and
f65469e joint station inference. The 2019 dates already had
independent reference products. Outputs and repeat publications
stayed on scratch. Two concurrent readers prepared the strict
REA-L columns and the surface and weather predictors. The solver
used each newly sealed station speed map as soon as the bracketing
wind fields were ready. It subsequently checked every speed used
against the closed daily target and verified the full set of
uncertainty maps. One reader could run ahead by one remapped
endpoint. The producer processes could stage the entire day.

Pilot 6035684 at ffa6b9c rejected its two-hour prefix because
it compared three wind hashes with only two reference entries.
Independent readback 6035702 found all three endpoints identical
to 6035327, as were grid, weights, donors and heights. The
correction tests both endpoints of every interval including
the last one. At 4fca3cc pilots 6035704 on pp-long and 6035705
on normal-shared stopped cleanly after two hours. All 14 output
variables matched and neither produced a sealed day.

Job 6035708 resumed on CPU from the GPU checkpoint 6035705.
It recovered the weather predictors and exactly two GP maps,
then computed the other 22. It read all 25 winds again and
recomputed the projected day from midnight. The full job took
603 s in addition to the stopped job's 152 s. All wind fields,
input hashes and 24 pairs of packed limits matched the original
day. This demonstrates restart of inference and replay of the
daily wind block. An interrupted projection still loses its
within-day progress.

Each fresh job used eight Slurm CPUs, including four BLAS
threads for GP prediction. GPU jobs used one additional device
for horizontal and vertical remapping. The allocation includes
compilation, fresh retrieval, inference, wind generation, checks
against the archived day, the neighbour check, repeat publication
on scratch, grid packing and independent limit readback. The
time to NetCDF close excludes startup and subsequent checks.
The archive remained unchanged. The new NetCDF stream attributes
and receipts identify the candidate separately.

| Day in 2019 | Mode | Job | Host suffix | Through close, s | Entire job, s |
|---|---|---:|---:|---:|---:|
| 8 January | CPU | 6035761 | 1225 | 627.5 | 789 |
| 8 January | GPU | 6035710 | 1064 | 433.4 | 526 |
| 7 July | CPU | 6035768 | 1229 | 460.3 | 547 |
| 7 July | GPU | 6035762 | 1064 | 436.0 | 526 |
| 8 January repeat | CPU | 6035779 | 1229 | 454.9 | 536 |

All five fresh trials matched all 14 archived variables and every
pair of packed grids. On the GPU host the first map required
40.55 and 41.66 s of waiting and reading, followed by only 1.03
and 0.88 s total for the remaining maps. The solver could process
the first hour well before completion of the GP pass. The first
January CPU replay on nid001225 shared its host with another
national solve. A second January replay excluded nid001225 and
ran on nid001229, the July CPU host. It repeated the 24-hour
case in 536 s. The large apparent GPU advantage in the first
January comparison was sensitive to host and concurrent load.
Against nid001229, one GPU saved 10 s in January and 21 s in July,
about 2–4% of the allocation time. All GPU trials used nid001064.
Hosts and simultaneous activity were uncontrolled.

With only remapping on CUDA, prefer CPU streaming. At 536–547 s
per day, the two nid001229 runs scale to 8,701–8,880 allocated
CPU-hours. The slower CPU timing gives 12,808. At 526 s per day
the GPU runs scale to 1,067 single-GPU hours plus 8,539 allocated
host CPU-hours. These include inference and private publication,
unlike the earlier wind-only estimate. Dividing device hours by
four gives 267 full-node hours at ideal occupancy, without any
measurement of four-way scaling. These are illustrative rates.
These replays used known days
and scratch publication. The blind pilot below includes durable
transfer and separate retention of holdout extracts.

### Blind comparison on 9 January 2019

The [blind pilot](README.md#blind-comparison-through-durable-storage)
uses bd88827 as the outer driver, f65469e for joint station
inference and the envelope writer, 27e992e for the solver, HICAR
0294a983 and 4e72e2b for the holdout extract. All three runs
started from REA-L and the same frozen station inputs. The
original verification archive ended on 8 January for this period.
The trial used that neighbour for the join. Every run wrote its
own private output under `stream_pilot_v1/job-JOB`. None extends
the historical series or modifies the frozen 47-day inventory.

Each job used eight allocated Slurm CPUs. The CPU control and
pipeline used identical compiled vertical interpolation and
four station inference threads. They started four seconds apart
on the same shared node, nid001229. The control finished weather
retrieval and station analysis, then retrieved all 25 wind
endpoints, then remapped and projected them in order. The
pipelines launched the two producers together, consumed only
checksum-published station targets and prefetched one wind state.
All three wrote from the solver thread. Times through close
include producer completion. The entire allocation also includes
startup and compilation, restart verification, the midnight join,
durable wind publication and repeat transfer check, uncertainty
packing, station extraction and independent inventory readback.
Queue time and the separate cross-run comparison are excluded.

| 9 January 2019 | Job | Host | Through close (s) | Entire job (s) | Allocated CPU-h | Single GPU-h |
|---|---|---|---:|---:|---:|---:|
| Serial CPU | 6035781 | nid001229 | 987.0 | 1,127 | 2.50 | 0 |
| Streamed CPU | 6035782 | nid001229 | 515.4 | 642 | 1.43 | 0 |
| Streamed GPU remap | 6035783 | nid001064 | 430.7 | 526 | 1.17 | 0.146 |

The control spent 320 s on weather and station inference, 186 s
on the wind inputs and 481 s on the numerical loop including
initialization and writing. Streaming reduced elapsed time by
48% through close and 43% over the whole job (1.76× throughput).
The GPU pipeline saved another 18% over the CPU pipeline on this
day. All hosts were shared. This is a single paired test of the
whole schedule, including contention between the two CPU jobs.

At 7,305 repetitions the pipeline rates imply 10,422 allocated
CPU-hours on pp-long or 8,539 host CPU-hours and 1,067 individual
GPU-hours on normal-shared. The latter would occupy 267 node-hours
at four GPUs per node with ideal concurrency. No four-way test
or billing assumption underlies the single-device measurement.
An eight-CPU day needs to average under 580 s to beat the 9,408
allocated CPU-hour estimate for the staged historical workflow.
The verification timings include station checks that would be
separate for historical processing. Retain the staged cost estimate
until repeated historical trials measure comparable work. Prioritize
CPU streaming over the serial chain. For GPU processing see the
[subsequent balance trials](#terrain-adjustment-and-mass-projection-on-one-gpu).

The two pipelines spent 23.84 and 34.83 s respectively waiting
and reading the first station result. The other 23 together cost
3.26 and 1.32 s. These are consumer waits, not the full cost of
producing the maps. The CPU station inference loop ran for 316 s
and the corresponding CPU code on the GPU host ran for 258 s.
The wind extraction loops also differed (221 vs 192 s). These
times overlap. The 116 s difference between the two jobs includes
host speed and contention. Only the two interpolations ran on
the GPU. The 8 January and 7 July replays above saved just 10
and 21 s on the same pair of hosts.

Slurm TotalCPU divided by elapsed time gives 1.89, 4.17 and 3.99
CPUs busy on average for the serial, CPU pipeline and GPU pipeline
jobs. The CPU pipeline used 2,676 CPU-seconds versus 2,132 in the
serial job, while requiring 43% fewer allocated CPU-seconds.
The CPU speedup came from concurrency. The original eight-CPU
allocation still had spare capacity on average. The three batch
steps peaked at 13.4, 18.5 and 16.1 GiB respectively.

Job 6035784 at f6d2780 independently reread the three durable
trials in 58 s. All input digests, all 14 wind variables, all 24
pairs of packed limit grids and all station data arrays agreed
exactly. The check verified the distinct product hashes in each
extract against its own wind file. The shared midnight endpoint
matched 8 January. The maximum absolute flux residual was
1.17 × 10⁻¹³ kg m⁻² s⁻¹. Each streamed day used 408,039,934 wind
bytes and 80,279,098 limit bytes.

The independent station check at d87bc69 used the CPU pipeline
selection `ad61ebccb61e5307a54e6dd20892a588138de2dde34555751e5ce734d2d9d2af`.
All 1,152 pairs agreed with the reconstruction within 0.005 m/s
outward rounding. Of 48 held-out stations, 46 supplied 1,092 valid
hourly speeds. Equal-site MAE was 2.196 m/s for the hybrid, 2.236
for the grid blend, 2.203 for the point blend and 2.104 for point
MLWind. The pooled vector error on 456 reports fell from 2.918 to
2.744 m/s against the grid blend. Direction MAE at or above 1 m/s
rose from 33.40° to 34.00°. This is one weather day, counted once.

On 109 observed speeds above 8 m/s the hybrid detected 21 with
29 false alarms. It missed all 33 valley events, which averaged
14.52 m/s observed versus 5.18 m/s analysed. Packed nominal 90%
limits covered 85.62% overall but only 40 of 109 strong events.
All 69 misses were above the upper limit. Preserve the warning
on strong winds irrespective of execution speed.

### Sensitivity to CPU allocation and inference threads

On 8 January the d87bc69 replays ran together on nid001230.
With six allocated CPUs and two threads for the station analysis,
6035786 took 718.3 s from launch through close. Eight CPUs and
four station threads took 713.6 s (6035787). The latter matched
the reference exactly and completed in 824 s. The six-CPU run
failed the exact comparison and left only an unmarked partial
wind file. No shorter schedule emerged from reducing threads.

Check 6035808 found equal weather digests for both jobs and
different station posterior digests. Of 30 input digests compared
with the archived day, only the target at index 26 changed. The
two station targets differed in 3,850,751 of 37,651,200 cells
by at most 0.00000954 m/s. The largest absolute changes against
the archived speed, u and v were 0.00000763, 0.00000477 and
0.00000573 m/s. The changes are consistent with floating-point
reordering, but the experiment changed allocation and station
thread count together. Retain four station threads for exact
replay.

### Smaller CPU allocation with four inference threads

At 319af67 we kept the f65469e station analysis on four threads
in both arms, with solver 27e992e and HICAR 0294a983. Each pair
started within three seconds. The two pp-long hosts exchanged
allocations in July. All cases read fresh inputs and checked
all 14 wind file variables and all 24 packed interval pairs
exactly against the reference, including the restart and
private publication checks.

| 2019 | Job | Host | CPUs | Through close (s) | Job (s) | Allocated CPU-h |
|---|---:|---|---:|---:|---:|---:|
| 8 January | 6035871 | nid001229 | 6 | 494.0 | 582 | 0.970 |
| 8 January | 6035872 | nid001230 | 8 | 458.3 | 547 | 1.216 |
| 7 July | 6035895 | nid001230 | 6 | 497.0 | 584 | 0.973 |
| 7 July | 6035896 | nid001229 | 8 | 462.4 | 546 | 1.213 |

The six-CPU jobs averaged 583 s versus 546.5 s on eight CPUs.
That costs 6.7% in elapsed time and saves 20.0% of allocated
CPU-hours. At fixed CPU capacity this suggests 25% more days
per hour if independent tasks scale without contention. Station
inference took 313–318 s on six CPUs and 269–271 s on eight.
After the first map, total waits and reads for the remaining
23 maps were under 1.4 s per job. Extrapolating 7,305 days
gives 7,098 vs 8,872 allocated CPU-hours. These timings use
scratch publication, two reference days and no retries. Test
six CPUs first for historical throughput, including durable
storage and concurrent jobs, before changing the 9,408 CPU-hour
planning estimate.

### Terrain adjustment and mass projection on one GPU

The [private CUDA replay](README.md#cpu-allocation-and-gpu-mass-balance)
at c979f94 retains solver 27e992e and HICAR 0294a983. CuPy 13.6.0
runs the frozen terrain and pressure routines in double precision
including both cosine transforms, vertical solve and flux checks.
Both interpolations also run on CUDA. Station analysis, endpoint
storage, scalar target construction, rotation, hourly averaging
and NetCDF remain on the host. The driver transfers both wind
states for every hour and samples corrected 10 m velocities on
the GPU. Setup, kernel compilation on first use inside the solve,
transfers and synchronization enter the elapsed comparison. The
probe permits at most 1e-5 m/s absolute difference per wind
value and absolute closure error at most 1e-9 kg m⁻² s⁻¹.
Strict equality remains in force for the other ten variables.

On normal-shared, 6035938 matched the first retained hour of
8 January 2019 in all three wind fields. Two fresh six-hour
pairs then used one PG506-232 and four Slurm CPUs on nid001041.
Each pair reversed which version ran first relative to the other
pair. Both had identical archived station targets and freshly
retrieved REA-L winds. Timings run from archive launch through
NetCDF close, excluding the comparison itself and module setup.

| 2019 | Job | First | Remap only (s) | Remap and balance (s) | Saving |
|---|---:|---|---:|---:|---:|
| 8 January | 6035940 | Remap only | 101.56 | 57.00 | 44% |
| 7 July | 6035942 | Remap and balance | 146.88 | 77.72 | 47% |

The second process could reuse the host Numba cache. The July
pair shared the node with the January full replay below. Both
factors affect timing. All six-hour speeds matched. Three
component values differed in January and one in July, by at
most 3.73e-9 m/s. The largest flux residual was 1.12e-13
kg m⁻² s⁻¹. The first hourly analysis took 16.6 and 19.5 s
on CUDA, including kernel compilation. The remaining five
averaged about 1.1 s on each run. The next wind load averaged
several seconds, so the analysis could finish before the
prefetched state was ready.

### Coupled GPU balance with live station inference

At 2d8e30e the same GPU calculation ran on full reference days
with the four-thread f65469e inference path. Both jobs used
eight Slurm CPUs and one GPU on nid001041. The job includes
fresh retrieval, compilation, comparison with the original,
restart and seam checks, scratch publication and packed limit
readback. Queue waits of 27 and 11 s are excluded. Both jobs
matched all input digests and all 24 pairs of packed limits.

| 2019 | Job | Through close (s) | Job (s) | Station wait and read (s) | Changed speed / u / v values |
|---|---:|---:|---:|---:|---|
| 8 January | 6035941 | 345.2 | 460 | 205.5 | 0 / 4 / 4 |
| 7 July | 6035943 | 304.9 | 397 | 182.3 | 1 / 3 / 5 |

Across the two days, 17 stored wind values differed from the
frozen CPU outputs. The largest change was 2.39e-7 m/s or less.
All 48 residual diagnostics changed. The largest absolute
residual was 1.51e-13 kg m⁻² s⁻¹. Use CPU streaming or GPU
remapping alone when exact archived values are required.

Waiting for and reading station maps occupied about 60% of
launch through close in both cases. Even excluding the first
map, the solver spent 153 and 141 s obtaining the remaining 23
maps. Corresponding waits on eight CPUs were about one second
per day. The inference loops on the GPU host took 251 and
215 s. These overlap the solver and must not be added to its
timing. Measure faster station inference and concurrent days
before further optimizing the pressure solve.

Relative to the eight-CPU jobs on the same dates, the full
GPU replays took 16% and 27% less wall time. Different hosts,
queue delays and varying contention preclude attribution of
the entire gain to the GPU. At the two-day average of 428.5 s
per day, 7,305 days would use about 870 single-GPU hours plus
6,956 host CPU-hours. That is 217 GPU node-hours at hypothetical
four-way occupancy. Neither four-way throughput nor billing
equivalence was measured. Six CPUs alone project to only about
142 more host CPU-hours. Choose six CPUs for economical exact
replays, and consider GPU balance when time to solution matters
and the measured roundoff is acceptable. Test both with durable
historical publication before selecting an archive workflow.

### How much more can the wind solver save?

The [timestamp audit](README.md#timing-the-last-input) at f813670
uses 12 fresh runs above, including two of the newer directional
candidate. Across all runs the last wind endpoint was ready
108–414 s before the final station map. Individual wind reads
can still delay the start or a particular interval.

The solver must wait for both producers to finish. The station
checksum file was written after the last station map and before
the producer exited. The target ready marker was created **after**
the wind file closed and both producers exited. Subtract the later
of station checksum and final wind endpoint time from target ready
time, plus one second for integer timestamps. This overestimates
what eliminating all remaining solver time can save, assuming
unchanged producer rates, shared filesystem clock, and unchanged
startup and subsequent checks. It includes some work after close.
It does not bound changes that free CPU resources for inference.

| Mode | Jobs in date order | Job seconds | Approximate upper bound on savings (s) |
|---|---|---|---|
| CPU, six Slurm CPUs | 6035871, 6035895 | 582, 584 | 101, 95 |
| CPU, eight Slurm CPUs | 6035872, 6035782, 6035896 | 547, 642, 546 | 109, 127, 108 |
| One GPU for remapping | 6035710, 6035783, 6035762 | 526, 526, 526 | 97, 97, 94 |
| One GPU for remapping and balance | 6035941, 6035943 | 460, 397 | 10, 7 |
| Directional model, eight Slurm CPUs | 6036230, 6036239 | 884, 565 | 111, 53 |

All dates are in 2019. The first four rows use 8 January and
7 July, with 9 January included for the three-job rows. The
directional runs use 9 and 10 January. The first was sharing
a host with a restart. The independent station timers agree with
the checkpoint spacing. On GPU balance the first to last maps
spanned 242 and 207 s, against about 241 and 207 s for steps
2–24. The corresponding 10 January times were 331 and 331 s.

For the full GPU path the remaining margin was just 1.8–2.2%
of elapsed time. Optimize station inference first. Even on CPU
the 10 January directional run could save at most about 9%
from a faster wind loop in isolation. These bounds use actual
completion order. GPU speedups for the directional
version and sustained day-level parallelism remain unmeasured. Recheck with durable publication under shared load.

## Twelve days preceding the existing windows

Jobs ran backwards from the adjacent verified days. Each used
f65469e for joint inference and publication, d6f271c for the
two-CPU launch, 27e992e for the numerical solver and HICAR
0294a983. The exception is the [30 June recovery](#30-june-vertical-input-check)
with cdd5dfa preparation and eight CPUs. These were fresh days
in the original verification stream. No private accelerated
replays count as additional weather.

| UTC day | Weather job / s | Solve job / s | Finish job / s |
|---|---:|---:|---:|
| 2019-03-28 | 6035478 / 392 | 6035479 / 1,192 | 6035480 / 107 |
| 2019-03-29 | 6035475 / 380 | 6035476 / 1,085 | 6035477 / 120 |
| 2019-03-30 | 6035471 / 469 | 6035472 / 1,416 | 6035474 / 88 |
| 2019-06-28 | 6035647 / 485 | 6035648 / 1,280 | 6035649 / 93 |
| 2019-06-29 | 6035644 / 464 | 6035645 / 1,500 | 6035646 / 215 |
| 2019-06-30 | 6035481 / 467 | 6035561 / 1,030 | 6035637 / 191 |
| 2019-09-28 | 6035498 / 507 | 6035499 / 1,350 | 6035500 / 160 |
| 2019-09-29 | 6035495 / 370 | 6035496 / 1,091 | 6035497 / 120 |
| 2019-09-30 | 6035492 / 465 | 6035493 / 1,417 | 6035494 / 87 |
| 2019-12-27 | 6035507 / 558 | 6035508 / 1,001 | 6035509 / 114 |
| 2019-12-28 | 6035504 / 431 | 6035505 / 1,160 | 6035506 / 77 |
| 2019-12-29 | 6035501 / 465 | 6035502 / 1,417 | 6035503 / 89 |

### Cost after twelve additional days

Elapsed time from first start to final publication was 1 h
59 min 7 s with four parallel chains and recovery. Successful
stages consumed 17.70 allocated CPU-hours. Add 0.49 for the failed
strict solve and three W investigations, plus independent readback.
The 12 days added 4,986,840,946 wind bytes and 883,803,124 limit
bytes. Scaling 54 wind days and 31 limit days separately gives
3.034 and 0.533 TB. Scratch and the installation of training
inputs are separate.

Retain the existing CPU allocation model for planning. Thirty
weather stages on four CPUs averaged 450.1 s. Twenty-one solves
on two CPUs averaged 1,248.5 s. The three historical finishes
on four CPUs still average 84.7 s. Scaling these unrounded means
gives 9,408 allocated CPU-hours for 7,305 days plus validation,
staging and retries. Using the separate mean of 108.4 s over
27 verification finishes, the remaining 318 verification days
would cost about 418 allocated CPU-hours and 155 GB for the wind
and interval grids. Do not treat the short shared-node timings
as a sustained rate.

### Independent comparison over 47 days

At cdd5dfa, job 6035650 spent 228 s on two CPUs auditing the
published selection. The 47 days matched 162,432 wind values
and 42 adjacent joins. The earlier 35 daily hash pairs, seven
independent interval checks and the June vertical support
receipt all matched. The selection digest was
`1f3aa9e206eab25cdb629b53f191ca646293e517ecce530390998894f296b6c0`.
At 4fca3cc the station and interval passes reproduced the same
paired.npz with SHA-256
`730de0d38592935844b219de6f7ee5ff79d84e2dd4cfc946cbc9d1366714c8a2`.
All 28 arrays agreed with the separate scores for the previous 35
and the 12 additions. The combined sample comprises 1–8 January,
28 March–8 April, 28 June–8 July, 28 September–8 October and
27–31 December 2019. Observations and site eligibility came
from the fixed 747e56d plan. Dates do not uniformly sample the year.

| Metric | New 12 days | All 47 days |
|---|---:|---:|
| Valid hourly speeds at 48 sites | 13,250 | 51,383 |
| Point MLWind speed MAE, m/s | 1.242 | 1.259 |
| Point blend speed MAE, m/s | 1.216 | 1.250 |
| Grid blend speed MAE, m/s | 1.305 | 1.324 |
| Hybrid speed MAE, m/s | 1.245 | 1.264 |
| Valid vector observations at 19 sites | 5,466 | 21,392 |
| Pooled mean vector error, grid blend → hybrid, m/s | 1.981 → 1.822 | 2.045 → 1.864 |
| Pooled angular MAE above or at 1 m/s | 35.52° → 35.77° | 38.31° → 38.27° |
| Pooled angular MAE above or at 2.5 m/s | 21.50° → 21.50° | 25.60° → 24.83° |

Speed MAE weights stations equally. Pooled vector and angle scores
weight individual reports equally. The point controls have access
to a larger reporting network than the dated grid. Use the grid
blend to isolate the value of the diagnostic step. Decomposing
the 0.181 m/s pooled vector improvement over the six orders of
factor replacement assigns 0.111 to speed, 0.052 to within-hour
cancellation and 0.018 to direction.

The following comparisons give each station equal weight for
**every** metric. Changes are hybrid minus control. The middle
interval uses 5,000 spatial resamples of 50 km tiles conditional
on these dates. The last range drops each of the five contiguous
periods in turn. It measures sensitivity to the periods included.

| Metric and control | Sites better | Change | Spatial interval | Omitting one period |
|---|---:|---:|---:|---:|
| Speed vs grid blend, m/s | 36/48 | −0.060 | −0.091 to −0.030 | −0.067 to −0.053 |
| Speed vs point blend, m/s | 27/48 | +0.014 | −0.046 to +0.083 | +0.007 to +0.020 |
| Speed vs MLWind, m/s | 28/48 | +0.005 | −0.060 to +0.078 | −0.008 to +0.019 |
| Vector vs grid blend, m/s | 19/19 | −0.181 | −0.243 to −0.131 | −0.190 to −0.169 |
| Direction ≥1 m/s vs grid blend | 8/19 | +0.02° | −0.82° to +0.83° | −0.30° to +0.33° |
| Direction ≥2.5 m/s vs grid blend | 12/19 | −0.72° | −1.49° to +0.02° | −0.93° to −0.42° |

Sample means remain unsuitable for annual verification. Across 48
sites the mean absolute difference between the observed sample
mean and the observed 2019 mean was 0.202 m/s, reaching 0.634 m/s.
Five sites exceeded 0.5 m/s. Restricting to the 31 sites with
at least 90% reporting in every month gave 0.207 m/s. Errors
of station means **on the selected hours** were 0.725 m/s for
MLWind, 0.757 for the point blend, 0.838 for the gridded blend
and 0.747 for the hybrid. No new independent HICAR overlap arose.

### Strong winds and uncertainty over 47 days

Count hourly speeds strictly above 8 m/s. The hybrid gained
205 hits over the gridded blend (518 vs 313 of 2,285) at a
cost of 96 additional false alarms (395 vs 299). At the 12
high-TPI sites it detected 487 of 1,860, versus 271 for the
blend. High-site speed MAE remained worse than point MLWind
(2.075 vs 1.913 m/s). TPI describes surrounding terrain and
does not certify instrument exposure.

| Valley predictor, 13 sites | MAE, m/s | Hits out of 302 | False alarms | Hits given the observed count per site |
|---|---:|---:|---:|---:|
| Gridded REA-L | 1.509 | 196 | 598 | 158 |
| Dated gridded GP | 1.262 | 0 | 0 | 158 |
| Point MLWind | 1.246 | 7 | 60 | 174 |
| Gridded blend | 1.211 | 28 | 136 | 160 |
| Hybrid | 1.160 | 14 | 97 | 155 |

For the last column use `strong_ranking.select_hours` with
invalid reports scored −1 and the actual event count per site.
This retrospective diagnostic supplies information unavailable
to the model. It shows that the hybrid ranked many strong hours
highly within a site, but did not beat the blend in ranking them.
On the 302 events, the mean observed speed was 10.94 m/s vs
9.42 for grid REA-L, 4.24 for the dated GP, 5.54 for the grid
blend and 5.15 for the hybrid. The dated GP already suppresses
the tail before projection. The 12 additions contained 39 valley
events across three sites. The hybrid missed all 39. Among the
five 10 m non-rooftop valley sites, all 133 events in the 47-day
selection occurred at VSMAD. The hybrid detected one. The other
eight installations accounted for 169 events and 13 hits.

Across 51,383 reports, reconstructed nominal 90% limits covered
90.66% overall, 85.17% at high sites, 92.67% in valleys and
59.69% for observed speeds above 8 m/s. All 921 misses in that
last group were above the upper limit. Average width was 5.02 m/s
overall and 9.54 m/s for strong events. Keep the limits experimental.

Only 29 days have packed grids. All 33,408 limit pairs matched
the reconstruction within outward rounding below 0.005 m/s.
Coverage on the corresponding 31,775 reports changed from 90.77%
to 90.90% with packing. Conditional on the **analysed** speed
being above 8 m/s, coverage was 84.28% on 458 reports. Conditional
on the **observed** speed exceeding that threshold it was 55.85%
on 1,264 reports. The former asks how intervals perform when
the product indicates strong wind. The latter tests how often
the intervals contain observed extremes including missed events.
