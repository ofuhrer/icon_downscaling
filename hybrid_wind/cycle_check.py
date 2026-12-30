"""Verify reconstructed archived-day weather and station posteriors, including 00 UTC."""

from pathlib import Path
import sys
import numpy as np

from .hindcast import station_sx
from .portable import Frozen


def check(source, cycle, model, archive=None):
    gp = Frozen(model)
    context = source / "annual-context.npz"
    with np.load(archive or context) as c, np.load(cycle) as a, np.load(context) as topo:
        np.testing.assert_array_equal(c["context"], topo["context"])
        np.testing.assert_array_equal(c["ids"], topo["ids"])
        ids = a["ids"]
        ix = [list(c["context"]).index(k) for k in ids]
        if set(ids) & set(c["ids"]):
            raise ValueError("holdout in network")
        t = a["ending_utc"]
        offsets = ((t - np.datetime64("2020-01-01T00")) / np.timedelta64(1, "h")).astype(int)
        rows = np.searchsorted(c["t"], offsets)
        if (
            np.any(rows >= len(c["t"]))
            or np.any(a["lag_fill"])
            or not (np.diff(t) == np.timedelta64(1, "h")).all()
        ):
            raise ValueError("expected consecutive unfilled hours in reference")
        np.testing.assert_array_equal(
            np.datetime64("2020-01-01T00") + offsets.astype("timedelta64[h]"), t
        )
        np.testing.assert_array_equal(c["t"][rows], offsets)
        n = len(ids)
        nc = len(c["context"])
        nt = len(c["ids"])
        use = ix + list(range(nc, nc + nt))
        obs = c["y"][rows][:, ix]
        rec = {
            k: a[k][:, :n].copy() if k.startswith("NWP_") else a[k][:, None]
            for k in a.files
            if k.startswith(("NWP_", "WRI_", "TIME_"))
        }
        arrays = []
        for k in gp.names:
            a0 = c[k]
            v = np.broadcast_to(a0, (len(c["t"]), nc + nt))[np.ix_(rows, use)]
            arrays.append(v)
        ref = np.stack(arrays, axis=2)
        rebuilt = ref[:, :n].copy()
        for j, k in enumerate(gp.names):
            if k == "NWP_SX_500M_10M":
                rebuilt[:, :, j] = np.stack(
                    [
                        station_sx({key: v[i] for key, v in rec.items()}, topo, ix)
                        for i in range(len(rows))
                    ]
                )
            elif not k.startswith("TOPO_"):
                rebuilt[:, :, j] = rec[k]
            else:
                continue
            d = abs(ref[:, :n, j] - rebuilt[:, :, j])
            if not np.isfinite(d).all():
                raise ValueError(("incomplete predictor", k))
            if k.startswith(("WRI_", "TIME_")):
                np.testing.assert_allclose(d, 0, atol=1e-6)
            print(k, "mean max lastmax", d.mean(), d.max(), d[-1].max())
        delta = []
        for i in range(len(rows)):
            p0, p1 = [
                gp.predict(
                    gp.condition(network, obs[i], "observed" if archive else "replay"), ref[i, n:]
                )[0]
                for network in (ref[i, :n], rebuilt[i])
            ]
            delta.append(abs(p0 - p1))
        print("GP context only, mean max lastmax", np.mean(delta), np.max(delta), np.max(delta[-1]))


if __name__ == "__main__":
    check(*(Path(k) for k in sys.argv[1:]))
