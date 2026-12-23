import json
import unittest
from core.quarter_db import DATA
from ui.summary import QuarterSummary, read_totals, total_of, quarter_value, edge_count
from ui.presentation import find_entities, holdings_table
from ui.charts import comparison_figures, monthly_figure, market_figure, quarterly_bars, allocation_figure
from ui.periods import (
    ALL_PERIODS, selected_quarters, selected_months, selection_label, slice_activity,
    slice_prices, combined_counts,
)
from ui.summary import read_activity
from data.market_prices import read_prices, price_history

class ResponsiveTests(unittest.TestCase):
    def test_all_quarter_summaries(self):
        info = json.loads((DATA / "manifest.json").read_text())
        totals = read_totals(DATA)
        available = list(info["periods"])
        for p, meta in info["periods"].items():
            db = QuarterSummary(p, info, totals, DATA)
            self.assertEqual(len(db), meta["rows"])
            self.assertEqual(quarter_value(db), meta["total_value"])
            self.assertEqual(edge_count(db), meta["edges"])
            self.assertEqual(sum(n[0] == "M" for n in db.nodes), meta["managers"])
            self.assertEqual(sum(n[0] == "S" for n in db.nodes), meta["securities"])
            self.assertFalse(hasattr(db, "graph"))
            self.assertEqual(
                db.top_nodes(p, "S", 3),
                sorted(((v, n) for n, v in db.totals.items() if n[0] == "S"), reverse=True)[:3],
            )
            top = db.top_nodes(p, "S", 3)
            fig = allocation_figure([db.labels[n] for _, n in top], [v for v, _ in top], db.total_value)
            self.assertEqual(sum(fig.data[0].values), meta["total_value"])
            self.assertEqual(list(fig.data[0].values)[1:], [v for v, _ in top])
            counts = combined_counts(available, info["periods"], totals, p, db.nodes, len(db), db.edge_count)
            expected = (
                len(set().union(*(set(totals[q]["M"]) for q in available))),
                len(set().union(*(set(totals[q]["S"]) for q in available))),
                sum(info["periods"][q]["rows"] for q in available),
                sum(info["periods"][q]["edges"] for q in available),
            )
            self.assertEqual(counts, expected)
        activity = read_activity(DATA)
        prices = read_prices(DATA)
        scopes = {
            available[0]: ["2025-10", "2025-11", "2025-12"],
            available[1]: ["2026-01", "2026-02", "2026-03"],
            available[2]: ["2026-04", "2026-05", "2026-06"],
            ALL_PERIODS: ["2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"],
        }
        for scope, months in scopes.items():
            self.assertEqual(selected_months(scope, available), months)
            self.assertNotIn("baseline", selection_label(scope, available).lower())
            a = slice_activity(activity, months)
            p = slice_prices(prices, months)
            self.assertEqual(a["months"], months)
            self.assertEqual(p["months"], months)
            indexes = [activity["months"].index(m) for m in months]
            for key, values in activity.items():
                if isinstance(values, list):
                    self.assertEqual(a[key], [values[i] for i in indexes])
                elif isinstance(values, dict):
                    self.assertEqual(a[key], {name: [series[i] for i in indexes] for name, series in values.items()})
            for ticker, stock in prices["stocks"].items():
                for key in ("close", "dates"):
                    self.assertEqual(p["stocks"][ticker][key], [stock[key][i] for i in indexes])
            fig = monthly_figure(months, [("Filings", a["filings"])])
            self.assertEqual(list(fig.data[0].x), months)
            self.assertEqual(list(fig.data[0].y), a["filings"])
            match = price_history(p, ("S", "594918104"))
            fig = market_figure(months, [match], compact=True)
            self.assertEqual(list(fig.data[0].x), months)
            self.assertEqual(list(fig.data[0].y), match[1])
            quarters = selected_quarters(scope, available)
            values = [info["periods"][q]["total_value"] for q in quarters]
            fig = quarterly_bars(quarters, values)
            self.assertEqual(list(fig.data[0].x), quarters)
            self.assertEqual(list(fig.data[0].y), values)
            html = holdings_table([("Microsoft", "594918104", 100, 10, None, [100] * len(quarters))], quarters, months, p)
            self.assertEqual(html.count("<circle "), len(months))
            for month in set(prices["months"]) - set(months):
                self.assertNotIn(month, html)


    def test_real_security_labels(self):
        info = json.loads((DATA / "manifest.json").read_text())
        db = QuarterSummary("2026-06-30", info, read_totals(DATA), DATA)
        for cusip, name in [
            ("037833100", "APPLE"),
            ("67066G104", "NVIDIA"),
            ("594918104", "MICROSOFT"),
        ]:
            node = ("S", cusip)
            self.assertIn(name, db.labels[node].upper())
            self.assertEqual(find_entities(db, cusip)[0], node)
            self.assertGreater(total_of(db, node), 0)

    def test_comparison_and_history(self):
        periods = ["2025-12-31", "2026-03-31", "2026-06-30"]
        a, b = comparison_figures(periods, ["A", "B"], [[100, 80, 120], [10, None, 15]])
        self.assertEqual(list(a.data[0].y), [100, 80, 120])
        self.assertEqual(list(b.data[0].y), [0, -20, 20])
        self.assertEqual(list(b.data[1].y), [0, None, 50])
        a.to_json()
        b.to_json()
        html = holdings_table([("Example", "123456789", 120, 10, 50, [100, 80, 120])], periods)
        for p in ("2025-12", "2026-03", "2026-06"):
            self.assertIn(p, html)
        self.assertIn("cg-history-ticks", html)