import unittest
from types import SimpleNamespace
from ui.presentation import (
    greeting,
    change,
    find_entities,
    holdings_table,
    metric_card,
    traversal_rows,
    bfs_steps,
    accept_welcome,
)
from ui.charts import (
    allocation_figure,
    period_figure,
    trend_figure,
    network_figure,
    GREEN,
    BLUE,
    RED,
    AQUA,
)

class PresentationTests(unittest.TestCase):
    def test_greeting_and_change(self):
        self.assertEqual(greeting("Alex", 8), "Good morning, Alex")
        self.assertEqual(greeting("Alex", 15), "Good afternoon, Alex")
        self.assertEqual(greeting("Alex", 20), "Good evening, Alex")
        self.assertEqual(change(120, 100), 20)
        self.assertIsNone(change(120, 0))
        self.assertIsNone(change(None, 100))

    def test_search(self):
        a, b, c = ("M", 1), ("S", "123456789"), ("S", "987654321")
        db = SimpleNamespace(
            graph=SimpleNamespace(adj={a: {}, b: {}, c: {}}),
            labels={a: "Apple Capital", b: "Apple Inc", c: "Other"},
        )
        self.assertEqual(find_entities(db, "123456789"), [b])
        self.assertEqual(find_entities(db, " APPLE "), [a, b])
        self.assertEqual(find_entities(db, "absent"), [])

    def test_rendering_and_allocation(self):
        html = holdings_table([("<script>", "123456789", 120, 12, -20, [150, 120, None])])
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("-20.00%", html)
        self.assertIn("<svg", html)
        self.assertIn("&lt;script&gt;", metric_card("<script>", "1"))
        fig = allocation_figure(["A", "B", "C", "D"], [30, 20, 10, 5], 100)
        self.assertEqual(list(fig.data[0].values), [40, 30, 20, 10])
        self.assertEqual(fig.data[0].textinfo, "none")
        self.assertEqual(fig.data[0].labels[0], "All other securities")
        self.assertEqual(list(fig.data[0].marker.colors), [GREEN, BLUE, RED, AQUA])
        self.assertEqual(fig.layout.annotations[0].font.color, GREEN)
        self.assertAlmostEqual(fig.layout.annotations[0].x, sum(fig.data[0].domain.x) / 2)
        fig.to_json()
        self.assertEqual(
            list(period_figure(["Q1", "Q2", "Q3"], [10, None, 20]).data[0].y), [10, None, 20]
        )

    def test_guest_and_trends(self):
        self.assertEqual(greeting("Guest", 8), "Hi, Guest")
        fig = trend_figure(["2025-12-31", "2026-03-31", "2026-06-30"], [100, 90, 120], [50, 55, 60])
        self.assertEqual(list(fig.data[0].y), [0, -10, 20])
        self.assertEqual(list(fig.data[1].y), [0, 10, 20])
        fig.to_json()
        fig = trend_figure(["2025-12-31", "2026-03-31"], [0, 20], [0, 1])
        self.assertEqual(list(fig.data[0].y), [None, None])
        self.assertIn(
            "Baseline change",
            holdings_table([("Apple", "037833100", 120, 12, 20, [100, 110, 120], 20)]),
        )

    def test_welcome_state(self):
        state = {}
        self.assertFalse(accept_welcome(state))
        self.assertIn("welcome_error", state)
        state["welcome_input"] = "  Ada  "
        self.assertTrue(accept_welcome(state))
        self.assertEqual(state["display_name"], "Ada")
        self.assertEqual(state["nav"], "Overview")
        self.assertNotIn("welcome_error", state)
        self.assertTrue(accept_welcome(state, True))
        self.assertEqual(state["display_name"], "Guest")

    def test_traversal_details(self):
        from core.graph import InvestmentGraph
        from core.storage import Holding

        g = InvestmentGraph()
        a, b, c = ("M", 1), ("S", "123456789"), ("M", 2)
        for i, manager in enumerate((1, 2), 1):
            g.add(Holding(i, manager, "Manager", "Issuer", "123456789", "Micro", 1, 100))
        label = lambda n: str(n[1])
        order, dist, parent = g.bfs(a)
        self.assertEqual(order, [a, b, c])
        self.assertEqual(
            [
                r["Distance d"]
                for r in traversal_rows(label, "BFS traversal", (order, dist, parent))
            ],
            [0, 1, 2],
        )
        self.assertEqual(
            traversal_rows(label, "BFS traversal", (order, dist, parent), 1, 1)[0]["Predecessor π"],
            "1",
        )
        steps = bfs_steps(g, label, a)
        self.assertEqual([r["Queue size"] for r in steps], [1, 1, 0])
        self.assertEqual([r["White remaining"] for r in steps], [1, 0, 0])
        discovery, finish, parent = g.dfs(a)
        self.assertEqual(
            [
                r["Finish f"]
                for r in traversal_rows(label, "DFS traversal", (discovery, finish, parent))
            ],
            [6, 5, 4],
        )
        db = SimpleNamespace(label=label, graph=g)
        for layout, nodes, edges in [
            ("local", [a, b], [(a, b)]),
            ("tree", order, [(a, b), (b, c)]),
            ("path", order, [(a, b), (b, c)]),
        ]:
            network_figure(db, nodes, edges, "Test", layout).to_json()