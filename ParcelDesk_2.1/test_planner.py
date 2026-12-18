import sqlite3
import tempfile
import unittest
from pathlib import Path
from planner import run

class PlannerTests(unittest.TestCase):
    def simulate(self, message, actions):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "db"
        self.contexts = []
        def scripted(model, context):
            self.contexts.append(dict(context["observations"]))
            return {"action": next(actions)}
        return run(message, {}, "case", self.db, "test", scripted)

    def test_return(self):
        reply, _ = self.simulate("Return my unopened order 1004",
                                 iter(["lookup_order", "read_policy", "assess_return"]))
        self.assertEqual(self.contexts[1]["order"]["days_since_delivery"], "30")
        self.assertEqual(self.contexts[2]["policy"]["window_days"], 30)
        self.assertIn("Eligible.", reply)

    def test_missing_record(self):
        reply, _ = self.simulate("Track 9999", iter(["lookup_order", "escalate"]))
        self.assertIsNone(self.contexts[1]["order"])
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select id from tickets where case_id='case'").fetchone(), (1,))
        self.assertIn("#1", reply)

    def test_unsupported_claim(self):
        reply, _ = self.simulate("Return 1001", iter(["assess_return"]))
        self.assertIn("Unable to complete", reply)

    def test_tracking_cannot_end_return(self):
        state = {}
        actions = iter(["lookup_order", "report_tracking", "assess_return"])
        def model(_, context):
            self.assertNotIn("report_tracking", context["allowed"])
            return {"action": next(actions)}

        reply, trace = run("Can I return order 1001?", state, "a", ":memory:", "test", model)
        self.assertIn("Have you opened", reply)
        self.assertTrue(any("policy.json" in line for line in trace))
        actions = iter(["read_policy", "lookup_order", "assess_return"])
        reply, _ = run("No, they are unopened.", state, "a", ":memory:", "test", model)
        self.assertIn("Eligible.", reply)

    def test_tracking_still_available(self):
        reply, _ = self.simulate("Track order 1002", iter(["lookup_order", "report_tracking"]))
        self.assertIn("In transit", reply)
