# Where the valley wind weakens

**Gaudergrat, 2–3 May 2022** · 32 × 32 km · 200 m · 41 hours from 00 UTC

The 4 km topographic position index (TPI) correction halves the control wind across most of the selected valley. Vertical extrapolation in the forcing preparation removes additional wind in deep cells. The projection changes valley-mean speed only slightly. Keep the thermal option off for now. Its stock GPU path has no measurable effect here. With explicit memory transfers the scheme adds excessive cross-valley flow.

## The signal in the screenshot

Use 2 May 14–15 UTC. P lies 6 km north of Gaudergrat. The corridor is the contiguous area below or at 1,100 m within 2–8 km north and ±8 km east containing P. All 500 cells (20 km²) are outside the boundary blend. The original screenshot included 50 m and 200 m runs. This experiment uses only 200 m. The 200 m control reproduces all four archived 200 m speed snapshots to within 0.000001 m/s.

| Stage, m/s | P | Corridor |
|---|---:|---:|
| REA-L 10 m, separate reference | 6.33 | 4.70 |
| Native lowest level, nearest cell | 6.32 | 4.72 |
| Horizontal interpolation | 5.63 | 4.71 |
| Vertical remapping into forcing | 3.13 | 3.85 |
| HICAR base after interpolation, smoothing and rotation | 3.97 | 3.93 |
| Directional shelter and TPI applied | 1.98 | 1.96 |
| After conservation projection | 2.01 | 1.99 |
| First mass level, five-minute sampling | 2.01 | 1.99 |
| Final 10 m diagnostic, five-minute sampling | 2.00 | 1.99 |

Inputs and target stages use averages of the two hourly endpoint speeds. Surface means use trapezoidal integration over 13 HICAR or seven REA-L instants. The native atmospheric archive covers 14 endpoints, giving 12 complete pairs. The remaining stages and station comparisons cover 41 hours. Native values are sampled at the nearest cell to each HICAR grid centre. The prepared wind is relative to earth and the subsequent model components follow local grid axes.

At P the horizontally remapped ground is 988.36 m and the HICAR ground is 866.34 m. The target centre is 121.94 m below the lowest remapped source centre. The eastward shear between the two bottom levels exceeds the 0.02 s⁻¹ limit at both times. The extrapolation therefore removes 2.44 m/s from U. Replaying the original interpolation reproduces both components within 0.0001 m/s at P, MMSAS and DAV. At MMSAS the terrain mismatch is only 8 m.

The TPI term multiplies each wind face by a factor bounded below at 0.5. At the first level, terrain at least 100 m below the 4 km neighbourhood mean reaches that limit with the configured 200 m scale. For 490 of the 500 cells, every adjacent wind face has that factor. In these cells the mean speed before the terrain step is 3.907 m/s. Undoing the last multiplication gives 3.907 m/s after directional Sx, and the result including TPI is 1.954 m/s. A full rerun without TPI could change the subsequent atmospheric state.

## Does the thermal correction help?

The normal switch alone produced exactly the same recorded targets, first-level winds and full-domain 10 m arrays as the control. The slope-flow routine operates on the host. This release uses separate device memory. A diagnostic branch explicitly refreshes host inputs and transfers the modified U/V targets back. Both thermal cases used the same namelist apart from paths. The transfer experiment tests the existing parameterization, including its 6 m/s bound. It is experimental.

| Corridor mean at 14–15 UTC, m/s | REA-L 10 m | Control | With transfers |
|---|---:|---:|---:|
| Scalar speed | 4.70 | 1.99 | 5.24 |
| Signed along-valley component | 4.58 | 1.95 | 2.40 |
| Absolute cross-valley component | 0.85 | 0.31 | 4.23 |

The terrain-defined axis points east-southeast (unit vector 0.9375 east, −0.3480 north). Project each cell’s hourly mean vector on this fixed axis and its normal, then take the spatial mean, using absolute values across the valley. The axis approximates a curved channel. REA-L supplies a model comparison, not observations over the area. Across 16 daytime hours the absolute cross-valley component increases from 0.41 to 3.59 m/s and the signed along-valley component from 1.00 to 1.33 m/s.

## Station check

Daytime mean absolute speed errors use 09–17 UTC on both days, 16 matched hours per station. The 41-hour scores and remaining hours are reported separately in Scores.csv. All model predictions refer to 10 m. The mast heights, local exposures and grid elevations limit interpretation.

| Station | Mast | Control MAE | With transfers MAE |
|---|---:|---:|---:|
| MMSAS, northern valley | 6 m | 0.87 | 3.26 |
| DAV, Davos | 15 m | 1.78 | 0.74 |
| GRDAP | 2 m | 0.38 | 2.45 |
| SRS, boundary blend | 10 m | 1.63 | 2.26 |
| WFJ, high terrain | 10 m | 1.00 | 0.96 |

At DAV the speed error decreases, but the mean length of the horizontal vector error increases from 1.94 to 2.06 m/s. At SRS it increases from 2.21 to 4.39 m/s and at WFJ from 1.91 to 2.02 m/s. The SRS model elevation is about 162 m above the instrument site. No height correction was applied. There is no 10 m reference mast directly at P.

Source observations are [MeteoSwiss SwissMetNet](https://opendatadocs.meteoswiss.ch/a-data-groundbased/a1-automatic-weather-stations) ten-minute wind speed and direction at [DAV](https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/dav/ogd-smn_dav_t_historical_2020-2029.csv), [SRS](https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/srs/ogd-smn_srs_t_historical_2020-2029.csv) and [WFJ](https://data.geo.admin.ch/ch.meteoschweiz.ogd-smn/wfj/ogd-smn_wfj_t_historical_2020-2029.csv), and hourly SEK WmeanH observations at MMSAS and GRDAP. The three overlapping hourly speed series agree with the station archive to rounding. HICAR did not use these as local conditioning data. REA-L may have assimilated observations.

## Reproduction and next test

HICAR diagnostic commit 09350c3c on 0294a983, release build 6011541. Coordinator 0b66bbe. Full jobs 6011554 (control), 6011555 (explicit transfers), 6011556 (stock thermal). Each passed 42 projection checks, 493 output times and terminal restart validation. Maximum relative conservation residuals were 7.49 × 10⁻⁶, 2.24 × 10⁻⁶ and 7.49 × 10⁻⁶ against a 2 × 10⁻⁵ limit. The largest absolute component discrepancy between projected target and actual hourly first-level state in the interior was under 0.00017 m/s. Analysis through d9f7385. The case README contains input sources and commands.

The [paired TPI rerun](tpi.md) retained directional Sx and kept thermal winds off. Removing the multiplier improved Davos and overpredicted the strongest winds at MMSAS. The crest-to-lee contrast barely changed. Test the below-ground extrapolation independently. No production configuration was changed.
