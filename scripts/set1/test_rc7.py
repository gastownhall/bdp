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
        self.assertEqual(len(ops), 12)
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

    def test_group_count_binding(self):
        files = build(ROOT)
        operations = json.loads(files["operations.json"])
        stdlib = yaml.safe_load(files["stdlib.yaml"])["operations"]
        grouped = operations["stdlib/groupCount"]
        scalar = operations["stdlib/count"]
        self.assertEqual(grouped["transport"], "Call")
        self.assertEqual(grouped["memberPointer"], "/body/members/groupCount")
        self.assertEqual(grouped["memberName"], "groupCount")
        self.assertEqual(grouped["declaration"], "stdlib.yaml#/operations/groupCount")
        self.assertTrue(stdlib["groupCount"]["safe"])
        self.assertTrue(stdlib["groupCount"]["idempotent"])
        self.assertEqual(stdlib["groupCount"]["limits"], {"type": "CountLimits"})
        self.assertNotEqual(grouped["limits"], scalar["limits"])
        self.assertEqual(stdlib["count"]["success"], {"type": "model.integer"})
        self.assertEqual(set(stdlib["count"]["parameters"]), {"where"})
        self.assertEqual(stdlib["groupCount"]["success"],
                         {"type": "array", "items": {"type": "CountGroup"}})
        installed = {"count": "reads/total"}
        self.assertNotIn(grouped["memberName"], installed)
        installed["groupCount"] = "reports/tally"
        self.assertEqual(installed[grouped["memberName"]], "reports/tally")
        self.assertEqual(installed[scalar["memberName"]], "reads/total")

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
