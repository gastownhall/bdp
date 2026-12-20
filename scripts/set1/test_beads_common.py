"""Check the Beads draft separately so the Set 1 build never needs it."""
import re
import unittest

import yaml

from build import ROOT, bind, packages, read_package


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
    def test_analysis_preserves_read_contracts(self):
        folder = ROOT / "specs/src/packages/beads-common"
        manifest = yaml.safe_load((folder / "beads-common.lumen.md").read_text().split("---\n")[1])
        self.assertEqual(manifest["package"], "beads-common")
        self.assertEqual(manifest["files"], ["analysis.lumen.md", "journal.lumen.md"])
        imports = packages(ROOT)
        self.assertEqual(set(manifest["imports"]), set(imports))
        source = (folder / "analysis.lumen.md").read_text()
        # Pinned Lumen rejects hyphenated manifest names. Check the bound module only.
        common = bind({"analysis.lumen.md": read_package(source)}, package="beads-common", imports=imports)
        self.assertFalse(common.diagnostics, common.diagnostics)
        names = {"duplicates", "similar", "lint", "stale", "DuplicateGroup", "SimilarPair", "LintResult"}
        self.assertEqual(set(common.root.exports), names)
        self.assertTrue(names.isdisjoint(imports["stdlib"].root.exports))
        old = declarations((ROOT / "conformance/gate/tests/fixtures/pre-rc6/stdlib.lumen.md").read_text())
        self.assertEqual(declarations(source), {name: old[name] for name in names})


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
        def replay(rows, since=0, limit=0):
            if since < 0 or limit < 0 or rows is None:
                raise ValueError
            result = []
            for row in rows:
                if row["seq"] <= since:
                    continue
                expected = result[-1]["seq"] if result else since
                if expected and row["seq"] != expected + 1:
                    raise ValueError
                result.append(row)
                if len(result) == limit:
                    break
            return result

        rows = [dict(seq=7, ts="t", issue_id="i", issue=None, op="delete", actor="a"),
                dict(seq=8, ts="t", issue_id="i", issue=None, op="dep_remove", dep={"x": 2})]
        self.assertEqual(replay(rows, limit=1) + replay(rows, since=7), rows)
        self.assertEqual(replay(rows, since=9), [])
        for args in [(None,), (rows, -1), (rows, 0, -1), (rows, 5),
                     ([rows[0], dict(rows[1], seq=9)],)]:
            with self.assertRaises(ValueError):
                replay(*args)


if __name__ == "__main__":
    unittest.main()
