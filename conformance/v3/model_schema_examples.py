"""Run with python3 conformance/v3/model_schema_examples.py from a checkout."""
import hashlib
import json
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
    if kind != "record":
        raise ValueError(kind)
    if not isinstance(value, dict):
        return False
    fields = {p["name"]: p["type"] for p in node["properties"]}
    if any(p["required"] and p["name"] not in value for p in node["properties"]):
        return False
    rest = node.get("additionalProperties", {"kind": "never"})
    return all(accepts(fields.get(k, rest), v) for k, v in value.items())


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
