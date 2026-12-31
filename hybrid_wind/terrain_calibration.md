# Wind corrections over complex terrain

**Keep the frozen 250 m model for the full 2019 comparison.** A bounded
correction removed most of the storm penalty of the first calibrated
model and improved two other days. It still missed every strong valley
wind on the January test day. No variant has a verified annual projected
field. The station evidence below suggests separating the decision about
the central wind estimate from the decision about its uncertainty.

Use the [frozen protocol](qualification.md#independent-evaluation-freeze)
and [conditional GP](qualification.md#conditional-speed-correction). The
48 target IDs are excluded throughout. Development uses 2020. The 2019
and 2023 samples are outside the calibration period, but earlier results
were available when designing these experiments. The new comparisons are
retrospective. Speed errors in m/s weight reporting sites equally.
Vector errors average Euclidean distances over paired reports. Count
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
more weather regimes. No national uncertainty fields have been added
to the product. This comparison concerns speed only.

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
