"""Negative controls for the local fixture experiment."""
import json
from copy import deepcopy
import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .corpus import check, expand
from .frozen import ROOT, Contracts
from .vectors import compile_steps, infer, render


class Vectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads((ROOT/"vectors"/"show.json").read_text())
        cls.contracts = Contracts()
        saved = {"initial":{"id":{"id":"a"}}, "other":{"id":{"id":"b"}}}
        cls.steps = expand(compile_steps(cls.plan), saved)

    def test_fixture_decides(self):
        self.assertEqual([s["id"] for s in self.steps],
                         ["second", "absent", "first", "mixed", "reverse"])
        absent = self.steps[1]
        self.assertEqual(absent["size"], {"/found":0, "/missing":1})
        self.assertTrue(check({"found":[], "missing":[]}, absent, self.contracts))
        self.assertEqual(self.steps[0]["eq"]["/found/0/resource/body/title"], "V3 other")

    def test_order_sensitive(self):
        step = self.steps[-1]
        found = [{"ref":{"id":k}, "resource":{"id":{"id":k}, "type":"sample",
                  "body":{"title":t}}} for k, t in [("a","V3 sample"), ("b","V3 other")]]
        self.assertFalse(check({"found":found, "missing":[]}, step, self.contracts))
        for incorrect in (found[::-1], found[:1], [found[0],found[0]]):
            self.assertTrue(check({"found":incorrect, "missing":[]}, step, self.contracts))

    def test_only_fixture_booleans(self):
        expr = {"conditional":"@/exists","then":"@/title","else":None}
        self.assertIsNone(render(expr, {"exists":False}))
        for wrong in (0, 1, "false", None):
            with self.assertRaises(ValueError):
                render(expr, {"exists":wrong})
        with self.assertRaises(ValueError):
            render(dict(expr, conditional="$reply/ok"), {})
        with self.assertRaises(KeyError):
            render(expr, {})

    def test_no_silent_loss(self):
        for rows in ([], self.plan["map"] * 2):
            with self.assertRaises(ValueError):
                compile_steps(dict(self.plan, map=rows))

    def test_static_checks_even_with_only_present_rows(self):
        plan = deepcopy(self.plan)
        plan["map"] = [plan["map"][0]]
        plan["step"]["eq"]["else"] = "@/title"
        with self.assertRaisesRegex(ValueError, "branch"):
            compile_steps(plan)
        plan["step"]["eq"]["else"] = {"x": "@/typo"}
        with self.assertRaises(KeyError):
            compile_steps(plan)

    def test_literals_and_bounds(self):
        literal = {"literal": {"conditional":"@/not-a-field"}}
        self.assertEqual(infer(literal, self.plan["schema"]), "object")
        self.assertEqual(render(literal, {}), literal["literal"])
        with self.assertRaisesRegex(ValueError, "too many"):
            compile_steps(dict(self.plan, map=self.plan["map"] * 100))

    def test_repeat_input_retains_distinct_ids(self):
        first = self.plan["map"][0]
        rows = [first, dict(first, id="again")]
        one, two, *_ = compile_steps(dict(self.plan, map=rows))
        self.assertEqual(one["args"], two["args"])
        self.assertNotEqual(one["id"], two["id"])


if __name__ == "__main__":
    unittest.main()
