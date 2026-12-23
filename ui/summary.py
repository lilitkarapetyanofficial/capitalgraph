import gzip
import json
from pathlib import Path
from core.analytics import top_k
from core.graph import Edge
import numpy as np


class QuarterSummary:
    def __init__(self, period, info, totals, data):
        self.period = period
        self.data = Path(data)
        self._columns = None
        self._neighbor_cache = {}
        self.revision = 0
        self.info = info["periods"][period]
        self.total_value = self.info["total_value"]
        self.edge_count = self.info["edges"]
        meta = json.loads((Path(data) / f"{period}.json").read_text())
        self._filing_keys = np.array([f[1] for f in meta["filings"]], dtype=np.int64)
        self._security_keys = np.array([s[0] for s in meta["securities"]])
        self.labels = {("M", f[1]): f[3] for f in meta["filings"]}
        self.labels.update({("S", s[0]): s[1] for s in meta["securities"]})
        self.labels.update({("S", k): v for k, v in read_names(data)[period].items()})
        self.totals = {("M", int(k)): v for k, v in totals[period]["M"].items()}
        self.totals.update({("S", k): v for k, v in totals[period]["S"].items()})
        self.nodes = tuple(self.totals)
        if (
            sum(v for n, v in self.totals.items() if n[0] == "M") != self.total_value
            or sum(v for n, v in self.totals.items() if n[0] == "S") != self.total_value
        ):
            raise ValueError("Quarter summary totals do not match the bundled data.")

    def neighbors(self, node):
        if node not in self.totals:
            return {}
        if node in self._neighbor_cache:
            return self._neighbor_cache[node]
        if self._columns is None:
            with np.load(self.data / f"{self.period}.npz", allow_pickle=False) as f:
                manager_keys, mi = np.unique(self._filing_keys, return_inverse=True)
                security_keys, si = np.unique(self._security_keys, return_inverse=True)
                self._columns = (
                    mi[f["filing"]].astype(np.int32),
                    si[f["security"]].astype(np.int32),
                    f["value"],
                    manager_keys,
                    security_keys,
                )
        managers, securities, values, manager_keys, security_keys = self._columns
        if node[0] == "M":
            selected = managers == np.searchsorted(manager_keys, node[1])
            other = securities[selected]
            kind = "S"
            other_keys = security_keys
        else:
            selected = securities == np.searchsorted(security_keys, node[1])
            other = managers[selected]
            kind = "M"
            other_keys = manager_keys
        keys, inverse, counts = np.unique(other, return_inverse=True, return_counts=True)
        totals = np.zeros(len(keys), dtype=np.int64)
        np.add.at(totals, inverse, values[selected])
        result = {}
        for k, count, value in zip(keys, counts, totals):
            edge = Edge()
            edge.count = int(count)
            edge.value = int(value)
            result[(kind, other_keys[k].item())] = edge
        if sum(e.value for e in result.values()) != self.totals[node]:
            raise ValueError("Entity neighborhood does not match quarter summary.")
        if len(self._neighbor_cache) >= 16:
            self._neighbor_cache.pop(next(iter(self._neighbor_cache)))
        self._neighbor_cache[node] = result
        return result

    def __len__(self):
        return self.info["rows"]

    def label(self, node):
        return f"{self.labels.get(node,str(node[1]))} ({node[1]})"

    def top_nodes(self, period, kind, k):
        return top_k(((v, n) for n, v in self.totals.items() if n[0] == kind), k)


def read_totals(data):
    with gzip.open(Path(data) / "entity_totals.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def read_names(data):
    with gzip.open(Path(data) / "display_names.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def nodes_of(db):
    return db.nodes if isinstance(db, QuarterSummary) else db.graph.adj


def neighbors_of(db, node):
    return db.neighbors(node) if isinstance(db, QuarterSummary) else db.graph.adj.get(node, {})


def total_of(db, node):
    if isinstance(db, QuarterSummary):
        return db.totals[node]
    return sum(e.value for e in db.graph.adj[node].values())


def quarter_value(db):
    return db.total_value if isinstance(db, QuarterSummary) else db.graph.total_value


def edge_count(db):
    return db.edge_count if isinstance(db, QuarterSummary) else db.graph.edge_count


def read_activity(data):
    with gzip.open(Path(data) / "monthly_activity.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def activity_series(activity, node):
    return activity["managers" if node[0] == "M" else "securities"].get(
        str(node[1]), [0] * len(activity["months"])
    )
