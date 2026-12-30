"""Regression checks for direct authored-id extraction."""
import unittest
# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .requirement_inventory import compare, inventory, report
from .ledger import LedgerError, heading_population


class HeadingPopulation(unittest.TestCase):
    def test_id_survives_reword(self):
        for wording in ("old", "new"):
            rows = heading_population("##### Requirements\n###### [stable] Title\n"+wording)
            self.assertEqual([r["key"] for r in rows["records"]], ["stable"])
            self.assertIn(wording, rows["records"][0]["text"])

    def test_refuse_incomplete_population(self):
        start = "##### Requirements\n###### [stable] Title\nProse\n"
        for bad in ("###### [stable] Duplicate", "###### Missing", "- no id",
                    "```lumen!\n---requirement: |\n  silent\n```", "##### Requirements\n"):
            with self.subTest(bad=bad), self.assertRaises(LedgerError):
                heading_population(start + bad)



class Inventory(unittest.TestCase):
    def test_reviewed_sources(self):
        rows = report()
        self.assertTrue(any("audit" in r for r in rows))
        required = [r for r in rows if "id" in r]
        self.assertTrue(all(r["observation"] == "not run" for r in required))
        self.assertIn("cli-flag-clash", {r["id"] for r in required})
        self.assertNotIn("rename-preserves-edges", {r["id"] for r in required})

    def test_bracketed_ids(self):
        for key in ("foo_bar", "Upper", "a:b"):
            source = f"### Requirements\n#### [{key}] Retain live state\n"
            row, = inventory([("scope", source.encode())])
            self.assertEqual(row["id"], key)
            with self.assertRaises(ValueError):
                compare([row], {})
            self.assertFalse(list(inventory([("scope", f"```markdown\n{source}```".encode())])))
        for bad in ("[two words] Title", "[] Missing", "[unterminated", "[id]"):
            with self.assertRaisesRegex(ValueError, "bracketed heading"):
                list(inventory([("scope", f"### Requirements\n#### {bad}".encode())]))

    def test_drift(self):
        text = b"## Scope\n### Requirements\n#### [stable] Title\n"
        records = list(inventory([("a", text), ("b", text)]))
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["context"], ["Scope", "Requirements"])
        self.assertEqual(records[0]["line"], 3)
        changed, = inventory([("a", text.replace(b"Title", b"Other"))])
        self.assertNotEqual(changed["sha256"], records[0]["sha256"])
        baseline = {("a", "stable"): ("missing", "needs refusal")}
        compare([changed], baseline)
        with self.assertRaises(ValueError):
            compare(records, baseline)
        with self.assertRaises(ValueError):
            compare([changed], {("a", "stable"): ("covered", "reference")})
        with self.assertRaises(ValueError):
            list(inventory([("a", text + text)]))


if __name__ == "__main__":
    unittest.main()
