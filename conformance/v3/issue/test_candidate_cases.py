import unittest
from copy import deepcopy
from unittest.mock import patch

import candidate_cases as c


class Selection(unittest.TestCase):
    def test_scope(self):
        result = c.selection()
        self.assertEqual(sum(map(len, result["suites"].values())), 417)
        self.assertEqual(c.Counter(result["separateProduct"].values()), {
            "beads-common/advance": 2, "beads-common/sweepIssues": 1,
            "beads-common/metadata/compare-and-set": 10})
        original = {r["id"]: r for make, _, _ in c.SUITES.values() for r in make()}
        changed = [r for group in result["suites"].values() for r in group if r != original[r["id"]]]
        self.assertEqual(len(changed), 10)
        requests = [s for r in changed for s in c.steps(r)]
        self.assertEqual(sum(1 for s in requests if s.get("op") == c.RENAMED and s["arguments"] == {}), 2)
        append, = (s for s in requests if s.get("op") == c.APPEND)
        self.assertEqual(append["arguments"], {"target": {"id": "demo-comment-a"}, "body": "First comment"})
        self.assertEqual(set(original) - result["separateProduct"].keys(),
                         {r["id"] for group in result["suites"].values() for r in group})

    def test_unchanged_original(self):
        row = next(r for r in c.corpus() if r["id"] == "comment")
        before = deepcopy(row)
        candidate = c.translate(row)
        self.assertNotEqual(row, candidate)
        self.assertEqual(row, before)
        row["steps"][1]["arguments"]["target"] = {"id": "other"}
        with self.assertRaises(ValueError):
            c.translate(row)

    def test_historical_drift(self):
        make, count, lock = c.SUITES["default"]
        rows = list(make())
        next(r for r in rows if r["id"] == "cas-null")["steps"].pop()
        with patch.dict(c.SUITES, default=(lambda: rows, count, lock)):
            with self.assertRaisesRegex(ValueError, "historical"):
                c.selection()

    def test_no_legacy_route(self):
        with patch.object(c, "translate", deepcopy):
            with self.assertRaisesRegex(ValueError, "changed cases"):
                c.selection()

    def test_wrong_index(self):
        with patch.object(c, "INDEX", "0" * 64):
            with self.assertRaisesRegex(ValueError, "identity index"):
                c.selection()
