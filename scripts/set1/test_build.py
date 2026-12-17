import json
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
        core = {"show", "list", "create", "update", "delete"}
        stdlib = {"query", "search", "graph", "count", "stale", "duplicates",
                  "similar", "lint", "deleteMany", "reflect"}
        verbs = core | {"graph"}
        expected = ({f"core/{name}" for name in core}
                    | {f"stdlib/{name}" for name in stdlib}
                    | {f"stdlib/relationship/{name}" for name in verbs})
        self.assertEqual(set(ops), expected)
        self.assertEqual({k for k, op in ops.items() if "limits" in op},
                         {"core/list", "stdlib/relationship/list"})
        relationship = self.docs["stdlib"]["modules"]["relationship"]["operations"]
        self.assertEqual(set(relationship), verbs)
        self.assertEqual(relationship["list"]["limits"], {"type": "core.ListLimits"})
        for verb in verbs:
            op = ops[f"stdlib/relationship/{verb}"]
            self.assertEqual(op["transport"], "Call")
            self.assertEqual(op["packageAuthority"], self.docs["stdlib"]["authority"])
            self.assertEqual(op["packageAuthority"]["rev"], PIN)
            self.assertEqual(op["memberName"], f"relationship/{verb}")
            self.assertEqual(op["memberPointer"], f"/body/members/relationship~1{verb}")
            self.assertEqual(op["declaration"], f"stdlib.yaml#/modules/relationship/operations/{verb}")
            self.assertEqual(relationship[verb]["$metadata"]["extern.cli"]["name"], f"link {verb}")
            self.assertEqual(bool(relationship[verb].get("safe")), verb in {"graph", "show", "list"})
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
            name = "relationship/" + verb
            op = operations["stdlib/" + name]
            self.assertEqual(op["memberName"], name)
            self.assertEqual(op["memberPointer"], "/body/members/relationship~1" + verb)
            self.assertEqual(op["declaration"], "stdlib.yaml#/modules/relationship/operations/" + verb)
            self.assertEqual(op["transport"], "Call")
            address = {"body": {"members": result["members"]["stdlib"]}}
            for token in op["memberPointer"].split("/")[1:]:
                address = address[token.replace("~1", "/").replace("~0", "~")]
            self.assertEqual(address["id"], result["targets"]["stdlib/" + name])
            item = stdlib["modules"]["relationship"]["operations"][verb]
            self.assertEqual(bool(item.get("safe")), verb in ("show", "list", "graph"))
        self.assertEqual(operations["core/alias/set"]["memberName"], "alias/set")
        self.assertEqual(operations["stdlib/graph"]["memberName"], "graph")
        self.assertNotEqual(result["targets"]["stdlib/graph"], result["targets"]["stdlib/relationship/graph"])
        self.assertEqual(result["targets"]["stdlib/relationship/create"], "actions/42")
        self.assertEqual(pointer("members", "a~/b"), "/members/a~0~1b")
        with self.assertRaisesRegex(ValueError, "remapped"):
            example(SOURCE["stdlib"].replace("stdlib/relationship/create", "stdlib/graph"))

    def test_invalid_paths_and_bindings(self):
        for bad in ("", ".", "..", "a/b", "a.b", "a%2Fb", "a~1b", "a b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                relative(("relationship", bad))
        for doc in ({"modules": {"x": {}}, "operations": {"x": {}}},
                    {"modules": {"x": {}}, "imports": {"x": {}}}):
            with self.assertRaises(ValueError):
                Projection({"stdlib": doc})
        for address in ({"id": "x", "scope": None}, {"id": "x", "rev": "1"}, {"id": ""}):
            with self.assertRaises(ValueError):
                resolve({"alias/set": address}, "alias/set")
        with self.assertRaises(ValueError):
            resolve({"a": {"id": "x"}, "b": {"id": "x"}}, "a")
        with self.assertRaises(KeyError):
            resolve({"graph": {"id": "x"}}, "relationship/graph")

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
