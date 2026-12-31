# Qualification of the Swiss 250 m wind analysis

**Keep the 24-level solver fixed for independent evaluation.**
[All 240 months](#extending-the-inventory) have catalogue entries
for the inputs to 175,320 hourly analyses. The [station calendar](#historical-pilot)
also passed the 20-year scheduling check. The archive still needs
daily decoding and validation. Production remains unqualified.
The [joint daily workflow](terrain_calibration.md#calendar-endpoints-and-restart)
passed readback of winds and speed limits for 1–4 January 2005
and 31 December 2024. It has 7,300 historical days left.
The [current estimate](terrain_calibration.md#cost-after-twelve-additional-days)
for this workflow is **9,400 allocated shared CPU-hours, zero GPU
node-hours and 3.57 TB** for the three 10 m fields and experimental
limits. Budget separately for staging, validation and retries.
See the [storage comparison with MLWind](terrain_calibration.md#hourly-storage-and-the-mlwind-comparison).

The [directional pilot audit](terrain_calibration.md#national-cpu-cost-including-readback)
uses 24 national days per year in 2019 and 2023. Both samples
scale to 3.56 TB. The 2023 rate implies 9,229 CPU-hours for
production and 1,168 for verification. With one producer per
host the 2019 rate scales to
9,463 allocated CPU-hours for production plus 1,054 for independent
verification. Including the four days that shared a host raises
the mixed estimate to 11,411 plus 1,048. These alternative costs
apply to the streamed research workflow. Keep the original staged
estimate separate.

The [matched 2023 sample](terrain_calibration.md#verified-24-day-replication-in-2023)
confirmed lower hourly speed error than the grid blend. Most
of the reduction in mean square error came from station means.
The hybrid missed all 120 strong valley reports. The advantage
over MLWind in estimated annual means changed sign across years.
A [forcing recovery test](README.md#recovering-an-interior-forcing-endpoint)
reproduced both affected hours of a previously verified day
from a fresh archive request. Permanent gaps remain unresolved.

Keep the 250 m cell as the primary forecast for verification.
The [within-cell station estimate](terrain_calibration.md#sampling-the-wind-inside-a-250-m-cell)
preserved the mean speed and vector and improved prominent-site
speed on five additional days. It also increased valley speed
error on all five. Neither this estimate nor its uncertainty
is qualified for a finer-resolution product.

The [concurrent replay](terrain_calibration.md#concurrent-station-and-wind-replay)
matched 8 January and 7 July 2019 exactly, including the packed
uncertainty fields. With eight allocated CPUs, the two cases took
536 and 547 s on one CPU host versus 526 s each with one GPU on
a different host. A third CPU run took 789 s on a busier host.
The tests include inference, checks and private publication. The
CPU replay also recovered the GPU job's two interrupted station
maps.

The [blind trial on 9 January](terrain_calibration.md#blind-comparison-on-9-january-2019)
matched serial CPU, streamed CPU and streamed GPU results exactly
through durable publication and independent station readback.
With the same compiled vertical code on one shared CPU host,
streaming cut elapsed time from 1,127 to 642 s. One GPU for
remapping on a different host took 526 s. Keep four station
inference threads for exact replay. A two-thread test changed
the target slightly and failed the exact comparison. Repeat historical cases and test
recovery from input exceptions before changing the cost estimate
or replacing the staged workflow. The private trial remains
separate from the 47-day selection. It missed all 33 strong
valley hours on this date.

With [four station threads on six allocated CPUs](terrain_calibration.md#smaller-cpu-allocation-with-four-inference-threads),
8 January and 7 July replays averaged 583 s with exact results.
Eight CPUs averaged 546.5 s. Six saved 20% in allocated CPU time.
[Moving the terrain adjustment and pressure solve to one GPU](terrain_calibration.md#coupled-gpu-balance-with-live-station-inference)
in addition to both remaps averaged 428.5 s with eight host
CPUs. Seventeen wind values differed by at most 2.39e-7 m/s.
Waiting for and reading station maps took 60% of elapsed time
through wind file close. Prefer six CPUs for economical exact
replays. Test GPU balance for lower latency. Both estimates
come from two days with private scratch publication.

A [timing check of 12 jobs](terrain_calibration.md#how-much-more-can-the-wind-solver-save)
found the last wind endpoint ready at least 108 s before the
last station map in every case. With unchanged producer times,
faster wind processing alone could save at most about 7–10 s
on the two GPU balance days. Prioritize station inference and
test concurrent publication before revising the cost estimate.

The [directional correction](terrain_calibration.md#wind-direction-relative-to-the-terrain)
reduced point speed error against MLWind and the dated blend in
2019 and 2023, including with a 10 km exclusion for calibration and
hourly conditioning. On the [three projected days](terrain_calibration.md#bounded-directional-correction-after-projection),
the bounded version improved speed and vector errors in July 2020
and January 2023. Overall storm errors were nearly unchanged.
It left strong valley winds unresolved and increased speed jumps
at parent grid boundaries in all 72 hours.
[Interpolating the correction inputs](terrain_calibration.md#interpolating-wind-components-for-the-directional-correction)
reduced the additional jump by 29–46% on the three national days.
Reconstructed intervals missed 34 of 54 strong valley winds.
[Interpolating the GP weather too](terrain_calibration.md#interpolating-the-gp-weather-predictors)
reduced the excess jump of the statistical target by 82–91% around
the held-out sites. After the [national pressure solve](terrain_calibration.md#national-winds-with-all-gp-weather-interpolated),
the magnitude of the hourly boundary excess fell by 76–97% for
speed and 77–98% for vectors, averaged by day against the original
hybrid. Only July showed a clear additional station benefit from
interpolating the GP inputs. The trial detected 8 of 49 strong
valley winds during the storm, with 27 false alarms. Its nominal
90% limits covered 2,975 of 3,302 reports overall and only 20 of
54 strong valley winds. [Repeating the solve without the correction](terrain_calibration.md#separating-interpolation-from-the-bounded-correction)
showed that GP interpolation alone reduced the speed discontinuity
by 86–96%. Adding the bounded correction reduced speed MAE by
about 0.071 m/s in both July and January. It left the eight storm
valley hits unchanged and added two false alarms. These private
replays used prepared inputs, so the streaming timings above still
refer to the original workflow.

On the [47 selected 2019 days](terrain_calibration.md#statistical-targets-on-47-days-in-2019),
the corrected statistical target improved over the interpolated GP
at 39 of 48 sites before projection. The overall MAE was 1.201
versus 1.355 m/s. Differences against point MLWind and the original
projected hybrid remain uncertain. The corrected target missed
298 of 302 strong valley winds. On [three projected days in
2019](terrain_calibration.md#projected-comparison-on-three-days-in-2019),
the candidate reduced speed MAE by 0.002–0.044 m/s against
the original hybrid. Only 8 January showed a clear improvement.
Both versions detected six of 71 strong valley winds. The
candidate's nominal 90% range covered 23 of those 71.
Continue to investigate the misses on development cases before
extending the comparison to unexamined periods.

The [standalone candidate](terrain_calibration.md#restarting-the-directional-candidate)
passed single-hour projection and repeat publication at both
archive endpoints using prepared predictors. Keep it experimental
and separate from the original verification and archive. Its
24 hourly station maps took 491.5 s on four CPUs across the
interrupted and resumed attempts for 1 January 2023. Both targets
and the limits calculated on reference winds matched exactly.
The [three-hour timing test](terrain_calibration.md#cost-of-station-inference)
reduced warm station steps from 20.40 to 17.96 s with concurrent
interpolation and tree evaluation, then to 14.84 s using shorter
strips near the boundary. All five map fields matched exactly
on 1 January 2023. These rates exclude first-hour startup.

The [CUDA station trial](terrain_calibration.md#accelerating-the-station-posterior)
cut warm inference from 15.92 to 7.14 s per hour on one
normal-shared GPU with four host CPUs. All five station fields
and the limits packed on reference winds matched for nine
national hours across three dates. Inference including setup
took 26% less time.

The [coupled GPU replay](terrain_calibration.md#sharing-one-gpu-between-inference-and-projection)
ran station inference, remapping and balance on one normal-shared
GPU. The 8 January 2019 restart recovered two maps. On 9 January
the full fresh run took 471 s against 623 s on CPU, with eight
host CPUs each and private durable publication. The GPU retained
every wind speed and packed limit over both days. Thirteen
vector components differed by at most 5.97 × 10⁻⁸ m/s. The
single fresh pair does not establish sustained throughput.
[Timing bounds](terrain_calibration.md#where-more-overlap-could-help)
favor reducing station startup and measuring concurrent fresh
days before adding a separate writer.

[Four simultaneous fresh jobs](terrain_calibration.md#four-simultaneous-directional-replays)
on one normal-shared node completed in 718 s, or 481 simulated
days per wall day. Each date was run twice. On 9 January the
station and wind loops both slowed. At this batch rate, 7,305
days project to 364 elapsed node-hours, 1,455 individual GPU-hours
and 11,639 allocated host CPU-hours. Use this for four-way
capacity planning in place of the idealized 239 node-hours.
The GPU repetitions agreed bit for bit on every stored variable.
Only provenance attributes changed. The short trial cannot
establish sustained throughput.

The [live directional pilot](terrain_calibration.md#streaming-the-directional-correction-through-publication)
restarted 8 January 2019 and reproduced both 8 and 9 January
exactly. A new day, 10 January, took 565 s on eight CPUs
through durable publication. The fresh 9 January replay took
884 s while sharing a host with the recovery. Keep the original
budget until matched tests quantify the effect of concurrency.

On [eight additional 2019 dates](terrain_calibration.md#eight-additional-days-in-2019),
the directional hybrid scored 1.102 m/s speed MAE compared with
1.217 for the grid blend and 1.182 for MLWind. The difference
against MLWind remains uncertain. Vector error fell by 0.091 m/s
even against a blend using the corrected cell speeds. The model
missed all 24 strong valley observations. Four days on separate
shared CPU hosts took 566 s together. Four different days on a
single shared host took 1,303 s. Account for placement when
testing throughput. Keep the candidate experimental.

[Matching station means across years](terrain_calibration.md#which-part-of-the-speed-distribution-changes-the-mean)
showed persistent errors even when capping both predictions and
observations at 8 m/s. At 22/23 sites the directional model's
capped mean bias kept its sign. A [2020 terrain substitution](terrain_calibration.md#replacing-station-terrain-under-identical-weather)
raised hourly GP speed MAE at the 12 high sites from 1.708 to
1.910 m/s under fixed weather. Restoring only the station's
500 m topographic position index reduced MAE to 1.736. Bilinear
interpolation raised it to 2.147. Check the grid and station
terrain definitions before changing the projection. This is
a point-model development test, separate from the projected
verification.

[On 10 January](terrain_calibration.md#verification-on-10-january-2019)
the projected model had speed MAE of 1.369 m/s against 1.404
for the grid blend and 1.356 for point MLWind. Neither difference
was decisive. The model improved vector error against the grid
blend but missed all 76 strong station-hours. REA-L detected 28
with 53 false alarms. Nominal 90% limits covered 42 of 76 strong
winds. The [station update](terrain_calibration.md#where-the-strong-winds-were-lost)
removed all 51 hits in the remapped background. Two weaker
updates raised overall error on all four test dates before
projection. Keep the current experimental update.

A [separate point classifier](terrain_calibration.md#estimating-strong-wind-probability-directly)
reduced mean absolute station frequency error by 1.22 and 1.32
percentage points against the shifted blend in 2019 and 2023.
The gain persisted with a 10 km exclusion. The sum of probabilities
remained about one third below observed counts at high sites.
The model has yet to demonstrate calibrated probabilities or
an improvement over the earlier conditional distribution.

[Direct upper quantiles](terrain_calibration.md#direct-upper-limits-for-the-directional-wind)
increased strong-wind misses when blended into the existing
upper limit. Selective widening recovered 122 of 10,473 strong
upper misses in the two point transfer years, 118 at COV.
Keep the current limits for national pilots.

[Sensor height and exposure tests](terrain_calibration.md#exposure-network-composition-and-sensor-height)
gave no robust reason to change the directional fit at the 17
non-rooftop 10 m masts. Only one was a high-TPI site. With
[2020 weather and 20 reporting patterns](terrain_calibration.md#twenty-reporting-networks-under-fixed-weather),
the median range of annual point estimates at 48 sites was
0.017 m/s. Ricken had a range of 0.280 m/s, largely due to
Ebnat-Kappel. [Fixing membership at 19 sites](terrain_calibration.md#reporting-changes-under-different-weather)
reduced Ricken's range to 0.001 m/s but raised overall hourly
MAE by about 0.02 m/s in both transfer years. A 2020 adjustment
reduced mean shifts against the actual network by 76% and 70%
under the 2005 reporting pattern. Its benefit for observed
changes was uncertain without Ricken. Keep actual reports.

[Opposing terrain slopes](terrain_calibration.md#can-a-pass-be-distinguished-from-a-sheltered-valley)
reduced valley false alarms, mostly at Kesch. Valley hits fell
from 90 to 70 in 2019 and from 46 to 38 in 2023. At Mattmark
when REA-L gave 6–7 m/s, the observed wind exceeded 8 m/s in
47–51% of reports in all three years. The ten closest training
sites by terrain gave 13% on pooled 2020 reports. Keep the
original fit. At the 23 stations with joint monthly coverage,
opposing slopes reduced the point MAE of annual means from
0.538 to 0.489 m/s in 2019 and 0.537 to 0.495 m/s in 2023.
This subset excluded Mattmark, Kesch and Flüela Hospiz.

In [12 national hours](terrain_calibration.md#station-availability-after-mass-projection)
the mean absolute difference between the 2005 reporting pattern
and actual availability was 0.06956 m/s before projection and
0.06839 m/s afterwards. At Ricken all 12 projected changes were positive, averaging
+0.248 m/s. These windows had above-median network sensitivity.
Do not infer an annual shift. Neither sparse network remedied
the 13 missed strong valley hours.

The [spatial adjustment](terrain_calibration.md#spatial-transfer-of-the-reporting-adjustment)
trained at 489 other locations reduced mean absolute shifts
under the 2005 reporting pattern by 65% and 54% for 2019 and
2023 before projection. Annual mean error against observations
decreased in 2019 and increased in 2023. Both changes remain
uncertain. Strong wind hits fell in both years. Leave the
adjustment out of the production workflow.

The earlier [conditional correction](#conditional-speed-correction)
reduced hourly and annual-mean speed error at withheld stations
against the dated blend in 2019 and 2023. The gain persisted
with a [10 km exclusion](#excluding-stations-within-10-km).
On the [national trials](#conditional-national-trials), the
correction increased storm error and false alarms. A
[bounded update](terrain_calibration.md#three-national-replays)
reduced the additional false alarms from 28 to five and lowered
error on the other two days. Retain the original solver and target
for the frozen comparison. A complete year of projected winds
is still missing.

Across [47 days in five periods](terrain_calibration.md#independent-comparison-over-47-days)
in 2019, the hybrid reduced equal-site speed MAE from 1.324 to
1.264 m/s versus the gridded blend at 48 sites. Pooled mean
vector error fell from 2.045 to 1.864 m/s. All 19 vector sites
improved. Omitting any one period retained both gains. The
point blend and point MLWind scored 1.250 and 1.259 m/s on speed.
Spatial resampling left the speed differences against the point
controls and the angular change against the grid blend unresolved.
The projected year still lacks 318 days. The [point control ranking](terrain_calibration.md#how-representative-are-the-sampled-means)
changed between 32 days and a complete year.

The hybrid detected [14 of 302 strong valley winds](terrain_calibration.md#strong-winds-and-uncertainty-over-47-days).
The dated GP before projection did not exceed 8 m/s at any
valid valley report. Reconstructed 90% limits covered 90.66%
overall, 85.17% at high sites and 59.69% above 8 m/s observed.
Avoid using the limits as warnings.

In [two fixed-weather grid tests](terrain_calibration.md#reporting-changes-after-mass-projection)
the reduced 2005 network shifted daily mean wind speed by
over 0.1 m/s across 24.1% of supported cells during the storm
and 3.8% on the summer day. Assess local network sensitivity
before using this method for climate trends.

The [2023 national day](#independent-national-day-in-2023)
also showed lower speed and vector error than the gridded blend.
On [two December days](#hicar-during-the-final-two-days-of-2019)
the hybrid beat HICAR on speed MAE, while HICAR led on vector error.

For [1–7 January](#seven-consecutive-days-in-january) the hybrid
scored 1.597 m/s for speed against 1.618 for the gridded blend
and 1.541 for point MLWind. Nominal 90% coverage fell to 53.5%
at high sites. The week shares six days with the 24-day sample.
The [annual station controls](#independent-2019-point-benchmarks) show that short samples
can reverse the ranking of site means. Complete the full 2019
comparison before interpreting annual skill. The [existing workflow](terrain_calibration.md#cost-after-twelve-additional-days) uses CPU allocations only.

The [2023 annual controls](#independent-replication-in-2023)
show persistent bias in annual means across the two reserved
years. In the [fixed-weather experiment](#twenty-reporting-masks-under-fixed-weather)
network changes shifted the predicted annual point mean by
nearly 0.2 m/s at one site. Assess network changes locally before
interpreting trends.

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

### Historical verification coverage and changes of installation

At a04ade0 build a private [verification panel](README.md#dated-verification-and-input-audits)
for the 19 SwissMetNet sites among the 48 Swiss holdouts. Check the
83 site exclusions and conditioning IDs against all 240 calendar
packages. The 175,320 UTC intervals from 2005 through 2024 contain
2,724,395 corrected speeds from eligible installations, including
10,979 reported zeros. Of these speeds, 1,692,623 come from 10 m
masts with no recorded roof height above zero. There are 75,699
missing readings within eligible windows and 530,986 site-hours
outside them. No eligible finite speed was outside 0–75 m/s.
The first 48 hours match the four opening masts. The full run
reproduces January 2005 and 2020 from the pilot.

Date installations by UTC interval end. Omit start and end dates
because a move time is unknown. Use heights from 6 through 15 m.
Assign years and months by interval start. Six holdout IDs have
multiple installation records. None crosses a 250 m cell boundary,
but COV and KLO have different recorded heights across installations.
Only GRE meets 90% coverage every calendar month throughout. Its
installation ID changed in December 2010 at unchanged nominal
height. No single installation met this coverage cut for 20 years.
The panel gives observed scalar speeds, without continuous vector
coverage or partner sites. It does not make the weather in these
years independent of the underlying MLWind training.

Over the eligible timestamps of the earlier 2019, 2020 and 2023
point comparisons, all 166,086, 166,077 and 165,890 shared speeds
respectively agree exactly. The additional 332, 247 and 131 speeds
in the corrected source were all zero. Preserve these separately.
Including them changed directional speed MAE by less than 0.001 m/s
in each year on the common 8,758-hour calendar.

**Conditioning observations.** At e54a281 independently reconstruct
the 121-site input series from the corrected CSV with the historical
date, height, distance and positive-speed filters. All 16,237,849
retained values and the missing positions agreed with the monthly
packages. The 2005 and 2020 pilot totals reproduced. Across all
years, 4,773,935 site-hours had no qualifying installation, 150,310
were missing within a qualifying window and 51,626 were zero.

These 121 input sites are separate from the holdouts. The 19 sites
in the [fixed membership control](terrain_calibration.md#reporting-changes-under-different-weather)
each have two installation IDs with retained reports. Four have
coordinate differences of at least 10 m. BOU changed from 10 to
10.5 m and ORO from 15 to 10 m. Fifteen of the 19 have nominal
10 m height and no roof throughout their retained records.
Metadata changes flag possible discontinuities. They cannot
establish a shift in observed winds.

### Separating verification coverage from input availability

At faa6d83 replay the historical **verification** masks on fixed
modern weather. For every reporting year, match UTC start month,
day and hour after dropping leap day and the final two hours.
Require positive readings in both calendars for at least 90% of
the 8,758 hours at each site. Only the availability flag comes
from the historical holdout. Use modern observations and modelled
point winds throughout. The 2005 mask retains BRL, BUF, GRE and
SCM. The 2024 mask retains all 19. Each site counts equally.

Separately change the directional model's **conditioning** from
the 2005 input mask to the actual weather year's network. Retain
the same 2020 fit. The full comparison reproduced the 2019 pilot.
Values are hourly speed MAE in m/s before gridding or projection.

| Weather | Verification mask | Matched reports | 2005 input mask | Actual inputs |
|---|---:|---:|---:|---:|
| 2019 | 2005 | 34,217 | 0.782 | 0.748 |
| 2019 | 2024 | 165,383 | 1.046 | 1.024 |
| 2023 | 2005 | 34,124 | 0.815 | 0.782 |
| 2023 | 2024 | 165,223 | 1.028 | 1.003 |

Averaging changes over the two possible orders, expanding the
verification sample contributes +0.270 and +0.217 m/s to the
apparent change. Denser conditioning contributes −0.029 m/s in
both years. Under 2019 weather, strong observations account for
539 of 34,217 reports in the smaller comparison and 9,444 of
165,383 in the larger one. The samples differ in difficulty.

Even the ranking by MAE of site means changes. With actual inputs
and 2019 weather, raw station REA-L scores 0.129 vs 0.320 m/s for
the directional correction on the early sample. With the recent
sample these errors are 0.576 and 0.572. For 2023 the corresponding
pairs are 0.157 vs 0.389 and 0.615 vs 0.569. These are descriptive
sensitivities with only four early sites. For comparisons across
periods, report the changing sample alongside scores on common
sites and hours. Split results by installation when assessing
discontinuities. Neither this test nor the fixed input network
establishes trend homogeneity.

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

## Surface shear sensitivity

The original horizontal interpolation takes winds near fine terrain that
can be far above the coarser ICON surface. At the 12 high sites, the mean
terrain difference was +171 m. For the February storm the raw estimate
averaged 26.87 m/s there and the projected estimate 26.57, compared with
11.15 observed. Most of this discrepancy is already present before projection.

At 11c4b9b, job 6033267 first reproduced the 129 × 129 CHA control. Job
6033270 repeated the comparison on the Swiss grid for the same three hours
with the same 83 exclusions. For each level at height z above local terrain,
r is the positive part of the terrain rise above remapped ICON HHL and z0
is the corresponding 1 km ICON roughness predictor. Multiply the background
horizontal components by

```text
1 + [log(1 + z/z0) / log(1 + (z+r)/z0) − 1] exp(−max(z−10,0)/100).
```

Lengths are metres. This neutral log-profile sensitivity holds input W and
density fixed and leaves lower terrain unchanged before projection. The
100 m decay and use of coarse z0 are assumptions. A neutral surface profile
need not extend to the inferred reference height. All six national reference
maps reproduced prior speed and component samples at the 48 stations within
0.00002 m/s. Every output passed the scalar/vector and face residual checks.

| 2020 speed MAE in m/s | Diagnostic | With shear | Hybrid | With shear | Hybrid MAE change, 95% spatial interval |
|---|---:|---:|---:|---:|---:|
| Jan 14, 01 UTC | 1.378 | 1.458 | 1.190 | 1.294 | +0.104 [+0.043, +0.179] |
| Feb 11, 02 UTC | 6.892 | 4.601 | 2.802 | 2.817 | +0.015 [−0.303, +0.375] |
| Jul 15, 14 UTC | 1.307 | 1.142 | 1.022 | 0.999 | −0.022 [−0.087, +0.057] |

February high-site diagnostic MAE fell from 15.42 to 6.77 m/s. The change
in the hybrid at the 23 sites above 8 m/s was adverse. MAE rose from 3.09
to 3.53 m/s as mean speed fell from 10.32 to 9.44 m/s against 12.53 observed.
Retain the original hybrid. Calibrating an isolated projection does not
ensure better station-conditioned winds. Full-grid peak diagnostic speeds of
77.31 and 68.39 m/s also warrant an audit of exposed grid cells.

## Vector verification

At 8efcedf job 6033271 retrieved ten-minute SwissMetNet speed and direction
for the same three hours and rotated the original HICAR 200 m vector means
into east and north components. At 1154e00 the 19 SwissMetNet target stations
each supplied six distinct, consecutive observations per hour with both quality
flags at least 4. Arithmetic mean speed agreed with the matched station target
within 0.051 m/s. Wind installation coordinates agreed to within 2 m. Generic
station coordinates can differ by hundreds of metres. The reference vector
is the average of the six vectors derived using meteorological direction.
It cannot capture variability within each ten-minute interval.

| Method | Mean vector error in m/s | Vector RMSE in m/s | Direction MAE in degrees | Direction RMSE in degrees |
|---|---:|---:|---:|---:|
| REA-L | 2.771 | 3.840 | 18.24 | 32.41 |
| HICAR | 2.648 | 4.228 | 19.12 | 31.93 |
| Diagnostic | 2.901 | 4.906 | 17.01 | 29.16 |
| Hybrid | 2.197 | 2.756 | 16.68 | 28.31 |
| Diagnostic with shear | 2.394 | 3.202 | 16.89 | 29.09 |
| Hybrid with shear | 2.323 | 2.941 | 16.66 | 28.37 |

Mean vector error averages the magnitude of the two-component error over
57 station-hours. Circular errors use the 31 with observed scalar mean at
least 2.5 m/s. HICAR had the lowest vector error in January and July. The
hybrid's pooled advantage came from February. Restricting to 12 non-roof
10 m installations gave mean vector errors of 2.008 hybrid, 2.290 HICAR
and 2.288 REA-L across 36 station-hours. Small directional differences on
three selected hours provide insufficient evidence for a general ranking.

## Independent test design and network dependence

At aa46e2a, pp-short job 6033272 checked current MLWind station and grid
time coordinates. The station training partition contains 529 IDs, with
no overlap among 83 test targets. Validation uses 529 context and 156
target IDs, disjoint from the test targets. Ending timestamps run from
January 1 at 00 UTC through December 31 at 00 UTC in training years 2018,
2022 and 2024. Validation years are 2017, 2021 and partial 2025. The
retained partitions support this audit. The original training dataset
has since moved, so exact historical training identity remains a limitation.

The available station and grid predictors both start at 2010-01-01 00 UTC.
They have continuous time axes through the end of 2024. This leaves
43,823 requested ending hours to reconstruct, starting at 2005-01-01 01 UTC
through 2009-12-31 23 UTC. Checking coordinates does not verify that every
data chunk is readable. No extrapolation of the delivered GP maps across
the missing years has been qualified.

The design at 19851ae uses full parent arrays and the same site split.
Temporal exclusions refer to wind intervals by their ending UTC timestamp.
All 8,760 hours in 2019 avoid the training and validation timestamps even
with a one-hour margin, yielding 396,835 available Swiss station-hours.
In 2023 the hour ending 2024-01-01 00 UTC overlaps training. Omitting that
hour and the preceding one for adjacent predictors leaves 8,758 hours
and 396,534 station-hours. Keep 2019 as the complete independent year.
The same audit finds one validation timestamp at the end of the 2020
development year. No 2019 or 2023 skill scores enter development.

The closest eligible context site to a Swiss test station is 530 m away.
Six of 48 targets have a context neighbour within 1 km and 41 within
10 km. Excluding all 109 IDs within 10 km of any Swiss test station
leaves 576 possible context sites. The 2020 simultaneous exclusion replay
used the frozen GP, same targets, same weather and a mean of 398.47
reporting context sites per hour. The first 24 hours of the annual replay
matched the pilot exactly. This tests posterior conditioning, without
retraining the GP or running the 3D solver for a year.

| 2020 equal-site result | Hourly MAE in m/s | MAE of annual means in m/s | Pooled CSI above 8 m/s |
|---|---:|---:|---:|
| GP, full | 1.2032 | 0.7436 | 0.2294 |
| GP, 10 km exclusion | 1.2272 | 0.7397 | 0.2192 |
| Cheap point blend, full | 1.1615 | 0.7337 | 0.2466 |
| Cheap point blend, 10 km exclusion | 1.1801 | 0.7298 | 0.2415 |

The GP hourly MAE rose at 37 sites. The change averaged +0.0240 m/s,
with 95% temporal interval +0.0209 to +0.0267 for the 48 sites using
2,000 paired seven-day circular block resamples. Predicted full-year site
means changed by −0.154 to +0.356 m/s. Only SLFZNZ shifted by more than
0.2 m/s in absolute value. A slight improvement in aggregate annual MAE
therefore coexists with a local sensitivity to conditioning.

## Daily national throughput

Balfrin pp-short job 6033266 at f1ea93f with HICAR pin 0294a983 used
one exclusive CPU node, eight requested CPU threads, the grid from
6033247 and the delivered hourly MLWind product on 11 February 2020.
It processed 25 endpoints using the next day's 00 UTC cycle at midnight
and published a single 24-hour NetCDF. The Slurm elapsed time was 915 s.
The measured extraction and decoding steps totalled 149.66 s. The driver
took 702.32 s to publish, including 653.98 s in the hourly loop. The loop
averaged 27.25 s per interval. The second invocation verified restart in
4.34 s. The audit confirmed 24 distinct intervals without omissions,
overlap or conflicting inputs. No GPU work was needed for this replay.

A flat extrapolation of 915 s × 7,305 days gives 1,857 CPU node-hours.
This includes cold starts, delivered target mapping, original wind retrieval,
remapping, projection, scratch publication, restart and audit. It excludes
predictor reconstruction, GP inference, static preparation, archive transfers,
retries and queue time. Cache conditions and strong-wind file compression may
differ across days. No throughput claim for the full historical chain follows
from this one day.

Local readback at d686a10 verified the transferred checksum, exact LV95
coordinates, support, time bounds, nonnegative speeds and consistency with
both vector components across the full day. Speed ranged from 0.039 to
43.288 m/s. The maximum was at E 2632125, N 1103625 at 07 UTC. Minimum
mean absolute change between consecutive maps was 0.370 m/s. Maximum
residual was 1.73 × 10⁻¹³ kg m⁻² s⁻¹ or less. At 410,946,940 bytes per
day including coordinates, compression and metadata, the corresponding
storage scenario is 3.00 decimal TB. This excludes intermediates, replicas
and any future uncertainty fields.

The 02 UTC comparison with the separately withheld job 6033250 verified
matching domain, source revisions, both forcing endpoints, weights, geometry
and support. Across 1,372,000 fully supported cells the absolute speed
difference averaged 0.100 m/s, with 95th and 99th percentiles of 0.380
and 1.147 m/s and maximum 10.228 m/s. This measures sensitivity to using
the operational versus replayed GP inputs. It is neither an error against
observations nor an uncertainty bound. Keep the engineering day separate
from held-out skill evaluation.

## Reconstructing the pre-2010 national inputs

### Matched storm-hour comparison

At 537dc40, pp-short job 6033298 retrieved REA-L for 11 February 2020 and
reused the opening 2005 GRIB files from 6033129. The 45 s job computed
UTM 32N barycentric weights for 98,050 LV95 parent cells and 21 GP sites,
reconstructed both sets of meteorological predictors and selected the
directional exposure at 250 m. This time includes one new retrieval, two
decodes and station and grid interpolation. It excludes GP inference.
Static topography came from the existing MLWind predictors. The station
coordinates were those of the GP, after screening the installations for
displacements below 50 m.

At 7a9969e, two frozen GP predictions for 11 February 2020 at 02 UTC used
the same 21 contemporary reports. One used the archived predictors and one
the reconstructed predictors. The 10 m hourly REA-L speed predictor differed
by 0.000375 m/s on average and at most 0.01378 m/s. Over 1,568,800 cells
the absolute GP speed difference averaged 0.000163 m/s, with percentiles
95 and 99 of 0.000529 and 0.000939 m/s. The maximum was 0.446 m/s.

Readback at fd00137 identified 42 parent cells where the nearest five-degree
sector changed. Of 600 child cells with changed terrain exposure, 249 had
absolute speed changes above 0.01 m/s and 46 above 0.1 m/s. Maximum difference
elsewhere was 0.00589 m/s. This is a reconstruction check with one weather
situation and a sparse network. It does not establish observed accuracy or
equivalence of individual maps. Retain the sector convention for comparability
and test daylight, calm conditions and the boundary between archived and
reconstructed predictors before adopting it.

### Observation support and the 2010 boundary

At 9c923dd the corrected SwissMetNet series was intersected with GP context
IDs and dated 6–15 m installations less than 50 m from the GP coordinates.
Exclude change dates, zero and invalid reports and all test IDs. This screen
is stricter than the earlier coverage inventory. Across all 43,823 missing
predictor hours there were 17–77 eligible observations, averaging 48.76.
All 77 candidate stations had unambiguous terrain values in all 72 sectors
of the 2020 lookup. The median and 95th percentile below are distances from
the 48 Swiss evaluation locations to the closest reporting context site,
pooling site-hours. These distances measure observation coverage alone.

| Year | Hours | Minimum reporting | Mean reporting | Median km | 95th percentile km |
|---|---:|---:|---:|---:|---:|
| 2005 | 8,760 | 17 | 23.50 | 23.20 | 39.76 |
| 2006 | 8,760 | 22 | 37.50 | 18.31 | 33.40 |
| 2007 | 8,760 | 45 | 50.52 | 15.28 | 28.24 |
| 2008 | 8,784 | 51 | 61.35 | 14.26 | 25.14 |
| 2009 to 31 December 23 UTC | 8,759 | 60 | 70.88 | 13.81 | 25.14 |

The first archived timestamp is 1 January 2010 at 00 UTC. All 76 stations
passing the historical rule at that instant were among the 218 reporting in
the archived context. At a7af130 job 6033378 extracted 168 hours of archived
station predictors and conditioning data starting at that timestamp. The
frozen GP used either the fixed 76 IDs or all available context stations
with identical archived predictors and identical values for common reports.
The first hour reproduced the single-hour pilot exactly. It gave a mean
absolute difference of 0.033 m/s across the 48 Swiss evaluation locations.

Over 168 hours the available station counts averaged 75.60 and 224.62.
Across 8,064 predictions the larger network changed speed by +0.00253 m/s
on average. The absolute changes averaged 0.0857 m/s with a 95th percentile
of 0.405 m/s and a maximum of 3.366 m/s. Site mean changes ranged from
−0.136 to +0.283 m/s. This isolates network sensitivity without evaluating
observations, replaying the 3D solver or establishing a long-term bias.

At f259134 job 6033387 extended this comparison to the first 168 hourly
timestamps of January, April, July and October 2010. Both January series
matched the pilot exactly. The two networks averaged 74.94 and 233.21
reporting stations. Across 32,256 site-hours the mean change was −0.00193 m/s.
The absolute change averaged 0.0892 m/s with a 95th percentile of 0.418 m/s
and a maximum of 3.398 m/s.

| Month | Mean absolute change in m/s | Range of site mean changes in m/s |
|---|---:|---:|
| January | 0.086 | −0.136 to +0.283 |
| April | 0.107 | −0.165 to +0.326 |
| July | 0.081 | −0.230 to +0.070 |
| October | 0.083 | −0.160 to +0.343 |

The small pooled change conceals local shifts in every sampled season.
Test a consistent network policy over complete years before combining
the two sources for trend analysis. Compare changes in climatology with
hourly skill and include the 3D adjustment.

### National opening block

At 7a9969e the frozen GP used corrected station reports from 1 January 2005
and the reconstructed meteorological inputs. The two national GP inference
calls took 16.43 and 11.66 s on the local CPU with four PyTorch threads,
excluding predictor assembly. The first interval repeats its own REA-L
speed for the missing previous hour and carries lag_fill=1. The second
has its actual lag. Neither hour used 2020 station observations.

After the 32 km check in pp-short job 6033311, job 6033377 used the national
LV95 geometry from 6033247, HICAR pin 0294a983 and one exclusive CPU node.
The 148 s elapsed includes direct retrieval of three wind endpoints, 98.70 s
to write the block, 1.11 s to verify the restart and an interval audit.
It excludes GP inference, reconstruction of its inputs and transfers.
The hourly loops took 28.35 and 27.64 s. The audit recorded two historical
hours, one filled lag and no gaps or overlaps.

Readback at fd00137 verified the 57,926,358-byte NetCDF checksum, exact
target and geometry hashes, station counts of 20 and 21, time bounds,
support, grid and finite wind fields. The scalar speeds were consistent
with the hourly vectors. Speed ranged from 0.036 to 16.036 m/s, with
domain means of 2.228 and 2.175 m/s. The average absolute map change
was 0.269 m/s. The maximum mass residual was 7.86 × 10⁻¹⁴ kg m⁻² s⁻¹.

Four SwissMetNet test IDs (BRL, BUF, GRE, SCM) had eligible dated masts
and observations for both hours in fully supported cells. The table uses
the nearest 250 m cell and its own 1 km REA-L parent. Positive bias means
overprediction. Eight station-hours provide a check of the evaluation
path only. There was no matched HICAR run on this date.

| Method | Speed MAE in m/s | Bias in m/s |
|---|---:|---:|
| REA-L hourly mean components converted to speed | 1.230 | +1.044 |
| GP with historical inputs | 1.546 | +1.433 |
| 75% GP + 25% REA-L | 1.467 | +1.336 |
| Hybrid | 1.334 | +1.169 |

## Historical cycles and CPU inference

### Daylight and cycle changes

At a98c05c, pp-short jobs 6033393 and 6033402 retrieved two and 24
intervals respectively, both ending at 00 UTC on 12 February 2020.
The shorter job ran for 25 s and the full day for 73 s on four CPU threads.
The weather inputs use the original cycle through its final ten-minute
wind average. At midnight, instantaneous fields and quantities accumulated
since initialization use the new 00 UTC cycle. Daily windows include
adjacent hourly averages for the two shifted predictors. The weather
regime is held from the latest three-hour record. The first 2005 interval
retains the flagged lag replacement.

The 24-hour comparison at 62dbb3a spans 504 station-hours of weather
predictors. Absolute differences from the archived hourly 10 m wind-speed
predictor averaged 0.000298 m/s and peaked at 0.00164 m/s. Previous and
next hour speed differences stayed below 0.00165 m/s. Time predictors,
seven regime variables and directional exposure agreed exactly. Maximum
solar flux and sunshine duration differences were 0.00591 W/m² and 1.806 s.
Replacing only the 21 conditioning sites' weather inputs changed expected
GP speeds at the 83 test locations by at most 0.000443 m/s across the day.
This test holds the target predictors fixed and does not compare every
daylight grid cell.

### Missing observations in the posterior

The frozen GPyTorch 1.15.1 exact prediction path masks missing observations
in its mean solve. Its variance solve uses all supplied station locations
and evaluates the transformed training noise at a zero latent mean.
At 313f064 an initial single covariance solve per hour reproduced latent
means but missed expected speed by up to 0.198 m/s over six 2020 test hours.
At be2fa5e separately reproducing both solves with NumPy and SciPy reduced
the maximum difference to 0.000048 m/s over 498 test predictions. The CPU
implementation retains the original 40-point integration and model weights.

The **observed** option removes missing sites from both solves, keeping the
same noise convention. It equals running the original implementation on
only the reporting sites. This matters for a common archive of 77 candidates
when few have data. In the national opening comparison at 340011d against
the original GP restricted to the same 20 and 21 reports, maximum speed
differences were below 0.000012 m/s. Removing one non-reporting location
in hour one changed individual cell expectations by up to 0.1435 m/s.
Hour two had all 21 reports and no policy effect.

Repeating the four 2010 weeks with the observed option at 340011d gave
a network sensitivity of 0.0955 m/s mean absolute change and 3.475 m/s
maximum, with station-week mean changes between −0.294 and +0.332 m/s.
The earlier 0.0892 m/s result uses the original missing-value handling.
This strengthens the case for testing a consistent conditioning policy.

### Predictive coverage

At 340011d and c1d3ad2, the GP speed intervals use the 5th and 95th
percentiles of the noisy transformed Gaussian, inverted to wind speed.
They apply to a station measurement. They do not include uncertainty
from remapping, the 3D projection, annual averaging or network changes.
The 24-hour pilot matched the corresponding annual subset. All 403,919
available reports came from the 48 Swiss 2020 development stations.
Intervals on equal-site coverage use 2,000 seven-day circular time-block
resamples with sites kept together and fixed.

| Observed option | Reports | Pooled coverage | Mean width in m/s | Equal-site coverage | 95% temporal interval |
|---|---:|---:|---:|---:|---:|
| All 48 | 403,919 | 90.25% | 5.21 | 89.75% | 89.15–90.29% |
| TPI above 50 m, 12 sites | 101,685 | 85.23% | 5.66 | 85.17% | 83.71–86.61% |
| TPI below −50 m, 13 sites | 111,365 | 88.88% | 5.16 | 88.62% | 87.97–89.23% |

At SLFKE2 only 48.6% of 8,509 reports fell within the nominal 90% interval.
All misses were below the lower bound. At COV coverage was 67.2% and
32.8% of reports exceeded the upper bound. A uniform adjustment across
sites would miss the opposing local biases. Equal-site hourly MAE was
1.2044 m/s, worse by 0.00119 m/s (paired temporal interval +0.00112 to
+0.00127) relative to the original replay. The MAE of annual means on
matched hours was 0.7447 m/s. The pooled CSI above 8 m/s was 0.2294.

At 723d3d3 the native 250 m GP predictions matched the existing 2020
development maps within 0.001 m/s at all sampled cells. Transfer the
distance from expected speed to each GP interval bound to the hybrid
speed, clipping the lower endpoint at zero. A second trial multiplies
each distance by 0.75. The interval score is width plus 20 times the
distance of an observation outside the bounds, in m/s. Lower is better.

| Hour | GP coverage | Shifted coverage | Scaled coverage | Score GP / shifted / scaled |
|---|---:|---:|---:|---:|
| January 313 | 42/48 | 43/48 | 37/48 | 7.05 / 7.23 / 8.08 |
| February 986 | 36/48 | 36/48 | 30/48 | 21.54 / 20.49 / 24.25 |
| July 4718 | 42/48 | 41/48 | 40/48 | 6.68 / 6.25 / 6.72 |

Both transfers covered only five of 12 high sites during the storm.
Do not publish these as calibrated hybrid intervals. The three hours
cannot establish long-term calibration. A next test should estimate
conditional residuals on development data and reserve whole locations
and time blocks for assessing transfer.

### Adjacent national blocks with reconstructed GP maps

At 62dbb3a with HICAR pin 0294a983 the private 48-hour input package
started at 00 UTC on 1 January 2005. No test IDs entered conditioning.
The participating network used the dated screen at 9c923dd. Pilot job
6033408 retrieved the weather, rebuilt 43 predictors before directional
exposure and static terrain, and inferred the first two national GP maps
in 77 s total on four CPU threads. The inference loops took 7.94 and
8.25 s. Job 6033411 passed the two-hour CHA block test in 61 s.

Job 6033414 ran the same historical input path from 22 UTC to 02 UTC
across 1–2 January 2005. Each hour had 21 positive station reports.
The four-thread job took 110 s, including GP loops of 7.75, 7.74, 7.76
and 29.13 s. The cause of the slow final loop is unknown. Jobs 6033420
and 6033421 each used one exclusive pp-short CPU node and eight requested
threads for two intervals, reusing geometry 6033247. Each allocation lasted
149 s. The publication drivers took 96.65 and 98.67 s and repeated
verification took 1.10 and 1.20 s respectively. The two solver blocks cost
0.0828 CPU node-hours in total, plus the four-thread preparation allocation.
No GPU was used. These short runs include cold starts. They do not establish
the cost of sustained daily input generation or archive transfers.

After transfer, chain.py at c1d3ad2 verified all four intervals, including
the identical midnight U/V/W endpoint digest and bitwise agreement of
the targets with their GP slices. Both selected station counts and LV95
coordinates agreed. There were no overlaps, missing or lag-filled hours.
The mean absolute speed changes between successive fields were 0.266,
0.290 and 0.279 m/s. The middle pair spans the block join. Speeds ranged
from 0.032 to 19.248 m/s, satisfied the hourly vector constraint and had
a maximum mass residual below 8.0 × 10⁻¹⁴ kg m⁻² s⁻¹. The two blocks
share one GP generation job. A separate test must recover from an interrupted
predictor build and verify independent daily GP windows including halos.

## Consistent conditioning and daily recovery

### Station inputs and archive limits

At ba07284 the dated SwissMetNet rule covered 175,320 hourly interval
ends from 1 January 2005 at 01 UTC through 1 January 2025 at 00 UTC.
It kept positive corrected speeds up to 75 m/s at dated 6–15 m
installations within 50 m of their GP coordinates, excluding the 83
target IDs. The 121 eligible sites had all 72 terrain exposure sectors.
The minimum reporting count was 17. The hourly mean grew from 23.50
in 2005 to 119.51 in 2024. Only five sites reported in at least 90%
of hours in every year. The early mask matched all 43,823 pre-2010
hours. In 2020 all 1,049,314 retained reports equalled the archived
conditioning values. This screen still allows changes in instruments,
site exposure and the reporting network.

At 0494f83 the private calendar produced 240 monthly station files
(98,822,880 bytes) and 7,305 daily work items. A second pass rechecked
all fields without rewriting packages. Each month includes the closing
midnight of its final day. Independent single-month builds for January
2005 and December 2024 were byte identical to the calendar versions.
An earlier trial at ede9a67 gave identical numbers but different array
storage order and hence different digests. The corrected calendar SHA-256
is `378f9e6d4d6a0624bd04de4a64d723abbe8a8326671ce37c931eef33a847973b`.
These are private conditioning inputs. No reserved-year verification
observations were scored.

On pp-short, the input checks at b59d2fe found all seven weather-regime
series finite for every requested ending hour. At 27e992e, HICAR pin
0294a983, jobs 6033459, 6033460 and 6033454 rebuilt weather predictors
for 29 February 2008 at 12 and 13 UTC, 1 January 2010 at 00 and 01 UTC,
and 1 January 2025 at 00 UTC respectively. The final cycle also retrieved
the next hour needed for the forward predictor. At the 2010 transition
the 21-site comparison against the archived first week found a maximum
10 m speed predictor discrepancy of 0.000533 m/s or less, including
the shifted predictors. Terrain exposure matched. Changing only the
conditioning-site weather altered expected GP speeds at 83 target sites by
at most 0.0000042 m/s. The dated network had 76 reports in each of the
three hours bracketing midnight. Raw archive coverage between these
specific probes remains unverified.

### Effect of changing the network

At 36b1356 a 24-hour control and extended 2020 experiment used one
frozen GP with reporting-only covariance and identical weather at
48 Swiss test sites. Removing 29 February by interval start yields
8,760 matched hours and 402,770 valid observations. The sparse case
intersects the 2005 availability mask by calendar hour with the
dated 2020 reports. It uses 2020 values throughout. The core case
uses the five long-reporting sites when available. Scores give
stations equal weight except the pooled critical success index (CSI).

| Conditioning or predictor | Mean reports | Hourly MAE | High sites | Valley sites | MAE of site means | CSI above 8 m/s |
|---|---:|---:|---:|---:|---:|---:|
| Full archived GP context | — | 1.202 | 1.692 | 1.220 | 0.744 | 0.228 |
| Dated SwissMetNet GP | 119.46 | 1.231 | 1.708 | 1.242 | 0.756 | 0.220 |
| Sparse GP | 23.42 | 1.248 | 1.712 | 1.249 | 0.762 | 0.209 |
| Core GP | 4.98 | 1.251 | 1.714 | 1.246 | 0.756 | 0.207 |
| 75% dated GP + 25% REA-L | 119.46 | 1.183 | 1.693 | 1.157 | 0.735 | 0.242 |
| REA-L | — | 1.393 | 2.066 | 1.299 | 0.796 | 0.238 |

MAEs are in m/s. High and valley sites use 2 km topographic position
index above +50 m and below −50 m, respectively. The nominal GP 90%
interval on the dated network covered 89.63% on average. This comparison
uses station predictors and does not score the projected hybrid.

At ad3fe5b, 2,000 paired seven-day circular block resamples kept all
stations together and retained the unsampled leap day as missing.
The dated GP's hourly MAE penalty against full conditioning was 0.0288
m/s (95% temporal interval 0.0259 to 0.0315). The sparse network added
0.0176 m/s (0.0159 to 0.0194) relative to the dated network. Adding 25%
REA-L to the dated GP reduced hourly MAE by 0.0475 m/s (0.0376 to
0.0568), including 0.0854 in valleys and 0.0151 at high sites. It
reduced MAE of site means by 0.0217 m/s (0.0049 to 0.0379). The blend
improved CSI over the dated GP, but its CSI difference from REA-L alone
was +0.0035 (−0.0146 to +0.0211). Intervals condition on these sites and
the weather sampled in 2020.

Going from sparse to dated reports shifted the predicted means over all
8,760 hours by −0.198 to +0.079 m/s across the 48 sites. Going from
dated to full shifted them by −0.372 to +0.081 m/s. Four sites changed
by more than 0.2 m/s in absolute value. Retain the dated rule in the
historical pilot to avoid introducing a new selection rule at 2010.
This does not establish trend homogeneity. The blend is the primary
speed benchmark for the projected model.

### National restart and archive endpoints

At 27e992e on Balfrin pp-short, job 6033433 stopped after the first
of two January 2005 GP maps. No complete posterior was published.
Job 6033434 verified the sealed weather inputs and reused the first
map before computing the second. The jobs took 52 and 31 s respectively.
The comparison at 1c33e10 against uninterrupted job 6033408 found
zero difference across both maps. This simulates a controlled stop
after a checkpoint. A failure before a sealed weather file requires
fresh weather extraction.

Job 6033470 used the January 2005 calendar package. At 499c999 the
first two maps exactly reproduced 6033434 with 20 and 21 reports,
despite the larger list of potential stations. Only the first interval
uses a substitute for the missing preceding wind average. Job 6033468
used the December 2024 package to rebuild the last national GP map
in 54 s with 119 reports. Block 6033471 took 111 s on an exclusive
CPU node. Archive hour 175,320 passed restart and audit. Its 10 m
speed ranged from 0.014 to 15.803 m/s with mean 1.990 m/s, no lag
replacement and maximum residual 5.50 × 10⁻¹⁴ kg m⁻² s⁻¹ or less.
These numbers check the output, without measuring meteorological skill.

### Independent daily windows

Jobs 6033440 and 6033441 at 27e992e rebuilt the GP independently
for 1 and 2 January 2005 on four CPU threads in 391 and 352 s.
At 1c33e10 all 48 hourly checkpoints agreed with the published
posteriors. The two shifted wind inputs across midnight matched the
opposite day's hourly predictor at every station and parent cell.
The four overlapping national maps matched 6033414 exactly.
The first day used 20–21 reports and the second 21.

### A low-cost vector control

At 41cc9f1 we assigned the direction of the hourly mean REA-L vector
to a speed of 75% native GP plus 25% REA-L vector magnitude. This
assumes the speed of the mean vector equals the scalar mean, ignoring
directional changes within the hour. It provides a baseline for the
benefit of resolving wind structure. Across the three 2020 cases
(57 station-hours, same holdouts as 1154e00), mean vector error was
2.465 m/s versus 2.197 for the hybrid, 2.648 for HICAR and 2.771
for REA-L. Using GP speed alone with REA-L direction gave 2.580 m/s.
The blend and hybrid errors in January, February and July were
1.706 vs 1.546, 3.821 vs 3.471 and 1.867 vs 1.574 m/s respectively.
HICAR led in January and July. The hybrid reduced direction MAE
from 18.24° to 16.68° over the 31 reports at or above 2.5 m/s.
These three selected hours do not establish out-of-sample skill.

### Opening 48 hours at held-out stations

The SMN group query returned no ten-minute samples in the opening trial.
Using explicit station abbreviations at 704b7a9 retrieved all 48 reports
in job 6033453 and 1,152 in 6033456. At 9d1a037 the overlapping records
agreed. BRL, BUF, GRE and SCM are the four reporting SwissMetNet holdouts
with qualifying dated masts. One further eligible station, KLO, had no
corrected speeds. BUF measured at 15 m, the others at 10 m. No height
adjustment was applied. Dated wind mast and generic station coordinates
differed by up to 279 m but selected the same four 250 m cells.
All 192 six-sample speed means agreed with the corrected hourly
observations to within 0.051 m/s. One missing direction at SCM at
02:10 UTC on 1 January left 191 complete hourly vector means.
Directions use the 64 with observed scalar mean at least 2.5 m/s.
The station values are excluded from GP conditioning. This does not
establish independence from any observations entering the reanalysis.

| 1–2 January 2005 | Speed MAE | Speed bias | Mean vector error | Vector RMSE | Direction MAE ≥2.5 m/s |
|---|---:|---:|---:|---:|---:|
| 1 km REA-L predictor | 1.182 | +0.307 | 1.826 | 2.164 | 18.80° |
| Historical GP | 1.252 | +0.582 | 1.965 | 2.196 | 18.80° |
| 75/25 blend | 1.204 | +0.513 | 1.914 | 2.162 | 18.80° |
| Projected hybrid | 1.078 | +0.329 | 1.710 | 1.985 | 18.44° |

Speed and vector metrics are in m/s. GP and blend vectors here inherit
REA-L direction as in the control above. REA-L speed is the magnitude of
the averaged 10 m components in the corresponding 1 km parent. The GP
and hybrid use the nearest native cell. No matched HICAR run was available
for these dates. Replacing corrected speeds with the six-report means
changed the hybrid MAE by less than 0.001 m/s.

| Speed MAE in m/s | REA-L | Historical GP | Blend | Hybrid |
|---|---:|---:|---:|---:|
| BRL | 1.392 | 1.534 | 1.497 | 1.431 |
| BUF, 15 m | 1.268 | 1.431 | 1.370 | 1.003 |
| GRE | 1.065 | 1.250 | 1.166 | 1.113 |
| SCM | 1.001 | 0.794 | 0.782 | 0.764 |

The hybrid beat the blend at all four sites. BUF contributed 73% of
the pooled MAE improvement. Excluding it reduced the advantage from
0.126 to 0.045 m/s (1.103 vs 1.148). Mean vector error at the remaining
three 10 m sites was 1.741 vs 1.848 m/s for the blend and 1.778 for REA-L.
Across all four sites the 123 cases at or above 1 m/s gave direction
MAE of 33.77° for the hybrid and 30.25° for REA-L. The 59 cases from
1 to below 2.5 m/s gave 50.40° vs 42.67°. On the 105 cases at or above
1 m/s from 10 m masts alone the scores were 32.64° vs 32.69°.
These results depend strongly on the selected site and threshold.
They give no reliable direction ranking, evidence of extreme-wind skill,
or estimate of annual skill.

### Daily historical cost and product audit

Jobs 6033457 and 6033458 at 27e992e with HICAR pin 0294a983 used the
national LV95 static from 6033247, the corresponding daily GP outputs,
direct REA-L winds and one exclusive pp-short CPU node each. Both
requested eight threads. Elapsed times were 892 and 880 s, including
710.19 and 703.80 s in the publication driver and 4.17 and 4.15 s to
verify the completed block. Each separate audit passed. At 76992c5
job 6033490 verified daily products including common forcing and
the four overlapping hours against jobs 6033420 and 6033421. All
three fields agreed exactly on the overlap. Across 48 national intervals
the range was 0.013–22.883 m/s, with no frozen field and no vector
magnitude exceeding speed beyond tolerance. Maximum absolute flux
residual was 1.063 × 10⁻¹³ kg m⁻² s⁻¹ or less. The mean absolute
hour-to-hour speed change across midnight was 0.290 m/s.

| Resource | Two observed days | Linear scenario for 7,305 days |
|---|---:|---:|
| Solver, exclusive CPU node-hours | 0.492 | 1,798 |
| Predictor and GP, allocated CPU-hours on shared nodes | 0.826 | 3,015 |
| GPU node-hours | 0 | 0 with this CPU implementation |
| Published daily NetCDF only, decimal | 827.8 MB | 3.02 TB |

Shared preparation used four CPUs and 16 GiB requested memory per job.
The 3,015 CPU-hours correspond to 754 hours at four CPUs. Reserving
a separate whole node for every preparation job at unchanged throughput
would put the combined scenario near 2,552 CPU node-hours. Shared CPU
hours cannot be added directly to exclusive node-hours. Job 6033491 at
b59d2fe measured roughly 1.92 GB of predictor workspace and 13.90 GB
of solver workspace per day, counting logical file sizes including
outputs and excluding linked statics. Retaining every working file
would scale to about 116 TB. Plan bounded scratch staging and verified
archive transfer before scaling up. The daily output sizes were
417,413,370 and 410,360,365 bytes.

The extrapolation assumes two winter days represent 20 years, although
each used only 20–21 reports. Dense-network daily throughput remains
untested. It includes in-job checks but excludes static preparation,
job queue time, validation experiments, transfer to long-term storage
and retries. The next timing test should use a full dense-network day
with the same inputs for both vector controls. Independent annual
qualification still requires frozen parameters and a separate decision
on scaling beyond pilots.

## Dense-network days and independent archive readback

### Protocol

Two additional Swiss development days extend the storm and summer
single-hour checks to every hour of 11 February and 15 July 2020 UTC.
The comparison holds out the same 48 Swiss targets from the station
correction. The 19 SwissMetNet sites have ten-minute vectors. The other
29 are partner sites used for speed only. The broader 83 target IDs
are excluded from all statistical conditioning. These selected weather
days are development evidence. Neither 2019 nor 2023 scores informed
the model or the calibration test.

At 27e992e, HICAR pin 0294a983, both cases use LV95 static 6033247,
24 levels, direct REA-L U/V/W, exponential density, reporting-only GP
covariance, the dated SwissMetNet rule and the original 0.75, 100 m
increment. Two exclusive pp-short solver jobs each requested eight
threads. Preparation jobs requested four CPUs and 16 GiB of memory.
Both used the monthly files from 0494f83, which contain no target winds.

| Case | Reports per hour | GP job, seconds | Solver job, seconds | Publication, seconds | Restart check, seconds |
|---|---:|---:|---:|---:|---:|
| February | 118–119 | 6033494, 359 | 6033543, 890 | 706.50 | 4.16 |
| July | 118–120 | 6033541, 335 | 6033544, 885 | 710.38 | 4.15 |

At 704b7a9 jobs 6033495 and 6033499 retrieved the 19 station records
by abbreviation. Five February station-hours had an incomplete set of
ten-minute speeds. The vector sample uses complete sextets with both
quality indicators at least 4. The 451 and 456 valid hourly vectors
are means of the six meteorological vectors. For paired observations,
the six-report speed means matched corrected hourly speeds to within
0.051 m/s. Corrected speeds are scored on the full available sample.
Twelve installations are non-rooftop masts at 10 m.

At 9d0a4e2 jobs 6033542 and 6033545 used the archived 200 m HICAR
winds rotated to east and north. Each hourly speed was checked against
the annual extraction, with the original vector examples at hours 986
and 4718 checked separately. Jobs 6033546 and 6033549 sampled the
GP and 1 km controls. Jobs 6033553 and 6033554 add the daily solver
outputs. At d555fe5 the verification matches grid hashes, station and
time coordinates, model and station packages, reporting counts and
prior checks. Speed MAE gives stations equal weight. Vector errors
and direction errors pool the valid pairs.

### Speed and event skill

Errors are in m/s. The first two rows use the original station-specific
posterior with the full eligible context and the archived point REA-L
predictors. The gridded GP uses the dated subset of the network and the
reconstructed predictors. Its blend uses the 1 km parent wind magnitude.
Consequently the point versus grid comparison includes differences in
station support and conditioning. The gridded blend is the matched
control for the cost of the projected method.

| Method | February MAE | February CSI >8 m/s | July MAE |
|---|---:|---:|---:|
| MLWind at stations | 2.171 | 0.456 | 0.980 |
| 75/25 point blend | 2.365 | 0.504 | 0.942 |
| HICAR | 4.352 | 0.319 | 0.896 |
| 1 km REA-L parent | 4.210 | 0.364 | 1.064 |
| Dated gridded GP | 2.506 | 0.337 | 1.022 |
| 75/25 gridded blend | 2.499 | 0.476 | 0.980 |
| Projected hybrid | 2.527 | 0.455 | 0.887 |

February had 1,145 observed site-hours and 286 events above 8 m/s.
The hybrid detected 189 with 129 false alarms, against 180 and 92 for
the gridded blend. July had 1,123 observed site-hours and only three
events. All methods missed those three. Hybrid speed biases were
+0.532 and +0.319 m/s respectively.

| Terrain or instrument subset | February blend | February hybrid | July blend | July hybrid |
|---|---:|---:|---:|---:|
| 12 high sites, TPI >50 m | 3.472 | 3.653 | 1.186 | 1.086 |
| 13 valley sites, TPI <−50 m | 2.734 | 2.661 | 1.006 | 0.854 |
| 12 non-roof 10 m SwissMetNet sites | 1.734 | 1.612 | 0.821 | 0.741 |

In February the hybrid improved speed MAE at 24 of 48 sites relative
to the gridded blend. The equal-site difference was +0.028 m/s (95%
spatial interval −0.138 to +0.191). In July 38 sites improved and
the difference was −0.093 m/s (−0.138 to −0.047). The July hybrid
and HICAR speed difference was −0.009 m/s (−0.114 to +0.084).
Paired resampling at 6f49a34 draws 18 occupied 50 km blocks with
replacement 5,000 times, keeping each site's entire daily record
together. These intervals describe variation across locations within
the selected weather. They do not address year-to-year variability.

### Vectors and direction

| Method | February vector error | July vector error | February direction MAE | July direction MAE |
|---|---:|---:|---:|---:|
| 1 km REA-L | 3.839 | 1.512 | 20.05° | 24.58° |
| GP speed with REA-L direction | 3.413 | 1.752 | 20.05° | 24.58° |
| Gridded blend with REA-L direction | 3.328 | 1.662 | 20.05° | 24.58° |
| HICAR | 3.433 | 1.268 | 19.87° | 25.08° |
| Projected hybrid | 3.048 | 1.442 | 19.47° | 23.25° |

Mean vector error uses m/s. Direction uses observed scalar speed ≥2.5 m/s,
370 cases in February and 119 in July. At ≥1 m/s the hybrid scored
27.45° and 37.81° versus 28.17° and 37.97° for the matched blend.
On the 12 non-rooftop 10 m masts the hybrid's vector errors were
2.551 and 1.419 m/s versus 2.772 and 1.610 for the blend, and 2.785
and 1.231 for HICAR.

At be8b520, substituting the hybrid vector magnitude and orientation
into the gridded blend in both orders and averaging the two contributions
assigned 0.244 of the 0.280 m/s pooled February improvement to magnitude.
In July the magnitude contribution was 0.193 of 0.220 m/s. For the
19 sites, resampling the 15 occupied spatial blocks gave equal-site
hybrid-minus-blend vector-error differences of −0.283 (−0.456 to −0.114)
and −0.220 (−0.315 to −0.138) m/s. The corresponding orientation
contributions were −0.039 (−0.148 to +0.053) and −0.026 (−0.071 to
+0.016). The hybrid lost to HICAR in July by 0.175 m/s (+0.039 to
+0.300). The vector gains over a speed-only correction are encouraging.
There is little evidence for a systematic improvement in direction.

### Calibration transfer

At d1b7f5d the 41 eligible partner installations were chosen from
validation sites outside the 529 training IDs, the 121 conditioning IDs
and the 83 test IDs. Mast identity, position and dated availability were
checked. These sites are separate from the 48 scores. They are a
development calibration set, since they participated in the original
model validation split. Each day 39 sites provided reports, giving
915 February and 909 July calibration pairs. At c136d60 jobs 6033552
and 6033555 rebuilt posterior distributions at all 89 native cells.
Expected speeds matched the GP maps within 0.000006 m/s. Jobs 6033556
and 6033557 sampled the paired hybrid fields.

The 90% GP interval translated to the hybrid speed failed in the storm.
A separate experiment at 77d58d9 used GP predictions at the calibration
stations for 7,702 hours in 2020. It excluded all three development
days and seven days on either side of each, plus the training and
validation time margin. The 24-hour control reproduced the earlier
GP replay. The fit used 292,982 calibration reports and took the 90th
percentile of absolute errors normalized by the corresponding upper
or lower distance from the GP mean. For REA-L speeds ≤8 and >8 m/s
the scale factors were 0.999 and 1.223 at TPI ≤50 m and 1.040 and
1.458 above 50 m. This improved storm GP coverage from 76.4% to
84.0% but transferred poorly to the hybrid.

| Hybrid interval test | February coverage | Width in m/s | July coverage | Width in m/s |
|---|---:|---:|---:|---:|
| Translated GP interval | 70.9% | 7.26 | 94.6% | 5.02 |
| GP weather and terrain adjustment | 74.9% | 8.64 | 94.7% | 5.06 |
| Opposite day hybrid residuals | 66.4% | 5.83 | 99.7% | 6.59 |
| Same day hybrid residuals | 91.5% | 12.25 | 94.3% | 3.79 |
| Same hour hybrid residuals | 91.9% | 12.62 | 95.5% | 3.93 |

The last three methods at 6f49a34 and 45314f3 use the empirical
90th percentile of absolute hybrid error divided by GP half-width on
the 41 separate sites. The resulting symmetric interval is truncated
at zero. Same-day calibration uses the entire day including future
reports. Same-hour calibration uses only simultaneous reports and
covered 87.2% at high sites and 90.7% in valleys during the storm.
Its average interval score (width plus 20 times distance outside)
was 15.26 vs 19.60 for the simple translated interval in February,
and 4.47 vs 5.43 in July. The large storm widths matter for usability.

At d459bec an outcome-blind audit verified both days' calibration
counts. This partner archive lacks the first 43,823 ending timestamps.
Of the remaining 131,497, 169 had fewer than 20 eligible reports
and 25 had fewer than ten. Historical counts after the screen reached
as low as four. Keep this method experimental. It requires additional
contemporaneous data, a sparse-network fallback and independent
seasonal validation before any nominal coverage claim.

### Durable transfer, restart and cost

The private pilot is under
`/store_new/mch/msopr/olifu/icon_downscaling/hybrid_wind/pilot_27e992e/YYYY/MM`.
At baf4821 job 6033558 copied and rechecked the final hour, jobs
6033561–6033562 the opening days and jobs 6033563–6033564 the two
dense days. Each second pass verified the receipt and existing data
without recopying. Daily copy times including checksum verification
were 0.87–1.09 s. First readback took 0.32–0.50 s per day. Each
two-CPU publication allocation, including startup, source verification,
transfer, readback and retry, lasted 27–30 s. These short transfers
may benefit from caching.

The final audit at fe5b925 (6033568) found 97 distinct hours in five
files totalling 1,696,725,503 NetCDF bytes, one grid and source version,
no overlaps and no conflicting shared endpoints. The only substituted
lag is at the first interval. Both dense days match the monthly calendar.
The opening pair used the earlier two-day station package and the final
hour is a partial day. These three products should remain pilot evidence.
The calendar has 7,303 further daily items, subject to a production
decision and a compatible release. The pilot is not a continuous archive.

The February and July jobs passed the vector constraint, GP binding
and full-field checks. Peak flux residuals were 1.48 × 10⁻¹³ and
8.34 × 10⁻¹⁴ kg m⁻² s⁻¹ or less. Job 6033569 measured combined
scratch use of 15.76 and 16.02 GB including output, excluding linked
statics. NetCDF bytes were 410,918,293 and 416,237,595.

A flat 7,305-day extrapolation of all four daily jobs gives **1,799
exclusive CPU node-hours**, **2,916 shared CPU-hours** for predictors
and GP, **117 shared CPU-hours** for private publication including
one retry check, **zero GPU hours** and **3.02 TB** of NetCDF. At
one full node for each preparation and publication job with unchanged
timings, the total would be about 2,587 CPU node-hours. This second
figure is a reservation scenario. Actual shared CPU accounting differs.
The extrapolation excludes static preparation, queueing, exceptional
retries, independent evaluation and generation of any uncertainty
fields. Four days establish feasibility of the tested path only.

## Sensitivity to boundary conditions and map scale

At 3f3200b with HICAR pin 0294a983, job 6033578 replayed the first
2005 hour at CHA from block 6033411. Jobs 6033580 and 6033581 used
the hours ending 02 UTC on 11 February and 14 UTC on 15 July 2020
from 6033543 and 6033544. The three controls reproduced the published
hourly speeds and components within 0.000002 m/s in every cell. Each
national job took 155 s for both endpoints and six projections per
endpoint including startup and checks. All variants met the flux
residual tolerance of 10⁻⁸ kg m⁻² s⁻¹. The four boundary operators
also matched independently assembled weighted least-squares problems
on a small grid.

The table gives changes relative to fixed sides, open top and 24
levels. Inputs, statistical adjustment and horizontal grid stayed
fixed. Each cell of the 660,634-cell Swiss mask has equal weight.
All changes are in m/s. Vector changes use the magnitude of the
difference of the hourly horizontal vectors.

| Variant | February mean absolute speed change | February p95 | July mean absolute speed change | July p95 | February mean vector change | July mean vector change |
|---|---:|---:|---:|---:|---:|---:|
| Open sides | <0.000001 | <0.000001 | <0.000001 | <0.000001 | <0.000001 | <0.000001 |
| Ground distances | 0.000076 | 0.000333 | 0.000011 | 0.000047 | 0.000106 | 0.000016 |
| Resistive top | 0.041 | 0.132 | 0.010 | 0.031 | 0.065 | 0.017 |
| Uniform top correction | 0.405 | 0.902 | 0.180 | 0.381 | 0.809 | 0.241 |
| Lower top, 16 levels | 0.090 | 0.299 | 0.017 | 0.053 | 0.133 | 0.028 |

Opening the sides sets the correction potential to zero on lateral
faces. All Swiss cells were at least 10 km from the domain edge.
The largest Swiss speed change was below 0.000074 m/s. On the small
CHA grid, which lacks this margin, it reached 0.528 m/s. Keep the
national buffer. Ground distances use the mean of the two WGS84
geodesic spacing ratios at each cell, 0.999748–0.999993 across the
domain. The largest x–y ratio difference was 4.1 × 10⁻⁷. This changes
face areas and slopes while retaining the transport norm, remapping
and rotation. It tests one approximation in the projection. The
spacing statistics come from the job logs because the original output
key was reused for station winds. At f9a5b4d these keys are separate.

The resistive top adds 2 km to the distance used in the top pressure
gradient. The uniform correction preserves the imposed spatial pattern
of top mass transport, allowing only a spatially constant change to
close the integral budget. The lower top truncates the existing inputs
from a median 1,883 to 955 m above terrain. In February, lowering the
top changed speed by over 0.1 m/s in 31.1% of Swiss cells. The uniform
correction changed it by over 0.5 m/s in 31.2%. This last case tests a
restrictive limiting assumption.

At 413a9a2 the February control gave speed MAE 2.7485 m/s at 48 sites
and mean vector error 3.3461 m/s at 19. Resistive, uniform and lower
top gave 2.7526, 2.8312 and 2.7470 for speed, and 3.3329, 3.4034
and 3.3958 for vectors. July control errors were 1.0323 and 1.5773.
No alternative improved both metrics in both hours. The national
sensitivity can be appreciable even when station averages change
little. Retain the open top for the next development check.

## Uncertainty when the partner network is absent

At f9a5b4d with HICAR pin 0294a983, jobs 6033583 and 6033586
used cycles 6033440–6033441. Jobs 6033587–6033588 used 6033494
and 6033541. Each predicted the wind at every reporting station
given the other simultaneous reports, using the frozen GP. The
two precision diagonals account for the different noise conventions
in the mean and variance solves. The synthetic test compared this
shortcut to explicit station deletion. Native GP means at the target
cells reproduced published maps within 0.000006 m/s. All previously
sampled February and July GP arrays agreed exactly.

For each report divide its absolute leave-one-out GP speed error by
half its nominal 90% GP interval width. Take the empirical 90th
percentile across reports each hour, using the higher order statistic.
Multiply the GP half-width at each target cell by this factor, centre
the result on hybrid speed and truncate at zero. The symmetric control
uses a factor of one. The translated control retains the GP asymmetry.
The adjustment uses no target outcomes or partner observations.
Reporting sites may have contributed to training the frozen networks.
Their errors need not represent errors on the held-out terrain.

At 413a9a2 the comparison used corrected hourly speeds at the four
opening masts and the two existing 48-site development samples.
Entries give pooled coverage in percent, mean width and mean 90%
interval score in m/s. Lower scores are better.

| Period | Pairs | Translated | Symmetric | Reporting network |
|---|---:|---:|---:|---:|
| 1–2 January 2005 | 192 | 93.8 / 5.44 / 5.72 | 96.4 / 5.00 / 5.31 | 93.2 / 5.04 / 5.37 |
| 11 February 2020 | 1,145 | 70.9 / 7.26 / 19.60 | 74.0 / 7.21 / 17.88 | 82.3 / 9.04 / 16.45 |
| 15 July 2020 | 1,123 | 94.6 / 5.02 / 5.43 | 97.6 / 4.46 / 4.78 | 88.9 / 3.24 / 4.41 |

With 20–21 reports, the opening median multiplier was 0.91. It
ranged from 0.56 to 1.66. Twelve of the thirteen misses were below
the lower bound. The February and July medians were 1.25 and 0.65
with 118–120 reports. February coverage reached only 73.7% at high
sites and 79.8% in valleys. July values were 81.2% and 87.3%.
The sparse-period method is computable with the historical station
network, but fails to supply reliable nominal coverage. Keep interval
products experimental. These timings cover selected cells only.

## Independent evaluation preflight

At 747e56d the 2020 control recovered 403,830 reports at 48 sites
after the time margin. The 2019 and 2023 checks used data availability
and installation metadata only. The 83 calendar exclusions matched the station grid. The 48 target
installation IDs, positions, mast and roof heights matched the retained
station metadata.
The mask excludes installation transition days. At KALTB this removes
15 otherwise available hours on 8 September 2023. No 2019 reports were
removed. The 2023 timing mask already omits the final two ending hours.
The earlier training-identity and reanalysis-assimilation caveats apply.

| Year | Eligible hours | Dated pairs | Sites ≥90% year | Sites ≥90% every month | 10 m non-rooftop sites ≥90% every month |
|---|---:|---:|---:|---:|---:|
| 2019 | 8,760 | 396,835 | 37 | 31 | 12 |
| 2020 control | 8,782 | 403,830 | 42 | 32 | 12 |
| 2023 | 8,758 | 396,519 | 41 | 31 | 14 |

The 90% completeness threshold is an analysis choice. Count the
full calendar in the denominator. The annual assessment should
show paired model and station means on identical hours for all 48
sites with the completeness and exposure flags. Use the every-month
subset to check seasonal sampling effects. The 2019 ground-mounted
10 m subset includes 12 SwissMetNet sites with 104,914 available
scalar observations. Vector availability still requires checking
the six ten-minute reports at each hour.

Matching the flags to the fixed development TPI values at the same
48 station IDs leaves seven high and seven valley sites among the 31
seasonally complete sites in 2019. The 12 seasonally complete 10 m
non-rooftop stations include just one high and two valley sites. In
2023 the corresponding counts are six and ten among 31, and one and
five among 14. The 10 m subset alone cannot characterize exposure
dependence. TPI here uses the same ±50 m thresholds as above.

The 121-site historical conditioning network has 23 candidates
within 10 km of any target, affecting 18 of 48 targets. Excluding
all 23 leaves 90–98 reports per hour in 2019 and 87–98 in 2023.
This is distinct from the 685-candidate network in the station-only
experiment. The planned exclusion tests the additional effect of
nearby simultaneous observations. No skill scores from either
reserved year entered these checks.

## Extreme vertical motion over steep terrain

At 061eeb8 with HICAR pin 0294a983, jobs 6033592, 6033594 and
6033595 replayed the CHA, storm and July hours from the boundary
tests. For each Swiss column take the maximum absolute physical
vertical velocity across both endpoints and 24 model levels.
Only the 10 m horizontal fields and scalar speed are delivered.
The vertical velocity is a diagnostic reconstructed from the face
transports. Its magnitude can flag a problem even with closed mass
budgets.

In the storm the maximum Swiss column value grew from 20.58 m/s
after interpolation to 90.78 m/s after the terrain adjustment and
80.55 m/s after the station correction and projection. The comparable
July values were 8.00, 10.35 and 10.00 m/s. In the February control,
97 of 660,634 Swiss columns exceeded 40 m/s, with median surface slope
49.9°. Eleven exceeded 60 m/s. The 40 m/s cutoff is a diagnostic
screen for this experiment. There are no independent measurements of
vertical motion at these cells.

The largest projected value occurred at 01 UTC on 11 February, at
LV95 E 2,632,875, N 1,104,875. Terrain height was 4,115 m and the
surface slope 54.1°. At the eighth level, 210.5 m above ground, the
interpolated, terrain-adjusted and projected W were −9.24, −76.53 and
−80.55 m/s. The hourly surface speed was 66.40 m/s in the remapped
background, 1.92 m/s in the GP and 17.73 m/s in the hybrid. The
maximum Swiss hybrid surface speed of 43.64 m/s occurred elsewhere,
at E 2,643,375, N 1,111,875, where the GP gave 43.10 m/s.
One extreme vertical value does not determine the surface maximum.

Feeding the interpolated W directly to the projection bypassed the
terrain blend. The upper damping planes are beyond the 24-level
subset. The surface remained impermeable. This alternative still
reached 77.91 m/s in projected vertical speed and raised the Swiss
10 m speed maximum to 88.54 m/s. Mean absolute surface speed change
was 1.36 m/s across Switzerland and 16.09 m/s for the 97 flagged
columns. Speed MAE rose from 2.749 to 3.554 m/s in February and
1.032 to 1.095 m/s in July. Reject this alternative.

### Distributing the adjustment along the level normal

At a05f968 with the same HICAR pin, jobs 6033597, 6033599 and
6033600 used the same three cases. Let **n** = (−∂z/∂x, −∂z/∂y, 1)
be the unnormalized normal at each mass level, and Δw the change
from interpolated to terrain-adjusted W. Apply Δw **n** / (**n**·**n**)
to the interpolated 3D velocity. This has minimum Euclidean norm for
the same increment in velocity dotted with **n**. It preserves the
flow along level contours and can reduce the cross-slope horizontal
wind. It leaves flat terrain unchanged. This property applies before
the station update at mass centres. Final continuity is imposed
separately on the faces. The statistical target and terrain support
remain fixed, with endpoint allocation and the outer taper evaluated
using the new horizontal background.

The two national replays took 138 and 137 s including startup, input
checks, all three alternatives and diagnostics. The earlier controls
matched exactly in the stored station winds, spatial changes, W
summaries and closure checks. The normal adjustment had maximum
face residual below 1.8 × 10⁻¹³ kg m⁻² s⁻¹. The following comparisons
use the Swiss mask and the same holdouts as the boundary experiment.
The direction threshold is observed scalar mean ≥2.5 m/s.

| Measure | February control | February normal | July control | July normal |
|---|---:|---:|---:|---:|
| Maximum absolute projected W, m/s | 80.55 | 50.88 | 10.00 | 7.08 |
| Columns with absolute W >40 m/s | 97 | 11 | 0 | 0 |
| Maximum hourly 10 m speed, m/s | 43.64 | 45.97 | 8.59 | 8.52 |
| Speed MAE at 48 sites, m/s | 2.748 | 2.747 | 1.032 | 1.027 |
| Speed MAE at 12 high sites, m/s | 4.277 | 4.330 | 1.316 | 1.309 |
| Speed MAE at 13 valley sites, m/s | 2.306 | 2.296 | 0.995 | 0.980 |
| Mean vector error at 19 sites, m/s | 3.346 | 3.285 | 1.577 | 1.575 |
| Direction MAE, 15 and 12 sites | 20.25° | 19.78° | 14.93° | 15.07° |

At 73229e6 the 95% spatial intervals for changes in overall speed,
vector and direction errors all included zero in both hours. At the
23 sites reporting >8 m/s in February speed MAE increased from 2.939
to 3.031 m/s. The change was +0.092 m/s (+0.014 to +0.207, 5,000
resamples of 13 occupied 50 km blocks). Seven sites improved. These
are exploratory strata conditional on one hour. No inference about
the frequency of such storms follows from the spatial resampling.

The Swiss mean absolute 10 m speed change was 0.187 m/s in February,
with maximum 10.063 m/s. For the 97 flagged cells it averaged
1.21 m/s. July mean change was 0.034 m/s. At the original February
peak level the adjusted W went from −34.05 m/s before projection
to −50.47 m/s after it. The reduction in extreme W is a useful
numerical result. The increase in peak surface speed and degradation
for strong observed winds argue against changing the production
candidate on this evidence. Check the strong-wind trade-off across
the full development days before deciding whether to retain this
alternative. Keep the current 24-level solver as the control.

## Full development days and candidate selection

At 8832924 with HICAR pin 0294a983, job 6033621 replayed the two CHA
hours in 37 s. Jobs 6033622 and 6033623 replayed both formulations for
11 February and 15 July 2020 on exclusive CPU nodes in 299 and 297 s.
The timings cover retained inputs and paired diagnostics. They exclude
forcing retrieval, inference and writing daily gridded products.
The control matched all stored wind fields within 0.000002 m/s.
Both variants reproduced their original single-hour station samples
and spatial sensitivity diagnostics. Peak face residuals were below
1.8 × 10⁻¹³ kg m⁻² s⁻¹. At 4130d74 the paired analysis used the score
implementation from 1141d52. All errors except direction are in m/s.

| Metric | February control | February normal | July control | July normal |
|---|---:|---:|---:|---:|
| Equal-site speed MAE | 2.527 | 2.486 | 0.887 | 0.885 |
| Equal-site MAE at 12 high sites | 3.653 | 3.635 | 1.086 | 1.096 |
| Equal-site MAE at 13 valley sites | 2.660 | 2.564 | 0.854 | 0.839 |
| Equal-site MAE at 12 ground-mounted SMN 10 m sites | 1.612 | 1.642 | 0.740 | 0.743 |
| Pooled vector error | 3.048 | 3.012 | 1.442 | 1.447 |
| Direction MAE at ≥1 m/s | 27.45° | 27.17° | 37.81° | 38.02° |
| Maximum hourly 10 m speed | 44.13 | 46.41 | 14.26 | 14.15 |
| Maximum absolute W | 80.55 | 50.88 | 16.16 | 9.11 |
| Swiss column-hours with absolute W >40 m/s | 960 | 82 | 0 | 0 |

The 95% spatial intervals for changes in equal-site MAE were
−0.091 to +0.012 m/s and −0.008 to +0.005 m/s. Resampling 50 km
blocks 5,000 times preserves the history at each site. These are
conditional comparisons within two weather days. Each column-hour
counts one column if either endpoint at any level exceeds the screen.
Small W is not a verification against measured vertical motion.

For 286 February observations above 8 m/s at 29 sites, pooled MAE
rose from 3.392 to 3.467 (+0.074, interval −0.002 to +0.188).
Giving each reporting site equal weight gave +0.062 (+0.004 to
+0.139). After excluding the original 02 UTC example the 263
remaining cases gave +0.073 (−0.007 to +0.186). Hits, misses and
false alarms changed from 189, 97 and 129 to 182, 104 and 115,
taking the critical success index from 0.455 to 0.454. Both methods
missed July's three exceedances, all at a single station.

The normal adjustment substantially limits extreme diagnostic W.
The speed gains are small, the vector results differ by day and
the strong-wind penalty persists outside the selected hour. Retain
it as a research option. Keep the original candidate for evaluation.

## Independent evaluation freeze

This specification was set before scoring any reserved station
outcomes. The 2019 opening two-hour engineering run used the existing
reference solver. Its predictor and product checks used no target
observations. The 2020 control at 4130d74 (job 6033631, 43 s)
recovered all 1,145 scalar pairs, 451 vectors and the published
gridded samples exactly. The point GP agreed with the earlier
implementation within 0.000053 m/s. The reader uses the full parent
station arrays and verifies station and predictor-time exclusions.

- Candidate source 27e992e375b83fc085d659046c4973e984ca584c, HICAR
  pin 0294a983bcd7077d8f5ca605cce19d2755deed83, static Swiss job
  6033247. Use direct REA-L forcing, exponential density, 24 levels,
  fixed sides and open top. Use the original W treatment, 75% scalar
  update with 100 m decay and incremental reconstruction. Integrate
  speed and rotated horizontal vector separately over two endpoints.
- Use the historical 121-candidate dated network, observed-only
  covariance and calendar 0494f83. Frozen GP SHA-256 is
  `388939a5e1b750eaf5533776198f518150dbcacecb2432a0e30cc7685e2ca593`.
  Apply the 747e56d split. Primary year 2019, 48 excluded Swiss
  targets, 8,760 ending hours. Plan checksum
  `6613869112920fdb2d906673d133f29c9e43b851b6a5afe61c18165b53b143b6`.
  Keep 2023 with the two-hour exclusion as a separate replication.
- The first two 2019 intervals test the complete comparison. Check the
  first day against their overlapping predictions before enlarging the
  sample. Count overlapping hours once. No tuning on 2019 results.
- Compare against native GP, gridded 75/25 GP and REA-L blend, raw
  REA-L, point MLWind replay with its original 685-candidate context
  and point blend. Treat point and grid comparisons separately.
  The point control has access to a larger network. Use matched
  HICAR when available. No 2019 national HICAR archive was identified.
- Primary comparisons are equal-site hourly scalar MAE and MAE of
  paired annual means against the gridded blend. Report every site's
  matched means with annual and monthly 90% coverage flags. Include
  high and low TPI, ground-mounted 10 m, ≥1 and ≥2.5 m/s direction,
  mean vector error, hits, misses, false alarms and CSI above 8 m/s.
  Use the REA-L vector direction for the surface blend. Require
  complete ten-minute sextets for vector measurements. Evaluate
  nominal GP intervals and the experimental leave-one-out scale
  separately. Use 50 km spatial and seven-day temporal blocks for
  annual uncertainty. Short pilots are descriptive. A complete-year
  claim requires full paired predictions and year-scale uncertainty.

## Opening pilot of independent 2019 verification

The candidate and scoring protocol were frozen in e3722b8 before
extracting held-out outcomes. The first two hourly intervals ending
01 and 02 UTC on 1 January were chosen by calendar order. This
sample tests the workflow under one weather situation.

At 27e992e with HICAR pin 0294a983, job 6033626 took 68 s on four
CPUs. The January package SHA-256 was
`1d8e7b86eafff973f95031a3b85d65e84c36d8a33912d12d9c8aeaa246cb7c7d`.
Job 6033628 ran for 162 s on one exclusive CPU node, including
input retrieval, production, restart verification and completeness
audit. The 58,060,229-byte two-hour product passed closure with
residual ≤6.05 × 10⁻¹⁴ kg m⁻² s⁻¹. At 4130d74, jobs 6033636 and
6033637 took 49 and 19 s on four CPUs for held-out extraction and
ten-minute observations. Scoring at e3722b8 verified 38 matched
six-sample means against the corrected hourly values within 0.051 m/s.
This checks scalar consistency across the two observation products.

There were 85 valid hourly scalar pairs at 43 of the 48 excluded
sites. Point MLWind had 476 and 481 contemporaneous reports. The
dated grid GP had 117 and 118. These are different information sets.
The hybrid and native gridded blend use identical conditioning data.

| Method | Equal-site speed MAE | Equal-site bias | Mean vector error |
|---|---:|---:|---:|
| Point MLWind | 1.402 | +0.393 | — |
| Station REA-L | 1.249 | +0.214 | — |
| Point blend | 1.269 | +0.348 | — |
| Gridded REA-L | 1.346 | +0.205 | 1.702 |
| Native GP | 1.385 | +0.187 | 2.294 |
| Gridded blend | 1.289 | +0.191 | 2.098 |
| Hybrid | 1.163 | +0.091 | 1.899 |

Units are m/s. The GP and blend vector controls adopt REA-L direction.
On 16 observed hours at ≥1 m/s, direction MAE was 62.17° for the
hybrid versus 66.36° for REA-L. The ≥2.5 m/s comparison had only
six pairs, 24.51° versus 25.02°. There was no paired HICAR result.

The hybrid and gridded blend speed MAEs were 2.541 vs 2.626 m/s at
11 high sites, 0.641 vs 0.762 at ten valley sites and 0.641 vs 0.840
at 15 non-rooftop 10 m sites. Every method missed all four reports
above 8 m/s. Two came from COV, with 13.0 and 12.6 m/s observed
versus 3.30 and 3.18 m/s in the hybrid. The other two were 8.1 m/s
at SLFLUK and SLFPUZ. All three sites sit high relative to their
surroundings and none is in the ground-mounted 10 m subset.
The experimental hybrid interval covered 72 of 85 reports (84.7%),
including 12 of 22 at high sites (54.5%). Mean width was 2.73 m/s.
The native GP interval covered 89.4% with mean width 5.22 m/s.
These two hours cannot estimate annual performance or calibration.

## Annual score control and uncertainty

At ba25313 the annual reader requires the frozen 2019 plan, 365
complete days of predictions and the exact reporting mask. For each
site use the same reporting hours for observations and all methods.
Calculate errors before averaging stations. Report both the mean
absolute hourly error and the absolute difference between paired
annual means. Repeat over sites with ≥90% annual coverage and ≥90%
coverage in every month.

For each of 5,000 draws resample occupied 50 km LV95 squares with
replacement and independently resample seven-day circular time blocks,
truncating the last block to the year length. Use the same sampled dates
at all sites and for both methods. Recompute each site's paired means
within each draw, then weight each site by the number of draws of its
square. Intervals are the 2.5 and 97.5 percentiles. These describe
sensitivity to the observed site and weather sample within one year.
They omit interannual variability, systematic measurement error,
missing-station bias and tuning uncertainty.

A development check used all 8,784 hours of 2020 and 403,919 available
pairs at 48 Swiss sites in 18 squares. Use the boolean union of smn and
spn in annual-target.npz, the aligned annual-prod.npz predictions,
nearest HICAR station column 0 from annualH.npz and grid.npz locations.
The three annual means bracketed 20 observations. Another 15 lay below
and 13 above the range. The simple blends use 75% point MLWind and
25% of the named model. Each entry gives the change in equal-site MAE
in m/s with its paired interval. Negative favours the first method.

| Comparison | Hourly speed | Annual mean |
|---|---:|---:|
| REA-L blend minus MLWind | −0.042 [−0.076, −0.011] | −0.010 [−0.043, +0.023] |
| HICAR blend minus REA-L blend | −0.036 [−0.062, −0.010] | −0.082 [−0.141, −0.029] |

The HICAR blend improved annual means at 36 of 48 sites compared with
the REA-L blend. These point controls provide a benchmark. No annual
projected-hybrid scores have been calculated.

## Parallel CPU qualification

At e777d37, with HICAR pinned to 0294a983, job 6033692 reproduced
both CHA intervals from 6033411 with two workers. Six workers on one
exclusive CPU node then replayed national job 6033543 for 11 February
2020. Job 6033693 took 248 s including comparison. Computing, writing
and validating the NetCDF from retained inputs took 216.53 s versus
706.50 s serial, a 3.26-fold speedup. Restart verification took
4.00 s. The grid, inputs and all 14 variables agreed exactly including
closure with peak residual 1.48 × 10⁻¹³ kg m⁻² s⁻¹ or less. The source
and worker-count metadata differ. This timing excludes input retrieval.

## Matching the final day of 2019 to HICAR

At the evaluation freeze there was no known 2019 HICAR year. The
January 2020 Swiss campaign includes two days of initialization.
At 72b7989, with HICAR pin 0294a983, job 6033686 recovered all
speeds and vector components exactly from the previous 11 February
2020 development sample. Job 6033688 read the second day of spin-up
from segments 002 and 003. They contained 24 consecutive hours
ending 31 December 2019 at 01 UTC through 1 January 2020 at 00 UTC,
with finite values at all 48 locations. The archive is from a
different 200 m simulation. Treat this as a supplementary comparison
at 24–48 hours since initialization. It cannot stand in for a fully
spun-up independent season.

## Full national block with parallel workers

At a795396, HICAR pin 0294a983, job 6033706 repeated 15 July 2020
using the same GP (6033541), static job 6033247 and six workers
each using eight remapping threads. It retrieved the 25 endpoints
again, produced hourly fields, restarted, audited the result and
compared the closed file with serial job 6033544. The 14 variables,
input digests and grid matched exactly. The maximum residual was
8.34 × 10⁻¹⁴ kg m⁻² s⁻¹ or less. Compute, write and validation took
209.95 s, and the restart check took 4.14 s. The entire job took
393 s versus 885 s serial, a 2.25-fold speedup even including the
additional comparison.

At that single rate, 7,305 solver days would take **797 exclusive
CPU node-hours**. Replacing only the measured February compute and
write time gives a separate estimate of 812 CPU node-hours. These
are scenarios, not a measured production rate or a range of
uncertainty. They leave the earlier four-day estimates of 2,916
shared CPU-hours for weather and GP, 117 shared CPU-hours for
publication, 3.02 TB and zero GPU hours unchanged. Costs of sustained
parallel I/O, training, uncertainty fields, failures and evaluation
are additional. The parallel version has no production release.

## First independent day

On 1 January 2019 the frozen model at 27e992e used the same static
domain, monthly package, GP and HICAR pin as the two-hour pilot.
Job 6033679 took 378 s on four CPUs. Job 6033681 used one exclusive
CPU node for 886 s, including 708.20 s to compute, write and
validate the fields and 4.14 s for restart verification. The
415,828,669-byte result passed the audit with 24 hours and no lag
fills. Maximum residual was 1.34 × 10⁻¹³ kg m⁻² s⁻¹ or less.
At 30a496f job 6033684 matched 43 overlapping predictors, GP maps,
speed and both wind components. All three surface fields had maximum
absolute difference zero. At 4130d74, jobs 6033680 and 6033682 took
16 and 54 s on four CPUs. At 93c9cc8 all target rows passed the pilot
overlap check. Count the 24 hours once.

All 48 targets were excluded. Of these, 44 reported and 42 had all
24 speeds. Scores use 1,046 valid speed pairs with equal station
weights. There were 456 valid vector pairs at 19 SwissMetNet sites.
All six-sample means agreed with the hourly observations to within
0.051 m/s. The point control had 473–498 contemporaneous reports,
the grid GP 117–119. The two blends weight the corresponding GP at
75% and REA-L at 25%. Units are m/s. Vector errors average distances
between predicted and observed hourly vectors.

| Method | Speed MAE | Bias | MAE of daily means | Mean vector error |
|---|---:|---:|---:|---:|
| Point MLWind | 1.345 | +0.006 | 0.978 | — |
| Station REA-L | 2.021 | +0.365 | 1.641 | — |
| Point blend | 1.364 | +0.096 | 1.016 | — |
| Gridded REA-L | 2.042 | +0.396 | 1.689 | 2.108 |
| Native GP | 1.412 | −0.236 | 1.077 | 2.279 |
| Gridded blend | 1.428 | −0.078 | 1.063 | 2.172 |
| Hybrid | 1.406 | −0.142 | 1.033 | 1.951 |

The hybrid reduced hourly speed MAE at 24 of 44 sites versus the
gridded blend. Omitting the initial two hours gave 1.429 versus
1.441 m/s over 961 pairs. The hybrid and gridded blend scored
2.733 vs 2.727 at 11 high sites, 1.185 vs 1.201 in ten valleys
and 0.902 vs 0.949 at 15 ground-mounted 10 m sites. Direction MAE
at observed speeds ≥1 m/s was 41.97° vs 44.17° (321 pairs). At
≥2.5 m/s it was 26.29° vs 26.97° (159 pairs). The valley subset
at ≥2.5 m/s deteriorated from 23.80° to 31.70° on 33 pairs.

For 58 reports above 8 m/s the hybrid had 5 hits, 53 misses and
18 false alarms. The gridded blend had 4, 54 and 14. Point MLWind
had 8, 50 and 11. High sites accounted for 53 of the observed
exceedances. The experimental 90% hybrid interval covered 78.5% of
reports overall with mean width 3.79 m/s, 48.9% at high sites and
83.8% in valleys. The native GP covered 88.6% overall with mean
width 5.39 m/s. Keep interval products experimental. This one day
does not establish seasonal or annual skill.

At baf4821 job 6033719 installed the full January day in the private
pilot. The second pass verified the existing copy. Reconciliation at
fe5b925 found 121 distinct hours in six files totalling 2,112,554,172
bytes. All share a grid and version, with no overlaps or conflicts.
Three complete days match the calendar. The two opening days and last
hour remain special cases. The early two-hour January 2019 sample is
excluded from this archive.

## Leap day and change of station package

At 27e992e and HICAR pin 0294a983, one-hour cycles 6033710–6033712
used the February 2008, December 2009 and January 2010 packages of
calendar 0494f83. The intervals began at 23 UTC on 29 February 2008,
23 UTC on 31 December 2009 and 00 UTC on 1 January 2010 respectively.
They used 56, 76 and 76 reports without lag replacement. Preparation
took 51, 53 and 52 s on four CPUs. The three serial national jobs
6033713–6033715 took 123, 122 and 117 s on exclusive CPU nodes.
All passed restart and hourly audit. Peak residual was at most
8.58 × 10⁻¹⁴ kg m⁻² s⁻¹. At a795396, audit 6033723 verified the
hour, calendar package, GP binding, domain, remapping inputs and
counts. The shared midnight endpoint had SHA-256
`26e2a410a723479cfdff436a4f0402b140fdd4e96aaf70a3c444c6fca728b64c`
in both blocks. These scratch checks test specific boundaries only.
They leave continuous raw-input coverage and climate homogeneity open.

## Second independent day and spin-up comparison

The second pilot used 31 December 2019 because it overlaps a retained
HICAR segment, after the first day passed both overlap checks. The
solver, static domain, dated conditioning rule and split were unchanged.
At 27e992e with HICAR pin 0294a983 job 6033717 used the December
package from calendar 0494f83, SHA-256
`b570f1b2a94100d4fac611556bac7363777db4a11e8116d9016e3309d7588541`.
It took 384 s on four CPUs, with 118–120 simultaneous reports.
Job 6033720 took 909 s on one exclusive CPU node. Computation,
write and validation took 712.56 s with 4.24 s for restart. All
24 intervals passed without lag fill. File size was 421,167,969 bytes.
The maximum residual was 6.36 × 10⁻¹⁴ kg m⁻² s⁻¹ or less.

At 4130d74 job 6033718 retrieved the ten-minute observations in
16 s. At 72b7989 job 6033721 extracted the paired predictions in
49 s. Both used four CPUs. Scoring at 90e8b1b aligned the 48 IDs,
positions, exclusions and timestamps with HICAR job 6033688.
There were 1,083 valid hourly pairs at 46 sites. Of these, 43 sites
had complete speed records. All 456 measured vectors were supported
by six observations with mean speed within 0.051 m/s of the corrected
hourly value. Point MLWind used 485–498 simultaneous reports.

| Method | Speed MAE | Bias | MAE of daily means | Mean vector error |
|---|---:|---:|---:|---:|
| Point MLWind | 1.190 | +0.112 | 1.041 | — |
| Station REA-L | 1.313 | −0.421 | 1.163 | — |
| Point blend | 1.099 | −0.021 | 0.944 | — |
| Gridded REA-L | 1.322 | −0.390 | 1.160 | 1.554 |
| Native GP | 1.321 | −0.032 | 1.194 | 2.040 |
| Gridded blend | 1.213 | −0.122 | 1.058 | 1.862 |
| Hybrid | 1.156 | −0.268 | 0.992 | 1.604 |
| HICAR, spin-up hours 24–48 | 1.314 | −0.528 | 1.206 | 1.325 |

As on 1 January, units are m/s and scalar errors give sites equal
weight. Compared with the gridded blend the hybrid reduced hourly
MAE at 26 of 46 sites. It scored 2.497 vs 2.630 m/s at 12 high
sites, 0.852 vs 0.753 in 13 valleys and 0.663 vs 0.704 at 15
ground-mounted 10 m stations. On 270 reports ≥1 m/s, direction
MAE was 50.72° vs 47.46° (HICAR 47.61°). On 88 reports ≥2.5 m/s
it was 23.32° vs 25.11° (HICAR 20.19°). HICAR had four hits,
41 misses and two false alarms above 8 m/s. All other methods
missed all 45 events. The experimental hybrid interval covered
78.8% with mean width 3.03 m/s. Coverage was 41.5% at high sites
and 88.1% in valleys. Native GP coverage was 88.8% at 5.29 m/s.

Across the two days, 97 of 103 reports above 8 m/s came from high
sites. Two stations, COV and SLFLUK, supplied 54 of those reports.
Even on ground-mounted 10 m installations the hybrid detected only
4 of 22, all observations from two sites. These are correlated
station-hours on two winter days. The counts flag a potentially
serious limitation for exposed terrain. They cannot estimate an
annual detection rate. Retain the frozen version for verification.
Any model changes need separate development data.

At baf4821 job 6033778 published this day to the private pilot and
verified the existing copy on retry. Reconciliation at fe5b925 found
145 distinct hours in seven files (2,533,722,141 bytes), no overlaps
or input conflicts and one grid and solver version. Four complete days
match the monthly calendar. The opening pair and the final one-hour
pilot remain separate cases. No production archive has been launched.

## Catalogue coverage for the independent year

At e764794 with HICAR pin 0294a983, job 6033728 used the REA-L FDB
view in fdb/5.21:v2 to list keys and encoded lengths. It recovered
7,075 requested entries for 11 February 2020. The seven family
totals agreed with the 61 retained GRIB files from jobs 6033494 and
6033543 (9,827,902,854 bytes). This check uses catalogue metadata.

Monthly jobs 6033729 and 6033737–6033747 repeated the inventory
for all of 2019. Reconciliation at 90e8b1b verified the twelve
checksums, sources, dates and per-family counts. The catalogue
contained all required entries for 8,760 hourly intervals including
adjacent predictors and the last midnight. The monthly requests
listed 2,460,237 entries, or 2,403,871 distinct keys after removing
the six overlapping wind levels per hour and eleven month joins.
Their listed sizes total 3.392 TB including repeated entries. This
is neither the NetCDF footprint nor the amount of actual disk I/O.
A listed record can still fail decoding or numerical checks. In
particular, the July test below encountered an out-of-range wind
in a record present in this inventory.

### Extending the inventory

The 5dd2f10 array wrapper retained the same requests and HICAR
pin. Its runtime manifest SHA-256 was
`d39bf3ee6c1d15c7bd28fd9f5427063aab61c573827e249023962f7b5ed17669`.
Tasks 0 and 239 of 6033780 verified the first and last archive
months with 208,933 and 208,945 listed records. Array 6033796
covers indices 1–167 and 180–238, with at most two one-CPU tasks
at a time. These tasks only list metadata. The complete archive
check at bc23ca2 requires all 240 month reports in calendar order
and removes shared records at both month and year boundaries.

The 2005, 2006 and 2007 inventories each passed the monthly
checks for 8,760 hours. The respective listed volumes including
duplicates were 3.401, 3.418 and 3.411 TB. In 2005 the absence
of a preceding hour removes 12 ten-minute component requests,
leaving 2,403,859 distinct keys. In 2006 and 2007 there were
2,403,871 per year. The leap year 2008 passed with 8,784 hours,
2,410,456 keys and 3.415 TB. The 2009 check found the same counts
as 2006 and 3.412 TB. Monthly checks through 2018 passed with
the same key counts for ordinary and leap years. The 2010–2013
listed volumes were 3.411, 3.416, 3.398 and 3.393 TB respectively.
The 2014–2016 volumes were 3.403, 3.395 and 3.401 TB. All 8,784
hours in 2016 were covered, with 2,410,456 distinct keys. The
2017 and 2018 checks each covered 8,760 hours and 2,403,871 keys
with 3.395 and 3.412 TB of listed requests, respectively. The
2020 inventory covered 8,784 hours with 2,410,456 distinct keys
and 3.412 TB including repeats. The 2021 inventory covered
8,760 hours with 2,403,871 distinct keys and 3.408 TB.
The 2022 and 2023 inventories each covered 8,760 hours and
2,403,871 distinct keys, with 3.409 and 3.401 TB respectively.
The 2024 inventory covered 8,784 hours, 2,410,456 distinct keys
and 3.407 TB.

At d4cd13d, job 6033961 reproduced the 2008 report byte for byte.
All 226 monthly tasks of 6033796 completed. Including the opening,
closing and 2019 controls, job 6033964 verified 240 sealed inventories
in 36 seconds. A separate local reconciliation at c077c22 from the
240 original monthly reports reproduced the full totals.json
byte for byte. SHA-256 was
`f563427933ea1a7058c6470573c5f7999d59c4ad87cb131d192e57d705810a0a`.

| 2005–2024 REA-L-CH1 inventory | Count |
|---|---:|
| Complete calendar days | 7,305 |
| Hourly intervals | 175,320 |
| Listed entries, including overlapping requests | 49,238,373 |
| Distinct keys under the frozen request rules | 48,103,759 |
| Listed bytes, including repeats | 68,109,824,201,019 |

All seven request families were present for every required date.
The horizontal and vertical wind requests account for 39.54 and
18.48 TB respectively. These are encoded catalogue sizes. Actual
production reads include daily overlaps and retries. No numerical
claim follows from a catalogue hit. Retain the daily extraction,
finite-value, physical-range and overlap checks, including the
single reviewed July exception.

## Seasonal pilot design

Before examining any additional 2019 outcomes, retain the first
calendar day of each quarter as an independent four-day sample.
Reuse 1 January once. Add 1 April, 1 July and 1 October. Keep the
HICAR spin-up day separate. The daily pipeline, evaluation model
and split remain those frozen at e3722b8. Evaluate individual days
and concatenate their matched hours for an equal-site comparison.
These four days sample specific weather conditions. They cannot
estimate seasonal or annual errors. Use the same three additional
days to check any annual point baseline before enlarging it.

### July vertical wind check

The strict 1 July solver attempt 6033790 stopped after 95 s while
reading the 10 UTC endpoint. In the original REA-L W records checked
on pp-short (6033860), 12 donor values exceeded 100 m/s in magnitude,
all on half levels 12–16. The peak was +104.699 m/s at about 11,891 m
above sea level. The lowest 28 levels stayed within 16.72 m/s. At
09 UTC the maximum absolute value anywhere was 43.81 m/s or less.
These checks establish where the extreme inputs occur. They do not
establish whether those values are realistic.

At 4677fc2 the 09–10 UTC pilot 6033866 took 156 s on one exclusive
CPU node. The level beneath the flagged levels cleared the highest
target interface by at least 5,156.99 m in every column. Replacing
the flagged samples with zero in a comparison copy left every one
of the 43,926,400 remapped interface values unchanged, including
the effect of column extrema. The retained W values were unaltered.
The original 27e992e solver passed restart and audit using the
same GP as the initial attempt. Retain the strict default. A failing
on-stencil value still requires investigation.

Job 6033879 then passed the full day with only that one endpoint
requiring review. At d4cd13d job 6033945 matched the original
00–09 UTC endpoint hashes from 6033790, both hashes from the short
pilot and all three surface fields in the overlapping hour exactly.
The preparation receipt SHA-256 was
`ee7a0d523fc6352488112b1c95e29d7c8d92df8a0eabc6b6fbcc60cba2d9f531`.
Job 6033947 at 34d20d2 preserved this receipt with the private copy.

### Four independent days

The three added days used the January configuration, HICAR pin
0294a983 and Swiss static 6033247. The 27e992e cycles used 116–120
simultaneous measurements. The table gives job numbers. Direction
observations used 4130d74, extraction 4e72e2b and publication
baf4821 except for the July input handling above.

| UTC day in 2019 | Cycle | Solver | Directions | Holdout | Publication |
|---|---:|---:|---:|---:|---:|
| 1 April | 6033785 | 6033789 | 6033786 | 6033793 | 6033907 |
| 1 July | 6033783 | 6033879 | 6033787 | 6033880 | 6033947 |
| 1 October | 6033784 | 6033791 | 6033788 | 6033795 | 6033908 |

Scoring at a7e3f15 used 4,383 matched station-hours at all 48
withheld sites. For vectors, 19 SwissMetNet stations provided
1,823 complete sets of six ten-minute observations. Their scalar
means agreed with the hourly archive within 0.051 m/s. One July
vector was missing. Scalar metrics give stations equal weight.
Vector errors average distances on paired hours. Units are m/s.

| Method | Speed MAE | Bias | Mean vector error | Hits above 8 m/s | False alarms |
|---|---:|---:|---:|---:|---:|
| Point MLWind | 1.206 | +0.035 | — | 27 | 11 |
| Point blend | 1.177 | +0.030 | — | 20 | 24 |
| Point blend with dated network | 1.199 | +0.041 | — | 15 | 24 |
| Gridded REA-L | 1.471 | +0.027 | 1.888 | 24 | 117 |
| Native GP with REA-L direction | 1.289 | −0.075 | 2.151 | 9 | 0 |
| Gridded blend | 1.240 | −0.049 | 2.038 | 8 | 14 |
| Hybrid | 1.195 | −0.090 | 1.845 | 18 | 18 |

The hybrid reduced speed MAE against the gridded blend on each
day and at 31 of 48 sites over the four days. In calendar order the
daily MAEs were 1.406, 1.048, 1.090 and 1.234, compared with 1.428,
1.114, 1.100 and 1.316. Resampling 18 spatial tiles of 50 km with
5,000 draws at seed 2020 gave a paired change of −0.045 [−0.071,
−0.017] m/s. The corresponding difference against the full-network
point blend was +0.018 [−0.043, +0.089]. These intervals condition
on four days of weather. They omit temporal sampling uncertainty.

The hybrid improved vector error over the gridded blend at 18 of
19 sites. Averaging both orders of replacing vector length and
direction gave contributions of −0.163 and −0.029 m/s to the
−0.192 m/s change. Only 11 sites improved from the direction change
and its 95% spatial interval was [−0.083, +0.020]. Direction MAE
fell from 45.09° to 43.95° on 1,341 reports ≥1 m/s and from 34.08°
to 32.11° on 650 reports ≥2.5 m/s. At the higher threshold, errors
fell from 30.89° to 25.48° at three high sites but rose from 46.19°
to 49.69° at five valley sites. For the 12 ground-mounted 10 m
vector sites, raw REA-L led with 1.582 m/s versus 1.625 hybrid.

Speed MAE was 1.999 vs 2.071 m/s for the gridded blend at 12 high
sites, 1.064 vs 1.080 in 13 valleys and 0.957 vs 1.010 at 17
ground-mounted 10 m sites. Of 186 observed hours above 8 m/s, 169
came from high sites. The hybrid missed 168 events overall and
all 14 valley events. Its average on observed exceedances was
5.34 m/s vs 9.96 measured. Its experimental 90% interval covered
82.9% overall at 3.69 m/s mean width, 62.4% at high sites and
85.5% in valleys. Native GP coverage was 89.0% at 5.21 m/s.
The four days support further vector testing. They also reveal
a large strong-wind deficit and inadequate high-site calibration.

### Nine-day CPU and storage estimate

At d4cd13d job 6033950 checked the private pilot, including the
required preparation digest. It found 217 distinct hours in ten
files, 3,781,216,615 NetCDF bytes, one grid and solver, no overlaps
and no conflicting inputs. Seven complete days match the calendar.
The two opening days have an earlier station package and the final
hour is a partial day. This leaves 7,298 calendar days outstanding
even if the seven compatible products can be reused.

Slurm elapsed times for nine completed days, including the two
opening pilots, averaged 396.1 s on four CPUs for weather and GP,
894.6 s on one exclusive CPU node for the serial solver with input
retrieval, validation and restart, and 28.3 s on two CPUs for copy,
readback and retry. The three new solver allocations lasted 893,
923 and 893 s in April, July and October. Maximum absolute flux
residual across these days was below 1.18 × 10⁻¹³ kg m⁻² s⁻¹.
The nine daily files totalled 3,739,420,735 bytes.

| Linear estimate | Exclusive CPU node-hours | Shared CPU-hours for GP and weather | Shared CPU-hours for publication | GPU node-hours | NetCDF |
|---|---:|---:|---:|---:|---:|
| 365 days | 91 | 161 | 6 | 0 | 152 GB |
| 7,305 days | 1,815 | 3,215 | 115 | 0 | 3.04 TB |

This updates the earlier four-day estimate for the serial pathway.
The July time includes the additional input checks on the successful
day. The rates exclude the failed attempt, diagnostic probes, static
preparation, verification at stations, uncertainty fields and other
exceptional retries. They do not measure sustained throughput.

## Independent 2019 point benchmarks

The point replay used the frozen model, the 747e56d plan and
archived station predictors. The input package built at db4cad5
has SHA-256
`e593e7233b54cc45227d67c4baee4f15956868a7d5178821750d6bd8ed2db003`.
At c176bce with HICAR pin 0294a983, job 6033852 reproduced all
120 hours of the quarterly and December station controls. Job
6033949 covered all 8,760 hours in 334 s on four CPUs and matched
that pilot exactly. Every retained simultaneous observation in
the dated packages matched the archived value. Scoring at a7e3f15
used 396,835 paired station-hours at 48 sites, with 5,368–8,760
reports per site. Annual means use each station's matched hours.
These benchmarks contain no 3D projection or HICAR estimates.

| Point predictor | Hourly MAE | Bias | MAE of annual means | CSI above 8 m/s |
|---|---:|---:|---:|---:|
| REA-L at station | 1.553 | +0.333 | 0.886 | 0.258 |
| MLWind replay | 1.261 | +0.089 | 0.740 | 0.216 |
| Full network, observed-only covariance | 1.262 | +0.092 | 0.741 | 0.216 |
| Dated GP | 1.300 | +0.131 | 0.766 | 0.210 |
| Dated GP with 10 km buffer | 1.316 | +0.125 | 0.769 | 0.204 |
| MLWind blend | 1.236 | +0.150 | 0.748 | 0.242 |
| Dated GP blend | 1.266 | +0.181 | 0.765 | 0.240 |
| Buffered GP blend | 1.276 | +0.177 | 0.767 | 0.233 |

Speed errors are in m/s with equal site weights. The critical
success index pools 19,053 observed exceedances and all false
alarms. The full network had 437–513 simultaneous reports. With
observed-only covariance, restricting it to 112–120 dated reports
increased hourly MAE by 0.038 [0.020, 0.058] m/s. Excluding reports
within 10 km left 90–98 and added 0.016 [0.007, 0.027]. Intervals
use 5,000 crossed resamples of 18 spatial tiles and seven-day time
blocks as specified above. The dated GP's nominal 90% interval
covered 89.0% overall, 82.9% at high sites and 87.9% in valleys.

Relative to the dated GP, adding 25% REA-L changed hourly MAE by
−0.034 [−0.080, +0.005] m/s and annual mean MAE by −0.001
[−0.051, +0.047]. At 12 high sites, mean speed bias remained
−0.620 m/s in the blend. At 13 valley sites it was +0.328.
At 17 ground-mounted 10 m sites REA-L had annual mean MAE 0.561,
compared with 0.746 for the dated blend and 0.796 for MLWind.

### Can a few days establish the ranking of site means?

For the 31 sites with ≥90% reporting every month, the dated point
blend reduced hourly MAE by 0.0355 m/s over the year versus the
dated GP. The four quarterly pilot days also favoured the blend
by 0.0251 m/s. For MAE of site means, however, the four-day change
was −0.0127 m/s and the annual change was +0.0197 m/s. The change in annual mean MAE
was +0.0118 for the 37 sites with ≥90% annual reporting.

Holding these 31 sites fixed, draw common whole days without
replacement within each quarter or month and weight each sampled
day by the stratum length divided by the number selected. Recompute
site means and errors for every draw. All 5,000 draws per design
included every station. The table gives the fraction reversing
the observed full-year sign for this pair of point methods.

| Dates sampled | Hourly MAE | MAE of site means |
|---|---:|---:|
| One day per quarter | 13.0% | 54.3% |
| One day per month | 3.0% | 34.8% |
| Four days per month | 0.0% | 9.2% |

This measures date sensitivity within 2019. It cannot predict the
hybrid's ranking or the effect of sampling a different year. Retain
all 365 days for the primary annual comparison.

## Annual vector controls at 19 withheld SwissMetNet sites

These 2019 controls combine station REA-L direction with alternative
point speeds. All methods use the same direction. The year contains
no 3D hybrid or HICAR predictions in this comparison. The frozen
network and dates are unchanged.

At 7cf635a, task 6033972_1 obtained the January reports before the
station decoder failed to load BLOSC. At 62ca265 with HICAR pin
0294a983, task 6033974_1 reused the closed January CSV and 6033992
tasks 2–12 supplied the remaining months. The reader checked sensor
IDs, unique timestamps and quality flags of at least 4. Require six
speed and direction pairs per hour. Convert meteorological direction
to east and north components before averaging. Compare the arithmetic
mean of the six speeds separately with the corrected hourly report.
The closing midnight belongs to the preceding interval.

At d626002 all monthly station REA-L speeds matched the point replay
6033949. The 2,279 measured vectors overlapping daily extracts 6033680,
6033786, 6033787, 6033788 and 6033718 agreed within 3.56 × 10⁻¹⁵ m/s.
Of 166,440 potential station-hours, 166,086 passed the original mask.
100 of these had incomplete ten-minute data. Ten further differences
exceeded 0.051 m/s, all at Grenchen, nine at 00 UTC. The maximum was
0.25 m/s. Job 6034010 confirmed 3.95 vs 3.7 m/s at 21 UTC on 3 February
and 1.0 vs 1.2 at 00 UTC on 24 April. The cause is unresolved.

The corrected archive agreed with all 166,086 eligible hourly speeds.
Keep those scalar observations. Omit only the ten reviewed conflicts
from complete vector pairs and stop if the conflict set changes.
Reinstating the ten changed every overall mean vector error by less
than 0.00007 m/s. The private vector_year.npz digest is
`edf417273dbe318cfc3eac413c977b08747063202870e133580ce386fb211349`.

| Point speed with REA-L direction | Mean vector error | Vector RMSE |
|---|---:|---:|
| REA-L | 1.884 | 2.596 |
| MLWind | 1.995 | 2.473 |
| MLWind blend | 1.908 | 2.400 |
| Dated GP | 2.040 | 2.507 |
| Dated GP blend | 1.944 | 2.429 |
| Buffered GP blend | 1.949 | 2.432 |

The table pools distances in m/s over 165,976 vectors with
8,667–8,760 per site. Relative to REA-L, the dated blend lowered
mean error at 5 of 19 sites. The equal-site change was +0.060 m/s
with a 95% interval of [−0.083, +0.185] using 5,000 crossed draws
of 15 spatial tiles and common seven-day blocks. Pooled error fell
from 3.682 to 3.435 at three high sites and rose from 1.734 to 1.807
in five valleys. Direction MAE was 38.49° for 119,772 reports ≥1 m/s,
25.45° for 59,060 ≥2.5 m/s and 13.92° for 9,538 >8 m/s.

| Observed mean speed in m/s | Pairs | REA-L vector error | Dated blend vector error |
|---|---:|---:|---:|
| Below 1 | 46,204 | 0.990 | 1.524 |
| 1 to below 2.5 | 60,712 | 1.501 | 1.539 |
| 2.5 through 8 | 49,522 | 2.572 | 2.245 |
| Above 8 | 9,538 | 5.077 | 4.996 |

These are diagnostic strata based on observed wind. They cannot
serve as a production switch. The lower RMSE and higher mean error
show why the choice of vector metric matters.

### Which changes contribute to the four-day vector gain?

At e60eec8 split vector length into hourly scalar speed and the ratio
of vector length to that speed. This ratio measures how much of the
flow remains after opposing components cancel. It is one by construction
for the gridded blend. Average the marginal error changes over all six
orders of substituting hybrid speed, ratio and direction. Their sum
reproduced the change in vector error for each paired hour.

On the four independent days the mean observed gap between scalar
speed and vector length was 0.191 m/s. It was 0.141 for the hybrid.
Of the −0.192 m/s hybrid change against the gridded blend, −0.088
came from scalar speed, −0.075 from cancellation and −0.029 from
direction. This is a numerical attribution. It does not identify
a causal effect of mass adjustment. For 482 hours below 1 m/s, raw
gridded REA-L still scored 0.918 vs 1.202 hybrid and 1.531 blend.
On 31 December separately the three contributions were −0.194,
−0.053 and −0.010 m/s. Test a control using subhourly REA-L turning
on development dates before attributing gains to the 3D solver.
Keep the original comparison and the reserved years frozen.

### Control using ten-minute REA-L turning

At a3380bc jobs 6034114 and 6034118 used retained February and
July GRIB inputs from 6033494 and 6033541, with HICAR pin 0294a983.
Interpolation at the 48 sites and six-sample averages matched all
4,608 hourly component values in controls 6033553 and 6033554
exactly at stored precision. Multiply the blend vector by the
length of the six-sample mean REA-L vector divided by the mean
of the six vector lengths. This leaves scalar speed and direction
unchanged. There are no fitted parameters or additional data
requests. These development cases were chosen before scoring this
control. They are separate from the independent evaluation.

| 2020 UTC day | Vectors | Gridded blend | With turning | Hybrid | HICAR |
|---|---:|---:|---:|---:|---:|
| 11 February | 451 | 3.328 | 3.319 | 3.048 | 3.433 |
| 15 July | 456 | 1.662 | 1.595 | 1.442 | 1.268 |

Mean vector errors are in m/s. The adjustment helped 12 of 19
sites in February and 16 in July. For the 151 July reports below
1 m/s, error fell from 1.630 to 1.486. On the 131 February reports
above 8 m/s, it rose from 4.228 to 4.241. Retain this inexpensive
control for development. It explains part of the July improvement
over the blend and little of the storm improvement. No conclusion
about annual skill or the isolated contribution of mass projection
follows from these two days.

## Restart and verification across midnight

At 844c915 jobs 6034020 and 6034024 verified and preserved five
private 2019 holdout extracts. The second job repeated the first
day and checked the other four, including the July preparation
receipt. Nearest-cell readback of all 17,280 hourly values of
speed, eastward and northward components agreed exactly. Retain
the samples under hybrid_wind/holdout_27e992e in the durable root.

On 2 January 2019 the 27e992e cycle 6034004 used 119 reports at
every hour, taking 412 s on four CPUs. The corresponding serial
solver 6034069 took 909 s on one CPU node including validation
and restart. Maximum flux residual was 1.401 × 10⁻¹³ kg m⁻² s⁻¹.
The 4e72e2b sample 6034071 took 52 s on four CPUs. At f20e2ae,
6034078 verified the inputs and 6034081 checked the join, published
via 34d20d2, retried without another copy and verified all 3,456
extracted values in 46 s on four CPUs. HICAR remained at 0294a983.

At e3dfd87 the driver checks 565 code files against manifest
`97c4837675d530e8766cd83e2fd08e32e8ad7a3a57e91105c64fdd227f1602d2`.
Job 6034098 retained and rechecked the opening day's 343-byte
predictor receipt. Both its comparison and the original array
comparison passed. Jobs 6034101 and 6034112 added the remaining
five receipts. The two adjacent receipts agreed without using the
previous day's scratch. Jobs 6034102 and 6034108 repeated the
preflight and completed-block checks. The raw shared wind hash
agreed and mean absolute national speed change across midnight was
0.337 m/s in both implementations. The 3 January trial used the
f20e2ae driver with 27e992e and HICAR 0294a983. Jobs 6034085,
6034086 and 6034088 took 442 s, 888 s and 111 s. There were
118–119 simultaneous reports and the maximum flux residual was
1.316 × 10⁻¹³ kg m⁻² s⁻¹ or less. Readback matched all 3,456
station values. The e3dfd87 check 6034119 verified both midnight
joins. National speed changed by 0.255 m/s on average in absolute
value across the second midnight.

At 646154e, assemble and join extracts 6033682, 6034071 and
6034088 with the January vector archive 6033974_1. The 72 hours
matched the annual MLWind and station REA-L replays exactly, as
did the 1,368 measured vectors. Keep this window separate from
the quarterly sample as both contain 1 January. At 46 reporting
sites (3,133 speed pairs), equal-site hourly MAE was 1.712 m/s
for the hybrid, 1.726 for the gridded blend and 1.645 for MLWind.
Mean vector error was 2.217 m/s for the hybrid and 2.431 for
the gridded blend. Direction MAE for the 1,088 observations at
or above 1 m/s was 33.52° versus 35.05°. The hybrid detected 60
of 295 winds above 8 m/s with 125 false alarms. Its nominal 90%
interval covered 81.07% of the speed pairs.

At d4cd13d job 6034201 reconciled 265 distinct pilot hours and
nine calendar-compatible days. The two earlier station packages
and final partial day remain outside the release. Eleven complete
days total 4,563,889,413 bytes, equivalent to 3.03 TB over 7,305
days. The solver averaged 895.3 s per exclusive CPU node, weather
and GP 401.7 s on four shared CPUs. This implies 1,817 CPU
node-hours plus 3,261 shared CPU-hours. Retain the nine-day
115 CPU-hour publication estimate. The 3 January finish included
station extraction and checks so cannot time publication alone.

## Can we store and calibrate the uncertainty in speed?

At 787ce63 with HICAR 0294a983, replay the GP and scale its half
5th–95th percentile range by the higher 90th percentile of absolute
normalized leave-one-out errors among simultaneous reporting stations.
Centre the interval at the archived hybrid speed and clip its lower end
at zero. Store half-widths in steps of 0.005 m/s on the 1,372,000
supported cells per hour. Leave the outer buffer masked.

On 11 February 2020 job 6034139 reproduced all 37,651,200 GP speed
values exactly. Before packing, 2,136 widths at 89 locations agreed
with the independent reader to 0.000003 m/s. A separate run of the
hour ending 02 UTC (6034136) matched those widths and packed values
exactly. The maximum packing error across the grid was 0.0025 m/s.
No observation changed inclusion among 1,145 held-out pairs. Coverage
was 82.27% overall and 73.67% at high sites for a nominal 90% range.
Checks on 1 January 2005 ending 01 UTC (6034140, four sites) and
15 July 2020 ending 14 UTC (6034141, 89 sites) also passed.

The storm day took 452 s on four shared CPUs and 39,632,512 bytes.
Repeating this separate replay for 7,305 days at the same rate would
add 3,669 CPU-hours and 290 GB. This is a single-day extrapolation.
The replay includes the full GP prediction. Measure incremental cost
with shared inference before adding uncertainty to production.

### Does conditioning on terrain help?

At 1fbb78a we held the 2020 weather fixed and varied the reporting
network over 8,760 hours excluding intervals starting on 29 February.
The sparse experiment intersects dated reports with the 2005 mask.
It represents 17–33 simultaneous reports versus 109–120 in the dated
network. These are simulated network changes in 2020. The 48-hour
pilot agreed with the annual replay. At each hour mix the empirical
rank distributions of the local terrain class and all reporters, with
weights equal to the local count and 20 respectively. The latter is
an exploratory stabilization choice. Fall back to all reporters for
fewer than two local values. Classes use 2 km TPI above 50 m, below
−50 m and the intervening band.

On 402,681 held-out point pairs, the dated 75/25 blend gave 85.20%
coverage with pooled scaling and 85.62% with terrain scaling. High-site
coverage rose from 72.80% to 79.95%. With sparse conditioning the
changes were 87.16% to 87.96% and 76.19% to 80.29%. The paired
equal-site 90% interval score changes were −0.314 [−0.598, −0.080]
and −0.204 [−0.379, −0.064] m/s, respectively, with lower better.
These are 95% block bootstrap intervals using 18 spatial tiles and
circular seven-day blocks, 5,000 draws and seed 2020. Pooled scores
with terrain scaling were 6.844 and 6.945. The unscaled symmetric
control gave 6.825 and 6.862 with about 93% coverage.

At 1e01c99, use the terrain class of the grid cell for scaling and
the mast class for reporting. They differ at two of 48 sites. No
target observations enter the scale estimate.

| National hybrid sample | Pairs | Coverage, pooled → terrain | Interval score, pooled → terrain (m/s) |
|---|---:|---:|---:|
| 1–2 January 2005 | 192 | 93.23% → 94.27% | 5.373 → 5.480 |
| 11 February 2020 | 1,145 | 82.27% → 81.48% | 16.447 → 16.164 |
| 15 July 2020 | 1,123 | 88.87% → 89.23% | 4.410 → 4.369 |

For high sites, storm coverage fell from 73.67% to 72.60% while
July improved from 81.18% to 85.37%. Keep the widths experimental.

## Do probabilities recover strong-wind frequency?

At 0e2a8e3 compare a binary threshold on the modelled mean hourly
speed with the GP probability of exceeding 8 m/s after translating
the distribution by the candidate minus GP speed. For the annual
2019 points, invert the two stored GP quantiles and verify that the
reconstructed mean agrees within 1e−8 m/s. No observation is used to
fit this translation. It does not describe uncertainty in direction.

| Sample | Observed events | Binary positives | Sum of probabilities | Pooled Brier score, binary → probability | Site frequency MAE (percentage points) |
|---|---:|---:|---:|---:|---:|
| 2019 hybrid, four quarterly days | 186 | 36 | 136.8 | 0.04244 → 0.03397 | 4.30 → 4.98 |
| 2020 hybrid, two development days | 289 | 318 | 354.0 | 0.10097 → 0.06932 | 8.84 → 9.49 |
| 2019 point blend, 396,835 pairs | 19,053 | 7,738 | 18,189.7 | 0.04135 → 0.03240 | 3.26 → 3.91 |
| 2020 point blend, 402,681 pairs | 15,464 | 5,662 | 15,755.0 | 0.03202 → 0.02572 | 2.68 → 3.39 |

Of the 36 binary positives in the quarterly sample, 18 were hits.
The translated distribution assigned only 71.4 expected events to
high sites with 169 observed. At the annual 2019 points the high-site
rate was 9.25% predicted versus 14.80% observed, and the valley rate
3.00% versus 2.27%. Opposite errors partly cancel. Equal-site Brier
score improved by 0.00901 [0.00445, 0.01416] in 2019. Absolute site
frequency error increased by 0.64 [−0.02, 1.26] percentage points
in 2019 and by 0.71 [0.16, 1.27] in 2020, with the same block design
and seed equal to the year. Treat these probabilities as exploratory.

At 646154e match by station ID, UTC interval start month, day and
hour with valid data in both years. Of 48 withheld sites, 28 had
≥90% common coverage **every month** (242,981 paired hours, six
high, six valley and 16 intermediate sites). The point blend's mean
bias kept its sign at 26 of 28. Pearson r across site biases was
0.986, Spearman r 0.910. Subtracting each year's class means left
r = 0.981, or 0.969 without CHA. The strong-wind probability bias
kept its sign at 27 sites. Station REA-L and the GP also showed
persistent mean bias (r = 0.989 and 0.985). Possible explanations
include exposure, unresolved flow and measurement differences. These
two years cannot identify the cause. Check the gridded hybrid on
the same sites before claiming better local climatology. Leave the
frozen model and holdout design unchanged.

## Recovery and calendar pilots

At cd2d15c, job 6034231 rechecked the middle day of 1–3 January
2019 from cycle 6034004 and block 6034069. It verified both sets
of shifted predictors against the independent adjacent receipts,
both raw wind hashes and mean absolute speed changes of 0.337
and 0.255 m/s across midnight. The driver manifest SHA-256 was
`c434ac313ec79da758b8c89b5fd2b8a03115968dfba3eda753f8fba8e590b4ec`.
On 31 March, job 6034232 completed the 24 weather and GP intervals
in 517 s on four shared CPUs. With the March station package and
the April product it verified both shifted predictors for the
1 April boundary going backwards. These pilots retain numerical
source 27e992e and HICAR 0294a983.

On 4 January 2019 the e3dfd87 driver ran 6034202 for 552 s on
four CPUs, 6034203 for 900 s on an exclusive CPU node and 6034204
for 49 s on four CPUs. The midnight predictors and shared wind
matched. National mean absolute speed change was 0.203 m/s.
Reconciliation 6034360 at d4cd13d passed for 289 distinct pilot
hours. Ten days were compatible with the calendar. The two opening
days with earlier station packages and last partial hour remain
excluded. The twelve full grids totalled 4,979,825,045 bytes.
The mean weather and GP and exclusive solver times rose to 414.25
and 895.67 s respectively. With the nine-day transfer estimate,
the exclusive scenario uses 1,817 CPU node-hours plus 3,477 shared
CPU-hours and 3.03 TB over 7,305 days.

At dcc546d archive check 6034253 verified the first seven available
2019 days and refused the incomplete year at manifest generation.
After adding 4 January, job 6034359 took 40 s on two CPUs and
rechecked eight days, three joins and 27,648 sampled values of
speed, eastward and northward wind. All matched the retained
extracts exactly. Selection SHA-256 was
`54af2f49decb5c3843a72e6f75a2a031dc371295ffac7e4f7f30a233f07a624e`.
The verified copies from durable storage matched the annual station
controls for 1–4 January, 1 April, 1 July, 1 October and 31 December.
The January reconstruction reproduced all 28 paired arrays and the
speed, vector and interval score files exactly.

### Consecutive January verification

Keep the four consecutive January days separate from the original
quarterly sample. They share 1 January. These are descriptive
results from 46 reporting sites. Equal-site hourly speed errors
use m/s. The high and valley groups use the 2 km TPI thresholds.

| Group | Pairs | MLWind MAE | Gridded blend MAE | Hybrid MAE | Hybrid hits / events above 8 m/s | Hybrid false alarms | Hybrid 90% interval coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 4,206 | 1.606 | 1.703 | 1.691 | 79 / 392 | 143 | 80.81% |
| High | 1,022 | 2.813 | 3.118 | 3.094 | 69 / 275 | 96 | 55.28% |
| Valley | 1,050 | 1.617 | 1.629 | 1.648 | 6 / 91 | 46 | 83.24% |

At high sites the hybrid added 31 hits and 43 false alarms versus
the gridded blend. The all-site speed gain over the blend shrank
from 0.013 to 0.003 m/s after excluding CHA. On 1,824 complete
vectors, mean error decreased from 2.421 to 2.203 m/s. Direction
MAE decreased from 36.73° to 34.98° at observed speeds ≥1 m/s
(1,410 cases) and from 25.00° to 23.35° at ≥2.5 m/s (858 cases).
Keep the experimental uncertainty field out of the default product.

### Historical pilot

At 297e0a6 the historical driver manifest SHA-256 was
`1eb28f808172c17e9d1b37b8aaea85f36464a23f558cda25df5e741cb28ba24f`.
A local dry run partitioned the 7,305 UTC starts into 1,044
successive requests of at most seven days. It checked each start
and monthly SHA against calendar 0494f83, the three stages per day
and the within-window dependencies. A separate count of finite
winds across 240 ordered monthly packages matched the planned
counts for all 175,320 hours, from 17 to 121 reports. No jobs were
submitted by this test. It checks the station plan and command
generation only. The verification archive and historical pilot
have separate destinations.

At 297e0a6 weather job 6034304 used the calendar package for
January 2005 with 121 candidates. It took 342 s on four CPUs.
Job 6034309 independently verified the first day with 20 simultaneous
reports in the first hour and 21 in the other 23 hours. Only the
first interval used a substitute lag. Compared with the 77-candidate
input of 6033440, all 37,651,200 GP speed values matched exactly.
This verifies the GP step for this date, without replacing the old
national grid or establishing skill with sparse reports.

### Shared versus exclusive CPU allocation

Job 6034223 used e3dfd87 with the same 3 January cycle 6034085,
27e992e solver, HICAR 0294a983, grid and eight remapping threads as
6034086. Only the solver allocation changed. Request eight shared
CPUs, 24 GiB and 50 minutes on pp-short. Both jobs included fresh
wind retrieval, writing, restart and audit. At dcc546d comparison
6034298 matched all inputs, netCDF signatures and all 14 variables.
Maximum flux residual was 1.316 × 10⁻¹³ kg m⁻² s⁻¹ or less. Both
files had SHA-256
`76fcdb537a46778b45309666649885f3cd6dde18e3e438ba37ad430616c36960`.

| 3 January 2019 solver | Slurm CPUs allocated | Elapsed (s) | Allocated CPU-hours | Batch peak RSS (GiB) |
|---|---:|---:|---:|---:|
| Exclusive | 256 | 888 | 63.15 | 12.50 |
| Shared | 8 | 1,194 | 2.65 | 13.15 |

At this single shared rate, the solver would use 19,383 CPU-hours
for 7,305 days. Including the twelve-day weather and GP rate and
nine-day publication rate gives **22,860 shared CPU-hours**, or
1,142 for a 365-day year. This scenario requests zero exclusive
nodes and zero GPUs. It excludes station verification, uncertainty
fields, setup, exceptions and failed attempts. It does not measure
sustained throughput, queuing, energy or charges. The earlier
exclusive scenario remains a separate reference.

### Can sampling a nearby cell recover the strong winds?

Jobs 6034369 and 6034378 at e42027a sampled the closed 27e992e
products (HICAR 0294a983). The 094543d evaluation reproduced every
original centre speed and component exactly. Compare nearest,
bilinear and minimum absolute 2 km TPI mismatch in the 3 × 3
neighbourhood with distance breaking ties. The terrain rule moved
26 of 48 samples, up to 477 m from the station. All three rules are
independent of observed winds.

The 5 × 5 neighbourhood spans 1 km between outer cell centres.
For observed speeds above 8 m/s at high sites (TPI >50 m), count
hours when all 25 speeds were ≤8 and when all 25 fell below the
observation. The last column counts sites whose observed time mean
fell outside the range of the 25 individual cell means using the
same reporting hours. These short-window means cannot establish
annual bias. Speed MAE is in m/s with equal weight per site.

| Window | Nearest | Bilinear | Terrain | All ≤8 at high sites | All below observation at high sites | Mean outside range, all sites |
|---|---:|---:|---:|---:|---:|---:|
| 11 February 2020 | 2.527 | 2.551 | 2.591 | 2/143 | 73/143 | 25/48 |
| 15 July 2020 | 0.887 | 0.902 | 0.891 | 3/3 | 3/3 | 35/48 |
| First day of each quarter, 2019 | 1.195 | 1.211 | 1.169 | 121/169 | 161/169 | 31/48 |
| 1–4 January 2019 | 1.691 | 1.683 | 1.660 | 162/275 | 243/275 | 28/46 |

With terrain matching, mean vector errors increased from 3.048 to
3.118 and 1.442 to 1.455 m/s on the two development days. They
decreased from 1.845 to 1.794 and 2.203 to 2.128 m/s on the two
2019 samples. Across all terrain, even choosing the maximum every
hour would miss 136/186 quarterly and 221/392 January events.
This rules out a small horizontal displacement alone for those
misses. It leaves unresolved exposure, height and wind amplitude
as possible explanations. Keep nearest sampling primary. Do not
pool the two 2019 windows since both include 1 January.

### Independent month boundary and next seasonal sample

Job 6034231 at cd2d15c checked 2 January against both neighbours.
The same driver ran 31 March 2019 in reverse order relative to
1 April. Weather 6034232, shared solve 6034317 and publication
6034318 used the original solver and HICAR pins. The shared wind
at 00 UTC matched across the join. The adjacent hourly mean fields
differed by 0.180 m/s in mean absolute speed. Reconciliation
6034407 at d4cd13d found 313 distinct hours and 11 complete days
matching the planned station inputs. Job 6034406 at dcc546d
verified all 31,104 sampled grid values and four joins over nine
2019 days. Selection SHA-256 was
`416cb8a43917b8c87fdd8614b013fbb875f5517c68d54be0aad4c9cbdf40f1e2`.

The 4801bff reader matched both monthly packages, observations and
annual controls for all 48 hours. Across 2,176 pairs at 47 reporting
sites the hybrid, gridded blend and point MLWind speed MAEs were
1.003, 1.060 and 1.094 m/s. They detected 7, 2 and 9 of 46 strong
winds with 1, 0 and 0 false alarms. At 912 paired vectors, hybrid
mean vector error was 1.546 vs 1.697 m/s for the blend. Direction
MAE at ≥1 m/s was 34.81° vs 36.43°. Hybrid 90% interval coverage
was 82.9%. This comparison shares 1 April with the quarterly sample.

Before examining the remaining second days, extend the frozen
quarterly sample to the first 48 hours of each calendar quarter in
2019. Reuse 2 January and add 2 April, 2 July and 2 October. Check
the original four days exactly before pooling the eight. Report
the added days separately and avoid double counting overlapping
windows. Retain the original controls, metrics and nearest cell.

At 4169271 the seasonal reader reproduced all model predictions,
observed hourly speeds and speed and interval tables exactly.
Daily and monthly conversion of the ten-minute winds differed
by up to 3.56 × 10⁻¹⁵ m/s in the measured vector components.
Use the existing annual 1e−12 m/s absolute tolerance only for this
cross-reader check. The largest numeric change in the vector table
was 7.11 × 10⁻¹⁵. At 3c5447f all 28 fields and three tables of the
March–April comparison remained identical, and the incomplete
year failed the manifest check as intended.

### Which step removes strong winds?

At 4801bff reconstruct 10 m velocities at the nearest 48 cells
from the original 27e992e remapping weights, the two lowest mass
levels and both endpoints. Use the original 75% GP speed update,
calm damping, 100 m vertical decay and 10 m interpolation. Rotate
each endpoint separately and average components and speed separately.
The background is remapped model-level wind. It differs from the
surface REA-L predictor used in the inexpensive blend. The first
two stages have no mass-balance constraint. The final stage reads
the original projected product including velocity reconstruction.

Trial 6034395 reproduced the complete remapping to 3.56 × 10⁻¹⁵ m/s
or better at both endpoints of 11 February 2020 ending 02 UTC.
Job 6034400 reproduced that hour exactly in the two development
days. Job 6034405 read seven distinct days in 2019. Every original
GP speed, final speed and both components matched the paired samples
exactly. The rows give remapped → GP-adjusted → final, in m/s for
errors and means. Strong cases use the same observed >8 m/s hours
at each step. Hits and false alarms count station-hours.

| Sample | Equal-site speed MAE | Mean vector error | Hits | False alarms | Strong mean observed | Strong mean predicted |
|---|---|---|---|---|---:|---|
| 11 February | 5.833 → 2.558 → 2.527 | 4.373 → 3.114 → 3.048 | 241 → 198 → 189 | 398 → 145 → 129 | 12.047 | 16.347 → 9.609 → 9.153 |
| 15 July | 1.026 → 0.921 → 0.887 | 1.444 → 1.480 → 1.442 | 0 → 0 → 0 | 0 → 0 → 0 | 8.733 | 6.182 → 5.282 → 5.378 |
| Quarterly 2019 | 1.514 → 1.209 → 1.195 | 1.807 → 1.870 → 1.845 | 91 → 28 → 18 | 186 → 23 → 18 | 9.958 | 7.959 → 5.439 → 5.335 |
| 1–4 January | 2.867 → 1.687 → 1.691 | 2.390 → 2.235 → 2.203 | 305 → 88 → 79 | 730 → 185 → 143 | 10.768 | 11.660 → 6.409 → 6.158 |

Of 186 quarterly events, the remapped wind already missed 95.
The station update lost another 63 hits and removed 163 false
alarms. The final step lost 10 more hits and removed five false
alarms. At high sites detections fell from 86 to 28 to 18 of 169.
In the January sample the station update removed 217 hits and 545
false alarms. The final step lost 15 hits and added six, while
removing 43 false alarms and adding one. Direction MAE at ≥1 m/s
fell in this step from 44.49° to 43.95° on quarterly dates and
35.85° to 34.98° in January. The two samples share 1 January.
These are transitions along a single calculation. A different
update would also change the subsequent projection.

### Can a weaker statistical correction retain extremes?

At 3c5447f screen the two 2020 days before projection. Scaling
the existing increment by a fraction between 0 and 1 divided by
0.75 exactly reproduces a direct update at that fraction, up to
roundoff. Both endpoint changes are parallel to the incoming wind
and neither reverses it. As a fourth experiment, for a background
B above the GP speed G only, reduce the fraction from 0.75 by
0.25 times (R − G)/(B − G) clipped to [0,1], where R is the surface
REA-L speed. This eases a downward correction only where the
surface wind supports a higher speed. Use the same factor at both
endpoints. Report errors in m/s. Strong MAE pools the 286 storm
hours above 8 m/s across reporting stations.

| Fraction | February MAE | Strong MAE | February vector error | Hits | False alarms | CSI | July MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.75 | 2.558 | 3.154 | 3.114 | 198 | 145 | 0.459 | 0.921 |
| 0.50 | 3.350 | 3.128 | 3.260 | 219 | 273 | 0.392 | 0.920 |
| 1.00 | 2.498 | 4.826 | 3.340 | 112 | 38 | 0.346 | 0.960 |
| With surface support | 3.002 | 2.790 | 3.172 | 219 | 259 | 0.402 | 0.948 |

Surface support recovered 21 detections and added 114 false alarms.
It worsened overall speed and vector errors on both days. None of
the four adjustments detected any of the three July events. Retain
0.75 for the frozen evaluation. These alternatives were screened
only before projection, with no new national solves or 2019 tuning.

### Five consecutive days in January

For 5 January 2019 the e3dfd87 driver used 6034205, 6034206 and
6034207 with the same numerical sources as 4 January. The three
stages took 626 s on four CPUs, 889 s on an exclusive node and
155 s on four CPUs. Adjacent predictor and wind hashes agreed.
Mean absolute speed change at midnight was 0.255 m/s. Maximum
residual was 1.398 × 10⁻¹³ kg m⁻² s⁻¹ or less.

At d4cd13d reconciliation 6034462 found 337 distinct hours,
12 eligible days, two days with earlier station packages and the
partial last hour. At dcc546d job 6034461 verified 34,560 grid
values across ten independent 2019 days, with five midnight joins.
Selection SHA-256 was
`9f084e9d7c291f085391dbc92882ecebc2880951851154e2edee44d99b1e8fd2`.
At c077c22 the first 96 hours of the new 120-hour comparison
reproduced all 28 arrays of the 1–4 January benchmark exactly.

The 5,289 matched reports come from 46 sites. Speed MAE gives
each site equal weight. There were 473 observations over 8 m/s.
The vector comparison uses 2,280 paired hours and direction uses
1,722 with observed speed ≥1 m/s. Wind errors are in m/s.

| Method | Speed MAE | High | Valley | Hits | False alarms | Vector error | Direction MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Point MLWind | 1.587 | 2.754 | 1.617 | 63 | 108 | — | — |
| Gridded blend | 1.670 | 3.005 | 1.630 | 69 | 141 | 2.435 | 36.31° |
| Hybrid | 1.647 | 3.011 | 1.609 | 103 | 152 | 2.205 | 35.00° |

Without CHA the hybrid gain over the blend falls from 0.023 to
0.014 m/s. On 5 January alone it scored 1.484 vs 1.547 for the
blend and 1.513 for MLWind. Across all five days the experimental
90% interval covered 80.7% overall and 54.7% at high sites. The
hybrid detected only 6/99 valley events with 52 false alarms.
Keep the intervals experimental. Do not count overlapping samples
twice or infer annual performance from these five days.

### National compute and storage

The 14 full grid files in 6034462 total 5,811,658,583 bytes, or
3.03 TB extrapolated to 7,305 days. Allow about 16 GB of scratch per
active day including intermediate files. Scratch would exceed 100 TB
if retained for the entire archive. Confirm successful publication,
restart and retention checks before any cleanup.

Fourteen weather and GP allocations averaged 436.71 s on four CPUs.
The 13 exclusive solves averaged 895.15 s per day. The 3 January
and 31 March shared solves took 1,194 and 1,082 s on eight CPUs.
With the standalone nine-day publication estimate of 28.3 s on
two CPUs the two scenarios are approximately 1,816 exclusive CPU
node-hours plus 3,660 shared CPU-hours, or 22,130 shared CPU-hours
alone. Both use zero GPUs. These extrapolations omit verification
extracts, uncertainty, exceptional retries, setup and queue time.
The standalone publication estimate omits the integrated driver's
additional checks. Treat shared throughput as provisional.

### Integrated historical cost

The first calendar day at 297e0a6 used the 27e992e solver and
0294a983 HICAR pin. Jobs 6034304, 6034339 and 6034340 ran the
three stages on shared CPUs. Solver peak batch RSS was 13.47 GiB
within a 24 GiB request. The last stage includes input checks,
publication, repeat publication, readback and predictor receipt.
The historical mode omits verification station extraction. The
24-hour grid occupied 417,413,370 bytes.

| Stage | Allocated CPUs | Opening day elapsed (s) | Planning sample | Mean elapsed (s) | 20-year CPU-hours |
|---|---:|---:|---|---:|---:|
| Input and GP | 4 | 342 | 14 complete pilot days | 436.71 | 3,545 |
| National solution | 8 | 1,259 | 3 January, 31 March 2019 and 1 January 2005 | 1,178.33 | 19,128 |
| Historical publication and checks | 4 | 64 | Opening day only | 64 | 519 |

The opening day alone used 3.249 allocated CPU-hours, equivalent
to about 23,733 CPU-hours for 7,305 days at that rate. Using the
stage averages above gives **23,192 shared CPU-hours and zero GPU
node-hours**. Scaling the fastest and slowest shared solves with
the other two rates fixed gives 21,629–24,502 CPU-hours. This range
shows sensitivity to solver timing only. It is not a confidence
interval. These figures exclude queue time, one-time preparation,
independent verification, uncertainty fields and failure recovery.
The historical publication rate rests on one day. Recheck it on
a consecutive window before committing resources.

Job 6034348 verified both predictor boundaries and all 14 NetCDF
variables against the original 6033457 result. Maximum absolute
flux residual was 7.95 × 10⁻¹⁴ kg m⁻² s⁻¹ or less. Reconciliation
found exactly one compatible complete day in the separate historical
destination. At c077c22 job 6034443 rechecked the grid, calendar,
receipt bindings and directory contents in 21 s on two CPUs. It
identified 2 January 2005 at 00 UTC as the first gap. No adjacent
pair exists yet in this destination. The station verification
archive and its incompatible pilot days remain separate.

## Independent replication in 2023

The outcome-blind plan at 747e56d has SHA-256
`2d77b93c01ceac756250afbebe511ccd05b2d496e4899f4299945120152c44f1`.
Exclude the last two ending hours before selecting station predictors.
The last eligible interval ends at 22 UTC on 31 December. The
annual comparison covers station controls. The short national
replay below tests the projected field separately.

At 1cd662c with HICAR pin 0294a983, the 2019 input file matched
db4cad5 byte for byte. Pilot 6034523 reproduced all 21 arrays
over 120 hours. At 0dba11b all five 2019 score tables matched
a7e3f15 byte for byte. The 2023 package had SHA-256
`5a88b1b52cfc4331de0d669b2ab2b0e520d6161a1a9eb3abb23f802ae9ad4514`.
The 2023 pilot 6034528 used the first day of each quarter and
22 hours on 31 December. Job 6034530 ran the 8,758 eligible hours
in 407 s on four shared CPUs. All 118 overlapping hours matched
exactly. All simultaneous station values used in the dated network
agreed with the parent archive. The annual point sample SHA-256 was
`5a4071bea8f806437331fee03ee1253375c07ca6059318f4873cd4c66f4451d2`.

At 07183f0 there were 396,519 paired station-hours at 48 sites
including 17,638 winds above 8 m/s. The full network used 335–560
reports, the dated network 106–121 and the 10 km exclusion 87–98.
Speed metrics are equal-site averages in m/s. The error of annual
means uses each site's available paired hours. CSI pools events.

| Point predictor | Hourly MAE | Bias | MAE of annual means | CSI above 8 m/s |
|---|---:|---:|---:|---:|
| Station REA-L | 1.509 | +0.292 | 0.880 | 0.231 |
| MLWind replay | 1.219 | +0.119 | 0.745 | 0.227 |
| Full network, observed-only covariance | 1.219 | +0.121 | 0.746 | 0.227 |
| Dated GP | 1.256 | +0.155 | 0.761 | 0.216 |
| Dated GP, 10 km exclusion | 1.270 | +0.151 | 0.764 | 0.211 |
| MLWind blend | 1.202 | +0.163 | 0.754 | 0.239 |
| Dated blend | 1.231 | +0.189 | 0.766 | 0.232 |
| Buffered blend | 1.240 | +0.186 | 0.765 | 0.229 |

Moving from the full observed-only GP to the dated GP increased
hourly MAE by 0.037 [0.019, 0.056] m/s. The 10 km exclusion
added 0.014 [0.006, 0.025]. Adding 25% REA-L to the dated GP
changed hourly error by −0.025 [−0.070, +0.015] and error of
annual means by +0.005 [−0.042, +0.043]. These are 95% paired
intervals from 5,000 crossed draws of 18 spatial tiles and seven-day
blocks with seed 2023. The two excluded hours carry zero weight.
At 17 ground-mounted 10 m sites the annual mean MAEs for REA-L,
MLWind and the dated blend were 0.569, 0.781 and 0.715 m/s.

The dated blend's bias was −0.698 m/s at 12 high sites and
+0.407 m/s at 13 valley sites. It detected only 82 of 1,907
valley events with 409 false alarms. The dated GP 90% interval
covered 89.63% overall, 84.38% at high sites and 88.62% in
valleys. These intervals have not been transferred to a 2023 grid.

### Are mean biases persistent across independent years?

Match 2019 and 2023 by site and interval start month, day and hour.
Require ≥90% joint availability in every month, keeping the entire
December denominator. The common sample has 199,838 hourly pairs
at 23 sites. The table compares site mean prediction errors across
years and the MAE of predicted changes in site means from 2019 to
2023. All speed quantities use m/s. The no-change MAE was 0.165.
Average observed change across these sites was −0.018.

| Point predictor | Same bias sign | Pearson r of biases | Mean predicted change | MAE of change |
|---|---:|---:|---:|---:|
| Station REA-L | 19/23 | 0.995 | −0.020 | 0.082 |
| MLWind | 23/23 | 0.991 | +0.042 | 0.109 |
| Dated GP | 22/23 | 0.993 | +0.029 | 0.110 |
| Dated blend | 23/23 | 0.994 | +0.017 | 0.095 |
| Buffered blend | 23/23 | 0.993 | +0.019 | 0.098 |

The best absolute annual means across all sites and the best
changes on this subset need not come from the same method. Keep
the station network, exposure and measurement differences in
mind. Two years do not establish a climate trend. Do not fit
corrections to the reserved sites.

### Independent 2023 vector controls

At 3762101, HICAR pin 0294a983, jobs 6034542_1 and 6034545_2–12
read the 19 SwissMetNet target records. The six ten-minute
observations must share a sensor and pass the quality screen.
Independent daily controls 6034543 and 6034549 matched 456 and
418 vectors on 1 January and 31 December within 1.78 × 10⁻¹⁵ m/s.
At fa20355 the 2019 vector archive and three score tables were
byte-identical to the earlier run. The 2023 vector archive SHA-256 was
`2ce7e69d586e21e9376ed3dd5b3375c69cb60a879fd8c73e4bb2b17a3dc8092b`.

Of 165,890 eligible hourly reports, 165,879 had complete vectors.
The largest speed discrepancy was 0.050001 m/s or less. All
station REA-L speeds matched the annual point benchmark.
The following predictions retain station REA-L direction.
Both error measures pool station-hours and use m/s.

| Magnitude | Mean vector error | Vector RMSE |
|---|---:|---:|
| REA-L vector magnitude | 1.840 | 2.510 |
| Point MLWind | 1.960 | 2.398 |
| Point MLWind blend | 1.877 | 2.332 |
| Dated GP | 1.994 | 2.424 |
| Dated blend | 1.904 | 2.356 |

The dated blend lowered RMSE while raising mean vector error,
as in 2019. Its equal-site change relative to REA-L was +0.064
[−0.077, +0.189] m/s using 15 tiles and 5,000 crossed resamples.
Five of 19 sites improved. Pooled mean errors fell from 3.519 to
3.304 at three high sites and rose from 1.695 to 1.768 at five
valley sites. Direction MAE was 36.53° above or at 1 m/s
(119,298 pairs), 23.51° above or at 2.5 (61,264), and 12.83°
above 8 (9,424). These are point controls for the national test.

### First two hours of the 2023 national replay

The January package passed the frozen calendar check and transfer
6034562. With 27e992e, HICAR pin 0294a983, 6034563 prepared the
weather and GP in 70 s on four CPUs. Job 6034565 solved both
hours in 163 s on eight shared CPUs. Job 6034581 at 43e9a55
took 40 s on four CPUs to check and extract 48 stations.
The maximum absolute mass residual was 7.30 × 10⁻¹⁴ kg m⁻² s⁻¹
or less. At ca9724a the control comparisons reproduced both
hours of the annual point and vector records. Only 87 target
reports and 38 vectors were available. Require the overlapping
hours to match before scoring the full day.

### Independent national day in 2023

The 1 January 2023 run used the frozen 27e992e model and HICAR
pin 0294a983. Job 6034589 prepared weather and GP predictors in
514 s on four CPUs. At 43e9a55 job 6034624 checked the expected
117–120 reports per hour, all 43 predictors and 3,137,600 GP
values in the overlap. The full-day posterior SHA-256 was
`814cf0adac4dc460da82f39ee8aa0dba981e3ada8da70934dc2bc4e526827ba1`.
Job 6034626 ran the national solver in 1,154 s on eight CPUs.
The grid occupied 416,140,450 bytes with maximum absolute mass
residual below 8.45 × 10⁻¹⁴ kg m⁻² s⁻¹. At 43e9a55, 6034675 took
25 s on two CPUs to reproduce all three fields exactly for both
overlapping hours. Job 6034676 took 41 s on four CPUs to extract
48 targets. At be98844 the annual point and vector controls
matched exactly and the two-hour station check passed.
The day is a scratch replication, separate from the durable
2019 verification and the archive opening.

There were 1,034 speed observations at 45 reporting sites,
including 245 observations at 11 high sites and 312 at 13
valley sites. Mean vector errors use 456 pairs. Angles use 285
observations at or above 1 m/s. Errors are in m/s except for
direction. The point blend uses the full conditioning network.

| Predictor | Speed MAE | High | Valley | Hits above 8 m/s | False alarms | Mean vector error | Direction MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Point MLWind | 1.516 | 2.624 | 1.497 | 35 | 11 | — | — |
| Point blend | 1.476 | 2.387 | 1.537 | 37 | 9 | — | — |
| Gridded REA-L | 1.932 | 2.932 | 1.927 | 57 | 83 | 1.993 | 44.58° |
| Gridded blend | 1.611 | 2.932 | 1.503 | 27 | 0 | 2.245 | 44.58° |
| Hybrid | 1.493 | 2.691 | 1.433 | 30 | 1 | 1.950 | 42.27° |

The hybrid improved on the matched gridded blend in speed,
vector error and direction. It missed 55/85 strong winds,
including all five valley events. Its nominal 90% intervals
covered 82.9% overall, 61.2% at high sites and 82.1% in valleys.
Valley direction MAE remained 71.6° across 46 qualifying winds.
This single independent day cannot establish annual skill.

## Additional 2019 national checks

All runs here keep the 27e992e solver and HICAR pin 0294a983.
On 6 January, e3dfd87 jobs 6034208–6034210 used 345 s on four
CPUs, 912 s on an exclusive node and 89 s on four CPUs. The
midnight mean absolute speed change was 0.192 m/s. Checks
6034536 and 6034537 covered 11 independent days and six joins.
At 336a3db all 28 arrays of the preceding five days matched.
On 6,342 pairs the six-day hybrid MAE was 1.655 m/s against 1.674
for the gridded blend and 1.591 for MLWind.

On 2 April, cd2d15c jobs 6034416–6034418 took 419, 1,030 and
67 s on four, eight and four shared CPUs. The change at midnight
was 0.134 m/s. Job 6034560 at d4cd13d found 385 distinct hours.
Readback 6034561 at dcc546d checked 41,472 station values from
12 independent 2019 days and seven joins. At fa20355 all 27
non-vector-observation arrays for 1 April matched the original
sample. Measured vector differences were below 10⁻¹⁵ m/s.
Across 1–2 April the 2,201 observations at 47 sites gave speed MAE
of 1.185 m/s for the hybrid, 1.275 for the gridded blend and 1.230
for MLWind. Mean vector error on 911 pairs was 1.802, 1.942 and
1.789 m/s for the hybrid, blend and gridded REA-L respectively.
These windows overlap the original four quarterly days.

### Seven consecutive days in January

For 7 January 2019 e3dfd87 jobs 6034211–6034213 took 421 s on
four CPUs, 888 s on an exclusive node and 65 s on four CPUs. The
two days shared the correct midnight predictor and wind fields.
Mean absolute speed change was 0.162 m/s. The maximum absolute
residual on 7 January was below 7.64 × 10⁻¹⁴ kg m⁻² s⁻¹.
At d4cd13d check 6034606 found 409 distinct hours. At dcc546d
readback 6034607 checked 44,928 grid values over 13 independent
days with eight joins. Selection SHA-256 was
`1da3bdfcd94bf6663a763d182fcb3f83d4d49112062cab1da50ae368a8cf5b4a`.
At a943af0 all 28 arrays matched the six-day replay exactly.

The week has 7,403 matched reports from 46 sites, with 601
speeds above 8 m/s. Speed MAEs weight stations equally. Vector
errors use 3,192 pairs and directions use 2,329 pairs with
observed speed ≥1 m/s. Speed and vector errors are in m/s.

| Method | Speed MAE | High | Valley | Hits | False alarms | Mean vector error | Direction MAE |
|---|---:|---:|---:|---:|---:|---:|---:|
| Point MLWind | 1.541 | 2.677 | 1.556 | 71 | 121 | — | — |
| Gridded blend | 1.618 | 2.931 | 1.547 | 82 | 171 | 2.388 | 35.94° |
| Hybrid | 1.597 | 2.967 | 1.512 | 114 | 196 | 2.149 | 34.19° |

The hybrid gain in speed MAE over the gridded blend was 0.021 m/s
or 0.015 without CHA. The full-network point blend scored 1.564.
The hybrid missed 487/601 strong winds, including 119/127 in
valleys. It had 67 valley false alarms. Its nominal 90% interval
covered 80.4% overall, 53.5% at high sites and 83.4% in valleys.
These observations are temporally correlated and share 1 January
with the original quarterly sample. Keep the intervals experimental.

### HICAR during the final two days of 2019

The independent overlap with the Swiss 200 m HICAR run is the
initialization of the January 2020 integration. At 24fab4d
6034532 rejected the extra record in segment 000. Audit 6034533
and the HICAR segment validator confirmed that the cold start has
a masked initial record before the first hourly mean. At 336a3db
6034534 and 6034535 checked the four segments 000–003, requiring
the initial mask on all three wind quantities and 48 subsequent
hourly means. They took 24 and 20 s on four CPUs. The 31 December
extract matched 6033688 byte for byte. The HICAR source pin was
0294a983.

The 27e992e hybrid ran 30 December from the following day's
boundary check at cd2d15c. Jobs 6034538–6034540 took 440, 902
and 68 s on four, eight and four shared CPUs. Both predictor and
wind joins passed. The midnight change was 0.166 m/s. Job 6034619
at d4cd13d found 433 distinct hours including 16 eligible days.
At dcc546d 6034618 verified 48,384 grid values across 14 days
of 2019 with nine joins. Selection SHA-256 was
`4ebc2e92c933ba706516db05cc1947b12dfb7d559c01843ecd53029bf778ce7b`.
At a943af0 speeds and intervals for 31 December matched the
90e8b1b tables byte for byte, and vector statistics matched within
10⁻¹². The checks used the independent annual controls.

Speed MAE weights 48 sites equally on 30 December (1,101 pairs)
and 46 sites on 31 December (1,083 pairs). Each day has 456
vectors at 19 sites. Direction uses 259 and 270 reports with
observed speed ≥1 m/s. Wind errors are in m/s.

| Predictor | Speed 30 Dec | Speed 31 Dec | Mean vector error 30 Dec | Mean vector error 31 Dec | Direction 30 Dec | Direction 31 Dec |
|---|---:|---:|---:|---:|---:|---:|
| Point MLWind | 1.172 | 1.190 | — | — | — | — |
| Full-network point blend | 1.091 | 1.099 | — | — | — | — |
| Gridded REA-L | 1.207 | 1.322 | 1.594 | 1.554 | 49.73° | 47.46° |
| Gridded blend | 1.162 | 1.213 | 1.913 | 1.862 | 49.73° | 47.46° |
| Hybrid | 1.110 | 1.156 | 1.725 | 1.604 | 54.91° | 50.72° |
| HICAR | 1.145 | 1.314 | 1.354 | 1.325 | 52.34° | 47.62° |

HICAR had the lowest mean vector error on both days despite
a speed bias of −0.567 and −0.528 m/s. Hybrid direction error
exceeded the gridded blend on both days. The hybrid detected
8/19 and 0/45 speeds above 8 m/s. HICAR detected 10/19 and
4/45. Nominal 90% hybrid coverage was 75.8% and 78.8%.
Conditions changed between hours 0–24 and 24–48. The comparison
cannot isolate spin-up effects or establish annual HICAR skill.

## Twenty reporting masks under fixed weather

At ca9724a the 24-hour pilot and annual run held weather,
predictors, observations, model and the 48 targets fixed to 2020.
For each mask year, select only conditioning reports available
both at the matched hour of that year and in the dated 2020
archive. Match UTC interval starts, omitting 29 February in all
leap years. Use 2020 report values in every case. No missing value
is imputed. Target means use all 8,760 predictions regardless of
target reporting. For each of the 20 masks the first day matched
the pilot exactly. All GP outputs for the 2005 and 2020 masks
matched 36b1356 exactly over the whole sample. Daily means and
report counts are in history.npz, SHA-256
`0fa4321d3ae29ad37d4580f0aba014da8f3f77b010e2f8b30290f14170f9191f`.

Differences in m/s are relative to the 2005 reporting mask.
Each station has equal weight. The intersection means the
report counts differ slightly from observed yearly counts.

| Mask year | Mean reports | Signed mean shift | Mean absolute site shift | Site range |
|---|---:|---:|---:|---:|
| 2005 | 23.42 | 0 | 0 | 0 |
| 2010 | 75.17 | +0.0043 | 0.0114 | −0.074 to +0.079 |
| 2015 | 109.23 | −0.0001 | 0.0174 | −0.197 to +0.079 |
| 2020 | 119.46 | +0.0015 | 0.0174 | −0.198 to +0.079 |
| 2024 | 117.98 | +0.0014 | 0.0173 | −0.196 to +0.078 |

The median absolute endpoint shift was 0.0072 m/s. The mean
absolute shift was 0.0173 [0.0151, 0.0207], using 2,000 common
circular seven-day resamples of the 2020 weather, excluding
leap day and retaining all sites. One site exceeded 0.1 m/s.
Its shift was −0.196 [−0.219, −0.174] m/s, equivalent to
−0.147 for the 75/25 point blend. Its full span across the
20 masks was 0.203 m/s. A small signed average can obscure a
local discontinuity. These estimates isolate reporting changes
for the point GP in one weather year. They do not estimate a
climate trend, account for instrument changes, or bound the
effect on the 250 m field after projection.

## Eight days across four quarters

The comparison specified before scoring the extra three national
days uses 1–2 January, April, July and October 2019. The 27e992e
model and 0294a983 HICAR pin are unchanged. Jobs 6034419–6034421
at cd2d15c added 2 July in 494, 900 and 66 s on four, eight
and four shared CPUs. Jobs 6034422–6034424 added 2 October in
410, 957 and 63 s. Both joins passed with mean absolute changes
of 0.311 and 0.307 m/s. Checks 6034668 and 6034669 verified the
intermediate archive. At d4cd13d reconciliation 6034740 found
481 distinct hours in pilot_27e992e, with 18 eligible days,
two early days on the older station package and one partial day.
At dcc546d readback 6034739 verified 55,296 values and 11 joins
across all 16 available 2019 days. Selection SHA-256 was
`b207b6d3010dfc8b07495de92367fa16b79922f28ecb6c4cc0568e3c4ad14b71`.

At be98844 the first days matched all original predictions and
observed speeds exactly. Measured vectors differed by at most
3.56 × 10⁻¹⁵ m/s. The speed and interval score tables matched
byte for byte. The largest numerical difference in the vector
table was below 7.11 × 10⁻¹⁵. The added days are disjoint from
the first four but adjacent in time. They are not independent
weather draws. The combined sample shares two days with the
January week. All speed MAEs give each of 48 sites equal weight.
Wind errors use m/s.

| Sample | Speed pairs | MLWind | Point blend | Gridded blend | Hybrid | Hybrid hits / events | Hybrid false alarms |
|---|---:|---:|---:|---:|---:|---:|---:|
| First days | 4,383 | 1.206 | 1.177 | 1.240 | 1.195 | 18/186 | 18 |
| Second days | 4,389 | 1.441 | 1.493 | 1.543 | 1.489 | 67/253 | 91 |
| All eight | 8,772 | 1.323 | 1.334 | 1.391 | 1.342 | 85/439 | 109 |

| Sample | Vectors | Mean vector error, blend | Hybrid | Directions ≥1 m/s | Direction MAE, blend | Hybrid |
|---|---:|---:|---:|---:|---:|---:|
| First days | 1,823 | 2.038 | 1.845 | 1,341 | 45.09° | 43.95° |
| Second days | 1,823 | 2.233 | 2.083 | 1,518 | 36.76° | 38.00° |
| All eight | 3,646 | 2.135 | 1.964 | 2,859 | 40.67° | 40.79° |

The matched gridded blend uses the same dated GP as the hybrid.
The point blend has the full MLWind conditioning network.
Against the gridded blend, the hybrid reduced speed MAE at 33
of 48 sites. Omitting each site in turn left gains of 0.041–0.060
m/s. The MAE advantage persisted when omitting each 48-hour
window in turn (0.037–0.064 m/s). The corresponding range in mean
vector error improvement was 0.161–0.181 m/s. These are sensitivity
checks on the sampled windows. Direction changes had mixed signs.

| Window | Hybrid minus gridded blend, speed MAE | Mean vector error change | Direction MAE change |
|---|---:|---:|---:|
| 1–2 January | −0.012 | −0.192 | −0.55° |
| 1–2 April | −0.090 | −0.140 | −0.81° |
| 1–2 July | −0.032 | −0.149 | +1.31° |
| 1–2 October | −0.076 | −0.200 | +0.43° |

The near-zero pooled signed bias with equal site weights
(+0.003 m/s) hides high-site bias of −0.701. In valleys, hybrid
speed MAE was 1.304 vs 1.353 for the blend and 1.414 for point
MLWind. Yet only 1/78 valley events above 8 m/s was detected,
with 30 false alarms. Just four of 13 valley sites reported these
events, 45 at one site. Gridded REA-L detected 55/78 and generated
150 false alarms. The gridded GP detected none with no false alarms.
Nominal 90% hybrid coverage was 83.1% overall, 64.2% at high sites
and 85.3% in valleys. No coefficients were selected on these days.

### Where strong valley winds are lost

At 4801bff on eight shared CPUs, 6034742 read 6033681, 6034069,
6033789, 6034417, 6033879, 6034420, 6033791 and 6034423 in 172 s.
At be98844 every product hash agreed with 6034739. The station
GP, initial, adjusted and final arrays matched 6034405 exactly over
the 120 overlapping hours. All final speed and vector components
matched the durable extracts. The sample SHA-256 was
`4a7fdb1b7ecd9a2b74853303871f87bad0ef8c5b14bbb1279e8e5b5e13bbafcf`.

| Stage | Speed MAE | Hits / 439 | False alarms | Valley MAE | Valley hits / 78 | Valley false alarms | Mean speed on strong valley reports |
|---|---:|---:|---:|---:|---:|---:|---:|
| Terrain remap | 1.884 | 284 | 663 | 1.624 | 51 | 112 | 9.198 |
| Statistical adjustment | 1.363 | 84 | 120 | 1.331 | 2 | 36 | 5.344 |
| Mass projection | 1.342 | 85 | 109 | 1.304 | 1 | 30 | 5.087 |

Mean observed speed on those 78 valley reports was 11.497 m/s.
The statistical step lost 49 valley hits while removing 76 false
alarms. The projection lost one more hit, removed seven false
alarms and added one. Across all sites projection lost 13 hits
and added 14. This describes a fixed calculation. It does not
predict the effect of projecting a different increment.

## Local station support on the development days

At 3752e5e use the 2020 storm and summer traces from 6034400.
Keep the independent evaluations frozen. For each reporting
station, subtract its GP estimate made without that report from
the observed speed. Clip residuals to ±4 m/s. Weight by a
Gaussian kernel with standard deviations of 30 km horizontally
and 100 m in the 2 km topographic position index, adding four
zero-residual observations of unit weight. This regularizes
sparsely supported locations. The targets contribute no reports.

For terrain-remapped speed B above GP speed G, subtract from
the 0.75 increment fraction the weighted residual divided by
B − G, clipped to [0, 0.25] and multiplied by a linear ramp
from zero at 6 m/s to one at 10 m/s in B. Leave upward
increments unchanged. These are experimental choices. The
02 UTC storm pilot agreed with three explicit station deletions
within 10⁻⁵ m/s. The daily run matched the pilot arrays exactly.
The comparison uses reconstructed fields before mass balancing.

| Storm metric | Frozen correction | With local support |
|---|---:|---:|
| Hourly speed MAE, m/s | 2.558 | 2.642 |
| Mean vector error, m/s | 3.114 | 3.138 |
| Speed MAE above 8 m/s | 3.154 | 3.011 |
| Hits / false alarms | 198 / 145 | 209 / 177 |
| Valley hits / false alarms | 13 / 29 | 19 / 41 |
| Valley speed MAE above 8 m/s | 6.382 | 5.804 |

The new adjustment changed 648 storm reports and 15 summer
reports. Summer speed MAE changed from 0.9211 to 0.9213 m/s,
with all three events still missed. The strong-wind improvement
came with higher overall errors and 32 additional storm false
alarms. Retain the frozen method. No additional national solve
is warranted by this comparison alone.

## Two-day restart and updated production estimate

The separate calendar pilot uses 297e0a6 for scheduling, frozen
27e992e numerics and HICAR pin 0294a983. For 2 January 2005
6034517–6034519 completed the hourly analyses, shared solve,
publication and repeat publication. The common wind field and
shifted predictors agreed across midnight. Mean absolute speed
change was 0.290 m/s. Batch solver peak RSS was 12.95 GiB within
a 24 GiB request. The second file was 410,360,365 bytes. Its
maximum absolute residual was below 1.07 × 10⁻¹³ kg m⁻² s⁻¹.

At c077c22 restart audit 6034520 found 48 consecutive hours, two
eligible products, one verified join, no incompatible files and
7,303 days remaining. The next start is 3 January 2005 at 00 UTC.
The pair used 827,773,735 bytes of NetCDF and 5.56 allocated
CPU-hours for the three production stages. The audit itself took
20 s on two CPUs. The two pilot archives overlap in time. Do not
add their durations.

The old opening files predate the predictor receipts. Requiring
both receipts failed in 6034627. Comparing raw predictor hashes
in 6034628 also failed because the hashes incorporate the ordered
station list. At 43e9a55 jobs 6034648 and 6034656 used the sealed
original weather files and verified their digests against the old
publications. All 77 original stations occurred in the 121-site
calendar. After selecting the same station order and all grid
columns, the three shifted 10 m wind-speed predictors matched
exactly at every hour. The new predictor receipts matched the
complete 121-site inputs. All 14 NetCDF variables matched the
original 6033457 and 6033458 products exactly. The station
packages and target-file digests differ as expected.

### Shared CPU planning sample

Use the nine national days with shared eight-CPU solves. The
table gives Slurm elapsed seconds. Use the shared replay for
3 January, with the original four-CPU weather preparation.
Only the opening pair used the historical finish, which includes
repeat publication, readback and predictor receipts.

| UTC date | Weather job | Seconds on 4 CPUs | Solve job | Seconds on 8 CPUs | Historical finish job | Seconds on 4 CPUs |
|---|---:|---:|---:|---:|---:|---:|
| 2005-01-01 | 6034304 | 342 | 6034339 | 1,259 | 6034340 | 64 |
| 2005-01-02 | 6034517 | 298 | 6034518 | 871 | 6034519 | 43 |
| 2019-01-03 | 6034085 | 442 | 6034223 | 1,194 | — | — |
| 2019-03-31 | 6034232 | 517 | 6034317 | 1,082 | — | — |
| 2019-04-02 | 6034416 | 419 | 6034417 | 1,030 | — | — |
| 2019-07-02 | 6034419 | 494 | 6034420 | 900 | — | — |
| 2019-10-02 | 6034422 | 410 | 6034423 | 957 | — | — |
| 2019-12-30 | 6034538 | 440 | 6034539 | 902 | — | — |
| 2023-01-01 | 6034589 | 514 | 6034626 | 1,154 | — | — |

Scaling each stage's mean elapsed time by CPUs and 7,305 days
gives 3,496 CPU-hours for inputs and inference, 16,863 for the
solver and 434 for the finish. The updated total is **20,793
allocated shared CPU-hours, zero GPU node-hours**. This replaces
the provisional three-solve extrapolation above. With publication
fixed at 53.5 s, scaling individual days gives 16,992–23,648
CPU-hours. This range illustrates timing sensitivity and carries
no statistical coverage guarantee. Shared CPU-hours are not
exclusive CPU node-hours. Serial wall time before queueing is
about 129 days. Parallel throughput at archive scale is untested.

The 20 full days in the original pilot contain 8,303,655,046
NetCDF bytes, projecting to 3.03 TB for speed and both vector
components. Allow about 16 GB scratch per active day. The estimate
excludes permanent uncertainty fields, independent validation,
network preparation, exceptional input recovery and sustained
I/O contention. Completing 349 more reserved days at the same
rate would take about 993 allocated CPU-hours before verification.
No such campaign or 20-year production allocation has been launched.

## Conditional speed correction

Can station deletions improve the statistical target before the
3D adjustment? The experiment below keeps the original GP frozen.
It uses the dated SwissMetNet network and excludes the 48 test
stations throughout. The 2019 and 2023 outcomes were available in
earlier diagnostics. Neither year enters the calibration fit.
Treat these comparisons as retrospective tests on withheld data.
See the [procedure](README.md#conditional-speed-correction).

### Fitting and development

At 2dec268, leave out each reporting station in turn at each hour.
Use the two precision diagonals for the GP mean and variance.
Check against explicit station deletion at one site per hour on
both development days and every 720 hours, with absolute tolerance
10⁻⁵. The predictions at all test sites reproduced the dated control
exactly at these checks. The 48-hour pilot contained 5,710 deletions.
The annual fit reproduced the pilot and provided 1,046,196 residuals
from 121 possible reporting sites in 8,758 hours. The 2020 calendar
omits 29 February by interval start for the reporting-mask test
and the final two hours for the predictor margin.

Standardize each deleted observation in latent GP space and clip
to ±4. With G the GP mean speed, R the REA-L speed, both in m/s,
and T the 2 km topographic position index in metres, the three
coordinates are 2 log₂(1 + G), 6 + 2 log₂((1 + R)/(1 + G)) and
3 + T/100. Clamp to an 11 × 13 × 7 grid with zero-based indices.
Deposit counts and first and second moments by trilinear weights.
Add 100 standard-normal pseudo-observations per node. Interpolate
the two moments using the same coordinates. Shift the GP location
by the local standardized mean times the original standard deviation,
and multiply that deviation by the local standardized residual
standard deviation. Use the frozen quadrature for mean physical
speed and transform latent quantiles and exceedance probabilities.
Empty neighbourhoods retain the original prediction.

At 692984b, each 2020 quarter excluded that quarter and a seven-day
margin on each side from calibration. On 402,681 paired hours
at 48 sites, hourly MAE fell from 1.183 to 1.116 m/s against the
dated 75/25 GP and REA-L blend. MAE of station means fell from
0.735 to 0.610 m/s. The corresponding 95% paired intervals for
the differences were [−0.107, −0.038] and [−0.193, −0.064] m/s.
Nominal 90% coverage fell from 89.75% to 86.31%. The interval
score improved from 7.214 to 6.136 m/s. Valley detections above
8 m/s fell from 98 to 66 out of 1,774 events.

### Transfer to two other years

At 97117fd fit one table using only 2020 starts from 8 January
00 UTC to 31 December 21 UTC with the same leap-day omission.
This excludes the week adjacent to 2019, leaving 8,590 hours
and 1,026,064 residuals. The transfer table SHA-256 is
`7c341062e0c6055132c1e69b0598e2bc6309554a445aaba40a3c1eaeb1f54ec2`.
The two annual point comparisons cover 396,835 and 396,519 paired
observations at 48 sites. Average absolute errors equally over
stations. Use each site's reporting hours for both annual means.
All speed errors below use m/s. The full network is the MLWind
replay and the dated network is the subset available to the
historical reconstruction.

| Point prediction | 2019 hourly | 2019 annual means | 2023 hourly | 2023 annual means |
|---|---:|---:|---:|---:|
| Station REA-L | 1.553 | 0.886 | 1.509 | 0.880 |
| Full MLWind | 1.261 | 0.740 | 1.219 | 0.745 |
| Full 75/25 blend | 1.236 | 0.748 | 1.202 | 0.754 |
| Dated 75/25 blend | 1.266 | 0.765 | 1.231 | 0.766 |
| Dated conditional | 1.209 | 0.660 | 1.163 | 0.633 |

At 0006394 use 5,000 paired draws crossing 18 spatial tiles of
50 km with common circular seven-day blocks. Seed by year and
retain zero weight for both excluded 2023 hours. The table gives
candidate minus comparator and 95% intervals in m/s, recomputing
the site means for every draw.

| Comparator | Year | Hourly MAE difference | Annual mean MAE difference |
|---|---|---:|---:|
| Dated blend | 2019 | −0.057 [−0.106, −0.011] | −0.105 [−0.203, −0.013] |
| Dated blend | 2023 | −0.069 [−0.110, −0.036] | −0.132 [−0.209, −0.059] |
| Full MLWind | 2019 | −0.052 [−0.126, +0.017] | −0.080 [−0.186, +0.024] |
| Full MLWind | 2023 | −0.056 [−0.130, +0.008] | −0.112 [−0.201, −0.030] |
| Full blend | 2019 | −0.027 [−0.081, +0.019] | −0.088 [−0.188, +0.006] |
| Full blend | 2023 | −0.039 [−0.091, +0.002] | −0.121 [−0.203, −0.043] |

Against the dated blend the correction improved hourly error at
38 and 39 stations, and annual mean error at 33 and 35. Relative
to MLWind it won hourly at 32 sites in each year, with intervals
including zero. Mean signed bias increased from +0.181 and +0.189
for the dated blend to +0.213 and +0.235. At 17 ground-mounted
10 m sites, station REA-L alone had smaller annual mean errors
(0.561 and 0.569) than the correction (0.621 and 0.576).
On the [23 sites with matched hours](#are-mean-biases-persistent-across-independent-years)
the MAE of changes between the two years was 0.101 for the
correction, 0.095 for the dated blend and 0.082 for REA-L.

With unchanged station REA-L direction at 19 sites, the conditional
mean vector error fell from the dated blend's 1.944 to 1.850 m/s
in 2019 and from 1.904 to 1.806 in 2023. The samples had 165,976
and 165,879 vectors. Direction is identical by construction.

### Strong winds and interval reliability

| Metric | 2019 dated blend | 2019 conditional | 2023 dated blend | 2023 conditional |
|---|---:|---:|---:|---:|
| Hits above 8 m/s | 5,191 | 7,216 | 4,534 | 6,890 |
| False alarms | 2,547 | 4,925 | 1,923 | 4,109 |
| Critical success index | 0.240 | 0.301 | 0.232 | 0.317 |
| High-site hits | 4,310 | 6,325 | 3,933 | 6,220 |
| Valley hits | 137 | 118 | 82 | 55 |
| Pooled Brier score | 0.0324 | 0.0309 | 0.0301 | 0.0281 |
| Pooled 90% coverage | 88.1% | 85.3% | 88.3% | 86.4% |
| Mean interval score in m/s | 7.704 | 6.572 | 7.535 | 6.419 |

High sites have TPI above 50 m and valleys below −50 m. The
conditional prediction detected only 118/2,410 and 55/1,907
valley events. The blend probabilities use the original GP
distribution shifted by its speed adjustment. Equal-site paired
Brier differences include zero in both years. Lower interval
scores coexist with systematic undercoverage. At the 19 SwissMetNet
sites, 5.1% and 5.0% of observations fell below the conditional
5th percentile on average across stations. At the other 29 sites
the corresponding fractions were 15.7% and 15.3%. The worst
individual coverage was 41.7% and 41.1%. Annual site biases
accounted for 27% of equal-site mean squared error in each year.
Treat the quantiles as experimental. They describe point wind
uncertainty and omit structural uncertainty in the terrain model.

### Reporting network sensitivity

At 391b7a5 hold the 2020 winds and quarter fits fixed. Apply the
2005 reporting mask using only observations available in both
networks, giving 17–33 simultaneous reports. Reproduce the dense
control exactly and compare the sparse two-day pilot with the annual
sample. With 402,681 paired observations, hourly MAE was 1.130
versus 1.196 m/s for the sparse blend. Station mean MAE was 0.616
versus 0.741. Conditional coverage was 86.2%. Across all 8,758
eligible predictions per site, the change from sparse to dense
averaged +0.0006 m/s with mean absolute site shift 0.019 m/s and
range −0.219 to +0.084 m/s. The largest absolute shift for the
blend was 0.148 m/s. This isolates sensitivity to network changes
in one weather year. It cannot establish 2005 accuracy or trend
homogeneity.

### Excluding stations within 10 km

Remove all 23 of 121 dated sites within 10 km of any of the
48 targets. At 8230286 recompute the 2020 station deletions
and refit with the 98 remaining candidates, using the same
8,590-hour transfer window. This leaves 837,764 residuals.
The exclusion applies to fitting this table and to simultaneous
conditioning. The original MLWind training is unchanged.

At bda478b with HICAR pin 0294a983, pilots 6034851 and 6034852
matched the 120 and 118 previously archived hours. Full runs
6034856 and 6034857 each took 128 s on four shared CPUs. Both
reproduced their pilot distributions and all the original buffered
GP speeds exactly. Scoring at 8230286 used the same observations,
uncertainty method and site weights as the main comparison.

| Year | Metric in m/s | Buffered blend | Buffered conditional | Difference and 95% interval | Sites improved |
|---|---|---:|---:|---|---:|
| 2019 | Hourly MAE | 1.276 | 1.215 | −0.061 [−0.112, −0.013] | 39/48 |
| 2019 | MAE of annual means | 0.767 | 0.651 | −0.116 [−0.212, −0.018] | 31/48 |
| 2023 | Hourly MAE | 1.240 | 1.168 | −0.072 [−0.116, −0.037] | 40/48 |
| 2023 | MAE of annual means | 0.765 | 0.627 | −0.139 [−0.215, −0.065] | 36/48 |

The gain over the matched blend persisted. In valleys the hourly
differences were +0.001 and −0.005 m/s. Valley hits fell from
127 to 110 and 82 to 55. Conditional 90% coverage was 85.5%
and 86.4% overall. These tests do not resolve representativeness
in terrain without test stations.

## Conditional national trials

Reuse the retained LV95 inputs for 11 February and 15 July
2020 and 1 January 2023. Use the corresponding held-out quarter
fits for 2020 and the fixed 2020 transfer table for 2023. The
quarter file SHA-256 is
`a0884ae5f4a9ba41b549543005d3a39808fc2a391b753d1ec2cb46a147f6937f`.
The 24 levels, 75% target increment, taper, projection and
endpoint averaging stay fixed. The revised target enters before
projection. Its direction comes from the flow calculation.

At 12819e2 with HICAR pin 0294a983, the one-hour pilot 6034839
used the interval 01–02 UTC on 11 February 2020. It reproduced
all 1,568,800 original GP means exactly. The projected peak
was 43.61 m/s and maximum absolute mass residual was below
1.58 × 10⁻¹³ kg m⁻² s⁻¹. The single hour took 97 s on eight
shared CPUs. At 2d9a25b the grid-cell means and bounds at the
withheld sites agreed with independent reconstructions within
0.00002 m/s. Strong-wind MAE fell from 2.939 to 2.793 m/s
while overall MAE rose from 2.749 to 2.847 m/s. The full days
below include this hour once.

### Comparison at withheld stations

Speed MAE in m/s weights reporting sites equally. Vector error
in m/s pools concurrent SwissMetNet observations. The cheap
gridded methods use REA-L direction. The calibrated surface
target is the corrected GP mean. The calibrated gridded blend
mixes that target with 25% parent speed. The projected methods
modify the terrain-adjusted flow before solving for mass closure.
The MLWind comparison uses station predictors and the full
conditioning network. HICAR is available on the development
days. See [development controls](#speed-and-event-skill) and
the [January comparison](#independent-national-day-in-2023).

| Method | February speed | July speed | January speed | February vector | July vector | January vector |
|---|---:|---:|---:|---:|---:|---:|
| MLWind point speed | 2.171 | 0.980 | 1.516 | — | — | — |
| HICAR | 4.352 | 0.896 | — | 3.433 | 1.268 | — |
| Original gridded blend | 2.499 | 0.980 | 1.611 | 3.328 | 1.662 | 2.245 |
| Original projected hybrid | 2.527 | 0.887 | 1.493 | 3.048 | 1.442 | 1.950 |
| Calibrated surface target | 2.618 | 0.917 | 1.497 | 3.480 | 1.574 | 2.072 |
| Calibrated gridded blend | 2.635 | 0.921 | 1.503 | 3.388 | 1.540 | 1.958 |
| Calibrated projected hybrid | 2.672 | 0.859 | 1.435 | 3.102 | 1.376 | 1.751 |

There were 1,145, 1,123 and 1,034 speed pairs at 48, 48 and 45
reporting sites. Vector counts were 451, 456 and 456. Direction
MAE for observed speed ≥1 m/s changed from 27.45° to 27.36°,
37.81° to 37.84° and 42.27° to 42.08° versus the original
projected hybrid. HICAR led on July vector error. The calibrated
projection reduced vector error against its own cheap blend on
all three days. This comparison includes changes in magnitude,
direction and within-hour cancellation.

Draw the occupied 50 km tiles with replacement 5,000 times,
retaining each station's daily record together. The following
differences use equal site weights for both metrics, with 95%
intervals conditional on the weather of each day. Negative
values favour the calibrated projected hybrid.

| Date | Speed vs original projection | Vector vs original projection | Vector vs calibrated blend |
|---|---:|---:|---:|
| 2020-02-11 | +0.145 [+0.016, +0.274] | +0.055 [−0.030, +0.151] | −0.290 [−0.476, −0.117] |
| 2020-07-15 | −0.028 [−0.064, +0.004] | −0.067 [−0.099, −0.029] | −0.165 [−0.255, −0.090] |
| 2023-01-01 | −0.058 [−0.150, +0.014] | −0.200 [−0.298, −0.116] | −0.207 [−0.319, −0.107] |

During the storm, MAE for the 286 observations above 8 m/s
fell from 3.392 to 3.225 m/s. Hits increased from 189 to 199
but false alarms rose from 129 to 157. The critical success
index fell from 0.455 to 0.449 and signed bias rose from +0.532
to +0.891 m/s. The valley subset gained five hits and seven
false alarms. Both projections missed all three July events.
In January hits rose from 30 to 41 of 85 with false alarms
rising from one to seven. All five valley events were missed.

For this comparison translate each GP's 5th and 95th percentiles
by the difference between its projected speed and statistical
mean, clipping the lower bound at zero. Omit any additional
hourly spread multiplier. Nominal 90% coverage was 70.9%, 94.6%
and 84.2% for the original projection and 69.0%, 89.8% and 83.0%
for the candidate. The earlier 2023 interval used a separate
spread adjustment.

### National field changes and resource use

For all three days, all 37,651,200 original GP values per day
matched exactly before changing the statistical target. Repeat
publication, archive audit, mass closure and independent checks
at all target locations passed. The second February hour matched
the one-hour pilot exactly at all sampled sites, including both
wind components. All jobs used eight shared CPUs and zero GPUs.

| Day | Job | Inference s | Solve with retry and audit s | Job s | Peak m/s | Maximum mass residual in kg m⁻² s⁻¹ |
|---|---:|---:|---:|---:|---:|---:|
| February | 6034841 | 257 | 934 | 1,272 | 44.09 | 1.58 × 10⁻¹³ |
| July | 6034842 | 237 | 922 | 1,195 | 14.33 | 9.10 × 10⁻¹⁴ |
| January | 6034849 | 229 | 822 | 1,086 | 20.61 | 7.50 × 10⁻¹⁴ |

The three replays used 7.90 allocated CPU-hours in total with
a maximum batch RSS of 13.54 GiB. They used existing weather
and solver inputs, included redundant statistical checks and
omitted durable publication. Keep the [20-year estimate](#shared-cpu-planning-sample)
for the original model only. The candidate NetCDF files contained
411,444,527, 415,968,758 and 416,135,235 bytes. Scaling their mean
gives 3.03 TB for the three 10 m fields, excluding uncertainty.

At b017d96, separate readbacks 6034874, 6034870 and 6034877
compared the fields across the 1,372,000 untapered cells
per hour. All 50 sums for the second February hour reproduced
pilot 6034863 exactly. This is the interior rectangle, including
areas outside Switzerland. Compute the weight assigned to data
by interpolating n/(n + 100) using the deposited count n at each
node. The final two columns give the fraction of cell-hours
where that weight was below one half. The weight describes the
table fit. It does not measure predictive reliability.

| Day | Mean target change | Mean projected change | Mean absolute projected change | Mean projected change on high terrain | Prior majority | Prior majority on high terrain |
|---|---:|---:|---:|---:|---:|---:|
| February | +0.360 | +0.267 | 0.283 | +0.419 | 16.88% | 35.65% |
| July | −0.152 | −0.085 | 0.213 | +0.061 | 0.19% | 0.91% |
| January | −0.033 | +0.010 | 0.270 | +0.179 | 1.90% | 6.24% |

Speeds are in m/s. On the storm day, the fraction of interior
cell-hours above 8 m/s rose from 17.28% to 19.98%. The observed
false alarms and limited empirical support on high terrain argue
against adopting the table unchanged. Keep the original projected
model as the comparison standard. The [follow-up
experiment](terrain_calibration.md) bounds the increment
relative to the diagnostic background and evaluates a larger
calibration sample at the original withheld sites.
