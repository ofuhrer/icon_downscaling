# Isolated radiation performance and RRTMGP requalification

These are the historical Balfrin case recipes and results. The scripts record
the allocations, input paths, and build artifacts used for those experiments.
Before replaying a recipe, verify the current R&D cluster, the partition and
resource limits, and the availability and identity of the recorded inputs.

This case diagnoses the selected GPU/OpenACC HICAR executable without writing
to campaign directories. The original profiler artifacts are below
`/scratch/mch/olifu/icon_hicar/rd/performance/rrtmg_single_node_v1`; the matched
CPU/GPU and RRTMGP qualification artifacts are below
`/scratch/mch/olifu/icon_hicar/rd/performance/rrtmgp_requalification_v1`.

## Control run

- executable: immutable campaign `HICAR_gpu`, SHA-256
  `5e43cd1620362557ef8ae628a61f072ce3bc7fd8ce54a6d0b7cffa3733606483`
- Balfrin modules: NVHPC 24.5, Cray MPICH 8.1.30, CUDA 12.3, NetCDF-C 4.9.2,
  NetCDF-Fortran 4.6.1, HDF5 1.14.3 and FFTW 3.3.10
- allocation: one exclusive `short` node, four GPU compute ranks and one I/O
  rank, one CPU core per rank
- case: existing 701 x 701 x 80 Alpine bridge domain, 2020-02-10 00:00--00:30
  UTC, legacy RRTMG every 600 s, Sx off, station-only output at 00:30
- result: successful, Slurm job 5106964, 9 min allocation elapsed

Mean timing across the four compute ranks (seconds):

| timer | seconds | share of physics |
| --- | ---: | ---: |
| total | 508.072 | -- |
| initialization | 182.052 | -- |
| input | 17.970 | -- |
| physics | 307.519 | 100.0% |
| radiation | 196.206 | 63.8% |
| advection | 49.226 | 16.0% |
| microphysics | 41.577 | 13.5% |
| PBL | 10.164 | 3.3% |
| Noah-MP LSM | 1.203 | 0.4% |
| halo wait | 1.326 | 0.4% |
| output | 0.531 | -- |

The component ordering agrees with the 16 successful national segments, where
the median radiation share is 75.7% of total time and 78.4% of physics time.
It is not an absolute one-node surrogate: the bridge case has about twice the
cells per GPU and a 1.41 s timestep, versus 5.39--5.97 s in sampled national
segments. Its dynamics and microphysics work per simulated hour are therefore
not matched.

## Nsight evidence

Nsight Systems 2024.1 profiled compute rank 0. The instrumented model exited
with status 139 after 30% progress, but Nsight produced a valid partial report;
the successful unprofiled control above is the timing authority. The report
SHA-256 is
`748aa05fbf5168a5007a223b43bf586081fc71be66283fae3803d6d2013ff0ce`.

The partial report contains 251,913 CPU samples. Its leading modeled-interval
host symbols are RRTMG longwave transport and the McICA longwave cloud
generator. Shortwave is almost absent because the test is at winter midnight.
Only six sampled call chains include `RRTMG_LWINIT`, so repeated longwave
initialization is not the leading target. Noah-MP, Morrison, YSU/PBL,
advection, wind projection and halo exchange all launch GPU kernels.

Across the partial trace, CUDA copied 36.44 GB host-to-device and 10.94 GB
device-to-host in 4.00 s of aggregate GPU copy-engine time. This includes
initialization and non-radiation traffic, so it is not a radiation-only
measurement. Source inspection nevertheless shows that the legacy RRTMG path
calls whole-domain `update_host()` and `update_device()` routines, while both
RRTMG wrappers walk horizontal columns serially with `ncol=1`.

## Load-matched radiation results

The follow-up uses the current 80-level national static and 2020-10-01
09:00--11:00 UTC forcing with radiation and output every 600 s. The 495, 701
and 990 square crops preserve approximately 61,450 cells per GPU at one, two
and four nodes respectively. All work is isolated below
`$SCRATCH/icon_hicar/rd/performance/rrtmgp_requalification_v1`.

On the 495 x 495 one-node case, legacy CPU RRTMG took 860.869 s in radiation,
913.224 s in physics and 999.474 s total. GPU RRTMGP v1.9.3 took 4.398,
49.781 and 126.626 s respectively. That is a 195.7x radiation speedup, an
18.3x physics speedup and a 7.9x end-to-end speedup for the matched two-hour
case. The RRTMG result confirms that its serial CPU column calculation, not
device transfer, is the dominant implementation cost.

Cold v1.9.2 RRTMGP replicas were exact at one, two and four nodes: all 13
stored output times and all terminal restart variables matched bit-for-bit at
each topology. Radiation time stayed nearly constant at 4.39, 4.46--4.48 and
4.54 s as the domain and GPU count increased together. These smaller cases are
therefore good radiation-throughput proxies, but they do not reproduce the
historical 12-node failure. That failure remains topology-sensitive: the
previous full-domain v1.9.2 one-block replicas first separated after two to
four radiation calls in one 32-column `lwtr` warp block on affected ranks.
The one-, two- and four-node replica/compare jobs were respectively
5107011/5107012/5107015, 5107099/5107145/5107156 and
5107159/5107160/5107162.

## RRTMGP v1.9.3 candidate

Upstream v1.9.3 renamed the CMake kernel selector from `KERNEL_MODE` to
`RTE_KERNEL_MODE` and renamed the ice-optics radius accessors to diameter
accessors. HICAR must set both kernel-selector names for compatibility and use
the new accessor names. Without the new selector, a nominal GPU build silently
uses the default CPU kernels. The three reviewable patches in this directory
pin v1.9.3, adapt the API, and set the compatible build options.

The corrected NVHPC/NCCL release build is HICAR commit `bac749b5`, executable
SHA-256 `833b3276...d19fcbf`. Its one-node output and full restart are bitwise
identical to v1.9.2, and its radiation time is unchanged. Two cold full-Swiss
12-node replicas, deliberately placed on different node sets, then completed
in 4 min 50 s allocation time each. Their model timings were:

| timer | replica A (s) | replica B (s) |
| --- | ---: | ---: |
| total | 206.654 | 205.702 |
| initialization | 62.490 | 62.338 |
| input | 14.401 | 14.827 |
| physics | 128.328 | 127.103 |
| advection | 75.598 | 74.340 |
| halo wait | 21.221 | 20.140 |
| microphysics | 18.637 | 18.668 |
| radiation | 4.614 | 4.623 |
| output | 1.435 | 1.435 |

All 13 full-domain output states and all 198 terminal model-core restart
variables match bit-for-bit. The national radiation time differs by only 5%
from the 495 x 495 one-node case, validating that crop for radiation work. It
is not a whole-model scaling proxy: the national run has more timesteps and
communication, making advection and halo imbalance the leading costs once
radiation moves to the GPU. The clean build, one-node smoke/comparison, and
national replica/comparison jobs were 5107158, 5107161/5107221 and
5107222/5107223/5107224.

## Full-domain restart qualification

The original two-hour 12-node continuous-versus-restart test had two
independent defects. First, Noah-MP commit
`c8524a9fb9b42680952aba548db7a1f921661833` made the model object persistent
but left its internal energy workspace dependent on process history. HICAR
commit `c4e0aa817da65b68c50a9e2f4fa8633b1a1e865c` recreates only that workspace
before each Noah-MP call. This made the 495 x 495 one-node test exact at all 13
outputs and all 199 join and endpoint restart variables, with negligible LSM
cost.

The first full-domain test of that fix then separated before the restart in
32-column warp strips. Both longwave and shortwave fields could be first, so
the earlier broadband-accumulation hypothesis was rejected. Their shared path
is gas optics. In the unpatched NVHPC 24.5 compiler report,
`compute_tau_absorption` lowered its device `MINLOC`/`MAXLOC` tropopause
searches to sequential inner loops with `Scalar last value needed after loop
for i$a`. Upstream v1.9.3 already provides a sequential `minmaxloc` helper for
compilers without safe GPU intrinsics, but its NVHPC guard selected that helper
only for OpenMP. HICAR builds RRTMGP with OpenACC.

HICAR commit `cd94b79b512b794d47d6946c993f5daffdf9fb5a` patches the
pinned upstream source so every NVHPC offload build selects that existing
helper and gives its dummy arguments explicit intents. The clean compiler
report contains only the outer 128-thread column loop at the two tropopause
searches; the intrinsic inner loops and scalar live-out warnings are gone.
The effective source delta contains no broadband-loop change. The release
NVHPC/NCCL executable has SHA-256
`1f2eb75129c03cda74e0df9435fd9145b3c1a390ad988b7a6a961eebacebdd5e`.

The one-node run/comparison jobs 5109976/5109977 pass all 13 output states and
both 199-variable checkpoints. Two independent full-Swiss runs on the exact
12-node/48-GPU topology then pass bit-for-bit at all 13 outputs and in the
199-variable terminal state (jobs 5109980/5109981/5109982). Finally, the
continuous 09:00--11:00 trajectory and the 09:00--10:00 plus fresh-process
restart-to-11:00 trajectory are exact at every output, at the 10:00 join, and
at the 11:00 endpoint (jobs 5109985/5109986). Reports are under
`rrtmgp_restart_fix_v1/comparisons/rrtmgp_minmax_cd94b79b_*` and the concise
case manifest is `rrtmgp_restart_cd94b79b.manifest.json` in this directory.

The two full-domain replicas took 210.080 and 211.828 s of model time, with
radiation at 4.875 and 4.881 s. The uninterrupted qualification leg measured
4.898 s in radiation; the two restarted legs measured 2.448 and 2.514 s.
The fix therefore has no material radiation cost. Scaling the approximately
4.88 s two-hour radiation measurement over the original 12-hour national
segment gives an Amdahl-style estimate of about 1107 s model time instead of
4491.221 s, or 4.06x faster. Retaining the original 216.8 s wrapper overhead
gives about 22.1 minutes instead of 78.5 minutes, or 3.56x end to end. This
holds non-radiation work and the 600 s cadence fixed; it is not a measured
12-hour GPU run.

The qualified implementation is RTE-RRTMGP v1.9.3 plus the HICAR version/API
compatibility changes, the NVHPC gas-optics `minmaxloc` workaround, and the
Noah-MP energy-workspace reset. Keep radiation physics and its 600 s cadence
fixed when using this result; changing cadence remains a separate scientific
sensitivity.

The qualified branch was merged into the production branch
`feature/icon_downscaling` as `0b9b0cb682c261e5fe8224500c64ccf16a2b83c7`.
The production merge and qualified commit have the identical Git tree
`cf707fdb869eff722637dea6c52c4be5fdf1b11c`, so the build and full 12-node
qualification above apply directly to the merged source.
