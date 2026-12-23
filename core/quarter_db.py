# In-memory quarter partition: full quarter, no sampled rows.
# Compact column storage plus edit overlay. Only one partition is indexed at a time.

import json
from pathlib import Path
from itertools import islice
import numpy as np
from core.storage import (
    Holding,
    validate,
    BUCKET_LABELS,
    BUCKET_THRESHOLDS,
    coded_record,
    decoded_record,
)
from core.query_engine import BucketQueries
from core.compact_avl import CompactAVL
from core.graph import InvestmentGraph, Edge
from core.analytics import top_k

DATA = Path(__file__).resolve().parents[1] / "data"

class ColumnStorage:
    def __init__(self, period, data=DATA):
        self.period = period
        meta = json.loads((data / f"{period}.json").read_text())
        self.offset = meta["offset"]
        self.filings = meta["filings"]
        self.securities = meta["securities"]
        with np.load(data / f"{period}.npz", allow_pickle=False) as f:
            self.filing = f["filing"]
            self.security = f["security"]
            self.shares = f["shares"]
            self.value = f["value"]
            self.sk_delta = f["sk_delta"]
        # Calculate the value bucket for each holding
        self.value_bucket = np.searchsorted(BUCKET_THRESHOLDS, self.value, side="right").astype(
            np.uint8
        )
        self.n = len(self.value)
        self.edits = {}
        self.deleted = set()
        self._sk = None
        assert all(
            len(x) == self.n for x in (self.filing, self.security, self.shares, self.sk_delta)
        )

    def __len__(self):
        return self.n - len(self.deleted) + sum(not self.base(i) for i in self.edits)

    def base(self, i):
        return self.offset < i <= self.offset + self.n

    def get(self, i):
        # Check the edited records first
        if i in self.edits:
            return decoded_record(self.edits[i])
        if i in self.deleted or not self.base(i):
            raise KeyError(i)
        k = i - self.offset - 1
        f = self.filings[int(self.filing[k])]
        s = self.securities[int(self.security[k])]
        return Holding(
            i,
            f[1],
            f[3],
            s[1],
            s[0],
            BUCKET_LABELS[int(self.value_bucket[k])],
            int(self.shares[k]),
            int(self.value[k]),
        )

    def insert(self, r):
        self.deleted.discard(r.holding_id)
        self.edits[r.holding_id] = coded_record(r)

    def delete(self, i):
        r = self.get(i)
        self.edits.pop(i, None)
        # Mark the original record as deleted
        if self.base(i):
            self.deleted.add(i)
        return r

    def records(self):
        for i in range(self.offset + 1, self.offset + self.n + 1):
            if i not in self.deleted:
                yield self.get(i)
        for i, r in self.edits.items():
            if not self.base(i):
                yield decoded_record(r)

    def provenance(self, i):
        if i in self.edits or i in self.deleted or not self.base(i):
            return None
        k = i - self.offset - 1
        if self._sk is None:
            self._sk = np.cumsum(self.sk_delta, dtype=np.int64)
        f = self.filings[int(self.filing[k])]
        return {
            "accession": f[0],
            "information_table_id": int(self._sk[k]),
            "filing_type": f[4],
            "filing_date": f[5],
            "amendment_number": f[6],
            "archive": f[-1],
        }


class QuarterDB(BucketQueries):
    numeric_fields = ("market_value", "shares")

    def __init__(self, period, data=DATA):
        self.period = period
        self.storage = ColumnStorage(period, data)
        s = self.storage
        self.revision = 0
        ids = np.arange(s.offset + 1, s.offset + s.n + 1, dtype=np.int64)
        # Build the three AVL indexes
        self.primary = CompactAVL(ids, ids)
        self.indexes = {
            "market_value": CompactAVL(s.value, ids, True),
            "shares": CompactAVL(s.shares, ids, True),
        }
        self.graph = InvestmentGraph()
        self.graphs = {period: self.graph}
        self.labels = {}

        managers = {}
        securities = {}
        f_nodes = []
        s_nodes = []
        for f in s.filings:
            u = managers.setdefault(f[1], ("M", f[1]))
            self.labels[u] = f[3]
            f_nodes.append(u)
        for name, issuer in s.securities:
            v = securities.setdefault(name, ("S", name))
            self.labels[v] = issuer
            s_nodes.append(v)
        g = self.graph
        adj = g.adj
        total_value = 0
        total_shares = 0

        # Build the graph from the holding records
        for f, k, val, shares in zip(s.filing, s.security, s.value, s.shares):
            u, v = f_nodes[int(f)], s_nodes[int(k)]
            val = int(val)
            total_value += val
            total_shares += int(shares)
            a = adj.get(u)
            if a is None:
                a = adj[u] = {}
            b = adj.get(v)
            if b is None:
                b = adj[v] = {}
            e = a.get(v)
            if e is None:
                e = Edge()
                a[v] = e
                b[u] = e
                g.edge_count += 1
            e.count += 1
            e.value += val
        g.record_count = s.n
        g.total_value = total_value
        self.totals = {"market_value": total_value, "shares": total_shares}

    def __len__(self):
        return len(self.primary)

    def label(self, node):
        return f"{self.labels.get(node,str(node[1]))} ({node[1]})"

    def search(self, i):
        return None if self.primary.search(i) is None else self.storage.get(i)

    def _validate(self, r):
        validate(r)
        if any(getattr(r, f) >= 2**63 for f in ("holding_id", "market_value", "shares")):
            raise ValueError("Value exceeds signed 64-bit storage limit.")

    def insert(self, r):
        self._validate(r)
        i = r.holding_id
        if self.search(i) is not None:
            raise ValueError("Holding ID already exists.")
        # Add the holding to storage and indexes
        self.storage.insert(r)
        self.primary.insert(i, i)
        for f, t in self.indexes.items():
            t.insert((getattr(r, f), i), i)
            self.totals[f] += getattr(r, f)
        self.graph.add(r)
        self.labels[("M", r.manager_cik)] = r.manager_name
        self.labels[("S", r.cusip)] = r.issuer_name
        self.revision += 1

    def delete(self, i):
        r = self.search(i)
        if r is None:
            return False
        # Remove the holding from all indexes
        self.primary.delete(i)
        for f, t in self.indexes.items():
            t.delete((getattr(r, f), i))
            self.totals[f] -= getattr(r, f)
        self.graph.remove(r)
        self.storage.delete(i)
        self.revision += 1
        return True

    def modify(self, i, r):
        self._validate(r)
        if self.search(i) is None or r.holding_id != i:
            raise ValueError("Invalid holding ID.")
        # Replace the old record with the updated one
        self.delete(i)
        self.insert(r)

    def browse(self, start, limit):
        return [
            self.storage.get(self.primary.select(i)[1])
            for i in range(start, min(start + limit, len(self)))
        ]

    def range_query(self, f, low, high, limit=100):
        if f not in self.indexes or low > high or limit < 0:
            raise ValueError("Invalid range.")
        t = self.indexes[f]
        a, b = (low, float("-inf")), (high, float("inf"))
        # Use ranks to count records within the range
        return t.rank(b, True) - t.rank(a), [
            self.storage.get(i) for _, i in islice(t.range_items(a, b), limit)
        ]

    def statistics(self, f):
        t = self.indexes[f]
        n = len(t)
        if not n:
            return None
        return {
            "min": t.select(0)[0][0],
            "max": t.select(n - 1)[0][0],
            "mean": self.totals[f] / n,
            "median": (t.select((n - 1) // 2)[0][0] + t.select(n // 2)[0][0]) / 2,
        }

    def top_holdings(self, f, k):
        t = self.indexes[f]
        return [
            self.storage.get(t.select(i)[1])
            for i in range(len(t) - 1, max(-1, len(t) - max(0, k) - 1), -1)
        ]

    def top_nodes(self, period, kind, k):
        g = self.graphs[period]
        return top_k(
            (
                (sum(e.value for e in adj.values()), node)
                for node, adj in g.adj.items()
                if node[0] == kind
            ),
            k,
        )