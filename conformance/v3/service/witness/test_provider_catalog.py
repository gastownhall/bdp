"""Regression controls for independent provider checks."""
import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .provider_catalog import error, grade


class ProviderCatalog(unittest.TestCase):
    def test_async(self):
        root = {"core": {"call": {}, "show": {"selector": False}}, "scope": {
            "revisionModel": "versioned", "idModel": "permanent", "storageClasses": ["durable"]}}
        self.assertIsNone(error("Capabilities", root))
        root["core"]["call"]["async"] = False
        self.assertEqual(error("Capabilities", root, "/body")[0], "/body/core/call/async")

    def test_mixed(self):
        body = {"memberName": "reflect", "signature": {}}
        whole = {"id": {"id": "sys/packages/stdlib/reflect", "rev": "v1"},
                 "type": "operation", "storageClass": "intrinsic", "body": body}
        result, ids = grade([body, whole])
        self.assertEqual(len(ids), 1)
        self.assertEqual(result["groups"]["reflect"]["schema_valid_whole"], 1)
        self.assertEqual(result["first"]["reflect/resource_invalid"][0], "/outcome/value/0/id")
        self.assertEqual(grade([dict(whole, implemented=True)])[0]["first"]
                         ["reflect/resource_invalid"][0], "/outcome/value/0/implemented")

    def test_relative_name(self):
        body = {"memberName": "flora/measure", "signature": {}}
        row = {"id": {"id": "sys/packages/flora/measure"}, "type": "operation", "body": body}
        result, _ = grade([row])
        self.assertEqual(result["groups"]["other"]["schema_valid_whole"], 1)
        self.assertEqual(result["first"]["other/name_disagrees"][0], "/outcome/value/0/body/memberName")


if __name__ == "__main__":
    unittest.main()
