"""Size the provisional 32 km pilots by extrapolating measured grid storage."""

import sys
import numpy as np
import pandas as pd


def estimate(df):
    # Same release, one 4-GPU node, same lidar field list and number of levels.
    q = df.set_index("job").loc[[6011037, 6010908, 6011005, 6011017]]
    area = (q.extent_km * 1000 / q.dx_m + 1) ** 2
    mem = np.polyfit(area, q.gpu_mib, 1)
    volume = np.polyfit(area, q.output_bytes / q.times, 1)
    rows = []
    for dx in [250, 200, 100, 50]:
        a = (32000 // dx + 1) ** 2
        gib = np.polyval(mem, a) / 1024
        gb = np.polyval(volume, a) / 1e9
        rows.append(
            dict(
                dx=dx,
                extent_km=32,
                cells=a,
                single_node_peak_gpu_gib=gib,
                output_2h_gb=gb * 25,
                output_21h_gb=gb * 253,
                output_41h_gb=gb * 493,
            )
        )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    estimate(pd.read_csv(sys.argv[1])).to_csv(sys.argv[2], index=False, float_format="%.3f")
