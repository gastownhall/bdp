"""Run with python3 conformance/v3/model_schema_examples.py from a checkout."""
import hashlib
import json
import os
from pathlib import Path
import unittest

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012


ROOT = Path(__file__).resolve().parents[2]


def accepts(node, value):
    """Independent evaluator for the native example subset."""
    kind = node["kind"]
    if kind in ("never", "any"):
        return kind == "any"
    if kind == "scalar" and node["of"] == "string":
        return isinstance(value, str)
    if kind == "scalar" and node["of"] == "bool":
        return isinstance(value, bool)
    if kind != "record":
        raise ValueError(kind)
    if not isinstance(value, dict):
        return False
    fields = {p["name"]: p["type"] for p in node["properties"]}
    if any(p["required"] and p["name"] not in value for p in node["properties"]):
        return False
    rest = node.get("additionalProperties", {"kind": "never"})
    return all(accepts(fields.get(k, rest), v) for k, v in value.items())


def dictionary_examples():
    # Pinned producer outputs for three small declarations. The public gate
    # checks both encodings without requiring the external compiler.
    text = {"type": "string"}
    scalar = {"kind": "scalar", "of": "string"}
    simple = {"properties": {}, "additionalProperties": text}
    record = {"kind": "record", "properties": [], "additionalProperties": scalar}
    schema = {"type": "object", "properties": {}, "additionalProperties": {"type": "string"}}
    yield (simple, record, schema,
           [{}, {"a/b": "x", "": "z", "$x": "y"}],
           [{"a/b": False}, {"a": None}, []])
    yield ({"properties": {}, "additionalProperties": simple},
           dict(record, additionalProperties=record),
           dict(schema, additionalProperties=schema),
           [{}, {"a/b": {"x/y": "ok", "~": "v"}}, {"a": {}}],
           [{"a": "x"}, {"a": {"x": 0}}, {"a": None}])
    yield (dict(simple, properties={"fixed": {"type": "bool"}}),
           dict(record, properties=[{"name": "fixed", "required": True,
                                     "type": {"kind": "scalar", "of": "bool"}}]),
           dict(schema, properties={"fixed": {"type": "boolean"}}, required=["fixed"]),
           [{"fixed": False}, {"fixed": True, "a/b": "v"}],
           [{}, {"fixed": "no"}, {"fixed": True, "a/b": 1}])


def check_dictionary_producer(folder):
    """Maintainer replay from scripts/run-lumen.py with the verified archive."""
    from lumen.backends.packages.domains import installed, signature_type
    from lumen.backends.packages.projection import Projection
    from lumen.bdp.schema import ProtocolError, supported, validate

    for declaration, reflected, generated, valid, invalid in dictionary_examples():
        docs = {"model": yaml.safe_load((folder / "model.yaml").read_bytes())}
        docs["model"]["beadSchemas"]["Probe"] = declaration
        actual = Projection(docs).compile()[0]["$defs"]["model.Probe"]
        docs["memory"] = {
            "authority": "urn:test:memory", "version": "0.1.0", "imports": {},
            "beadTypes": {"Example": dict(declaration, refines="model.Bead")},
        }
        _, row = installed(docs, {"memory.Example": actual}, {}, "memory", {})
        native = row["body"]["bodySchema"]
        signature = signature_type(docs, "memory", declaration)
        if actual != generated or native != reflected or native != signature:
            raise ValueError((folder.name, declaration, actual, native))
        supported(native)
        for expected, values in [(True, valid), (False, invalid)]:
            for value in values:
                try:
                    validate(native, value)
                except ProtocolError:
                    accepted = False
                else:
                    accepted = True
                if accepted != expected or Draft202012Validator(actual).is_valid(value) != expected:
                    raise ValueError((folder.name, declaration, value, expected))


def verified_registry(pins, copies):
    # Trusted fixture manifest enumerates every dependency. No network fallback.
    registry = Registry()
    for url, expected in pins.items():
        data = copies.get(url)
        if data is None or hashlib.sha256(data).digest() != expected:
            raise ValueError(url)
        schema = json.loads(data)
        Draft202012Validator.check_schema(schema)
        registry = registry.with_resource(url, Resource.from_contents(schema, default_specification=DRAFT202012))
    return registry


class SchemaExamples(unittest.TestCase):
    def setUp(self):
        path = Path(os.environ.get("BDP_SCHEMA", ROOT / "specs/generated/combined/set1.schema.json"))
        self.defs = json.loads(path.read_bytes())["$defs"]

    def contract(self, name):
        return Draft202012Validator({"$defs": self.defs, "$ref": "#/$defs/model." + name})

    def test_native_members(self):
        from native_schema import check
        path = Path(os.environ.get("BDP_SCHEMA", ROOT / "specs/generated/combined/set1.schema.json"))
        check(path.parent)

    def test_native_positions(self):
        source = (ROOT / "specs/src/packages/model/distribution.lumen.md").read_text()
        slots = yaml.safe_load(source.split("A fixed tuple such as")[1].split("```yaml")[1].split("```")[0])
        self.assertEqual(slots["type"], "tuple")
        self.assertEqual(slots["elements"], [{"type": k} for k in ("integer", "bool", "string")])
        pair = dict(kind="tuple", elements=[dict(kind="scalar", of="string"), dict(kind="any")])
        for schema in (pair, dict(kind="record", properties=[], additionalProperties=pair)):
            self.contract("Type").validate(dict(memberName="Value", bodySchema=schema))

    def test_native_refusals(self):
        bad = [{"kind": "tuple", "elements": [{"kind": "any"}]},
               {"kind": "record", "properties": [], "additionalProperties": True},
               {"kind": "record", "properties": [], "open": False},
               {"kind": "json-type", "jsonSchema": {"kind": "inline", "text": "{}"}}]
        for schema in bad:
            self.assertFalse(self.contract("BeadSchema").is_valid(schema), schema)
        for kind in ("GraphType", "BeadType", "RelationshipType"):
            for schema in ({"kind": "never"}, {"kind": "any"}):
                self.assertFalse(self.contract(kind).is_valid(
                    dict(memberName="Node", bodySchema=schema, supertypes=[])))

    def test_distribution(self):
        source = (ROOT / "specs/src/packages/model/distribution.lumen.md").read_text()
        example = source.split("#### [package-value-reference]")[1].split("```yaml\n")[1].split("```")[0]
        declaration = yaml.safe_load(example)["beadSchemas"]["Translations"]
        self.assertEqual(declaration, {"properties": {}, "additionalProperties": {"type": "string"}})
        model = (ROOT / "specs/src/packages/model/model.lumen.md").read_text()
        examples = model.split("#### [bead-schema-native]")[1].split("#### ")[0].split("```json\n")
        record, translations = [json.loads(block.split("```")[0]) for block in examples[1:]]
        self.assertNotIn("additionalProperties", record)
        self.assertEqual(translations["type"], {
            "kind": "record", "properties": [],
            "additionalProperties": {"kind": "scalar", "of": "string"}})
        self.assertEqual(translations["access"], "readonly")

    def test_transfer_observations(self):
        # The Model overview's example, with one independent label edit.
        account = Draft202012Validator({
            "type": "object", "required": ["balance", "label"],
            "properties": {"balance": {"type": "integer"}, "label": {"type": "string"}},
        })
        original = ({"balance": 10, "label": "old"}, {"balance": 4, "label": "B"})
        edited = (dict(original[0], label="new"), original[1])
        moved = (dict(edited[0], balance=7), dict(edited[1], balance=7))
        debit_only = (moved[0], edited[1])
        credit_only = (edited[0], moved[1])
        lost_edit = (dict(moved[0], label="old"), moved[1])

        def conforms(success, snapshots):
            # Each pair is a single consistent read after the editor committed.
            for pair in snapshots:
                for value in pair:
                    account.validate(value)
            # In this ordered trace the only writer left is the transfer.
            expected = edited
            for pair in snapshots:
                if success and pair == moved:
                    expected = moved
                if pair != expected:
                    return False
            return snapshots[-1] == (moved if success else edited)

        self.assertFalse(account.is_valid(dict(moved[0], balance="7")))
        self.assertTrue(conforms(True, [edited, moved]))
        self.assertTrue(conforms(False, [edited, edited]))
        for partial in (debit_only, credit_only):
            self.assertFalse(conforms(True, [edited, partial, moved]))
            self.assertFalse(conforms(False, [edited, partial, edited]))
        self.assertFalse(conforms(True, [edited, moved, edited, moved]))
        self.assertFalse(conforms(True, [edited, lost_edit]))
        self.assertFalse(conforms(False, [edited, original]))
        self.assertFalse(conforms(True, [edited, edited]))
        self.assertFalse(conforms(False, [edited, moved]))

    def test_dictionary_values(self):
        for declaration, native, schema, valid, invalid in dictionary_examples():
            self.contract("BeadSchema").validate(native)
            Draft202012Validator.check_schema(schema)
            validator = Draft202012Validator(schema)
            for expected, values in [(True, valid), (False, invalid)]:
                for value in values:
                    with self.subTest(declaration=declaration, value=value):
                        self.assertEqual(accepts(native, value), expected)
                        self.assertEqual(validator.is_valid(value), expected)

    def test_values(self):
        text = {"kind": "scalar", "of": "string"}
        never = {"kind": "never"}
        dictionary = {"kind": "record", "properties": [], "additionalProperties": text}
        mixed = {"kind": "record", "properties": [
            {"name": "fixed", "type": dictionary, "required": True},
            {"name": "rev", "type": never, "required": False}], "additionalProperties": text}
        schema = {"type": "object", "properties": {
            "fixed": {"type": "object", "additionalProperties": {"type": "string"}},
            "rev": False}, "required": ["fixed"], "additionalProperties": {"type": "string"}}
        validator = Draft202012Validator(schema)
        for example, expected in [
                ({"fixed": {"": "", "module/member": "x"}, "x": "x"}, True),
                ({"fixed": {"x": 1}}, False), ({"fixed": {}, "x": 2}, False),
                ({"fixed": {}, "rev": None}, False), ({"fixed": {}, "rev": "r"}, False),
                ({}, False)]:
            self.assertEqual(accepts(mixed, example), expected)
            self.assertEqual(validator.is_valid(example), expected)
        self.assertFalse(accepts({"kind": "record", "properties": []}, {"x": None}))
        self.assertTrue(accepts(dict(dictionary, additionalProperties={"kind": "any"}), {"x": None}))
        mixed["properties"][1]["required"] = True
        self.assertFalse(accepts(mixed, {"fixed": {}}))
        self.assertFalse(accepts(mixed, {"fixed": {}, "rev": None}))

    def test_transitive_pin(self):
        parent = "https://example.org/parent"
        child = "https://example.org/child"
        copies = {parent: json.dumps({"$ref": child}).encode(), child: b'{"type":"integer"}'}
        pins = {url: hashlib.sha256(data).digest() for url, data in copies.items()}
        schema = {"$ref": parent, "minimum": 2}
        installed = Draft202012Validator(schema, registry=verified_registry(pins, copies))
        for candidate in [{parent: copies[parent]}, {**copies, child: b'{"type":"number"}'},
                          {**copies, parent: b'true'}]:
            with self.assertRaises(ValueError):
                verified_registry(pins, candidate)
            self.assertTrue(installed.is_valid(2))
            self.assertFalse(installed.is_valid(1))
            self.assertFalse(installed.is_valid(2.5))


if __name__ == "__main__":
    unittest.main()
