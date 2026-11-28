#!/usr/bin/env python3
"""Emit bounded CPU-sampling summaries from an Nsight Systems SQLite export."""

import argparse
import csv
import sqlite3
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    parser.add_argument("--limit", type=int, default=80)
    args = parser.parse_args()

    database = sqlite3.connect(f"file:{args.database}?mode=ro", uri=True)
    writer = csv.writer(sys.stdout)

    writer.writerow(("summary", "value"))
    for table in ("COMPOSITE_EVENTS", "SAMPLING_CALLCHAINS"):
        count = database.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        writer.writerow((table, count))

    # Nsight records the sampled instruction at stackDepth=0, followed by its
    # callers at increasing depths.  Counting those entries gives a self-sample
    # profile without double-counting recursive/inlined call-chain frames.
    writer.writerow(())
    writer.writerow(("leaf_symbol", "module", "samples", "cpu_cycles"))
    query = """
        SELECT symbols.value, modules.value, count(*), sum(events.cpuCycles)
        FROM SAMPLING_CALLCHAINS AS chains
        JOIN COMPOSITE_EVENTS AS events ON events.id = chains.id
        JOIN StringIds AS symbols ON symbols.id = chains.symbol
        JOIN StringIds AS modules ON modules.id = chains.module
        WHERE chains.stackDepth = 0
        GROUP BY chains.symbol, chains.module
        ORDER BY count(*) DESC
        LIMIT ?
    """
    writer.writerows(database.execute(query, (args.limit,)))

    writer.writerow(())
    writer.writerow(("rrtmg_callchain_symbol", "module", "samples", "cpu_cycles"))
    query = """
        SELECT symbols.value, modules.value, count(*), sum(events.cpuCycles)
        FROM SAMPLING_CALLCHAINS AS chains
        JOIN COMPOSITE_EVENTS AS events ON events.id = chains.id
        JOIN StringIds AS symbols ON symbols.id = chains.symbol
        JOIN StringIds AS modules ON modules.id = chains.module
        WHERE lower(symbols.value) LIKE '%rrtmg%'
           OR lower(symbols.value) LIKE '%cmbgb%'
        GROUP BY chains.symbol, chains.module
        ORDER BY count(*) DESC
        LIMIT ?
    """
    writer.writerows(database.execute(query, (args.limit,)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
