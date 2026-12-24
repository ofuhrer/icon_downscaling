# Gaudergrat online 509 m nest, 2 May 2022

The pilot starts at 00 UTC from the [verified experiment 780 parent](README.md) and ends at 02 UTC. ICON applies the daily snow analysis over 600 s on D01. D02 starts from the evolving parent at 00:30 UTC, with one-way coupling, 5 s steps, 80 levels and the parent physics. This gives 90 minutes of child integration. It tests activation, lateral coupling and isolation of D01. The lidar windows occur much later.

## What worked

**Use the original 12-worker layout for the next pilot.** Job **6012891** (`nest500/sea12`) completed in 278 s on three nodes, using 0.93 GPU-hours. With `nproma=98304`, `nproma_sub=12288` and `nblocks_c=0`, both domains fit one cell block per worker. The reporting rank used about 68 GB after activation. For all 720 D01 steps, the archived production log and this run agreed on 3,600 logged VN/W extrema and 39,108 LHN lines (6012909, stripped lines up to the end of this integration).

Job **6012833** (`nest500/sea09`) completed on six Balfrin nodes, 24 GPU workers plus two I/O ranks and one prefetch rank, in **195 s** (1.30 GPU-hours allocated). This run kept the original `sstice_mode=6`, both time-dependent sea fields, the three hourly lateral frames, D01 radar, the archived executable and the original model timesteps. It used `nproma=50688`, `nproma_sub=12288` to keep a single cell block per worker on both domains. This avoided the GPU failure with differently sized buffers. Nests are declared at startup. The model initialized D02 on the CPU at step 180 and returned to the GPU.

The comparison covers **86 field and time combinations** on 1,147,980 CH1 cells (98,726,280 decoded values). Six surface fields were compared every 10 min, with U and V on model levels 70, 77 and 80 and accumulated TOT_PREC at hours 1 and 2.

| Test | Result |
|---|---|
| **12-worker nest vs original 12-worker `replay02`** | **All 98,726,280 values matched exactly.** All 14,049 messages in the 49 D01 GRIB files matched outside the local creation timestamps. This comparison is against the verified replay. Only the checks listed in the [parent report](README.md) compare directly with FDB. |
| 24-worker nest vs matched standalone | Exact for all 98,726,280 values. All 14,049 GRIB messages in 49 parent files also matched byte for byte outside creation timestamps. |
| 24-worker nest vs original 12-worker `replay02` | Exact through +60 min. Differences first appear at +70 min. At +120 min mean absolute U_10M and V_10M differences were 0.000079 and 0.000082 m/s, maxima 0.086 and 0.083 m/s across CH1. |
| Same comparison near Gaudergrat | In the approximate 32 km square (986 CH1 centres), maximum component difference at +120 min was 0.000491 m/s or less across all four wind heights. H_SNOW and TOT_PREC were identical there. |
| Fixed sea state, 12-worker nest vs same-layout standalone | All 86 fields matched exactly. This isolates the nesting behavior in mode 1. |

[Child checks](check_child.py) on both layouts covered nine ten-minute files from 00:40 through 02:00 UTC, 21 fields each. D01 showed active radar adjustments. D02 was disabled for radar by pointing its radar path at a deliberately absent file. Both child LHN tendencies were zero at every saved point. All fields were finite, HHL met HSURF, minimum layer thickness was 20 m, and snow, moisture and TKE were nonnegative. Maximum sampled absolute W was 3.32 m/s. Within 5 km, 188 of 304 cells had snow. The closest centre was 190 m away at 2,200 m elevation with 0.392 m of snow at 00:40.

Across the nine outputs, the largest difference between layouts in the child 10 m wind vector within 5 km was 0.000032 m/s. Across all D02 cells the largest was 0.06855 m/s. These are short-term reproducibility checks only.

D02 mean absolute pressure tendency peaked at 3.125 Pa/s and fell to 0.0192 Pa/s ten minutes after activation. In the 24-worker run the median over the final ten minutes was 0.0129 Pa/s on D02 and 0.0070 Pa/s on D01. The initial pressure adjustment is clear. Wind, turbulence, soil and snow spin-up still require a longer run. Keep at least three hours after the last activation out of scoring and test the start-time sensitivity before interpreting lee shelter.

## Static inputs and sea fields

The verified D02 bundle on Balfrin is `/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d02-6eaac033`. Check `READY` and `sha256sum -c SHA256SUMS` there on a CPU allocation. The two ocean files are for 2 May 00 UTC through 3 May 00 UTC only. The CH1 grid, tuned EXTPAR and all producer data stay unchanged. Temporary paths below are relative to `$SCRATCH/icon_hicar/gg_replay_780`.

* With [Zonda offline](https://github.com/C2SM/zonda-request/issues/3901), we ran [icongridgen](https://meteoswiss.atlassian.net/wiki/spaces/APN/pages/1902982) locally on Balfrin. C2SM/icontools `eb321945d6f188dabcf16bf70c0dd99ff8c0b1d8` with CDI `ca45480dd5b12a731645b19f39fb0a3e3d6ef152`, GCC 12.3, OpenMP, no MPI. Job 6012764 read a copy of the control grid as `ch1.nc` with [gaudergrat.nml](gaudergrat.nml). In this **single refinement** the input is the direct parent, `parent_id=0` and `initial_refinement=.true.`. The generator labels the new grid DOM01. It is D02 in ICON. Spring optimization needed over 15,000 iterations. The parent copy remained byte-identical.
* The child UUID `6eaac033-2438-1b00-a411-d5aa648f2bc0` references CH1 `17643da2-5749-59b6-44d2-54a3cd6e2bc0`. All 25,085 covered parent cells have exactly four children. The 100,340 child centres span 8.733–10.861° E and 46.126–47.587° N. Square root of mean cell area is 509.153 m.
* Job 6012766 used C2SM/extpar `0e0ff7de2cff0ca3726481fccccea7cef27a0c84` with CDI `7f4d4d70bdf3cf9346a2f15c244722286b7aff6e`, `configure.alps_mch.gcc` and `python/WrapExtpar.py --host alps_mch --no-batch-job` inside a CPU allocation. Inputs were [extpar500.json](extpar500.json) from the [MCH recipe](https://meteoswiss.atlassian.net/wiki/spaces/APN/pages/1907501), the generated grid and `/store_new/mch/msopr/csteger/extpar-input-data/linked_data`. EXTPAR heights span 189–3,830 m. Horizons use 24 sectors and a 40 km radius.
* Job 6012767 reran the archived Fieldextra with `2022050200/surface.nl` on the two original surface extracts, changing only the destination grid to D02. SST and sea-ice concentration are fully masked at both times. Land and lake fractions account for the entire child. The model still requires a separate file per domain in mode 6. [nest500.py](nest500.py) checks coverage, indices, grid identifiers, coordinates, time axes and masks at staging.

## Why the changes matter

* The archived executable rejects adaptive `nblocks_c=1` with nests. On 12 workers, `nblocks_c=0`, `nproma=nproma_sub=12288` preserved every decoded value for U_10M, V_10M, PS, T_2M, T_G and H_SNOW at +10 to +120 min every ten minutes against `replay02` in the standalone mode-6 control. That is 82,654,560 comparisons. Jobs 6012792 and 6012794 used `0d16643`.
* In the nested configuration, mode 6 crashed on the GPU before activation. Synchronous execution with both CUDA graphs disabled localized the error to the sea update at `mo_nh_stepping.f90:1178` (6012790). The tag passes one SST and one SIC buffer through a loop over all grids inside an OpenACC present region. `mo_interpolate_time.f90:274–283` reallocates on a change of array shape. D01 and D02 have different numbers of cell blocks at 12,288. A stale mapping is a hypothesis.
* In diagnostic mode 1 the sea state comes from initialization. Against the mode-6 standalone control at +120 min, maximum absolute differences were 2.0885 K in T_G, 0.2194 m/s in U_10M and 0.2065 m/s in V_10M (6012819). A fixed-SST run cannot serve as the original parent.
* The CPU failure at activation was independent. A debugger on the archived binary located a write to the child's `LPI_MAX` at `mo_nh_init_nest_utils.f90:856` (6012816). In this tag the parent output flag controls the write. Requesting `LPI`, `LPI_MAX` and `DBZ_CMAX` on D02 allowed online initialization to complete. Keep the maxima aligned across all further domains.

## Case manifest

All runs used the archived dirty `3c8313fb80` binary pinned in [replay.py](replay.py). HICAR `0294a983bcd7077d8f5ca605cce19d2755deed83` was unused. Outputs are temporary under `$SCRATCH/icon_hicar/gg_replay_780/nest500/`. Slurm job logs sit one level above as `job-<id>.log`.

| Configuration | Coordinator | Jobs and paths |
|---|---|---|
| 12 workers, mode 6 | `72f79e506bd1c8715fcec94fc7166d59f97f3280` | Stage 6012889, nest 6012891 `sea12`, D02 6012892, replay comparison 6012893. All streams 6012906 with `7dcc4f8`, D02 layout comparison 6012907 with `942a78f`. |
| 24 workers, mode 6 | `ee3c9f81e48bc422241c8c22485dedf4c7f3174d` | Stage 6012824, nest 6012833 `sea09`, standalone 6012886 `parent09` |
| 12 workers, mode 1 | `ab75652` nest, `b3fe41c` standalone | 6012818 `max08`, 6012793 `fixcontrol`, checks 6012827 and 6012837 |
| Mode 6 checks | `61b1633`, `620b914`, `ec6dea7` | D02 6012839, original replay comparison 6012840, matched comparison 6012887, local comparison 6012888, all parent streams 6012897 with `7dcc4f8` |
| Terrain and pressure | `b0280ad` | 6012885, [nest_plot.py](nest_plot.py) extract on `sea09`. Plot the resulting NPZ locally with the `plot` subcommand. |
| Input bundle | `61b1633`, `72f79e5` | Published after validation in 6012828. Job 6012894 rechecked hashes and reproduced both 24-worker configurations and the 12-worker mode-6 namelists, environment, cycle and worker counts from the durable files, allowing for run paths. |

## Repeating the test

Use a fresh name in `nest500/` and the same [Balfrin environment and release procedure](README.md). Run the staging and verification commands **inside a live-validated pp-short allocation**, from a checkout of the coordinator. The reference `replay02/FINISHED` and inputs from the full replay are required.

```bash
set -eo pipefail
module load python/3.11.7
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
p="$SCRATCH/icon_hicar/alpine-bridge-walkthrough-20261125.XI8nvB/venv/bin/python"
code=$PWD/case_studies/gaudergrat_2022/rea780
base=$SCRATCH/icon_hicar/gg_replay_780
bundle=/store_new/mch/msopr/olifu/icon_downscaling/gaudergrat_2022/rea780/d02-6eaac033
(cd "$bundle" && test -f READY && sha256sum -c SHA256SUMS)
mkdir -p "$base/nest500"
dest=$base/nest500/sea-repeat
"$p" "$code/nest500.py" "$dest" "$bundle/gaudergrat_R19B09_DOM01.nc" \
    "$bundle/external_parameter.nc" "$bundle" --original-layout
```

For a matched parent add `--standalone` and give it a separate destination. Submit the prepared run from the checkout on Balfrin with modules initialized and the same `dest`, `base` and `code` paths.

```bash
bash scripts/check_slurm_partition.sh short &&
sbatch -p short --nodes=3 --ntasks=15 --ntasks-per-node=5 -t 00:14:00 \
    --output="$base/job-%j.log" "$code/run.sbatch" "$dest"
```

To test the 24-worker layout, use `--single-block` and six nodes with 27 tasks. For the fixed-SST diagnostic only, use `--fixed-sst` and three nodes with 15 tasks. After `FINISHED`, return to a CPU allocation for the checks. [compare_parent.py](compare_parent.py) reports decoded differences. Inspect the unequal count since the program also measures intentionally different configurations.

```bash
"$p" "$code/check_child.py" "$dest"
uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python "$code/compare_parent.py" "$base/replay02" "$dest"
```

For a byte comparison with a matched parent, run `compare_streams.py` in the same FDB environment with the matched standalone directory and the nested directory as arguments. It requires all 49 expected files and excludes only the seven creation-time bytes in local section 253 per message. Use [nest_plot.py](nest_plot.py) with `extract RUN file.npz` on the CPU partition and `plot file.npz figure.png` with local Matplotlib.

**Data.** [ERA5, Copernicus Climate Change Service](https://doi.org/10.24381/cds.143582cf) via the suite's existing C2SM/DKRZ subset. The `ecmwf-weather` and `ecmwf-cds-ads` skills guided use of the local inputs. No ECMWF MCP, CDS API or Earth Data Hub calls. Contains modified Copernicus Climate Change Service information 2022. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
