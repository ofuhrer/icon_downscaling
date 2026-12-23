"""Test sensitivity of the crest signal to LV95 grid placement."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

out = Path(sys.argv[1])
events = pd.read_csv(out / "episodes.csv")
rows = []
for dx in (200, 100, 50):
    n = 4000 // dx
    for shift in (-25, 0, 25):
        suffix = f"-phase{shift:+d}" if shift else ""
        d = np.load(f"mlwind-{dx}{suffix}.npz")
        xm, ym = d["x"][0] - dx/2, d["y"][0] - dx/2
        field = d["withheld"][:, :n*n].reshape(-1, n, n)
        for sign in [-1, 1]:
            hours = np.unique(events.hour[events.sign == sign])
            s = np.arange(-315, 315, 1) + 0.5
            i = np.floor((2779824 - sign*s*np.sqrt(.75) - xm) / dx).astype(int)
            j = np.floor((1192219 + sign*s*.5 - ym) / dx).astype(int)
            p = field[hours].mean(0)[j,i].reshape(7,90).mean(1)
            rows.append(dict(dx=dx, shift_NE_m=shift, flow="SE" if sign < 0 else "NW",
                             approach=p[0], crest=p[3], lee=p[-1],
                             excess=p[3] - (p[0]+p[-1]) / 2))
pd.DataFrame(rows).to_csv(out / "alignment.csv", index=False, float_format="%.4f")
