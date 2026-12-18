import sqlite3
import tempfile
import unittest
from pathlib import Path
from agent import respond

class SupportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "tickets.sqlite"
        self.state = {}

    def ask(self, message):
        return respond(message, self.state, "demo", self.db)[0]

    def test_followups(self):
        self.assertIn("order number", self.ask("Return please"))
        self.assertIn("Have you opened", self.ask("1001"))
        self.assertIn("Eligible.", self.ask("No"))

    def test_tracking(self):
        self.assertIn("in transit", self.ask("Where is 1002?"))

    def test_boundary(self):
        self.assertIn("Eligible.", self.ask("Return unopened order 1004"))

    def test_opened(self):
        self.assertIn("Ineligible.", self.ask("Return opened item 1001"))

    def test_expired(self):
        self.assertIn("outside", self.ask("Return 1003"))

    def test_in_transit(self):
        self.assertIn("after delivery", self.ask("Return 1002"))

    def test_escalation(self):
        self.assertIn("ticket #1", self.ask("Track 9999"))
        self.assertIn("ticket #1", self.ask("human please"))
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("select count(*) from tickets").fetchone()[0], 1)

if __name__ == "__main__":
    unittest.main()
