"""Frozen client corpus controls. No product binary required."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from jsonschema import ValidationError

# The repository shadow runner executes each Python test file directly.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .cli_values import (
    PIN,
    Contracts,
    adverse,
    canonical,
    check_settlement,
    digest,
    fixture,
    route,
    run_case,
    success,
    vectors,
)
from .client_gate import assess
from .client_suite import compare, index


class Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = Contracts()
        cls.responses = success(cls.c)

    def test_schema_samples(self):
        self.assertEqual(set(self.responses), {route(n) for n in self.c.types})
        for resp in self.responses.values():
            self.c.validate("core.Reply", resp["body"])

    def test_adverse_fixtures(self):
        faults = dict(adverse(self.c))
        self.assertEqual(len(faults), 13)
        self.assertEqual(faults["failure"]["status"], 409)
        self.assertEqual(faults["fault"]["status"], 400)
        for key in ("missing-value", "missing-outcome"):
            with self.assertRaises(ValidationError):
                self.c.validate("core.Reply", faults[key]["body"])
        self.assertNotIn("wrong-success-type", faults)

    def test_every_optional_and_both_booleans(self):
        with tempfile.TemporaryDirectory() as d:
            for surface in ("bd", "bd-reflected", "bdp"):
                rows = list(vectors(self.c, surface, Path(d)))
                ids = {r[0] for r in rows}
                self.assertEqual(len(rows), 446)
                self.assertEqual(len(ids), 446)
                for row in self.c.calls:
                    for p in row["parameters"]:
                        if not p["required"]:
                            key = row["path"] + "#" + p["name"]
                            self.assertIn(key + "/0", ids)
                            if p["type"] == "bool":
                                self.assertIn(key + "/1", ids)

    def test_incomplete_trace(self):
        data = dict(
            target=PIN,
            client="bd",
            sha256="abc",
            records={},
            fixtures=digest(
                canonical(
                    [fixture(self.c), self.responses, dict(adverse(self.c))]
                ).encode()
            ),
        )
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "test.json"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "inventory"):
                index(self.c, "bd", "cli_values", path, "abc")
            with self.assertRaisesRegex(ValueError, "client mismatch"):
                index(self.c, "bd", "cli_values", path, "def")

    def trial(self, output="false", code=0, keys=("a",), mode="success"):
        def invoke(argv):
            events = [
                [
                    "POST",
                    "/probe",
                    json.dumps(dict(arguments={"n": 0}, idempotencyKey=k)),
                ]
                for k in keys
            ]
            return SimpleNamespace(stdout=output, stderr="", returncode=code), events

        return run_case(invoke, [], "/probe", {"n": 0}, False, mode)["errors"]

    def test_output_identity(self):
        self.assertEqual(self.trial(), [])
        self.assertIn("changed JSON result", self.trial("0"))
        self.assertIn("invalid JSON output", self.trial('{"x":1,"x":2}'))
        self.assertIn("success exit", self.trial(code=1))
        self.assertIn("no dispatch", self.trial(keys=()))

    def test_error_and_retry(self):
        self.assertEqual(self.trial("fault", 4, mode="error"), [])
        self.assertIn("false success or silent error", self.trial(mode="error"))
        self.assertIn("retry changed key", self.trial(keys=("a", "b")))
        self.assertIn(
            "unexpected dispatch count or target", self.trial(keys=("a", "a"))
        )

    def test_missing_jobs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "report.json").write_text(
                json.dumps(dict(target=PIN, runs={}, infrastructure={}))
            )
            with self.assertRaisesRegex(ValueError, "jobs"):
                assess(root)

    def test_settled_cancellation(self):
        rsp = dict(adverse(self.c))["canceled"]
        self.assertEqual(rsp["status"], 202)
        for output in (rsp["body"], rsp["body"]["outcome"]):
            proc = SimpleNamespace(
                returncode=0, stdout=json.dumps(output), stderr="note"
            )
            self.assertEqual(check_settlement(proc, "canceled", rsp), [])
            proc.returncode = 5
            self.assertIn("expected exit 0", check_settlement(proc, "canceled", rsp))
            proc.stdout = '{"kind":"canceled"}'
            self.assertIn(
                "lost Problem or Outcome body", check_settlement(proc, "canceled", rsp)
            )

    def test_reject_incomplete_settlement_wrappers(self):
        cases = dict(adverse(self.c))
        canceled = cases["canceled"]
        problem = cases["problem"]
        for name, rsp, code, output in [
            ("canceled", canceled, 0, {"outcome": canceled["body"]["outcome"]}),
            ("canceled", canceled, 0, dict(canceled["body"], callId=None)),
            ("problem", problem, 4, {"problem": problem["body"], "kind": "fault"}),
        ]:
            proc = SimpleNamespace(
                returncode=code, stdout=json.dumps(output), stderr=""
            )
            self.assertIn(
                "lost Problem or Outcome body", check_settlement(proc, name, rsp)
            )
        for output in [problem["body"], {"problem": problem["body"]}]:
            proc = SimpleNamespace(returncode=4, stdout=json.dumps(output), stderr="")
            self.assertEqual(check_settlement(proc, "problem", problem), [])

    def test_timeout_retains_full_inventory(self):
        def timeout(argv):
            raise subprocess.TimeoutExpired(argv, 6)

        faults = dict(adverse(self.c))
        with tempfile.TemporaryDirectory() as tmp:
            records = {k: {"errors": []} for k, *_ in vectors(self.c, "bd", Path(tmp))}
            for label, rsp in faults.items():
                records["http/" + label] = dict(errors=[], response=rsp)
            label = "canceled"
            records["http/" + label] = run_case(
                timeout, [], "/probe", {}, None, "error", (label, faults[label])
            )
            data = dict(
                target=PIN,
                client="bd",
                sha256="abc",
                records=records,
                fixtures=digest(
                    canonical([fixture(self.c), self.responses, faults]).encode()
                ),
            )
            path = Path(tmp) / "trace.json"
            path.write_text(json.dumps(data))
            result = index(self.c, "bd", "cli_values", path, "abc")
            self.assertEqual(len(result), 459)
            self.assertEqual(
                {k: v for k, v in result.items() if v},
                {"http/canceled": ["TimeoutExpired"]},
            )

    def test_reused_output_is_infrastructure_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "witness.client_suite",
                    "--out",
                    tmp,
                    "--bd",
                    sys.executable,
                ],
                cwd=Path(__file__).resolve().parents[1],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn("infrastructure", proc.stderr)

    def test_compare(self):
        def report(h, red):
            return dict(
                target=PIN, suite="abc", runs={"job": dict(inventory=h, failed=red)}
            )

        self.assertEqual(
            compare(report("a", ["x", "y"]), report("a", ["z", "y"])),
            {"job": dict(fixed=["x"], regressed=["z"], stillRed=1)},
        )
        with self.assertRaises(ValueError):
            compare(report("a", []), report("b", []))


if __name__ == "__main__":
    unittest.main()
