"""Check a day against a shorter pilot at the same UTC start."""

from pathlib import Path
import sys

import numpy as np

from .daily import sealed
from .daily_product import match_reference, published
from .produce import digest


def initial(short, full, times):
    if len(times) != 24 or not np.all(np.diff(times) == np.timedelta64(1, "h")):
        raise ValueError("need a complete day")
    ends = short["ending_utc"]
    if not 0 < len(ends) < 24:
        raise ValueError("not a shorter pilot")
    np.testing.assert_array_equal(ends, times[: len(ends)])
    np.testing.assert_array_equal(full["ending_utc"], times)
    keys = [k for k in full if k.startswith(("NWP_", "WRI_", "TIME_"))]
    if not keys or set(short.keys()) != set(full.keys()):
        raise ValueError("different predictors")
    for key in ["ids", "weights"]:
        np.testing.assert_array_equal(short[key], full[key])
    for key in ["lag_fill", *keys]:
        np.testing.assert_array_equal(short[key], full[key][: len(ends)])
    print("matched predictors", len(keys), "hours", len(ends))
    return len(ends)


def run(short, full, reference, day):
    weather = [sealed(d, "cycle") for d in (short, full)]
    post = [sealed(d, "posterior") for d in (short, full)]
    path, m, ident = published(day)
    _, other, _ = published(reference)
    match_reference(path, m, ident, reference)
    with (
        np.load(weather[0]) as a,
        np.load(weather[1]) as b,
        np.load(post[0]) as p,
        np.load(post[1]) as q,
    ):
        n = initial(a, b, q["ending_utc"])
        for x, y, source, w, j, folder, manifest in [
            (p, a, short, weather[0], 0, reference, other),
            (q, b, full, weather[1], 1, day, m),
        ]:
            np.testing.assert_array_equal(x["ending_utc"], y["ending_utc"])
            np.testing.assert_array_equal(x["context"], y["ids"])
            if (
                x["inputs"][0] != digest(w)
                or x["sources_sha256"] != digest(source / "sources")
                or x["policy"] != "observed"
            ):
                raise ValueError("posterior identity")
            target = folder / "target.npz"
            if digest(target) != manifest["inputs"][manifest["hours"] + 2]:
                raise ValueError("changed target")
            with np.load(target) as t:
                if t["posterior_sha256"] != digest(post[j]):
                    raise ValueError("wrong target")
                for key in ("ending_utc", "context_count", "lag_fill"):
                    np.testing.assert_array_equal(t[key], x[key])
                np.testing.assert_array_equal(t["speed_m_s"], x["speed"])
        for key in ("x", "y", "context", "exposure_sha256"):
            np.testing.assert_array_equal(p[key], q[key])
        np.testing.assert_array_equal(p["inputs"][1:], q["inputs"][1:])
        for key in ["lag_fill", "context_count", "speed"]:
            np.testing.assert_array_equal(p[key], q[key][:n])
        print("verified all overlapping GP and product cells", n)


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
