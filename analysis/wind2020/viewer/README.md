# Swiss wind atlas

The [2020 viewer](https://ginko.ch/wind/index.html) is static. To build both variants with Python and NumPy, use the archived grid and annual analysis files.

The web header links to the [Gaudergrat explorer](https://ginko.ch/wind/gaudergrat.html). Its [separate build](../../../case_studies/gaudergrat_2022/fields.md#web-edition) shares the same directory. Preserve the other page and its assets when updating either viewer.

```sh
python3 analysis/wind2020/viewer/build.py tmp/sek2020 tmp/sek2020/wind_v2
```

The input directory holds `grid.npz` and `atlas{H,M,R}.npz`. Use an empty output directory for a fresh release. Open `Wind atlas.html` directly offline, or serve the `web` directory over HTTP. The page uses the browser's gzip decompressor. Each binary asset is already compressed and should be served as ordinary bytes.

The web build loads grid centres and just the selected indicator. On Cyon, use certificate-verified FTPS and the ginko.ch site root. Publish only the hashed binary assets under `wind/`, verify them over HTTPS and replace `index.html` last by renaming its verified temporary upload. The site is public. Keep observations, model inputs and station outputs private.

Each valid centre inside the view counts once. HICAR uses its native projected centres. The other maps use the 250 m LV95 lattice. Cell values are stored in hundredths, with zero reserved for the mask. Statistics use linear quantile interpolation across pixels of the displayed indicator. Adaptive colour ranges pool all three panels by pixel. For a constant percentile range the legend falls back to the full view range.

For a smoke test, check 1,032,238 HICAR cells and 660,634 cells in each of the other two panels at national extent. February peak with maximum hourly mean speed should return 96.87 m/s and 1,615 HICAR cells. Panning or zooming changes the statistics. Changing only the colours or scale must preserve them.
