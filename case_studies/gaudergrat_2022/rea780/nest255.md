# Gaudergrat 255 m activation test, 2 May 2022

## Experiment

The test adds one grid to the [509 m pilot](nest500.md). The two-hour run starts from the archived 00 UTC first guess. The analysis applies the snow increment over the first 600 s. D01 retains the hourly lateral frames, time-varying SST and ice (mode 6) and CombiPrecip nudging. D02 starts at 00:30 UTC and D03 at 01:00 UTC. Each child initializes from its evolving parent. All feedback is off. To isolate the effect of the new grid, compare both D01 and D02 with the 24-worker two-domain run `nest500/sea09`. That run matched its 24-worker standalone parent exactly. The [original 12-worker replay](README.md) has small layout-dependent differences from the 24-worker parent after 01:00 UTC.

| Domain | Cells | Mean spacing | Model step | Integrated time |
|---|---:|---:|---:|---:|
| D01 CH1 R19B08 | 1,147,980 | 1,018 m | 10 s | 2 h |
| D02 R19B09 | 100,340 | 509.15 m | 5 s | 90 min |
| D03 R19B10 | 144,136 | 254.58 m | 2.5 s | 60 min |

Spacing is the square root of mean cell area. D03 spans 9.160–10.434° E and 46.420–47.294° N, roughly 96 km across. This leaves about 32 km per side around the 32 km comparison square. D03 has 80 levels, the same physics, radiation interval and one-block layout (`nproma=50688`, `nproma_sub=12288`) as its parents. No tuning was applied for 255 m. Both nests request the lightning and reflectivity maxima needed during activation.

## Result

**The 255 m nest completed 1,440 steps from 01:00 through 02:00 UTC.** The full integration took 259 seconds on six Balfrin nodes (24 GPUs, 1.73 allocated GPU-hours). The reporting rank showed 55.8 GB used and 39.3 GB free with all three grids active. This is one short run including initialization, output and teardown. Do not extrapolate event costs from the elapsed time alone.

| Check | Result against the matching two-domain run |
|---|---|
| D01 GRIB | 14,049 messages in 49 files matched byte for byte outside the seven local creation-time bytes per message. |
| D01 logs | 3,600 VN/W extrema and 39,108 radar log lines matched after stripping whitespace. |
| D02 NetCDF | All 21 fields every ten minutes from 00:40 to 02:00 UTC, including HSURF and HHL. **Zero differences in 665,555,220 values.** |

[Child validation](check_child.py) covered six D03 snapshots from 01:10 to 02:00 UTC, 21 fields per file. All values were finite, the minimum layer thickness was 20 m, and the bottom interface agreed with terrain height. Snow, moisture and TKE were nonnegative. The D01 radar analysis was active, while D03 had no radar file and both LHN tendencies were zero at every saved point. Within 5 km, 702 D03 cells had positive snow depth at each output time.

The domain-mean absolute pressure tendency peaked at 5.105 Pa/s during activation, fell to 0.0251 Pa/s after ten minutes and ended at 0.0202 Pa/s. Maximum sampled absolute W was 3.23 m/s. These diagnostics confirm a transient on initialization. They do not establish that the winds are equilibrated. Retain the planned three-hour minimum exclusion after the latest activation and check start-time dependence.

## What changed at the ridge

The [fixed transect](../surfaces.py) goes from southeast to northwest through LV95 (2,779,824 m E, 1,192,219 m N), at azimuth 300°. We linearly interpolated ICON HSURF between cell centres in LV95 and sampled every 2 m, using the study's [2019 swissALTI3D mosaic](../../../analysis/wind2020/ridge/README.md) (© swisstopo) as the terrain reference. D01 uses the verified replay static field. For D02 and D03, the 01:10 UTC output HSURF agrees with the bottom HHL. These are model heights after filtering. The transect is a diagnostic of the geometry at the study centre. Individual scan rays have different crest positions.

| Surface | At −270 m | At centre | At +270 m | Centre minus SE flank | Centre minus NW flank |
|---|---:|---:|---:|---:|---:|
| swissALTI3D 2 m | 2,177.4 | 2,272.9 | 2,161.7 | +95.4 | +111.2 |
| D01 | 2,208.1 | 2,162.9 | 2,161.7 | −45.2 | +1.2 |
| D02 | 2,215.9 | 2,201.3 | 2,168.8 | −14.6 | +32.5 |
| D03 | 2,208.0 | 2,231.6 | 2,185.3 | +23.6 | +46.3 |

All values are metres with differences calculated before rounding. Only D03 puts the centre above both flanks. Inside ±270 m the D03 peak reaches 2,236.8 m at +54 m. The reference peak reaches 2,280.9 m at −10 m. The model peak is about **44 m lower and 64 m farther northwest**. Subcell offsets describe the interpolated profiles, with no claim of independent 2 m model resolution.

At the reference peak, the 2,306 m lidar beam is only 25 m above the terrain. Even at D03's own peak the clearance is 69 m. Compare winds both at the observed beam height and at equal height above ground. The remaining height error makes a 127 m terrain sensitivity useful if the incident flow is credible. First check the actual event winds after sufficient spin-up with the 255 m configuration. The present run ends hours before the lidar windows.

## Inputs

The D03 bundle is in `/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d03-b9651ca7` on Balfrin. Job 6012926 verified both bundles, published the D03 files with SHA-256 checksums and a READY marker, then staged the pilot. Use the [same local tools and datasets as D02](nest500.md#static-inputs-and-sea-fields).

- Job 6012920 used [gaudergrat255.nml](gaudergrat255.nml) at `7fb911d` to refine a byte-checked copy of D02. Grid generation converged in 13,214 iterations. D03 UUID `b9651ca7-0377-8d3c-bab1-681467632a20` references D02 UUID `6eaac033-2438-1b00-a411-d5aa648f2bc0`. All 36,034 covered parent cells have four children. Maximum centre offset was 225.2 m.
- Job 6012922 used [the same MCH EXTPAR settings](extpar500.json) on D03. Terrain ranges from 409 to 3,298 m before ICON smoothing, with 24 horizon sectors and a 40 km search radius.
- Job 6012923 ran Fieldextra on the existing 2 and 3 May 00 UTC extracts, substituting D03 as the destination. Both fields are entirely masked, consistent with land plus lake covering the grid. The surface conversion repeated the D02 warnings about the unused CH1 boundary subgrid and coordinate rounding. Staging checked target coordinates, grid identities, times, dimensions and masks. No new data retrieval was needed.

## Run manifest

- Coordinator `4e0599d2c4becd868d85d925d9c7e7d91f0a2690` on main, Balfrin jobs 6012935 (staging) and 6012936 (ICON). The temporary output directory is `$SCRATCH/icon_hicar/gg_replay_780/nest255/pad24/out`. The six D03 files are named `inner_00011000.nc` through `inner_00020000.nc`. The D02 files retain the `child_` prefix. All runs are isolated from the production archive.
- Comparison jobs 6012937 (D03 and terrain), 6012938 (D02), 6012939 (D01) and 6012940 (parent logs) use the same release. Job logs are in `$SCRATCH/icon_hicar/gg_replay_780/job-<id>.log`.
- The first attempt on 12 GPUs (`1dc7c65`, 6012928) failed at 00:30:10 UTC during a CUDA graph launch in `diag_pres`. ICON reported GPU out of memory. D03 was already allocated but had yet to activate. On six nodes we used the tested 24-worker D02 layout with one block per grid and worker, two output ranks and one prefetch rank. This preserved forcing and physics and reduced the block size from 98,304 to 50,688. The 12-worker failure does not establish a minimum GPU count.

## Repeating the pilot

Use the [D02 release and Balfrin submission procedure](nest500.md#repeating-the-test). The archived ICON binary with the `3c8313fb80-dirty` revision and CH1 inputs remain the same. HICAR `0294a983bcd7077d8f5ca605cce19d2755deed83` was unused. On a live-validated `pp-short` allocation, from the coordinator checkout, set up a fresh run directory.

```bash
set -eo pipefail
module load python/3.11.7
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
p="$SCRATCH/icon_hicar/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python"
code=$PWD/case_studies/gaudergrat_2022/rea780
base=$SCRATCH/icon_hicar/gg_replay_780
d02=/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d02-6eaac033
d03=/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d03-b9651ca7
for d in "$d02" "$d03"; do (cd "$d" && test -f READY && sha256sum -c SHA256SUMS); done
mkdir -p "$base/nest255"
dest=$base/nest255/repeat
"$p" "$code/nest500.py" "$dest" "$d02/gaudergrat_R19B09_DOM01.nc" \
    "$d02/external_parameter.nc" "$d02" --single-block --d03 "$d03"
```

Submit from the checkout on Balfrin using the same paths.

```bash
bash scripts/check_slurm_partition.sh short &&
sbatch -p short --nodes=6 --ntasks=27 --ntasks-per-node=5 -t 00:14:00 \
    --output="$base/job-%j.log" "$code/run.sbatch" "$dest"
```

After `FINISHED`, check on a live-validated CPU allocation using the same environment as staging.

```bash
"$p" "$code/check_child.py" "$dest" --inner
"$p" "$code/compare_d02.py" "$base/nest500/sea09" "$dest"
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python "$code/compare_streams.py" "$base/nest500/sea09" "$dest"
```

For the [terrain comparison](nest_terrain.py), job 6012925 decoded the HSURF message from `replay02/out/lfff00000000c` in the same FDB environment, checking the CH1 UUID and 1,147,980 finite heights in metres. Run `nest_terrain.py extract RUN ch1-terrain-6012925.npy transect.npz` inside the CPU allocation with the resulting array under `$base/nest255`. Transfer the small NPZ for `nest_terrain.py plot transect.npz tmp/ridge/gg.tif transect.png` locally.

**Data.** [ERA5, Copernicus Climate Change Service](https://doi.org/10.24381/cds.143582cf) via the suite's existing C2SM/DKRZ subset. The `ecmwf-weather` and `ecmwf-cds-ads` skills guided use of the local inputs. No ECMWF MCP, CDS API or Earth Data Hub calls. Contains modified Copernicus Climate Change Service information 2022. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
