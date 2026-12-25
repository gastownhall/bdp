import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .blocks import execute
from .operation_probe import EXPECTED, canonical, decode, fixture


class Blocks(unittest.TestCase):
    def setUp(self):
        self.tree = decode(fixture("ordered"))
        self.mapping = self.tree["body"]["steps"][0]["call"]["arguments"]
        self.rows = self.tree["args"]["rows"]

    def test_exact_values(self):
        self.assertEqual(canonical(execute(self.tree, self.fail)), canonical(EXPECTED))

    def test_empty(self):
        self.rows.clear()
        self.assertEqual(execute(self.tree, self.fail)["values"], [])

    def test_null_and_missing(self):
        self.rows[1].update(keep=True, value=None)
        self.assertIsNone(execute(self.tree, self.fail)["values"][1]["value"])
        del self.rows[1]["value"]
        with self.assertRaisesRegex(ValueError, "missing key"):
            execute(self.tree, self.fail)

    def test_strict(self):
        self.rows[0]["keep"] = 1
        with self.assertRaisesRegex(ValueError, "strict boolean"):
            execute(self.tree, self.fail)

    def test_no_implicit_capture(self):
        self.mapping["args"]["fields"].clear()
        with self.assertRaisesRegex(ValueError, "unknown binding"):
            execute(self.tree, self.fail)

    def test_no_shadowing(self):
        self.mapping["item"]["value"] = "rows"
        with self.assertRaisesRegex(ValueError, "shadow"):
            execute(self.tree, self.fail)

    def test_list_population(self):
        flag = {"kind": "literal", "value": True}
        call = {"op": {"id": "sys/packages/core/list"}, "arguments": {"includeSystem": flag}}
        tree = {"body": {"steps": [{"call": call}]}}
        for value in (True, False):
            flag["value"] = value
            reads = []
            execute(tree, lambda op, args: reads.append((op, args)))
            self.assertEqual(reads, [("core/list", {"includeSystem": value})])
        flag["value"] = 1
        with self.assertRaisesRegex(ValueError, "strict boolean"):
            execute(tree, lambda *_: self.fail())

    def test_preflight_before_read(self):
        tree = decode(fixture("query"))
        tree["body"]["steps"][1]["call"]["op"]["id"] = "sys/packages/stdlib/delete"
        with self.assertRaisesRegex(ValueError, "unsupported"):
            execute(tree, lambda *_: self.fail())

    def test_failure_stops_later_steps(self):
        reads = []

        def stop(op, args):
            reads.append(op)
            raise RuntimeError

        with self.assertRaises(RuntimeError):
            execute(decode(fixture("query")), stop)
        self.assertEqual(reads, ["stdlib/query"])

    def test_tree_data(self):
        obj = {"kind": "bindingRef", "name": "missing"}
        result = execute(
            {"body": {"steps": [], "result": {"kind": "literal", "value": obj}}},
            self.fail,
        )
        self.assertEqual(result, obj)


if __name__ == "__main__":
    unittest.main()
