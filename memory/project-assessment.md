# ICON-HICAR experimental evidence

## Linard 12-hour full-domain wind pilot

The Swiss 200 m winter case for 2020-01-14 00–12 UTC passed as two
six-hour segments on Linard `normal` using 12 nodes and 48 GPUs. The
checkpoint handoff and all 12 hourly wind intervals passed validation. The
pinned `158d50c6` run had an empty 04 UTC wind record. HICAR `195b96bb`
adds double-precision wind interval accounting and samples 10 m winds
after the surface-layer calculation. Linard needed allocation-aware CPU
affinity and an explicit NCCL socket network on `hsn0`.

Successful jobs used 29:23 total allocation time. Advection took 11:34 of
24:40 in the model, including communication waits that overlap other timers.
Thirteen native forcing records took a median 457 s each, including 236 s
in vertical column reconstruction. The warm segment wrote 3.00 GB raw and
2.20 GB after verified lossless compression. The smallest sampled GPU memory
margin was about 0.9 GiB on an 80 GiB device. Across 1,788 matched pairs at
149 stations, HICAR versus REA-L speed RMSE was 1.92 versus 2.14 m/s and
vector RMSE was 2.51 versus 2.66 m/s. This is one winter cold-start case.
Exact evidence is in `case_studies/swiss_200m/validation/`
`swiss_200m_linard_12h_pilot_20261126.json`.

The maintained launcher and hourly-wind configuration now pin that release,
use NCCL sockets on Linard's `hsn0`, and verify GPU capacity across the entire
allocation. The 16-node `normal` job `444347` ran the same 00–06 UTC
window with the configured Sx setting enabled. All six wind intervals,
including 04 UTC, and the terminal restart passed. All 64 GPUs had 80 GiB,
with 12.6 GiB minimum sampled headroom. The job took 19:55. Advection
accounted for 607 of 1,068 model seconds, including communication waits
that overlap other timers. This was a single cold-start qualification.
See `case_studies/swiss_200m/validation/swiss_200m_linard_production_20261126.json`.

With the same build on 11 Linard nodes and 44 80 GiB GPUs, job `450178`
exhausted device memory on the first one-batch RRTMGP call. The temporary
namelist variant `rrtmgp_block_N=160` split the radiation columns into two
batches. Job `450212` completed two hours of the same winter case in 11:44
with 8.6 GiB minimum sampled headroom. Both hourly wind intervals and the
02 UTC terminal restart passed. The default allocator was used. Against the
matched 16-node run, physical-core hourly speed RMSE was at most 0.00079 m/s
at 10 m and 0.00034 m/s across 50--250 m. Local differences reached 0.25 m/s
at 10 m and 1.79 km in diagnosed PBL height. The node layout and radiation
batch size both differ in this comparison.

The two one-hour runs `450220` and `450240` reproduced the continuous
11-node hourly output and all 199 terminal checkpoint variables bit for bit
over the physical core. Six raw wind arrays differed only in 564 cells on
one outer guard row after restart. The 11-node sunrise continuation `450223`
also passed from the 16-node 06 UTC checkpoint with strict restart checks,
finite surface fluxes, positive shortwave at 08 UTC, and 8.6 GiB minimum
sampled GPU headroom. Longer windows and other seasons remain open.
See `case_studies/swiss_200m/validation/swiss_200m_linard_11node_20261128.json`.

## Hybrid 250 m diagnostic wind analysis

The 2005–2024 objective is 175,320 hourly 10 m speeds and vectors across
Switzerland within 5,000 GPU node-hours, with CPU and storage separate.
Use the native 1,480 × 1,060 LV95 predictor grid, analytic density and
24-level incremental projection. Keep solver 27e992e frozen. At
30d7196 April weather job 6035017 made joint speed and uncertainty
maps while reproducing the original 27e992e GP file from 6035019
byte for byte. At f65469e July 6035023–6035025 completed the
combined workflow. October 6035043 recovered two hourly maps
from 6035026 before 6035053–6035054 solved and published. The
independent reader checked all three pairs of daily products.
April publication retry 6035105 matched the original checksum.

At a58a9ca [station recovery](../hybrid_wind/README.md#historical-station-calendar-and-retries)
regenerated missing, unsealed and damaged monthly files for
July 2005, February 2008 and December 2024 from the corrected
observations. All 240 digests matched. At 905824f job 6036972
[retrieved a lost REA-L endpoint](../hybrid_wind/README.md#recovering-an-interior-forcing-endpoint)
from FDB on 24 July 2005. Both adjacent hours reproduced the
published speeds, vectors, closure and packed limits exactly.
Both trials used isolated copies with known input checksums.
Genuine archive gaps remain unresolved.

At 1f73ae7 the joint restart check identified missing limits
on 2 January 2005. Job 6035146 retained them from the
original cycle after matching 24 packed grid hashes. The 3 January
hybrid speed MAE was 0.582 vs 0.729 m/s blend and 0.649 REA-L
at four masts. At the three 10 m masts REA-L led with 0.490 vs
0.558 hybrid. One mast was at 15 m.

At 7050103 two-CPU solves 6035164 and 6035240 reproduced both
eight-CPU files byte for byte. Job 6035243 at d6f271c completed
the first fresh two-CPU solve between f65469e weather 6035242
and publication 6035244. At b7b5afc joint audit 6035245 verified
winds and limits on 1–4 January 2005 and 31 December 2024.
All 14 variables in hour 175,320 matched the independent pilot.
The historical stream lacks 7,300 days starting 5 January 2005.

At d6f271c and f65469e, the pooled stage means from 30
weather runs, 21 two-CPU solves and three historical finishes
imply 9,400 allocated shared CPU-hours and zero GPU node-hours
for 20 years. File sizes from 54 wind and 31 interval days
indicate 3.57 TB, plus staging, validation and retries. SEK
outputs measured 3.19 TB for 137,327 hours with 7.38 TB of
operational inputs (6035635, 6035639, 6035652).

At 4fca3cc the concurrent station and wind replay matched all
14 archived variables and 24 pairs of packed uncertainty grids.
Using eight Slurm CPUs on nid001229, 8 January and 7 July 2019
took 536 and 547 s (6035779, 6035768) including private publication.
The same trials with one normal-shared GPU on nid001064 took
526 s each (6035710, 6035762). January took 789 s on a busier
CPU host (6035761). After interruption 6035705, CPU job 6035708
recovered two station maps and recomputed winds from midnight.

At bd88827 the blind 9 January 2019 test on nid001229 took
1,127 s serial (6035781) and 642 s streamed (6035782) on eight
CPUs including durable publication and verification. GPU remapping
on nid001064 took 526 s (6035783). Independent readback 6035784
at f6d2780 matched inputs, all 14 wind variables, packed grids
and station samples exactly. The trial is separate from the 47
days. The hybrid missed all 33 strong valley hours and packed
limits covered just 40/109 strong observations on that day.
At d87bc69 the two-thread station inference replay 6035786
changed the posterior slightly and failed before publication.
Retain four inference threads (6035787, drift check 6035808).

At 319af67, six allocated CPUs with four inference threads
matched all archived variables and packed limits, averaging
583 s versus 546.5 s on eight CPUs for 8 January and 7 July
2019 (6035871/72, 6035895/96). This saved 20% in allocated
CPU time. At c979f94, 6035938/40/42 tested CUDA terrain
adjustment and mass projection. Full replays 6035941/43 at
2d8e30e averaged 428.5 s on eight CPUs and one normal-shared
GPU. Seventeen wind values differed by at most 2.39e-7 m/s.
Peak mass residual was 1.51e-13 kg m⁻² s⁻¹. Station waits and
reads took 60% through close. Try six CPUs for economical
exact replays or GPU balance for lower latency. Test durable
historical publication and contention before revising the budget.
In the f813670 audit of 12 fresh runs, the final wind endpoint led the
last station map by 108–414 s. With both producer times fixed,
faster wind processing alone could save at most about 7–10 s
on the two GPU balance days or 53 s for the 10 January CPU
directional run. Prioritize station inference on GPU runs.
See hybrid_wind/terrain_calibration.md.

At e777d37 a six-worker replay on one CPU node matched all 14
February variables exactly. At a795396 job 6033706 repeated July
including fresh input retrieval, restart, full audit and comparison
in 393 s versus 885 s with serial execution. All variables matched.
At the July rate the solver would require 797 exclusive CPU node-hours
for 20 years. Keep this estimate separate from the shared costs above.
The faster mode remains an engineering test.

The private pilot under the durable root in
`hybrid_wind/pilot_27e992e` passed reconciliation in 6034740 with 481
distinct hours and 18 complete days matching the station calendar.
The 2005 opening days use an earlier package. The last hour of 2024 is
a partial day. Keep those three products out of the daily release.
Additional one-hour tests on leap day 2008 and either side of midnight
at the start of 2010 passed restart and input checks. No full production
allocation has been started.

At d555fe5 the 11 February and 15 July 2020 hybrid speed MAEs were
2.527 and 0.887 m/s versus 2.499 and 0.980 for the gridded blend.
Point MLWind led in February. HICAR and the hybrid were close in July.
The storm hybrid detected nine additional >8 m/s events at the cost
of 37 extra false alarms relative to the blend. Hybrid mean vector errors
were 3.048 and 1.442 m/s vs 3.328 and 1.662 for the blend. HICAR led
in July at 1.268. At be8b520 magnitude accounted for 87–88% of the
pooled vector gains over the blend. Direction gains were uncertain.
Keep the original solver as a candidate for independent evaluation.

The three 2020 development hours gave hybrid MAE of 1.190, 2.802 and
1.022 m/s versus 1.275, 2.730 and 1.108 for the cheap gridded blend.
At 11c4b9b a neutral shear adjustment reduced storm diagnostic errors at
12 high sites from 15.42 to 6.77 m/s. It increased hybrid MAE in January
and February. Keep it out of production. At 1154e00 the original hybrid
gave 2.20 m/s mean vector error over 57 SwissMetNet station-hours versus
2.65 HICAR and 2.77 REA-L, driven by the single storm hour. Direction
MAE was 16.68 degrees on 31 cases above the speed threshold. Do not use
the compensated return flow (15.50 m/s peak vertical change) or HICAR
wind_only (frozen horizontal winds).

For the 43,823 pre-2010 hours with missing predictors, the dated station
screen at 9c923dd found 17–77 reporting sites per hour. Job 6033377 at
7a9969e ran the first two hours of 2005 nationally with reconstructed
GP speeds and 20–21 reports. The solver job including direct wind retrieval,
restart and audit took 148 s. Only eight station-hours were available for
verification. In a matched 2020 storm replay the mean absolute GP speed
difference from using rebuilt predictors was 0.00016 m/s. It reached
0.446 m/s locally where the terrain exposure sector changed.

At 27e992e two independent Swiss daily runs for 1–2 January 2005
passed all 48 GP checkpoints and the midnight predictor and wind joins.
At 76992c5 both vector components and speed matched the four-hour
reference exactly. Jobs 6033457 and 6033458 took 892 and 880 s on one
exclusive CPU node each. Their combined
daily scratch use was about 15.8 GB per day including intermediate files.

At four opening holdouts, hybrid speed MAE was 1.078 vs 1.204 m/s
for the blend (192 station-hours). The gain fell to 0.045 m/s
without the 15 m mast at BUF. Mean vector error was 1.710 vs 1.914
for the blend on 191 pairs. Direction MAE at or above 1 m/s increased
from 30.25° for REA-L to 33.77° for the hybrid. Test sensitivity to
light winds and mast height before interpreting the directional gain
in the 2020 cases.

The historical GP uses reporting sites in both posterior solves.
At 62dbb3a the opening maps agreed with the original implementation
within 0.000012 m/s using identical finite reports. In the four seasonal
2010 samples expanding the 76-site network changed station-week means
by −0.294 to +0.332 m/s.

At 0494f83 the dated SwissMetNet rule covered all 175,320 hours with
17 or more reports. The private calendar of 240 monthly station packages
and 7,305 daily inputs verified on a second pass. At b59d2fe all seven
weather-regime series were complete. Raw predictors passed probes on
leap day 2008, across 2009–2010 and at archive end. The maximum 2010
speed predictor discrepancy at 21 sites was below 0.00054 m/s. The
raw archive has not been checked exhaustively. At 27e992e controlled
recovery from one GP checkpoint reproduced both opening maps exactly.
The monthly inputs also reproduced both maps and the historical hybrid
closed hour 175,320 nationally with 119 reports and no substituted lag.

At 36b1356 and ad3fe5b on 8,760 matched 2020 hours, using the dated
rule increased GP hourly MAE by 0.0288 m/s relative to the full network.
Switching to full conditioning shifted four of 48 predicted site means
by more than 0.2 m/s. Even the dated rule grows from 23.50 mean reports
in 2005 to 119.51 in 2024. Do not interpret trends without testing network
effects. The dated 75/25 blend improved hourly MAE by 0.0475 m/s and
MAE of means by 0.0217 m/s over the dated GP. Keep it as the primary
speed control. At 41cc9f1 the 2020 hybrid beat a native speed blend
retaining REA-L direction on mean vector error in all three development
hours (pooled 2.197 vs 2.465 m/s).

The original nominal GP 90% interval covered 89.75% on average
across 48 sites in 2020 and 85.17% at 12 high sites. Transferring
the dated GP interval to the hybrid covered 70.9% of the storm day.
The GP weather and terrain adjustment at 77d58d9 reached 74.9%.
Scaling by simultaneous hybrid residuals on 41 separate partner
sites at 45314f3 reached 91.9% in February (12.62 m/s mean width)
and 95.5% in July (3.93 m/s). Transferring July's scale to February
failed at 66.4%. At d459bec the partner data had no support for the
first 43,823 timestamps. At f9a5b4d leave-one-out GP errors among
the reporting stations gave hybrid interval coverage of 93.2% in
the opening 48 hours, 82.3% on the February day and 88.9% on the July
day. Storm coverage at high sites was 73.7%. Keep all intervals
experimental.

At 787ce63 a full storm-day width replay matched all GP cells.
Packing added 39.6 MB and changed none of 1,145 interval inclusion
decisions. At 1fbb78a conditioning widths on terrain improved
high-site coverage from 72.8% to 80.0% on the matched 2020 point
blend. At 1e01c99 storm hybrid coverage there fell from 73.7% to
72.6%. Keep widths experimental and time them with shared inference.

At 0e2a8e3 translating GP probabilities to the point blend lowered
annual Brier scores for speeds above 8 m/s in 2019 and 2020, but
increased mean absolute site-frequency error in both. In 2019
high sites had 14.80% observed versus 9.25% expected and valleys
2.27% versus 3.00%. At 646154e, 26 of 28 sites with ≥90% common
monthly coverage kept the same sign of mean speed bias across
years, 27 of 28 for event frequency. Check whether the gridded
hybrid reduces these persistent errors. Do not fit to these sites.

At 3f3200b opening the sides and varying map scale had little effect
on the two Swiss development hours. In the storm, lowering the model
top from 24 to 16 levels changed mean absolute speed by 0.090 m/s
and allowing only uniform changes in top transport by 0.405 m/s.
Keep the national buffer and open top. At 061eeb8 the storm had 97
Swiss columns above 40 m/s in absolute reconstructed vertical wind,
peaking at 80.55 m/s over a steep slope. Removing the terrain blend
increased the Swiss 10 m peak from 43.64 to 88.54 m/s. Reject that
change. At a05f968 distributing the terrain increment along level
normals reduced the storm peak vertical speed to 50.88 m/s and the
count above 40 m/s to 11. Overall speed MAE changed little, but at
23 sites above 8 m/s it rose by 0.092 m/s. The Swiss 10 m maximum
increased to 45.97 m/s.

At 8832924 full-day replays matched all published control fields to
within 0.000002 m/s. The normal adjustment reduced February storm
column-hours above 40 m/s absolute vertical velocity from 960 to 82.
It reduced speed MAE by 0.041 m/s overall but increased it by 0.074
for 286 reports above 8 m/s and by 0.073 after dropping the original
test hour. It missed seven more events with 14 fewer false alarms.
July speed MAE changed by −0.002. Keep this variant experimental.

At 747e56d the outcome-blind 2019 design retained 396,835 paired
opportunities at 48 sites. Of 37 sites with ≥90% annual reporting,
31 also met that level every month, including 12 non-rooftop 10 m
masts. The historical 10 km buffer leaves 98 of 121 candidates,
with 90–98 simultaneous reports in 2019. At 19851ae a separate
10 km exclusion increased annual GP hourly MAE by 0.024 m/s in 2020.

The REA-L catalogue covered all 7,305 days at 5dd2f10 and
e764794 for 2019. At d4cd13d job 6033964 checked 240 months,
48,103,759 distinct keys and 68.11 TB listed including repeats.
A local c077c22 reconciliation matched totals.json byte for byte.
This verifies metadata availability only. On 1 July 2019 the 10 UTC
source contained 12 vertical winds above 100 m/s in magnitude.
At 4677fc2 the level below them cleared the target by ≥5.156 km.
All 43,926,400 target values matched a comparison with those samples
zeroed. The solver used unaltered winds. Preserve the preparation
receipt and the strict default for any other case.

At e3722b8 freeze the 27e992e solver and 747e56d plan. Keep 2019
and 2023 out of tuning. Exclude the final two ending hours of 2023
for overlap. At a7e3f15 the first day of each 2019 quarter yielded
4,383 speed pairs at 48 sites. Equal-site MAE was 1.195 m/s hybrid,
1.240 gridded blend and 1.177 full-network point blend. On 1,823
vectors the hybrid scored 1.845 vs 2.038 for the gridded blend.
Most of the gain came from magnitude. The hybrid missed 168 of 186
observed winds above 8 m/s. Its experimental 90% interval covered
82.9% overall and 62.4% at high sites. On 31 December separately,
HICAR spin-up led on 456 vectors with 1.325 m/s vs 1.604 hybrid.

For 396,835 hourly pairs in 2019, the full-network MLWind point
replay scored 1.261 m/s hourly and 0.740 on annual means. The dated
GP scored 1.300 and 0.766, its point blend 1.266 and 0.765. At 31
monthly-complete sites (≥90%), the blend improved four-day mean
MAE by 0.013 but worsened annual mean MAE by 0.020 m/s.

At d626002 the annual 2019 reference includes 165,976 vectors
at 19 withheld sites. Omit ten reviewed Grenchen conflicts for
vectors only. Dated point blend versus station REA-L increased
pooled mean vector error from 1.884 to 1.944 m/s while reducing
RMSE from 2.596 to 2.429. The mean error increase concentrated
below 1 m/s. The paired equal-site change was +0.060 [−0.083,
+0.185] m/s. Both controls use REA-L direction.

At 07183f0 jobs 6034528 and 6034530 from 1cd662c replicated
point controls over 8,758 independent 2023 hours. Exclude the
last two. On 396,519 pairs, hourly and annual site mean MAEs
were 1.219 and 0.745 m/s for MLWind, 1.231 and 0.766 for the
dated point blend. Across 23 sites with ≥90% joint monthly
coverage both kept the same bias sign at every site between
2019 and 2023. Station REA-L best captured changes in those
means (0.082 m/s MAE). At fa20355 the 165,879 complete 2023
vectors showed lower RMSE for the dated blend (2.356 vs 2.510)
but higher mean error (1.904 vs 1.840) than station REA-L.

At ca9724a using the same 2020 reports and weather with all
20 masks reproduced the 2005 and 2020 controls exactly. The
2024 vs 2005 masks shifted predicted annual point GP means by
+0.0014 m/s across 48 sites but −0.196 at one. Check network
discontinuities locally before interpreting climate trends.

At e60eec8, speed, within-hour cancellation and direction account
for 0.088, 0.075 and 0.029 m/s of the four-day hybrid vector gain
over the gridded blend. At a3380bc a cheap alternative accounting
for six ten-minute REA-L winds cut blend error by 0.008 and 0.066
m/s on the February and July development days. The hybrid remained
ahead on both, HICAR led in July. Keep the frozen comparison.

The 1–7 January 2019 window reproduced all 28 earlier arrays
for 1–6 January. At a943af0 across 7,403 pairs the hybrid speed
MAE was 1.597 vs 1.618 m/s for the gridded blend and 1.541 for
point MLWind. Mean vector error was 2.149 vs 2.388 for the blend.
The hybrid detected 114 of 601 winds above 8 m/s with 196 false
alarms. The nominal 90% interval covered 53.5% at high sites.
Keep this window separate from the quarterly sample.

At 094543d even the strongest of 25 nearby cells missed 136/186
quarterly and 221/392 January events (1–4 January). Retain nearest
sampling. Stage diagnostics 6034400 and 6034405 at 4801bff showed
quarterly hits falling from 91 to 28 after station adjustment
and to 18 after projection. False alarms fell from 186 to 23 to
18. At 3c5447f weakening the downward update when supported by
surface REA-L added 21 storm hits and 114 false alarms before
projection in February 2020. Keep the original 75% correction.

At cd2d15c jobs 6034416–6034424 added the second days of
April, July and October. Readback 6034739 at dcc546d verified
55,296 values across 16 independent 2019 days with 11 joins.
At be98844 the first 48 hours per quarter yielded 8,772 speed
pairs at 48 sites. MAE was 1.342 m/s hybrid, 1.391 gridded
blend and 1.323 MLWind. The hybrid improved on the blend in
each 48-hour window. Mean vector error fell from 2.135 to
1.964 m/s but direction MAE was 40.79° vs 40.67°. High-site
90% coverage was 64.2%.

At cdd5dfa job 6035650 audited all 47 distinct days of 2019,
42 joins and 162,432 wind values. The 12 new dates used
17.70 allocated CPU-hours plus the W investigation and readback.
A 30 June strict W stop required scoped support testing. Five
values above 100 m/s at 9.3–10.7 km were entirely outside
the stencil. All 43,926,400 interface values matched when
zeroing these values in a separate test. Job 6035561 used
the unchanged data and 6035637 published the result.

At 4fca3cc across 51,383 valid reports, the 47-day hourly
hybrid speed MAE was 1.264 vs 1.324 m/s for the gridded blend,
1.250 for the point blend and 1.259 for MLWind. Pooled vector
error fell from 2.045 to 1.864 m/s vs the grid blend, improving
all 19 sites. Both grid gains survived omission of any one of
five weather periods. The gain in angle remained unresolved.
Sampled observed site means differed from 2019 means by 0.202
m/s in mean absolute terms. Completing the 318 missing days
would take around 418 allocated CPU-hours and 155 GB plus audits.

The hybrid detected 14 of 302 valley hours above 8 m/s,
including none of 39 added events. The dated gridded GP detected
none before projection. At the five 10 m non-rooftop valley
sites, VSMAD accounted for all 133 events. Reconstructed 90%
limits covered 90.66% overall, 85.17% at high sites and 59.69%
on observed strong winds. All 33,408 packed pairs from the
29 days with published limits agreed within outward rounding.

At 0ca3ede jobs 6035185 and 6035186 held 2020 weather fixed
and retained reports only at sites also reporting at the matched
2005 hour. At d57aec2 the absolute projected daily mean speed
change exceeded 0.1 m/s on 24.1% of supported cells in the
February storm and 3.8% on the July day. Test local reporting
effects before interpreting trends.

At 4801bff trace 6034742 showed valley hits falling from 51/78
to 2/78 after the station adjustment, then 1/78 after projection.
False alarms fell from 112 to 36 to 30. Four sites reported the
events. At 3752e5e the local leave-one-out variant on the 2020
development storm recovered 11 hits with 32 more false alarms
and higher overall errors before projection. Retain the frozen
correction. Check new extreme-wind methods on development data.

At 97117fd a conditional GP correction learned from 1,026,064
station deletions in 2020 cut hourly point speed MAE against
the dated blend from 1.266 to 1.209 m/s in 2019 and 1.231 to
1.163 in 2023. MAE of annual means fell from 0.765 to 0.660
and 0.766 to 0.633. Gains persisted with the 10 km exclusion
at 8230286. At 0006394 hourly intervals against full MLWind
included zero. Conditional 90% coverage was 85–86%. At 391b7a5
the early reporting mask shifted one site mean by 0.219 m/s.

At 12819e2 trials 6034841, 6034842 and 6034849 passed publication,
repeat and closure checks. At 2d9a25b the corrected projection
reduced vector error against its own cheap blend on all three
days. Against the frozen hybrid, February storm speed MAE rose
2.527 to 2.672 m/s with 28 extra false alarms. July and January
speed and vector errors fell. At b017d96 the storm mean rose
0.419 m/s over high terrain.

At bc4a77f, bounding the calibrated target against the remapped
background in 6034888–6034890 reduced the additional storm MAE
from +0.145 to +0.015 m/s and the extra false alarms from 28 to
five. July and January MAE improved by 0.031 and 0.057 m/s over
the frozen projection. Retain 27e992e as the verification model.

At 8893511 flow-relative DEM angles, wind speed aloft and
station residual trees reduced hourly point MAE from 1.261 to
1.124 m/s vs MLWind in 2019 and from 1.219 to 1.086 in 2023.
Errors in station means fell from 0.740 to 0.569 and 0.745 to
0.570. At ef42fb5 removing sites within 10 km from both residual
calibration and hourly conditioning retained most gains. At
Mattmark in 2019 the ordinary directional correction detected
none of 1,417 observed strong winds, although selecting that many
highest ranked hours in hindsight recovered 979.

At e57f82b jobs 6035856–6035858 applied the bounded directional
update on the national grid. Speed MAE changed from 2.527 to
2.528 m/s in February 2020, 0.887 to 0.821 in July 2020 and
1.493 to 1.424 in January 2023. Both models detected only
10 of 49 storm valley events. At 0c77fb9 check 6035860
reproduced all 14 variables of pilot 6035854. The excess
speed jump across 1 km parent boundaries increased in all 72
hours within Switzerland.

At 4d2d260 the interpolated correction inputs in jobs 6035950–52
reduced the excess jump relative to replication in every hour,
but it still exceeded the original in all 72 (audit 6035953 at
874b57b). The storm pilot 6035949 repeated exactly. At 1858c71
equal-site speed errors were 2.527, 0.819 and 1.421 m/s.
The seasonal cases retained gains. Reconstructed limits missed
34/54 strong valley hours. Mattmark missed all 24 storm events
and Kesch had 22 false alarms.

At 930561d jobs 6036023/27 interpolated the GP weather inputs
in 17 × 17 patches around each held-out cell. At cd5be03 the
corrected target showed 82–91% less excess jump than with
replicated GP inputs. Before projection the target MAE changed
by −0.014, −0.016 and +0.004 m/s. The national trial
at b78d894 (pilot 6036039 and days 6036045–47, HICAR 0294a983)
retained full Swiss support. At 8f18d61 audit 6036049 matched
the storm pilot and verified 72 hourly wind and limit fields.
Daily mean absolute excess at 1 km boundaries fell 76–97% for
speed and 77–98% for vectors against the original hybrid.
Speed MAE was 2.526, 0.810 and 1.428 m/s. Only July showed
a clear gain over interpolating tree inputs alone. The storm
valley score worsened from 10 hits and 22 false alarms to 8
and 27 for 49 events. Packed limits covered 2,975 of 3,302
reports but only 20 of 54 strong valley winds. The three days
used 6.43 allocated CPU-hours with prepared inputs. Keep the
original verification and bounds frozen.

At 8c56058 (HICAR 0294a983), pilot 6036057 and 6036059–61
projected the same interpolated GP without the directional
correction. At 1dbd422, interpolation alone removed 86–96%
of the excess speed jump. The bounded correction reduced MAE
by 0.071 m/s in July and January. On the storm day it left
valley hits at 8/49 and added two false alarms at Kesch.
Interpolation accounted for the two lost hits at Flüela Hospiz.
All three versions missed every strong hour at Mattmark.

At f689a2c jobs 6036067–68 replayed statistical targets at
the 48 held-out cells on the 47 selected 2019 days. At 1dbd422,
before bounding or projection, the correction lowered GP speed
MAE from 1.355 to 1.201 m/s. The gain survived omitting any
period. Differences against point MLWind and the projected
hybrid remained spatially uncertain. Only 4 of 302 strong
valley hours were detected. Keep the candidate experimental.

At 4d65534 jobs 6036130–33 projected the frozen candidate
on 8–9 January and 7 July 2019. Audit 6036134 at bdb7441
verified the January join and all 72 hours. Absolute boundary
excess fell by 92–98% for both speed and vectors. Daily speed
MAE fell by 0.002–0.044 m/s, with a clear reduction only on
8 January. Both models detected six of 71 strong valley winds.
The candidate's 90% limits covered 23 of 71. These are previously
examined dates. Revisit the misses on development cases.

At a265701 the 1 January 2023 station restart (6036141/43)
reproduced both targets and packed limits on reference winds
exactly. The 24 map steps took 491.5 s on four CPUs.
The standalone directional driver reproduced one
hour of 1 January 2023 exactly (6036142) and passed single-hour
checks at both archive endpoints (6036144/45). These used
prepared predictors and private publication.

At 00cb96a job 6036152 reduced warm station time from 20.40
to 17.96 s per hour with concurrent weather and tree evaluation.
At f120351 the shorter boundary strips cut this to 14.84 s
(6036165). The first three hours on each of three reference
dates matched both targets and packed limits exactly (6036165,
6036167/68). Job 6036166 reproduced all 14 wind variables and
both limits for one projected January hour. The live CPU
stream at 2a1b371 recovered two station checkpoints after
6036194. Jobs 6036229/30 reproduced all 14 wind variables,
25 forcing endpoints and 24 packed pairs per day exactly
for 8–9 January 2019. Both jobs shared a host and took 831
and 884 s. Independent audit 6036231 checked the stored pair.

At c3d3f7a and 9f18687, paired station runs 6036417, 6036424
and 6036425 on nid001065 cut warm inference from 15.92 to
7.14 s/h with CUDA. All five station fields and both packed
limits on reference winds matched for nine hours across three
dates. The three short inference runs including setup saved
26%. Threaded CPU covariance at 6036418 gave no overall gain.
The alternate encoder at 6036426 matched three January hours
but its timing was confounded by device variability. Keep
the original encoder.

At bdfb2e0 one normal-shared GPU ran both station inference
and the wind solver. Job 6036430 stopped at two hours. Job
6036434 recovered both maps on 8 January 2019. A fresh run
on 9 January took 471 s (6036435) vs 623 s on CPU (6036431)
including private durable publication. Both GPU jobs shared
nid001065. All speeds and packed limits matched across 48
hours. Thirteen vector component values changed by at most
5.97e-8 m/s. Readback at 878795d (6036457/58) verified the
published fields and midnight join. The one fresh GPU rate
scales to 956 individual GPU-hours plus 7,646 host CPU-hours.
Keep the planning budget pending sustained historical tests.
These repeats add no new verification dates.

In the four simultaneous fresh replays 6036506–09 on one
normal-shared node, the same driver ran 8 and 9 January twice
in 718 s total. Readbacks 6036511/12 verified the two joins.
At fa4ef01 the measured rate implies 364 elapsed node-hours,
1,455 individual GPU-hours and 11,639 allocated host CPU-hours.
Both the wind loop and station encoder slowed compared with
6036435. Retain the staged budget. Compare placement and
shared load on distinct dates before extrapolating further.

At 4313d4a the new 10 January run 6036239 took 565 s on eight
CPUs through durable publication, with 2.05 s total wait and
read time for maps 2–24. Job 6036246 checked the 9–10 January
join and station extraction. At 46e1f90 the candidate had
speed MAE 1.369 vs 1.404 m/s grid blend and 1.356 point MLWind
at 45 sites. Vector error fell by 0.220 m/s vs the grid blend.
The candidate missed all 76 observations above 8 m/s and its
limits covered only 42. Keep the original budget pending matched
concurrency tests.

At 28f8372 jobs 6036515–18 and 6036525–28 added eight sampled
2019 days for the directional model. All independent readbacks
at 5c30018 passed. At 42f92e0 the four days sharing one CPU host
took 1,303 s together versus 566 s for four different dates on
separate hosts. At c2ac122 speed MAE was 1.102 m/s vs 1.217 for
the grid blend and 1.182 for MLWind. Only the first difference
was clear. Mean vector error was 1.619 vs 1.710 for the corrected
grid blend. The station adjustment removed all five background
valley hits in 24 events. No annual or HICAR result follows.
See [the eight days](../hybrid_wind/terrain_calibration.md#eight-additional-days-in-2019).

At 019a298 the 2019 draw reached two days per month. Producers
6036602–05, 6036610–13, 6036618–21 and 6036626–29 added 16 days.
All independent checks at 4cd6bff passed. At 401498b the 24 days
gave 1.130 m/s speed MAE across 26,246 reports at 48 sites vs
1.259 grid blend and 1.210 MLWind. Only the grid contrast was
clear. Vector error fell from 1.926 to 1.666 m/s at 19 sites.
The directional model detected 1/80 strong valley reports.
Interval coverage was 91.5% overall and 62.0% on strong winds.

At 31 monthly-complete sites the 2019 estimated hourly MAE
was 1.127 ± 0.015 m/s vs 1.181 MLWind. MAE of annual means
was 0.682 vs 0.674. At 4700267 the hourly gain held across all
4,096 one-day-per-month subsets but the annual ranking varied.
Keep full-year point scores distinct from projected estimates.
See the [24-day results](../hybrid_wind/terrain_calibration.md#verified-24-day-sample-and-2019-estimates).

At d0f5e33 the directional point model gave the smallest hourly
and station-mean errors on 199,838 paired 2019 and 2023 hours
at 23 sites. For the change in annual means, MAE was 0.107 m/s
vs 0.109 MLWind, 0.096 for 75% MLWind plus 25% REA-L and 0.082
for REA-L. With 24 days per year and the dated blend as control,
only 36.7% of 5,000 simulated samples recovered the small advantage
over MLWind. Keep the projected trial focused on hourly and terrain
diagnostics. Avoid close rankings of estimated interannual changes.
See [the matched comparison](../hybrid_wind/terrain_calibration.md#matched-annual-changes-in-2019-and-2023).

At b21f4e6 [matching stations and calendar hours](../hybrid_wind/terrain_calibration.md#how-much-does-annual-station-selection-change-the-comparison)
left estimated hybrid minus MLWind annual-mean MAE of −0.001
and −0.007 m/s in 2019 and 2023 versus +0.008 and −0.083 on
the separate 31-site panels. Most of this contrast comes from
station selection. Hourly gains on the 23 matched sites were
0.070 m/s both years. Spatial intervals against MLWind include
zero. The panel retains just 480/2,410 and 281/1,907 observed
strong valley hours. Keep the original all-site extremes alongside
the matched annual scores. Both national samples use 24 days.

At 1c0b054 [local reweighting](../hybrid_wind/terrain_calibration.md#how-many-strong-winds-can-local-reweighting-recover)
could reach only 59/200 strong valley reports with a scalar blend
of four surface speeds. At the 13 station coordinates in 2019,
2020 and 2023, 1,969 strong reports had all four point speeds
and level 71 at or below 8 m/s. Mattmark and Flüela supplied
1,916 of these. HICAR detected none of the 765 in this subset
in 2020. The vertical and probability alternatives increased
valley MAE. Keep the existing model.

At c6a35ae [hourly partner directions](../hybrid_wind/terrain_calibration.md#do-the-two-partner-masts-see-a-persistent-wind-axis)
show persistent alignment at Mattmark. Strong-wind direction
improved after projection in both national samples but speeds
averaged only about 4.1 m/s. Matching month, parent flow and
observed speed class across 2019 and 2023 left an axis shift
of +0.85° there and +14.87° at Flüela. Review exposure and
instrument history before interpreting direction trends.
Retain both holdouts and prioritize continuous verification.

At 1a4ef11 [1–23 January 2019](../hybrid_wind/terrain_calibration.md#continuous-verification-through-23-january-2019)
passed all 22 joins. For 24,198 reports at 46 sites, hourly speed
MAE was 1.447 vs 1.524 m/s for the blend and 1.456 for point MLWind.
Only the grid comparison excluded zero in the spatial intervals.
Vector error fell from 2.273 to 1.992 m/s. The hybrid caught
19/303 strong valley reports. At 31 consistently reporting sites
105/253 day pairs reversed the small hourly disadvantage against
MLWind. Complete the month before changing the annual estimates.
[24–31 January](../hybrid_wind/README.md#completing-january-2019)
producers 6037268–75 and readers 6037276–83 need a Slurm status
check and retrieval after a connection timeout. Preserve these jobs.
At f2938f0 [readback recovery](../hybrid_wind/README.md#recovering-the-interrupted-january-readback)
reproduced the 15- and 23-day samples and all ten tables exactly.
Truncated and corrupted transfers failed before publication. Use
mode january to retrieve the eight outstanding job pairs only.

The [experimental direction warning](../hybrid_wind/terrain_calibration.md#direction-errors-and-weak-horizontal-vectors)
flags weak vectors or turns above 45° relative to REA-L. Across
the two 24-day samples at measured speeds ≥2.5 m/s it marked
497 of 7,443 reports and caught 118 of 306 errors above 90°.
In January it caught 18 of 78. A packed national day passed
readback and matched all 1,152 station flags. Keep this optional
and preserve the original vectors.

At 631e906 the [24 matched national dates in 2023](../hybrid_wind/terrain_calibration.md#verified-24-day-replication-in-2023)
passed readback through 6036867. On 25,796 reports at 48 sites,
speed MAE was 1.115 vs 1.257 m/s for the grid blend and 1.180
for MLWind. Only the grid contrast was clear. The directional
point MAE was 1.049. The station update removed all 21 hits
and 103 false alarms in 120 strong valley hours. Projection
recovered none. Provisional limits covered 21/120. At 31 sites
the estimated MAE of annual means was 0.709 vs 0.793 for MLWind,
reversing the 2019 order. Changing the control reversed the
ranking of estimated interannual changes at 23 common sites.

On 24,634 matched station-hours per year, station means explained
0.263 and 0.311 of the 0.307 and 0.349 m²/s² speed MSE reductions
in 2019 and 2023. In 2023 the estimated annual vector improvement
against the corrected blend with cancellation was 0.004 ± 0.008
m/s at 12 standard masts. The 24 dates scaled to 9,229 allocated
CPU-hours for production and 1,168 for independent readback,
3.56 TB for the two products. Keep the candidate in pilot use.

At ef86a1f the [fixed HICAR exposure](../hybrid_wind/terrain_calibration.md#does-the-2020-hicar-wind-climatology-transfer)
reduced directional point MAE of station means by 0.032 and
0.026 m/s in 2019 and 2023. It lost strong valley hits. The
static 250 m variant at 7a8bb89 reduced speed MAE after station
adjustment by 0.006 and 0.008 m/s before projection on 23 and 24 dates at 631e906. At 4562e9b
jobs 6036947–50 reproduced all control fields and mass residuals
for four hours with varying seasons. At 150c7ee projected MAE
fell by 0.009 m/s on 180 reports. Three of four changes exceeding
1 m/s were on the atlas edge. Keep the candidate experimental.

At a51bb9f [the 2019 CPU audit](../hybrid_wind/terrain_calibration.md#national-cpu-cost-including-readback)
gave 9,463 allocated CPU-hours plus 1,054 for independent
readback at one producer per host. Including the four
simultaneous days on one host raises the mixed estimate to
11,411 plus 1,048. The 24 pairs scale to 3.56 TB. At 727a1ca
and 588f697 jobs 6036876–77 verified [24 July 2005](../hybrid_wind/terrain_calibration.md#a-national-day-at-minimum-historical-support)
with only 17–18 reports, including the archive minimum. On
96 corrected speeds the hybrid MAE was 0.672 m/s vs 0.528
remapped and 0.915 grid blend. At the three standard masts
these were 0.609, 0.552 and 0.776. No strong winds were observed.
Keep this directional stress test outside the historical release.

At fb73a88 and 3db9747 jobs 6036869–70 reproduced all four
station network replays. With the 2005 reporting mask, 90% point
coverage fell by 0.40 and 0.24 percentage points in 2019 and
2023. Strong valley coverage with actual reports was already
only 36% and 25%. At Ricken overall coverage fell from 81% to
74% in 2019. Retain actual reports and flag local sensitivity.
See [the missing-report comparison](../hybrid_wind/terrain_calibration.md#speed-uncertainty-when-station-reports-are-missing).

At 37641aa the 24 projected dates in 2019 reduced speed MSE
against the gridded blend by 0.325 m²/s². Within-day MSE changed
by +0.004. Against the stronger corrected surface blend with
cancellation, mean vector error improved by 0.057 m/s at 19 sites
and 0.002 at 12 standard masts. The four largest estimated gains
were at BUF, COV, PIL and ROE. Retain this group for the full draw.
See [errors by timescale](../hybrid_wind/terrain_calibration.md#error-by-timescale-and-mast-exposure).

At 401498b estimated annual vector error at 12 standard masts
was 1.527 vs 1.529 m/s for the corrected surface blend with
cancellation, paired difference −0.002 ± 0.006 m/s from day
sampling. The point model with cancellation gave 1.505 m/s.
Keep both controls. Neither supplies 3D winds.
See the [mast comparison](../hybrid_wind/terrain_calibration.md#vector-skill-at-standard-masts).

At 6a1bb3c, 22/23 sites retained the same sign of directional
point bias in 2019 and 2023 after capping both series at 8 m/s.
At 6747b14 the directional point-to-cell speed change on eight
days averaged −0.468 m/s at 12 high sites. At 258feab relaxing
the station update on prominent terrain added 13 storm false
alarms for four hits before projection. Retain the current gain.
At 0376086 with fixed 2020 weather, replacing station terrain by
250 m cell terrain raised high-site GP MAE from 1.708 to 1.910.
Restoring only 500 m TPI gave 1.736. Bilinear TPI gave 2.147.
At 11/12 high sites the station TPI was outside the four-cell
range. Check terrain definitions and subgrid relief before a
new national trial. See the [terrain test](../hybrid_wind/terrain_calibration.md#replacing-station-terrain-under-identical-weather).

At b892e60 job 6036595 matched 50 m terrain to station and
cell predictors. At e5f08e5 five prominence ranks approximated
the 25-point GP mean within 0.020 m/s MAE for 2020. At a163942
jobs 6036597–98 used the 25 local targets to sample the projected
wind at the instrument without changing the cell mean. On eight
days speed MAE fell from 1.102 to 1.036 m/s but valley MAE rose.
At 71b161d, jobs 6036599 and 6036601 confirmed lower high-site
and higher valley MAE on all five additional days. On 9–10 January
2019 it missed all 59 strong valley reports and raised valley
false alarms from 2 to 21. Keep the unchanged projected field
for monthly pilots. See the [station results](../hybrid_wind/terrain_calibration.md#sampling-the-wind-inside-a-250-m-cell).

At 5f68801 job 6036339 traced the 9–10 January inputs. At
c31ebb2 the station update removed 76 and 51 background hits.
Projection changed neither hit count. Two weaker updates raised
pre-projection MAE on all four days. Keep the current update.
A separate direct point classifier reduced annual station
frequency MAE by 1.22 and 1.32 percentage points versus the
shifted GP blend in 2019 and 2023. The gain persisted with a
10 km exclusion at af5528f. High-site counts remained about a
third too low. Chasseral and Corvatsch accounted for 69%
and 67% of the net high-site shortfall. At bd72c6c height
features gave no robust improvement at 17 standard masts.
Keep the directional fit. At 66493c0 applying 20 reporting
patterns to fixed 2020 weather gave a median annual speed
range of 0.017 m/s at 48 sites before projection. Ricken's
range was 0.280 m/s. Removing Ebnat-Kappel alone raised its
mean by 0.269 m/s at 3346016. At 19c7735 fixing membership at 19
sites reduced Ricken's range to 0.001 m/s. Jobs 6036341 and
6036343 at 052f5f9 showed that using these 19 sites raised
hourly MAE by about 0.02 m/s in 2019 and 2023. At d958877 a
2020 multiplier reduced annual shifts from the 2005 network
by 76% and 70%. At 626e65f the improvement in observed change
was uncertain without Ricken. At 3a23a4d, 6036360 and 6036364–66
replayed three four-hour windows against the original directional
wind. Across fully supported cells the 2005 network changed speed
by 0.06956 m/s before projection and 0.06839 after in mean absolute
terms. At 82f6c27 all 145 station shifts ≥0.1 m/s kept their
sign. Ricken averaged +0.248 m/s. All windows had above-median
network sensitivity. Retain actual reports. All three networks
missed 13/13 strong valley reports. At 388b68e and 85be27b,
training a spatial multiplier at 489 other sites reduced mean
absolute annual shifts by 65% and 54% under the 2005 pattern
in 2019 and 2023. Changes in observed annual error were
uncertain and strong hits fell. Keep the multiplier out of
production. Trend use remains unqualified.
See hybrid_wind/terrain_calibration.md.

At a04ade0 the dated 19-site SwissMetNet holdout panel contains
2,724,395 corrected speeds over 175,320 hours. Only GRE meets
90% monthly coverage throughout and its installation changed.
At e54a281 all 16,237,849 conditioning reports reproduced. All
19 fixed input IDs changed installations. At faa6d83 switching
verification from 2005 to 2024 coverage under fixed 2019 and
2023 weather raised point MAE by 0.270 and 0.217 m/s while
denser inputs lowered it by 0.029 in both years. Report matched
sites and hours separately from evolving coverage. See the
[historical audit](../hybrid_wind/qualification.md#historical-verification-coverage-and-changes-of-installation).

At 3032bb7 the training-period REA-L wind scale reduced matched
point MAE of means at 23 sites from 0.538 to 0.472 m/s in 2019
and 0.537 to 0.479 in 2023. At 4e88457 the extra strong hits
were concentrated at Chasseral and Pilatus. The other 46 sites
lost 118 and 114 hits. Both scale and preferred-axis predictors
increased valley MAE. Keep the national trial unchanged.
See [the site comparison](../hybrid_wind/terrain_calibration.md#do-typical-rea-l-winds-identify-exposed-sites).

At 4d72946 replacing station terrain with cell terrain raised
2020 MAE of means with wind scale from 0.392 to 0.534 m/s at
31 well-covered sites. The GP terrain change accounted for
0.136 m/s. At 401498b hourly point-to-cell sampling of the
24 projected days reduced estimated 2019 MAE of station means
from 0.682 to 0.519 m/s. On the sampled days vector error fell
from 1.666 to 1.616 m/s but false alarms rose from 93 to 236.
Only 2/80 strong valley reports were detected. Retain this as
an instrument diagnostic.
See [mast sampling](../hybrid_wind/terrain_calibration.md#reading-projected-wind-at-an-instrument).

At 0714140 two Alpine sites accounted for 77–89% of the strong
negative-TPI winds in 2019, 2020 and 2023. At 93be8a6 the expanded
calibration lowered point speed MAE by 0.047 m/s in both transfer
years but missed over 1,400 more strong winds each year. Keep
the additional sites out of the central estimate.

At da34dc6 a [three-hour matching allowance](../hybrid_wind/terrain_calibration.md#are-the-strong-valley-winds-a-few-hours-early-or-late)
raised directional point hits above 8 m/s at 13 valley sites
from 90 to 119 of 2,410 in 2019 and 46 to 55 of 1,907 in 2023.
Even arbitrary timing at fixed site frequencies gives at most
146 and 106 hits. The 2020 HICAR ceiling is 131 of 1,774.
At 2aa809b six-hour wind history added five and two valley hits
in the transfer years with 42 and 31 additional false alarms.
Retain the original candidate and focus on local exposure.

At 16474b2 local and upwind fractions from the 2021 land cover
in job 6037046 increased directional point MAE in both transfer
years. Retain the original fit. At ade2dd9 the [terrain screen](../hybrid_wind/terrain_calibration.md#where-is-training-terrain-poorly-represented)
flagged 15.5% of the Swiss grid relative to the 379 calibration
sites actually drawn. On the 24 national days per year, flagged
station MAE was 2.009 and 2.125 m/s vs 0.954 and 0.913 elsewhere.
Seven of eight flagged sites have high TPI. Mattmark and Flüela
Hospiz were unflagged. At f926b5e including the smaller of the
two raw speeds in the upper limit recovered three additional
strong valley reports in 200. Retain the original provisional
limits. The map is a terrain diagnostic only.

At 3fec7eb opposing terrain slopes reduced false alarms at
Kesch but cut strong valley hits and worsened MAE at standard
10 m masts in both transfer years. At 30fa2f3 MAE of annual
point means at 23 matched sites fell by 0.049 and 0.042 m/s.
Mattmark, Kesch and Flüela Hospiz failed the joint reporting
cut. At 969b9b9 when REA-L gave 6–7 m/s, Mattmark exceeded
8 m/s in 47–51% of reports versus 13% for ten terrain
neighbours pooled in 2020. Retain the original fit.

Across 35 days station reconstructions of the speed limits
covered 90.9% overall and 86.0% at high sites. Of 1,687 strong
winds, 665 exceeded the upper limit. The archive includes
17 days of gridded limits. At aa19cde empirical residual
quantiles increased upper misses in both transfer years.
At c13f2d9 direct upper quantiles increased strong upper
misses at all tested blend weights. Widening alone recovered
122 of 10,473 such misses across the two directional point
transfer years, 118 at COV. Keep the station stage unchanged.
At 9426e48 elevation lowered MAE at five upper valley sites
but added false alarms overall and worsened the Mattmark bias
in both transfer years. Retain the joint workflow with the
original limits for pilots. Strong winds and annual projected
skill remain unresolved. See hybrid_wind/terrain_calibration.md.

At 336a3db HICAR reads 6034534 and 6034535 verified both spin-up
days, skipping the masked cold start. At cd2d15c jobs 6034538–
6034540 added 30 December. At a943af0 the hybrid led HICAR on
speed MAE both days, the full-network point blend beat both.
HICAR led on mean vector error, 1.354 and 1.325 m/s vs 1.725
and 1.604 hybrid. Weather also changed between spin-up days.

The 2023 pilot used 6034563, 6034565 and 6034581. Jobs 6034589
and 6034626 added the full day. At 43e9a55 checks 6034624,
6034675 and 6034676 verified the overlapping predictors, all
three surface fields and 48 station targets. At be98844 the
1 January 2023 replication agreed with annual station controls.
On 1,034 reports hybrid MAE was 1.493 vs 1.611 m/s gridded
blend, 1.516 MLWind and 1.476 full-network point blend. Hybrid
vector error was 1.950 vs 2.245 blend. This is a scratch pilot.

At 297e0a6 a dry run across all 7,305 days reproduced 175,320
hourly counts from 240 monthly station files. Jobs 6034304 and
6034309 reproduced all 24 opening GP maps exactly with the
monthly package. The missing lag was filled once at archive start.
At 297e0a6 jobs 6034339–6034340 and 6034517–6034519 solved
and published 1–2 January 2005 including repeat publication.
At 43e9a55 checks 6034648 and 6034656 matched common predictors
at 77 original stations and all grid columns, and all 14 output
variables of 6033457 and 6033458. Restart check 6034520 at
c077c22 verified 48 hours, one join and 7,303 days remaining in
calendar_pilot_27e992e. The first gap is 3 January at 00 UTC.
Keep the overlapping pilot archives separate. Before extending
beyond pilots, review strong winds and interval reliability.
See the [methods and evidence](../hybrid_wind/qualification.md).

## 2020 Swiss wind campaign

All 8,784 scored hours are archived. The 2020 comparison uses native
200 m HICAR and 250 m MLWind, plus the SEK REA-L baseline. On 19 withheld
SwissMetNet stations, equal-site hourly speed MAE was 1.193, 1.109 and
1.183 m/s respectively. HICAR averaged 0.806 m/s too low. On 29 Swiss
partner sites MAE was 1.487, 1.265 and 1.536 m/s. The production GP was
conditioned on 685 other sites for verification. Do not use the production
grids as independent station estimates.

HICAR's 200 m grid reduced SwissMetNet MAE by 0.031 m/s versus averaging
the same hourly fields to 1 km, but increased partner MAE by 0.023 m/s.
Its pooled SwissMetNet critical success index above 8 m/s was 0.412 versus
0.287 for REA-L. CHA, COV and PIL supplied 82% of exceedances. Excluding
them dropped HICAR to 0.068 versus REA-L 0.219. Treat ridge and valley
performance separately.

[Directional verification](../analysis/wind2020/ridge/README.md) against
[WSL Institute for Snow and Avalanche Research SLF](https://www.slf.ch/)
[IMIS](https://doi.org/10.16904/envidat.406) covered 19 pairs and 17,202
cross-ridge pair-hours. Windward rise and lee drop averaged 2.93 and
2.94 m/s observed, 0.66 and 2.00 HICAR, 2.20 and 1.95 with SLF withheld
from MLWind inference, and 0.33 and 0.58 REA-L. HICAR extends high winds
too far onto these flanks. Only Costa–Preda had both masts in the original
test split. No flank was closer than 523 m. Resolving the first 250 m
requires a denser height-matched transect.

[Gaudergrat lidar](https://doi.org/10.16904/envidat.481) in May 2022
provided 43 complete lower sweeps with a clear sign aloft. Toward NW, the
crest exceeded the mean of the two flanks at ±270 m by 0.23 m/s in the
composite. The opposite sector depended strongly on 2 May. The beam
sampled about 36 m above crest terrain and over 120 m above the outer
flanks. See analysis/wind2020/ridge through `13f71d7`.

The [matched Gaudergrat study](../case_studies/gaudergrat_2022/pilot.md)
tested both clocks on 17 crossings on 2–3 May. Keep 32 km for this local
test, 250 m as the reference and 100 m for near-ground sensitivity. On
2 May the lidar recorded a 0.575 m/s crest-to-lee drop. The four HICAR
grids gave increases of 0.10–0.13 m/s at beam height, despite about
0.33 m/s of shelter at 10 m on the two finest grids. None reproduced
either radial reversal candidate. On 3 May the closest native REA-L
column already had the wrong crest sign in four of five cases. The
experimental 50 m run used a separate projection correction and 8.18
times the 100 m node-hours. Withheld MLWind WFJ speed MAE changed
from 0.90 at 250 m to 0.88 at 100 m and 0.92 m/s at 50 m. Retain the
250 m production reference. A height-matched near-surface transect
would test the simulated shelter independently.

The [snapshot terrain check](../case_studies/gaudergrat_2022/terrain_check.py)
at e85369e places the daytime MLWind maxima in the valley north of
Gaudergrat, including delivered 250 m WmeanH. At 14–15 UTC on 2 May,
terrain over 100 m below the 1 km disk mean occupied 9.9% of the interior
sample and held 37% of the fastest 5% of delivered points versus none
for 250 m HICAR. By 19–20 UTC the delivered maximum was on high ground.
The [41-hour valley replay](../case_studies/gaudergrat_2022/valley.md)
at 200 m identifies the TPI multiplier as the largest common loss.
For 2 May 14–15 UTC the 500-cell mean dropped from 3.93 to 1.96 m/s at
the terrain step. Projection and the 10 m diagnostic left 1.99 m/s.
Vertical extrapolation also weakened the prepared forcing in deep cells.
The stock thermal switch on the separate-memory GPU build reproduced
the control exactly. With explicit transfers the correction increased
cross-valley flow and worsened vector errors at all three measured sites.
Keep thermal off. The [paired TPI experiment](../case_studies/gaudergrat_2022/tpi.md)
at e0ad6194 retained Sx. Removing only the speed multiplier raised the
daytime valley mean from 1.28 to 2.50 m/s. DAV speed MAE fell from 1.78 to
0.84 m/s, but MMSAS rose from 0.87 to 1.10 and GRDAP from 0.38 to 0.71.
The mean signed crest-minus-lee drop changed by at most 0.005 m/s in
either direction. Both runs missed the observed SE lee slowdown and had
the wrong crest sign for all five NW crossings. Test weaker damping and
below-ground extrapolation separately. Diagnose SE lee flow separately
from the NW direction error. Retain production settings for now.

Both [experiment 780 controls](../case_studies/gaudergrat_2022/rea780/README.md)
for Gaudergrat on 2–3 May 2022 completed on Balfrin. With regenerated
boundaries and sea fields, the two 24 h ICON replays matched all 152
checked FDB fields, including event winds and accumulated precipitation.
The next first guesses matched every byte except the GRIB creation times.
Each parent day took about 26 min on 12 GPUs and produced about 292 GiB.

The [509 m one-way pilot](../case_studies/gaudergrat_2022/rea780/nest500.md)
completed 00–02 UTC on 2 May with D02 starting at 00:30 on 12 GPU workers.
Keep one cell block per domain per worker, mode-6 sea forcing, parent-only
radar and matching child lightning and reflectivity maxima.
All 14,049 D01 GRIB messages matched the verified replay outside creation
timestamps. The 3,600 wind extrema and 39,108 radar log lines matched production.
The [255 m pilot](../case_studies/gaudergrat_2022/rea780/nest255.md)
activated D03 at 01:00 and completed at 02:00 on 24 workers after the
12-worker layout exhausted GPU memory. The matched 24-worker control retained
identical D01 GRIBs outside creation times and 665,555,220 identical D02
values after adding D03. The model ridge is above both flanks
on the central transect but its peak is still 44 m low.

[Both windows through 127 m](../case_studies/gaudergrat_2022/rea780/lidar.md)
passed field checks. D04 reduced the ridge peak error to 3.3 m, but
required a weaker nudging coefficient (0.02 on all grids). One restart per
day preserved parent radar after aligning its input to the checkpoint.
Restarting changed the trajectory, left zero parent T_2M on four external
boundary rows and changed precipitation metadata. Use only the interior
wind diagnostics. Compare matched R255 and R127 for refinement.

On 2 May, R127 improved the mean signed crest-to-lee difference from 0.237
to 0.504 m/s (observed 0.575), while lower beam MAE rose from 1.008 to
1.115 m/s. On 3 May R127 matched the mean difference to 0.003 m/s but
missed four of five crest directions and all upper references. No tested
nest reproduced either lidar reversal candidate. Changing the setup at
255 m affected 3 May more than matched refinement. Diagnose the incoming
flow and timing before refining again. The viewer pairs all four ICON
grids with HICAR and MLWind at 1 km, 500, 250 and 100 m, with 50 m detail.

The [18-hour field comparison](../case_studies/gaudergrat_2022/fields.md)
separates timing from placement. ICON 127 and HICAR 100 correlate at 0.95
in domain-mean time series but only 0.22 in hourly maps. Removing the TPI
speed multiplier raises map correlation to 0.44 and northern valley speed
from 1.10 to 2.14 m/s, with a median direction change of 0.71 degrees on
common windier cells. Davos improves at all four spacings while MMSAS and
GRDAP worsen. The 100 and 250 m pairs still miss both lidar reversals.
Keep the paired switch for diagnosis. Try 25% of the original reduction
at 250 m and test forcing extrapolation separately before changing defaults.

Fourteen Swiss cells above 3,709 m account for 217 cell-hours above 60 m/s.
The maximum at 46.09474 N, 7.86293 E on 11 February 02 UTC reached
96.87 m/s hourly and 102.12 m/s for ten minutes. The 3 by 3 median was
42.56 m/s. The 10 and 250 m vectors differed by 154 degrees while REA-L
10 m speed was 64.84 m/s. Flag maxima pending an isolated sheltering and
projection sensitivity test. The annual run used Sx, alpha 1 and HICAR
`0294a983`. See `analysis/wind2020` through `f967cc7` and durable
`swiss_200m/sek_comparison_2020_v1` for the products.

The first annual wind campaign started on Linard on 28 November 2026.
It covers 2020 with 12 independently initialized calendar months, each with
48 hours of spin-up and 12-hour restart segments. The controller admits two
11-node chains on `normal` and uses RRTMGP block size 160. Individual
segments and the final 8,784 scored hours have separate coverage checks.
The first run used `swiss_200m_wind_2020_monthly_v1` in scratch and durable
storage. Controller `450470` started once all 12 monthly land domains were
published.

February's second spin-up segment was rejected three times by the original
0.0005 m/s wind consistency limit even though the model ran to completion.
The rejected gap was about 0.00051 m/s. CPU job `451166` accepted the existing
output and restart from GPU job `450872`, with 12 hourly records, 13 forcing
records, and zero warnings. The revised checks record wind consistency gaps
above 0.02 m/s as warnings and hold only the affected month for gaps above
0.25 m/s or failed segment integrity checks. Controller `451168` resumed the
campaign.

The first campaign added one opportunistic 11-node `preemptible` slot and
extended forcing preparation to the first three unfinished months. The two
`normal` slots are reserved for the first two unfinished months without
validation blockers.
Confirmed Slurm preemptions preserve the last accepted checkpoint and do not
consume model failure retries. The overflow slot waits 30 minutes before
retrying a preempted segment. The campaign was stopped with 12 validated
segments. Linard cleanup job `451273` verified removal of the campaign's
scratch files and durable archives at the user's request.

The replacement uses `swiss_200m_wind_2020_monthly_v2` in the same scratch
and durable parent directories. It keeps the 12 monthly chains, the two
11-node `normal` slots, and the 11-node `preemptible` overflow slot. A model
can start from eight contiguous published forcing records. The full 13-record
window must pass validation before its 12-hour segment is accepted. A wait
timeout makes that segment require the whole window on retry.

Controller `451293` started after all 12 monthly land domains and the
January streaming and restart comparisons passed. On 11 `normal` nodes
HICAR waited six seconds for the delayed final forcing marker. The streamed
and restarted checkpoints each matched the uninterrupted control bit for bit
across all 198 compared physical-core variables. The streamed hourly output
matched all 16 compared variables. See
`case_studies/swiss_200m/validation/swiss_200m_linard_streaming_20261128.json`.

The first January, February, and March integrations each launched with eight
forcing records, and the remaining five published during each run. January's
first 12-hour segment finished in 36 minutes 58 seconds, including two
forcing waits of 67 and 401 seconds. It validated with zero warnings and
published a checksum-verified wind archive to durable storage.
The following January segment resumed from that checkpoint and validated all
12 new hourly output records with zero warnings. The first March segment
validated on 11 `preemptible` nodes in 73 minutes 25 seconds, also with zero
warnings.

The `pp-long` group CPU limit admitted four simultaneous exclusive producers
during warmup. Each exclusive node counts as 256 CPUs. A same-record layout
test with eight shared CPUs and a 320 GiB memory request was colocated with a
job requesting 400 GiB, so the test was cancelled. Retain exclusive nodes
for the national forcing producers.

Over the first 150 minutes after the campaign's first GPU start, its jobs
used 59.33 node-hours, or 54% of the shared 44-node pool and 72% of the
configured three slots. All three slots ran together for 55 minutes. The
producers completed 32 records in the latest measured hour, with a median of
453 seconds across 99 jobs. Early segment timings imply that two normal
chains and one overflow chain together can consume about 45 forcing records
per hour. The producer limit constrains sustained GPU occupancy.

The campaign moved hourly forcing preparation to Linard's `postproc` queue
and now allows six exclusive producers. A repeat of a published March record
passed full validation and matched all 18 stored variables exactly. The
controller handoff from `451293` to `451628` preserved the two running
normal jobs and the HICAR executable. Controller `451628` resumed the March
overflow chain. The first two production `postproc` jobs published valid
records in 7 minutes 37 seconds and 7 minutes 31 seconds, and the queue
subsequently ran all six producer slots.
The first scheduled cleanup in controller `451628` exited because it still
referenced the staged configuration path. Commit `3c1a76e` makes cleanup
use the published configuration and runs maintenance at controller startup.
Replacement `451665` completed that cleanup, resumed six producers, and
started January's first scored segment.

A 97-minute sample after that recovery measured 53% allocation of the shared
GPU pool and 71% of the configured slots. The latest hour delivered 42
forcing records. Five producer slots went idle for 4 minutes 41 seconds
while the controller was in maintenance. The controller now replenishes
forcing and submits ready model jobs between restart attestation and the
station sampling and scratch cleanup pass. A completed February segment
appeared between attestation and cleanup planning during the handoff. Its
validation passed. The controller now defers cleanup when the safety checks
refuse a plan and continues scheduling. Replacement `451811` backfilled the
February receipt.

A national forcing trial increased column workers from eight to twelve on
one exclusive CPU node. For the same March record, publication took 380 s
versus 443 s, and column reconstruction took 170 s versus 233 s. The trial
passed full forcing validation and matched all 18 stored variables exactly.
Peak Slurm RSS was 304,676,020 KiB. The annual configuration uses twelve
workers within the existing cap of six exclusive producer jobs.

A paired Linard trial on the same March forcing hour compared Python and
Numba pressure integration with 12 workers on one exclusive CPU node. The
Numba loop reduced column reconstruction from 286.73 to 222.43 s (22.4%)
and time to publication from 479 to 409 s (14.6%). Peak Slurm RSS was
292.09 and 292.11 GiB, respectively. Both arms passed full forcing
validation and matched all 18 stored variables bitwise, including against
the earlier 12-worker trial. The campaign continues using Python pressure
integration. See `hicarprep_numba_pressure_linard_20261128.json` in the
Swiss validation directory.

A second same-node Linard trial used Numba pressure integration in all three
arms. Reusing fixed terms in the pressure–moisture iteration cut column
reconstruction from 226.59 to 204.79 s and publication from 414 to 396 s
at effectively the same peak RSS. Omitting potential temperature and
density kept the serialized fields bitwise identical and saved 7.14 GiB
of peak RSS. Its transform was 9.8 s faster, and its publication took
420 s in this single run. The two options were measured independently.
See `hicarprep_column_optimizations_linard_20261128.json`.

Batching the pressure–moisture iteration in 512-column tiles with NumPy's
exponential cut column reconstruction from 203.95 to 156.72 s (23.2%) and
publication from 399 to 349 s (12.5%) on the same March forcing record. The
same-node 12-worker control reused pressure terms in the per-column Numba
solver. Both runs peaked at 292.08 GiB and matched all 18 stored variables
bitwise. See `hicarprep_batched_pressure_linard_20261128.json`. Annual
controller `452204` now uses the batched backend, pressure-term reuse, and
omission of potential temperature and density for new forcing jobs. The
handoff preserved all running model and forcing jobs. The first six new
producers published in 300–304 s each, and the first three March records
passed full forcing validation independently of the model runs.

The annual run now assigns April–July to Balfrin and the other eight months
to Linard. Separate controllers and scratch roots share the durable archive.
Balfrin's default NCCL transport failed during initialization, so its
controller uses the qualified socket transport on `hsn0`. The Balfrin
two-hour replay matched all 198 restart variables and 16 hourly output
variables bitwise against the Linard reference, with zero validation warnings.
The first optimized forcing record for each Balfrin month passed full
validation after publication.

On Linard, three runs with two adjoint wind-projection passes hit the same
conservation limit at 06:00 UTC on 8 September 2020. Restarting from the
validated 00:00 UTC checkpoint with a third pass reduced the residual from
`2.1278e-5` to `1.3787e-5` against the `2.0000e-5` limit. Job `461757`
validated all 12 hourly outputs and the 12:00 UTC checkpoint without warnings.
The campaign uses three passes for the rest of September.

The national wind archive retains the full hourly wind profile for Switzerland
plus 5 km (1.224 million cells), packs winds in 0.01 m/s steps, and keeps the
six surface diagnostics at six-hour cadence. On the warm winter segment,
the 3.00 GB original became 843 MB with value-exact masking, thinning and
deflate, and 322 MB with wind packing. Maximum decoded vector direction
error was 0.161° at reference speeds of at least 2.5 m/s. Linard jobs
`449993`, `450020` and `450021` verified conversion, controller publication,
checksum-gated removal of the proof copy, and reader fallback. The original
pilot is retained. See
`case_studies/swiss_200m/validation/swiss_200m_linard_wind_archive_20261127.json`.

The controller archives full-state checkpoints at 00 UTC on the first of
each calendar month with lossless shuffle and deflate level 1. Linard job
`450045` reduced a 35.55 GB Swiss checkpoint to 11.53 GB and verified all
199 variables bit for bit. Jobs `450046` and `450047` resumed one hour
from both copies on the same 16-node allocation and confirmed bitwise
equality of the hourly output and terminal restart. At this sample size,
240 monthly checkpoints would occupy 2.8 TB. Cleanup keeps a month-boundary
scratch restart until the matching durable archive is verified.
See `case_studies/swiss_200m/validation/swiss_200m_linard_monthly_restart_20261127.json`.

## Four-event campaign result

The locked 147-station, four-season comparison produced:

| Result | DJF | MAM | JJA | SON |
| --- | ---: | ---: | ---: | ---: |
| Sx-off speed RMSE (m s-1) | 1.914 | 1.469 | 1.550 | 3.257 |
| Sx-off vector RMSE (m s-1) | 2.556 | 2.257 | 2.289 | 5.059 |
| Sx-off minus Sx-on speed | -0.214 | -0.330 | -0.286 | +0.093 |
| Sx-off minus Sx-on vector | -0.069 | -0.102 | -0.052 | +0.454 |

Sx-on was mixed: autumn vector RMSE improved, but speed RMSE degraded in the
other three events. Sx-off was materially neutral against REA-L in all eight
event/metric tests: it repaired common/weak-regime over-damping but over-
amplified the strong autumn regime. The matched interpolation-only control
reproduced native-REA-L station RMSE to `1.8e-15 m s-1`; HICAR was neutral to
it in DJF/MAM/JJA and better only in SON. The effect is event-dependent.

All 16 campaign segments passed. The 69-file evidence is published at
`/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/`
`evaluation_regular_relaxation_rrtmg_water_alpha1_sxoff_v1`; its `SHA256SUMS`
digest is `17220dad092120caef5ed3c6a15de02037433a880a250a912acc5edec6e8f247`.

The completed Sx-on eight-day cases now also have a graphics-first
multi-variable station assessment. REA-L-CH1 global shortwave is reconstructed
from the archived running means of `ASWDIR_S` and `ASWDIFD_S`: for ending hour
`h`, each component is `h*A(h) - (h-1)*A(h-1)`, and direct plus diffuse gives
global downward surface shortwave. This closes the former observation-only
radiation gap and keeps exact common HICAR/REA-L/SwissMetNet triplets.

Across the common 133-station shortwave network, HICAR equal-station RMSE is
64.4/158.3/174.1/105.2 W m-2 in DJF/MAM/JJA/SON versus
44.4/99.7/109.8/72.0 W m-2 for REA-L-CH1. Median station correlation is also
lower for HICAR in every event (0.81--0.92 versus 0.91--0.96). This is a clear
radiation degradation despite useful timing and is now part of added-value
ranking. The full report still classifies the setup as a mixed research
baseline: pressure improves, wind-vector skill is nondegrading with an autumn
gain, while temperature, precipitation, shortwave, scalar speed, and direction
generally do not improve. The interpolation-only control remains the decisive
next attribution step.

## Reference and engineering state

The scientific specification and literature boundary are in
`case_studies/swiss_200m/REFERENCE_SETUP.md`. In brief: 2061 x 1431 cells at
200 m; 80 SLEVE levels to 15 km; native hourly REA-L through `hicarprep`;
regular full-domain relaxation; fixed alpha 1 and Sx/TPI off; Morrison, YSU,
Noah-MP/revised-MM5, prescribed water temperature, and 600 s radiation.
Evaluation covered horizontal surface wind; terrain-following W, cloud,
precipitation, lake thermodynamics, and slow land state remain limitations.

The single-case walkthrough ran end to end on Linard on 25–26 November 2026.
It built the 701 × 701 Alpine bridge domain from native REA-L terrain and
public land data, prepared land state and three hourly REA-L records, and
ran HICAR `158d50c6` with synchronous OpenACC and RRTMGP on two GPU nodes.
Job `443747` took 5:39 and validated all 13 output times and the 02:00 UTC
restart for 10 February 2020. The report is at
`$SCRATCH/icon_hicar/alpine-bridge-walkthrough-20261125.XI8nvB/run-3/segment.json`.

The November backport candidate fixes the Morrison effective radius conversion
and makes the CFL map-factor bound global across ranks. A one-hour daylight
Gaudergrat check on Linard completed the control and all five sensitivity runs.
Batched advection and lossless native deflate reproduced the control output
fields. Deflate level 1 saved 24.7% in this case. The experimental RRTMGP floor
adjusted no layers or centres, so the test establishes compatibility for these
columns. The Morrison CPU/GPU and batched advection GPU regressions passed.
See `case_studies/swiss_200m/validation/schnaps_backports_linard_20261125.json`.

The committed HICAR `main` at `22168bc5` passed a fresh GPU release build,
native unit and CLI checks, and the six Gaudergrat cases on Linard `normal`.
Batching, deflate and the pressure-floor case reproduced the decoded control
fields. Deflate saved 24.7%, and the floor made no adjustments. The first
annual campaign used `195b96bb`. See
`case_studies/swiss_200m/validation/hicar_main_linard_20261128.json`.

A wind-climatology output candidate now integrates exact adaptive timesteps
into hourly vector means, scalar means, and maxima of six ten-minute scalar
means at 50, 75, 100, 125, 150, 200, and 250 m AGL, plus the corresponding
10-m fields for SwissMetNet verification. The production profile adds only six
hourly surface health/context fields; static geometry is not repeated. It is
38 float32 plane-equivalents per hour, about 78.6 TB raw for 20 years on the
2.95-million-cell domain versus about 583 TB for the former 47-plane,
ten-minute evaluation profile. The ten-minute maximum is a sustained-wind
diagnostic, not a model gust. Cold starts are encoded with a real NetCDF fill
value and campaign segments are restricted to whole-hour boundaries so hourly
accumulators are empty at checkpoints.

The final one-node GPU/NCCL gate (build job `5117193`, integration job
`5117508`) completed a continuous two-hour Gaudergrat run and an independent
restart from hour one. All eight terminal wind fields were bitwise equal,
cold-start masks and terminal finite coverage were complete, and scalar/vector
plus ten-minute-maximum invariants passed with a 5e-4 m/s float32 tolerance.
Verified shuffle+deflate-1 compaction reduced the 10.93 MB smoke file to
3.80 MB (2.88:1), but its one-third fill-record content makes the ratio
unsuitable for capacity planning. Exact evidence is in
`case_studies/swiss_200m/validation/wind_climatology_output_v1.json`. The
Linard warm-segment measurement above provides the first campaign-scale
winter sample for compression and throughput.

Before the Linard qualification, HICAR production was pinned at `158d50c6`.
That fast-forward retained the
hourly-wind output from `5503dacd` and restores the qualified `0b9b0cb6` theta
reduction; its source tree is exactly the output-only `9469ba42` backport on
`0b9b0cb6`. The rejected `0545a55d` fused theta-reduction optimization remains
in history but is absent from the production tree because fresh exact national
reruns exposed nondeterministic invalid state as described below. The selected
national campaign configuration now requests the `wind_climatology` profile at
3600 s and retains synchronous GPU execution. Campaign initialization binds the
executable provenance to the pinned HICAR submodule, so no old `0b9b0cb6`
executable can launch from this coordinator revision.

The campaign validator now
checks every hourly record and distinguishes ten-minute sustained maxima
from instantaneous wind ceilings. Hourly station evaluation uses the matching
reader. The model candidate uses double-precision interval accounting and
samples the configured surface-layer diagnosis at 10 m. New forcing evaluates
the reconstructed state at static HFL and uses a separate publication path.
A 40 x 40 Gaudergrat CPU run starting 2017-02-14 00:00 UTC passed the
cold-start mask and first-hour coverage checks for all eight wind fields.
Its ten-minute sustained maxima were 15.52 m/s at 10 m and 17.82 m/s at
50 m. The local check used a temporary serial-NetCDF harness. The Linard
pilot above exercised the wind fixes on a synchronous full-domain GPU cold
start and restart handoff for the first annual campaign. Longer regime
coverage remains open.

The 8-day national campaign also exposed a remaining asynchronous execution
hazard in `0b9b0cb6`: winter attempts `5118606` and `5118666` first developed
non-finite surface/thermodynamic state at 00:40 and 01:20 respectively, despite
identical inputs and bounded winds. With `NVCOMPILER_ACC_SYNCHRONOUS=1` and
deferred uploads disabled, the otherwise identical two-hour job `5118697` and
12-hour job `5118701` completed in 7:54 and 29:42. The production-length gate
validated 73 exact ten-minute records, 13 forcing frames, a 12:00 restart, and
10/50 m maxima of 28.53/26.72 m/s. The selected long-run execution is therefore
synchronous; asynchronous GPU execution is not production-qualified for this
national winter state. This is an execution-reliability workaround, not a
scientific configuration change, and its throughput cost must remain visible.

The same longer campaign showed that the earlier 30 m s-1 wind ceiling was an
event gate rather than a universal physical bound. Spring segment 6 reached
38.46 m s-1 at 10 m and 34.56 m s-1 at 50 m in a sparse Monte Rosa footprint,
while its exact 12 UTC prepared ICON forcing already reached 32.78 and 35.32
m s-1 at the corresponding cells. Across 72 output times, only 118 ten-metre
cell-times exceeded 30 m s-1 and the domain p99.99 was 21.43 m s-1. This is not
the rejected 139 m s-1 dynamic-alpha pathology. The eight-day campaign uses a
60 m s-1 gross-failure ceiling, records the actual maxima per segment, and
keeps the 30 m s-1 failure plus forcing comparison as the explicit validator-
only amendment evidence; executable, namelist, inputs, and model state are
unchanged.

Coordinator `52d0fb2` reduces segmented-campaign retention without weakening
restart continuity. Each completed join can be replaced by an atomic compact
receipt binding both immutable `segment.json` digests, the exact checkpoint
time and attempt identities, the predecessor restart size/SHA-256, the
successor link target, and the campaign/attestor commits. Evaluation accepts
that receipt after the intermediate payload and staging link are removed, but
still requires the final seasonal checkpoint and fails closed on missing or
altered evidence. The companion cleanup tool keeps forcing manifests and the
latest checkpoint per unfinished season, selects forcing only behind the first
incomplete segment, authenticates a saved dry-run plan, rechecks live Slurm
references and file identities, and unpublishes markers/links before payloads.
For the four 8-day events this changes projected peak retention from about
8 TiB to roughly 2.5--3 TiB while preserving model output through evaluation.
It deliberately does not retain forcing/restart payloads merely because an
evaluator once required them.

Static/forcing validation preserves exact
HHL/HFL geometry, chronology, finite/range contracts, and runtime-domain
identity. Deterministic eight-worker preparation reduced a representative
national record from about 80 to 16 minutes. Exact 32,768-target RBF chunks
reduced a worst-case temporary from 18.88 GB to 210 MB; this is a latency/
allocation fix, not a general throughput multiplier.

A fresh 2061 x 1431 x 80 input profile at coordinator `551d8ed` separated the
recurring record path from decoding. With eight column workers, target
transformation plus regular and sparse writes took 797 s and peaked at
241,376,432 KiB aggregate RSS. Column reconstruction was 361 s, horizontal
remapping 266 s, regular NetCDF writing 107 s, and sparse-LBC writing only
19 s. Sixteen workers produced byte-identical regular and sparse files and cut
generation to 654 s (-18%), but aggregate RSS rose to 424,659,768 KiB (+76%)
and process CPU rose 5%; retain eight workers as the efficient default. For
regular-relaxation campaigns, sparse LBC now defaults off.

The follow-up real-domain optimization retained eight forked column workers,
removed repeated profile sorting/validation and log-pressure work, and added a
serial Numba RBF kernel that accumulates fixed donor stencils without donor or
weighted-product gathers. Horizontal remapping fell from 266.0 to 52.1 s
(-80.4%), column reconstruction from 361.1 to 290.3 s (-19.6%), transform from
647.5 to 432.8 s (-33.2%), and full profiled generation from 797.1 to 589.4 s
(-26.1%) at essentially unchanged Slurm peak RSS. A compiled whole-column
prototype was rejected: at national scale its per-column allocation and memory
traffic regressed to 415.1 s at eight threads and did not scale efficiently.
Process-local file-identity checksum caching removes about 10.5 s of duplicate
hashing; omitting unselected sparse LBC saves another 19.2 s and 796 MB.

The accelerated forcing passed production validation. Only 68 serialized
float32 values differed from the NumPy baseline; maxima were 0.00390625 Pa,
9.54e-7 m/s, and 4.66e-10 moisture. A 12-node/48-GPU two-hour HICAR pilot
completed all 13 outputs and the exact terminal restart with bounded winds.
The final trajectory is not bitwise equal to the baseline. Across all 13
outputs, normalized RMS differences were `3.6e-5` for 2-m temperature,
`5.2e-5`/`9.2e-5` for 10-m wind, and `5.5e-4` for 2-m humidity; threshold-
sensitive PBL height and sensible-heat flux reached 1.5% and 1.2%. The backend
is therefore a qualified scientific-equivalence path rather than a
reproducibility path; retain `numpy` when exact historical trajectory identity
is required. Evidence is in `hicarprep_swiss_input_performance_v1.json` and
`hicarprep_swiss_input_optimization_v1.json` in the Swiss validation directory.

The recurring NetCDF path was then qualified separately. Lossless deflate
level 1 cut regular-record writing from 107.9 to 66.3 s (-38.5%) while keeping
every decoded variable bitwise identical; the file grew from 4.49 to 5.04 GB
(+12.1%). Sparse frames now store the precision actually consumed by HICAR
(float32), use level-1 deflate, gather in 4,096-point chunks, compute edge
support without duplicate domain meshgrids, and overlap the required regular-
record checksum with compression. Sparse writing fell from 19.23 to 3.95 s
(-79.5%) and size from 796 to 330 MB (-58.5%). Every sparse value is exactly
the old float64 product cast to float32, so values delivered to HICAR are
unchanged. The measured write-phase saving is 56.9 s per hourly record, or a
conservative 9.6% additional end-to-end improvement at fixed transformation
cost; the observed full profile was 457.2 s (-22.4%), with node variation in
the transform. Evidence is in `hicarprep_swiss_boundary_optimization_v1.json`.
Separating cycle-invariant geometry from standalone hourly regular records now
requires a reader/schema change and is not a low-risk storage optimization.

The next Swiss-scale input pass qualifies the remaining recurring kernels and
publication path.  A short-lived column geometry plan with one bulk validation,
an exact zero-QI path tied to decoder provenance, and copy-free water conversion
were exact relative to the accepted transform.  In a full-domain prototype that
also fused terrain-W-to-HFL interpolation, the median profiled hourly record
fell from 457.2 to 393.4 s (-14.0%): columns fell 19.7%, W processing 64.8%,
water conversion 40.5%, and Slurm peak RSS about 10%.  Two independent runs and
a serial-RBF control produced the same prototype hashes.  The fused kernel's
only numerical change was 43 W values by at most one float32 ULP (1.49e-8 m/s;
normalized RMS 3.29e-12), but the required two-hour GPU HICAR pilot amplified
it into non-finite surface diagnostics.  Fused W is therefore rejected for
production; the exact reference W path remains selected.  Joined fixed-order
RBF threads remain useful for smaller arrays (up to 3.2x in isolated tests)
but were neutral at national scale, so national production defaults to one
RBF thread.  Retaining one Python remap object per 2.95 million columns and
persisting a second SST RBF operator were rejected as memory/I/O regressions.

The native adapter now defaults to lossless deflate level 1: decoded arrays
are bitwise identical to levels 0 and 4, decoding took 40 s instead of 63 s at
level 4, and the 1.40 GB file remains 79% smaller than the 6.67 GB uncompressed
record.  Publication reuses the campaign's trusted static digest and validates
a checksum-bound receipt plus metadata after atomic rename; the full science-
array validator remains the qualification/default diagnostic.  The receipt
check took 12.45 s versus 53.5--53.9 s for the paired full checks.  The selected
reference-W sequence took a median 471 s from decode through ready publication,
at least 25% below the previous 628 s known stages even though the earlier total
excluded SST preparation.  The rejected fused-W prototype took 431 s.
The selected path passed the 12-node/48-GPU two-hour HICAR gate with all 13
outputs, a valid terminal restart, finite diagnostics, and 10/50 m maximum
winds of 16.76/17.56 m/s.  The trajectory is not bitwise identical to the
accepted pilot but stays inside the previously qualified equivalence envelope:
normalized RMS is 3.50e-5 for 2-m temperature, 5.42e-5/8.28e-5 for 10-m wind,
5.36e-4 for 2-m humidity, 1.42% for threshold-sensitive PBL height, and 1.21%
for sensible-heat flux.  Evidence is in
`hicarprep_swiss_bc_acceleration_v1.json`.

The completed campaign used host RRTMG inside an otherwise GPU model. Median
radiation cost was 4301/5452 model seconds (75.7%): the wrapper transferred the
whole domain and ran serial `ncol=1` SW/LW columns on one CPU core per compute
rank. GPU RTE-RRTMGP v1.9.3 is qualified for new experiments when both
`KERNEL_MODE=accel` and `RTE_KERNEL_MODE=accel` are set. HICAR resets Noah-MP's
hidden energy workspace and uses RRTMGP's sequential tropopause `minmaxloc`
helper for NVHPC OpenACC, removing the former topology-sensitive differences.

The one-node restart gate, two independent 12-node/48-GPU Swiss replicas, and
the full continuous/restarted case were bitwise identical at all 13 outputs
and across all 199 compared join/endpoint variables. Executable SHA-256 is
`1f2eb75129c03cda74e0df9435fd9145b3c1a390ad988b7a6a961eebacebdd5e`.
Full-domain two-hour radiation was 4.875--4.881 s and total model time
210.080--211.828 s. Replacing the old radiation share estimates 4.06x model
and 3.56x wall speedup; this is not a measured 12-hour result and does not
alter the completed RRTMG trajectory.

After that radiation acceleration, a fresh whole-model GPU profile at the same
production commit used the bundled 164 x 142 x 40 Gaudergrat case on one
Balfrin node with four compute ranks and one I/O rank. A three-hour release
baseline spent 23.231 s in physics, led by 12.001 s advection and 4.082 s LSM;
radiation was only 0.552 s. Nsight rank-0 tracing recorded 454,004 kernel
launches and 357,159 stream synchronizations per simulated hour; launch and
synchronization API time dominated and no kernel exceeded 8.2% of GPU kernel
time. A factorized, repeated three-hour A/B showed that NVHPC deferred uploads
with a one-byte threshold—not CUDA Graph capture—provided the improvement.
Across two independent pairs, mean physics time fell from 23.265 to 22.462 s
(-3.5%), total model time from 40.045 to 39.112 s (-2.3%), and flux correction
from 2.539 to 1.854 s (-27.0%). Graph capture alone improved total time by only
0.3% in its pair and made the deferred-upload case 0.5% slower. CDO found no
data differences in either pair's output or terminal restart. Only deferred
uploads are retained as an opt-in, default-off setting pending a representative
crop A/B; this small case is not a national-domain speedup claim.

The next profile-directed intervention fused the theta extrema calculation's
host-driven vertical loop into one OpenACC kernel with an outer `gang` loop and
inner `vector` reductions. This is a five-line scheduling-only source change;
the min/max algorithm and subsequent MPI reductions are unchanged. Across two
fresh three-hour control/candidate pairs, mean total time fell from 39.755 to
36.871 s (-7.3%), physics from 23.179 to 19.932 s (-14.0%), and advection from
11.989 to 8.717 s (-27.3%). Adding the already qualified deferred-upload
setting reduced those means to 36.225, 19.255, and 8.072 s, respectively: a
cumulative -8.9%, -16.9%, and -32.7% versus control. All four candidate output
and terminal-restart comparisons had no CDO data differences. A follow-up
one-hour Nsight trace reduced rank-0 kernel launches from 454,004 to 394,912,
stream synchronizations from 357,159 to 270,391, and asynchronous device-to-host
copies from 66,657 to 8,313; the profiled theta construct fell from 29,916 calls
to 748. The full four-rank GPU unit executable is not an acceptance gate here:
both the unchanged and candidate builds hit the same existing OpenACC
present-table failure in the advection sequence, while the production-topology
whole-model controls and candidates completed.

Initial real-scale qualification used the 2061 x 1431 x 80 terrain-radiation
Swiss domain, NVHPC 24.5 release executable
`a07aa804aba9bd764e0a82c9efa9b332b5167337cd0fbd429cb27834b30a6026`,
RRTMGP, deferred uploads, 12 nodes, 48 compute GPUs, 12 I/O ranks, and a
two-hour 2020-10-01 case. Cold A/A jobs `5114306` and `5114309` completed in
6:01 and 6:05. All 30 stored output variables were encoded-bit identical at
all 13 ten-minute times, and all 199 terminal-restart variables, including
coordinates, were bitwise identical over the physical model core. Whole-file
SHA-256 values differ only because the creation timestamp and replica-specific
output/restart paths are global attributes; all other metadata and layout
properties are identical. Strict segmented jobs `5114334` and `5114379`
completed in 4:31 and 4:56. Their complete 13-time trajectory and final 199-
variable restart state were bitwise identical to the continuous run. However,
fresh exact reruns on 2026-08-17 with the same executable, static, forcing list,
rendered namelist and 12-node topology failed validation after successful model
integration: most interior thermodynamic and surface diagnostics were non-finite.
The same failure occurred for both Sx-off and Sx-on configurations, while an
otherwise identical fresh run with the parent production executable at
`0b9b0cb6` completed all 13 records, passed finite-core validation, produced a
valid terminal restart, and bounded 10/50 m winds at 16.76/17.56 m/s (job
`5118144`). The five-line fused nested OpenACC reduction is therefore not
production-qualified despite its earlier repeated passes; its behavior is
consistent with a scheduling-dependent GPU reduction defect. Retain the
performance measurements only as rejected optimization evidence and use
`0b9b0cb6` for campaigns. Exact earlier-pass evidence is in
`case_studies/swiss_200m/validation/gpu_theta_reduction_12node_qualification_v1.json`.

A production-node scaling study on the same two-hour Swiss case retained one
RRTMGP batch per compute rank. Two instrumented 12-node replicas completed in
6:01 and 5:57 with mean model time 260.85 s; peak sampled A100 memory was
90,640/98,304 MiB, leaving 7,664 MiB. All 13 output states and the terminal
restart were bitwise exact between replicas, and the continuous/restarted
endpoint was exact across 30 output and 198 physical restart variables. Eleven
nodes was slower (306.54 s model time), left only 990 MiB on one sampled GPU,
and failed scientific validation with non-finite core fields. Eight nodes
failed an RRTMGP 6.70 GB allocation with CUDA out-of-memory; the still-larger
six-node one-batch tile was therefore not submitted. Retain 12 nodes and one
active `normal` model as the safe production setting. The 46-node installed
count does not imply 46 campaign-available nodes: 21 nodes were in named
reservations during the concurrency trial, and a second 12-node segment could
not co-schedule. Extra segments should use `lowprio`/`preemptible`
opportunistically or a coordinated share exception. Exact evidence is in
`case_studies/swiss_200m/validation/hicar_gpu_node_scaling_20260816_v1.json`.

## Retained state

The versioned manifests retain the exact prior GPU/NCCL build and validation
evidence. On 2026-08-30 neither `/scratch/mch/olifu` nor
`/store_new/mch/msopr` was visible on the Balfrin login node, so the transient
builds, qualification inputs, and durable publication could not be re-audited
or reused for a fresh topology-matched gate. Durable storage had retained only
the final campaign evidence and `swiss_200m/hicar_surface_verification_v1`,
whose digest is
`a26f6a524deb7f41f67302d4bf56103102a453a0d2ef51f276cfa2b0524ff644`.
Legacy recovery/qualification data are not recoverable. Git retains coordinator
`main` and HICAR `main` plus `feature/icon_downscaling`.
The versioned wind-output evidence manifest contains the exact historical
commit, executable checksum, job IDs, and report paths; the scratch paths are
not currently visible.
