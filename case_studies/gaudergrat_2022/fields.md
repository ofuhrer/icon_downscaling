# Why the Gaudergrat wind maps disagree

**HICAR's terrain damping explains most of its ridge–valley contrast, but removing it is a poor general fix.** In all 18 hours, the original HICAR puts stronger wind on high ground while ICON and MLWind put stronger wind in depressions. Turning off the topographic position index (TPI) speed multiplier nearly doubles northern valley wind and brings the maps closer together. It helps at Davos, overshoots at two lower masts and barely changes flow direction.

In the explorer, select **Valley** and **2 May 15–16 UTC**. Compare **HICAR TPI → On · paired**, **Off**, then **Off − on**. The signed change is confined to the HICAR row. Click near the valley floor to pin all twelve values. Switch to **Ridge** for the contrasting response above Gaudergrat.

## Timing, placement and scale

The two cases span **2 May 12–21 UTC and 3 May 08–17 UTC**, nine consecutive hourly means each. Compare hourly scalar wind at 10 m over the same 16 × 16 km interior. Start with the original HICAR control for the cross-model comparison. Use the matched controls below to isolate the TPI multiplier. All speeds and errors are in m/s.

| Experiment | Mean | Low terrain | High terrain | Northern valley | Spatial SD | Adjacent contrast |
|---|---:|---:|---:|---:|---:|---:|
| ICON 127 | 2.40 | 2.65 | 2.15 | 2.95 | 0.85 | 0.26 |
| HICAR 100 | 1.49 | 0.99 | 1.93 | 1.10 | 0.79 | 0.22 |
| MLWind 100 full | 2.03 | 2.18 | 1.90 | 2.49 | 0.30 | 0.10 |
| MLWind 100 withheld | 2.12 | 2.32 | 1.96 | 2.72 | 0.34 | 0.11 |

**The location of faster wind reverses between models.** The mean over high terrain exceeds that over low terrain in all 18 HICAR hours and in none of the ICON or MLWind hours. The sign persists using thresholds of 50, 100, 150 or 200 m. Some hourly differences are near zero. The separation is strongest in the northern valley. On 2 May its nine-hour mean is 3.00 in ICON, 1.24 in HICAR and 2.61 in full MLWind. On 3 May the means are 2.90, 0.96 and 2.37. The fixed valley mask contains the point 6 km north of Gaudergrat. There is no reference mast at that point.

| Pair | Timing | Hourly maps | 1 km blocks | Within blocks | Shared fastest tenth |
|---|---:|---:|---:|---:|---:|
| ICON 127 / HICAR 100 | 0.95 | 0.22 | 0.22 | 0.21 | 20% |
| ICON 127 / full MLWind 100 | 0.93 | 0.33 | 0.44 | 0.04 | 28% |
| ICON 127 / withheld MLWind 100 | 0.92 | 0.39 | 0.50 | 0.07 | 31% |
| HICAR 100 / full MLWind 100 | 0.97 | 0.05 | 0.08 | −0.05 | 13% |

The spatial averages rise and fall together. On 2 May, for example, ICON peaks at 3.75 during 14–15 UTC and falls to 1.05 by 20–21 UTC. Full MLWind goes from 2.49 to 1.71. The mean absolute change between successive hours at the same cell is 0.64 in ICON, 0.39 in HICAR and 0.15 in full MLWind on 2 May. The corresponding changes are 0.60, 0.46 and 0.19 on 3 May. MLWind has lower spatial and temporal variability. It shares more of ICON’s broad valley pattern but almost none of the departures from the local 1 km mean on 3 May (r = 0.002). HICAR shares more of those departures on both days. This describes agreement between model fields. It does not establish which small features occurred.

**Resolution affects ICON most.** With the footprint held fixed, the last matched refinement changes ICON by 0.439 on average (255 → 127 m), HICAR by 0.141 and full MLWind by 0.057 (250 → 100 m). Corresponding spatial correlations are 0.78, 0.96 and 0.93. From 100 to 50 m the mean absolute changes are 0.057 for HICAR and 0.017 for MLWind. HICAR 50 also changes the solver. Differences below the comparison footprint can cancel. Finer MLWind predictions evaluate the same frozen statistical model, with no new observations. The 0.333 mean absolute difference between original and matched ICON at 255 m shows why restart and nudging choices matter.

## What changes when the TPI multiplier is off?

The matched pairs isolate the speed reduction HICAR applies in topographic depressions. TPI means topographic position index. In the table, the on and off results use the same solver settings at each resolution. The ICON partner in each row is the matched grid with the nearest spacing.

| HICAR | Northern valley on → off | ICON valley | Map r with ICON on → off | Mean absolute difference from ICON on → off |
|---|---:|---:|---:|---:|
| 1 km | 1.31 → 2.46 | 2.63 | 0.54 → 0.75 | 0.84 → 0.48 |
| 500 m | 1.17 → 2.27 | 2.76 | 0.20 → 0.40 | 1.07 → 0.77 |
| 250 m | 1.12 → 2.19 | 3.07 | 0.26 → 0.48 | 1.12 → 0.78 |
| 100 m | 1.10 → 2.14 | 2.95 | 0.22 → 0.44 | 1.12 → 0.81 |

**The largest change is where the model consistently puts fast wind.** At 100 m, low terrain rises from 0.99 to 1.90, high terrain from 1.93 to 1.94. The high-minus-low contrast shrinks from +0.94 to +0.05. High ground is faster in nine of 18 hours with damping off. Correlation with ICON improves in every hour at every paired spacing. For the 100 m comparison, correlation of the two 18-hour mean maps rises from 0.15 to 0.59 while correlation between the two area-mean time series stays at 0.95. The share of ICON’s fastest tenth also in HICAR’s fastest tenth increases from 20% to 30%.

Full MLWind and HICAR agree more on the 1 km block means (r from 0.08 to 0.41) but still disagree on variation within those blocks (−0.05 to −0.09). Turning the multiplier off closes 57% of the original mean speed gap with ICON in the northern valley. The remaining gap is larger on 3 May (1.87 versus 2.90) than on 2 May (2.41 versus 3.00). The earlier [200 m process analysis](valley.md) also found that vertical remapping weakens the incoming wind in deep terrain. The new runs do not isolate that mechanism.

The ten-pass 100 m control differs from the original six-pass maps by only 0.00014 on average across the full grid, but the largest single cell-hour difference is 0.395. The viewer keeps both controls. **Off − on** always uses the ten-pass pair at 100 m.

## Station speeds and flow direction

| Site | Mast | Observed mean | ICON 127 MAE | HICAR 100 on → off MAE | MLWind 100 full / withheld MAE |
|---|---:|---:|---:|---:|---:|
| Davos | 15 m | 2.37 | 1.15 | 1.61 → 0.88 | 0.56 / 0.70 |
| MMSAS | 6 m | 2.15 | 1.45 | 0.81 → 0.99 | 0.60 / 1.07 |
| GRDAP | 2 m | 0.97 | 2.16 | 0.37 → 0.47 | 1.00 / 1.24 |
| Weissfluhjoch | 10 m | 2.98 | 1.18 | 1.15 → 1.15 | 0.62 / 0.88 |
| Arosa | 10 m | 1.98 | 0.47 | 0.98 → 0.96 | 0.25 / 0.28 |
| SRS | 10 m | 3.08 | 0.84 | 1.29 → 1.17 | 0.51 / 0.49 |

MAE is mean absolute error over 18 hours. Davos improves in every hour at 100 m, though the off mean is still only 1.50. MMSAS improves in 11 hours but has several larger overshoots. For example, **2 May 15–16 UTC** gives 2.00 observed, 2.57 on and 4.94 off. At 100 m, dropping any single hour leaves the MAE change negative at Davos and positive at MMSAS and GRDAP. The same three stations show those signs in the full sample at all four resolutions. Most of the deterioration at the lower masts occurs on 2 May.

All three of those instruments differ in height from the 10 m model diagnostic. Arosa is near the lateral blend and SRS is inside it. The cleanest interior 10 m check, Weissfluhjoch, barely responds. A closer match to ICON or MLWind cannot substitute for this evidence.

**Speed and vector error tell different stories.** At Davos the mean magnitude of the horizontal vector error drops only from 1.73 to 1.64, compared with 2.57 for ICON. On 2 May it falls from 1.54 to 1.22. On 3 May it rises from 1.91 to 2.05 even as speed MAE falls from 1.57 to 1.00. At Weissfluhjoch it stays near 1.77 in HICAR, against 2.18 in ICON.

For the 250 m comparison squares, average the horizontal vector components in time and area, correcting for local grid convergence in HICAR. Require a vector magnitude of at least 1 m/s in ICON 127 and both HICAR 100 runs so the samples stay identical. This retains 48.8% of cell-hours. The median angle between the two HICAR winds is **0.71°**. Relative to ICON it goes from 17.9° to 17.4°. Using thresholds of 0.5 and 2 m/s gives median on/off angles of 0.93° and 0.42°. The multiplier changes speed much more than it changes direction.

## The ridge is a different problem

Project the 3D wind onto the [actual lidar beams](rea780/lidar.md) at scan time, with positive velocity along the observed upper flow. Compare the seven 90 m bins at 2,306 m above sea level. The signed drop is the crest velocity minus the velocity 270 m downwind. The 12 scans on 2 May and five on 3 May span only seven and three distinct hours. The 100 m and 250 m on/off pairs are sampled separately on matching gates within each pair.

| Flow | Observed drop | ICON 127 drop | HICAR 100 drop on → off | HICAR 100 profile MAE on → off | HICAR 250 profile MAE on → off |
|---|---:|---:|---:|---:|---:|
| 2 May toward SE | +0.575 | +0.504 | −0.103 → −0.107 | 1.172 → 1.168 | 1.159 → 1.155 |
| 3 May toward NW | +0.247 | +0.250 | −0.005 → −0.008 | 1.926 → 1.925 | 1.934 → 1.933 |

**Neither HICAR pair captures either reversal candidate.** On 2 May at 16:39 UTC the lidar goes from +1.30 to −0.37 while HICAR 100 off goes from +2.71 to +2.76. In 11 of 12 scans the crest sign agrees with the lidar, but HICAR misses the typical lee slowdown. In contrast, on 3 May all five HICAR crest signs disagree in both configurations. ICON 127 gets only one of five right that day. Its nearly correct mean drop reflects stronger flow in the opposite direction. The terrain multiplier is weak near the crest, as the [earlier trace](tpi.md) showed. Changing valley speed alone has little leverage here.

## Next experiments

1. **Test one intermediate setting at 250 m.** Retain 25% of the already clipped reduction. If the original multiplier is f, use 1 − 0.25 × (1 − f). The strongest reduction becomes 12.5% instead of 50%. Apply it before projection in a real rerun. Keep Sx, thermal settings and forcing fixed. Use the same 18 hours as a screen, then require comparable-height valley observations on additional days before changing defaults. Check both speed and vector errors. A trial that helps at Davos but still overshoots at MMSAS should trigger a height and exposure check.
2. **Separate the forcing effect.** Hold damping fixed and vary only the extrapolation into valleys below the parent model terrain. Save winds before and after vertical remapping. Measure the residual valley bias and along-valley flow, especially on 3 May.
3. **Diagnose the approaching wind before changing ridge physics.** For 3 May compare direction and timing upstream and at the upper lidar reference. For 2 May select scans with the correct upstream direction and test the crest-to-lee change on those scans. More horizontal resolution alone has not recovered either reversal candidate.

## How to interpret the numbers

- **Common ground.** Intersect native ICON triangles, HICAR squares and transformed LV95 MLWind cells with 4,096 squares of side 250 m in the local azimuthal equidistant projection. Check unit coverage for every square. Average scalar speeds with area weights. The viewer shows native cells. Sample each mast from its containing native cell. Hourly means integrate 13 five-minute model states with half weight at the endpoints. MLWind and SEK use the corresponding hourly records.
- **Terrain.** Low and high mean at least 100 m below or above the surrounding 4 km disk, calculated on one 50 m terrain field and averaged onto the common grid. These classes cover 100.875 and 87.5625 km². They are descriptors, independent of each run’s internal correction. The separate [northern valley](valley.md) follows the same 500 connected 200 m cells at or below 1,100 m in all comparisons. Spatial SD is the mean of the 18 map standard deviations. Adjacent contrast averages absolute differences across horizontal and vertical neighbours.
- **Correlations.** Timing is Pearson r between 18 domain means. The next three columns average 18 spatial Pearson correlations, first over the common grid, then over 256 block means, then over each cell’s departure from its own block mean. The final column is the fraction of one top decile shared by the other, approximately 10% under random placement. Hours and nearby cells are dependent. These are descriptive results for two episodes.
- **Dependence.** [Matched ICON](rea780/lidar.md) starts afresh each day, with a restart and 0.02 maximum nudging. HICAR runs continuously from 2 May 00 UTC. For MLWind only full-network 250 m is the delivered field. Withholding removes 11 local conditioning sites, including ARO, GRDAP and MMSAS. SRS remains. DAV and WFJ are absent from the conditioning network. Both dates were in training. Do not infer independent predictive skill from this ranking. MLWind supplies scalar wind only.
- **Observations.** Use the [SLF scans from Reynolds et al.](https://doi.org/10.16904/envidat.481) and [station sources](valley.md#station-check). These are distinct tests. The lidar samples signed radial flow above the surface. The mast comparison uses hourly scalar observations without a height adjustment. The vector check averages six ten-minute SwissMetNet vectors per hour at WFJ and DAV. The initial and boundary analyses may already contain station information.

## Experiment and reproduction

The [previous 200 m test](tpi.md) motivated this experiment. Its daytime scores use a different set of hours. The four matched pairs here all use the same 18 hourly windows. No 200 m panel is included.

Keep HICAR at 80 levels over a 32 km square, with alpha 1, 500 m wind smoothing, 1 km SLEVE radius, 600 m directional sheltering (Sx), thermal winds off and the original hourly REA-L forcing. The TPI speed multiplier can halve first-level winds in depressions relative to the 4 km neighbourhood. It tapers with height. The off run sets `HICAR_DISABLE_TPI_FACTOR=1` before projection. TPI remains available to Sx. At 1 km the 600 m search has no neighbours. These are full reruns. The 50 m detail uses the [separate column solver](pilot.md) and has no off experiment.

Release build 6011623 from HICAR `e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d` adds diagnostics and the switch to the pinned `0294a983bcd7077d8f5ca605cce19d2755deed83`. Original HICAR jobs by decreasing spacing are 6013699, 6013706, 6011061, 6011065 and 6011202 (50 m build b49efa95). Use the [case preparation](README.md) and [matched ICON and MLWind inputs](rea780/lidar.md). Set `EXTENT_KM=32 START_DAY=02 END_HOUR=41`, `DX_M` and `PASSES` from the table, and `COLUMN_MODE=tpi-on` or `tpi-off` in simulate.sbatch.

| Spacing | Passes | On | Off | Pair reduction | Maximum relative residual, on / off |
|---|---:|---:|---:|---:|---:|
| 1 km | 6 | 6016347 | 6016362 | 6016365 | 1.28 / 1.38 × 10⁻⁶ |
| 500 m | 6 | 6016344 | 6016360 | 6016363 | 2.37 / 2.66 × 10⁻⁶ |
| 250 m | 6 | 6016341 | 6016359 | 6016361 | 5.50 / 6.29 × 10⁻⁶ |
| 100 m | 10 | 6016371 | 6016370 | 6016372 | 1.56 / 1.85 × 10⁻⁵ |

Coordinator `047bbf1c16bade3d909b099b3500f447e565ee37` for six passes, reduction `6a4553c3bdaa7699e3e5fe6e84ce654b0ca63a45`. Ten passes and the extra six-pass check use `f5e3f114d2266e7374f523b40af775743f30b42c`. Pilot 6016335/36 with check 6016337 at 250 m passed. The 100 m off run 6016339 failed initialization at 2.0586 × 10⁻⁵. The ten-pass pilot 6016366 passed at 1.8472 × 10⁻⁵ maximum. Six-pass 6016338 (check 6016399) and all coarser controls reproduce the corresponding original hourly speeds exactly. Four GPUs per job, 3.49 allocated GPU-hours for the eight paired runs and 4.82 including pilots, the failed start and the extra control.

Use `tpi_windows.py ROOT DX_M 41 ON_ID OFF_ID OUTPUT` on a CPU node. Each accepted job has a terminal restart, 493 consecutive five-minute records and 42 checks against the unchanged 2 × 10⁻⁵ conservation limit. The two runs in each pair have identical winds entering the terrain step. Copy the validated on/off directories under `fields/pair`. For the lidar use compact.sbatch extractions 6016367 (250 m off), 6016378/79 (100 m on/off) as `fields/core-RUN_ID.npz` plus the existing 250 m control. Validate central speeds against the paired files. Local analysis from `5b10c4e2cee9e2a419f5cb8838b1e21b9c0dd625` uses a private working directory with windows, snapshots, valley, icon and the baseline extracts.

```bash
# From that directory, with GG pointing at the Gaudergrat case source
python3 "$GG/field_compare.py" . fields --pair fields/pair
python3 "$GG/field_summary.py" fields
python3 "$GG/field_vectors.py" . fields
MPLBACKEND=Agg python3 "$GG/field_figures.py" . fields
cd windows
PYTHONPATH="$GG" python3 -m rea780.window_maps trial/Explore.html --relaxed 2 3 --figures ../icon/matched --tpi ../fields
```

CSV names use R for matched ICON, I for original ICON, H for original HICAR, C and O for paired TPI on and off, M and W for full and withheld MLWind. Suffixes give metres. O200 is the previous diagnostic. Day 0 denotes both days. Hour labels in tables are UTC interval ends. In pairs.csv, diff is the second minus the first and mad is the mean absolute difference. In variance.csv, fixed, common_time and interaction split the total space-time variance into the time-mean pattern, the spatial mean series and the remaining variability.

### Web edition

For the [public explorer](https://ginko.ch/wind/gaudergrat.html), run the following from the same windows directory.

```bash
PYTHONPATH="$GG" python3 -m rea780.window_maps web/gaudergrat.html --web --relaxed 2 3 --tpi ../fields
```

The web build keeps all map choices and the model-only terrain figure. It excludes station and lidar charts and loads fine variants on demand. Serve over HTTP for testing. Follow the [annual atlas publication procedure](../../analysis/wind2020/viewer/README.md) for the shared wind directory. Verify the hashed gg-*.bin assets before replacing gaudergrat.html. Keep the annual data intact.
