# Gaudergrat wind comparison, 2–3 May 2022

**The 127 m nest gets the average crest-to-lee difference closer to the lidar on both days. It still misses both reversal candidates.** On 2 May the full radial profiles get worse with refinement. On 3 May the mean difference is almost exact even though the simulated wind is usually pointing the wrong way. The available evidence favours diagnosing the incident flow before increasing resolution again.

The original three-domain runs (I) used maximum lateral nudging of 0.075. The four-domain runs (R) needed 0.02 on every grid for stability, and used one restart per day. **Compare R255 with R127 to assess refinement.** I255 versus R255 measures sensitivity to the combined configuration changes. The maps also show the 1,018 m parent. The lidar scores below start at D02. Both days use UTC unless indicated otherwise.

## Observed and modelled lidar profiles

The horizontal beam was at 2,306 m ASL. Positive signed radial velocity follows the observed upper flow. MAE uses every bin of all complete profiles. The signed drop is crest velocity minus velocity 270 m downwind. It measures slowdown only when flow stays aligned with the observed reference. The two days have 12 and five scan pairs, in only seven and three distinct hours. All speeds and errors below are m/s.

| Run | 2 May MAE | 2 May drop | 3 May MAE | 3 May drop |
|---|---:|---:|---:|---:|
| Lidar | — | +0.575 | — | +0.247 |
| I509 | 0.836 | +0.036 | 1.533 | +0.069 |
| I255 | 1.129 | +0.144 | 1.342 | +0.264 |
| R509 | 0.887 | −0.007 | 1.426 | +0.084 |
| R255 | 1.008 | +0.237 | 1.887 | +0.080 |
| R127 | 1.115 | +0.504 | 1.852 | +0.250 |
| HICAR 250 | 1.159 | −0.134 | 1.934 | +0.013 |
| HICAR 100 | 1.172 | −0.103 | 1.926 | −0.005 |
| HICAR 50 experimental | 1.186 | −0.101 | 1.925 | −0.006 |

### Matched refinement

- **2 May.** R127 gets the mean difference within 0.071 m/s of the lidar. Across individual scans the MAE of the drop actually rises from 0.725 to 0.784 m/s. The full lower profile MAE rises by 0.107 m/s, with an increase of 0.017–0.215 when omitting each hour in turn. At 15:09 R127 slows too little (+1.12 versus +2.17), while at 15:39 it slows when the observation speeds up (+0.80 versus −1.02). Those errors partially cancel. The elevated beam MAE increases from 0.932 to 0.964. R127 gets 11 of 12 crest signs right and 11 of 12 upper references.
- **3 May.** The drop MAE falls from 0.650 to 0.347 m/s. But R127's signed velocities at the crest and lee average −0.623 and −0.873 m/s. Its apparent drop comes from increasing speed in the opposite direction. Only eight of 35 lower bin signs, one of five crest signs, two of 35 elevated bin signs and no upper references agree. Elevated MAE grows from 2.006 to 2.310. Lower MAE decreases by only 0.035 and the difference ranges from −0.474 to +0.182 when omitting each hour. Changing from I255 to R255 increases MAE by 0.545, far larger than the matched refinement effect.
- **Timing and terrain.** With the model sampled one hour earlier, R255 and R127 lower MAEs are 1.132 and 1.250 on 2 May, 1.657 and 1.951 on 3 May. On common gates the R127 drop at actual height versus equal terrain clearance is 0.589 versus 0.535 on 2 May (observed 0.619), 0.256 versus 0.268 on 3 May (observed 0.232). On 3 May equal clearance changes the R255 drop from 0.060 to 0.275, removing most of the mean drop difference between resolutions.

### Original lateral nudging

- **2 May, toward SE.** Refinement from I509 to I255 strengthens the mean drop but increases MAE. Dropping each hour in turn leaves the MAE increase between 0.192 and 0.387. The small advantage of I255 over HICAR 250 changes sign in this check (−0.146 to +0.162). The upper-reference sign matches all 12 scans for all three models. Nine complete elevated profiles give MAEs of 0.836, 0.918 and 0.998 for I509, I255 and HICAR 250 respectively.
- **3 May, toward NW.** At the crest, I255 gets three directions right in five scans, I509 two, HICAR 250 none. I255 matches 22 of 35 lower bin signs but only seven of 35 elevated bin signs and one of five upper references. Mean signed lower bias is −1.342. Getting the mean crest-to-lee drop close does not imply that the simulated flow is correct. The I255 minus HICAR 250 MAE difference stays negative (−0.830 to −0.417) when omitting each hour. The advantage over I509 is less robust (−0.681 to +0.169).
- **Clock.** Sampling one hour earlier gives lower-beam MAEs of 1.018, 1.176 and 1.297 on 2 May, then 1.810, 1.344 and 1.492 on 3 May (I509, I255, HICAR 250). The I255 upper sign on 3 May then misses all five scans.
- **Height.** On the intersection of supports, the I255 drop at actual height and at equal terrain clearance is +0.227 and +0.096 on 2 May (observed +0.619), +0.224 and +0.731 on 3 May (observed +0.232). The 3 May drop is strongly height-sensitive.

### Reversal candidates

Under the [frozen criterion](../verify.py), the crest must reach +0.50 m/s and the +180 m and +270 m bins must both be at or below −0.25 m/s. All ICON nests and HICAR at 250 and 100 m missed both candidates at both clocks. The [figure](plot_pairs.py) uses the same observations in both rows.

| Scan clock | Observed crest / +180 / +270 | I255 at scan clock | I255 one hour earlier |
|---|---|---|---|
| 2 May 16:39:22 | +1.300 / −0.505 / −0.366 | +1.152 / +1.104 / +1.043 | +2.930 / +2.805 / +2.692 |
| 3 May 12:39:41 | +0.519 / −0.440 / −0.382 | −1.523 / −1.519 / −1.569 | +0.530 / +0.337 / ≈0 |

At 16:39 on 2 May R127 maintained +2.001 / +1.770 / +1.655 m/s across these three bins. At 12:39 on 3 May R127 gave −0.886 / −0.638 / −0.933. In the latter case the opposite direction already occurred at the crest.

On 2 May the original 255 m run captured a similar crest speed but maintained positive radial velocity downwind. On 3 May the observed crest exceeded the cutoff by only 0.019 m/s. Sampling one hour earlier recovers the crest direction but misses the negative lee magnitudes. These are radial sign changes with limited spatial support. They cannot by themselves establish a closed circulation.

## Scalar wind at 10 m

| Run | WFJ MAE | ARO MAE | 2 May crest speed | 3 May crest speed |
|---|---:|---:|---:|---:|
| R255 | 1.100 | 0.445 | 2.391 | 1.677 |
| R127 | 1.179 | 0.474 | 2.035 | 1.576 |
| HICAR 100 | 1.153 | 0.976 | 2.392 | 1.590 |
| MLWind 100, 11 sites withheld | 0.879 | 0.283 | 2.030 | 2.003 |
| MLWind 100, full network | 0.624 | 0.251 | 1.879 | 1.895 |

Station MAE uses all 18 ending hours. Crest speed uses the event hours and common 250 m LV95 footprints. At 127 m, native versus common support changes the 2 May scalar crest-to-lee difference from +0.552 to +0.076 m/s and the 3 May difference from +0.111 to −0.172. These differences are sensitive to which cells intersect the ridge. The training and station dependencies below preclude an independent MLWind ranking.

On the same 18 ending hours, WFJ speed MAE was 1.072 for I509, 1.176 for I255, 1.165 for HICAR 250 and 0.898 for MLWind 250 with nearby stations withheld. At ARO the corresponding values were 0.703, 0.552, 1.022 and 0.282. I255 underpredicted WFJ by 1.136 on average. These are two different station contexts, not an independent regional benchmark.

On common 250 m LV95 footprints the 2 May mean scalar speed at the central ridge bin was 2.075, 2.500, 2.423 and 1.953 in the same order. On 3 May it was 1.883, 1.946, 1.610 and 1.966. There is no observed 10 m speed transect. These diagnostics cannot establish a reversal.

## Experimental design

Each window starts independently from the [experiment 780 archive](README.md) at 00 UTC with the original first guess, snow increment, parent CombiPrecip, reconstructed hourly lateral frames and time-dependent sea fields. This is a daily replay. HICAR used continuous hourly forcing and a different model, terrain treatment and integration. Neither a model difference nor a grid difference isolates the effect of flow resolution in general.

The main nested runs use the archived binary (`3c8313fb80c0ce723b552b31485bc356791ee946-dirty`, see [control hashes](README.md)), six Balfrin nodes, 24 GPU workers plus two output ranks and one prefetch rank, one cell block per worker (`nproma=50688`, `nproma_sub=12288`). The [parent pilot](nest255.md) explains this layout. Each child is initialized online and receives one-way boundary updates. No child receives direct radar nudging. The 80-level vertical grid, 20 m lowest layer, turbulence and radiation inherit 780. The physics steps are 10, 5, 2.5 and 1.25 s with five dynamics substeps. D02, D03 and D04 activate at 00:30, 01:00 and 01:30 UTC respectively. D04 has 10.5 and 6.5 hours before the saved windows. Spin-up time is available but no equilibrium assumption is needed for the comparison.

The two configurations differ in restart treatment, maximum lateral nudging coefficient and number of domains. **I509 and I255** use the original `nudge_max_coeff=0.075`. **R509, R255 and R127** use 0.02 on all grids. Compare R127 with R255 for refinement under the same forcing, and R255 with I255 for sensitivity to the setup. In particular, R127 versus I255 combines three changes. The weaker setting influences D01 too, so these cannot reproduce production byte for byte.

### Why the extra control matters

| Two-hour test on 2 May | Coordinator | Stage / GPU | Outcome |
|---|---|---|---|
| Square, inherited settings | `ab96f30` | 6013100 / 6013135 | Pressure overflow on D04 step 790, horizontal CFL violation near 10.21° E, 46.58° N. ICON returned success. Rejected by 6013136. |
| D04 local terrain smoothing threshold 80 m | `df57940` | 6013157 / 6013158 | Same location, overflow on step 720. |
| Circular 32 km radius, 200,968 cells | `488a67e` | 6013272 / 6013274 | Overflow on step 946, first horizontal CFL violation near 10.12° E, 46.69° N. |
| Seven dynamics substeps | `552390d` | 6013403 / 6013404 | Pressure again rose rapidly. Horizontal CFL failure. |
| 6 s parent physics step | `6cdd26f` | 6013451 / 6013452 | D03 already unstable before D04 activation. |
| Square, original steps, relaxation 0.02 | `6cdd26f` | 6013542 / 6013544 (three domains), 6013543 staged the unused uninterrupted runs. D04 pilot 6013524 / 6013527 | D04 pressure tendency peaked at 7.428 Pa/s, fell to 0.026 after 10 min and ended at 0.024. All 21 fields validated at 01:40, 01:50 and 02:00 (6013530). |

Each sensitivity starts from the first square case, with one intervention. The first trial's abnormal wind was visible near D04 boundary rows 5–8 at 01:40 (6013156). Changing relaxation suppressed the failure in this case. That does not establish the root cause or a generally optimal setting. The first failed pilot still matched all saved parent fields (6013137 and 6013138). A zero ICON exit code and unchanged parents alone are inadequate checks. [The wrapper](run.sbatch) now withholds completion for pressure overflow and explicit CFL violations. [The field check](check_child.py) also requires exact counts and timestamps, parent-only radar activity, positive thickness, finite fields, nonnegative snow, QV, pressure and TKE and zero child radar tendencies.

### Grid and terrain

The [square grid](gaudergrat127.nml) uses the [existing D03](nest255.md), [MCH EXTPAR recipe](extpar500.json) and Fieldextra. R19B11 has 255,416 cells, 63,854 complete groups of four, mean area 16,202.81 m², effective spacing **127.29 m**, approximately 64 km across. Grid job 6013031 used `443043e`, EXTPAR 6013089 and daily SST/SIC 6013090. The [circular grid](circle127.nml) was only a diagnosis (6013220, 6013221 and 6013222, `6753524`). Both use mode 6 with all child sea fields masked as expected over inland terrain. The 40 km horizon search can extend beyond D04. In the 5 km disk around the ridge, none of 4,860 D04 cells has all sectors zero and 0.51% of sectors are zero. This does not certify distant horizon completeness.

Along the [fixed LV95 line](nest_terrain.py), the swissALTI3D 2 m peak in ±270 m is 2,280.9 m at −10 m. D03 peaks at 2,236.8 m at +54 m. D04 peaks at 2,277.6 m at −2 m. The peak shortfall decreases from 44.0 to 3.3 m. D04 is still 32 m too high at the SE flank (−270 m). Good peak height alone does not establish correct clearance over the full beam.

The [gate clearance check](nest_terrain.py) counts the 166 distinct valid horizontal gate positions once each, using the pilot surfaces for all 17 repeats. D03 agrees with the direct ray extraction to within 0.1 mm. The 24 crest gates have median clearance of 36.43 m over swissALTI3D versus 142.03, 104.48, 75.22 and 39.66 m on D01 through D04. Median absolute terrain error drops from 40.51 m to 8.81 m at the crest and from 17.07 m to 12.92 m across all gates between D03 and D04. At 90 m toward SE it increases from 9.9 to 17.1 m. At the actual beam height the lowest D04 clearance is 27.37 m. At equal terrain clearance two of the 24 crest gates fall below 10 m on every repeat, explaining part of the support change. This is a geometry check independent of the afternoon D04 winds.

Run `PYTHONPATH=case_studies/gaudergrat_2022 python3 -m rea780.nest_terrain clearance tmp/gg22/icon/stable127.npz tmp/gg22/icon/base/I255-rays.csv.gz tmp/gg22/icon/base/clearance.csv` with `stable127.npz` from the [pilot terrain extraction](nest_terrain.py) and the I255 baseline rays.

### Matching

Use [Reynolds et al., EnviDat 481](https://doi.org/10.16904/envidat.481), the [frozen catalogue](../ml_report.py), [gate QC](../gates.py) and [HICAR baselines](../pilot.md). Each accepted pair uses its own horizontal and elevated scan times. Read the clock as UTC first and repeat one hour earlier. Positive radial velocity follows the measured upper flow. The horizontal beam is at 2,306 m ASL, the elevated slice at 2,370 ± 30 m and the upper reference at 2,490 ± 60 m. Match valid gates across every run, take medians in seven 90 m bins, then weight complete scans equally. Sign agreement counts bin medians. The signed drop is crest minus +270 m downwind. Neither bins nor half-hour repeats are independent observations.

[Wind sampling](nested_beam.py) uses geodesic lines of sight and the ICON mass centres in LV95, barycentric interpolation of model levels and fields, five-minute linear time interpolation, and vertical interpolation of U/V between mass levels and W between interfaces. No vertical extrapolation. For equal clearance, add the observed height above the DEM to the local model surface and restrict both tests to gates supported at both heights. This moves the sample away from the actual beam. The [score files](paired.py) also contain nearest-time, bin displacement, wider footprint and signal-to-noise tests. Leave out each distinct scan hour in turn as a sensitivity, without treating that range as a confidence interval.

Hourly scalar speed integrates 12 five-minute intervals by trapezoids. Sample actual native triangular cells for ICON and use [common LV95 footprints](../surfaces.py) for spatial profiles with HICAR and MLWind. Average distinct ending hours, seven SE and three NW, once each. Station verification instead uses all 18 hourly endpoints (13–21 UTC on 2 May and 09–17 UTC on 3 May). Use only the two 10 m instruments. MLWind is scalar, so it cannot verify radial sign or reversal. Local withholding removes 11 stations from the input context. All dates were in training, ARO was a training site near the HICAR rim, and WFJ was absent from training sites.

## Run manifest and validation

Paths below are relative to `$SCRATCH/icon_hicar/gg_replay_780` unless stated. Coordinator commits are from `ofuhrer/icon_downscaling`. The coordinator pins HICAR at `0294a983bcd7077d8f5ca605cce19d2755deed83`. ICON uses the archived executable independently. See [earlier HICAR cases](../pilot.md) for the original experiments, including the earlier 50 m source revision.

| Date | Path | Coordinator | Stage / GPU | GPU job elapsed | Child checks | Parent check |
|---|---|---|---|---:|---|---|
| 2 May | `nest255/lidar02` | `ac1dc5a` | 6013025 / 6013028 | 2,498 s | 6013115, 6013116 | 6013207 |
| 3 May | `nest255/lidar03` | `df57940` | 6013224 / 6013225 | 2,053 s | 6013226, 6013227 | 6013228 |

The original three-domain runs cost **30.34 GPU hours** together. Both children passed [validation](check_child.py) at all 109 five-minute times on both days (`c4f13c7`). The [parent check](parent_window.py) against the 12-worker replay used 13 fields × 11 times × 1,147,980 cells per day (`82a1fba`). Of 164,161,140 values per day, 130,697,926 and 129,001,367 differed respectively. The first hour on 2 May matched. Across 76 cells within 5 km of the ridge on 2 May, the hourly mean magnitude of the 10 m vector difference ranged from 0.068 to 0.513 m/s over 12–21 UTC, largest at 17 UTC. Worker layout changed. The [controlled pilot](nest255.md) kept the same layout and isolated the addition of D03.

### Four-domain sensitivity

The two-hour matched run at 0.02 took 334 s through D04 and 259 s through D03 (3.95 GPU hours combined). Jobs 6013545 and 6013546 verified 14,049 equal D01 GRIB messages apart from creation times and 665,555,220 D02 plus 637,369,392 D03 values exactly equal with and without D04. This control establishes one-way behavior during activation only.

### Restart qualification

The uninterrupted 24-GPU jobs 6013552 and 6013557 had no confirmed start. They and their dependent jobs were cancelled before starting once both split runs passed validation. Use the same model and inputs and one restart per day.

- Job 6014365 at `8ea89eb` wrote four ATMO checkpoint files at 01:40 (stage 6014362). The model continued to 02 UTC. The original wrapper failed on its filename check. The revised [launcher](run.sbatch) sets the first stop explicitly, checks the links and restores the original experiment end on continuation.
- Stage 6014530 and restart 6014531 at `b7deba3` read all domains and ran 01:40–02 UTC. Reject this test. ICON disabled LHN at step 601. The remaining 20 minutes plus one hour of padding selected only the first 16 five-minute radar times, ending at 01:10. The original file starts at 23:55 the previous day. The source uses remaining steps in `mo_assimilation_config.f90` and reads from record one for GRIB in `mo_radar_data_state.f90`. Job 6014558 verified 290 RAD_PRECIP / RAD_QUAL pairs per day.
- [The continuation script](restart_radar.py) at `18699a0` copies original messages beginning 10 minutes before restart. Stage 6014566, pilot 6014567. LHN was active for all 120 continuation steps. The [parent check](parent_window.py) verifies the initial source, first continuation time and exact suffix bytes. [Child validation](check_child.py) requires one D01 radar diagnostic per parent step and rejects any LHN shutoff.

The corrected restart preserves usable local wind fields but **changes the numerical trajectory**. Job 6014568 compared 21 fields per child at 01:50 and 02:00 before stopping at the parent precipitation metadata check. At 02:00 the D02, D03 and D04 mean 10 m vector differences from the continuous pilot were 0.00110, 0.00075 and 0.00056 m/s respectively, with maxima 0.063, 0.040 and 0.039 m/s. Jobs 6014607 and 6014618 checked the parent. Within 5 km of Gaudergrat, D01 mean and maximum differences were 0.0018 and 0.0072 m/s. Unlike the continuous run, 25,176 D01 cells in boundary rows 1–4 had zero T_2M after restarting. The nearest was 398 km from the ridge. Exclude these rows from parent T_2M and 10 m wind differences after restarting. Precipitation retained nearly the same cumulative values (max difference 0.00196 mm), but the GRIB interval start moved to the restart time. Do not use these files for post-restart precipitation estimates. These 20 minutes do not bound later drift.

Use concurrent R127 and R255 nested winds as the primary refinement comparison. Comparing R255 with I255 also includes restart sensitivity. A clean estimate of the relaxation effect alone would require matching the restart treatment too.

### Full matched runs

Use the [D03 staging recipe](nest255.md#repeating-the-pilot) with `--single-block --afternoon --d04 "$fine" --relax 0.02 --split 720` for 2 May. Use `--split 540 --day 3 --sea03 "$fine"` in place of `--split 720` for 3 May. Set `fine=/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d04-bdae3633`. Verify the three child bundles' READY markers and SHA256SUMS. With the REA-L ecCodes definitions, run `restart_radar.py RUN MINUTE` using the same split minute. On the short partition submit `run.sbatch RUN first`, then `run.sbatch RUN resume` after success. Both use six nodes, 27 tasks and at most five per node. Staging and execution use coordinator `18699a0` with the same archived binary as the I runs.

| Date | Path | Stage | First / resume | D02, D03, D04 checks | Parent | Maps |
|---|---|---|---|---|---|---|
| 2 May | `nest127/cut02` | 6014603 | 6014619 / 6014620 | 6015144, 6015145, 6015146 | 6015154 | 6014627 |
| 3 May | `nest127/cut03` | 6014603 | 6014658 / 6014659 | 6015149, 6015151, 6015152 | 6015155 | 6014664 |

For each day run `check_child.py RUN --extract RUN/d02.npz`, then use `--inner` for D03 and `--fine` for D04 with separate output names (`3aeaf0c`). Use `parent_window.py RUN REPLAY --subset NEAR --boundary RIM` at `fdbea6d`, where NEAR indexes the 76 CH1 cells within 5 km sorted by distance, and RIM masks `refin_c_ctrl` values 1 through 4. Run the checks and map extraction on CPU compute nodes.

Job 6015136 resolved two failures in the initial validation. Each split has one missing surface pressure tendency per domain exactly on its first restarted step because `mo_nh_supervise.f90` suppresses the first difference against zero. Verify every step and require exactly that one omission. Padding between GRIB records changes file offsets. Compare encoded messages individually. All 294 remaining messages on 2 May matched. The corresponding 366 messages matched on 3 May.

On 2 May the two legs took 2,747 and 2,457 s. On 3 May they took 2,063 and 2,210 s. The matched windows cost **63.18 GPU hours**, the original windows 30.34, and the ten D04 development and matched control jobs listed here another 22.77, including failures. These are allocated GPU hours. Earlier parent and D02/D03 qualification and post-processing are separate.

Both days passed the checks on 21 fields at 109 times for each of D02, D03 and D04. The D04 pressure tendency peaked at 7.428 and 12.206 Pa/s on activation, then fell to 0.026 and 0.035 after 10 min, respectively. The log checks counted all 7,560 and 6,120 D01 LHN steps. The matched parent differed from the 12-worker replay in 143,541,735 of 163,481,388 values and 142,185,948 of 163,556,916 values respectively after excluding the affected diagnostics. Hourly mean 10 m vector differences in the 5 km disk spanned 0.101–0.454 m/s on 2 May and 0.066–2.413 m/s on 3 May, including both window boundaries. The largest 3 May difference was at 17 UTC, after the selected scans. The I run on 3 May spanned 0.016–0.773 m/s with the original nudging coefficient. With the worker count held at 24 (jobs 6015466, 6015467), the mean R–I parent vector difference in the same disk spanned 0.068–0.477 m/s on 2 May and 0.060–2.380 m/s on 3 May. It was 0.762 and 0.617 m/s at 12 and 13 UTC on 3 May. The parent change matters during the observed northwesterly-directed flow.

### Map comparisons

The [viewer](window_maps.html) pairs ICON 1,018 / 509 / 255 / 127 m with HICAR and MLWind 1,000 / 500 / 250 / 100 m. A 50 m detail option changes the last two rows. The 200 m grid is omitted. Each slider selects one of nine one-hour intervals. All panels use the same UTC interval, location and speed scale. Cells retain their actual geometry and grid origin. Nominal spacing does not imply equal spatial support.

- **HICAR**. For the new 1 km and 500 m integrations use `c6f60ac` with `DX_M=1000` or `500`, `EXTENT_KM=32 START_DAY=02 END_HOUR=41 PASSES=6 COLUMN_MODE=original`. First qualify two hours (preparation 6013664, 6013665 and runs 6013666, 6013667, each 25 times). Full [preparation](../prepare.sbatch) used 16 CPUs and `PARALLEL_HOURS=4` (6013698, 6013703). [Runs](../simulate.sbatch) 6013699 and 6013706 took 149 and 189 s on four GPUs each, 0.376 GPU hours together. Both produced all 493 times. The 600 m Sx search has no neighbours at 1 km and only four cardinal neighbours at 500 m. At 1 km Sx is zero. The influence of terrain shelter therefore changes with spacing.
- **MLWind**. Run [ml_map.py](../ml_map.py) with the frozen production checkpoint and `--windows` for each target spacing, using the original buffered inputs (6011531), OWS `ec7c312` and the same full and withheld contexts. The original grids use `d746950`, the new coarse grids `c6f60ac`. Reuse the original meteorological drivers with nearest 50 m terrain and area-averaged 50 m Sx. Only the full 250 m product is delivered operationally in this comparison. Other resolutions are exploratory inference with the same model. The full 250 m reconstruction had 0.048 m/s MAE against delivered values, which are displayed directly.
- **Hourly extracts**. Run [snapshot_inputs.sbatch](../snapshot_inputs.sbatch) with `KIND=windows` (6013616 at `d746950`, then 6013707 at `dc62276` with `MAP_RUNS='{"1000":6013699,"500":6013706}'`). [map_icon.py](map_icon.py) at `b5fb2a1` (6013623, 6013624) retains native triangles within a 25 km disk. Each hour uses seven ten-minute parent or thirteen five-minute child samples. Matched extractions are listed with the full runs above.

### Reproducing the comparison

Use the existing case inputs in `tmp/gg22`. Copy child extracts to `icon/may{day}_d0{domain}.npz` and prefix matched files with `relax`. Under `windows` place the speed extracts, context and `I{day}/map{domain}.npz` including ready markers. The MLWind windows live in `snapshots`. From the coordinator root run

```sh
export PYTHONPATH="$PWD/case_studies/gaudergrat_2022"
out=tmp/gg22/icon/base
python3 -m rea780.paired tmp/gg22 tmp/ridge/trial/scans.csv "$out" --domains 2 3
python3 -m rea780.robustness "$out"
MPLBACKEND=Agg python3 -m rea780.plot_pairs "$out" "$out"
(cd tmp/gg22/windows && python3 -m rea780.window_maps trial/Explore.html --figures ../icon/base)
```

For the matched comparison and figures use `3d3ae35` or later. Write a separate output folder, use `--domains 2 3 4 --matched`, and add `R{day}` maps and `--relaxed 2 3` to the viewer, pointing `--figures` at the new plot folder. The builder checks grid geometry, time axes, overlap with the earlier snapshots and hourly speeds against the independent child extracts.

**Data attribution.** [ERA5, Copernicus Climate Change Service](https://doi.org/10.24381/cds.143582cf), via the suite's local C2SM/DKRZ subset. Used the `ecmwf-weather` and `ecmwf-cds-ads` skills. No ECMWF MCP, CDS API or Earth Data Hub calls. Contains modified Copernicus Climate Change Service information 2022. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
