"""Extract the dated mast positions for replaying the first two days."""

from pathlib import Path
import sys
import numpy as np

from .produce import digest
from .replay import save


def prepare(folder):
    coords = folder / "coords.npz"
    with np.load(coords) as a, np.load(folder / "observed.npz") as obs:
        if digest(coords) != obs["coords_sha"] or not set(a["ids"]) <= set(a["excluded"]):
            raise ValueError("unmatched locations")
        np.testing.assert_array_equal(a["ids"], obs["ids"])
        save(Path("locations.npz"), ids=a["ids"], excluded=a["excluded"], e=a["e"][0], n=a["n"][0])


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
