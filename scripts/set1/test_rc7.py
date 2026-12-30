import json
import shutil
import tempfile
import unittest
from collections.abc import MutableMapping
from pathlib import Path

import yaml

from rc7 import ROOT, build, selectors, sources


class ProviderExamples(unittest.TestCase):
    def test_tuple_distribution(self):
        from jsonschema import Draft202012Validator
        from projection import Projection
        from memory import installed

        text = (ROOT / "specs/src/packages/model/distribution.lumen.md").read_text()
        snippet = text.split("A fixed tuple such as", 1)[1].split("```yaml", 1)[1].split("```", 1)[0]
        node = yaml.safe_load(snippet)
        types = {"integer": {"type": "number", "multipleOf": 1}, "Triple": node}
        defs = Projection({"model": {"beadSchemas": types}}).compile()[0]["$defs"]
        triple = defs["model.Triple"]
        self.assertEqual(triple["prefixItems"], [{"$ref": "#/$defs/model.integer"},
                                                {"type": "boolean"}, {"type": "string"}])
        accepts = Draft202012Validator({"$defs": defs, **triple}).is_valid
        self.assertTrue(accepts([7, True, "x"]))
        for invalid in ([True, 7, "x"], [7.5, True, "x"], [7, True], [7, True, "x", None]):
            self.assertFalse(accepts(invalid))
        for invalid in (dict(node, elements=[]), dict(node, minItems=1)):
            with self.assertRaisesRegex(ValueError, "tuple"):
                Projection({"model": {"beadSchemas": {"Triple": invalid}}}).compile()

        docs = {"model": {"authority": "urn:model", "beadSchemas": {
                    "BeadSchema": {"arms": {"never": {}, "tuple": {}}}}},
                "memory": {"authority": "urn:memory", "version": "1", "imports": {}, "$metadata": {},
                           "beadTypes": {"Probe": {"refines": "model.Bead", "properties": {"x": node}}}}}
        defs["memory.Probe"] = {"type": "object", "properties": {"x": triple},
                                "additionalProperties": False}
        body = installed(docs, defs, {})[1]["body"]["bodySchema"]
        value = body["properties"][0]["type"]
        self.assertEqual(value["kind"], "tuple")
        self.assertEqual([e["of"] for e in value["elements"]], ["integer", "bool", "string"])
        triple["minItems"] = 2
        with self.assertRaisesRegex(ValueError, "unsupported tuple"):
            installed(docs, defs, {})

    def test_typed_rest_refinement(self):
        from jsonschema import Draft202012Validator
        from projection import Projection

        strings = {"type": "string"}
        records = {
            "Base": {"properties": {}, "additionalProperties": strings},
            "Child": {"refines": "Base", "properties": {"label": strings},
                      "additionalProperties": strings},
            "Closed": {"refines": "Child", "properties": {}},
        }

        def compile_records():
            return Projection({"model": {"beadSchemas": records}}).compile()[0]["$defs"]

        defs = compile_records()
        for name in ("Base", "Child", "Closed"):
            accepts = Draft202012Validator(defs["model." + name]).is_valid
            self.assertTrue(accepts({"label": "title"}))
            self.assertEqual(accepts({"label": "title", "x": "value"}), name != "Closed")
            self.assertFalse(accepts({"label": "title", "x": 2}))
        for kind in ("any", "number"):
            records["Child"]["additionalProperties"] = {"type": kind}
            with self.assertRaisesRegex(ValueError, "typed rest"):
                compile_records()

    def test_member_binding_example(self):
        from member_paths import declarations, pointer, relative, resolve

        text = (ROOT / "specs/src/packages/model/distribution.lumen.md").read_text()
        example = text.split("contain the following binding fragment.", 1)[1]
        body = json.loads(example.split("```json", 1)[1].split("```", 1)[0])
        module = {"operations": {"member": {}}}
        (declaration,) = declarations({"modules": {"module": module}})
        name = relative(declaration[0])
        self.assertEqual(name, "module/member")
        self.assertEqual(pointer("members", name), "/members/module~1member")
        self.assertIn(f"`{pointer('members', name)}`", example)
        self.assertEqual(resolve(body["members"], name), "actions/42")
        with self.assertRaises(KeyError):
            resolve(body["members"], "module.member")
        module["beadTypes"] = {"member": {}}
        with self.assertRaisesRegex(ValueError, "duplicate member module/member"):
            list(declarations({"modules": {"module": module}}))

    def test_publication_schedule(self):
        from datetime import datetime, timezone

        core = (ROOT / "specs/src/packages/core/core.lumen.md").read_text()
        table = core.split("| Post | published | publishedUtc |\n")[1].split("\n\n")[0]
        posts = {}
        for row in table.splitlines()[1:]:
            name, written, key = row.strip("| ").split(" | ")
            utc = datetime.fromisoformat(written).astimezone(timezone.utc)
            self.assertEqual(key, utc.isoformat(timespec="milliseconds").replace("+00:00", "Z"))
            self.assertNotEqual(written, key)
            posts[name] = (written, key)
        cutoff = core.split("With a cutoff of `")[1].split("`")[0]
        for field, expected in [(0, ["A", "B"]), (1, ["B", "A"])]:
            result = sorted(posts, key=lambda name: posts[name][field])
            self.assertEqual(result, expected)
            self.assertEqual([name for name in result if posts[name][field] <= cutoff], expected[:1])

    def test_export_scope_and_continuation(self):
        protocol = (ROOT / "specs/src/protocol.lumen.md").read_text()
        table = protocol.split("| Readable current states | Readable retained history | Request | Result |\n")[1]
        cases = table.split("\n\n")[0].splitlines()[1:]
        self.assertEqual(len(cases), 5)
        scope = {"published", "draft"}
        views = {"both": scope, "published": {"published"}, "none": set()}

        def deliver(mode, current, history, records):
            required = {"current": scope}
            if mode == "history":
                required["history"] = scope
            available = {"current": views[current], "history": views[history]}
            if any(ids - available[kind] for kind, ids in required.items()):
                return "refuse", []
            return "complete", records

        for case in cases:
            current, history, mode, expected = case.strip("| ").split(" | ")
            for records in (["export-begin", "published"], ["draft", "export-end"]):
                result, data = deliver(mode, current, history, records)
                self.assertEqual(result, expected)
                self.assertEqual(data, records if expected == "complete" else [])
        # A previously readable opening segment grants no rights on retry or resume.
        start = ["export-begin", "published"]
        self.assertEqual(deliver("current", "both", "none", start)[1], start)
        for segment in (start, ["draft", "export-end"]):
            self.assertEqual(deliver("current", "published", "none", segment), ("refuse", []))

    def test_declared_type_examples(self):
        text = (ROOT / "specs/src/packages/model/model.lumen.md").read_text()
        table = text.split("| Authority | Name | exact | is-a |\n")[1].split("\n\n")[0]
        rows = [line.strip("| ").split(" | ") for line in table.splitlines()[1:]]
        self.assertEqual(len(rows), 5)
        child = ("A", "Bug")
        parent = ("A", "Ticket")
        other = ("B", "Bug")
        package = [child, parent, ("A", "TicketNote")]
        installed = package + package + [other]
        ancestors = {child: [parent]}

        def compare(subject, operand, allowed):
            # Reference oracle for this complete fixture. Authorization follows
            # resolution, even when an inaccessible namesake is the only hit.
            authority, name = operand
            if authority is not None:
                matches = {(a, path) for a, path in installed
                           if (authority == "omitted" and
                               (path == name or path.endswith("/" + name)))
                           or (a == authority and path == name)}
                if len(matches) != 1 or not matches <= allowed:
                    return "reject", "reject"
                operand, = matches
            exact = subject == operand
            if subject[0] is None and authority is None:
                isa = exact or subject[1].startswith(name + "/")
            else:
                isa = exact or operand in ancestors.get(subject, [])
            return str(exact).lower(), str(isa).lower()

        visible = set(package)
        all_types = set(installed)
        for allowed in (visible, all_types):
            for authority, name, exact, isa in rows:
                with self.subTest(allowed=allowed, authority=authority, name=name):
                    operand = (None if authority == "null" else authority, name)
                    self.assertEqual(compare(child, operand, allowed), (exact, isa))

        self.assertEqual(compare(child, other, visible), ("reject", "reject"))
        self.assertEqual(compare(child, other, all_types), ("false", "false"))
        self.assertEqual(compare(other, parent, all_types), ("false", "false"))
        self.assertEqual(compare((None, "Bug"), child, all_types), ("false", "false"))
        for name, exact, isa in [
            ("game/character", "true", "true"),
            ("game/character/wizard", "false", "true"),
            ("game/characteristic", "false", "false"),
            ("game/Character", "false", "false"),
            ("game/Character/wizard", "false", "false"),
        ]:
            with self.subTest(name=name):
                self.assertEqual(compare((None, name), (None, "game/character"), all_types),
                                 (exact, isa))

    def test_lookup_precedes_reads_and_writes(self):
        # Inputs are declared types for this fixed fixture. Genuine misses
        # and explicit null in authoring are exercised separately below.
        a, b = "urn:example:a", "urn:example:b"
        bug = (a, "Bug")
        other = (b, "Bug")
        index = {"actions/42": bug, "archive/old": bug, "private/13": other}
        effects, scans, saved = [], [], {}
        rows = {"first": bug}

        # Observe reads and writes at the mapping boundary. Take assertions
        # from the backing rows so they never add observations of their own.
        class Rows(MutableMapping):
            def items(self):
                scans.append("filter")
                return rows.items()

            def __iter__(self):
                scans.append("iteration")
                return iter(rows)

            def __len__(self):
                scans.append("length")
                return len(rows)

            def __getitem__(self, key):
                scans.append("guard")
                return rows[key]

            def __setitem__(self, key, value):
                effects.append((key, value))
                rows[key] = value

            def __delitem__(self, key):
                effects.append((key, None))
                del rows[key]

        state = Rows()

        def request(action, operand, visible, key=None):
            snapshot = dict(index)
            if key in saved:
                identity = saved[key]
            else:
                name = operand["type"]
                if "authority" in operand:
                    hits = {(operand["authority"], name)} & set(snapshot.values())
                elif name in snapshot:
                    hits = {snapshot[name]}
                else:
                    hits = {pair for pair in snapshot.values() if pair[1] == name
                            or pair[1].endswith("/" + name)}
                if len(hits) != 1:
                    raise ValueError("unresolved type")
                identity, = hits
            if identity not in visible:
                raise ValueError("unavailable type")
            if action == "create":
                # Fixed, identical logical arguments on retries.
                if key not in saved:
                    state[key] = identity
                    saved[key] = identity
                return saved[key]
            if action == "filter":
                return [rid for rid, value in state.items() if value == identity]
            return state["first"] == identity  # guard

        def observe():
            return dict(rows), list(scans), list(effects), dict(saved)

        shorthand = {"type": "Bug"}
        explicit = {"type": "Bug", "authority": a}
        visible, admin = {bug}, {bug, other}
        initial = ({"first": bug}, [], [], {})
        for role in (visible, admin):
            for action in ("filter", "guard", "create"):
                with self.assertRaisesRegex(ValueError, "^unresolved type$"):
                    request(action, shorthand, role, "ambiguous")
                self.assertEqual(observe(), initial)
        for action in ("filter", "guard", "create"):
            with self.assertRaisesRegex(ValueError, "^unavailable type$"):
                request(action, {"type": "Bug", "authority": b}, visible, "hidden")
            self.assertEqual(observe(), initial)
        self.assertEqual(request("filter", explicit, visible), ["first"])
        self.assertIs(request("guard", explicit, visible), True)
        self.assertIs(request("guard", {"type": "Bug", "authority": b}, admin), False)
        self.assertEqual(request("create", explicit, visible, "second"), bug)
        self.assertEqual(request("filter", {"type": "archive/old"}, visible), ["first", "second"])
        self.assertEqual(observe(), ({"first": bug, "second": bug},
                                     ["filter", "guard", "guard", "filter"],
                                     [("second", bug)], {"second": bug}))

        del index["private/13"]
        self.assertEqual(request("create", shorthand, visible, "third"), bug)
        before = observe()
        self.assertEqual(before, ({"first": bug, "second": bug, "third": bug},
                                  ["filter", "guard", "guard", "filter"],
                                  [("second", bug), ("third", bug)],
                                  {"second": bug, "third": bug}))
        index["private/13"] = other
        self.assertEqual(request("create", shorthand, admin, "third"), bug)
        with self.assertRaisesRegex(ValueError, "^unavailable type$"):
            request("create", shorthand, {other}, "third")
        with self.assertRaisesRegex(ValueError, "^unresolved type$"):
            request("filter", shorthand, admin)
        self.assertEqual(observe(), before)
        self.assertEqual(request("filter", {"type": "Bug", "authority": b}, admin), [])
        self.assertEqual(request("filter", explicit, admin), ["first", "second", "third"])

    def test_ad_hoc_authoring_before_install(self):
        # This fixture admits ad hoc writes. Existing values are never
        # re-resolved by a later change to the installed bindings.
        mounts = {}
        document = yaml.safe_load("type: game/character\nname: Merlin\n")

        def bind(data):
            name = data["type"]
            if "authority" in data:
                uri = data["authority"]
                if uri is None:
                    return None, name
                if (uri, name) not in mounts.values():
                    raise ValueError("unresolved authority or member")
                return uri, name
            if name in mounts:
                return mounts[name]
            if any(key.split("/")[0] == name.split("/")[0] for key in mounts):
                raise ValueError("unknown bound member")
            return None, name

        stored = bind(document)
        mounts["game/character"] = ("urn:example:game", "character")
        self.assertEqual(bind(document), ("urn:example:game", "character"))
        self.assertEqual(stored, (None, "game/character"))
        self.assertEqual(bind(document | {"authority": None}), stored)
        self.assertEqual(bind({"type": "character", "authority": "urn:example:game"}),
                         mounts["game/character"])
        with self.assertRaises(ValueError):
            bind({"type": "game/charcter"})
        with self.assertRaises(ValueError):
            bind(document | {"authority": "urn:example:game"})

    def test_edit_through_recognized_ancestor(self):
        bundle = ROOT / "specs/generated/combined"
        members = json.loads((bundle / "issue.members.json").read_text())
        records = {row["body"]["memberName"]: row["body"] for row in members
                   if row["type"] == "BeadType"}
        issue, gate = records["Issue"], records["Gate"]
        graph = "model.GraphType" in json.loads((bundle / "set1.schema.json").read_text())["$defs"]
        parent = {"authority": issue["packageAuthority"], ("memberName" if graph else "type"): "Issue"}
        if graph:
            for child in ("Bug", "Gate"):
                self.assertEqual(records[child]["refines"], {"kind": "type-ref", "id": parent})
                self.assertEqual(records[child]["supertypes"][0], parent)
        self.assertIn(parent, gate["supertypes"])
        fields = {p["name"]: p for p in issue["bodySchema"]["properties"]}
        effective = {p["name"]: p for p in gate["bodySchema"]["properties"]}
        self.assertEqual((len(fields), len(effective)), (39, 45))
        for name, field in fields.items():
            self.assertEqual(effective[name], field)
        self.assertNotIn("awaitId", fields)
        self.assertIn("awaitId", effective)
        original = {"type": "Gate", "authority": gate["packageAuthority"], "body": {
            "title": "before", "priority": 0, "status": "open", "dependencies": [], "awaitId": "job-7"}}

        def edit(changes):
            for key in changes:
                if key not in fields or fields[key].get("access") in ("readonly", "computed"):
                    raise ValueError("not writable through Issue")
            return original | {"body": original["body"] | changes}

        # Snapshot before the helper can modify nested values. JSON distinguishes
        # false from zero and preserves the presence of every child field.
        def snapshot(record):
            return json.dumps(record, sort_keys=True, allow_nan=False)

        before = snapshot(original)
        expected = json.loads(before)
        expected["body"]["title"] = "after"
        changed = edit({"title": "after"})
        self.assertEqual(snapshot(changed), snapshot(expected))
        self.assertEqual(snapshot(original), before)
        self.assertEqual(effective["ready"]["access"], "computed")
        self.assertEqual(effective["dependencies"]["access"], "readonly")
        for key, attempted in [("ready", True), ("dependencies", []), ("awaitId", "job-8")]:
            with self.subTest(field=key):
                with self.assertRaisesRegex(ValueError, "not writable through Issue"):
                    edit({"title": "partial", key: attempted})
                self.assertEqual(snapshot(original), before)
                self.assertEqual(snapshot(changed), snapshot(expected))

    def test_shared_type_filter_contract(self):
        defs = json.loads((ROOT / "specs/generated/set1/set1.schema.json").read_text())["$defs"]
        for verb, field in [("list", "where"), ("update", "precondition"), ("delete", "precondition")]:
            slot = defs[f"core.{verb}.arguments"]["properties"][field]
            self.assertEqual(slot["$ref"], "#/$defs/core.Filter")
        self.assertEqual(defs["core.Filter"]["items"]["$ref"], "#/$defs/core.listCondition")
        arm, = [a for a in defs["core.listCondition"]["oneOf"]
                if a["properties"]["kind"]["const"] == "is-type"]
        self.assertEqual(arm["properties"]["type"]["$ref"], "#/$defs/model.TypeTest")
        self.assertIn("type", arm["required"])
        self.assertNotIn("match", arm["required"])
        mode = arm["properties"]["match"]
        self.assertEqual(mode["default"], "is-a")
        self.assertEqual({item["const"] for item in mode["anyOf"]}, {"exact", "is-a"})


class AccessSchema(unittest.TestCase):
    def test_bead_type(self):
        from projection import Projection

        docs = {key: yaml.safe_load((ROOT / f"specs/generated/set1/{key}.yaml").read_text())
                for key in ("model", "core", "stdlib")}
        compiler = Projection(docs)
        identity = "model.MemberId" if "MemberId" in docs["model"]["beadSchemas"] else "model.TypeRef"
        for mode in ("read", "create", "replace", "merge"):
            with self.subTest(mode=mode):
                schema = compiler.access_schema("model.BeadType", mode)
                fields = schema["properties"]
                self.assertFalse(schema["additionalProperties"])
                self.assertEqual(schema.get("required", []),
                                 [] if mode == "merge" else ["memberName", "bodySchema"])
                if mode == "read":
                    self.assertEqual(fields["supertypes"],
                                     {"type": "array", "items": {"$ref": f"#/$defs/{identity}"}})
                    self.assertIn(identity, schema["$defs"])
                else:
                    self.assertNotIn("supertypes", fields)
        # Access-specific definitions must not leak into the published bundle.
        expected = (ROOT / "specs/generated/set1/set1.schema.json").read_text()
        self.assertEqual(json.loads(expected), compiler.compile()[0])
        for name, mode in (("core.Resource", "create"), (identity, "merge"),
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

        docs["model"]["beadSchemas"] = {"BeadSchema": {"arms": {"never": {}, "tuple": {}}}}
        self.assertEqual(reflect(), record)
        fields["translations"] = {"access": "readonly", "$metadata": {"description": "Localized titles."}}
        dictionary = {"type": "object", "additionalProperties": {"type": "string"}}
        schema["properties"]["translations"] = dictionary
        record["properties"].append(extra)
        self.assertEqual(reflect(), record)

        # The historical profile retains its embedded dictionary and closed flag.
        del docs["model"]["beadSchemas"]
        result = reflect()
        legacy = result["properties"][-1]["type"]
        self.assertEqual(legacy["kind"], "json-type")
        record["properties"][-1]["type"] = legacy
        self.assertEqual(result, dict(record, open=False))
        self.assertEqual(json.loads(result["properties"][-1]["type"]["jsonSchema"]["text"]), dictionary)
        dictionary["additionalProperties"] = {"$ref": "#/$defs/external"}
        with self.assertRaisesRegex(ValueError, "reference resolution"):
            reflect()

    def test_projected_parameter_bindings(self):
        files = build(ROOT)
        for package, operation, order, name, flag, typ in (
            ("core", "show", "target select", "select", None, "selector"),
            ("core", "list", "where sort limit select includeSystem", "select", None, "selector"),
            ("stdlib", "query", "where sort select limit", "select", None, "core.selector"),
            ("core", "update", "target type authority body metadata ifRevision precondition upsert ifAbsent",
             "ifRevision", "if-revision", "model.Rev"),
            ("core", "delete", "target ifRevision precondition cascade ifAffected dryRun",
             "ifRevision", "if-revision", "model.Rev"),
        ):
            with self.subTest(operation=operation):
                doc = yaml.safe_load(files[package + ".yaml"])
                params = doc["operations"][operation]["parameters"]
                self.assertEqual(list(params), order.split())
                field = params[name]
                if flag is None:
                    self.assertNotIn("extern.cli", field.get("$metadata", {}))
                else:
                    self.assertEqual(field["$metadata"]["extern.cli"], {"flag": flag})
                self.assertEqual(field["type"], typ)
                self.assertIs(field["optional"], True)
                self.assertNotIn("default", field)

        system = yaml.safe_load(files["core.yaml"])["operations"]["list"]["parameters"]["includeSystem"]
        self.assertEqual(system["type"], "bool")
        self.assertIs(system["optional"], True)
        self.assertIs(system["default"], False)
        self.assertEqual(system["$metadata"]["extern.cli"], {"flag": "include-system"})

    def test_core_published_help(self):
        from copy import deepcopy

        ops = yaml.safe_load(build(ROOT)["core.yaml"])["operations"]
        self.assertEqual(set(ops), set("show list types operations revisions changes invoke "
                                       "export import create update delete".split()))
        source = (ROOT / "specs/src/packages/core/core.lumen.md").read_text()

        def check(name, op):
            short = op.get("about", "")
            long = op.get("$metadata", {}).get("extern.cli", {}).get("longHelp", "")
            command = "call" if name == "invoke" else name
            if not (short.strip() and len(short.splitlines()) == 1 and len(short) < len(long)
                    and f"bdp {command}" in long):
                raise ValueError("missing or incomplete command help")
            for param in op["parameters"].values():
                if not param.get("$metadata", {}).get("description", "").strip():
                    raise ValueError("missing parameter help")
            return short, long

        for name, op in ops.items():
            short, long = check(name, op)
            self.assertIn(f"---: {short}\n---extern.cli.longHelp: {long}\n---bdp.path: core/{name}\n", source)
            for key in ("about", "$metadata"):
                bad = deepcopy(op)
                del bad[key]
                with self.assertRaises(ValueError):
                    check(name, bad)
            for param in op["parameters"]:
                bad = deepcopy(op)
                del bad["parameters"][param]["$metadata"]["description"]
                with self.assertRaises(ValueError):
                    check(name, bad)

        data = ops["export"]["parameters"]["dataOnly"]
        self.assertTrue(data["optional"])
        self.assertEqual(data["$metadata"]["extern.cli"], {"flag": "data-only"})
        self.assertIn("--data-only", check("export", ops["export"])[1])
        self.assertIn("data-only", check("import", ops["import"])[1])
        short, long = check("delete", ops["delete"])
        self.assertIn("Preview", short)
        for term in ("--output-format json", "outcome.value.affectedToken",
                     '--dry-run=false --if-affected "$token"', "--if-revision", "--cascade",
                     "membership changes", "no token is issued", "Direct Call"):
            self.assertIn(term, long)

        # Normalize only presentation whitespace outside the authored sections.
        # The fixture offers the same binding at the root and under core.
        def page(name, listing, sections, path, protected=True):
            short, detail = check(name, ops[name])
            if name == "delete" and not protected:
                detail = ("Nothing changes by default. No token is issued. Membership can change. "
                          "Only --dry-run=false requests deletion here.")
            detail = detail.replace("bdp " + ("call" if name == "invoke" else name), path)
            if listing != short or sections[:3] != [short, detail, "Usage: " + path]:
                raise ValueError("help text or order")
            params = ops[name]["parameters"]
            expected = {k: v["$metadata"]["description"] for k, v in params.items()
                        if protected or k != "ifAffected"}
            if sections[3:] != [expected]:
                raise ValueError("parameter coverage")

        # Exercise the published bytes independently of the fresh source build.
        for profile in ("set1", "combined"):
            package = ROOT / "specs/generated" / profile / "core.yaml"
            compiled = yaml.safe_load(package.read_bytes())["operations"]
            self.assertEqual(set(compiled), set(ops))
            self.assertEqual(compiled["show"]["parameters"]["target"]["$metadata"]["description"],
                             "Give the ID of the bead to read.")
            for name, op in compiled.items():
                short, detail = check(name, op)
                self.assertNotEqual(short, detail)
                self.assertEqual((short, detail), check(name, ops[name]))
                command = "call" if name == "invoke" else name
                for prefix in ("bdp ", "bdp core "):
                    path = prefix + command
                    descriptions = {k: v["$metadata"]["description"] for k, v in op["parameters"].items()}
                    sections = [short, detail.replace("bdp " + command, path), "Usage: " + path, descriptions]
                    page(name, short, sections, path)
                    with self.assertRaises(ValueError):
                        page(name, detail, sections, path)
                    for i in range(len(sections)):
                        with self.assertRaises(ValueError):
                            page(name, short, sections[:i] + sections[i+1:], path)
                    if name == "delete":
                        with self.assertRaises(ValueError):
                            page(name, short, sections, path, False)
                        del descriptions["ifAffected"]
                        sections[1] = ("Nothing changes by default. No token is issued. Membership can change. "
                                       "Only --dry-run=false requests deletion here.")
                        page(name, short, sections, path, False)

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
        guard = operations["delete"]["parameters"]["ifAffected"]
        self.assertIs(guard["optional"], True)
        self.assertEqual(guard["type"], "string")
        self.assertNotIn("default", guard)
        preview = operations["delete"]["parameters"]["dryRun"]
        self.assertIs(preview["optional"], True)
        self.assertNotIn("default", preview)
        self.assertIs(preview["$metadata"]["extern.cli"]["default"], True)

    def test_cli_cancellation(self):
        import re

        cli = (ROOT / "specs/src/bdp-cli.lumen.md").read_text()
        protocol = (ROOT / "specs/src/protocol.lumen.md").read_text()
        row = re.search(r"JSON Outcome with canceled \| HTTP ([0-9]+)", protocol)
        self.assertEqual(row[1], "200")
        errors = " ".join(cli.split("## 8. Errors", 1)[1].split())
        self.assertIn(f"`canceled` (HTTP {row[1]} for a settled JSON Outcome", errors)
        self.assertIn("`canceled` → `0`", errors)
        self.assertNotIn("202-settled", errors)

    def test_cli_literal_addresses(self):
        import re
        from urllib.parse import quote, unquote

        cli = (ROOT / "specs/src/bdp-cli.lumen.md").read_text()
        table = cli.split("| Operand | POST path or local refusal |", 1)[1].split("\n\n")[0]
        self.assertIn("| `actions/-` | Refuse locally, no POST |", table)
        examples = re.findall(r"^\| `([^`]+)` \| `([^`]+)` \|$", table, re.MULTILINE)
        self.assertIn("| `actions/a@b` | Refuse locally, no POST |", table)
        names = {"actions/" + part for part in ("%", "a%40b", "%2D", "%2d", "%61", "a", "a-b", "--")}
        self.assertEqual({name for name, _ in examples}, names)
        self.assertEqual(len(examples), len(names))

        def invoke(operand, mount, post):
            segments = operand.split("/")
            if any(part in ("", ".", "..", "-") or "@" in part for part in segments):
                raise ValueError("invalid resource ID")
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

            for invalid in ("-", "-/call", "actions/-", "actions/-/run", "actions/a@b",
                            "actions//run", "actions/./run", "actions/../run"):
                with self.assertRaisesRegex(ValueError, "invalid resource ID"):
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
        values = re.findall(r"--related ([^` ]+)", section)
        flags = [value for record in csv.reader(values) for value in record]
        self.assertEqual(flags, ["notes/42@r1", "local", "notes/42@r1"])
        wire = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
        pinned = {"id": "notes/42", "rev": "r1"}
        self.assertEqual(wire, [pinned, {"id": "local"}, pinned])
        schemas = json.loads(build(ROOT)["set1.schema.json"])["$defs"]
        self.assertEqual(schemas["core.ref__any"]["$ref"], "#/$defs/model.ResourceRef")
        self.assertIn("Reject pins on unpinned targets", section)

    def test_reference_narrowing(self):
        from jsonschema import Draft202012Validator
        from projection import Projection

        files = build(ROOT)
        docs = {key: yaml.safe_load(files[key + ".yaml"]) for key in ("model", "core", "stdlib")}
        projection = Projection(docs)
        projection.compile()
        # pinned<T> is otherwise unused by this operation set. Exercise both
        # siblings without letting either specialization change the parent.
        pinned = projection.define("core.pinned", ["any"])
        for key, expected in (("core.unpinned__any", [True, False, False]),
                              (pinned, [False, True, False]),
                              ("core.ref__any", [True, True, False])):
            validator = Draft202012Validator({"$defs": projection.defs, "$ref": "#/$defs/" + key})
            with self.subTest(key=key):
                self.assertEqual([validator.is_valid({"id": "a", **extra})
                                  for extra in ({}, {"rev": "r7"}, {"rev": None})], expected)

    def test_data_only_binding(self):
        from jsonschema import Draft202012Validator

        defs = json.loads(build(ROOT)["set1.schema.json"])["$defs"]

        def accepts(name, value):
            return Draft202012Validator(
                {"$defs": defs, "$ref": "#/$defs/core." + name}
            ).is_valid(value)

        self.assertTrue(accepts("export.arguments", {"dataOnly": True}))
        self.assertFalse(accepts("export.arguments", {"dataOnly": "true"}))
        offers = defs["core.IntrinsicCapabilities"]["properties"]
        for direction in ("export", "import"):
            self.assertEqual(offers[direction]["properties"]["dataOnly"], {"type": "boolean"})

            self.assertEqual(offers[direction]["properties"]["dataOnlyLimits"],
                             {"$ref": "#/$defs/core.DataOnlyLimits"})
        for key in ("maxPackages", "maxRecords", "maxBytes"):
            self.assertTrue(accepts("DataOnlyLimits", {key: 1}))
            for invalid in (0, -1, True, "1"):
                self.assertFalse(accepts("DataOnlyLimits", {key: invalid}))
        self.assertTrue(accepts("DataOnlyLimits", {}))
        self.assertNotIn("dataOnly", defs["core.import.arguments"]["properties"])

        cut = dict(scope="https://source.example/", cursor="cut")
        whole = dict(cut, kind="export-begin")
        partial = dict(cut, kind="data-export-begin")
        package = dict(authority="urn:a", definitionAuthority="urn:d", version="1.0.0",
                       documentSha256="a" * 64, imports={})
        for binding in ("export.responseItem", "import.requestItem"):
            for good in (whole, dict(whole, history=True), dict(partial, requirements=[]),
                         dict(partial, requirements=[package])):
                self.assertTrue(accepts(binding, good), (binding, good))
            for bad in (partial, dict(partial, metadata={"requirements": []}),
                        dict(partial, history=False, requirements=[]),
                        dict(whole, requirements=[]), dict(partial, requirements=[{}]),
                        dict(partial, requirements=[dict(package, documentSha256="ABC")])):
                self.assertFalse(accepts(binding, bad), (binding, bad))

    def test_active_packages(self):
        files = build(ROOT)
        defs = json.loads(files["set1.schema.json"])["$defs"]
        ops = json.loads(files["operations.json"])
        self.assertEqual(len(ops), 17)
        self.assertEqual({k for k in ops if ops[k]["transport"] == "Dispatch"}, {"core/invoke"})
        self.assertEqual(ops["core/invoke"]["intrinsic"], "call")
        self.assertNotIn("core/call", ops)
        for member in ("types", "operations", "revisions", "changes"):
            self.assertEqual(ops["core/" + member]["transport"], "GET")
            self.assertNotIn("requestFormat", ops["core/" + member])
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

    def test_presentation_boundaries(self):
        src = ROOT / "specs/src"
        protocol = (src / "protocol.lumen.md").read_text()
        model = (src / "packages/model/model.lumen.md").read_text()
        cli = (src / "bdp-cli.lumen.md").read_text()
        core = (src / "packages/core/core.lumen.md").read_text()
        for anchor in ("markdown-projection", "markdown-body-property", "call-offers"):
            self.assertEqual(protocol.count(f'<a id="{anchor}">'), 1)
            self.assertIn(f"protocol.lumen.md#{anchor}", model)
        self.assertIn("protocol.lumen.md#markdown-projection", cli)
        self.assertIn("core.lumen.md#cli-examples", model)
        self.assertIn("### CLI examples", core)
        for requirement in ("type-presentation", "parameter-default", "signature-transfer"):
            self.assertIn(f"#### [{requirement}]", model)
        for requirement in ("markdown-projection", "markdown-body-property",
                            "http-output-mode", "call-format-selection"):
            self.assertIn(f"###### [{requirement}]", protocol)
            self.assertNotIn(f"#### [{requirement}]", model)
        for field in ("Request.outputFormat", "CallEnter.outputFormat", "CallLeave.outputFormat"):
            self.assertIn(field, protocol)

    def test_markdown_body_property(self):
        """Exercise the successor Model examples as both human and machine input."""
        class UniqueKeys(yaml.SafeLoader):
            def construct_mapping(self, node, deep=False):
                result = super().construct_mapping(node, deep)
                if len(result) != len(node.value):
                    raise ValueError("duplicate key")
                return result

        def read(document, *, resource=True):
            self.assertTrue(document.startswith("---\n"))
            front, tail = document[4:].split("\n---\n", 1)
            data = yaml.load(front, Loader=UniqueKeys)
            envelope = data.pop("$bdp", {})
            if not isinstance(envelope, dict) or "projection" in envelope:
                raise ValueError("unsupported projection")
            if resource:
                envelope["type"] = data.pop("type")
            fields = envelope.pop("fields", {})
            if not isinstance(fields, dict) or fields.keys() - {"type", "$bdp"}:
                raise ValueError("invalid escaped fields")
            if fields.keys() & data.keys():
                raise ValueError("duplicate property")
            data.update(fields)
            if "bodyProperty" in envelope:
                name = envelope.pop("bodyProperty")
                if (not isinstance(name, str) or name in ("", ".", "..", "-")
                        or "/" in name or "@" in name or name in data):
                    raise ValueError("invalid body marker")
                data[name] = tail
            if not resource:
                if envelope:
                    raise ValueError("unexpected envelope")
                return data
            if "bodyOmitted" in envelope:
                if envelope.pop("bodyOmitted") is not True or "body" in envelope or data:
                    raise ValueError("contradictory omitted body")
            elif "body" in envelope:
                if isinstance(envelope["body"], dict) or data:
                    raise ValueError("contradictory literal body")
            else:
                envelope["body"] = data
            return envelope

        model = (ROOT / "specs/src/packages/model/model.lumen.md").read_text()
        examples = model.split("## Markdown Projection")[1].split("```markdown\n")
        # The fence newline belongs to the example only when it ends the delimiter.
        hit, task, note, tomb = [x.split("```")[0] for x in examples[1:5]]
        self.assertEqual(read(hit[:-1], resource=False), {
            "description": "Keep the original.", "title": "Migration policy",
            "status": "ratified", "priority": 1, "score": 0.9,
        })
        self.assertEqual(read(task[:-1]), {
            "id": {"id": "issues/42", "rev": "r7"}, "type": "Task",
            "authority": "urn:example:tasks",
            "body": {"title": "Fix login", "author": {"id": "people/7"}, "priority": 0,
                     "blocked": False, "description": "The login dialog fails when using a **passkey**."},
        })
        self.assertEqual(read(note), {"type": "note", "id": {"id": "notes/7"},
                                      "body": {"color": "red", "id": 42}})
        self.assertEqual(read(tomb), {"type": "Task", "id": {"id": "issues/42", "rev": "r8"},
                                      "authority": "urn:example:tasks", "retired": True, "body": None})
        ident = {"id": "x", "rev": "r1"}
        def document(control, **properties):
            value = {"type": "Task", "$bdp": {"id": ident, **control}, **properties}
            return "---\n" + json.dumps(value) + "\n---\n"

        header = document({"bodyProperty": "a.b~c"})
        with self.assertRaises(ValueError):
            read(document({"bodyProperty": "a/b~c"}))
        for raw in ("", "  x", "x\n", "\r\n---\n\n", "# Title\n\nRésumé\n\n"):
            self.assertEqual(read(header + raw)["body"], {"a.b~c": raw})
        escaped = {"type": "domain", "$bdp": {"projection": "ordinary data"}}
        actual = read(document({"fields": escaped, "metadata": {"n": 9007199254740993}},
                               id=2, metadata=False, provenance=None) + "Ignore this summary")
        self.assertEqual(actual["body"], {**escaped, "id": 2, "metadata": False, "provenance": None})
        self.assertEqual(actual["metadata"]["n"], 9007199254740993)
        self.assertEqual(read(document({}))["body"], {})
        self.assertNotIn("body", read(document({"bodyOmitted": True})))
        for literal in (None, False, 0, "text", [1, 2]):
            self.assertEqual(read(document({"body": literal}))["body"], literal)
        for bad in (document({"projection": "future"}), document({"fields": {"x": 2}}),
                    document({"bodyProperty": 1}), document({"bodyProperty": "title"}, title="old"),
                    document({"fields": {"type": 1}, "bodyProperty": "type"}),
                    document({"body": None, "bodyOmitted": True}), document({"body": {}}),
                    document({"body": []}, value=1), document({"bodyOmitted": True}, value=1),
                    "---\ntype: A\ntype: B\n---\n"):
            with self.subTest(document=bad), self.assertRaises(ValueError):
                read(bad)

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
