# Gaudergrat with the valley speed correction switched off

**2 May 00 UTC to 3 May 17 UTC, 2022 · 32 × 32 km · 200 m HICAR**

**Removing TPI damping nearly doubles daytime valley wind. It improves Davos consistently, overshoots at the northern valley mast and leaves the lidar discrepancy essentially unchanged.** Keep directional Sx on and thermal winds off for the next valley test. Test weaker damping and the forcing extrapolation separately before considering a general change.

## Valley response

For 2 May 14–15 UTC, the 20 km² valley mean entering the terrain step was 3.93 m/s in both runs. With damping on, the first-level mean fell to 1.96 m/s. With damping off it stayed at 3.93 m/s. Projection gave 1.99 and 3.92 m/s respectively. The final hourly 10 m means were 1.99 and 3.90 m/s. At the original point 6 km north of Gaudergrat the corresponding values were 2.00 and 3.91 m/s. There is no mast at that exact point.

| Valley measure, m/s | TPI on | TPI off | REA-L 10 m |
|---|---:|---:|---:|
| Along valley, 2 May 14–15 UTC | 1.95 | 3.82 | 4.58 |
| Absolute cross-valley, same hour | 0.31 | 0.60 | 0.85 |
| Mean speed, 09–17 UTC both days | 1.28 | 2.50 | 3.11 |
| Signed along valley, same 16 hours | 1.00 | 1.99 | 2.27 |
| Absolute cross-valley, same 16 hours | 0.41 | 0.75 | 1.08 |
| Mean speed, all 41 hours | 0.81 | 1.57 | 1.85 |

### Hourly station verification

Mean speeds and mean absolute errors (MAE) in m/s over the same 16 daytime hours. All 41 hours and the other 25 hours are also scored in Station-scores.csv.

| Site and mast | Measured | Mean on | Mean off | MAE on | MAE off |
|---|---:|---:|---:|---:|---:|
| MMSAS, 6 m inside the valley | 2.46 | 1.70 | 3.26 | 0.87 | 1.10 |
| DAV, 15 m in Davos | 2.76 | 0.98 | 1.94 | 1.78 | 0.84 |
| GRDAP, 2 m | 1.13 | 0.87 | 1.70 | 0.38 | 0.71 |
| SRS, 10 m, boundary blend | 3.71 | 2.13 | 4.34 | 1.63 | 1.14 |
| WFJ, 10 m on high ground | 2.70 | 2.37 | 2.37 | 1.00 | 1.00 |

DAV speed improved in 16 of 16 hours and mean vector error fell from 1.94 to 1.63 m/s. At MMSAS the two runs each won eight hours. Removing damping gave larger misses on 2 May, including 5.39 m/s at 14–15 UTC against 3.20 measured and 2.80 with damping. SRS lies in the lateral blend with terrain about 162 m too high. Its daytime speed gain did not extend to the full-period vector error, which increased from 1.29 to 1.46 m/s. The two stations where speed errors grew have lower masts than the 10 m diagnostic, which limits how strongly we can attribute those biases to the wind scheme.

## Cross-ridge observations

| Flow toward | Scans | Observed drop | TPI on | TPI off | Drop MAE on → off |
|---|---:|---:|---:|---:|---:|
| SE, 2 May | 12 | +0.575 | −0.125 | −0.129 | 0.862 → 0.865 |
| NW, 3 May | 5 | +0.247 | +0.012 | +0.010 | 0.372 → 0.374 |

Values are in m/s. On 2 May the observed mean radial wind weakened from 1.52 at the crest to 0.94 in the lee. With damping off HICAR went from 2.18 to 2.31. Nine observed crossings weakened versus one in either simulation. On 3 May both runs had the opposite crest sign in all five crossings. The apparent small positive drop cannot be read as successful sheltering. Neither run reproduced the two observed reversal candidates. Changing the clock by one hour left the difference in drop MAE below 0.003 m/s in both directions.

The crest interpolation cells were 62–135 m above their 4 km terrain mean. Even the two flanks 270 m away had no interpolation cell more than 1 m below that mean. Staggering and projection can still transmit changes. Over 42 target times, the mean first-level vector change at the terrain step was 0.002 m/s across the crest cells and 0.002–0.014 m/s on the flanks. The 10 m scalar crest-minus-lee contrast changed by less than 0.001 m/s in either direction. For diagnosing lee sheltering, prioritize the southeastward case where the simulated crest sign agreed in 11 of 12 scans. The northwestward case first needs a flow-direction diagnosis.

## Experiment

Two cold starts used the same executable, REA-L fields, static terrain, 80 levels, six solver passes, alpha 1, 500 m wind smoothing and 600 m directional Sx. Thermal winds stayed off. Only the second run set `HICAR_DISABLE_TPI_FACTOR=1`. This bypasses the multiplier applied to wind components where terrain is below the 4 km neighbourhood mean. The model keeps the topographic position index (TPI) available for the Sx search. Production settings are unchanged.

The valley mask contains 500 contiguous cells at or below 1,100 m north of Gaudergrat, outside the lateral blend. At 490 cells every adjacent wind face reaches the 0.5 lower bound on the first level when TPI damping is active. We average hourly scalar speeds and project the hourly mean vector onto the fixed east-southeast valley axis. REA-L is a model reference. Hourly station comparisons use the closest 10 m model wind and the recorded mast height without adjustment. See [the valley diagnosis](valley.md) for the mask, aggregation and station sources.

We project the simulated winds onto the actual [SLF lidar](https://doi.org/10.16904/envidat.481) beams at their recorded heights and times. The observed upper flow orients each of seven 90 m bins. A positive crest-minus-lee value means the signed radial component decreases from the crest to 270 m downwind. The scans sample different heights above ground. Median clearance is 36 m at the crest and 121–142 m on the flanks. The model-only 10 m profiles in Heights.csv address a different question. Each direction occurs on just one day.

The control reproduced all saved 10 m components, first-level traces and targets of run 6011554 exactly. Each run produced 493 five-minute states, a validated final restart and 42 projection checks. Maximum relative residuals were 7.49 × 10⁻⁶ (on) and 8.71 × 10⁻⁶ (off).

## Reproduction

Coordinator `8b6ce0bfbaf1e192038072b9a4176752443b2851`, diagnostic HICAR `e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d`, release build 6011623. Pilot runs 6011633/34 and check 6011635 preceded 6011637 (on) and 6011638 (off). Use simulate.sbatch with DX_M=200, EXTENT_KM=32, PASSES=6 and COLUMN_MODE=tpi-on or tpi-off. Paired reduction 6011639 and core reductions 6011640/41 produce the two run-ID pairs of arrays. From the working directory of the earlier valley diagnosis, with the full run and core archives staged as tpi/{run,core}-JOB.npz, run

```sh
python "$S/tpi_report.py" tpi/out "$STUDY" tpi 6011637 6011638
python "$S/tpi_ground.py" tpi/out tpi 6011637 6011638
python "$S/tpi_plot.py" tpi/out tpi 6011637 6011638
python "$S/tpi_viewer.py" tpi/out tpi 6011637 6011638
```

S denotes the case source directory and STUDY the earlier Gaudergrat results including episodes.csv and matched/events.csv. Ridge-ground.csv summarizes the magnitude of the first-level vector change across all 42 target times and distinct interpolation cells for each fixed geographic bin. Its positive axis points northwest regardless of flow. Sensitivity.csv includes a one-hour clock shift and alternative observation operators. Positive gain means smaller absolute error with damping off.
