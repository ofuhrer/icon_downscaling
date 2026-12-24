# REA-L-CH1 experiment 780 | Gaudergrat control, 2–3 May 2022

**Both independent 24 h parent controls completed on Balfrin.** Each started at 00 UTC with its archived first guess and snow increment. This preserves the daily analysis and isolates drift between cycles. The 2 May replay provided the D01 reference for the [verified 509 m activation test](nest500.md). The [255 m pilot](nest255.md) used a matched 24-worker control. See the [lidar comparison](lidar.md) for both 255 m windows and the 127 m sensitivity.

| Cycle | ICON job | Wall time | Raw output | Next first guess |
|---|---:|---:|---|---|
| 2 May | 6011790 | 26 min 09 s | `replay02/out/` | `lff2022050300` |
| 3 May | 6011791 | 26 min 36 s | `replay03/out/` | `lff2022050400` |

Each integration used 12 GPUs. Combined cost was 10.55 GPU-hours (2.64 GPU node-hours). Both output directories are on temporary scratch under `/scratch/mch/olifu/icon_hicar/gg_replay_780`. The producer archive and FDB were read only.

## Agreement with production

All 152 field and time combinations below matched FDB `r001` exactly after decoding. Each field covers 1,147,980 CH1 cells, for 174,492,960 comparisons. The maximum absolute difference was zero. This establishes a reproducible control for the nesting experiment. The previously reported discrepancies with the lidar remain relevant.

| Check | 2 May UTC | 3 May UTC | Fields |
|---|---|---|---|
| Surface, 96 fields | +10 and +20 min, +1, +6, +12, +15, +20 and +24 h | Same leads | U_10M, V_10M, T_2M, T_G, PS, H_SNOW |
| Lidar windows, 56 fields | 14, 15, 16, 17, 19 and 20 UTC | 12 and 13 UTC | U and V on model levels 70, 77 and 80 plus TOT_PREC accumulated since 00 UTC |
| Next first guess | 3 May 00 UTC | 4 May 00 UTC | All 1,166 messages per day match byte for byte except for GRIB2 local creation timestamps (section 2, octets 9–15). |

Each day has 145 output markers including the initial time. Both runs reproduced every logged VN/W maximum (43,200 lines per run) and LHN diagnostic (469,164 lines per run) after trimming whitespace. The output directories occupy about 291 and 292 GiB. Keep these as the reference for the one-way nest check while scratch persists.

CPU jobs 6011802 and 6011803 used [verify.py](verify.py) from `dea58be44c` and the event check from `a6ae1006cddece77413e5dc117ac65fb095175dc` in `fdb/5.21:v2` with the `rea-l-ch1` view. Jobs 6011902 and 6011903 applied the stricter byte comparison in [check_case.py](check_case.py) at `8bc00e94aa3c6d91b957ca568dd99981c83fc74e` and independently checked the diagnostic counts and values. The two 24 h runs used the same tested executable and namelists as the startup tests with updated duration and paths.

## Repeating the controls

As `olifu` on Balfrin, the root is `$SCRATCH/icon_hicar/gg_replay_780`. The launcher below is from pushed coordinator commit `dea58be44c8ffad783954b8d1beb575180e36487`. It validates the selected partition immediately before each submission. The launcher guards completed runs against reuse. The following commands apply to a fresh preparation after [restaging](#after-scratch-expiry). The first two commands after changing directories use Slurm's test mode only.

```bash
cd "$SCRATCH/icon_hicar/gg_replay_780/release-dea58be44c/case_studies/gaudergrat_2022/rea780"
bash submit.sh check 02
bash submit.sh check 03
```

To actually integrate and compare, start with 2 May.

```bash
bash submit.sh run 02
# After replay02/FINISHED appears
bash submit.sh verify 02
# After reviewing the result
bash submit.sh run 03
# After replay03/FINISHED appears
bash submit.sh verify 03
```

- `replay02/` and `replay03/` each contain `PREPARED`, `cycle`, the two ICON namelists, runtime environment, model, grid, radiation and parameter links, radar in `obs/` and initial and ocean inputs in `out/`. Keep the directories in place because the namelists use absolute paths. A run creates `RUNNING` and renames it to `FINISHED` after checking the log and final products. Investigate any remaining `RUNNING` directory before attempting a new run in a fresh directory.
- Each job requests three exclusive GPU nodes on `short` for 55 minutes, 12 GPU workers, two I/O ranks and one prefetch rank. The original 2 May model timer was 23 min 54 s. Allow roughly 300 GB of raw output per day based on the observed file sizes and output schedule. Check remaining scratch space before submission. No suite postprocessing, FDB writes or archive publication are enabled.
- See `job-<id>.log` under the root and `icon.log`, `lhn.log`, `nml.atmo.log` and `out/` under the run. Verification on `pp-short` checks the archived LHN and maximum wind diagnostics, then six full-grid FDB fields at +10 min, +20 min, +1, +6, +12, +15, +20 and +24 h. A difference gives a nonzero exit. For the event and next-midnight checks, run [check_case.py](check_case.py) from commit `8bc00e94aa3c6d91b957ca568dd99981c83fc74e` on a live-validated `pp-short` allocation using `uenv run --view=rea-l-ch1 fdb/5.21:v2 -- python check_case.py "$SCRATCH/icon_hicar/gg_replay_780/replay02"`, substituting `replay03` for the second day. The archived next first guesses are in `/archive/mch/msopr/arpagaus/REA-L-CH1/780/CYCLING/2022/`.

## Reconstructing the inputs

The producer's [REA-L suite](https://meteoswiss.atlassian.net/wiki/spaces/APN/pages/232849544) retained cycling data, snow increments, radar, templates and logs in `/archive/mch/msopr/arpagaus/REA-L-CH1/780`. The generated boundary and ocean files were absent from the daily archives inspected and the old work directories were gone. The essential discovery was `/users/arpagaus/tst/exp/780/run/e-suite_prepare_ERA5_LBC.py`. It names the local C2SM/DKRZ source used by the suite.

1. The May archive is `/capstor/store/cscs/c2sm/c2sme/reanalyses_dkrz/ERA5/year2022/ERA5_2022_05.tar`. [forcing.py](forcing.py) streams only `2022_05/casYYYYMMDDHH.ncz` members to local `efsfDDHHMMSS` inputs. There are 49 distinct valid times from 2 May 00 through **4 May 00 UTC** inclusive. Each daily job needs 25 inputs including the common midnight. The source is a 98-level, 224 × 544 regional subset. No further data download is needed.
2. Use the actual `2022/22050200/debug/parameters_457` and `2022/22050300/debug/parameters_461` under the archive root. The original suite executable `abs/fieldextra` is 15.2.0d, revision `484471f4`. The `ifs2icon` template uses ICONtools RBF interpolation onto `lateral_boundary.grid.nc` (UUID `5eefd3b2-66d7-6984-9f4c-308d599a2da0`). It transforms U/V to VN on 133,496 edges. T, QV, QC, QI, QR and QS use 86,928 cells. GEOP_ML comes from FIS, LNPS from log surface pressure. Preserve the hybrid coefficients and 98 levels for ICON. The hourly frames run from `lbff00000000.nc` to `lbff01000000.nc`.
3. The `fieldextra_c` PREPROC block derives SST from **T_SKIN** over water and SIC from FR_SEA_ICE at hours 0 and 24. It masks FR_LAND > 0, fills coastal gaps with `fill_undef,lin_weight,2x3,0.8` and uses ICONtools nearest-neighbour mapping onto the full CH1 grid. Supply both `sst.nc` and `sic.nc` with `sstice_mode=6`. Using a generic daily SST product would change this experiment.
4. The resulting directories `2022050200/` and `2022050300/` contain the inputs, generated namelists, logs and `READY`. Checks cover times, dimensions, frame and grid identities, coordinates, masks, finite atmospheric data, temperature and pressure bounds, and SST and SIC over 164,372 cells with more than 0.1% sea. [replay.py](replay.py) requires equal masks and values for all common midnight fields, then checks key input hashes. [prepare.py](prepare.py) renders the two `icon_c` templates and stages the [original initialization files](../icon_nesting.md#recovered-initialization-files). Each day has 290 five-minute RAD_PRECIP/RAD_QUAL pairs from the previous 23:55 to the next 00 UTC. All time pairs and grid IDs were verified. Both archive copies match the separate CombiPrecip files by SHA-256.

Both Fieldextra jobs completed with zero alerts. The atmospheric log for each day reports coordinate rounding to 10⁻⁵ degrees, derived grid increment truncation and an ignored change of level metadata for LNSP (375 warnings including repeats). The critical information message says that ICON NetCDF output overrides generic export settings. The grid reader also flags an absent `vertices_of_vertex` field. The original settings were retained. The validated sea-cell range across both cycles was 283.779–290.217 K with zero ice fraction.

### After scratch expiry

Use a checkout of the pinned release on Balfrin or extract the following paths from its git archive, preserving the directory hierarchy. The launcher needs `scripts/check_slurm_partition.sh` and `case_studies/gaudergrat_2022/rea780/`. Set `REA_PYTHON` to an existing Python with netCDF4 and numpy if the default scratch environment expired. The tested versions were Python 3.11.7, netCDF4 1.7.4 and numpy 2.3.4. From the release directory, run missing stages only.

```bash
bash submit.sh forcing 02
bash submit.sh forcing 03
# Wait for both jobs to complete and both cycle READY files
bash submit.sh prepare
# Wait for both replay directories to have PREPARED, then use check as above
```

Forcing uses one exclusive CPU node per day on `pp-short`, with 128 threads for atmospheric frames and 16 for sea fields. The prepare job restores first guesses and snow increments from the archive if the initial data directory has expired. It verifies those streams against the original SHA-256 sums. Scratch and links to the operational resources are temporary. Preserve the pinned scripts and source references.

## What was demonstrated on 24 December 2026

| Check | Evidence |
|---|---|
| Forcing | Jobs 6011664 and 6011665 from coordinator `4090330bc3de505659d9ba4c5ec89e87a39106a1`. Two 25-frame sequences and two SST/SIC pairs. |
| Full preparation | Job 6011693 on release `dea58be44c` verified identical masks and values at the common midnight, checked links and hashes and prepared both days. Each has 27 forcing files (6,549,219,356 bytes). The final namelists matched the tested ones after accounting for paths and duration. Both `sbatch --test-only` checks passed on `short`. |
| Startup | Jobs 6011668 and 6011680 from `601e5558e3f25c3339a47ac62e28b6f1c50eb333` completed 120 steps each on `debug`. The 2 May pilot used fewer Fieldextra threads. The pilot inputs were checked against production forcing. Both ICON starts read 1,149 first-guess records and both snow records. The 1,710-line atmospheric namelist logs differ from production only in paths and times. |
| Comparison | Jobs 6011687 and 6011688, repeatable with `bash submit.sh verify-start 02` and `03`. Each run matched 600 logged VN/W extrema and 6,582 LHN lines. All decoded U_10M, V_10M, T_2M, T_G, PS and H_SNOW values matched FDB `r001` at minutes 10 and 20, across 1,147,980 cells. The later six reference times are available for both dates. |

The original suite ICON binary identifies as `icon-2024.10-mch-1.0-rea-l-0-g3c8313fb80c0ce723b552b31485bc356791ee946-dirty`. Its SHA-256 and that of the tuned EXTPAR are pinned in [replay.py](replay.py). HICAR `0294a983bcd7077d8f5ca605cce19d2755deed83` was unused. The launcher changes the obsolete ecCodes definition path from `opr.emme` to `opr.inn` at the same resource version. Some operational dictionaries and resources have changed since production. The checks establish agreement for the tested outputs. The original intermediate forcing files were unavailable for direct comparison.

**Data attribution.** [ERA5, Copernicus Climate Change Service](https://doi.org/10.24381/cds.143582cf), via the suite's local C2SM/DKRZ subset. Used the `ecmwf-weather` and `ecmwf-cds-ads` skills. No ECMWF MCP, CDS API or Earth Data Hub calls. Contains modified Copernicus Climate Change Service information 2022. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
