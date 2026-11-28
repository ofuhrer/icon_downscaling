# HICAR 200 m meteorological quality-assessment report

This directory is the reproducible, local reporting surface for the national
four-season HICAR assessment.  It is intentionally downstream-only: it does
not submit jobs, inspect Balfrin, or infer a scientific conclusion from missing
results.

## Required inputs

Copy the reviewed result files into `results/` and copy
`inputs.example.json` to `inputs.json`.  Every path inside `inputs.json` must be
relative to this directory; absolute paths and `..` traversal are rejected so
the eventual portable report retains safe, meaningful provenance.

The required inputs are:

- `geometry_validation.json`: output of `scripts/validate_sleve_geometry.py`.
- `campaign_evidence.json`: compact provenance and completion evidence for
  hicarprep, the national pilot, and all four seasonal runs. The focused
  test fixture shows the fields the report reads.
- `restart_transition_audit.json`: compact audit of every validated segment
  handoff. It must prove that all predecessor-to-successor transitions have
  checksum-bound receipts and that one final seasonal restart remains. The
  intermediate restart payloads may already have been pruned after receipt
  validation; the report must not imply they remain available or that a
  continuous and restarted trajectory was bitwise identical.
- `national_summary.json` and `station_season_metrics.csv`: outputs from
  `scripts/national_campaign_postprocess.py`. They must cover 2 m temperature,
  2 m relative humidity, elevation-adjusted surface pressure, interval
  precipitation, global shortwave radiation, 10 m wind speed, and wind-vector
  RMSE. Scalar
  summaries must also provide HICAR/REA-L bias, MAE, centered RMSE, model mean,
  observation mean, standard-deviation ratio, and correlation where defined.
  The national summary must retain the evaluator's daylight HICAR and REA-L-
  CH1 global-shortwave diagnostics on exact common observation triplets.
  REA-L-CH1 global shortwave is reconstructed from the archived running means
  of direct and diffuse downward surface shortwave before station sampling.
- one evaluator JSON per eight-day Winter, Spring, Summer, and Fall event. These are the authoritative
  source for snow-height and circular wind-direction scores that were not
  carried into the original national summary. Snow uses the same equal-station
  network estimand as the other quantities. Wind direction is evaluated only
  where observed speed is at least 2.5 m s^-1.
- one footprint diagnostic JSON for each eight-day event, produced by
  `scripts/diagnose_station_wind_footprints.py`.
- `reviewed_assessment.json`: the analyst-authored conclusion and prose,
  generated after inspecting the results. This is not an external approval
  state; it simply keeps scientific judgment out of generic rendering code.
  The builder assembles the evidence, but does not invent readiness claims.

The small fixture in `tests/test_hicar_readiness_report.py` is an executable
example. The builder reports all absent files together and checks only
conditions that affect interpretation: complete seasons and metrics, matching
row counts and times, adequate chart samples, and paired footprint counts.
The report never treats all station keys as valid for every metric: every
graphic exposes its actual station or observation count in the tooltip, and
wind results include counts by elevation and terrain class. Seasonal headline
results use every eligible station available in that season; each metric's
exact four-season eligible
station intersection is retained as a population-sensitivity dataset for the
reproducible notebook. The delivered HTML uses purpose-specific graphics for
assessment results and one compact check/cross table for the quantity inventory.
It does not offer table-mode fallbacks for charts.
Every relative-score graphic uses the same signed convention: green and
positive means HICAR improves on REA-L-CH1, red and negative means degradation,
and the white zero reference means neutral. Long quantity, score, and event
labels are rendered in event- or quantity-specific horizontal panels rather
than crowded into one chart. Signed categorical panels are capped at 12 rows;
their numeric signed axis provides the value range directly.
The report derives one common positive evaluation duration from the inclusive
matched-endpoint counts and then requires every season and every
national-summary quantity to contain exactly leads 1 through that duration.
This is 168
scored hours for the current eight-day simulations after their first 24 hours
are excluded as spin-up. Physical simulation lead is retained separately;
evaluation lead 0 initializes the REA-L interval baseline and is not scored.
Wind-vector lead trajectories are also retained for terrain-ridge and
at-least-2000 m station strata across every 12-hour restart boundary. The few
stations at or above 3000 m remain named station evidence rather than a
network aggregate.
Seasonal score graphics use equal-station network RMSE
(`sqrt(mean(station RMSE squared))`) as the primary score. They separately
retain the arithmetic mean of station RMSEs and the observation-pair-pooled
RMSE reconstructed with station pair counts; these are distinct estimands and
are labelled accordingly.

## Reproduce the analysis

From the repository root:

```bash
python analysis/hicar_readiness_20m/build_artifact.py \
  --inputs analysis/hicar_readiness_20m/inputs.json \
  --output analysis/hicar_readiness_20m/artifact.json

HICAR_READINESS_INPUTS=analysis/hicar_readiness_20m/inputs.json \
python -m jupyter nbconvert --execute --to notebook --inplace \
  analysis/hicar_readiness_20m/readiness_analysis.ipynb
```

Both commands are expected to fail until every real result is present.  Once
the evidence is complete, the two outputs use the same loader and deterministic
derived datasets.  The notebook is the audit-friendly companion analysis;
`artifact.json` is the canonical technical-report input. `CHART_MAP.md`
documents the question, visual encoding, units, and sign convention for every
visible graphic.

Do not hand-author `report.html`.  After the scientific assessment has been
reviewed, package the canonical artifact once with the Data Analytics portable
report builder described by the report workflow.
