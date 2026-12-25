"""Offline controls for the independent reader, with no checkout or network."""
import unittest
from copy import deepcopy
from unittest.mock import patch

import shadow


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.cases = {}
        self.rows = []
        self.pins = {"commit": "candidate"}
        for p in shadow.PROFILES:
            for k, _, _, expected in shadow.vectors():
                key = f"1329-{p}-{k}"
                self.cases[key] = (expected, expected)
                self.add(key, "schema", {"accepted": expected})
            self.add(f"1329-{p}-shared", "schema", "passed")
        for layer in shadow.BLOCKED:
            self.add("1329-" + layer, layer, None)
        shadow.compare(self.rows, self.pins, self.cases)

    def add(self, key, layer, result):
        self.rows.append(dict(
            id=key, layer=layer, issue=1329, expected=deepcopy(result),
            evidence=dict(inputs=self.pins.copy(), observations=result,
                          verdict="passed" if layer == "schema" else "blocked")
        ))

    def test_inventory(self):
        self.assertEqual(len(self.rows), 64)
        for i in range(64):
            with self.assertRaises(ValueError):
                shadow.compare(self.rows[:i] + self.rows[i + 1:], self.pins, self.cases)

    def test_coordinated_substitution(self):
        for i in range(len(self.rows)):
            rows = deepcopy(self.rows)
            row = rows[i]
            e = row["evidence"]
            if row["id"] in self.cases:
                wrong = not row["expected"]["accepted"]
                row["expected"]["accepted"] = e["observations"]["accepted"] = wrong
            elif row["layer"] == "schema":
                e["observations"] = "failed"
            else:
                e["verdict"] = "passed"
            with self.assertRaises(ValueError):
                shadow.compare(rows, self.pins, self.cases)

    def test_binding(self):
        vectors = list(shadow.vectors())
        self.assertEqual(len(vectors), 28)
        for name, operation, args, outcome in vectors:
            action, guard, variant = name.split("-")
            if operation == "delete":
                self.assertIs(args["dryRun"], action == "preview")
            self.assertEqual("ifRevision" in args, guard == "guard")
            self.assertEqual(outcome, variant == "omitted" or name == "show-plain-pin")
        for field, value in (("layer", "extra"), ("issue", 0)):
            rows = deepcopy(self.rows)
            rows[-1][field] = value
            with self.assertRaises(ValueError):
                shadow.compare(rows, self.pins, self.cases)
        self.rows[-1]["evidence"]["inputs"]["commit"] = "earlier"
        with self.assertRaises(ValueError):
            shadow.compare(self.rows, self.pins, self.cases)

    def test_source_drift(self):
        import json
        sources, files = shadow.roster("set1")
        model = "specs/src/packages/model/model.lumen.md"
        self.assertIn(model, sources)
        inputs = {path: b"old" for path in sources}
        manifest = json.dumps({
            "sources": {k: shadow.digest(v) for k, v in inputs.items()},
            "sha256": dict.fromkeys(files, "unread"),
        }).encode()
        inputs[model] = b"edited"
        inputs["specs/generated/set1/manifest.json"] = manifest
        inputs["conformance/v3/combined-identities.json"] = b'{"manifest":"unused"}'
        inputs["conformance/v3/set1.sha256"] = shadow.digest(manifest).encode()
        inputs["conformance/v3/COMBINED.md"] = b"Lumen `" + b"a" * 40 + b"` produced"
        with patch.object(shadow, "read_blobs", return_value=inputs):
            with self.assertRaisesRegex(ValueError, "stale " + model):
                shadow.replay("b" * 40)

    def test_incomplete(self):
        jobs = [dict(name=name, head_sha="candidate", conclusion="success",
                     steps=[dict(name=s, conclusion="success") for s in steps])
                for name, steps in shadow.STEPS.items()]
        shadow.inventory(jobs, "candidate")
        for j in range(2):
            with self.assertRaises(ValueError):
                shadow.inventory(jobs[j:j+1], "candidate")
            for outcome in ("skipped", "failure", "cancelled"):
                broken = deepcopy(jobs)
                broken[j]["steps"][0]["conclusion"] = outcome
                with self.assertRaises(ValueError):
                    shadow.inventory(broken, "candidate")

    def test_duplicate_and_nonfinite(self):
        for raw in (r'{"evidence":{"a":1,"\u0061":2}}', '[NaN]', '[Infinity]'):
            with self.assertRaises(ValueError):
                shadow.parse(raw)


if __name__ == "__main__":
    unittest.main()
