# Workflow

| Stage | Produces | Used by |
| --- | --- | --- |
| 1. Constant fields | Target grid, terrain, vertical coordinates, land, soil and terrain radiation fields | Land initialization and forcing preparation |
| 2. Initial state | Runtime domain with soil and snow fields at the case start | HICAR and the forcing preprocessor |
| 3. Boundary conditions | Hourly target-grid atmosphere and SST through the simulation end | HICAR cold start and regular lateral relaxation |
| 4. Simulation | Rendered namelist, native outputs, terminal restart and segment report | Investigation, optional restart or comparison |
| 5. Optional post-processing | Diagnostics or comparisons chosen for the experiment | Scientific evaluation |

HICAR initializes the atmosphere from the first regular forcing record. The
same hourly sequence supplies the boundary values, so one atmospheric file
format serves stages 2 and 3. Sparse lateral-boundary files are an optional
experiment. The runtime domain combines constant fields with land state so
HICAR can read them together.

Follow the [single-case walkthrough](balfrin-quickstart.md) for a sequential
run. Use the [campaign controller](../orchestration/README.md) to coordinate
overlapping Slurm jobs or restart-linked segments. Both paths use the same
preprocessing and model jobs.

Check the properties the model relies on where the data are produced or read.
These include matching grids and vertical geometry, physical ranges, ordered
hourly forcing and a validated terminal restart. Write shared products on the
destination filesystem and publish them after validation. Keep campaign
publication receipts and completion markers where concurrent readers, retries
or rolling payload cleanup use them. Keep one validated result report per run.
