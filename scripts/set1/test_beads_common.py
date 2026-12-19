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
        self.assertEqual(manifest["files"], ["analysis.lumen.md"])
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


if __name__ == "__main__":
    unittest.main()
