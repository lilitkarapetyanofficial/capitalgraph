import unittest
import tempfile
import json
from pathlib import Path
import numpy as np
from core.storage import Holding, FIELDS, bucket_label, BUCKET_LABELS
from core.query_engine import MiniDB
from core.quarter_db import QuarterDB, ColumnStorage, DATA
from ui.charts import bar_figure, GREEN

P = "2026-06-30"
VALUES = [0, 99999, 100000, 999999, 1000000, 9999999, 10000000, 99999999, 100000000, 2**63 - 1]
LABELS = list(BUCKET_LABELS.values())

def holding(i, value):
    return Holding(i, 1, "Manager", "Issuer", "123456789", "ignored", 1, value)

class BucketTests(unittest.TestCase):
    def test_boundaries_and_schema(self):
        self.assertEqual(
            FIELDS,
            (
                "holding_id",
                "manager_cik",
                "manager_name",
                "issuer_name",
                "cusip",
                "value_bucket",
                "shares",
                "market_value",
            ),
        )
        self.assertEqual([bucket_label(v) for v in VALUES], [b for b in LABELS for _ in range(2)])

    def test_both_query_engines_and_mutations(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            meta = {
                "offset": 0,
                "filings": [["A", 1, "", "Manager"]],
                "securities": [["123456789", "Issuer"]],
            }
            (d / f"{P}.json").write_text(json.dumps(meta))
            n = len(VALUES)
            np.savez(
                d / f"{P}.npz",
                filing=np.zeros(n, dtype=np.int32),
                security=np.zeros(n, dtype=np.int32),
                shares=np.ones(n, dtype=np.int64),
                value=np.array(VALUES, dtype=np.int64),
                sk_delta=np.ones(n, dtype=np.int64),
            )
            db = QuarterDB(P, d)
            self.assertEqual(db.storage.value_bucket.dtype, np.uint8)
            self.assertEqual(db.storage.value_bucket.nbytes, n)
            for db in [db, MiniDB([holding(i, v) for i, v in enumerate(VALUES, 1)], period=P)]:
                self.assertEqual(db.period, P)
                self.assertEqual(db.bucket_counts(), dict.fromkeys(LABELS, 2))
                for i, label in enumerate(LABELS):
                    self.assertEqual(db.bucket_query(label)[0], 2)
                    self.assertEqual(
                        [r.holding_id for r in db.bucket_query(label, 1, 1)[1]], [2 * i + 2]
                    )
                    self.assertEqual(db.bucket_query(label, 2), (2, []))
                    self.assertEqual(db.bucket_query(label, limit=0), (2, []))
                    self.assertTrue(all(r.value_bucket == label for r in db.bucket_query(label)[1]))
                db.modify(1, holding(1, 100000000))
                self.assertEqual(db.search(1).value_bucket, "Mega")
                db.insert(holding(11, 100000))
                self.assertEqual(db.search(11).value_bucket, "Small")
                db.delete(3)
                db.delete(11)
                self.assertIsNone(db.search(11))
                self.assertEqual(
                    db.bucket_counts(), {"Micro": 1, "Small": 1, "Medium": 2, "Large": 2, "Mega": 3}
                )
                self.assertEqual(sum(db.bucket_counts().values()), len(db))
                self.assertFalse(db.delete(11))
                db.insert(holding(3, 10000000))
                self.assertEqual(db.search(3).value_bucket, "Large")
                self.assertEqual(sum(db.bucket_counts().values()), len(db))
                with self.assertRaises(ValueError):
                    db.bucket_query("invalid")
                with self.assertRaises(ValueError):
                    db.bucket_query("Micro", -1)
                for t in [db.primary, *db.indexes.values()]:
                    t.validate()

    def test_real_columns_and_count_chart(self):
        for p, meta in json.loads((DATA / "manifest.json").read_text())["periods"].items():
            s = ColumnStorage(p)
            bounds = [0, 100000, 1000000, 10000000, 100000000, float("inf")]
            counts = [
                int(np.count_nonzero((s.value >= lo) & (s.value < hi)))
                for lo, hi in zip(bounds, bounds[1:])
            ]
            self.assertEqual(np.bincount(s.value_bucket, minlength=5).tolist(), counts)
            self.assertEqual(sum(counts), meta["rows"])
            fig = bar_figure(LABELS, counts, "Value bucket counts", GREEN, unit="Holding lines")
            self.assertEqual(list(fig.data[0].x), counts[::-1])
            self.assertEqual(fig.layout.xaxis.title.text, "Holding lines")
            self.assertNotIn("$", fig.data[0].hovertemplate)
            fig.to_json()