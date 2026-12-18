import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from rc7 import ROOT, build, selectors, sources


class Model(unittest.TestCase):
    def test_active_packages(self):
        files = build(ROOT)
        defs = json.loads(files["set1.schema.json"])["$defs"]
        self.assertEqual(len(json.loads(files["operations.json"])), 9)
        self.assertEqual(defs["model.Authority"]["$ref"], "#/$defs/model.AbsoluteUri")
        self.assertFalse(any(k.startswith(("core.rel__", "core.RelationshipType")) for k in defs))
        self.assertIn("pointer", defs["stdlib.GraphEdge"]["required"])
        for op in json.loads(files["operations.json"]).values():
            self.assertTrue(op["packageAuthority"].startswith("urn:bdp:rc7:"))

    def test_memory_example(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in sources(ROOT):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            model = root / "specs/src/packages/model/model.lumen.md"
            text = model.read_text()
            example = text.split("## Markdown Projection")[1].split("```lumen\n")[1].split("```")[0]
            model.write_text(text + "\n```lumen!\n" + example + "```\n")
            bead = yaml.safe_load(build(root)["model.yaml"])["beadTypes"]["Memory"]
            self.assertEqual((bead["titleProperty"], bead["bodyProperty"]), ("title", "text"))

    def test_conflicts(self):
        title = {"$metadata": {"extern.bdp.title": True}}
        with self.assertRaises(ValueError):
            selectors({"properties": {"a": title, "b": title}})
        with self.assertRaises(ValueError):
            selectors({"properties": {"a": title}, "bodyProperty": "a"})


if __name__ == "__main__":
    unittest.main()
