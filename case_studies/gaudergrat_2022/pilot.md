# Gaudergrat pilot • 2 May 2022

## HICAR qualification only

The 00–02 UTC pilot passed. It is outside the selected afternoon verification window. The central cell surface is 2253.3 m ASL and mass levels start at 2262.9, 2284.4 and 2311.0 m. Thus the 2306 m beam crosses the second and third level interval directly over grid centre. The 2 m swissALTI3D terrain near the central-ray crest reaches about 2281.5 m. Report actual-height and terrain-relative sampling separately.

| Item | Value |
|---|---|
| Scratch case | $SCRATCH/icon_hicar/gaudergrat_2022_v1/32km_200m |
| Preparation | 0cdf096cd989ba5e28a2b82f57ee884691ef5eb7, job 6010843, pp-short |
| Run | 392866f69da11aaa9d658c3518b1a65ce92ddf1a, job 6010862, debug |
| HICAR | 0294a983bcd7077d8f5ca605cce19d2755deed83, release gpu-nccl, binary digest checked in simulate.sbatch |
| Grid | 161 × 161 × 80, 200 m, 32 km square, 8 km cosine blend, lowest layer 20 m, 15 km top |
| Inputs | REA-L-CH1 r001 FDB 5.21:v2 at 00, 01, 02 UTC, source-absent QI zero, midnight land state, public DEM and land sources, 20 km horizon search |
| Options | Regular forcing, variational projected winds, two iterations, alpha 1, Sx 600 m, TPI 4 km, smoothing 500 m, thermal off, YSU, Morrison, Noah-MP, RRTMGP, synchronous OpenACC |
| Preparation cost | 831 s on 8 allocated CPU cores, 0.231 elapsed node-hours on a shared node, MaxRSS 11566920 KiB, static 133 MiB, domain 52 MiB, forcing 131 MiB |
| Simulation cost | 56 s allocated, 0.0156 node-hours, 4 GPUs, model timer 33.59 s, step maximum task RSS 1760468 KiB, sampled peak 12669 MiB on one GPU |
| Output | 25 instants every 300 s, 667821972 bytes plus 302953262-byte restart, validation warnings empty, audit 6010906 verified staggered u and v, physical w and static z |

The 21-hour 32 km case should generate roughly 6.8 GB of fields plus restart. At fixed cadence the 48 and 64 km cases require about 15 and 27 GB. At 50 m even the smallest domain produces about 107 GB for 21 hours. Restrict output before longer runs. Short cold-start overhead biases linear wall-time estimates. The 200 m pilot alone cannot settle finer-grid stability or memory.

## Matched 2 May runs

All rows use the release commit and 200 m physics above unless indicated. The suffix of each core file is the pair of run and extraction job numbers. Coordinator abbreviations refer to the main history. Preparation and simulation use 67b961cc73d353a14f64b713df451c0752c7bf0d for the three standard domains. The filter and earlier initialisation use 82d00acbee0e0d610cf31d217af8ec3bf730b017 for the changed option or input. The terrain comparison used 8d3b2fffc439c2e689888e2e5fa1b2b530e148ca, job 6010956. Analysis through 95e8278.

| Case | Preparation | GPU | Extraction | Evidence |
|---|---|---|---|---|
| 32 km, 00–21 UTC | 6010907 | 6010908 | 6010945 at b2464c4 | Verified, 253 times |
| 32 km, inner edge filter disabled | same | 6010949 | 6010950 at 82d00ac | Verified, 253 times |
| 48 km | 6010913 | 6011005 | 6011008 at 8d3b2ff | Requires completed segment and core |
| 64 km | 6010934 | 6011017 | 6011020 at 8d3b2ff | Requires completed segment and core |
| 32 km, 1 May 00 UTC start | 6010951 | pending | pending | Shared static directory, new land initialisation |
| 32 km, 250 m, two hours | 6011027 at 4e64589 | 6011037 | 6011038 | Qualification only |

The standard 32 km preparation extended the two-hour case in 655 s with four concurrent records, peak RSS 27794620 KiB. The GPU pair occupied one four-GPU node for 202 and 199 s (0.0561 and 0.0553 node-hours). Model timers were 164.71 and 165.21 s, peak task RSS 1797244 and 1801880 KiB, peak sampled single GPU 12669 MiB. Each produced 6678978942 bytes of fields and 302953262 bytes of restart. Validation reported no warnings. Maximum relative_Bq across 22 checks was 1.3745e-5. Audit 6011016.

The lower 12 SE crossings give observed crest minus lee +0.575 m/s and standard HICAR −0.125 m/s (−0.080 under the alternate clock). Omitting each of seven clock hours in turn leaves model minus observed deficit between −0.803 and −0.474 m/s for shift zero. Disabling the seven-cell filter kept the prescribed halos and changed the lower profile bins by at most 0.000155 m/s. Over the 8 km interior, 109 times, the mean absolute 10 m speed change was 0.000895 m/s. This test concerns the edge filter alone. The standard domains share unblended centre elevation, with differences below 0.88 m throughout the central 8 km relative to the 32 km case.

## MLWind

Data cutout 6010852 and production equality check 6010857. All 48 times occur in x_train (6010902). Of the two locally withheld 10 m off-roof sites only WFJ is absent from the training station list. The 250 m baseline over 12816 location-hours has MAE 0.0515 m/s versus delivered WmeanH. With 11 withheld stations the 18-hour WFJ MAEs in 250, 200, 100, 50 m order are 0.90, 1.28, 0.88, 0.92 m/s. ARO is near 0.28 m/s at every spacing. Grid placement alters the relative crest amplification. For the 2 May SE subset, diagonal ±25 m offsets including the original placement span 0.087–0.416 m/s crest excess at 200 m, 0.153–0.342 at 100 m and 0.217–0.228 at 50 m. See README for reproduction and limitations. The 10 m scalar profiles are indirect evidence only.
