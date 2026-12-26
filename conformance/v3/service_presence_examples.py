"""Offline V3 service metadata examples. Run with Python 3.11 and jsonschema.

Core [service-metadata], [service-metadata-binding], Model [parameter-default]
and [signature-binding]. Decoded Boolean declarations only. The single-field
contrasts in docs/design/basis/metadata.cjs also apply. Here we observe what
reaches the handler and the Page consumer. No HTTP or provider verdict.
"""

from copy import deepcopy
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from package_documents import value_key


def flag(name, **options):
    return {"name": name, "type": {"kind": "scalar", "of": "bool"}, **options}


def bind(direction, fields, supplied):
    effective = deepcopy(supplied)
    for field in fields:
        key = field["name"]
        if "default" in field:
            if direction == "replyMetadata" or type(field["default"]) is not bool:
                raise ValueError("invalid declaration")
            effective.setdefault(key, field["default"])
        if key not in effective:
            if field.get("required", False):
                raise ValueError("missing key")
        elif type(effective[key]) is not bool:
            raise ValueError("invalid value")
    return effective


def dispatch(fields, supplied, calls):
    try:
        bound = bind("requestMetadata", fields, supplied)
    except ValueError:
        return 400, "invalid-parameter"
    calls.append(bound)
    return 200, "success"


def consume(fields, pages, items, follows):
    for page in pages:
        bind("replyMetadata", fields, page.get("metadata", {}))
        items.extend(page["items"])
        if "next" in page:
            follows.append(page["next"])


class ServicePresence(unittest.TestCase):
    optional = [flag("trace"), flag("sample", required=False)]
    required = flag("audit", required=True)
    fields = optional + [required]

    def test_shared_declaration_shape(self):
        root = Path(__file__).resolve().parents[2] / "specs/generated"
        for profile in ("set1", "combined"):
            defs = json.loads((root / profile / "set1.schema.json").read_bytes())["$defs"]
            for direction in ("requestMetadata", "replyMetadata"):
                rule = defs["core.Capabilities"]["properties"][direction]
                schema = Draft202012Validator({"$defs": defs, **rule})
                schema.validate(self.fields)
                self.assertFalse(schema.is_valid([flag("audit", required=None)]))
                if direction == "requestMetadata":
                    schema.validate([flag("audit", required=True, default=False)])

    def test_request_effective_values(self):
        fields = self.optional + [dict(self.required, default=False)]
        for supplied, expected in [
            ({}, {"audit": False}),
            ({"audit": True}, {"audit": True}),
            ({"trace": False, "sample": True}, {"trace": False, "sample": True, "audit": False}),
            ({"Audit": [0, None, False]}, {"Audit": [0, None, False], "audit": False}),
        ]:
            calls = []
            before = value_key(supplied)
            self.assertEqual(dispatch(fields, supplied, calls), (200, "success"))
            self.assertEqual(value_key(calls), value_key([expected]))
            self.assertEqual(value_key(supplied), before)

    def test_refuse_before_dispatch(self):
        for fields, supplied in [
            (self.fields, {}),
            (self.fields, {"Audit": True}),
            ([dict(self.required, default=False)], {"audit": None}),
            (self.optional, {"trace": 0}),
            (self.optional, {"sample": None}),
        ]:
            calls = []
            before = value_key(supplied)
            self.assertEqual(dispatch(fields, supplied, calls), (400, "invalid-parameter"))
            self.assertEqual(calls, [])
            self.assertEqual(value_key(supplied), before)

    def test_each_page_before_exposure(self):
        first = {"items": ["one"], "next": "second", "metadata": {"audit": False}}
        second = {"items": ["two"], "next": "third"}
        for supplied in ({}, {"Audit": True}, {"audit": 0}, {"audit": True, "sample": None}):
            items, follows = [], []
            with self.assertRaises(ValueError):
                consume(self.fields, [first, dict(second, metadata=supplied)], items, follows)
            self.assertEqual((items, follows), (["one"], ["second"]))
        items, follows = [], []
        consume(self.optional, [first, second], items, follows)
        self.assertEqual((items, follows), (["one", "two"], ["second", "third"]))

    def test_invalid_defaults(self):
        with self.assertRaisesRegex(ValueError, "invalid declaration"):
            bind("replyMetadata", [flag("audit", default=False)], {"audit": True})
        with self.assertRaisesRegex(ValueError, "invalid declaration"):
            bind("requestMetadata", [flag("audit", default=0)], {})


if __name__ == "__main__":
    unittest.main()
