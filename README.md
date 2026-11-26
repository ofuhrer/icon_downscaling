# ICON-HICAR Alpine experiments

Scientific R&D with HICAR and MeteoSwiss ICON REA-L-CH1 over a 200 m Swiss
domain. See `memory/project-assessment.md` for current evidence, limitations,
and retained state.

Start with the [step-by-step CSCS walkthrough](docs/balfrin-quickstart.md).
It runs a short regional case through constant fields, initial state, boundary
conditions and simulation. Use the output directly or post-process it for a
specific analysis. See the [workflow map](docs/architecture.md) for the files
passed between stages and the [campaign guide](orchestration/README.md) for
restart-linked runs.

## Repository map

- `preprocessing/hicarprep/`: native REA-L atmospheric/land transformation
- `case_studies/swiss_200m/`: reference configuration and validation
- `orchestration/rd_campaign.py`: restart-linked campaign controller
- `HICAR/`: production fork
- `.agents/skills/`: Balfrin and scientific procedures

Generated GRIB, NetCDF, restarts, outputs, builds, and logs stay outside Git in
`$SCRATCH/icon_hicar`. Retain the source commit, case configuration and interval,
plus the results you need to interpret the experiment.

## Local checks

```bash
./scripts/bootstrap_externals.sh
python -m pip install -r requirements/dev.txt
python -m pytest -q
```
