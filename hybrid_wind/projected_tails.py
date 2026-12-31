"""Test only the empirical lower endpoint after projection at reserved sites."""

from pathlib import Path
import sys

import numpy as np
import pandas as pd

from .bounded_replay import REFERENCE
from .conditional import correct
from .conditional_grid import CASES
from .conditional_grid_score import reference
from .daily import sealed
from .empirical_limits import predict
from .envelope import ANNUAL, EXPANDED, envelope
from .holdout import MODEL
from .interval_transfer import evaluate
from .portable import Frozen
from .produce import digest
from .projected_intervals import new_rows, read_days
from .variance import intervals


def compare(gp, day, d, cell_tpi, base, empirical, subset=None):
    args = (d["gp"], d["rea"], cell_tpi, d["mu"], d["sd"])
    # Recover the unrounded GP estimate before interpolating either lattice.
    mean = gp.moments(d["mu"], d["sd"])[0]
    np.testing.assert_allclose(mean, args[0], atol=1e-5, rtol=0)
    args = (mean, *args[1:])
    a, b = correct(base, *args)
    center = gp.moments(a, b)[0]
    lo, hi = intervals(gp, a, b)
    ctrl = envelope(lo, hi, center, d["hybrid"])
    other = predict(gp, empirical, *args)[0]
    trial = envelope(other, hi, center, d["hybrid"])
    np.testing.assert_array_equal(trial[1], ctrl[1])
    obs = d["obs"]
    for group, mask in (
        ("all", True),
        ("high", d["tpi"] > 50),
        ("valley", d["tpi"] < -50),
        ("strong", obs > 8),
    ):
        ok = np.isfinite(obs) & mask
        if subset is not None:
            ok &= subset[:, None]
        if not ok.any():
            continue
        for method, (left, right) in (("moment", ctrl), ("lower_only", trial)):
            yield dict(
                day=day, group=group, method=method, **evaluate(obs[ok], left[ok], right[ok])
            )


def run(h, samples=None, prior=None):
    q = h / "quantiles-aa19cde"
    model = h / "portable-be2fa5e/frozen.npz"
    if digest(model) != MODEL:
        raise ValueError("changed GP")
    gp = Frozen(model)
    fits = {}
    for year, base, sha, emp in [
        (
            2020,
            "extra-check-958211d",
            EXPANDED,
            "3a05a50f0ae2597b9f4a17350b13bdc3f8944d45c2477a7718d0249f09acf035",
        ),
        (
            2019,
            "mast-transfer-93be8a6",
            ANNUAL,
            "b9243d3aeb60a3243bfdb9b61ef47fe42164ca8ce245c69a8b70731e1dab384c",
        ),
    ]:
        paths = h / base / "tables.npz", q / str(year) / "tables.npz"
        if tuple(map(digest, paths)) != (sha, emp):
            raise ValueError("wrong calibration")
        with np.load(paths[0]) as first, np.load(paths[1]) as second:
            for key in second.files:
                fits[key] = first[key], second[key]
    records = []
    for day, (job, sha) in REFERENCE.items():
        path = sealed(h / f"conditional-{job}", "sample")
        if digest(path) != sha:
            raise ValueError("wrong control")
        d = reference(h, day)
        with np.load(path) as ctrl:
            if not records:
                ids, tpi = ctrl["ids"], ctrl["tpi"]
            np.testing.assert_array_equal(ctrl["ids"], ids)
            np.testing.assert_array_equal(ctrl["tpi"], tpi)
            np.testing.assert_array_equal(d["ids"], ids)
            np.testing.assert_array_equal(d["hybrid"], ctrl["control_speed"])
            np.testing.assert_array_equal(d["ending_utc"], ctrl["ending_utc"])
        fit = CASES[day][2] if day.startswith("2020") else "expanded"
        records.extend(compare(gp, day, d, tpi, *fits[fit]))
    if samples is not None:
        d = read_days(h, samples)
        np.testing.assert_array_equal(d["ids"], ids)
        records.extend(compare(gp, "2019", d, tpi, *fits["expanded"]))
        if prior is not None:
            keep = new_rows(d["ending_utc"], samples / "selection.json", prior / "selection.json")
            records.extend(compare(gp, "added", d, tpi, *fits["expanded"], subset=keep))
    df = pd.DataFrame(records)
    df.to_csv("tails.csv", mode="x", index=False)
    print(df[df.group == "all"].round(5).to_string(index=False))


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
