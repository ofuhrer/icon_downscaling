"""Private daily pilot and concurrent replay. Feed hourly station maps to the pinned 27e992e solver."""

from contextlib import ExitStack
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep
from unittest.mock import patch

import netCDF4 as nc
import numpy as np

from hybrid_wind import produce
from hybrid_wind.block import DirectDomain
from hybrid_wind.checkpoint import checkpoint
from hybrid_wind.history import bind
from hybrid_wind.produce import digest, START, HOUR


def wait_for(marker, producer):
    while not marker.is_file():
        if producer.poll() is not None and not marker.is_file():
            raise RuntimeError(f"producer stopped without {marker}")
        sleep(0.1)


class HourlyTargets:
    """Use only closed maps. Reconcile every consumed value with the final target."""

    def __init__(self, cycle, dates, producer, shape):
        self.cycle, self.producer = cycle, producer
        self.ends = np.asarray(dates[1:], dtype="datetime64[s]")
        self.shape = shape
        self.values = []
        self.inputs = None

    def __getitem__(self, i):
        if i != len(self.values):
            raise ValueError("out of order target")
        when = self.ends[i]
        path = checkpoint(self.cycle / "maps", when)
        ready = path.with_suffix(".npz.ready")
        tick = monotonic()
        wait_for(ready, self.producer)
        if digest(path) != ready.read_text().strip():
            raise ValueError("bad hourly target checksum")
        with np.load(path) as f:
            data = f["speed"]
            inputs = f["inputs"].tolist()
            if (
                f["ending_utc"] != when
                or data.shape != (4, *self.shape)
                or data.dtype != np.float32
                or not np.isfinite(data).all()
                or data.min() < 0
                or np.any(data[2] > data[1])
                or np.any(data[1] > data[3])
                or np.any(data[2] >= data[3])
                or len(inputs) != 10
                or inputs[6:8] != ["observed", "joint-v1"]
                or (self.inputs is not None and inputs != self.inputs)
            ):
                raise ValueError("invalid joint checkpoint")
            self.inputs = inputs
            speed = data[0].copy()
        self.values.append(speed)
        print("GP wait and read", when, round(monotonic() - tick, 3), flush=True)
        return speed

    def verify(self, target):
        with np.load(target) as t:
            np.testing.assert_array_equal(self.ends, t["ending_utc"])
            np.testing.assert_array_equal(np.stack(self.values), t["speed_m_s"])


def launch(stack, log, command):
    stream = stack.enter_context(Path(log).open("x"))
    return stack.enter_context(subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT))


def compare(path, original, n, *, device=False):
    if digest(original) != original.with_suffix(".nc.ready").read_text().strip():
        raise ValueError("unsealed reference")
    with nc.Dataset(original) as first, nc.Dataset(path) as second:
        if len(first.variables) != 14 or set(first.variables) != set(second.variables):
            raise ValueError("unexpected output layout")
        for k, v in second.variables.items():
            if device and k in ("speed", "u", "v", "max_flux_error"):
                if __package__:
                    from .device_balance import compare_field
                else:
                    from device_balance import compare_field

                changes = [compare_field(k, first[k][i], v[i]) for i in range(n)]
                print("GPU differences", k, sum(x for x, _ in changes), max(y for _, y in changes))
                continue
            if v.dimensions[:1] == ("time",):
                for i in range(n):
                    np.testing.assert_array_equal(first[k][i], v[i])
            else:
                np.testing.assert_array_equal(first[k][:], v[:])
        return json.loads(first.signature)


def check_prefix(reference, hashes, hours):
    """Averaging n time intervals requires n+1 instantaneous endpoints."""
    if (
        len(hashes) != hours + 1
        or reference["hours"] < hours
        or hashes != reference["inputs"][1 : hours + 2]
    ):
        raise ValueError("wrong endpoints")


def pilot_layout(original, mode, schedule, n, *, directional=False):
    if mode == "gpu-balance":
        if original is None or (n != 24 and not (directional and n == 2)) or schedule != "pipeline":
            raise ValueError("device balance requires a reference day or directional interruption")
        return
    if mode not in ("cpu", "gpu") or schedule not in ("serial", "pipeline"):
        raise ValueError("unknown processing mode")
    if original is None:
        if n != 24 or (schedule == "serial" and mode != "cpu"):
            raise ValueError("expected a complete pilot or serial CPU control")
    elif schedule != "pipeline":
        raise ValueError("serial control is for new days only")


def replay(cycle, original, driver, inference, mode, schedule, *, directional=None):
    if __package__:
        from .stream_probe import configure, overlap
    else:
        from stream_probe import configure, overlap

    start = datetime.fromisoformat(os.environ["BEGIN"])
    n = int(os.environ.get("STOP_AFTER_GP", 0)) or 24
    pilot_layout(original, mode, schedule, n, directional=directional is not None)
    if (
        n not in (2, 24)
        or start.hour
        or cycle.exists()
        or (original is not None and original.name != start.strftime("%Y%m%dT00-24h.nc"))
    ):
        raise ValueError("expected fresh daily replay or two-hour interruption")
    dates = produce.period(start, n)
    paths = [Path(d.strftime("%Y%m%dT%H%M%S.npz")) for d in dates]
    hours = np.array([(d - START) // HOUR for d in dates[1:]])
    counts = [int(k) for k in os.environ["EXPECTED_COUNTS"].split(",")]
    if len(counts) != 24 or not 1 <= min(counts) <= max(counts) <= 121:
        raise ValueError("invalid station calendar")
    flags = dict(context_count=counts[:n], lag_fill=(hours == 1).astype(int).tolist())
    kind = "bounded_trial" if directional is not None else "historical_mlwind"
    operation = "--directional" if directional is not None else "--joint"
    folder = Path("result")
    folder.mkdir()
    final = folder / start.strftime(f"%Y%m%dT00-{n:02d}h.nc")
    staging = final.with_suffix(".partial.nc")
    tick = monotonic()
    with ExitStack() as stack:
        weather = launch(
            stack,
            "weather.log",
            ["bash", driver / "hybrid_wind/cycle.sbatch", "--pipeline", operation, inference],
        )
        if schedule == "serial":
            weather_success = weather.wait() == 0
            print("weather done", round(monotonic() - tick, 3), flush=True)
            if not weather_success:
                raise RuntimeError("weather failed")
        wind = launch(
            stack,
            "wind.log",
            [
                *(
                    ["env", "PYTHONPATH=" + os.environ["REPO_ROOT"]]
                    if directional is not None
                    else []
                ),
                "uenv",
                "run",
                "--view=rea-l-ch1",
                "fdb/5.21:v2",
                "--",
                "python",
                "-u",
                "-m",
                "hybrid_wind.direct",
                "block",
                "weights.nc",
                os.environ["BEGIN"],
                str(n),
            ],
        )
        if schedule == "serial":
            if wind.wait() != 0:
                raise RuntimeError("wind failed")
            print("endpoints done", round(monotonic() - tick, 3), flush=True)
        wait_for(paths[0].with_suffix(".npz.ready"), wind)
        dom = DirectDomain(Path("domain.nc"))
        device = mode == "gpu-balance"
        configure(stack, dom, "gpu" if device else mode)
        if device:
            if __package__:
                from .device_balance import enable
            else:
                from device_balance import enable

            enable(stack, dom)
        support = dom.support.astype("f4")
        if directional is None:
            targets = HourlyTargets(cycle, dates, weather, support.shape)
        else:
            targets = directional.pair(dates, weather, support.shape)
        hashes = []
        load = dom.load

        def checked(path, date):
            wait_for(path.with_suffix(".npz.ready"), wind)
            hashes.append(digest(path))
            return load(path, date)

        stack.enter_context(patch.object(dom, "load", checked))
        if schedule == "pipeline":
            overlap(stack, dom, paths, dates)
        produce.write(staging, json.dumps(flags), dom, hours, kind, paths, dates, targets, support)
        if wind.wait() != 0 or weather.wait() != 0:
            raise RuntimeError("incomplete producer")
    print("launch through close", round(monotonic() - tick, 3), flush=True)
    if hashes != list(map(digest, paths)):
        raise ValueError("wind inputs changed")
    if n < 24:
        if (cycle / "posterior.npz.ready").exists() or final.exists():
            raise ValueError("unexpected partial publication")
        ref = compare(staging, original, n, device=device)
        check_prefix(ref, hashes, n)
        if directional is not None:
            directional.interrupted(staging)
        print("deliberate interruption after two hours, all 14 variables checked")
        return
    # Bind and reconcile before the first ready marker. The daily reader checks
    # the full GP identity and every interval map again before private publication.
    target = Path("target.npz")
    if directional is None:
        bind(cycle / "posterior.npz", start, n)
        targets.verify(target)
    else:
        directional.reconcile(target)
    with np.load(target) as t:
        np.testing.assert_array_equal(t["support"], support)
        if t["domain_sha256"] != dom.digest:
            raise ValueError("domain drift")
    if flags != produce.quality(kind, target, hours):
        raise ValueError("station counts or lag policy changed")
    files = [
        Path("domain.nc"),
        *paths,
        target,
        Path("weights.nc"),
        Path("donors.npy"),
        Path("HHL.npy"),
    ]
    commit, hicar = os.environ["COORDINATOR_COMMIT"], os.environ["HICAR_COMMIT"]
    if directional is not None:
        commit = os.environ["STREAM_REV"]
    meta = dict(
        forcing="direct",
        coordinator=commit,
        hicar=hicar,
        inputs=list(map(digest, files)),
        first_hour=int(hours[0]),
        hours=n,
        kind=kind,
        **flags,
    )
    static = [dom.provenance[k] for k in ("weights", "donors", "hhl")]
    if meta["inputs"] != [dom.digest, *hashes, digest(target), *static]:
        raise ValueError("changed domain, input or static weights")
    signature = json.dumps(meta, sort_keys=True)
    with nc.Dataset(staging, "r+") as f:
        f.signature = signature
        f.stream_driver = os.environ["STREAM_REV"]
        f.stream_mode = mode
        if device and directional is not None:
            f.station_device = "cuda"
        f.stream_schedule = schedule
        f.stream_cpus = int(os.environ["SLURM_CPUS_PER_TASK"])
        f.stream_manifest = os.environ["STREAM_SHA"]
        f.stream_library = digest(Path("remap.so"))
    produce.validate(staging, signature, dom, hours, kind)
    if original is not None:
        reference = compare(staging, original, n, device=device)
        if directional is not None:
            directional.verify_reference(reference, meta)
        elif reference != meta:
            raise ValueError("different archived inputs or metadata")
    os.replace(staging, final)
    tmp = final.with_suffix(".pending")
    tmp.write_text(digest(final) + "\n")
    os.replace(tmp, final.with_suffix(".nc.ready"))
    if produce.run(Path("."), folder, start, n, commit, hicar, target, direct=True) != "verified":
        raise ValueError("failed frozen writer restart")
    print("verified inputs and restart", round(monotonic() - tick, 3), flush=True)


if __name__ == "__main__":
    replay(
        Path(sys.argv[1]),
        None if sys.argv[2] == "-" else Path(sys.argv[2]),
        Path(sys.argv[3]),
        Path(sys.argv[4]),
        sys.argv[5],
        sys.argv[6],
    )
