import json
import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .rust_surface import closed


class InlineReferences(unittest.TestCase):
    def test_closed(self):
        for ref, expected in [
            ("#/$defs/a~1b", True),
            ("#/$defs/missing", False),
            ("https://external.invalid/types", False),
        ]:
            with self.subTest(ref=ref):
                doc = {"$defs": {"a/b": {"type": "string"}}, "$ref": ref}
                self.assertEqual(
                    closed(
                        [{"jsonSchema": {"kind": "inline", "text": json.dumps(doc)}}]
                    ),
                    expected,
                )

    def test_transitive(self):
        doc = {"$defs": {"a": {"$ref": "#/$defs/b"}}, "$ref": "#/$defs/a"}
        self.assertFalse(closed({"kind": "inline", "text": json.dumps(doc)}))


class OuterIdentity(unittest.TestCase):
    def test_pairs(self):
        from .outer_identity import resolves

        authority = {"id": "urn:model", "scope": "uri", "rev": "joined"}
        bindings = {"custom/42": "Operation", "custom/99": "BeadType"}
        for name, valid in [
            ("Operation", True),
            ("custom/42", True),
            ("custom/99", False),
            ("unverified/Operation", False),
        ]:
            with self.subTest(name=name):
                rep = {"authority": authority, "type": name}
                self.assertEqual(resolves(rep, "Operation", authority, bindings), valid)
                rep["authority"] = {**authority, "rev": "old"}
                self.assertFalse(resolves(rep, "Operation", authority, bindings))


if __name__ == "__main__":
    unittest.main()
