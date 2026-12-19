"""Local negative controls. Never contact an installed service."""
import csv
import json
import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from run_rc6 import check as check_run, ids
from .corpus import at, check, expand
from .frozen import Contracts, ROOT, inventory, bind, bindings
from .refusals import minima
from .provider_catalog import grade


class Corpus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = Contracts()

    def test_same_count_swap(self):
        with (ROOT/"rc6-inventory.csv").open() as f:
            rows = list(csv.DictReader(f))
        rows[1]["path"] = rows[0]["path"]
        with self.assertRaises(ValueError):
            inventory(rows, self.c.calls)

    def test_pointer_and_argument_types(self):
        self.assertEqual(at({"a/b": [{"~": 1}]}, "/a~1b/0/~0"), 1)
        self.assertEqual(expand("$create/id", {"create": {"id": "example"}}), "example")
        with self.assertRaises(KeyError):
            expand("$unknown", {})
        for got in (None, 0, "false"):
            self.assertTrue(check(got, {"eq": {"": False}}, self.c))

    def test_no_state_drift(self):
        for k in ("id", "body", "metadata"):
            expected = {"id": {"id": "a", "rev": "r"}, "body": {}, "metadata": {}}
            self.assertTrue(check(dict(expected, **{k: None}), {"eq": {"": expected}}, self.c))

    def test_delete_contract(self):
        spec = {"size": {"": 1}, "schema": {"/0": "stdlib.DeleteOutcome"},
                "eq": {"/0/status": "would-delete"}, "absent": ["/0/rev"]}
        row = {"ref": {"id": "a"}, "status": "would-delete"}
        self.assertFalse(check([row], spec, self.c))
        for wrong in (row, [], [row, row], [dict(row, rev="tombstone")],
                      [dict(row, status="deleted")]):
            self.assertTrue(check(wrong, spec, self.c))
        self.assertTrue(check([dict(row, status="failed")],
                              {"schema": {"/0": "stdlib.DeleteOutcome"}}, self.c))

    def test_missing_validator(self):
        row = dict(id={"id":"sys/packages/fixture/inspect"}, type="operation",
                   storageClass="intrinsic", body=dict(memberName="inspect", signature={}))
        self.assertIn("other/missing_validator", grade([row])[0]["first"])

    def test_lookup_and_scope_controls(self):
        for kind in ("bd", "bdp"):
            data = json.loads((ROOT/("fixtures/regression/catalog-"+kind+".json")).read_text())
            omitted = [r for r in data["cases"] if r["args"] == {} and not r["duplicate"]]
            local = [r for r in data["cases"] if r["args"] == {"scope": None}]
            self.assertEqual(len(local), 2)
            self.assertEqual(len(omitted), 2)
            self.assertTrue(all(r["binding"] == "accepted" for r in local))
            self.assertTrue(all(r["passed"] == (kind == "bd") for r in omitted))
            if kind == "bd":
                self.assertEqual(data["lookup"], {"404":90})
            expected = ids("provider_catalog", data)
            data["cases"].pop()
            with self.assertRaisesRegex(ValueError, "case"):
                check_run("provider_catalog", kind, data, expected, data["sha256"])

    def test_explicit_type_bindings(self):
        self.assertEqual(len(self.c.types), 90)
        self.assertEqual(sum(len(c["parameters"]) for c in self.c.types.values()), 363)
        for name in ("issue/mol/burn", "stdlib/delete"):
            self.assertEqual(self.c.types[name]["returns"], "[stdlib.DeleteOutcome]")
        self.assertEqual(self.c.types["stdlib/show"]["returns"], "proposed.ShowResult")
        self.assertEqual(self.c.types["issue/update"]["returns"], "[proposed.UpdateOutcome]")
        self.assertEqual(self.c.types["issue/priority"]["returns"], "core.rep<issue.Issue>")

    def test_no_implicit_type_fallback(self):
        docs = {k: v for k, v in self.c.docs.items() if k != "issue"}
        with self.assertRaises(ValueError):
            bind("rep<Issue>", "issue/update", docs)
        with self.assertRaises(ValueError):
            bind("text", "memory/get", self.c.docs)
        with self.assertRaises(ValueError):
            bindings([dict(path="stdlib/delete", parameters=[], returns="DeleteResult")], self.c.docs)

    def test_refusal_inputs(self):
        cases = minima(self.c, [{"id": "x"}, {"id": "y"}])
        self.assertEqual(len(cases), 36)
        self.assertEqual(sum(not a for a in cases.values()), 11)
        self.assertEqual(cases["stdlib/dep/relate"], {"a": {"id":"x"}, "b": {"id":"y"}})


if __name__ == "__main__":
    unittest.main()
