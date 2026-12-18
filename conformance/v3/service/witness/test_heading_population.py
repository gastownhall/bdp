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


if __name__ == "__main__":
    unittest.main()
