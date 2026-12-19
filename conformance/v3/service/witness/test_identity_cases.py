"""Compact synthetic regression shapes for three historical failures."""

import json
import unittest
from pathlib import Path

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .identity_pg import SHA, SOURCE


class IdentityReplay(unittest.TestCase):
    def setUp(self):
        folder = Path(__file__).parents[1] / "fixtures/regression"
        report = json.loads((folder / "identity.json").read_bytes())
        self.assertEqual((report["provider"], report["binary"]), (SOURCE, SHA))
        self.trace = report["trace"]
        self.notes = report["notes"]

    def test_false_guard_effects(self):
        self.assertEqual(self.trace["isa.list"], [200, ["base"]])
        self.assertEqual(self.trace["isa.query"], [200, ["base"]])
        self.assertEqual(self.trace["isa.count"], [200, 1])
        self.assertNotEqual(
            self.trace["isa.guard.before"], self.trace["isa.guard.after"]
        )
        self.assertEqual(self.trace["isa.guard.after"][1]["body"]["marker"], "isa")
        self.assertEqual(self.trace["victim.get"][0], 200)
        self.assertEqual(self.trace["victim.after"][0], 410)

    def test_real_ancestry(self):
        self.assertEqual(self.notes["chain"][0], self.notes["refines"]["Operation"])
        self.assertEqual(self.notes["chain"][0]["type"], "model/PackageMember")
        self.assertEqual(self.trace["operation.count"], [200, 9])
        self.assertEqual(self.trace["parent.count"], [200, 0])

    def test_graph_disagreement(self):
        graph = self.trace["pin.graph"][1]
        old = self.trace["old"][1]["id"]
        self.assertEqual(graph["edges"][0]["target"], old)
        nodes = [row["resource"] for row in graph["nodes"]]
        self.assertNotIn(old, nodes)
        self.assertIn(self.trace["current"][1]["id"], nodes)


if __name__ == "__main__":
    unittest.main()
