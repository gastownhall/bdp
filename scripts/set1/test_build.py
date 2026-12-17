import json
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import yaml

from build import ROOT, build, sources
from projection import Projection


class SetOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build(ROOT)
        cls.docs = {k: yaml.safe_load(cls.files[k + ".yaml"]) for k in ("model", "core", "stdlib")}

    def test_only_explicit_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in sources(ROOT):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            self.assertEqual(build(root), self.files)
            (root / name).write_text("drift")
            with self.assertRaisesRegex(ValueError, "source drift"):
                build(root)

    def test_distribution(self):
        for key, doc in self.docs.items():
            md = self.files[key + ".package.md"]
            self.assertEqual(doc, yaml.safe_load(md.split("---\n")[1]))
            self.assertEqual(doc["package"], key)
            for imported, spec in doc.get("imports", {}).items():
                self.assertEqual(spec["authority"], self.docs[imported]["authority"])
                self.assertEqual(spec["version"], self.docs[imported]["version"])
        self.assertIn("Package", self.docs["model"]["beadTypes"])
        self.assertEqual(self.docs["core"]["beadTypes"]["RelationshipType"]["refines"],
                         "model.BeadType")
        self.assertEqual(self.docs["stdlib"]["operations"]["query"]["$metadata"]["extern.cli"]["name"],
                         "query")
        self.assertIs(self.docs["stdlib"]["operations"]["deleteMany"]["parameters"]["dryRun"]["default"],
                      False)

    def test_operation_roots(self):
        ops = json.loads(self.files["operations.json"])
        self.assertEqual(len(ops), 15)
        self.assertEqual([k for k, op in ops.items() if op["transport"] == "GET"], ["core/show"])
        self.assertEqual(ops["stdlib/query"]["responseFormat"], ["json", "jsonl"])
        self.assertIn("core.ListLimits", ops["core/list"]["limitsClosure"])
        self.assertIn("core.rel__any__any", ops["stdlib/graph"]["successClosure"])
        self.assertIn("model.Operation", json.loads(self.files["closure.json"])["core.ref__model.Operation"])

    def test_nested_and_duplicate_members(self):
        docs = deepcopy(self.docs)
        docs["core"]["modules"] = {"nested": {}}
        with self.assertRaisesRegex(ValueError, "nested"):
            Projection(docs)
        del docs["core"]["modules"]
        for name, error in [("child/read", "nested"), ("child.read", "nested"), ("show", "duplicate")]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, error):
                Projection({"model": {"beadSchemas": {name: {}}, "operations": {"show": {}}}})

    def test_resolution(self):
        for name, patch, error in [
            ("foreign", {"type": "proposed.Issue"}, "undeclared import"),
            ("unknown", {"type": "Missing"}, "unresolved type"),
            ("wrong kind", {"type": "list"}, "unresolved type"),
            ("alias", {"type": "Broken"}, "non-consuming cycle"),
            ("union", {"anyOf": [{"type": "Broken"}, {"type": "string"}]}, "non-consuming cycle"),
            ("arity", {"type": "Edit"}, "wrong arity"),
            ("erased", {"type": "ref", "arguments": [{"type": "Missing"}]}, "unresolved type"),
            ("anonymous", {"type": "ref", "arguments": [{"properties": {}}]}, "only named"),
            ("new generic", {"typeParameters": {"T": {}}, "type": "T"}, "unsupported generic"),
        ]:
            docs = deepcopy(self.docs)
            docs["core"]["beadSchemas"]["Broken"] = patch
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, error):
                Projection(docs).compile()

    def test_expanding_generic(self):
        docs = deepcopy(self.docs)
        docs["core"]["beadSchemas"]["Edit"]["properties"] = {
            "next": {"type": "Edit", "arguments": [{"type": "ref", "arguments": [{"type": "T"}]}]}}
        with self.assertRaisesRegex(ValueError, "expanding generic"):
            Projection(docs).compile()


if __name__ == "__main__":
    unittest.main()
