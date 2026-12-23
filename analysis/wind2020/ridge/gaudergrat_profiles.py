"""Generate an offline, keyboard-navigable scan comparison from the screened data."""

import os
from pathlib import Path
import pandas as pd
import numpy as np
from gaudergrat import BINS, COLS

out = Path(os.environ["OUT"])
d = pd.read_csv(out / "scans.csv", parse_dates=["rhe_clock", "rhi_clock"])
d = d[d.accepted].copy()
options = []
panels = []
for i, row in enumerate(d.itertuples(index=False, name=None)):
    q = pd.Series(row, index=d.columns)
    sign = 1 if q.upper_reference > 0 else -1
    direction = "NW" if sign == 1 else "SE"
    low = q[COLS].to_numpy(float)[::sign] * sign
    high = q[["upper_" + k for k in COLS]].to_numpy(float)[::sign] * sign
    flag = low[3] >= 0.5 and max(low[-2:]) <= -0.25
    title = f"{q.rhe_clock:%d May  %H:%M:%S}   ·   toward {direction}" + (
        "   ·   opposite sign" if flag else ""
    )
    options.append(f'<option value="{i}">{title}</option>')

    def x(j):
        return 65 + 117 * j

    def y(speed):
        return 268 - 56 * speed

    svg = [
        '<svg viewBox="0 0 830 455" role="img" aria-label="Sign-aligned radial velocity by distance from crest">'
    ]
    for speed in range(-2, 5):
        c = "#708897" if speed == 0 else "#dce5ed"
        svg.append(
            f'<path d="M50 {y(speed)} H790" stroke="{c}"/><text x="32" y="{y(speed) + 5}">{speed}</text>'
        )
    for j, metres in enumerate(BINS):
        svg.append(f'<text x="{x(j)}" y="403">{metres}</text>')
    svg.append(
        '<path d="M416 50 V380" stroke="#798b9b" stroke-dasharray="4 4"/><text x="416" y="439">Distance in the direction of flow aloft (m)</text>'
    )
    for k, (v, c, label) in enumerate(
        [
            (low, "#ad450d", f"Lower sweep   ·   {q.rhe_clock:%H:%M:%S}"),
            (high, "#176993", f"Upper section   ·   {q.rhi_clock:%H:%M:%S}"),
        ]
    ):
        svg.append(f'<text x="{206 + 390 * k}" y="24" fill="{c}" font-weight="bold">{label}</text>')
        for j, val in enumerate(v):
            if np.isfinite(val):
                assert -2 < val < 4.18
                if j and np.isfinite(v[j - 1]):
                    svg.append(
                        f'<path d="M{x(j - 1)} {y(v[j - 1])} L{x(j)} {y(val)}" stroke="{c}" stroke-width="3"/>'
                    )
                svg.append(
                    f'<circle cx="{x(j)}" cy="{y(val)}" r="6" fill="{c}"><title>{label} · {BINS[j]} m · {val:.2f} m/s</title></circle>'
                )
    svg.append("</svg>")
    panels.append(
        f"<section hidden><p>Reference toward {direction} at {abs(q.upper_reference):.2f} m/s. Lower sweep at −270 m, crest and +270 m &nbsp; <b>{low[0]:.2f} → {low[3]:.2f} → {low[6]:.2f} m/s</b></p>{''.join(svg)}</section>"
    )
assert len(panels) == 43
html = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Gaudergrat | Individual scans</title>
<style>body{max-width:910px;margin:2em auto;padding:0 16px;background:#f6f9fa;color:#142f43;font:16px/1.52 system-ui}h1{font-size:clamp(24px,4vw,33px);margin:.2em 0}button,select{border:1px solid #9eb8c5;border-radius:6px;background:white;padding:8px;color:inherit;font:inherit;max-width:100%;cursor:pointer}button:hover{background:#ddebee}section{background:white;border:1px solid #d5e0e6;border-radius:8px;padding:0 12px;margin:1em 0}text{font:16px system-ui;text-anchor:middle}svg{width:100%}small{color:#405d72}a{color:#006666}nav{display:flex;gap:6px;flex-wrap:wrap;align-items:center}</style>
<small>GAUDERGRAT &nbsp; / &nbsp; MAY 2022</small><h1>Individual cross-ridge scans</h1>
<p>Radial velocity in m/s. Positive follows the upper reference. Negative points against it. The ridge is at zero and the right side is downstream. Times follow the lidar files.</p>
<nav><button id="prev">Previous</button><select aria-label="Sweep" id="pick">OPTIONS</select><button id="next">Next</button><small id="counter"></small></nav>
<nav style="margin-top:8px">Examples <button data-case="02 May  14:09">Uniform flow</button><button data-case="02 May  16:39">2 May sign change</button><button data-case="03 May  12:39">3 May sign change</button></nav>
PANELS
<p>Orange shows the 2,306 m sweep. Blue shows the 2,340–2,400 m section recorded about four minutes earlier. Gaps indicate failed quality checks. Hover over a point for its value. The scan footprints differ. Neither measures 10 m speed.</p>
<small>Derived from <a href="https://doi.org/10.16904/envidat.481">Reynolds, Lehning, Mott &amp; Haugeneder (2024)</a>. Terrain © swisstopo. “Opposite sign” flags a crest component ≥0.5 m/s with both downstream bins at 180 and 270 m ≤−0.25 m/s.</small>
<script>
const pick=document.querySelector('#pick'),panels=Array.from(document.querySelectorAll('section'));
function show(index){const i=(index+panels.length)%panels.length;pick.selectedIndex=i;panels.forEach((s,j)=>s.hidden=i!==j);document.querySelector('#counter').textContent=(i+1)+' / '+panels.length}
pick.onchange=()=>show(pick.selectedIndex);
document.querySelector('#prev').onclick=()=>show(pick.selectedIndex-1);
document.querySelector('#next').onclick=()=>show(pick.selectedIndex+1);
document.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>show(Array.from(pick.options).findIndex(o=>o.textContent.startsWith(b.dataset.case))));
document.querySelector('[data-case^="02 May  16"]').click();
</script></html>"""
(out / "profiles.html").write_text(
    html.replace("OPTIONS", "".join(options)).replace("PANELS", "".join(panels))
)
