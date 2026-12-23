# Run one or all complete quarter partitions; compare AVL against independent array calculations.

import argparse, json, time, gc, resource, sys
from pathlib import Path
import numpy as np
from core.quarter_db import QuarterDB, DATA

def run(period, validate=True):
    start = time.perf_counter()
    db = QuarterDB(period)
    build = time.perf_counter() - start
    s = db.storage
    n = len(db)
    target = s.offset + n
    start = time.perf_counter()
    r = db.search(target)
    lookup = time.perf_counter() - start
    start = time.perf_counter()
    linear = next(x for x in s.records() if x.holding_id == target)
    scan = time.perf_counter() - start
    assert r == linear
    start = time.perf_counter()
    count, result = db.range_query("market_value", 0, 1000000, 100)
    range_time = time.perf_counter() - start
    ids = np.flatnonzero(s.value <= 1000000)
    order = np.lexsort((ids, s.value[ids]))
    expected = (ids[order[:100]] + s.offset + 1).tolist()
    assert count == len(ids) and [r.holding_id for r in result] == expected
    del ids, order
    stats = db.statistics("market_value")
    assert stats["median"] == float(np.median(s.value))
    assert stats["min"] == int(s.value.min()) and stats["max"] == int(s.value.max())
    assert db.graph.total_value == sum(map(int, s.value))
    assert db.graph.record_count == n

    graph = db.graph
    edge_count = sum(len(a) for u, a in graph.adj.items() if u[0] == "M")
    assert edge_count == graph.edge_count
    assert sum(e.count for u, a in graph.adj.items() if u[0] == "M" for e in a.values()) == n
    assert (
        sum(e.value for u, a in graph.adj.items() if u[0] == "M" for e in a.values())
        == graph.total_value
    )
    assert all(
        graph.adj[v][u] is e for u, a in graph.adj.items() if u[0] == "M" for v, e in a.items()
    )
    start = time.perf_counter()
    db.modify(target, r._replace(market_value=42))
    assert db.search(target).market_value == 42
    db.delete(target)
    assert db.search(target) is None
    db.insert(r)
    assert db.search(target) == r
    mutations = time.perf_counter() - start
    if validate:
        for t in [db.primary, *db.indexes.values()]:
            assert t.validate()[1] == n
    assert db.graph.total_value == sum(map(int, s.value)) and db.graph.edge_count == edge_count
    source = next(iter(graph.adj))
    start = time.perf_counter()
    visited = graph.bfs(source)[0]
    bfs = time.perf_counter() - start
    answer = {
        "period": period,
        "records": n,
        "build_seconds": build,
        "avl_search_seconds": lookup,
        "linear_search_seconds": scan,
        "range_seconds_100_rows": range_time,
        "range_count": count,
        "statistics": stats,
        "edges": edge_count,
        "total_value": graph.total_value,
        "bfs_seconds": bfs,
        "bfs_reached": len(visited),
        "crud_seconds": mutations,
        "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (1024 if sys.platform != "darwin" else 1024**2),
        "checks": "passed",
        "validated_all_nodes": validate,
    }
    return answer

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quarter")
    parser.add_argument("--fast", action="store_true", help="Skip full tree validation")
    args = parser.parse_args()
    periods = json.loads((DATA / "manifest.json").read_text())["periods"]
    results = []
    for p in [args.quarter] if args.quarter else periods:
        result = run(p, not args.fast)
        results.append(result)
        print(json.dumps(result), flush=True)
        gc.collect()
    Path("tests/full_benchmark.json").write_text(json.dumps(results, indent=2))