import unittest
from pathlib import Path
import pandas as pd
from core.graph import InvestmentGraph
from core.storage import Holding, FIELDS, PERIODS
from core.quarter_db import DATA
from data.market_prices import read_prices, price_history, MONTHS
from ui.charts import market_figure
from ui.presentation import holdings_table

class MarketGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prices = read_prices(DATA)

    def test_daily_source_month_end(self):
        daily = pd.read_csv(DATA / "market_daily.csv.gz")
        self.assertEqual(len(daily), 125582)
        self.assertFalse(daily.duplicated(["ticker", "date"]).any())
        self.assertEqual(self.prices["months"], MONTHS)
        daily["month"] = daily.date.str[:7]
        last = (
            daily.sort_values("date")
            .groupby(["ticker", "month"])
            .tail(1)
            .set_index(["ticker", "month"])
        )
        for ticker, s in self.prices["stocks"].items():
            for i, m in enumerate(MONTHS):
                if (ticker, m) not in last.index:
                    self.assertIsNone(s["close"][i])
                    continue
                self.assertEqual(s["close"][i], last.loc[(ticker, m), "close"])
                self.assertEqual(s["dates"][i], last.loc[(ticker, m), "date"])
        self.assertEqual(self.prices["complete_tickers"], 499)

    def test_mapping_and_charts(self):
        p = self.prices
        for c, t in [
            ("037833100", "AAPL"),
            ("67066G104", "NVDA"),
            ("594918104", "MSFT"),
            ("02079K305", "GOOGL"),
            ("02079K107", "GOOG"),
        ]:
            self.assertEqual(price_history(p, ("S", c))[0], t)
            self.assertEqual(len(price_history(p, ("S", c))[1]), 12)
        self.assertIsNone(price_history(p, ("M", 123)))
        self.assertIsNone(price_history(p, ("S", "UNKNOWN")))
        self.assertEqual(len(set(p["mapping"].values())), len(p["mapping"]))
        for a in p["mapping_audit"].values():
            self.assertTrue(
                all(abs(x - y) <= 0.015 for x, y in zip(a["sec_median_price"], a["provider_close"]))
            )
        nvda = price_history(p, ("S", "67066G104"))
        for compact in (True, False):
            fig = market_figure(MONTHS, [nvda], compact=compact)
            self.assertEqual(list(fig.data[0].y), nvda[1])
            fig.to_json()
        html = holdings_table(
            [("NVIDIA", "67066G104", 150, 10, 50, [90, 100, 110, 150], 50)],
            ["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"],
            MONTHS,
            p,
        )
        self.assertEqual(html.count("<circle "), 12)
        self.assertIn("USD per share", html)
        self.assertNotIn("carried forward", html)
        self.assertNotIn("12-month filing activity", html)
        css = (Path(__file__).resolve().parents[1] / "ui/theme.css").read_text()
        self.assertIn(".cg-history-year{width:100%;", css)
        self.assertIn(".cg-table td:last-child .cg-history-panel{width:100%;", css)

    def test_unmatched_history(self):
        html = holdings_table(
            [("Other", "UNKNOWN", 150, 10, 50, [90, 100, 110, 150], 50)],
            ["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"],
            MONTHS,
            self.prices,
        )
        self.assertEqual(html.count("<circle "), 4)
        self.assertIn("Price match unavailable", html)
        self.assertNotIn("carried forward", html)

    def test_shared_managers(self):
        g = InvestmentGraph()
        records = []
        for i, (m, s) in enumerate(
            [(1, "A"), (1, "A"), (1, "B"), (2, "A"), (2, "B"), (3, "A"), (4, "C"), (2, "A")], 1
        ):
            r = Holding(i, m, str(m), s, s * 9, "Micro", 1, 100)
            g.add(r)
            records.append(r)
        self.assertEqual(g.shared_managers(("M", 1), 10), [(2, ("M", 2)), (1, ("M", 3))])
        self.assertEqual(g.shared_managers(("M", 1), 1), [(2, ("M", 2))])
        self.assertEqual(g.shared_managers(("S", "A" * 9)), [])
        self.assertEqual(g.shared_managers(("M", 99)), [])
        self.assertEqual(g.shared_managers(("M", 1), 0), [])
        g.remove(records[4])
        self.assertEqual(
            dict((m, c) for c, m in g.shared_managers(("M", 1))), {("M", 2): 1, ("M", 3): 1}
        )
        self.assertEqual(len(FIELDS), 8)