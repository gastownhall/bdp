"""Check the Beads draft separately so the Set 1 build never needs it."""
import json
import re
import unittest

import yaml

from build import ROOT, VERSION, bind, load_package, packages, read_package


def declarations(text):
    result = {}
    for block in re.findall(r"^```lumen!\n(.*?)^```", text, re.M | re.S):
        match = re.search(r"^(?:fn|type) (\w+)", block, re.M)
        if match:
            # Explicit imports replace the original Stdlib ambient names.
            block = re.sub(r"^---bdp.path: stdlib/\w+\n", "", block, flags=re.M)
            block = block.replace("core.ref<core.Resource>", "ref<resource>")
            block = re.sub(r"\b(?:model|core|stdlib)\.(?=integer|Resource|FieldPath|PathString|QueryExpr)", "", block)
            result[match[1]] = block
    return result


class BeadsCommon(unittest.TestCase):
    def test_draft_import_targets(self):
        # Module binding below supplies packages directly and bypasses import lookup.
        targets = {name: (name, VERSION) for name in packages(ROOT)}
        for name in ("beads-common", "stdlib-proposed"):
            with self.subTest(package=name):
                path = ROOT / "specs/src/packages" / name / f"{name}.lumen.md"
                manifest = yaml.safe_load(path.read_text().split("---\n")[1])
                actual = {}
                for alias, spec in manifest["imports"].items():
                    if isinstance(spec, str):
                        spec = {"version": spec}
                    actual[alias] = (spec.get("package", alias), spec["version"])
                expected = targets.copy()
                if name == "beads-common":
                    expected["issue"] = ("issue", "0.1.0-draft.1")
                    self.assertIn("issue-workflows.lumen.md", manifest["files"])
                self.assertEqual(actual, expected)

    def test_issue_workflows(self):
        base = ROOT / "specs/src/packages"

        def resolve(_, key, requirement):
            folder = base / key
            if key == "annotation":
                folder /= "rc7"
            return folder / (key + ".lumen.md")

        issue = load_package(base / "issue/rc7/issue.lumen.md", resolve=resolve,
                             ambient=("any", "bool", "null", "number", "string", "Result",
                                      "Outcome", "seq", "stream", "set", "inverse", "value"))
        self.assertFalse(issue.diagnostics, issue.diagnostics)
        imports = dict(packages(ROOT), issue=issue)
        source = base / "beads-common/issue-workflows.lumen.md"
        common = bind({source.name: read_package(source.read_text())},
                      package="beads-common", imports=imports)
        self.assertFalse(common.diagnostics, common.diagnostics)
        names = {"advanceMolecule", "sweepIssues", "compareAndSetMetadata", "AdvanceError", "CasError"}
        self.assertEqual(set(common.root.exports), names)
        self.assertTrue(names.isdisjoint(issue.root.exports))

    def test_report_examples(self):
        # duplicate-report-facts: exercise the bound report shapes against the published example.
        path = ROOT / "specs/src/packages/beads-common/analysis.lumen.md"
        source = path.read_text()
        imports = packages(ROOT)
        common = bind({path.name: read_package(source)}, package="beads-common", imports=imports)
        self.assertFalse(common.diagnostics, common.diagnostics)
        exports = common.root.exports
        pair = exports["SimilarPair"].node.body.fields
        group = exports["DuplicateGroup"].node.body.fields
        refs = imports["model"].root.exports["ResourceId"].node.body.fields
        for ref in (pair[0].type, pair[1].type, group[0].type.element):
            self.assertEqual(ref.name.path, ["core", "ref"])
            self.assertEqual(ref.arguments[0].name.path, ["core", "Resource"])
        self.assertEqual([f.name for f in pair if not f.optional], ["a", "b", "score"])
        self.assertEqual([f.name for f in group if not f.optional], ["members"])
        threshold = next(p for p in exports["similar"].node.parameters if p.name == "threshold")
        for field in (pair[2], threshold):
            self.assertEqual(field.type.name.path, ["number"])
            self.assertEqual(field.metadata.extra["jsonschema"], {"minimum": 0, "maximum": 1})

        def shape(record, fields):
            return ({f.name for f in fields if not f.optional} <= record.keys()
                    <= {f.name for f in fields})

        def matches(report, floor):
            # similar-score-scope and similar-threshold. No scoring algorithm is prescribed.
            def valid(value, field):
                bounds = field.metadata.extra["jsonschema"]
                return type(value) in (int, float) and bounds["minimum"] <= value <= bounds["maximum"]

            if not valid(floor, threshold):
                return False
            previous = 1
            for row in report:
                if not shape(row, pair) or not all(shape(row[k], refs) for k in ("a", "b")):
                    return False
                if not valid(row["score"], pair[2]) or not floor <= row["score"] <= previous:
                    return False
                previous = row["score"]
            return True

        sample = source.split("#### `SimilarPair`")[1].split("```json\n")[1].split("```")[0]
        row, = json.loads(sample)
        self.assertTrue(matches([row], 0.75))
        self.assertFalse(matches([row], 0.76))
        self.assertFalse(matches([dict(row, a=dict(row["a"], body={}))], 0))
        self.assertFalse(matches([dict(row, title="display")], 0))
        self.assertFalse(matches([{"a": row["a"], "b": row["b"]}], 0))
        exact = {"members": [row["a"], row["b"]], "contentKey": "same"}
        self.assertTrue(shape(exact, group))
        self.assertFalse(shape(dict(exact, priority=1), group))
        for bad in (-0.01, 1.01, "0.5", True, None):
            self.assertFalse(matches([dict(row, score=bad)], 0))
            self.assertFalse(matches([], bad))
        high = {"a": row["a"], "b": {"id": "issues/3"}, "score": 1}
        low = {"a": row["b"], "b": high["b"], "score": 0}
        self.assertTrue(matches([high], 1))
        self.assertTrue(matches([high, row, low], 0))
        self.assertFalse(matches([low, high], 0))

    def test_analysis_preserves_read_contracts(self):
        folder = ROOT / "specs/src/packages/beads-common"
        manifest = yaml.safe_load((folder / "beads-common.lumen.md").read_text().split("---\n")[1])
        self.assertEqual(manifest["package"], "beads-common")
        self.assertEqual(manifest["files"], ["analysis.lumen.md", "journal.lumen.md", "issue-workflows.lumen.md"])
        imports = packages(ROOT)
        self.assertEqual(set(manifest["imports"]), set(imports) | {"issue"})
        source = (folder / "analysis.lumen.md").read_text()
        # Pinned Lumen rejects hyphenated manifest names. Check the bound module only.
        common = bind({"analysis.lumen.md": read_package(source)}, package="beads-common", imports=imports)
        self.assertFalse(common.diagnostics, common.diagnostics)
        names = {"duplicates", "similar", "lint", "stale", "DuplicateGroup", "SimilarPair", "LintResult"}
        self.assertEqual(set(common.root.exports), names)
        self.assertTrue(names.isdisjoint(imports["stdlib"].root.exports))
        old = declarations((ROOT / "conformance/gate/tests/fixtures/pre-rc6/stdlib.lumen.md").read_text())
        # Only the two explicit range constraints differ from the migrated declarations.
        for name, line in (("similar", "    threshold?: number,"), ("SimilarPair", "  score: number,")):
            indent = line[:len(line) - len(line.lstrip())]
            self.assertEqual(old[name].count(line), 1)
            old[name] = old[name].replace(line, indent + "---jsonschema: { minimum: 0, maximum: 1 }\n" + line)
        self.assertEqual(declarations(source), {name: old[name] for name in names})


    def test_duplicate_issue_preview(self):
        # duplicates-issue-preview. IDs alone are insufficient to recommend a survivor.
        def winner(rows):
            return min(rows, key=lambda r: (-(3 * r[1] + r[2]), -r[3], r[0]))[0]

        self.assertEqual(winner([("a", 0, 2, 8), ("b", 1, 0, 0)]), "b")
        self.assertEqual(winner([("a", 1, 0, 0), ("b", 0, 3, 1)]), "b")
        self.assertEqual(winner([("b", 0, 3, 1), ("a", 1, 0, 1)]), "a")

    def test_journal_binding(self):
        folder = ROOT / "specs/src/packages/beads-common"
        files = {name: read_package((folder / name).read_text())
                 for name in ("analysis.lumen.md", "journal.lumen.md")}
        common = bind(files, package="beads-common", imports=packages(ROOT), ambient=("string", "bool", "null", "any", "number", "stream"))
        self.assertFalse(common.diagnostics, common.diagnostics)
        exports = common.root.exports
        op = exports["tailEvents"].node
        self.assertTrue(op.readonly)
        self.assertEqual(op.metadata.extra["extern.cli.name"], "events tail")
        self.assertEqual([(p.name, p.default.value) for p in op.parameters],
                         [("since", 0), ("follow", False), ("limit", 0)])
        self.assertEqual(op.returns.name.path, ["stream"])
        self.assertEqual(op.returns.arguments[0].name.path, ["Event"])
        record = exports["Event"].node.body
        self.assertEqual([f.name for f in record.fields if not f.optional],
                         ["seq", "ts", "op", "issue_id", "issue"])
        self.assertEqual([f.name for f in record.fields if f.optional], ["actor", "dep", "comment"])
        self.assertIsNotNone(record.additionalFields)

    def test_journal_examples(self):
        # Independent replay oracle for journal-tail-position and journal-tail-loss.
        def replay(rows, since=0, limit=0, head=0):
            if since < 0 or rows is None or (not rows and since < head):
                raise ValueError
            result = []
            for row in rows:
                if row["seq"] <= since:
                    continue
                expected = result[-1]["seq"] if result else since
                if row["seq"] != expected + 1:
                    raise ValueError
                result.append(row)
                if len(result) == limit:
                    break
            return result

        rows = [dict(seq=7, ts="t", issue_id="i", issue=None, op="delete", actor="a"),
                dict(seq=8, ts="t", issue_id="i", issue=None, op="dep_remove", dep={"x": 2})]
        self.assertEqual(replay(rows, since=6, limit=1) + replay(rows, since=7), rows)
        self.assertEqual(replay(rows, since=9), [])
        self.assertEqual(replay(rows, since=6, limit=-1), rows)
        self.assertEqual(replay([], since=8, head=8), [])
        self.assertEqual(replay([dict(rows[0], seq=1)])[0]["seq"], 1)
        for args in [(None,), (rows, -1), (rows,), (rows, 5), ([], 0, 0, 8),
                     ([rows[0], dict(rows[1], seq=9)], 6)]:
            with self.assertRaises(ValueError):
                replay(*args)


if __name__ == "__main__":
    unittest.main()
