# Command-line example for one complete reporting quarter.

import argparse, json, time
from core.quarter_db import QuarterDB, DATA

if __name__ == "__main__":
    manifest = json.loads((DATA / "manifest.json").read_text())
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--quarter", choices=list(manifest["periods"]), default=list(manifest["periods"])[-1]
    )
    args = parser.parse_args()
    start = time.perf_counter()
    db = QuarterDB(args.quarter)
    print("Bundled real records:", manifest["rows"])
    print(
        "Active quarter:",
        args.quarter,
        "records:",
        len(db),
        "build seconds:",
        round(time.perf_counter() - start, 3),
    )
    print("First holding:", db.browse(0, 1)[0])
    print("Reported share value:", db.graph.total_value)
    print("Statistics:", db.statistics("market_value"))