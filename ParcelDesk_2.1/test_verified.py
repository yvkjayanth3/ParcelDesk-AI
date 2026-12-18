import unittest
from verified import verified


class Checks(unittest.TestCase):
    def test_retry(self):
        proposals = iter(["read_policy", "lookup_order", "report_tracking"])
        answer, trace = verified("Track 1002", {}, "a", ":memory:", "",
                                 lambda *_: {"action": next(proposals)})
        self.assertIn("In transit", answer)
        self.assertTrue(any("Blocked" in t for t in trace))

    def test_limit(self):
        answer, trace = verified("Track 1002", {}, "b", ":memory:", "",
                                 lambda *_: {"action": "read_policy"})
        self.assertIn("ticket", answer)
        self.assertEqual(sum("Blocked" in t for t in trace), 2)
