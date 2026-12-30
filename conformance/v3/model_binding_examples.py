"""Offline controls for #1235, #1236, #1220 and #1240. Run this file with Python 3.

Synthetic installed identities and trusted selections. No producer, network,
provider, authority allocation algorithm or registration API is under test.
"""
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import unittest
from unittest.mock import Mock

import yaml
from jsonschema import Draft202012Validator

from model_activation_examples import Binding, Selection, activate
from model_annotation_examples import reflect
from model_installation import verify_installation
from package_documents import check_positions, relationships, require


DEFAULT_SCHEMA = Path(__file__).resolve().parents[2] / "specs/generated/combined/set1.schema.json"
SCHEMA = Path(os.environ.get("BDP_SCHEMA", DEFAULT_SCHEMA))
BUNDLE = SCHEMA.parent
DEFS = json.loads(SCHEMA.read_text())["$defs"]
MODEL, CORE = (yaml.safe_load((BUNDLE / f"{name}.yaml").read_text())["authority"]
               for name in ("model", "core"))
LOCAL = "urn:example:installed:tree"
REMOTE = "urn:example:installed:catalog"
PUBLICATION = "https://example.org/tree/1"
PIN = {"id": "docs/7", "rev": "r2"}


def member(name, authority=LOCAL):
    return {"authority": authority, "memberName": name}


def named(name, authority=LOCAL):
    return {"kind": "type-ref", "id": member(name, authority)}


def validate(kind, body):
    Draft202012Validator({"$defs": DEFS, "$ref": "#/$defs/model." + kind}).validate(body)


class Activation(unittest.TestCase):
    def test_equal_signatures_do_not_authorize_a_new_contract(self):
        old = Binding("urn:pub:1", "urn:installed:1", (Selection("catalog", "1.0.0", REMOTE),),
                      "search(hits: integer)", 100)
        new = replace(old, publication="urn:pub:2", installed="urn:installed:2", ceiling=1000)
        self.assertEqual(old.signature, new.signature)
        evidence = {b.installed: (b.publication, b.imports) for b in (old, new)}
        archive = {b.publication: f"# Search\n{b.signature}\nMaximum {b.ceiling} hits.\n"
                   for b in (old, new)}
        original = deepcopy(archive)
        scope = {}
        narrow = Mock(side_effect=lambda n: n <= 100)
        wide = Mock(side_effect=lambda n: n <= 1000)
        handlers = {old: narrow}

        def invoke(n):
            binding = scope["active"]
            return handlers[binding](n)

        activate(scope, old, {"1.0.0"}, evidence, handlers)
        with self.assertRaisesRegex(ValueError, "unsupported behavior"):
            activate(scope, new, {"1.0.0"}, evidence, handlers)
        self.assertEqual(scope, {"active": old})
        narrow.assert_not_called()
        self.assertTrue(invoke(100))
        self.assertFalse(invoke(101))
        handlers[new] = wide
        activate(scope, new, {"1.0.0"}, evidence, handlers)
        wide.assert_not_called()
        self.assertEqual([invoke(n) for n in (101, 1000, 1001)], [True, True, False])
        self.assertEqual((narrow.call_count, wide.call_count), (2, 3))
        self.assertEqual(archive, original)
        self.assertEqual(archive[scope["active"].publication], original[new.publication])


def admit(source, observed, can_validate):
    """Check the lowering and assignment capability before exposing this fixture."""
    target = member("Node", REMOTE)
    beads = {"catalog.Node": target}
    plain, enforced, endpoint = (reflect(source[name], beads, endpoint=name == "target")
                                 for name in ("note", "required", "target"))
    expected = {"note": plain, "required": enforced, "target": endpoint,
                "arc": {"kind": "link", "relationship": member("Arc"), "compact": True}}
    require(observed == expected, "lossy lowering")
    require(can_validate, "assignment validation unavailable")
    return observed


class References(unittest.TestCase):
    def test_preserve_intent_and_enforcement(self):
        field = {"type": "core.ref", "arguments": [{"type": "catalog.Node"}]}
        fields = {"note": field, "required": field | {"enforce": True}, "target": field}
        source = yaml.safe_load(yaml.safe_dump(fields))
        self.assertEqual(source, fields)
        target = member("Node", REMOTE)
        constrained = {"kind": "ref", "to": target}
        wire = {"note": {"kind": "ref"}, "required": constrained, "target": constrained,
                "arc": {"kind": "link", "relationship": member("Arc"), "compact": True}}
        observed = json.loads(json.dumps(wire))
        for schema in observed.values():
            validate("BeadSchema", schema)
        with self.assertRaisesRegex(ValueError, "assignment validation unavailable"):
            admit(source, observed, False)
        for key in ("required", "target"):
            for wrong in ({"kind": "ref"}, {"kind": "ref", "to": member("Node")}):
                with self.assertRaisesRegex(ValueError, "lossy lowering"):
                    admit(source, observed | {key: wrong}, True)
            missing = source[key] | {"arguments": [{"type": "absent.Node"}]}
            with self.assertRaisesRegex(ValueError, "unknown bead"):
                admit(source | {key: missing}, observed, True)
        with self.assertRaisesRegex(ValueError, "lossy lowering"):
            admit(source, observed | {"arc": constrained}, True)
        installed = admit(source, observed, True)
        # Policy belongs to the occurrence, never to a Ref.to constraint.
        policies = {(LOCAL, "Arc"): {"schedule", "inverse", "restrict"}}
        for name, accepted in [("note", [True, True, True]), ("required", [True, False, False]),
                               ("arc", [True, False, False])]:
            occurrence = installed[name]
            family = occurrence.get("relationship", {})
            effects = policies.get((family.get("authority"), family.get("memberName")), set())
            self.assertEqual(effects, {"schedule", "inverse", "restrict"} if name == "arc" else set())
            ref = installed["target"] if effects else occurrence
            self.assertEqual(["to" not in ref or ref["to"] == actual
                              for actual in (target, member("Node"), None)], accepted)


def index(doc):
    names = {}
    for kind in ("beadTypes", "beadSchemas", "operations"):
        for name in doc[kind]:
            require(name not in names, "duplicate declaration path")
            names[name] = kind
    return names


def row(address, kind, **body):
    validate(kind, body)
    return {"id": address, "authority": MODEL, "type": kind, "body": body}


class AssignedIdentity(unittest.TestCase):
    """Offline [package-document] and [package-resolution] contrasts for #1240."""

    document = """---
package: notes
version: 1.0.0
beadTypes:
  Note:
    properties: {}
---
# Notes
"""

    def installation(self, place, assigned):
        # This fixture has no imports. Each assignment already identifies
        # the exact definition and empty closure, so it can serve both roles.
        source = yaml.safe_load(self.document.split("---\n")[1])
        self.assertNotIn("authority", source)
        name, = source["beadTypes"]
        pin = {"id": place + "/definition", "rev": "r1"}
        definition = row(pin, "PackageDefinition", packageAuthority=assigned,
                         document=self.document)
        address = {"id": place + "/type"}
        links = dict(packageAuthority=assigned, definition=pin)
        package = row({"id": place + "/binding"}, "Package", **links,
                      name=source["package"], version=source["version"],
                      imports={}, members={name: address})
        descriptor = row(address, "BeadType", **links, memberName=name,
                         bodySchema={"kind": "record", "properties": []},
                         refines=named("Bead", MODEL), supertypes=[member("Bead", MODEL)])
        return [package, definition, descriptor]

    def observe(self, expected, exported, trusted):
        # Exercise a copy of the complete definition and the member inventory
        # independently. No transfer encoding is assumed.
        _, definition, descriptor = exported
        points = {r["id"]["id"]: r for r in exported}
        verify_installation(expected, [deepcopy(descriptor)], lambda ref: points[ref["id"]],
                            trusted, (), True)
        self.assertEqual(definition["body"]["document"], self.document)
        body = descriptor["body"]
        return member(body["memberName"], body["packageAuthority"])

    def test_independent_assignments_and_verified_remount(self):
        first = self.installation("local", LOCAL)
        second = self.installation("local", REMOTE)
        moved = self.installation("elsewhere", LOCAL)
        trust = {LOCAL: (LOCAL, ())}
        a = self.observe(first, deepcopy(first), trust)
        b = self.observe(second, deepcopy(second), {REMOTE: (REMOTE, ())})
        c = self.observe(moved, deepcopy(moved), trust)
        self.assertEqual(first[2]["id"], second[2]["id"])
        self.assertNotEqual(a, b)
        self.assertNotEqual(first[2]["id"], moved[2]["id"])
        self.assertEqual(a, c)
        self.assertEqual(c, {"authority": LOCAL, "memberName": "Note"})
        wrong = deepcopy(first)
        wrong[2]["body"]["memberName"] = "note"
        with self.assertRaisesRegex(ValueError, "unexpected member"):
            self.observe(first, wrong, trust)

    def test_reject_reassignment_and_unverified_copy(self):
        first = self.installation("local", LOCAL)
        second = self.installation("local", REMOTE)
        trust = {LOCAL: (LOCAL, ())}
        with self.assertRaisesRegex(ValueError, "resolution evidence"):
            self.observe(second, deepcopy(second), trust)
        with self.assertRaisesRegex(ValueError, "resolution evidence"):
            self.observe(first, deepcopy(first), {})
        for key, changed in [("packageAuthority", REMOTE), ("document", self.document + "!")]:
            exported = deepcopy(first)
            exported[1]["body"][key] = changed
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "observed definition"):
                self.observe(first, exported, trust)


class Discovery(unittest.TestCase):
    def setUp(self):
        imports = {"catalog": REMOTE, "model": MODEL, "core": CORE}
        self.closure = tuple(imports.items())
        endpoints = {role: {"type": "core.ref", "arguments": [{"type": "Node"}]}
                     for role in ("source", "target")}
        endpoints["source"]["access"] = "computed"
        doc = {
            "package": "tree", "version": "1.0.0", "authority": PUBLICATION,
            "imports": {k: {"authority": v, "version": "1.0.0" if k == "catalog" else "0.2.3"}
                        for k, v in imports.items()},
            "beadTypes": {"Node": {"refines": "model.Bead", "properties": {
                "color": {"type": "Color"}, "nested": {"type": "catalog.Tree"}}},
                "Other": {"refines": "model.Bead", "properties": {}}},
            "beadSchemas": {"Color": {"anyOf": [{"const": c} for c in ("red", "green", "blue")]},
                            "Edge": {"refines": "model.Relationship", "abstract": True,
                                     "properties": endpoints},
                            "Arc": {"refines": "Edge", "properties": {}}},
            "operations": {"inspect": {"success": {"type": "core.rep",
                                                   "arguments": [{"type": "Node"}]}}},
        }
        self.document = "---\n" + yaml.safe_dump(doc, sort_keys=False) + "---\n# Tree\n"
        self.definition = row(PIN, "PackageDefinition", packageAuthority=PUBLICATION,
                              document=self.document)
        self.doc = yaml.safe_load(self.document.split("---\n")[1])
        self.assertEqual(index(self.doc)["Color"], "beadSchemas")
        self.assertEqual({k: v["authority"] for k, v in self.doc["imports"].items()}, imports)
        self.assertEqual(set(relationships(self.doc["beadSchemas"])), {"Edge", "Arc"})
        links = {"definition": PIN, "packageAuthority": LOCAL}
        self.members = []

        def add(name, kind, **props):
            if kind == "BeadType":
                props.update(supertypes=[member("Bead", MODEL)], refines=named("Bead", MODEL))
            self.members.append(row({"id": f"places/{len(self.members)}"}, kind,
                                    memberName=name, **links, **props))

        def record(**fields):
            return {"kind": "record",
                    "properties": [{"name": k, "type": v, "required": True}
                                   for k, v in fields.items()]}

        add("Node", "BeadType", bodySchema=record(color=named("Color"), nested=named("Tree", REMOTE)))
        add("Other", "BeadType", bodySchema=record())
        endpoint = {"kind": "ref", "to": member("Node")}
        pair = record(source=endpoint, target=endpoint)
        pair["properties"][0]["access"] = "computed"
        root = member("Relationship", MODEL)
        add("Edge", "RelationshipType", bodySchema=pair, abstract=True,
            supertypes=[root], refines=named("Relationship", MODEL))
        add("Arc", "RelationshipType", bodySchema=pair, abstract=False,
            supertypes=[member("Edge"), root], refines=named("Edge"))
        add("inspect", "Operation", signature={"parameters": [],
                                               "success": {"kind": "rep", "body": named("Node")}})
        self.package = row({"id": "local/1"}, "Package", **links, name="tree", version="1.0.0",
                           imports={k: {"id": "imports/" + k} for k in imports},
                           members={r["body"]["memberName"]: r["id"] for r in self.members})

    def verify(self, inventory, points, visible=True, closure=None):
        reads = []

        def get(ref):
            reads.append(ref)
            return points[ref["id"]]

        expected = ([self.package, self.definition, *self.members] if visible
                    else [self.definition, self.members[0]])
        verify_installation(expected, inventory, get, {LOCAL: (PUBLICATION, self.closure)},
                            self.closure if closure is None else closure, visible)
        return reads

    def test_visible_and_restricted(self):
        points = {r["id"]["id"]: deepcopy(r) for r in [self.package, self.definition, *self.members]}
        inventory = deepcopy(self.members)
        self.verify(inventory, points)
        self.assertNotIn("Color", self.package["body"]["members"])
        self.assertEqual([r["body"]["memberName"] for r in inventory
                          if r["type"] == "RelationshipType"], ["Edge", "Arc"])
        with self.assertRaisesRegex(ValueError, "unexpected member"):
            self.verify(inventory + [row({"id": "extra"}, "Type", memberName="Color",
                                         packageAuthority=LOCAL, definition=PIN,
                                         bodySchema={"kind": "scalar", "of": "string"})], points)
        choice = self.doc["beadSchemas"]["Color"]["anyOf"]
        self.assertEqual([v["const"] for v in choice], ["red", "green", "blue"])
        for kind in ("operations", "beadSchemas"):
            bad = deepcopy(self.doc)
            bad[kind]["Node"] = {}
            with self.assertRaisesRegex(ValueError, "duplicate declaration path"):
                index(bad)
        for i in (2, 3):
            self.assertIs(inventory[i]["body"]["abstract"], i == 2)
            with self.assertRaisesRegex(ValueError, "incomplete inventory"):
                self.verify(inventory[:i] + inventory[i + 1:], points)
        # Only Node is readable. Neither the binding map nor inspect is granted.
        allowed = {k: points[k] for k in ("places/0", "docs/7")}
        self.assertEqual(self.verify(inventory[:1], allowed, False), [{"id": "places/0"}, PIN])
        self.assertEqual(allowed["docs/7"]["body"]["document"], self.document)
        self.assertNotIn("places/4", allowed)
        with self.assertRaisesRegex(ValueError, "unexpected member"):
            self.verify(inventory, allowed, False)
        with self.assertRaisesRegex(ValueError, "resolution evidence"):
            self.verify(inventory[:1], allowed, False, (("catalog", LOCAL),))
        dispatch = Mock()
        invoke_rights = {"administrator": {"places/4"}, "reader": set()}

        def call(role, address):
            if address not in invoke_rights[role]:
                raise PermissionError(address)
            dispatch(address)

        with self.assertRaises(PermissionError):
            call("reader", "places/4")
        dispatch.assert_not_called()
        call("administrator", "places/4")
        dispatch.assert_called_once_with("places/4")
        allowed["docs/7"]["body"]["document"] += "altered"
        with self.assertRaisesRegex(ValueError, "observed definition"):
            self.verify(inventory[:1], allowed, False)

    def test_recursive_import_uses_declaring_context(self):
        # The nested Tree and its choice are both declared by catalog.
        catalog = {"Color": {"anyOf": [{"const": "cyan"}, {"const": "gold"}]},
                   "Tree": {"properties": {"color": {"type": "Color"},
                                           "child": {"type": "Tree", "optional": True}}}}
        schemas = {LOCAL: self.doc["beadSchemas"], REMOTE: catalog}
        imports = {LOCAL: dict(self.closure), REMOTE: {}}

        def resolve(owner, name):
            alias, _, path = name.rpartition(".")
            authority = imports[owner].get(alias) if alias else owner
            require(path in schemas.get(authority, {}), "unresolved schema")
            return authority, path

        def check(owner, name, value):
            authority, path = resolve(owner, name)
            schema = schemas[authority][path]
            if "anyOf" in schema:
                return {"const": value} in schema["anyOf"]
            return all(field.get("optional") if key not in value else
                       check(authority, field["type"], value[key])
                       for key, field in schema["properties"].items())

        nested = self.doc["beadTypes"]["Node"]["properties"]["nested"]["type"]
        self.assertTrue(check(LOCAL, "Color", "red"))
        self.assertTrue(check(LOCAL, nested, {"color": "cyan", "child": {"color": "gold"}}))
        self.assertFalse(check(LOCAL, nested, {"color": "cyan", "child": {"color": "red"}}))
        del schemas[REMOTE]["Color"]
        with self.assertRaisesRegex(ValueError, "unresolved schema"):
            check(LOCAL, nested, {"color": "red"})

    def test_rep_and_local_substitution(self):
        installed = self.doc | {"authority": LOCAL}
        rows = deepcopy(self.members)
        points = {r["id"]["id"]: deepcopy(r) for r in [self.package, self.definition, *rows]}
        check_positions({"tree": installed}, "tree", rows[-1:], relationships(self.doc["beadSchemas"]))
        self.verify(rows, points)
        for bad in [named("Node"), {"kind": "rep", "body": named("Node", REMOTE)}]:
            with self.assertRaises(ValueError):
                check_positions({"tree": installed}, "tree",
                                [{"type": "Operation", "body": {"memberName": "inspect",
                                  "signature": {"parameters": [], "success": bad}}}],
                                relationships(self.doc["beadSchemas"]))
            points["places/4"]["body"]["signature"]["success"] = bad
            with self.assertRaisesRegex(ValueError, "inventory vs point"):
                self.verify(rows, points)
        rows[0]["body"]["bodySchema"]["properties"][1]["type"] = named("Tree")
        points["places/0"] = deepcopy(rows[0])
        with self.assertRaisesRegex(ValueError, "unexpected descriptor"):
            self.verify(rows, points)


if __name__ == "__main__":
    unittest.main()
