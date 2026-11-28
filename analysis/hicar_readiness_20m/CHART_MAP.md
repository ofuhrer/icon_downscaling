# Chart map

The portable report is graphics-led in its normal rendered surface. Every
chart states its comparison, aggregation grain, units, and preferred direction
in the title, subtitle, axes, legend, or reference line. The quantity inventory
is the one intentional table because check/cross status is clearer than a
binary bar chart.

## Coverage and overview

- `quantity_coverage`: one check/cross row per SwissMetNet quantity, with
  separate HICAR and REA-L-CH1 columns.
- `rmse_skill_djf`, `rmse_skill_mam`, `rmse_skill_jja`, and
  `rmse_skill_son`: one signed horizontal panel per season, with nine or fewer
  clearly named meteorological quantities. The value is
  `(REA-L RMSE - HICAR RMSE) / (HICAR RMSE + REA-L RMSE)`; green/positive
  favors HICAR, red/negative favors REA-L-CH1, and the white zero line means
  equal RMSE.

## Native-unit score comparisons

- `temperature_rmse`, `humidity_rmse`, `pressure_rmse`,
  `precipitation_rmse`, `snow_rmse`, `wind_speed_rmse`,
  `wind_vector_rmse`, and `wind_direction_rmse`: grouped HICAR and REA-L-CH1
  equal-station network RMSE bars for the Winter, Spring, Summer, and Fall
  eight-day events. Each panel uses the quantity's native unit; lower is better.
- `error_rmse_*`: one signed RMSE-family panel for each of temperature,
  humidity, pressure, precipitation, global shortwave, snow height, and 10 m
  wind speed. Each contains total RMSE, RMS station bias, and centered RMSE for
  the four events (12 rows maximum).
- `error_mae_*`: a separate signed MAE panel for the same seven quantities,
  with one row per eight-day event. Green/positive favors HICAR; red/negative
  favors REA-L-CH1.

## Timing, variability, and radiation

- `correlation_skill_*`: one seasonal panel of HICAR minus REA-L median station
  correlation. Green and positive favors HICAR; zero means equal temporal
  association.
- `variability_skill_*`: one seasonal panel showing the reduction in absolute distance from the ideal
  model/observed standard-deviation ratio of one. Green and positive favors
  HICAR; red and negative favors REA-L-CH1.
- `shortwave_rmse`: grouped HICAR and REA-L-CH1 equal-station RMSE after
  reconstructing REA-L global shortwave from ending-hour means of archived
  direct and diffuse downward surface components.
- `shortwave_scores`: normalized daylight improvements in absolute bias, MAE,
  and RMSE on exact common HICAR/REA-L/SwissMetNet triplets. The same
  green/white/red convention applies.
- `shortwave_structure`: daylight HICAR and REA-L correlation and
  standard-deviation ratio; one is the ideal reference for the ratio.

## Spatial and restart diagnostics

- `terrain_wind_*`: one seasonal panel for wind quantity and each predeclared
  terrain/elevation group. Green/positive normalized RMSE improvement favors
  HICAR. The complete station-level and elevation-band datasets remain in the
  snapshot for reproducibility but are not rendered as densely labeled bars.
- `footprint_wind`: nearest-cell vector RMSE versus the change produced by a
  400 m or 1 km neighborhood mean. Negative vertical values mean that
  neighborhood averaging lowers RMSE; zero means no effect.
- `restart_continuity_*`: one seasonal panel of signed bars by quantity. Positive means the
  first post-restart relative skill is better than the within-segment median;
  zero means no broad score shift at a 12-hour restart boundary.

All relative-score charts use explicit green, neutral, and red series rather
than relying on a renderer default. Their numeric signed axis is the value-range
guide; it is more precise than a colorbar and remains legible in the standalone
HTML. No signed categorical panel contains more than 12 rows.
