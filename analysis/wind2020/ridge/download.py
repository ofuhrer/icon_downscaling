"""Bounded sequential IMIS retrieval from the WSL Institute for Snow and Avalanche Research SLF."""

import numpy as np
from geometry import stations
import requests
import time
import re
from pathlib import Path

url = "https://measurement-data.slf.ch/imis/data/by_station/"
out = Path("obs")
out.mkdir(exist_ok=True)


def read(code):
    if (out / (code + ".csv")).exists():
        return
    n = int(
        re.search(r">" + code + r"\.csv</a>.*?([0-9]+)\s*$", Path("files.html").read_text(), re.M)[
            1
        ]
    )

    def part(a, b):
        time.sleep(0.55)
        resp = requests.get(
            url + code + ".csv", headers={"Range": f"bytes={max(a, 0)}-{b}"}, timeout=35
        )
        resp.raise_for_status()
        assert resp.status_code == 206
        return resp.content

    tail = part(n - 13000000, n - 1)
    rows = tail.splitlines()
    if len(tail) < n:
        head = part(0, 1600).splitlines()[0]
        rows = rows[1:]
        if rows[2].split(b",")[1] > b"2020" and n > 13000000:
            rows = part(n - 24000000, n - 13000000 + 250).splitlines()[1:-1] + rows
    else:
        head = rows.pop(0)
    cols = head.decode().split(",")
    lines = [
        x
        for x in rows
        if (b",2020-" in x or b",2021-01-01 00:00" in x or b",2022-05-" in x)
        and len(x.split(b",")) == len(cols)
    ]
    print(code, len(lines), cols[:8] if code in ("DTR2", "ADE3", "DTR1") else "", flush=True)
    (out / (code + ".csv")).write_bytes(b"\n".join([head, *lines]))


if __name__ == "__main__":
    for local, remote in [
        ("slf.csv", "https://measurement-data.slf.ch/imis/stations.csv"),
        ("files.html", url),
    ]:
        if not Path(local).exists():
            response = requests.get(remote, timeout=30)
            response.raise_for_status()
            Path(local).write_bytes(response.content)
    s = stations().reset_index()
    priority = "DTR1 DTR2 FAE1 FAE2 ADE3 PAR2 WFJ2 GUT1 GUT2 LUK1 LUK2 ANV1 ANV3 NEN1 NEN2 NEN3 BED1 BED2 BED4 GOM1 GOM2 DAV1 DAV2 ELA1 ELA2".split()
    ids = []
    for _, p in s[(s.station_type == "WIND") & s.active].iterrows():
        near = s[
            (np.hypot(s.x - p.x, s.y - p.y) < 1800) & (s.elevation < p.elevation - 100) & s.active
        ]
        ids.append(p.station_code)
        ids += near.station_code.tolist()
    for code in dict.fromkeys(priority + ids):
        try:
            read(code)
        except Exception as e:
            print("err", code, str(e)[:120], flush=True)
