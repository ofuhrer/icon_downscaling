# Gaudergrat wind comparison, 2–3 May 2022

**ICON at 255 m partly captures the observed 2 May lee slowdown. On 3 May it recovers some of the near-crest wind direction while missing the upper flow.** The two days test opposite directions. They do not establish a resolution ranking for other regimes.

## Observed and modelled lidar profiles

The horizontal beam was at 2,306 m ASL. Positive signed radial velocity follows the observed upper flow. MAE uses every bin of all complete profiles. A positive drop means slower flow 270 m downwind than at the crest. The two days have 12 and five scan pairs, in only seven and three distinct hours. All speeds and errors below are m/s.

| Run | 2 May MAE | 2 May drop | 3 May MAE | 3 May drop |
|---|---:|---:|---:|---:|
| Lidar | — | +0.575 | — | +0.247 |
| I509 | 0.836 | +0.036 | 1.533 | +0.069 |
| I255 | 1.129 | +0.144 | 1.342 | +0.264 |
| HICAR 250 | 1.159 | −0.134 | 1.934 | +0.013 |
| HICAR 100 | 1.172 | −0.103 | 1.926 | −0.005 |
| HICAR 50 experimental | 1.186 | −0.101 | 1.925 | −0.006 |

- **2 May, toward SE.** Refinement from I509 to I255 strengthens the mean drop but increases MAE. Dropping each hour in turn leaves the MAE increase between 0.192 and 0.387. The small advantage of I255 over HICAR 250 changes sign in this check (−0.146 to +0.162). The upper-reference sign matches all 12 scans for all three models. Nine complete elevated profiles give MAEs of 0.836, 0.918 and 0.998 for I509, I255 and HICAR 250 respectively.
- **3 May, toward NW.** At the crest, I255 gets three directions right in five scans, I509 two, HICAR 250 none. I255 matches 22 of 35 lower bin signs but only seven of 35 elevated bin signs and one of five upper references. Mean signed lower bias is −1.342. Getting the mean crest-to-lee drop close does not imply that the simulated flow is correct. The I255 minus HICAR 250 MAE difference stays negative (−0.830 to −0.417) when omitting each hour. The advantage over I509 is less robust (−0.681 to +0.169).
- **Clock.** Sampling one hour earlier gives lower-beam MAEs of 1.018, 1.176 and 1.297 on 2 May, then 1.810, 1.344 and 1.492 on 3 May (I509, I255, HICAR 250). The I255 upper sign on 3 May then misses all five scans.
- **Height.** On the intersection of supports, the I255 drop at actual height and at equal terrain clearance is +0.227 and +0.096 on 2 May (observed +0.619), +0.224 and +0.731 on 3 May (observed +0.232). The 3 May drop is strongly height-sensitive.

### Reversal candidates

Under the [frozen criterion](../verify.py), the crest must reach +0.50 m/s and the +180 m and +270 m bins must both be at or below −0.25 m/s. Neither I509 nor I255 nor HICAR 250 or 100 reproduced either candidate at either clock. The [figure](plot_pairs.py) uses the same observations in both rows.

| Scan clock | Observed crest / +180 / +270 | I255 at scan clock | I255 one hour earlier |
|---|---|---|---|
| 2 May 16:39:22 | +1.300 / −0.505 / −0.366 | +1.152 / +1.104 / +1.043 | +2.930 / +2.805 / +2.692 |
| 3 May 12:39:41 | +0.519 / −0.440 / −0.382 | −1.523 / −1.519 / −1.569 | +0.530 / +0.337 / ≈0 |

On 2 May the 255 m run captured a similar crest speed but maintained positive radial velocity downwind. On 3 May the observed crest exceeded the cutoff by only 0.019 m/s. Sampling one hour earlier recovers the crest direction but misses the negative lee magnitudes. These are radial sign changes with limited spatial support. They cannot by themselves establish a closed circulation.

## Scalar wind at 10 m

On the same 18 ending hours, WFJ speed MAE was 1.072 for I509, 1.176 for I255, 1.165 for HICAR 250 and 0.898 for MLWind 250 with nearby stations withheld. At ARO the corresponding values were 0.703, 0.552, 1.022 and 0.282. I255 underpredicted WFJ by 1.136 on average. These are two different station contexts, not an independent regional benchmark.

On common 250 m LV95 footprints the 2 May mean scalar speed at the central ridge bin was 2.075, 2.500, 2.423 and 1.953 in the same order. On 3 May it was 1.883, 1.946, 1.610 and 1.966. There is no observed 10 m speed transect. These diagnostics cannot establish a reversal.

## Experimental design

Each morning starts independently from the [experiment 780 archive](README.md) at 00 UTC with the original first guess, snow increment, parent CombiPrecip, reconstructed hourly lateral frames and time-dependent sea fields. This is a daily replay. HICAR used continuous hourly forcing and a different model, terrain treatment and integration. Neither a model difference nor a grid difference isolates the effect of flow resolution in general.

All ICON runs use the archived binary (`3c8313fb80c0ce723b552b31485bc356791ee946-dirty`, see [control hashes](README.md)), six Balfrin nodes, 24 GPU workers plus two output ranks and one prefetch rank, one cell block per worker (`nproma=50688`, `nproma_sub=12288`). The [parent pilot](nest255.md) explains this layout. Each child is initialized online and receives one-way boundary updates. No child receives direct radar nudging. The 80-level vertical grid, 20 m lowest layer, turbulence and radiation inherit 780. The physics steps are 10, 5, 2.5 and 1.25 s with five dynamics substeps. D02, D03 and D04 activate at 00:30, 01:00 and 01:30 UTC respectively. D04 has 10.5 and 6.5 hours before the saved windows. Spin-up time is available but no equilibrium assumption is needed for the comparison.

The two configurations differ in the maximum lateral nudging coefficient and number of domains. **I509 and I255** use the original `nudge_max_coeff=0.075`. **R509, R255 and R127** use 0.02 on all grids. Compare R127 with R255 for refinement under the same forcing, and R255 with I255 for sensitivity to the setup. In particular, R127 versus I255 combines two changes. The weaker setting influences D01 too, so these cannot reproduce production byte for byte.

### Why the extra control matters

| Two-hour test on 2 May | Coordinator | Stage / GPU | Outcome |
|---|---|---|---|
| Square, inherited settings | `ab96f30` | 6013100 / 6013135 | Pressure overflow on D04 step 790, horizontal CFL violation near 10.21° E, 46.58° N. ICON returned success. Rejected by 6013136. |
| D04 local terrain smoothing threshold 80 m | `df57940` | 6013157 / 6013158 | Same location, overflow on step 720. |
| Circular 32 km radius, 200,968 cells | `488a67e` | 6013272 / 6013274 | Overflow on step 946, first horizontal CFL violation near 10.12° E, 46.69° N. |
| Seven dynamics substeps | `552390d` | 6013403 / 6013404 | Pressure again rose rapidly. Horizontal CFL failure. |
| 6 s parent physics step | `6cdd26f` | 6013451 / 6013452 | D03 already unstable before D04 activation. |
| Square, original steps, relaxation 0.02 | `6cdd26f` | 6013542 / 6013544 (three domains), 6013543 prepares the long runs. D04 pilot 6013524 / 6013527 | D04 pressure tendency peaked at 7.428 Pa/s, fell to 0.026 after 10 min and ended at 0.024. All 21 fields validated at 01:40, 01:50 and 02:00 (6013530). |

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

The full windows were staged by 6013543 at `6cdd26f`. **Only the 127 m activation pilot has been validated so far.** Jobs 6013552 and 6013557 target `nest127/relax02` and `nest127/relax03`. The dependent child and parent checks are 6013553–6013556 and 6013558–6013561. Hold the R series out of the results until validation.

Use [the D03 staging recipe](nest255.md#repeating-the-pilot) with `--single-block --afternoon`. For R append `--d04 "$fine" --relax 0.02`. For 3 May add `--day 3 --sea03 "$fine"`, where `fine=/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d04-bdae3633`. Check the bundle's READY marker and SHA256SUMS. Submit [run.sbatch](run.sbatch) with six nodes, 27 tasks and at most five per node. For each day run `check_child.py RUN --extract d02.npz`, then use `--inner` for D03 and `--fine` for D04 with separate output names. The checks and map extracts run on CPU compute nodes.

### Map comparisons

The [viewer](window_maps.html) pairs ICON 1,018 / 509 / 255 / 127 m with HICAR and MLWind 1,000 / 500 / 250 / 100 m. A 50 m detail option changes the last two rows. The 200 m grid is omitted. Each slider selects one of nine one-hour intervals. All panels use the same UTC interval, location and speed scale. Cells retain their actual geometry and grid origin. Nominal spacing does not imply equal spatial support.

- **HICAR**. For the new 1 km and 500 m integrations use `c6f60ac` with `DX_M=1000` or `500`, `EXTENT_KM=32 START_DAY=02 END_HOUR=41 PASSES=6 COLUMN_MODE=original`. First qualify two hours (preparation 6013664, 6013665 and runs 6013666, 6013667, each 25 times). Full [preparation](../prepare.sbatch) used 16 CPUs and `PARALLEL_HOURS=4` (6013698, 6013703). [Runs](../simulate.sbatch) 6013699 and 6013706 took 149 and 189 s on four GPUs each, 0.376 GPU hours together. Both produced all 493 times. The 600 m Sx search has no neighbours at 1 km and only four cardinal neighbours at 500 m. At 1 km Sx is zero. The influence of terrain shelter therefore changes with spacing.
- **MLWind**. Run [ml_map.py](../ml_map.py) with the frozen production checkpoint and `--windows` for each target spacing, using the original buffered inputs (6011531), OWS `ec7c312` and the same full and withheld contexts. The original grids use `d746950`, the new coarse grids `c6f60ac`. Reuse the original meteorological drivers with nearest 50 m terrain and area-averaged 50 m Sx. Only the full 250 m product is delivered operationally in this comparison. Other resolutions are exploratory inference with the same model. The full 250 m reconstruction had 0.048 m/s MAE against delivered values, which are displayed directly.
- **Hourly extracts**. Run [snapshot_inputs.sbatch](../snapshot_inputs.sbatch) with `KIND=windows` (6013616 at `d746950`, then 6013707 at `dc62276` with `MAP_RUNS='{"1000":6013699,"500":6013706}'`). [map_icon.py](map_icon.py) at `b5fb2a1` (6013623, 6013624) retains native triangles within a 25 km disk. Each hour uses seven ten-minute parent or thirteen five-minute child samples. Matched extractions 6013627 and 6013628 depend on the long R runs.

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

For matched runs write a separate output folder, use `--domains 2 3 4 --matched`, and add `R{day}` maps and `--relaxed 2 3` to the viewer, pointing `--figures` at the new plot folder. The builder checks grid geometry, time axes, overlap with the earlier snapshots and hourly speeds against the independent child extracts.

**Data attribution.** [ERA5, Copernicus Climate Change Service](https://doi.org/10.24381/cds.143582cf), via the suite's local C2SM/DKRZ subset. Used the `ecmwf-weather` and `ecmwf-cds-ads` skills. No ECMWF MCP, CDS API or Earth Data Hub calls. Contains modified Copernicus Climate Change Service information 2022. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
