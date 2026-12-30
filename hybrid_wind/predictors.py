"""Check one narrow set of historical MLWind predictors on the native grid."""

from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import json
import os
import subprocess


def parameter_ids():
    import yaml

    table = Path("/user-environment/env/rea-l-ch1/share/metkit/paramids.yaml")
    params = {
        v[0].lower(): int(k)
        for k, v in yaml.safe_load(table.read_text()).items()
        if int(k) >= 500000
    }
    params["asob_s"] = 500078
    return params


def categories(averages, hours):
    return [
        ("averages", "sfc", [], averages, ["u_10m_av", "v_10m_av"]),
        (
            "surface",
            "sfc",
            [],
            hours,
            "ashfl_s asob_s cape_ml cape_mu cin_mu cin_ml dursun u_10m v_10m z0".split(),
        ),
        ("model", "ml", [71, 80], hours, ["u", "v", "t", "w"]),
        ("pressure", "pl", [700, 850], hours, ["u", "v", "t"]),
    ]


def retrieve(day, averages, hours):
    import eccodes as ec

    params = parameter_ids()
    base = f"retrieve,class=rd,stream=reanl,expver=r001,model=icon-rea-l-ch1,type=cf,date={day:%Y%m%d},time=0000"
    records = {}
    for tag, family, levels, steps, names in categories(averages, hours):
        if not steps:
            continue
        ids = {params[k]: k for k in names}
        print(tag, ids, flush=True)
        level = "" if not levels else ",levelist=" + "/".join(map(str, levels))
        request = (
            base
            + ",levtype="
            + family
            + level
            + ",param="
            + "/".join(map(str, ids))
            + ",step="
            + "/".join(str(x // 60) if x % 60 == 0 else f"{x}m" for x in steps)
        )
        mars = Path(tag + ".mars")
        mars.write_text(request + "\n")
        temporary = Path(tag + ".partial.grib")
        with Path(tag + ".log").open("w") as log:
            subprocess.run(
                ["fdb-read", str(mars), str(temporary)],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )
        expected = {(k, lev, d) for k in ids for lev in (levels or [None]) for d in steps}
        messages = []
        with temporary.open("rb") as f:
            while (g := ec.codes_grib_new_from_file(f)) is not None:
                try:
                    r = {
                        k: ec.codes_get(g, k)
                        for k in "shortName paramId typeOfLevel level units dataDate dataTime validityDate validityTime numberOfPoints stepType stepRange uuidOfHGrid".split()
                    }
                    valid = datetime.strptime(
                        f"{r['validityDate']}{r['validityTime']:04d}", "%Y%m%d%H%M"
                    )
                    minute = (valid - day) // timedelta(minutes=1)
                    expected.remove((r["paramId"], r["level"] if levels else None, minute))
                    if (
                        r["dataDate"] != int(day.strftime("%Y%m%d"))
                        or r["dataTime"] != 0
                        or r["uuidOfHGrid"].replace("-", "").lower()
                        != "17643da2574959b644d254a3cd6e2bc0"
                        or ids[r["paramId"]] != r["shortName"].lower()
                    ):
                        raise ValueError(r)
                    if tag == "averages" and r["stepType"] != "avg":
                        raise ValueError(r)
                    messages.append(r)
                finally:
                    ec.codes_release(g)
        if expected:
            raise ValueError(f"missing {len(expected)} records")
        with temporary.open("rb") as f:
            sha = hashlib.sha256()
            for block in iter(lambda: f.read(2**20), b""):
                sha.update(block)
        records[tag] = dict(request=request, sha256=sha.hexdigest(), messages=messages)
        print(tag, len(messages), messages[0], flush=True)
        os.replace(temporary, tag + ".grib")
    Path("input.partial").write_text(json.dumps(records, indent=2))
    os.replace("input.partial", "input.json")
    Path("input.ready").touch()


if __name__ == "__main__":
    day = datetime.strptime(os.environ.get("PROBE_DATE", "20050101"), "%Y%m%d")
    if day not in (datetime(2005, 1, 1), datetime(2020, 2, 11), datetime(2022, 5, 2)):
        raise ValueError("unsupported probe date")
    retrieve(day, list(range(10, 181, 10)), [60, 120])
