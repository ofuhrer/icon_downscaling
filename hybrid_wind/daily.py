"""Check independent historical windows on either side of midnight."""

from pathlib import Path
import sys

import numpy as np

from .checkpoint import restore
from .produce import digest


def sealed(folder, stem):
    file = folder / (stem + ".npz")
    if not file.with_suffix(".npz.ready").is_file() or (
        folder / (stem + ".sha256")
    ).read_text().split() != [digest(file), file.name]:
        raise ValueError(f"invalid {stem} digest")
    return file


def verify_resume(prior, recovered, reference):
    if (prior / "posterior.npz.ready").exists() or (prior / "sources").read_bytes() != (
        recovered / "sources"
    ).read_bytes():
        raise ValueError("expected interrupted attempt with identical sources")
    if digest(sealed(prior, "cycle")) != digest(sealed(recovered, "cycle")):
        raise ValueError("changed inputs")
    with (
        np.load(sealed(recovered, "posterior")) as p,
        np.load(sealed(reference, "posterior")) as ref,
    ):
        if str(p["sources_sha256"]) != digest(recovered / "sources"):
            raise ValueError("source mismatch")
        for key in ["ending_utc", "context", "context_count", "lag_fill", "policy", "x", "y"]:
            np.testing.assert_array_equal(p[key], ref[key])
        identity = [
            *p["inputs"],
            p["exposure_sha256"].item(),
            p["sources_sha256"].item(),
            "observed",
        ]
        speed = p["speed"]
        before = 0
        for i, t in enumerate(p["ending_utc"]):
            old = restore(prior / "maps", t, identity, speed.shape[1:])
            new = restore(recovered / "maps", t, identity, speed.shape[1:])
            if old is not None:
                np.testing.assert_array_equal(new, old)
                before += 1
            np.testing.assert_array_equal(new, speed[i])
        if not 0 < before < len(speed):
            raise ValueError("expected partial recovery")
        delta = abs(speed - ref["speed"])
        print("recovered, computed, max difference", before, len(speed) - before, delta.max())
        np.testing.assert_allclose(speed, ref["speed"], atol=1e-5, rtol=0)


def verify_halo(last, first):
    for v, w in [
        (last["NWP_WSPEED_m1h_10M_AV"][-1], first["NWP_WSPEED_10M_AV"][0]),
        (last["NWP_WSPEED_10M_AV"][-1], first["NWP_WSPEED_p1h_10M_AV"][0]),
    ]:
        np.testing.assert_array_equal(v, w)
    np.testing.assert_array_equal(last["ids"], first["ids"])
    if first["ending_utc"][0] - last["ending_utc"][-1] != np.timedelta64(1, "h"):
        raise ValueError("nonadjacent windows")


def verify_cycles(first, second, reference):
    previous = None
    with np.load(sealed(reference, "posterior")) as ref:
        comparison = ref["speed"]
        seen = []
        identity = None
        for folder in (first, second):
            weather = sealed(folder, "cycle")
            with np.load(weather) as a, np.load(sealed(folder, "posterior")) as b:
                if previous is not None:
                    verify_halo(previous, a)
                if (
                    digest(weather) != b["inputs"][0]
                    or digest(folder / "sources") != b["sources_sha256"]
                ):
                    raise ValueError("wrong predictor provenance")
                new = (
                    list(b["inputs"][1:]),
                    str(b["exposure_sha256"]),
                    str(b["policy"]),
                    (folder / "sources").read_text().splitlines()[:2],
                )
                if identity is not None and identity != new:
                    raise ValueError("changed model or sources")
                identity = new
                t = b["ending_utc"]
                np.testing.assert_array_equal(t, a["ending_utc"])
                np.testing.assert_array_equal(b["lag_fill"], a["lag_fill"])
                np.testing.assert_array_equal(a["ids"], b["context"])
                np.testing.assert_array_equal(np.diff(t), np.full(23, np.timedelta64(1, "h")))
                if t[0].astype("datetime64[h]").astype(int) % 24 != 1:
                    raise ValueError("expected UTC day")
                speed = b["speed"]
                checkpoint_id = [
                    *b["inputs"],
                    b["exposure_sha256"].item(),
                    b["sources_sha256"].item(),
                    "observed",
                ]
                for i, time in enumerate(t):
                    np.testing.assert_array_equal(
                        restore(folder / "maps", time, checkpoint_id, speed.shape[1:]), speed[i]
                    )
                ii, jj = np.where(t[:, None] == ref["ending_utc"][None, :])
                if len(ii) == 0:
                    raise ValueError("no reference overlap")
                delta = abs(speed[ii] - comparison[jj])
                print(
                    "GP overlap",
                    len(ii),
                    "max",
                    delta.max(),
                    "counts",
                    b["context_count"].min(),
                    b["context_count"].max(),
                )
                np.testing.assert_allclose(speed[ii], comparison[jj], atol=1e-5, rtol=0)
                seen.extend(jj)
                previous = {
                    k: a[k][-1:]
                    for k in ("NWP_WSPEED_m1h_10M_AV", "NWP_WSPEED_10M_AV", "ending_utc")
                }
                previous["ids"] = a["ids"]
        np.testing.assert_array_equal(seen, np.arange(len(comparison)))
    print("halos and reference verified")


if __name__ == "__main__":
    {"resume": verify_resume, "cycles": verify_cycles}[sys.argv[1]](*map(Path, sys.argv[2:]))
