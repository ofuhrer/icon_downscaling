# Swiss Alpine ridge verification

Reproduce the paired 2020 IMIS comparisons and the separate May 2022 lidar diagnostic. The public measurements can be downloaded independently. The archived HICAR and MeteoSwiss products and trained GP require internal access. Use only trusted local pickle files.

## Inputs and software

- Coordinator `692e76f` sampled the 2020 HICAR `0294a983` campaign, MLWind WmeanH and REA-L. The annual analysis through `f967cc7` supplies the native grid, time series and atlas checks. On Balfrin the annual comparison is under `/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/sek_comparison_2020_v1`. Use the original `tmp/sek2020` working set or stage `grid.npz`, `atlas{H,M,R}.npz`, `annual-{context,target,prod}.npz` and `prod/` from that analysis. The annual scripts include [extraction](../extract.py), [station inputs](../station_inputs.py) and [prediction](../predict.py).
- `7490bdf` runs the frozen production `wmeanh_model` v1, MLflow `d8e3457ee9fe4146b718c5d6590452e0`. Use obsweatherscale `ec7c312`, PyTorch 2.6.0, GPyTorch 1.15.1 and the production scaler and configuration.
- Final scoring through `2f8ec0b` used Python 3.13.18, NumPy 2.5.5, SciPy 1.18.1, pandas 3.1.2, pyproj 3.8.0, netCDF4 1.7.6, requests 2.34.2 and Matplotlib 3.11.2.
- IMIS observations from the [WSL Institute for Snow and Avalanche Research SLF](https://www.slf.ch/), [EnviDat 406](https://doi.org/10.16904/envidat.406), [CC BY 4.0](https://www.slf.ch/en/services-and-products/slf-data-service/). Aggregated and screened here. [Reynolds et al. (2024), Gaudergrat lidar](https://doi.org/10.16904/envidat.481) and [swisstopo](https://www.swisstopo.admin.ch/) terrain provide separate process evidence.

## Workflow

Run from the coordinator root, keeping intermediates in the working directory. For an exact repeat, retain `slf.csv` and `obs/` from the original download dated 23 December 2026. The public inventory, active flags and quality corrections can change. Check the download log for missing sites before sampling. Do not reuse monthly samples with a different station ordering.

```bash
R="$PWD/analysis/wind2020/ridge"
mkdir -p tmp/ridge
cd tmp/ridge
PY="$PWD/../sek2020/sources/.check/bin/python"
export OUT="$PWD/results"
mkdir -p "$OUT"
"$PY" "$R/download.py" > download.log
"$PY" "$R/geometry.py" > geometry.log
```

On Balfrin, transfer `locs.npz` and use `fields.py` with `extract.py` on the Python path. The retained extraction directory was `$SCRATCH/icon_hicar/ridge_2020_692e76f`. Run only inside an authorized, live-validated CPU allocation. The 12-hour January pilot was job 6010346 on pp-short and the monthly array was 6010348 with a concurrency limit of four. The variables below describe the run. Use the original `sek2020_v1` hourly tiles or rebuild from the annual archive first.

```bash
export HC=/store_new/mch/msopr/olifu/icon_downscaling/swiss_200m/swiss_200m_wind_2020_monthly_v2
export SEK_INPUT=/scratch/mch/illornsj/mlwind/2_operational_input
export SEK_GRID=/store_new/mch/msclim/mlwind/1_deliverables/output-dataset
export SEK_TILES="$SCRATCH/icon_hicar/sek2020_v1"
export RESULTS="$PWD"
envdir="$SCRATCH/icon_hicar/terrain-radiation-env-v1"
export BLOSC="$envdir/lib/libblosc.so"
"$envdir/bin/python" fields.py 1 pilot
# After validation, run once per calendar month in the array
"$envdir/bin/python" fields.py "$SLURM_ARRAY_TASK_ID"
```

Copy the twelve validated `monthNN.npz` files with ready markers to the local working directory. For local GP inference, use the paths below or point them to the same package versions. The 24-hour pilot and the full run agreed exactly on the first day.

```bash
PYTHONPATH=../sek2020/obs ../sek2020/cpu/bin/python "$R/withhold.py" pilot
PYTHONPATH=../sek2020/obs ../sek2020/cpu/bin/python "$R/withhold.py"
curl -fLsS 'https://www.envidat.ch/dataset/defc4384-68c2-4d8d-8c6e-23800d865a42/resource/10e2c7fc-1e13-4bd4-8d9d-2bc22c50de3b/download/rhi.zip' -o RHI.zip
curl -fLsSG 'https://api3.geo.admin.ch/rest/services/profile.json' --data-urlencode 'sr=2056' --data-urlencode 'nb_points=165' --data-urlencode 'geom={"type":"LineString","coordinates":[[2782627,1190536],[2778412,1193072]]}' -o profile.json
for stage in sample score events independent transects lidar plot; do
  "$PY" "$R/$stage.py" > "$stage.log" || exit 1
done
```

## Checks and interpretation

Expect 1,420 locations, 8,784 consecutive hourly records, 521 conditioning sites, 112 usable IMIS series, 19 eligible pairs and 17,202 cross-flow pair-hours. Coordinate coverage excludes MLB1–MLB2. ILI1–ILI2 remains a valid station pair but its complete 4 km line leaves the domain. The 18 full model sections have 16,960 pair-hours. Monitor coordinate errors, the matched station IDs, native annual mean checks and the REA-L component check when changing inputs.

`sites.csv` contains LV95 locations and **grid north** axes. `pairs.csv` uses the true-north normal pointing toward the second mast. `scores.csv` uses ratios of means and hourly absolute errors. In `profiles.csv`, negative offsets are upstream for windward and lee sectors. For oblique and along-ridge sectors positive offsets point toward the flank mast. H, M and R label HICAR, MLWind and REA-L. Event hours are zero-based from the interval ending 1 January 2020 01 UTC. O and B identify IMIS and the SLF-withheld GP, c and s mark the crest and flank. `test_pairs.csv` and `test_masts.csv` also contain the original 685-site inference. The lidar groups are upper radial signs. They are not independent upstream directions or paired model verification.

## Gaudergrat paired scans

The follow-up uses both scan types from [Reynolds et al. (2024)](https://doi.org/10.16904/envidat.481). It preserves the earlier higher-layer calculation as a separate diagnostic. Use the local working directory, Python environment, RHI.zip and obs/PAR2.csv from the workflow above. Install Pillow and GDAL command line tools if absent. The 2019 [swissALTI3D](https://www.swisstopo.admin.ch/en/height-model-swissalti3d) tiles are copyright swisstopo, LV95, 2 m resolution.

```bash
export OUT="$PWD/results/gaudergrat"
mkdir -p "$OUT"
curl -fLsS 'https://www.envidat.ch/dataset/defc4384-68c2-4d8d-8c6e-23800d865a42/resource/615bec9f-8b3d-4f84-a518-fbe8ae971685/download/rhe.zip' -o RHE.zip
for e in 2778 2779 2780; do
  for n in 1191 1192 1193; do
    id="swissalti3d_2019_${e}-${n}"
    curl -fLsS "https://data.geo.admin.ch/ch.swisstopo.swissalti3d/$id/${id}_2_2056_5728.tif" -o "${id}_2_2056_5728.tif" || exit 1
  done
done
gdalbuildvrt -q gg.vrt swissalti3d_2019_27{78,79,80}-119{1,2,3}_2_2056_5728.tif
gdal_translate -q -of GTiff -co COMPRESS=NONE gg.vrt gg.tif
"$PY" "$R/gaudergrat.py"
"$PY" "$R/gaudergrat_plot.py"
"$PY" "$R/gaudergrat_profiles.py"
```

Analysis at `69f66a2`, plots and interactive profiles at `13f71d7`. Expect 389 pairs, 119 complete lower sweeps, 43 above the absolute upper reference threshold and 38 with a complete comparison section. The lower sector has a constant beam height of 2,306 m ASL. In scans.csv the sign and distance are positive away from the lidar, toward NW. In the viewer and sensitivity table both axes are reversed for the negative group. Crest excess compares the central bin with the mean of the two outer bins. Geographic +180 m has especially low retained counts under a raw SNR threshold. Use the three-bin sensitivity for a matched-endpoint check. Time comparisons to PAR2 are diagnostic only. Resolve the file clock convention before matching a simulation.
