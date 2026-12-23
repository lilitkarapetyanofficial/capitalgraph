import json
import unittest
import numpy as np
from core.quarter_db import DATA
from ui.summary import QuarterSummary, read_totals, neighbors_of, read_activity
from ui.charts import network_figure, monthly_figure, allocation_figure

class FinalPolishTests(unittest.TestCase):
    def test_read_only_neighborhoods(self):
        info = json.loads((DATA / "manifest.json").read_text())
        totals = read_totals(DATA)
        for period in info["periods"]:
            db = QuarterSummary(period, info, totals, DATA)
            for kind in ("M", "S"):
                _, node = db.top_nodes(period, kind, 1)[0]
                edges = neighbors_of(db, node)
                self.assertEqual(sum(e.value for e in edges.values()), db.totals[node])
                self.assertIs(neighbors_of(db, node), edges)
                self.assertFalse(hasattr(db, "graph"))
                top = sorted(edges, key=lambda n: edges[n].value, reverse=True)[:15]
                fig = network_figure(
                    db, [node] + top, [(node, n) for n in top], "Neighborhood", "local", edges
                )
                self.assertEqual(sum(len(t.x) for t in fig.data if t.mode == "lines"), 2 * len(top))
                self.assertTrue(all(t.line.width >= 1.8 for t in fig.data if t.mode == "lines"))
                self.assertEqual(
                    max(s for t in fig.data if t.mode == "markers+text" for s in t.marker.size), 42
                )
                fig.to_json()

    def test_monthly_labels_and_allocation(self):
        a = read_activity(DATA)
        fig = monthly_figure(a["months"], [("Reports", a["filings"])])
        self.assertEqual(list(fig.data[0].y), a["filings"])
        self.assertEqual(list(fig.data[0].text), [f"{n:,}" for n in a["filings"]])
        self.assertGreater(fig.layout.yaxis.range[1], max(a["filings"]))
        fig = allocation_figure(["A", "B", "C"], [10, 8, 2], 100)
        self.assertEqual(sum(fig.data[0].values), 100)
        self.assertIn("All other securities", str(fig.layout.annotations))