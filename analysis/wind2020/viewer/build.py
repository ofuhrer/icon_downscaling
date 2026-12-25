"""Build the web atlas and single-file copy from the annual wind analysis."""

import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np


def geometry(g):
    mask = g["interior"]
    i, j = np.nonzero(mask)
    east, north = g["a"], g["b"]
    assert east.shape == north.shape == (1431, 2061)
    x = (east[mask].astype(float) - 2659000) / 200000
    y = (north[mask].astype(float) - 1191500) / 200000
    terms = np.stack(
        [np.ones_like(x), x, y, x * x, x * y, y * y, x**3, x * x * y, x * y * y, y**3], axis=-1
    )
    targets = np.stack([i, j], axis=-1)
    coef = np.linalg.lstsq(terms[::31], targets[::31], rcond=None)[0]
    assert np.max(abs(terms @ coef - targets)) < 0.01
    # Lossless second differences of the LV95 cell centres at float32 precision.
    # Keep only the geographic geometry. No station data enter the site.
    encoded = []
    for grid in [east, north]:
        fixed = (grid.ravel() * 16).astype("<i4")
        assert np.array_equal(fixed / 16, grid.ravel())
        for _ in range(2):
            fixed = np.diff(fixed, prepend=np.int32(0))
        encoded.append(fixed.astype("<i4").tobytes())
    return coef.T.tolist(), b"".join(encoded)


def build(inputs, output):
    site = output / "web"
    site.mkdir(exist_ok=True, parents=True)
    g = np.load(inputs / "grid.npz")
    coef, centres = geometry(g)
    sources = [np.load(inputs / f"atlas{key}.npz")["annual"] for key in "HMR"]
    masks = [g["interior"], g["swiss"], g["swiss"]]
    assert masks[1].shape == (1060, 1480)
    remote, embedded = [], []

    def add(name, raw):
        data = gzip.compress(raw, compresslevel=6, mtime=0)
        filename = f"{name}-{hashlib.sha256(data).hexdigest()[:16]}.bin"
        (site / filename).write_bytes(data)
        embedded.append(base64.b64encode(data).decode())
        remote.append(filename)

    for idx in range(8):
        layers = []
        for source, mask in zip(sources, masks):
            values = source[idx]
            assert np.isfinite(values).all() and values.min() >= 0 and values.max() <= 100
            plane = np.zeros(mask.shape, "<u2")
            plane[mask] = np.rint(values * 100).astype("<u2") + 1
            layers.append(plane.tobytes())
        add(f"field-{idx}", b"".join(layers))
    add("centres", centres)
    here = Path(__file__).parent
    html = (here / "template.html").read_text()
    js = (here / "viewer.js").read_text()
    html = html.replace("VIEWER_SCRIPT", js).replace("POLY_MATRIX", json.dumps(coef))
    for path, items, offline in [
        (site / "index.html", remote, False),
        (output / "Wind atlas.html", embedded, True),
    ]:
        page = html.replace("DATA_BYTES", json.dumps(items)).replace(
            "OFFLINE_MODE", json.dumps(offline)
        )
        if not offline:
            page = page.replace("<!--GAUDERGRAT-->", '<br /><a href="gaudergrat.html" '
                                'style="color:#006860;font-weight:600">Gaudergrat wind explorer · May 2022 →</a>')
        path.write_text(page)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="directory with grid.npz and atlas{H,M,R}.npz")
    parser.add_argument("output", type=Path, help="build directory outside source control")
    args = parser.parse_args()
    build(args.inputs, args.output)
