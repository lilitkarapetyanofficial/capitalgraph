import unittest
from core.quarter_db import DATA
from ui.summary import read_activity, activity_series
from ui.charts import monthly_figure, quarterly_bars, history_figure
from ui.presentation import holdings_table, history_timeline

class MonthlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.activity = read_activity(DATA)

    def test_months_and_totals(self):
        a = self.activity
        self.assertEqual(
            a["months"],
            [
                "2025-09",
                "2025-10",
                "2025-11",
                "2025-12",
                "2026-01",
                "2026-02",
                "2026-03",
                "2026-04",
                "2026-05",
                "2026-06",
                "2026-07",
                "2026-08",
            ],
        )
        self.assertEqual(sum(a["filings"]), 37550)
        for i in range(12):
            self.assertEqual(sum(v[i] for v in a["managers"].values()), a["filings"][i])
            self.assertEqual(sum(v[i] for v in a["securities"].values()), a["security_lines"][i])
            self.assertEqual(
                sum(v[i] > 0 for v in a["managers"].values()), a["distinct_managers"][i]
            )
            self.assertEqual(
                sum(v[i] > 0 for v in a["securities"].values()), a["distinct_securities"][i]
            )
            self.assertLessEqual(a["restatements"][i] + a["new_holdings"][i], a["amendments"][i])
            self.assertLessEqual(a["amendments"][i], a["filings"][i])

    def test_entity_charts(self):
        a = self.activity
        months = a["months"]
        apple = activity_series(a, ("S", "037833100"))
        nvidia = activity_series(a, ("S", "67066G104"))
        self.assertEqual(len(apple), 12)
        self.assertTrue(all(v > 0 for v in apple))
        self.assertEqual(activity_series(a, ("S", "NOTFOUND")), [0] * 12)
        fig = monthly_figure(
            months, [("Apple", apple), ("NVIDIA", nvidia)], "Activity", "Holding lines"
        )
        self.assertEqual(list(fig.data[0].y), apple)
        self.assertEqual(list(fig.data[1].x), months)
        fig.to_json()
        quarterly = quarterly_bars(["2025-12-31", "2026-03-31", "2026-06-30"], [100, None, 150])
        self.assertEqual(list(quarterly.data[0].y), [100, None, 150])
        quarterly.to_json()
        periods = ["2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"]
        values = [90, 100, 110, 150]
        html = holdings_table([("Apple", "037833100", 150, 10, 50, values, 50)], periods, months)
        self.assertEqual(html.count("<circle "), 12)
        self.assertEqual(html.count("actual quarter-end value"), 4)
        self.assertEqual(html.count("no new monthly observation"), 8)
        self.assertNotIn("12-month filing activity", html)
        self.assertNotIn("holding lines", html)
        fig = history_figure(periods, values, months)
        self.assertEqual(list(fig.data[0].y), [90] * 3 + [100] * 3 + [110] * 3 + [150] * 3)
        self.assertEqual(
            list(fig.data[0].marker.symbol), ["circle", "circle-open", "circle-open"] * 4
        )
        fig.to_json()

    def test_historical_baseline(self):
        import gzip, json

        with gzip.open(DATA / "history_baseline.json.gz", "rt") as f:
            b = json.load(f)
        self.assertEqual(b["period"], "2025-09-30")
        self.assertEqual(b["rows"], 3003887)
        self.assertEqual(b["total_value"], 61237855513692)
        self.assertEqual(sum(b["securities"].values()), b["total_value"])
        self.assertGreater(b["securities"]["67066G104"], 0)
        self.assertGreater(b["securities"]["037833100"], 0)
        self.assertEqual(
            history_timeline(["2025-09-30", "2025-12-31"], [1, None], self.activity["months"])[3][
                1
            ],
            None,
        )