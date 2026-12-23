import tempfile, unittest, random, json
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from core.compact_avl import CompactAVL
from core.indexing import AVLTree
from core.storage import Holding
from core.quarter_db import QuarterDB
from data.prepare_full import prepare
from ui.charts import network_figure, concentration_figure, period_figure

P = "2026-06-30"

class ExpandedTests(unittest.TestCase):
    def test_bulk_avl(self):
        for n in range(0, 130):
            t = CompactAVL(np.arange(n), np.arange(n))
            self.assertEqual(t.validate()[1], n)
            self.assertEqual(list(t.range_items(-1, n)), [(i, i) for i in range(n)])

    def test_random_mutations(self):
        rng = random.Random(115)
        t = CompactAVL()
        expected = {}
        for i in range(3000):
            k = rng.randrange(500)
            if rng.random() < 0.55:
                t.insert(k, k)
                expected[k] = k
            else:
                t.delete(k)
                expected.pop(k, None)
            t.validate()
            self.assertEqual(list(t.range_items(0, 500)), sorted(expected.items()))
            self.assertEqual(t.rank(k), sum(x < k for x in expected))
            if expected:
                self.assertEqual(
                    t.select(len(expected) // 2)[0], sorted(expected)[len(expected) // 2]
                )

    def test_duplicate_numeric_keys(self):
        t = CompactAVL([5, 5, 8, 2], [1, 2, 3, 4], True)
        t.validate()
        self.assertEqual(t.rank((5, float("inf")), True), 3)
        self.assertEqual(list(t.range_items((5, 0), (5, 9))), [((5, 1), 1), ((5, 2), 2)])
        t.delete((5, 1))
        t.insert((1, 1), 1)
        t.validate()
        self.assertEqual(t.select(0), ((1, 1), 1))

    def fixture(self, path):
        with ZipFile(path, "w") as z:
            z.writestr(
                "SUBMISSION.tsv",
                "ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\nA\t01-JUL-2026\t13F-HR\t1\nB\t02-JUL-2026\t13F-HR/A\t1\nC\t03-JUL-2026\t13F-HR/A\t1\nD\t04-JUL-2026\t13F-HR/A\t1\nE\t01-JUL-2026\t13F-HR\t2\n",
            )
            z.writestr(
                "COVERPAGE.tsv",
                "ACCESSION_NUMBER\tREPORTCALENDARORQUARTER\tFILINGMANAGER_NAME\tAMENDMENTTYPE\tAMENDMENTNO\nA\t30-JUN-2026\tM\t\t\nB\t30-JUN-2026\tM\tNEW HOLDINGS\t1\nC\t30-JUN-2026\tM\tRESTATEMENT\t2\nD\t30-JUN-2026\tM\tNEW HOLDINGS\t3\nE\t30-JUN-2026\tN\t\t\n",
            )
            h = "ACCESSION_NUMBER\tINFOTABLE_SK\tNAMEOFISSUER\tCUSIP\tVALUE\tSSHPRNAMT\tSSHPRNAMTTYPE\tPUTCALL\n"
            for a, sk, v in [("A", 1, 10), ("B", 2, 20), ("C", 3, 30), ("D", 4, 40), ("E", 5, 50)]:
                h += f"{a}\t{sk}\tExample\t001234567\t{v}\t5\tSH\t\n"
            h += "E\t6\tExample\t001234567\t500\t5\tSH\tCALL\n"
            z.writestr("INFOTABLE.tsv", h)

    def test_amendments_and_db(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            p = d / "fixture.zip"
            self.fixture(p)
            copy = d / "duplicate.zip"
            copy.write_bytes(p.read_bytes())
            info = prepare([p, copy], d)
            self.assertEqual(info["rows"], 3)
            self.assertEqual(info["amendments"]["superseded_filings"], 2)
            self.assertEqual(len(info["archives"]), 1)
            db = QuarterDB(P, d)
            self.assertEqual(db.graph.total_value, 120)
            self.assertEqual(db.graph.edge_count, 2)
            self.assertEqual(db.statistics("market_value")["median"], 40)
            self.assertEqual(db.storage.provenance(1)["information_table_id"], 3)
            self.assertEqual(db.range_query("market_value", 30, 40)[0], 2)
            r = db.search(1)
            db.modify(1, r._replace(market_value=200))
            self.assertEqual(db.graph.total_value, 290)
            self.assertIsNone(db.storage.provenance(1))
            db.delete(1)
            self.assertIsNone(db.search(1))
            db.insert(r)
            self.assertEqual(db.graph.total_value, 120)
            with self.assertRaises(ValueError):
                db.modify(1, r._replace(market_value=-1))
            for t in [db.primary, *db.indexes.values()]:
                self.assertEqual(t.validate()[1], 3)
            a, b = ("M", 1), ("M", 2)
            path = db.graph.shortest_path(a, b)
            self.assertEqual(len(path), 3)
            network_figure(db, path, list(zip(path, path[1:])), "test").to_json()
            self.assertEqual(len(db.graph.components()), 1)

    def test_original_avl(self):
        for seq in ([1, 2, 3], [3, 2, 1], [1, 3, 2], [3, 1, 2]):
            t = AVLTree()
            [t.insert(k, k) for k in seq]
            t.validate()
            self.assertEqual(t.root.key, 2)

    def test_charts(self):
        fig, share = concentration_figure(["A", "B"], [80, 20], 1000)
        self.assertEqual(share, 10)
        fig.to_json()
        period_figure(["a", "b"], [1, 2], "b").to_json()

if __name__ == "__main__":
    unittest.main()