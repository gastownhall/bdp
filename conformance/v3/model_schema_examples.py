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


def inline(node):
    """Reflect a standalone schema declaration in the example vocabulary."""
    if set(node) - {"jsonSchema", "$metadata"}:
        raise ValueError("mixed schema forms")
    schema = node["jsonSchema"]
    Draft202012Validator.check_schema(schema)
    return {"kind": "json-type", "jsonSchema": {"kind": "inline", "text": json.dumps(schema)}}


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
        # One declaration-only include, then an independent YAML bundle read.
        root = {"package": "sample", "version": "1.0.0", "includes": ["fields.md"]}
        documents = {"fields.md": "---\n" + example + "---\n# Example\n"}
        fragment, = root.pop("includes")
        header = yaml.safe_load(documents[fragment].split("---\n")[1])
        node = header["beadSchemas"]["LocalizedPair"]
        assembled = yaml.safe_load(yaml.safe_dump({**root, **header}, sort_keys=False))
        reflected = inline(assembled["beadSchemas"]["LocalizedPair"])
        definitions = json.loads((ROOT / "specs/generated/combined/set1.schema.json").read_text())["$defs"]
        Draft202012Validator({"$defs": definitions, "$ref": "#/$defs/model.BeadSchema"}).validate(reflected)
        schema = json.loads(reflected["jsonSchema"]["text"])
        self.assertEqual(schema, node["jsonSchema"])
        accepts = Draft202012Validator(schema).is_valid
        self.assertTrue(accepts(["hello", {"fr": "bonjour"}]))
        for bad in [["hello", {"fr": 1}], ["hello"], ["hello", {}, 0], [0, {}]]:
            self.assertFalse(accepts(bad))
        for native in [{"type": "array"}, {"minItems": 2}, {"properties": {}}]:
            with self.assertRaisesRegex(ValueError, "mixed"):
                inline({**node, **native})
        self.assertEqual(inline({"jsonSchema": False})["jsonSchema"]["text"], "false")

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
