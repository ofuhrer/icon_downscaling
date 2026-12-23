"""Check paired 32 km runs after both segments close. Extract wind targets and core volumes."""

import json
from pathlib import Path
import sys

import numpy as np

import valley_reduce


def audit(control, treatment):
    for folder, mode in [(control, "tpi-on"), (treatment, "tpi-off")]:
        assert (folder / "column_mode.txt").read_text().strip() == mode
        assert "adjoint_projection [PASSED]" in (folder / "column_test.log").read_text()

    def config(folder):
        return (folder / "input.nml").read_text().replace(str(folder), "<RUN>")

    assert config(control) == config(treatment)
    meta = [json.loads((r / "segment.json").read_text()) for r in (control, treatment)]
    for k in [
        "static",
        "executable",
        "hicar_commit",
        "output_times",
        "start",
        "end",
        "forcing_records",
    ]:
        assert meta[0][k] == meta[1][k], k
    for r in [control, treatment]:
        valley_reduce.read(r)
    with np.load(control.name + ".npz") as a, np.load(treatment.name + ".npz") as b:
        on, off = a["uv"], b["uv"]
        np.testing.assert_array_equal(on[:, 0], off[:, 0])
        # At cold start, activating the TPI factor halves both components at the
        # northern valley point. Away from valleys directional Sx remains active.
        np.testing.assert_allclose(on[0, 1, :, 72, 42] * 2, off[0, 1, :, 72, 42], atol=1e-5)
        assert np.linalg.norm(off[0, 1, :, 72, 42]) > 0.1
        assert np.max(np.abs(off[:, 0] - off[:, 1])) > 0.01
        for key, record in [("on", a), ("off", b)]:
            err = np.abs(record["model"][::12] - record["uv"][:, 3]).max()
            assert err < 0.001
            print(
                key,
                "max projection to endpoint mismatch",
                err,
                "max residual",
                record["residual"].max(),
                "max surface speed",
                np.hypot(*record["surface"].transpose(1, 0, 2, 3)).max(),
            )
        print("Maximum directional Sx change", np.abs(off[:, 0] - off[:, 1]).max())
        print("Max 10 m component response", np.abs(b["surface"] - a["surface"]).max())
        assert np.max(np.abs(b["surface"] - a["surface"])) > 0.01
    Path("pair.ready").touch()


if __name__ == "__main__":
    audit(*(Path(p).resolve() for p in sys.argv[1:]))
