"""Test whether six existing REA-L means explain vector gains on two development days."""

from datetime import datetime
from pathlib import Path
import sys

import numpy as np

from .daily import sealed
from .produce import digest, period
from .replay import read_messages, save

CASES = {
    "20200211": (
        6033494,
        6033553,
        "23dc0ece7cb21184d020e50aa1926566c0bfda596b43230b4bfb282ec8c1058b",
    ),
    "20200715": (
        6033541,
        6033554,
        "284965e6978b31bf0d03b61070e904e5b931de04a2366da8166c575f47fd84ee",
    ),
}


def retention(u, v):
    """Resultant speed divided by average speed, in [0, 1]."""
    if u.shape != v.shape or u.ndim != 3 or u.shape[1] != 6 or not np.isfinite(u + v).all():
        raise ValueError("expected six finite component pairs per hour")
    mean = np.hypot(u, v).mean(axis=1)
    result = np.hypot(u.mean(axis=1), v.mean(axis=1))
    if (mean <= 0).any() or (result > mean + 1.0e-10).any():
        raise ValueError("invalid subhourly speeds")
    return np.minimum(result / mean, 1)


def extract(root, stamp):
    cycle, dense, sha = CASES[stamp]
    folder = root / "data" / f"cycle-{cycle}"
    source = folder / stamp
    day = datetime.strptime(stamp, "%Y%m%d")
    sample = sealed(root / "hybrid" / f"dense-{dense}", "sample")
    if digest(sample) != sha or not (source / "input.ready").is_file():
        raise ValueError("wrong control or unpublished input")
    weights = folder / "weights.npz"
    weather = sealed(folder, "cycle")
    with np.load(weather) as p, np.load(weights) as w, np.load(sample) as s:
        ends = np.array(period(day, 24)[1:], dtype="datetime64[s]")
        for a in (p, s):
            np.testing.assert_array_equal(a["ending_utc"], ends)
        if p["weights"] != digest(weights) or p["inputs"][list(p["days"]).index(stamp)] != digest(
            source / "input.json"
        ):
            raise ValueError("unverified weights or GRIB manifest")
        np.testing.assert_array_equal(w["ids"], p["ids"])
        i = np.floor((s["e"] - 2474000) / 1000).astype(int)
        j = np.floor((s["n"] - 1059000) / 1000).astype(int)
        loc = len(w["ids"]) + np.ravel_multi_index((j, i), (265, 370))
        date, f = read_messages(source, w["ix"][loc], w["w"][loc], averages_only=True)
        if date != stamp or set(f) != {"NWP_U_10M_AV", "NWP_V_10M_AV"}:
            raise ValueError("wrong wind inputs")
        parts = []
        for letter in ("u", "v"):
            seq = f[f"NWP_{letter.upper()}_10M_AV"]
            np.testing.assert_array_equal(sorted(seq), np.arange(10, 1441, 10))
            arr = np.stack([seq[t] for t in sorted(seq)]).reshape(24, 6, -1)
            np.testing.assert_array_equal(arr.mean(axis=1).astype("f4"), s["rea_" + letter])
            parts.append(arr)
        r = retention(*parts)
        save(
            Path("sample.npz"),
            ids=s["ids"],
            ending_utc=ends,
            product_sha=s["product_sha"],
            posterior_sha=s["posterior_sha"],
            control=sha,
            ratio=r,
            weather=digest(weather),
        )
        print(stamp, "matched", r.size * 2, "components, retention", r.min(), r.mean(), r.max())


def score(folder, paired):
    with np.load(sealed(folder, "sample")) as s, np.load(paired) as p:
        date = (p["ending_utc"][0] - np.timedelta64(1, "h")).astype("datetime64[D]")
        if s["control"] != CASES[str(date).replace("-", "")][2]:
            raise ValueError("wrong development sample")
        for key in ["ids", "ending_utc", "product_sha", "posterior_sha"]:
            np.testing.assert_array_equal(s[key], p[key])
        r = s["ratio"]
        u, v = p["rea_u"].astype(float), p["rea_v"].astype(float)
        q = np.hypot(u, v)
        if r.shape != q.shape or not ((q > 1.0e-6) & (r >= 0) & (r <= 1)).all():
            raise ValueError("invalid wind direction or retention")
        scale = 0.25 + 0.75 * p["gp"].astype(float) / q
        speed, x, y = np.moveaxis(p["measured"], -1, 0)
        vectors = dict(
            rea=(u, v),
            blend=(u * scale, v * scale),
            turning=(u * scale * r, v * scale * r),
            hybrid=(p["hybrid_u"], p["hybrid_v"]),
            hicar=(p["hicar_u"], p["hicar_v"]),
        )
        errors = {k: np.hypot(a - x, b - y) for k, (a, b) in vectors.items()}
        for name, mask in [
            ("all", np.isfinite(speed)),
            ("light", speed < 1),
            ("strong", speed > 8),
        ]:
            if mask.any():
                print(
                    date,
                    name,
                    mask.sum(),
                    {k: round(err[mask].mean().item(), 5) for k, err in errors.items()},
                )
        j = p["smn"]
        delta = np.nanmean((errors["turning"] - errors["blend"])[:, j], axis=0)
        print("equal-site change", delta.mean(), "improved", (delta < 0).sum(), "of", len(delta))


if __name__ == "__main__":
    action, first, second = sys.argv[1:]
    if action == "extract":
        extract(Path(first), second)
    elif action == "score":
        score(Path(first), Path(second))
    else:
        raise ValueError("expected extract or score")
