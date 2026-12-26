"""Negative controls for the evidence boundary, independent of the compiler corpus."""
from copy import deepcopy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import revisions as r


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pins = r.inputs()
        cls.rows = r.report(cls.pins)

    def test_compiler_matches_engineering_pin(self):
        receipt = json.loads((r.ROOT / "scripts/lumen-toolchain/pin.json").read_bytes())
        self.assertEqual(self.pins["declaredCompiler"], receipt["commit"])

    def test_coverage(self):
        self.assertEqual(len(self.rows), 64)
        self.assertEqual(len({row["id"] for row in self.rows}), 64)
        for row in self.rows:
            self.assertEqual(row["evidence"]["inputs"], self.pins)
            self.assertEqual(row["evidence"]["verdict"],
                             "passed" if row["layer"] == "schema" else "blocked")

    def test_duplicate_fields_on_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            for key, alternate in (("references", "references"), ("verdict", r"ver\u0064ict")):
                with self.subTest(key=key):
                    raw = json.dumps(self.rows)
                    marker = '"' + key + '":'
                    # Last-wins decoding would reconstruct a completely valid report.
                    path.write_text(raw.replace(marker, '"' + alternate + '": "passed", ' + marker, 1))
                    self.assertEqual(json.loads(path.read_bytes()), self.rows)
                    run = subprocess.run([sys.executable, "-B", r.__file__, "--verify", str(path)],
                                         capture_output=True, text=True)
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn("duplicate evidence field", run.stderr)

    def test_case_identity_and_actual_arguments(self):
        layers = ("reflection", "wire", "state", "client", "provider", "interop")
        expected = {"1329-" + layer: layer for layer in layers}
        observed, wanted = [], []
        real = r.Draft202012Validator

        # Observe the actual validation boundary. The verdict alone cannot
        # distinguish Delete preview from a second copy of Delete commit.
        def witness(document):
            validator = real(document)

            def evolve(*, schema):
                target = validator.evolve(schema=schema)

                def is_valid(value):
                    observed.append((schema["$ref"], deepcopy(value)))
                    return target.is_valid(value)

                return SimpleNamespace(is_valid=is_valid)

            return SimpleNamespace(evolve=evolve)

        for profile in ("set1", "combined"):
            _, ops = r.profile(profile, self.pins["manifests"][profile])
            prefix = "1329-" + profile + "-"
            expected[prefix + "shared"] = "schema"
            for name, op, edit in (
                ("show", "core/show", {}),
                ("update", "core/update", {"body": {"kind": "merge", "value": {"title": "new"}}}),
                ("preview", "core/delete", {"dryRun": True}),
                ("delete", "core/delete", {"dryRun": False}),
            ):
                for mode in (["plain"] if name == "show" else ["plain", "guard"]):
                    for label, pin in (("omitted", {}), ("pin", {"rev": "r7"}),
                                       ("null", {"rev": None}), ("boolean", {"rev": False})):
                        args = {"target": {"id": "a", **pin}, **edit}
                        if mode == "guard":
                            args["ifRevision"] = "r7"
                        wanted.append((ops[op]["arguments"], args))
                        expected[prefix + name + "-" + mode + "-" + label] = "schema"

        with patch.object(r, "Draft202012Validator", witness):
            rows = r.report(self.pins)
        self.assertCountEqual([(row["id"], row["layer"]) for row in rows], expected.items())
        self.assertEqual(json.dumps(observed, sort_keys=True), json.dumps(wanted, sort_keys=True))

    def test_misattribution(self):
        for change in ("missing", "duplicate", "stale", "typed", "product"):
            with self.subTest(change=change):
                rows = deepcopy(self.rows)
                if change == "missing":
                    rows.pop()
                elif change == "duplicate":
                    rows.append(rows[0])
                elif change == "stale":
                    rows[0]["evidence"]["inputs"]["commit"] = "0" * 40
                elif change == "typed":
                    rows[0]["evidence"]["observations"]["accepted"] = 1
                else:
                    provider = next(x for x in rows if x["layer"] == "provider")
                    provider["evidence"] = rows[0]["evidence"]
                with self.assertRaises(ValueError):
                    r.verify(rows, self.rows)

    def test_stale_second_profile(self):
        stale = deepcopy(self.pins)
        stale["manifests"]["combined"] = "0" * 64
        verdicts = {row["id"]: row["evidence"]["verdict"] for row in r.report(stale)}
        self.assertEqual(verdicts["1329-set1-shared"], "passed")
        self.assertEqual(verdicts["1329-combined-shared"], "failed")
        self.assertEqual(verdicts["1329-combined-preview-guard-null"], "blocked")

    def test_reject_all_does_not_prove_null_refusal(self):
        schema, ops = r.profile("set1", self.pins["manifests"]["set1"])
        target = ops["core/update"]["arguments"].split("/")[-1]
        schema["$defs"][target] = False
        with patch.object(r, "profile", return_value=(schema, ops)):
            verdicts = {row["id"]: row["evidence"]["verdict"] for row in r.report(self.pins)}
        self.assertEqual(verdicts["1329-set1-update-guard-omitted"], "failed")
        self.assertEqual(verdicts["1329-set1-update-guard-null"], "blocked")
        self.assertEqual(verdicts["1329-set1-show-plain-pin"], "passed")


if __name__ == "__main__":
    unittest.main()
