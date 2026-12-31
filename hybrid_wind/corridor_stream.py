"""Verify the bounded directional analysis with two live producers on selected national pilot days."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
from time import monotonic

import netCDF4 as nc
import numpy as np

from .analysis import field
from .audit import inspect
from .checkpoint import checkpoint, restore
from .corridor_block import targets, EXPOSURE
from .corridor_maps import checked_maps, identity, NAMES, STATIC, TREES
from .corridor_window_audit import JOBS, REV
from .daily import sealed
from .edges import edges
from .envelope import envelope, pack_bounds, store
from .history import predict
from .holdout import MODEL, SOURCE
from .joint import calibration, table_key
from .produce import digest
from .publish import transfer, write_text
from .retain_holdout import HICAR
from .season_sample import PILOTS
from .stream_day import replay, wait_for

EVIDENCE = {
    "2019-01-08": "0da68b1ccc7f25e246b9c997cfb9424998042a62db258c0bfcbe08627a5489ed",
    "2019-01-09": "46c5d6742ed2e4d5e51eccccd95eec03076acc9e450806dad08a6d9b0c34fdfe",
}


class MapPair:
    """Expose ordered GP and directional fields as the two inputs to bounded_target."""

    def __init__(self, folder, dates, producer, shape, key):
        self.folder, self.producer, self.shape = folder, producer, shape
        self.ends = np.array(dates[1:], dtype="datetime64[s]")
        self.key = key
        self.seen = []
        self.centers = []

    def read(self, when):
        if callable(self.key):
            # Live weather is sealed before the first map, not at solver startup.
            self.key = self.key()
        block = restore(self.folder, when, self.key, (len(NAMES), *self.shape))
        if block is None:
            raise ValueError("lost directional checkpoint")
        return checked_maps(block)

    def __getitem__(self, index):
        if index != len(self.seen) or index >= len(self.ends):
            raise ValueError("out of order directional checkpoint")
        when = self.ends[index]
        tick = monotonic()
        wait_for(checkpoint(self.folder, when).with_suffix(".npz.ready"), self.producer)
        block = self.read(when)
        self.seen.append(hashlib.sha256(block.tobytes()).digest())
        self.centers.append(block[-1].copy())
        print("directional wait and read", when, round(monotonic() - tick, 3), flush=True)
        return block[0].copy()

    def verify(self, target):
        if len(self.seen) != len(self.ends):
            raise ValueError("incomplete directional consumption")
        with np.load(target) as t:
            np.testing.assert_array_equal(self.ends, t["ending_utc"])
            np.testing.assert_array_equal(self.key, t["recipe"])
            base, center = t["speed_m_s"], t["conditional"]
            for i, when in enumerate(self.ends):
                block = self.read(when)
                if self.seen[i] != hashlib.sha256(block.tobytes()).digest():
                    raise ValueError("directional checkpoint changed")
                np.testing.assert_array_equal(base[i], block[0])
                np.testing.assert_array_equal(center[i], self.centers[i])


class Trial:
    def __init__(self, root, start, cycle):
        self.cycle, self.start = cycle, start
        self.device = os.environ.get("COUPLED_CUDA") == "1"
        self.root = root
        self.rev = os.environ["STREAM_REV"]
        day = start.date().isoformat()
        self.table = root / "hybrid-f65469e" / (calibration(start)[0] + ".npz")
        self.inputs = inputs(root, cycle)
        if day in PILOTS:
            if self.device:
                raise ValueError("new pilots require the CPU reference path")
            self.original = None
            self.hashes = None
            return
        folder = root / "hybrid" / f"check-{JOBS[day]}"
        self.original = folder / "result" / start.strftime("%Y%m%dT00-24h.nc")
        evidence = sealed(folder, "evidence")
        if digest(evidence) != EVIDENCE[day]:
            raise ValueError("changed 2019 reference")
        with np.load(evidence) as a:
            recipe = json.loads(str(a["recipe"]))
            if (
                recipe["revision"] != REV
                or recipe["trees"] != TREES
                or digest(self.original) != a["wind"]
            ):
                raise ValueError("unexpected reference recipe or product")
            self.reference_key = identity(recipe["source"], self.rev)
            self.hashes = a["hashes"]

    def live_key(self):
        weather = sealed(self.cycle, "cycle")
        sources = self.cycle / "sources"
        expected = [
            SOURCE,
            HICAR,
            self.start.isoformat(timespec="hours"),
            "24",
            os.environ["STATIONS_SHA"],
            MODEL,
        ]
        if sources.read_text().splitlines() != expected:
            raise ValueError("changed source configuration")
        hashes = list(map(digest, self.inputs))
        if hashes[1:] != [expected[4], MODEL, STATIC]:
            raise ValueError("changed live model or static data")
        base = [*hashes, EXPOSURE, digest(sources), "observed"]
        with np.load(weather) as a:
            key = identity(table_key(a["ending_utc"], self.table, base), self.rev)
        if self.original is not None and key != self.reference_key:
            raise ValueError("different reference inputs")
        return key

    def pair(self, dates, producer, shape):
        self.maps = MapPair(self.cycle / "maps", dates, producer, shape, self.live_key)
        return self.maps, self.maps.centers

    def check_station_maps(self):
        if not self.device:
            return
        job = {"2019-01-08": 6036229, "2019-01-09": 6036230}[self.start.date().isoformat()]
        folder = self.root / f"data/cycle-{job}/maps"
        cpu_key = identity(
            self.maps.key[:-3], "2a1b37129ceb5843d0620fc6c3ed4a95eac7ba98", compact=True
        )
        for i, when in enumerate(self.maps.ends):
            block = restore(folder, when, cpu_key, (len(NAMES), *self.maps.shape))
            if (
                block is None
                or hashlib.sha256(checked_maps(block).tobytes()).digest() != self.maps.seen[i]
            ):
                raise ValueError(f"changed CPU station map at {when}")
        print("all five station fields identical to CPU", len(self.maps.ends), flush=True)

    def interrupted(self, path):
        self.check_station_maps()
        if (self.cycle / "candidate.npz").exists() or len(self.maps.seen) != 2:
            raise ValueError("failure to stop before candidate finalization")
        with nc.Dataset(path) as w:
            support = field(w["station_support"])
            for i, when in enumerate(self.maps.ends):
                block = self.maps.read(when)
                if hashlib.sha256(block.tobytes()).digest() != self.maps.seen[i]:
                    raise ValueError("changed checkpoint before stop")
                speed = field(w["speed"], i)
                bounds = envelope(*(block[j].astype(float) for j in (2, 3, 1)), speed)
                codes = pack_bounds(*bounds, speed, support)
                if (
                    hashlib.sha256(codes.astype("<u2", copy=False).tobytes()).hexdigest()
                    != self.hashes[i]
                ):
                    raise ValueError("changed limits before stop")
        print("both packed limits exact for first two hours", flush=True)

    def reconcile(self, target):
        sealed(self.cycle, "candidate")
        key, self.stats = targets(
            self.inputs,
            self.table,
            Path("."),
            self.start,
            np.arange(24),
            self.rev,
            folder=self.cycle,
        )
        if key != self.maps.key:
            raise ValueError("changed station or weather inputs")
        self.key = key
        self.maps.verify(target)
        self.check_station_maps()
        if prior := os.environ.get("RESTART_JOB"):
            parent = self.cycle.parent / ("cycle-" + prior)
            for when in self.maps.ends[:2]:
                saved = restore(parent / "maps", when, key, (len(NAMES), *self.maps.shape))
                if saved is None:
                    raise ValueError("missing restart map")
                np.testing.assert_array_equal(saved, self.maps.read(when))
            print("verified both restored checkpoints", flush=True)

    def verify_reference(self, reference, meta):
        # The inference driver and the target recipe now have independent provenance.
        inputs = list(reference["inputs"])
        inputs[26] = digest(Path("target.npz"))
        if (
            reference["coordinator"] != REV
            or dict(reference, inputs=inputs, coordinator=self.rev) != meta
        ):
            raise ValueError("changed wind inputs or quality flags")
        print("checked all 14 variables and matched all 25 forcing endpoints exactly", flush=True)

    def finish(self, dest):
        path = Path("result") / self.start.strftime("%Y%m%dT00-24h.nc")
        meta, _ = inspect(path)
        limits = Path("limits.nc")
        sig = json.dumps(
            dict(wind=digest(path), target=meta["inputs"][26], recipe=self.key), sort_keys=True
        )
        with nc.Dataset(path) as w:
            args = limits, w, np.arange(24), sig, self.stats
            first = store(*args)
            again = store(*args)
            if not first[0] or again[0] or first[-1] != again[-1]:
                raise ValueError("limit retry mismatch")
            np.testing.assert_array_equal(first[1], again[1])
            if self.hashes is not None:
                np.testing.assert_array_equal(first[1], self.hashes)
            peak = float(field(w["max_flux_error"]).max())
        print("verified 24 packed limit pairs, peak residual", peak, flush=True)
        with np.load(self.inputs[0]) as weather:
            boundary = edges(weather, self.start)
        record = dict(
            day=self.start.isoformat(),
            coordinator=self.rev,
            hicar=HICAR,
            preparation=SOURCE,
            manifest=os.environ["STREAM_SHA"],
            recipe=self.key,
            edges=boundary,
            wind=digest(path),
            limits=first[-1],
            max_residual=peak,
            reference=EVIDENCE.get(self.start.date().isoformat()),
            packed=hashlib.sha256("".join(first[1]).encode()).hexdigest(),
        )
        for f, k in [(path, "wind"), (limits, "limits")]:
            receipt = dict(record, sha256=record[k], filename=f.name)
            if not transfer(f, dest, receipt) or transfer(f, dest, receipt):
                raise ValueError("private trial publication mismatch")
        write_text(dest / "pair.json", json.dumps(record, sort_keys=True) + "\n")
        write_text(dest / "pair.json.ready", digest(dest / "pair.json") + "\n")
        print("verified private transfer and retry", dest, flush=True)


def inputs(root, cycle):
    repo = root / ("hybrid-" + SOURCE[:7])
    return [
        cycle / "cycle.npz",
        repo / (os.environ["STATIONS_SHA"] + ".npz"),
        repo / (MODEL + ".npz"),
        root / "hybrid/withhold-6033154/grid.npz",
    ]


def main():
    root = Path(os.environ["SCRATCH"]) / "icon_hicar"
    cycle = root / "data" / ("cycle-" + os.environ["SLURM_JOB_ID"])
    start = datetime.fromisoformat(os.environ["BEGIN"])
    if sys.argv[1] == "predict":
        if (
            not cycle.samefile(Path.cwd())
            or os.environ["COORDINATOR_COMMIT"] != os.environ["STREAM_REV"]
        ):
            raise ValueError("unexpected inference workspace")
        files = inputs(root, cycle)
        sealed(cycle, "cycle")
        if digest(files[3]) != STATIC:
            raise ValueError("wrong terrain")
        table = root / "hybrid-f65469e" / (calibration(start)[0] + ".npz")
        if os.environ.get("COUPLED_CUDA") == "1":
            from unittest.mock import patch
            from . import history
            from .station_probe import CUDA, Probe

            device = CUDA()
            gp = Probe(files[2], None, device)

            def factory(model):
                if model != files[2]:
                    raise ValueError("unexpected station model")
                return gp

            with patch.object(history, "Frozen", factory):
                predict(*files, joint_table=table, directional_trees=Path(os.environ["TREE_FILE"]))
            gp.report()
            print(
                "station GPU pool bytes",
                device.cp.get_default_memory_pool().total_bytes(),
                flush=True,
            )
        else:
            predict(*files, joint_table=table, directional_trees=Path(os.environ["TREE_FILE"]))
        return
    if (
        sys.argv[1] != "run"
        or os.environ["COORDINATOR_COMMIT"] != SOURCE
        or os.environ["HICAR_COMMIT"] != HICAR
    ):
        raise ValueError("wrong preparation sources")
    tick = monotonic()
    driver = root / ("hybrid-" + os.environ["STREAM_REV"][:7])
    trial = Trial(root, start, cycle)
    mode = "gpu-balance" if trial.device else "cpu"
    replay(cycle, trial.original, driver, driver, mode, "pipeline", directional=trial)
    if not int(os.environ.get("STOP_AFTER_GP", 0)):
        trial.finish(Path(sys.argv[2]))
    print("directional trial seconds", monotonic() - tick, flush=True)


if __name__ == "__main__":
    main()
