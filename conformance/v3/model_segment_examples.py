"""Offline #1252 examples. Set BDP_SCHEMA to a freshly generated set1.schema.json."""
import json
import os
from pathlib import Path
import re
import unittest
from urllib.parse import quote, unquote

import yaml


MODEL = Path(__file__).resolve().parents[2] / "specs/src/packages/model/model.lumen.md"
GOOD = ("9", "99", "a.b", ".a", "a.", "...", "x~y", "~", "favorite-color", "--",
        "favoriteColor", "%2F", "%40", "λ", "$bdp", "type")
BAD = ("", ".", "..", "-", "/", "a/b", "@", "a@b")


def valid(name):
    return name not in ("", ".", "..", "-") and "/" not in name and "@" not in name


def project(names, flags, sent):
    mapping = {}
    for name in names:
        flag = flags.get(name, re.sub("[A-Z]", lambda m: "-" + m[0].lower(), name))
        if flag in mapping:
            raise ValueError("ambiguous flag")
        mapping[flag] = name
    sent.append({mapping["favorite-color"]: 1, mapping["preferred-color"]: 2})


class Segments(unittest.TestCase):
    def test_shared_boundary(self):
        model = MODEL.read_text()
        attribute = model.split("type NameSegment is string")[0].split("---jsonschema: ")[-1]
        pattern = yaml.safe_load(attribute)["pattern"]
        record = model.split("Record  { properties:", 1)[1].split("}", 2)
        self.assertIn("name: NameSegment", record[0])
        for role in ("title", "body", "show", "list"):
            target = "[NameSegment]" if role in ("show", "list") else "NameSegment"
            self.assertIn(f"{role}?: {target}", record[1])
        for name in GOOD + BAD:
            with self.subTest(name=name):
                expected = name in GOOD
                self.assertEqual(bool(re.fullmatch(pattern, name)), expected)
                self.assertEqual(valid(unquote(quote(name, safe=""))), expected)
                self.assertEqual(all(valid(k) for k in {name: {"/": 0}}), expected)
        self.assertTrue(all(valid(part) for part in "a/b".split("/")))
        self.assertFalse(valid(unquote("%2F")))

    def test_direct_key_and_dictionary(self):
        body = {"a.b": "direct", "a": {"b": "nested"}, "%2F": 4,
                "dict": {k: [None, False, 0] for k in BAD}}
        self.assertTrue(all(valid(k) for k in body))
        self.assertEqual(json.loads(json.dumps(body)), body)
        header = dict(body)
        tail = header.pop("a.b")
        self.assertEqual(tail, "direct")
        header["$bdp"] = {"bodyProperty": "a.b"}
        markdown = "---\n" + yaml.safe_dump(header) + "---\n" + tail
        front, text = markdown[4:].split("\n---\n", 1)
        decoded = yaml.safe_load(front)
        key = decoded.pop("$bdp")["bodyProperty"]
        decoded[key] = text
        self.assertEqual(decoded, body)

    def test_no_lossy_dispatch(self):
        names = ["favoriteColor", "favorite-color"]
        for order in (names, names[::-1]):
            sent = []
            with self.assertRaises(ValueError):
                project(order, {}, sent)
            self.assertEqual(sent, [])
            project(order, {"favoriteColor": "preferred-color"}, sent)
            self.assertEqual(sent, [{"favorite-color": 1, "favoriteColor": 2}])
            self.assertEqual(json.loads(json.dumps(sent[0])), sent[0])

    @unittest.skipUnless(os.getenv("BDP_SCHEMA"), "supply the regenerated profile")
    def test_generated(self):
        from jsonschema import Draft202012Validator
        defs = json.loads(Path(os.environ["BDP_SCHEMA"]).read_text())["$defs"]
        validator = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/model.BeadSchema"})
        for name in GOOD + BAD:
            for slot in ("name", "title", "body", "show", "list"):
                prop = {"name": name if slot == "name" or name in GOOD else "safe", "required": True,
                        "type": {"kind": "scalar", "of": "string"}}
                record = {"kind": "record", "properties": [prop], "open": False}
                if slot != "name":
                    record[slot] = [name] if slot in ("show", "list") else name
                with self.subTest(name=name, slot=slot):
                    self.assertEqual(validator.is_valid(record), name in GOOD)


if __name__ == "__main__":
    unittest.main()
