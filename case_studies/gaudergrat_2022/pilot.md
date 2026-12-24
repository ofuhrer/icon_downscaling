# Gaudergrat • 2–3 May 2022

See [the nested ICON comparison, scores and interactive map recipe](rea780/lidar.md) for both lidar windows.

## Initial HICAR qualification

The 00–02 UTC pilot passed. It is outside the selected afternoon verification window. The central cell surface is 2253.3 m ASL and mass levels start at 2262.9, 2284.4 and 2311.0 m. Thus the 2306 m beam crosses the second and third level interval directly over grid centre. The 2 m swissALTI3D terrain near the central-ray crest reaches about 2281.5 m. Report actual-height and terrain-relative sampling separately.

| Item | Value |
|---|---|
| Scratch case | $SCRATCH/icon_hicar/gaudergrat_2022_v1/32km_200m |
| Preparation | 0cdf096cd989ba5e28a2b82f57ee884691ef5eb7, job 6010843, pp-short |
| Run | 392866f69da11aaa9d658c3518b1a65ce92ddf1a, job 6010862, debug |
| HICAR | 0294a983bcd7077d8f5ca605cce19d2755deed83, release gpu-nccl, binary digest checked in simulate.sbatch |
| Grid | 161 × 161 × 80, 200 m, 32 km square, 8 km cosine blend, lowest layer 20 m, 15 km top |
| Inputs | REA-L-CH1 r001 FDB 5.21:v2 at 00, 01, 02 UTC, source-absent QI zero, midnight land state, public DEM and land sources, 20 km horizon search |
| Options | Regular forcing, variational projected winds, two iterations, alpha 1, Sx 600 m, TPI 4 km, smoothing 500 m, thermal off, YSU, Morrison, Noah-MP, RRTMGP, synchronous OpenACC |
| Preparation cost | 831 s on 8 allocated CPU cores, 0.231 elapsed node-hours on a shared node, MaxRSS 11566920 KiB, static 133 MiB, domain 52 MiB, forcing 131 MiB |
| Simulation cost | 56 s allocated, 0.0156 node-hours, 4 GPUs, model timer 33.59 s, step maximum task RSS 1760468 KiB, sampled peak 12669 MiB on one GPU |
| Output | 25 instants every 300 s, 667821972 bytes plus 302953262-byte restart, validation warnings empty, audit 6010906 verified staggered u and v, physical w and static z |

The 21-hour 32 km case should generate roughly 6.8 GB of fields plus restart. At fixed cadence the 48 and 64 km cases require about 15 and 27 GB. At 50 m even the smallest domain produces about 107 GB for 21 hours. Restrict output before longer runs. Short cold-start overhead biases linear wall-time estimates. The 200 m pilot alone cannot settle finer-grid stability or memory.

## Matched 2 May runs

All rows use the release commit and 200 m physics above unless indicated. The suffix of each core file is the pair of run and extraction job numbers. Coordinator abbreviations refer to the main history. Preparation and simulation use 67b961cc73d353a14f64b713df451c0752c7bf0d for the three standard domains. The filter and earlier initialisation use 82d00acbee0e0d610cf31d217af8ec3bf730b017 for the changed option or input. The terrain comparison used 8d3b2fffc439c2e689888e2e5fa1b2b530e148ca, job 6010956. Analysis through 95e8278.

| Case | Preparation | GPU | Extraction | Evidence |
|---|---|---|---|---|
| 32 km, 00–21 UTC | 6010907 | 6010908 | 6010945 at b2464c4 | Verified, 253 times |
| 32 km, inner edge filter disabled | same | 6010949 | 6010950 at 82d00ac | Verified, 253 times |
| 48 km | 6010913 | 6011005 | 6011008 at 8d3b2ff | Verified, 253 times |
| 64 km | 6010934 | 6011017 | 6011020 at 8d3b2ff | Verified, 253 times |
| 32 km, 1 May 00 UTC start | 6010951 | 6011043 at 4e64589 | 6011044 at 4e64589 | Verified, 541 times, new land initialisation |
| 32 km, 250 m, two hours | 6011027 at 4e64589 | 6011037 | 6011038 | Verified, qualification only |
| 32 km, 100 m, two hours | 6011040 at 4e64589 | 6011041 | 6011042 cancelled | Initial conservation failure |
| 32 km, 100 m, six passes | same | 6011050 | 6011053 | Verified, 25 times |
| 32 km, 200 m, six passes | 6010907 | 6011051 | 6011052 | Verified, 253 times |

The standard 32 km preparation extended the two-hour case in 655 s with four concurrent records, peak RSS 27794620 KiB. The GPU pair occupied one four-GPU node for 202 and 199 s (0.0561 and 0.0553 node-hours). Model timers were 164.71 and 165.21 s, peak task RSS 1797244 and 1801880 KiB, peak sampled single GPU 12669 MiB. Each produced 6678978942 bytes of fields and 302953262 bytes of restart. Validation reported no warnings. Maximum relative_Bq across 22 checks was 1.3745e-5. Audit 6011016.

The lower 12 SE crossings give observed crest minus lee +0.575 m/s and standard HICAR −0.125 m/s (−0.080 under the alternate clock). Omitting each of seven clock hours in turn leaves model minus observed deficit between −0.803 and −0.474 m/s for shift zero. Disabling the seven-cell filter kept the prescribed halos and changed the lower profile bins by at most 0.000155 m/s. Over the 8 km interior, 109 times, the mean absolute 10 m speed change was 0.000895 m/s. This test concerns the edge filter alone. The standard domains share unblended centre elevation, with differences below 0.88 m throughout the central 8 km relative to the 32 km case.

The 48 km square required 1295 s of preparation and 280 s of GPU allocation, with 23791 MiB sampled on one device. The mean absolute difference from the 32 km case was 0.00924 m/s in central 8 km surface speed, 0.00680 m/s in the central 2 km, and 0.000749 m/s for the lower lidar profiles (shift zero). The paired deficit changed by only 0.00034 m/s. The 32 km native 10 m crest excess of 0.0035 m/s for HICAR and 0.1254 for withheld MLWind becomes 0.0373 versus 0.0892 on shared 250 m squares. Surface analysis at fd8bb25. This test does not rank the models.

The 250 m pilot used the same 1 km SLEVE radius (4 cells), 500 m smoothing, Sx 600 m and TPI 4 km. Preparation used 12 CPU cores for 283 s with peak RSS 7274720 KiB. The GPU allocation was 47 s for 25 times (29.283 s model timer), peak task RSS 1441416 KiB, sampled GPU 9295 MiB. The output and restart were 430052748 and 195285104 bytes. Three conservation checks passed with maximum relative_Bq 1.0715e-5. The core held 28 levels on a 15 by 15 subset. Cost analysis at dae56f4, job 6011045.

## Spin-up and refinement

The 1 May start passed 46 conservation checks (maximum 1.3506e-5), took 385 s and produced 14.28 GB. On the central 8 km, 109 instants on 2 May, mean absolute 10 m speed changed by 0.00719 m/s. The lower profiles changed by 0.00044 m/s on average, the crest-to-lee drop by 0.00100 m/s. This supports the 2 May 00 UTC start for the comparison. It does not test seasonal snow history.

The two-pass 100 m initialization gave a relative_Bq of 2.6986e-5 after the stored-wind update, despite both linear solves converging. HICAR aborted as required. All subsequent six-pass runs use coordinator 9b6f91972f6f448106540dedddb9fef8b6b36f7f, with the same release executable, tolerances, model physics and forcing. The 100 m two-hour six-pass case passed all three checks, maximum 1.7408e-5. Minimum mass Jacobian was 0.63517 and minimum interface separation 18.388 m. Model timer 80.78 s, allocation 111 s, maximum task RSS 4472996 KiB, sampled GPU 39757 MiB, fields 2659414408 bytes, restart 1200465592 bytes. The 200 m matched six-pass control compared to two passes changed the lower profile by at most 0.000022 m/s, central 8 km mean absolute speed by 0.000142 m/s. Model timer 173.35 versus 164.71 s. Job 6011063 audited the costs.

Across the 17 selected scans each of the 250, 200 and 100 m grids supports every valid crest sample on the horizontal beam. Median model minus bare-earth height in the crest bin is −37.33, −34.15 and −16.93 m. Terrain reconstruction at 41ac3ca, directional mast check at 587fb87. PAR2 shares the upper reference sign in 17/17 corresponding half hours with either clock assumption. The absolute projected mast signal reaches 0.5 m/s in only 12 of those half hours at shift zero. WFJ2 agrees in 16/17 under UTC and 15/17 under UTC+1. Both masts are at 6.5 m and neither sets the event direction.

## Working domain decision

The 64 km case passed all 22 conservation checks and produced 253 times in 411 s on one four-GPU node, measured peak 39753 MiB, outputs 26600160106 bytes. The paired 32 vs 64 km changes over 109 instants were 0.01043 m/s in 8 km mean absolute surface speed and 0.00840 in 2 km. The lower lidar bins changed by 0.000824 m/s on average and 0.002481 at most (UTC). The mean crest-to-lee drop changed by 0.000664 m/s. Retain 32 km as the smallest tested extent for this ridge. Under the common 250 m footprint the 32 to 64 km change in the central 8 km is 0.00996 m/s. The prior-day start changes 10 m speeds by 0.00670 m/s and profiles by 0.00044 m/s. In comparison, refining 250 to 200 m changes surface speed by 0.08033 m/s and lower profiles by 0.01426 m/s. The 8 km blend leaves ARO outside the unblended interior. The test covers a local crossing under prescribed forcing with thermal correction off. It does not validate valley-scale thermal development.

## Two-day windows

The 41-hour simulation spans 2 May 00 UTC to 3 May 17 UTC on the same 32 km square and 80 levels. Keep the wind configuration above with six passes. For a completed run require all 493 five-minute outputs and 42 passing projection checks. In spacing order the SLEVE radii are 4, 5, 10 and 20 cells at a common 1 km. The model terrain near the crest is lower than the 2 m DEM by a median 37.33, 34.15, 16.93 and 7.02 m respectively. Every grid has vertical coverage for all 408 valid crest-bin samples at the actual height. The common terrain-relative comparison retains 374.

| Grid | Preparation | Simulation / extraction | Prepared input extraction | Coordinator for simulation |
|---|---|---|---|---|
| 250 m | 6011048 | 6011061 / 6011062 | 6011071 | 9b6f919 |
| 200 m | 6011047 | 6011059 / 6011060 | 6011067 | 9b6f919 |
| 100 m | 6011054 | 6011065 / 6011066 | 6011204 | 9b6f919 |
| 50 m experimental | 6011198 | 6011202 / 6011203 | 6011205 | 2b10dda |

The 250 and 200 m simulations passed with maximum relative residuals 5.50e-6 and 7.49e-6. At 200 m on 2 May, the mean crest minus lee radial velocity is +0.575 m/s observed and −0.125 simulated. On 3 May both coarser grids give the opposite crest sign to the lidar at all five selected scans, already present in their hicarprep input. Native columns in jobs 6011182 and 6011190 use the same REA-L cycles and actual beam timing. The closest column, 303 m from the crest, also gives the opposite sign four times, with the other crossing barely positive under both clock assumptions. A single native column is a direction diagnostic only.

## Experimental 50 m qualification

The sizing estimate of 144.5 GiB per device on one node ruled out a four-GPU run. Preparation 6011049 at dae56f4 used 1015 s and 27978524 KiB peak RSS. Two-node job 6011057 failed NCCL startup. Job 6011068 with pinned socket transport at 4ce072a failed the conservation gate at 3.3072e-5 after six passes. Job 6011072 requested more than the permitted ten passes and failed namelist validation. Job 6011073 still failed at 3.0543e-5 with ten passes. No output from these attempts enters verification.

Release GPU-NCCL build 6011128 used HICAR b49efa95c9841bf3c0816cfc63e0b1ca8f7fc2a2 on codex/gg22-column-refinement, from 0294a98. Only the experimental rows opt in. See README for the correction, the downstream vertical wind reconstruction and the original 2e-5 gate. The native column_fluxes GPU test passed before each trial. The 200 m two-hour controls 6011139/6011140 at 9eb043b and 21-hour controls 6011187/6011189 at 2b10dda reproduced every retained U, V, W and surface wind component from 6010862 and 6011051 respectively. The extracted arrays cover the ridge, the 8 km central surface and station cells.

The 50 m trial 6011183/6011184 at 2b10dda passed all three checks, maximum 3.7742e-6, maximum intermediate absolute vertical correction 0.000044912 m/s. All 25 times validated. Audit 6011199 measured 298 s on two nodes (0.166 node-hours), model timer 229.64 s, 75861 MiB sampled peak per device on the first node, 8310432 KiB maximum task RSS, 10.55 GB output and 4.82 GB restart. Scaling output count predicts 208 GB of fields. Scaling the entire elapsed time gives about 102 minutes on two nodes, a rough planning estimate with fixed startup costs and variable step lengths. The two-hour pilot contributes geometry and cost only.

## MLWind

Data cutout 6010852 and production equality check 6010857. All 48 times occur in x_train (6010902). Of the two locally withheld 10 m off-roof sites only WFJ is absent from the training station list. The 250 m baseline over 12816 location-hours has MAE 0.0515 m/s versus delivered WmeanH. With 11 withheld stations the 18-hour WFJ MAEs in 250, 200, 100, 50 m order are 0.90, 1.28, 0.88, 0.92 m/s. ARO is near 0.28 m/s at every spacing. Grid placement alters the relative crest amplification. For the 2 May SE subset, diagonal ±25 m offsets including the original placement span 0.087–0.416 m/s crest excess at 200 m, 0.153–0.342 at 100 m and 0.217–0.228 at 50 m. See README for reproduction and limitations. The 10 m scalar profiles are indirect evidence only.

## Height sensitivity

For the 100 m matched simulation the 42 checks reached at most 1.7408e-5 with no validation warnings. The simulation used 912 seconds and one four-GPU node with sampled peak 39757 MiB per device. Output was 51.82 GB, restart 1.20 GB. The preparation used 1566 s and peak RSS 57157836 KiB. Audit of 250, 200 and 100 m full runs by job 6011211. The 100 m lower profile MAE is 1.172 m/s on 2 May and 1.926 on 3 May. WFJ 18-hour MAE is 1.153 m/s at 100 m, compared with 1.165 at 250 m. At 100 m on 2 May, matching the same azimuths, horizontal locations and times yields signed crest-to-lee drops of 0.324, 0.128, −0.0002 and 0.040 m/s at 10, 30, 60 and 100 m above model ground, and −0.103 m/s along the actual beam. The first mass level gives 0.310 m/s. Only the beam-matched comparison verifies against the observed 0.575 m/s. On 3 May, four of the five nearest native columns cover all lower sample heights. Only 3 of their 20 column-scan combinations have the measured crest sign. For 2 May the count is 47 of 48.

## Experimental 50 m full run

Preparation 6011198 at 2b10dda took 3948 s on 16 CPU cores, MaxRSS 112122272 KiB. The 42 forcing records total approximately 26 GiB. Job 6011202 used the same release, solver settings and node layout as the 50 m pilot. All 493 times passed validation with no warnings. Three of 42 pre-correction relative residuals exceeded 2e-5. The maximum across the 42 decreased from 3.3072e-5 to 3.7742e-6. Maximum intermediate absolute vertical velocity change 4.4912e-5 m/s. Cost audit 6011466 gives total allocation 3729 s, 2.0717 node-hours, model timer 2999.291 s, first-node peak GPU sample 75861 MiB, peak task RSS 15006344 KiB, 205606635578 bytes in output and 4824568858 in restart. This is 8.18 times the 100 m node-hours. Comparing to coarser grids includes the numerical change described above.

## Resolution decision

At 50 m the 2 May HICAR lower beam MAE was 1.186 m/s. The signed lee drop was 0.328 m/s at 10 m and 0.315 m/s at 30 m above model ground, but −0.101 m/s along the actual beam. The 3 May 50 m crest direction and prepared input missed all five signs. The 50 m WFJ MAE of 1.099 m/s improves over 100 m by 0.054 m/s, almost entirely from 3 May. No HICAR resolution detected either lower-beam reversal candidate or had a bounded width on a paired scan. For these cases keep the 32 km extent, 250 m reference and 100 m near-ground process grid. Use 50 m as a sensitivity experiment. Retain the 250 m production reference for MLWind. This experiment provides no independent near-ground cross-ridge width validation.

Input extraction for 250, 200, 100 and 50 m used 4ce072a, bcfc106, 2b10dda and 2b10dda respectively. The 100 and 50 m extractions agreed with the output heights to within 0.004 m. Local analysis used matched.sh, native_flow.py, height_effect.py, height_plot.py, scorecard.py and ridge_atlas.py. The comparable profile and 10 m scores are kept separate. The final cost audit includes all four validated GPU segments.
