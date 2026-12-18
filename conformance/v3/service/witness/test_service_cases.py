import unittest
from unittest.mock import Mock

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .service_cases import ROOT, Contracts, decode, grade, plan, preflight


class ServiceCases(unittest.TestCase):
    def test_blind_lock(self):
        cases, lock, _ = plan(ROOT / "fixtures/stdlib")
        self.assertEqual(len(cases), 14)
        self.assertEqual(len(lock["routes"]), 3)

    def test_json(self):
        for data in ['{"a":1,"\\u0061":2}', "NaN", "1e400"]:
            with self.assertRaises(ValueError):
                decode(data)

    def test_foreign_package_and_preflight(self):
        lock = {"ids": ["x"], "routes": {"flora/read": "sys/packages/flora/read"}}
        case = {
            "id": "x",
            "operation": "flora/read",
            "arguments": {},
            "sources": ["flora:1"],
            "expect": {"status": 200, "eq": {"/v": False}},
        }

        def check(rows):
            preflight(rows, lock, {"flora": 1})

        check([case])
        for rows in [
            [],
            [case, case],
            [dict(case, sources=["flora:1-2"])],
            [dict(case, operation="flora/../delete")],
            [dict(case, operation="flora/write")],
            [dict(case, skip=True)],
        ]:
            with self.assertRaises(ValueError):
                check(rows)
        for delta in [
            {"eq": {}},
            {"absent": ["/v"]},
            {"eq": {"/~3": 0}},
            {"skip": True},
        ]:
            with self.assertRaises(ValueError):
                check([dict(case, expect={**case["expect"], **delta})])

    def test_exact_json(self):
        body = {"a/b": {"~": [False, None]}}

        def compare(path, value, absent=()):
            return grade(
                Mock(),
                200,
                body,
                {"status": 200, "eq": {path: value}, "absent": absent},
            )

        self.assertFalse(compare("/a~1b/~0/0", False, ["/a~1b/~0/2"]))
        self.assertTrue(compare("/a~1b/~0/0", 0))
        self.assertTrue(compare("/a~1b/~0/2", None))
        self.assertTrue(compare("/a~1b/~0/0", False, ["/a~1b/~0/1"]))
        self.assertTrue(compare("/a~1b/~0/-1", None))

    def test_envelope_is_independent(self):
        self.assertTrue(
            grade(
                Contracts(),
                200,
                {"outcome": {"kind": "success"}},
                {"status": 200, "eq": {"/outcome/kind": "success"}},
            )
        )
        self.assertTrue(
            grade(Mock(), 400, {"code": "x"}, {"status": 200, "eq": {"/code": "x"}})
        )


if __name__ == "__main__":
    unittest.main()
