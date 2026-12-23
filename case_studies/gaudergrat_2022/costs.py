"""Extract job accounting from completed HICAR runs only, on a CPU allocation."""

import csv
import json
from pathlib import Path
import re
import subprocess
import sys


def audit(job):
    assert job.isdigit()
    (run,) = [*Path(".").glob(f"*km_*m/run-{job}"), *Path(".").glob(f"*km_*m/start01/run-{job}")]
    config = json.loads((run.parent / "domain.json").read_text())
    seg = json.loads((run / "segment.json").read_text())
    assert seg["status"] == "complete" and not seg["validation_warnings"]
    model = (run / "model.out").read_text()
    checks = re.findall(r"relative_Bq=\s*(\S+)\s+target=\s*(\S+)", model)
    assert checks and all(float(actual) <= float(target) for actual, target in checks)
    with (run / "gpu_metrics_first_node.csv").open() as f:
        peak = max(float(row["memory_used_mib"]) for row in csv.DictReader(f))
    records = subprocess.check_output(
        ["sacct", "-j", job, "--units=K", "-nP", "-o", "JobID,State,ElapsedRaw,NNodes,MaxRSS"],
        text=True,
    ).splitlines()
    root, *steps = [s.split("|") for s in records]
    assert root[:2] == [job, "COMPLETED"]
    ram = max(float(r[4].removesuffix("K")) for r in steps if r[4])
    volumes = {
        k + "_bytes": sum(p.stat().st_size for p in (run / k).rglob("*") if p.is_file())
        for k in ("output", "restart")
    }
    assert min(volumes.values()) > 0
    return dict(
        job=job,
        extent_km=config["width_km"],
        dx_m=config["dx_m"],
        times=seg["output_times"],
        elapsed_s=int(root[2]),
        node_hours=int(root[2]) * int(root[3]) / 3600,
        timer_s=float(re.findall(r"Total time:\s*(\S+)", model)[-1]),
        task_kib=ram,
        gpu_mib=peak,
        checks=len(checks),
        max_relative_bq=max(float(a) for a, b in checks),
        **volumes,
        coordinator=Path((run / "coordinator.txt").read_text().strip()).name,
        hicar=seg["hicar_commit"],
    )


if __name__ == "__main__":
    rows = [audit(j) for j in sys.argv[1:]]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
