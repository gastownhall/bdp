import json
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from rc7 import ROOT, build, selectors, sources


class AccessSchema(unittest.TestCase):
    def test_bead_type(self):
        from projection import Projection

        docs = {key: yaml.safe_load((ROOT / f"specs/generated/set1/{key}.yaml").read_text())
                for key in ("model", "core", "stdlib")}
        compiler = Projection(docs)
        for mode in ("read", "create", "replace", "merge"):
            with self.subTest(mode=mode):
                schema = compiler.access_schema("model.BeadType", mode)
                fields = schema["properties"]
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(schema.get("required", []),
                                 [] if mode == "merge" else ["memberName", "bodySchema"])
                if mode == "read":
                    self.assertEqual(fields["supertypes"],
                                     {"type": "array", "items": {"$ref": "#/$defs/model.TypeRef"}})
                    self.assertIn("model.TypeRef", schema["$defs"])
                else:
                    self.assertNotIn("supertypes", fields)
        # Access-specific definitions must not leak into the published bundle.
        expected = (ROOT / "specs/generated/set1/set1.schema.json").read_text()
        self.assertEqual(json.loads(expected), compiler.compile()[0])
        for name, mode in (("core.Resource", "create"), ("model.TypeRef", "merge"),
                           ("model.BeadType", "patch"), ("BeadType", "read")):
            with self.subTest(name=name, mode=mode), self.assertRaises(ValueError):
                compiler.access_schema(name, mode)

    def test_refinement_and_nested_merge(self):
        from projection import Projection

        fields = {"name": {"type": "string"}, "stamp": {"type": "string", "access": "readonly"}}
        child = {"refines": "Base", "additionalProperties": {"type": "any"},
                 "properties": {"next": {"type": "Child", "optional": True},
                                "derived": {"type": "string", "access": "computed"}}}
        docs = {"p": {"beadTypes": {"Base": {"properties": fields}, "Child": child}}}
        compiler = Projection(docs)
        read = compiler.access_schema("p.Child", "read")
        self.assertEqual(set(read["properties"]), {"name", "stamp", "derived", "next"})
        self.assertEqual(read["required"], ["name"])
        for mode in ("create", "replace", "merge"):
            with self.subTest(mode=mode):
                body = compiler.access_schema("p.Child", mode)
                for record in (body, body["$defs"]["p.Child"]):
                    self.assertEqual(set(record["properties"]), {"name", "next"})
                    self.assertEqual(record["propertyNames"], {"not": {"enum": ["stamp", "derived"]}})
                self.assertEqual(body.get("required", []), [] if mode == "merge" else ["name"])
                self.assertEqual(body["$defs"]["p.Child"]["required"], ["name"])
        child["properties"]["stamp"] = {"type": "string"}
        with self.assertRaisesRegex(ValueError, "unsupported refinement"):
            compiler.access_schema("p.Child", "create")

    def test_memory_registry(self):
        from memory import MemoryProjection

        files = build(ROOT, memory=True)
        docs = {key: yaml.safe_load(files[key + ".yaml"]) for key in ("model", "core", "memory")}
        compiler = MemoryProjection(docs)
        managed = {"current", "isSuperseded", "supersedes", "requiredBy", "subrequirements"}
        for mode in ("read", "create", "replace", "merge"):
            with self.subTest(mode=mode):
                schema = compiler.access_schema("memory.Policy", mode)
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(schema.get("required", []), [] if mode == "merge" else ["body"])
                self.assertEqual(managed.intersection(schema["properties"]),
                                 managed if mode == "read" else set())
                self.assertTrue(schema["properties"]["requirements"]["uniqueItems"])


class Model(unittest.TestCase):
    def test_native_reflection_examples(self):
        from memory import installed

        text = (ROOT / "specs/src/packages/model/model.lumen.md").read_text()
        section = text.split("#### [bead-schema-native]")[1].split("\n#### ")[0]
        record, extra = [json.loads(part.split("```")[0])
                         for part in section.split("```json\n")[1:]]
        fields = {"title": {"type": "string"}, "priority": {"type": "integer"}}
        schema = {"type": "object", "properties": dict(fields), "required": ["title"],
                  "additionalProperties": False}
        docs = {"model": {"authority": "urn:test:model"},
                "memory": {"authority": "urn:test:memory", "version": "0.1.0",
                           "imports": {}, "$metadata": {},
                           "beadTypes": {"Example": {"refines": "model.Bead", "properties": fields}}}}

        def reflect():
            _, descriptor = installed(docs, {"memory.Example": schema}, {})
            return descriptor["body"]["bodySchema"]

        self.assertEqual(reflect(), record)
        fields["translations"] = {"access": "readonly", "$metadata": {"description": "Localized titles."}}
        dictionary = {"type": "object", "additionalProperties": {"type": "string"}}
        schema["properties"]["translations"] = dictionary
        record["properties"].append(extra)
        result = reflect()
        self.assertEqual(json.loads(result["properties"][-1]["type"]["jsonSchema"]["text"]), dictionary)
        self.assertEqual(result, record)
        dictionary["additionalProperties"] = {"$ref": "#/$defs/external"}
        with self.assertRaisesRegex(ValueError, "reference resolution"):
            reflect()

    def test_explicit_universal_parameters(self):
        files = build(ROOT)
        for package, operation, order, name, flag, typ in (
            ("core", "show", "target select", "select", "select", "selector"),
            ("core", "list", "where sort limit select", "select", "select", "selector"),
            ("stdlib", "query", "where sort select limit", "select", "select", "core.selector"),
            ("core", "update", "target type authority body metadata ifRevision precondition upsert ifAbsent",
             "ifRevision", "if-revision", "model.Rev"),
            ("core", "delete", "target ifRevision precondition cascade dryRun",
             "ifRevision", "if-revision", "model.Rev"),
        ):
            with self.subTest(operation=operation):
                doc = yaml.safe_load(files[package + ".yaml"])
                params = doc["operations"][operation]["parameters"]
                self.assertEqual(list(params), order.split())
                field = params[name]
                self.assertEqual(field["$metadata"]["extern.cli"], {"flag": flag})
                self.assertEqual(field["type"], typ)
                self.assertIs(field["optional"], True)
                self.assertNotIn("default", field)

    def test_core_cli_operands_and_preview(self):
        operations = yaml.safe_load(build(ROOT)["core.yaml"])["operations"]
        for name in ("show", "update", "delete"):
            with self.subTest(operation=name):
                target = operations[name]["parameters"]["target"]
                self.assertEqual(target["type"], "ref" if name == "show" else "unpinned")
                self.assertFalse(target.get("optional", False))
                hint = target["$metadata"]["extern.cli"]
                self.assertEqual(hint, {"flag": "target", "positional": 0})
                self.assertIs(type(hint["positional"]), int)
        preview = operations["delete"]["parameters"]["dryRun"]
        self.assertIs(preview["optional"], True)
        self.assertNotIn("default", preview)
        self.assertIs(preview["$metadata"]["extern.cli"]["default"], True)

    def test_cli_cancellation(self):
        import re

        cli = (ROOT / "specs/src/bdp-cli.lumen.md").read_text()
        protocol = (ROOT / "specs/src/protocol.lumen.md").read_text()
        row = re.search(r"JSON Reply with canceled \| HTTP ([0-9]+)", protocol)
        self.assertEqual(row[1], "200")
        errors = " ".join(cli.split("## 10. Errors", 1)[1].split())
        self.assertIn(f"`canceled` (HTTP {row[1]} for a settled JSON Reply", errors)
        self.assertIn("`canceled` → `0`", errors)
        self.assertNotIn("202-settled", errors)

    def test_cli_literal_addresses(self):
        import re
        from urllib.parse import quote, unquote

        cli = (ROOT / "specs/src/bdp-cli.lumen.md").read_text()
        table = cli.split("| Operand | POST path or local refusal |", 1)[1].split("\n\n")[0]
        self.assertIn("| `actions/-` | Refuse locally, no POST |", table)
        examples = re.findall(r"^\| `([^`]+)` \| `([^`]+)` \|$", table, re.MULTILINE)
        names = {"actions/" + part for part in ("%", "%2D", "%2d", "%61", "a", "a-b", "--")}
        self.assertEqual({name for name, _ in examples}, names)
        self.assertEqual(len(examples), len(names))

        def invoke(operand, mount, post):
            segments = operand.split("/")
            if "-" in segments:
                raise ValueError("reserved action fence")
            address = "/".join(quote(part, safe="") for part in segments)
            return post(mount + address + "/-/call")

        for mount in ("/", "/blog/"):
            posts = []

            def post(path):
                posts.append(path)
                self.assertTrue(path.startswith(mount))
                target, fence, action = path[len(mount):].partition("/-/")
                self.assertEqual((fence, action), ("/-/", "call"))
                resolved = unquote(target)
                self.assertIn(resolved, names)
                return resolved

            for invalid in ("-", "-/call", "actions/-", "actions/-/run"):
                with self.assertRaisesRegex(ValueError, "reserved action fence"):
                    invoke(invalid, mount, post)
            self.assertEqual(posts, [])
            for name, documented in examples:
                with self.subTest(mount=mount, operand=name):
                    self.assertTrue(documented.startswith("/blog/"))
                    self.assertEqual(invoke(name, mount, post), name)
                    self.assertEqual(posts, [mount + documented.removeprefix("/blog/")])
                    posts.clear()

    def test_reference_input_examples(self):
        import csv
        import re

        cli = (ROOT / "specs/src/bdp-cli.lumen.md").read_text()
        section = cli.split("[cli-reference-input]", 1)[1].split("## 5.", 1)[0]
        binding = re.search(r"`east` bound to `([^`]+)`", section)[1]
        values = re.findall(r"`--related ([^`]+)`", section)
        flags = [value for record in csv.reader(values) for value in record]
        self.assertEqual(flags, ["//east/issues/42@r1", "local", "//east/issues/42@r1"])
        wire = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
        remote = {"scope": binding, "id": "issues/42", "rev": "r1"}
        self.assertEqual(wire, [remote, {"id": "local"}, remote])
        schemas = json.loads(build(ROOT)["set1.schema.json"])["$defs"]
        self.assertEqual(schemas["core.ref__any"]["$ref"], "#/$defs/model.ResourceRef")
        self.assertIn("`delete //east/issues/42@r1`", section)
        self.assertEqual(schemas["core.unpinned__any"]["properties"]["rev"], {"type": "null"})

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

    def test_graph_wire(self):
        files = build(ROOT)
        defs = json.loads(files["set1.schema.json"])["$defs"]
        node = defs["stdlib.GraphNode"]
        self.assertEqual(node["required"], ["resource", "depth"])
        self.assertEqual(node["properties"]["representation"],
                         {"$ref": "#/$defs/core.ProjectedResource"})
        for name in ("maxNodes", "maxEdges"):
            self.assertEqual(defs["stdlib.GraphLimits"]["properties"][name]["minimum"], 0)
        args = defs["stdlib.graph.arguments"]["properties"]
        self.assertIn({"const": "both"}, args["direction"]["anyOf"])
        self.assertEqual(args["select"]["$ref"], "#/$defs/core.selector")
        self.assertEqual(set(defs["stdlib.Subgraph"]["properties"]), {"nodes", "edges"})

    def test_graph_visible_neighborhood(self):
        # graph-visible-neighborhood, graph-selection, graph-result-bounds.
        # One-hop reference case with two roots, a self-link and parallel occurrences.
        visible = {"a", "b", "c", "isolated"}
        occurrences = [("a", "/0", "b"), ("a", "/1", "b"), ("c", "/0", "a"),
                       ("a", "/2", "a"), ("hidden", "/0", "a"), ("a", "/3", "hidden")]

        def both(roots, limits, select=None, rootSelect=None, neighborSelect=None):
            if limits.get("selector") is False and any(
                    s is not None for s in (select, rootSelect, neighborSelect)):
                raise ValueError("invalid-parameter")
            depths = dict.fromkeys(roots, 0)
            edges = {}
            for root in roots:
                for src, pointer, dst in occurrences:
                    if root in (src, dst) and {src, dst} <= visible:
                        edges[src, pointer] = dst
                        depths.setdefault(dst if root == src else src, 1)
            for name, items in (("maxNodes", depths), ("maxEdges", edges)):
                if name in limits and len(items) > limits[name]:
                    raise ValueError("limit-exceeded")
            nodes = {}
            for key, depth in depths.items():
                nodes[key] = {"depth": depth, "resource": {"id": key}}
                override = rootSelect if depth == 0 else neighborSelect
                effective = select if override is None else override
                if effective is not None:
                    body = {"title": key.upper(), "detail": "omitted"}
                    nodes[key]["representation"] = {
                        "id": {"id": key}, "type": "item", "body": {k: body[k] for k in effective}}
            return nodes, edges

        roots = ["a", "a", "b"]
        nodes, edges = both(roots, {"maxNodes": 3, "maxEdges": 4}, ["title"])
        self.assertEqual({k: n["depth"] for k, n in nodes.items()}, {"a": 0, "b": 0, "c": 1})
        self.assertEqual(edges, {("a", "/0"): "b", ("a", "/1"): "b",
                                 ("c", "/0"): "a", ("a", "/2"): "a"})
        for key, node in nodes.items():
            self.assertEqual(node["representation"]["body"], {"title": key.upper()})
        mixed, same = both(roots, {"maxNodes": 3, "maxEdges": 4}, ["title"],
                           rootSelect=["detail"], neighborSelect=[])
        self.assertEqual(same, edges)
        self.assertEqual(mixed["b"]["representation"]["body"], {"detail": "omitted"})
        self.assertEqual(mixed["c"]["representation"]["body"], {})
        self.assertNotIn("hidden", mixed)
        partial, _ = both(roots, {}, neighborSelect=["title"])
        self.assertNotIn("representation", partial["b"])
        self.assertEqual(partial["c"], nodes["c"])
        fallback, _ = both(roots, {}, ["title"], rootSelect=["detail"])
        self.assertEqual(fallback["c"], nodes["c"])
        for override in ({"rootSelect": ["title"]}, {"neighborSelect": ["detail"]}):
            with self.assertRaisesRegex(ValueError, "invalid-parameter"):
                both(roots, {"selector": False}, **override)
            for ceiling in ({"maxNodes": 2}, {"maxEdges": 3}):
                with self.assertRaisesRegex(ValueError, "limit-exceeded"):
                    both(roots, ceiling, **override)
        plain, empty = both(["isolated"], {"maxEdges": 0})
        self.assertEqual(plain, {"isolated": {"depth": 0, "resource": {"id": "isolated"}}})
        self.assertFalse(empty)
        for limits in ({"maxNodes": 2}, {"maxEdges": 3}, {"maxNodes": 0}):
            with self.assertRaisesRegex(ValueError, "limit-exceeded"):
                both(roots, limits)
        with self.assertRaisesRegex(ValueError, "invalid-parameter"):
            both(roots, {"selector": False}, ["title"])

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
            self.assertIsNone(ops["core/matches"]["responseItemField"])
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
                ("-> seq<integer>", "-> {hits: seq<integer>}"),
                ("-> seq<integer>", "-> {snapshot: string, hits: seq<integer>}"),
                ("-> seq<integer>", "-> {hits: seq<integer>, other: seq<string>}"),
                ("-> seq<integer>", "-> [seq<integer>]"),
                ("-> seq<integer>", "-> {hits: seq<integer>, events: stream<string>}"),
                ("records: seq<", "records?: seq<"),
                ("operation importRecords", "---extern.bdp.requestFormat: [sse]\noperation importRecords"),
            ]:
                with self.subTest(after=after), self.assertRaisesRegex(ValueError, "sequence|Format"):
                    core.write_text(text.replace(before, after))
                    build(root)

    def test_markdown_body_property(self):
        """Reconstruct the published examples without consulting the type schema."""
        import re

        def read(document):
            self.assertTrue(document.startswith("---\n"))
            front, body = document[4:].split("\n---\n", 1)
            value = yaml.safe_load(front)
            if not isinstance(value, dict) or "bdp.body-property" not in value:
                return value
            pointer = value.pop("bdp.body-property")
            if not isinstance(pointer, str) or not pointer.startswith("/") or re.search(r"~(?![01])", pointer):
                raise ValueError("invalid pointer")
            path = [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]
            parent = value
            for part in path[:-1]:
                parent = parent.get(part) if isinstance(parent, dict) else None
            if not isinstance(parent, dict) or path[-1] in parent:
                raise ValueError("invalid target")
            parent[path[-1]] = body
            return value

        model = (ROOT / "specs/src/packages/model/model.lumen.md").read_text()
        examples = model.split("## Markdown Projection")[1].split("```markdown\n")
        hit, task = [read(example.split("\n```")[0]) for example in examples[1:3]]
        self.assertEqual(hit["description"], "Keep the original.")
        self.assertEqual(hit["score"], 0.9)
        self.assertEqual(task["id"], {"id": "issues/42", "rev": "r7"})
        self.assertEqual(task["body"]["author"], {"id": "people/7"})
        self.assertIs(task["body"]["blocked"], False)
        self.assertEqual(task["body"]["description"], "The login dialog fails when using a **passkey**.")
        header = "---\nbdp.body-property: /body/a~1b~0c\nbody: {}\n---\n"
        for raw in ("", "  x", "x\n", "\r\n---\n\n", "# Title\n\nRésumé\n\n"):
            self.assertEqual(read(header + raw), {"body": {"a/b~c": raw}})
        for pointer in ("bad", "/ghost/body", "/body", "/body/~2"):
            with self.assertRaises(ValueError):
                read(header.replace("/body/a~1b~0c", pointer))
        self.assertEqual(read("---\ndescription: null\n---\n# Summary"), {"description": None})
        self.assertEqual(read("---\nitems: []\n---\nEnd of results."), {"items": []})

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
