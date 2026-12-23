from itertools import islice
from core.storage import Storage, Holding, validate, PERIODS, BUCKET_LABELS, BUCKET_THRESHOLDS
from core.indexing import AVLTree
from core.graph import InvestmentGraph
from core.analytics import top_k

class BucketQueries:
    def bucket_query(self, bucket, start=0, limit=100):
        if bucket not in BUCKET_LABELS.values() or start < 0 or limit < 0:
            raise ValueError("Invalid bucket or page.")
        code = next(c for c, label in BUCKET_LABELS.items() if label == bucket)
        low = (0, *BUCKET_THRESHOLDS)[code]
        high = BUCKET_THRESHOLDS[code] - 1 if code < len(BUCKET_THRESHOLDS) else float("inf")
        tree = self.indexes["market_value"]
        a, b = (low, float("-inf")), (high, float("inf"))
        first = tree.rank(a)
        count = tree.rank(b, True) - first
        if start >= count or not limit:
            return count, []
        key = tree.select(first + start)[0]
        return count, [self.storage.get(i) for _, i in islice(tree.range_items(key, b), limit)]

    def bucket_counts(self):
        return {label: self.bucket_query(label, limit=0)[0] for label in BUCKET_LABELS.values()}

class MiniDB(BucketQueries):
    numeric_fields = ("market_value", "shares")

    def __init__(self, records=(), period=PERIODS[0]):
        if period not in PERIODS:
            raise ValueError("Invalid quarter.")
        self.period = period
        self.storage = Storage()
        self.primary = AVLTree()
        self.indexes = {field: AVLTree() for field in self.numeric_fields}
        self.graphs = {period: InvestmentGraph()}
        self.totals = {field: 0 for field in self.numeric_fields}
        self.labels = {}
        self.revision = 0
        for record in records:
            validate(record)
            if record.holding_id in self.storage.records:
                raise ValueError("Duplicate holding ID.")
            self.storage.insert(record)
            self._add_related(record)
        raw = self.storage.records
        self.primary.build_sorted(sorted((i, i) for i in raw))
        for field in self.numeric_fields:
            items = [((getattr(r, field), i), i) for i, r in raw.items()]
            items.sort()
            self.indexes[field].build_sorted(items)
            del items

    def __len__(self):
        return len(self.storage)

    def _add_related(self, record):
        self.graphs[self.period].add(record)
        for field in self.numeric_fields:
            self.totals[field] += getattr(record, field)
        self.labels[("M", record.manager_cik)] = record.manager_name
        self.labels[("S", record.cusip)] = record.issuer_name

    def label(self, node):
        return f"{self.labels.get(node, str(node[1]))} ({node[1]})"

    def search(self, holding_id):
        found = self.primary.search(holding_id)
        return None if found is None else self.storage.get(found)

    def insert(self, record):
        validate(record)
        i = record.holding_id
        if self.search(i) is not None:
            raise ValueError("Holding ID already exists.")
        self.storage.insert(record)
        self.primary.insert(i, i)
        for field in self.numeric_fields:
            self.indexes[field].insert((getattr(record, field), i), i)
        self._add_related(record)
        self.revision += 1

    def delete(self, i):
        record = self.search(i)
        if record is None:
            return False
        self.primary.delete(i)
        for field in self.numeric_fields:
            self.indexes[field].delete((getattr(record, field), i))
            self.totals[field] -= getattr(record, field)
        self.graphs[self.period].remove(record)

        for node in (("M", record.manager_cik), ("S", record.cusip)):
            if not any(node in graph.adj for graph in self.graphs.values()):
                self.labels.pop(node, None)
        self.storage.delete(i)
        self.revision += 1
        return True

    def modify(self, i, updated):
        if self.search(i) is None:
            raise ValueError("Holding ID not found.")
        validate(updated)
        if updated.holding_id != i:
            raise ValueError("Holding ID cannot change.")
        self.delete(i)
        self.insert(updated)

    def browse(self, start, limit):
        if start < 0 or limit < 0:
            raise ValueError("Invalid page.")
        return [
            self.storage.get(self.primary.select(i)[1])
            for i in range(start, min(start + limit, len(self)))
        ]

    def range_query(self, field, low, high, limit=100):
        if field not in self.indexes or low > high or limit < 0:
            raise ValueError("Invalid range.")
        tree = self.indexes[field]
        start, end = (low, float("-inf")), (high, float("inf"))
        count = tree.rank(end, True) - tree.rank(start)
        return count, [self.storage.get(i) for _, i in islice(tree.range_items(start, end), limit)]

    def statistics(self, field):
        tree = self.indexes[field]
        n = len(tree)
        if not n:
            return None
        lower = tree.select((n - 1) // 2)[0][0]
        upper = tree.select(n // 2)[0][0]
        return {
            "min": tree.select(0)[0][0],
            "max": tree.select(n - 1)[0][0],
            "mean": self.totals[field] / n,
            "median": (lower + upper) / 2,
        }

    def top_holdings(self, field, k):
        tree = self.indexes[field]
        return [
            self.storage.get(tree.select(i)[1])
            for i in range(len(tree) - 1, max(-1, len(tree) - max(0, k) - 1), -1)
        ]

    def top_nodes(self, period, kind, k):
        graph = self.graphs[period]
        return top_k(
            (
                (sum(e.value for e in adj.values()), node)
                for node, adj in graph.adj.items()
                if node[0] == kind
            ),
            k,
        )