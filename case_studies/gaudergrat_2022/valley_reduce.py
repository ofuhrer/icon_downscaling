"""Recover the four device-side wind targets, final state and 10 m diagnostics."""

import json
from pathlib import Path
import re
import struct
import sys

import netCDF4 as nc
import numpy as np


def targets(root, count, size=161):
    files = sorted(root.glob("valley-*.bin"))
    assert len(files) == 4
    uv = np.full((count, 4, 2, size, size), np.nan, "f4")
    seconds = []
    for file in files:
        times = []
        with file.open("rb") as f:
            for t in range(count):
                for k in range(4):
                    stage, lx, hx, ly, hy, clock = struct.unpack("<5id", f.read(28))
                    assert stage == k + 1
                    if not (t + k):
                        print(file.name, lx, hx, ly, hy)
                    ny, nx = hy - ly + 1, hx - lx + 1
                    block = np.fromfile(f, "<f4", count=nx * ny * 2).reshape(2, ny, nx)
                    assert np.isfinite(block).all()
                    times.append(clock)
                    region = uv[t, k, :, ly - 1 : hy, lx - 1 : hx]
                    assert region.shape == block.shape and np.isnan(region).all()
                    region[:] = block
            assert f.read(1) == b""
        seconds.append(times)
    delta = np.array(seconds).reshape(4, count, 4) - seconds[0][0]
    expected = np.maximum(0, np.arange(count) - 1) * 3600
    print("solve times", delta[0, :4, 0], delta[0, -1, 0], "expected", expected[-1])
    assert np.allclose(delta, expected[None, :, None], atol=1, rtol=0)
    assert np.isfinite(uv[:, :, :, 3:-3, 3:-3]).all()
    return uv


def read(root):
    m = json.loads((root / "segment.json").read_text())
    assert m["status"] == "complete" and not m["validation_warnings"] and m["wind_iterations"] == 6
    assert Path(m["restart"]).stat().st_size and m["restart_time"] == m["end"]
    name = (root / "column_mode.txt").read_text().strip()
    if name in ("tpi-on", "tpi-off"):
        assert m["hicar_commit"] == "e0ad61941d6e4a02ea9cd2bf6d62d5beb37d435d"
    else:
        assert name in ("valley-off", "valley-stock", "valley-sync")
        assert m["hicar_commit"] == "09350c3c7f52c9950385442cec7f7a019fbad8d9"
    config = (root / "input.nml").read_text()
    assert (
        "thermal = .True." if name in ("valley-stock", "valley-sync") else "thermal = .False."
    ) in config
    assert "Sx = .True." in config
    count = m["forcing_records"]
    residual = np.array(
        re.findall(r"adjoint conservation: relative_Bq=\s*(\S+)", (root / "model.out").read_text()),
        float,
    )
    assert len(residual) == count and np.max(residual) <= 2e-5
    uv = targets(root, count)
    print(name, "max thermal component delta", np.nanmax(abs(uv[:, 2] - uv[:, 1])))
    if name != "valley-sync":
        np.testing.assert_array_equal(uv[:, 2], uv[:, 1])
    else:
        assert np.nanmax(abs(uv[:, 2] - uv[:, 1])) > 0.01
    stamps = []
    model = []
    surface = []
    for path in sorted((root / "output").glob("*.nc")):
        with nc.Dataset(path) as f:
            t = f["time"]
            stamps.extend(
                nc.date2num(nc.num2date(t[:], t.units), "seconds since 2022-05-02 00:00:00")
            )
            u, v = (f[k][:, 0].filled(np.nan) for k in ("u", "v"))
            model.append(
                np.stack([(u[:, :, 1:] + u[:, :, :-1]) * 0.5, (v[:, 1:] + v[:, :-1]) * 0.5], axis=1)
            )
            surface.append(np.stack([f[k][:].filled(np.nan) for k in ("u10m", "v10m")], axis=1))
    np.testing.assert_array_equal(np.rint(stamps), np.arange(12 * (count - 1) + 1) * 300)
    model, surface = map(np.concatenate, [model, surface])
    assert np.isfinite(model).all() and np.isfinite(surface).all()
    print(
        "max step mismatch",
        np.nanmax(abs(model[::12, :, 40:121, 40:121] - uv[:, 3, :, 40:121, 40:121])),
    )
    print("target stages at point", np.hypot(uv[:, :, 0, 110, 80], uv[:, :, 1, 110, 80])[:3])
    out = Path(root.name + ".npz")
    tmp = out.with_suffix(".part.npz")
    # Keep only the unblended interior plus a two-cell margin for the trace.
    np.savez_compressed(
        tmp,
        mode=name,
        uv=uv[:, :, :, 38:123, 38:123],
        residual=residual,
        model=model[:, :, 38:123, 38:123],
        surface=surface,
    )
    with np.load(tmp) as check:
        for k in ("uv", "model", "surface", "residual"):
            assert np.isfinite(check[k]).all()
    tmp.rename(out)
    out.with_suffix(".ready").touch()


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        read(Path(arg))
