import json
import re
import shutil
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

import yaml

from build import PIN, ROOT, build, sources
from projection import Projection
from example import SOURCE, example
from member_paths import pointer, relative, resolve


class SetOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build(ROOT)
        cls.docs = {k: yaml.safe_load(cls.files[k + ".yaml"]) for k in ("model", "core", "stdlib")}

    def test_stdlib_uses_current_read_and_write_names(self):
        for name in ("stdlib.yaml", "stdlib.package.md"):
            with self.subTest(name=name):
                self.assertNotRegex(self.files[name], r"(?i)\b(?:EnumerateCaps|enumerate|put)\b")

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
        self.assertEqual(set(self.docs["stdlib"]["operations"]), {"query", "search", "graph", "count"})

    def test_model_chapters(self):
        model = self.docs["model"]
        self.assertEqual(set(self.docs["core"]["imports"]), {"model"})
        self.assertIn("Package", model["beadTypes"])
        body = self.files["model.package.md"].split("---\n", 2)[2]
        for group in ("beadTypes", "beadSchemas"):
            for name in model[group]:
                self.assertEqual(body.count(f"\n### {name}\n"), 1, name)
        self.assertIn("#### [member-path]", body)
        self.assertIn("**Fields**", body.split("### Package\n")[1].split("\n### ")[0])
        self.assertNotIn("published/package", body)
        self.assertNotIn("```lumen!", body)

    def test_reading_editions(self):
        for key in ("core", "stdlib"):
            text = self.files[key + ".package.md"].split("---\n", 2)[2]
            for name, op in self.docs[key]["operations"].items():
                read = name not in {"create", "update", "delete"}
                self.assertEqual(bool(op.get("safe")), read)
                self.assertEqual(bool(op.get("idempotent")), read)
                heading = f"\n## {name}\n"
                self.assertEqual(text.count(heading), 1)
                section = text.split(heading)[1].split("\n## ")[0]
                decl = ("readonly " if read else "") + "operation " + name + "("
                order = [section.index(x) for x in
                         (decl, "**Parameters**", "**Returns**", "### Requirements\n")]
                self.assertEqual(order, sorted(order))
                self.assertRegex(section[order[-1]:], r"\n#### \[[a-z0-9-]+\] \S")
                params = section[order[1]:order[2]]
                self.assertEqual(re.findall(r"^\| `(\w+)` \|", params, re.M),
                                 list(op["parameters"]))
            ids = re.findall(r"^#+ \[([\w-]+)\]", text, re.M)
            self.assertEqual(len(ids), len(set(ids)))
            self.assertNotIn("```lumen!", text)
        core = self.files["core.package.md"]
        self.assertIn("### selector\n", core)
        self.assertIn("### Capabilities\n", core)
        self.assertIn("**Fields**", core.split("### Capabilities\n")[1].split("\n### ")[0])

    def test_operation_roots(self):
        ops = json.loads(self.files["operations.json"])
        core = {"show", "list", "create", "update", "delete"}
        stdlib = {"query", "search", "graph", "count"}
        expected = ({f"core/{name}" for name in core}
                    | {f"stdlib/{name}" for name in stdlib})
        self.assertEqual(set(ops), expected)
        self.assertEqual({k for k, op in ops.items() if "limits" in op},
                         {"core/list", "core/update", "core/delete"})
        for verb in ("update", "delete"):
            self.assertIn(f"core.{verb.title()}Limits", ops[f"core/{verb}"]["limitsClosure"])
        for op in ops.values():
            self.assertEqual(op["packageAuthority"]["rev"], PIN)
        manifest = json.loads(self.files["manifest.json"])
        self.assertEqual(set(manifest["authorities"]), {"model", "core", "stdlib"})
        for excluded in ("stdlib-proposed", "beads-common"):
            self.assertFalse(any(excluded in source for source in manifest["sources"]))
            self.assertFalse(any(excluded in path for path in self.files))
        self.assertEqual([k for k, op in ops.items() if op["transport"] == "GET"], ["core/show"])
        self.assertEqual(ops["stdlib/query"]["responseFormat"], ["json", "jsonl"])
        self.assertIn("core.ListLimits", ops["core/list"]["limitsClosure"])
        self.assertIn("core.rel__any__any", ops["stdlib/graph"]["successClosure"])
        self.assertIn("model.Operation", json.loads(self.files["closure.json"])["core.ref__model.Operation"])

    def test_nested_and_duplicate_members(self):
        docs = deepcopy(self.docs)
        docs["core"]["modules"] = {"nested": {"beadSchemas": {"X": {"type": "string"}}}}
        with self.assertRaisesRegex(ValueError, "nested"):
            Projection(docs)
        del docs["core"]["modules"]
        for name, error in [("child/read", "nested"), ("child.read", "nested"), ("show", "duplicate")]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, error):
                Projection({"model": {"beadSchemas": {name: {}}, "operations": {"show": {}}}})

    def test_nested_operations(self):
        result = example()
        stdlib = result["packages"]["stdlib"]
        operations = result["operations"]
        self.assertEqual(len(operations), 8)
        for verb in ("create", "update", "delete", "show", "list", "graph"):
            name = "archive/" + verb
            op = operations["stdlib/" + name]
            self.assertEqual(op["memberName"], name)
            self.assertEqual(op["memberPointer"], "/body/members/archive~1" + verb)
            self.assertEqual(op["declaration"], "stdlib.yaml#/modules/archive/operations/" + verb)
            self.assertEqual(op["transport"], "Call")
            address = {"body": {"members": result["members"]["stdlib"]}}
            for token in op["memberPointer"].split("/")[1:]:
                address = address[token.replace("~1", "/").replace("~0", "~")]
            self.assertEqual(address["id"], result["targets"]["stdlib/" + name])
            item = stdlib["modules"]["archive"]["operations"][verb]
            self.assertEqual(bool(item.get("safe")), verb in ("show", "list", "graph"))
        self.assertEqual(operations["core/settings/set"]["memberName"], "settings/set")
        self.assertEqual(operations["stdlib/graph"]["memberName"], "graph")
        self.assertNotEqual(result["targets"]["stdlib/graph"], result["targets"]["stdlib/archive/graph"])
        self.assertEqual(result["targets"]["stdlib/archive/create"], "actions/42")
        self.assertEqual(pointer("members", "a~/b"), "/members/a~0~1b")
        with self.assertRaisesRegex(ValueError, "remapped"):
            example(SOURCE["stdlib"].replace("stdlib/archive/create", "stdlib/graph"))

    def test_invalid_paths_and_bindings(self):
        for bad in ("", ".", "..", "a/b", "a.b", "a%2Fb", "a~1b", "a b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                relative(("archive", bad))
        for doc in ({"modules": {"x": {}}, "operations": {"x": {}}},
                    {"modules": {"x": {}}, "imports": {"x": {}}}):
            with self.assertRaises(ValueError):
                Projection({"stdlib": doc})
        for address in ({"id": "x", "scope": None}, {"id": "x", "rev": "1"}, {"id": ""}):
            with self.assertRaises(ValueError):
                resolve({"settings/set": address}, "settings/set")
        with self.assertRaises(ValueError):
            resolve({"a": {"id": "x"}, "b": {"id": "x"}}, "a")
        with self.assertRaises(KeyError):
            resolve({"graph": {"id": "x"}}, "archive/graph")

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
