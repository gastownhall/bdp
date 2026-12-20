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
        ops = json.loads(files["operations.json"])
        self.assertEqual(len(ops), 11)
        backup, restore = ops["core/export"], ops["core/import"]
        self.assertEqual(backup["transport"], "GET")
        self.assertNotIn("requestFormat", backup)
        self.assertEqual(backup["responseFormat"], ["jsonl"])
        self.assertEqual(restore["transport"], "POST")
        self.assertEqual(restore["requestFormat"], ["jsonl"])
        self.assertEqual(restore["responseFormat"], ["json"])
        self.assertEqual(restore["requestItemField"], "records")
        self.assertIsNone(backup["responseItemField"])
        self.assertEqual(defs["core.export.responseItem"], defs["core.import.requestItem"])
        self.assertEqual(ops["core/list"]["transport"], "Call")
        self.assertEqual(defs["model.Authority"]["$ref"], "#/$defs/model.AbsoluteUri")
        self.assertFalse(any(k.startswith(("core.rel__", "core.RelationshipType")) for k in defs))
        self.assertIn("pointer", defs["stdlib.GraphEdge"]["required"])
        for op in json.loads(files["operations.json"]).values():
            self.assertTrue(op["packageAuthority"].startswith("urn:bdp:rc7:"))

    def test_installed_field_sets(self):
        # core-list-field-cost, stdlib-field-cost
        files = build(ROOT)
        defs = json.loads(files["set1.schema.json"])["$defs"]
        ops = json.loads(files["operations.json"])
        for route in ("core/list", "stdlib/query", "stdlib/search", "stdlib/count"):
            entry = defs[ops[route]["limits"].split("/")[-1]]
            limits = defs[entry["$ref"].split("/")[-1]]
            fields = limits["properties"]
            self.assertFalse(limits.get("required"))
            self.assertFalse(limits["additionalProperties"])
            self.assertEqual("sortFields" in fields, route in ("core/list", "stdlib/query"))
            for name in ("filterFields", "sortFields"):
                if name in fields:
                    self.assertEqual(fields[name], {
                        "type": "array", "uniqueItems": True,
                        "items": {"$ref": "#/$defs/core.FieldPath"},
                    })
        self.assertNotIn("filterFields", defs["stdlib.GraphLimits"]["properties"])

    def test_computed_field_vectors(self):
        # core-list-computed-order. Reference cases use point reads after access checks.
        field = ["body", "visibleLinks"]
        links = {"a": ["b", "hidden"], "b": ["hidden"], "c": ["a", "b"]}

        def point(key):
            return {"id": key, "body": {"visibleLinks": sum(i in links for i in links[key])}}

        def read(limits, predicate, sort=()):
            # Exercise the permitted refusal policy, including non-primary keys.
            for name, paths in (("filterFields", [predicate]), ("sortFields", sort)):
                if name in limits and any(path not in limits[name] for path in paths):
                    raise ValueError("limit-exceeded")
            rows = [point(key) for key in links]
            matches = [row for row in rows if row["body"][predicate[1]] > 0]
            for path in reversed(sort):
                matches.sort(key=lambda row: row["body"][path[1]], reverse=True)
            return len(matches), [row["id"] for row in matches[:1]]

        self.assertEqual(read({}, field, [field]), (2, ["c"]))
        self.assertEqual(read({"filterFields": [field]}, field), (2, ["a"]))
        for limits in ({"filterFields": []}, {"sortFields": [["body"]]},
                       {"sortFields": [field], "filterFields": [["id"]]}):
            with self.assertRaisesRegex(ValueError, "limit-exceeded"):
                read(limits, field, [field])
        with self.assertRaisesRegex(ValueError, "limit-exceeded"):
            read({"sortFields": [field]}, field, [field, ["body", "title"]])

    def test_stdlib_limits(self):
        files = build(ROOT)
        doc = yaml.safe_load(files["stdlib.yaml"])
        self.assertFalse(doc.get("beadTypes"))
        self.assertFalse({"Annotation", "Comment", "Label", "KvEntry", "DeleteOutcome"} &
                         doc["beadSchemas"].keys())
        ops = json.loads(files["operations.json"])
        defs = json.loads(files["set1.schema.json"])["$defs"]
        for verb in ("query", "search", "count", "graph"):
            with self.subTest(verb=verb):
                name = verb.title() + "Limits"
                self.assertEqual(doc["operations"][verb]["limits"], {"type": name})
                key = ops["stdlib/" + verb]["limits"].split("/")[-1]
                self.assertEqual(defs[key], {"$ref": "#/$defs/stdlib." + name})
                schema = defs["stdlib." + name]
                self.assertFalse(schema.get("required"))
                self.assertFalse(schema["additionalProperties"])
                fields = schema["properties"]
                if verb != "graph":
                    self.assertTrue(fields["conditions"]["uniqueItems"])
                if verb in ("query", "search"):
                    self.assertEqual(fields["maxLimit"]["minimum"], 1)
        self.assertEqual(defs["stdlib.GraphLimits"]["properties"]["maxGraphDepth"]["minimum"], 1)

    def test_sequences(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in sources(ROOT):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            core = root / "specs/src/packages/core/core.lumen.md"
            text = core.read_text()
            for path, marker in [(core, "readonly operation matches("), (core, "readonly operation follow("),
                                 (core.with_name("wire.lumen.md"), "operation importRecords(")]:
                example = next(block.split("```")[0] for block in path.read_text().split("```lumen\n")[1:]
                               if marker in block.split("```")[0])
                text += "\n```lumen!\n" + example + "```\n"
            core.write_text(text)
            files = build(root)
            ops = json.loads(files["operations.json"])
            self.assertIsNone(ops["stdlib/query"]["responseItemField"])
            self.assertEqual(ops["core/matches"]["responseItemField"], "hits")
            self.assertEqual(ops["core/importRecords"]["requestItemField"], "records")
            self.assertEqual(ops["core/importRecords"]["requestFormat"], ["json", "jsonl"])
            self.assertEqual(ops["core/follow"]["requestFormat"], ["jsonl"])
            self.assertEqual(ops["core/follow"]["responseFormat"], ["jsonl", "sse"])
            self.assertEqual(ops["core/matches"]["responseFormat"], ["json", "markdown", "jsonl", "sse"])
            self.assertEqual(ops["core/list"]["responseFormat"], ["json", "markdown", "jsonl", "sse"])
            self.assertNotIn("responseFormat", yaml.safe_load(files["core.yaml"])["operations"]["follow"])
            self.assertEqual(json.loads(files["set1.schema.json"])["$defs"]["core.follow.success"]["not"], {})
            self.assertIn("core.ExportRecord", ops["core/importRecords"]["requestItemClosure"])
            for before, after in [
                ("dryRun?: bool,", "more: seq<bool>,"),
                ("hits: seq<integer>", "hits: seq<integer>, other: seq<string>"),
                ("hits: seq<integer>", "hits: [seq<integer>]"),
                ("hits: seq<integer>", "hits: seq<integer>, events: stream<string>"),
                ("records: seq<", "records?: seq<"),
                ("operation importRecords", "---extern.bdp.requestFormat: [sse]\noperation importRecords"),
            ]:
                with self.subTest(after=after), self.assertRaisesRegex(ValueError, "sequence|Format"):
                    core.write_text(text.replace(before, after))
                    build(root)

    def test_record_example(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in sources(ROOT):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, root / name)
            model = root / "specs/src/packages/model/model.lumen.md"
            text = model.read_text()
            example = text.split("## Markdown Projection")[1].split("```lumen\n")[1].split("```")[0]
            model.write_text(text + "\n```lumen!\n" + example + "```\n")
            bead = yaml.safe_load(build(root)["model.yaml"])["beadSchemas"]["RankedHit"]
            self.assertEqual((bead["title"], bead["body"]), ("title", "description"))
            self.assertEqual(bead["show"], ["status", "priority"])
            self.assertEqual(bead["list"], ["title", "status"])

    def test_inherited_selectors(self):
        parent = {"properties": {"name": {"type": "string"}, "rank": {"type": "integer"}},
                  "title": "name", "list": ["rank"]}
        child = {"refines": "base.A", "properties": {}, "list": []}
        docs = {"base": {"beadTypes": {"A": parent}}, "local": {"beadTypes": {"B": child}}}
        selectors(docs)
        self.assertEqual(child["list"], [])
        self.assertNotIn("title", child)
        for change in [{"list": ["name", "name"]}, {"show": ["missing"]}, {"title": "rank"},
                       {"body": "name"}, {"show": None}, {"title": ["name"]}]:
            docs["local"]["beadTypes"]["B"] = child | change
            with self.subTest(change=change), self.assertRaises(ValueError):
                selectors(docs)


if __name__ == "__main__":
    unittest.main()
