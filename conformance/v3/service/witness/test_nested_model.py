import unittest

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .nested_model import EXAMPLE, resolve
from .service_cases import decode


class MemberPaths(unittest.TestCase):
    def test_exact(self):
        sample = decode(EXAMPLE.read_bytes())
        mapped = resolve(sample)
        self.assertEqual(len(mapped), 8)
        self.assertEqual(mapped["stdlib/relationship/create"], "actions/42")
        self.assertNotEqual(mapped["stdlib/graph"], mapped["stdlib/relationship/graph"])
        self.assertEqual(mapped["core/alias/set"], "actions/40")

    def test_no_fallback(self):
        for mutation in (
            "missing",
            "case",
            "duplicate",
            "pinned",
            "foreign",
            "authority",
            "cli",
            "pointer",
            "collision",
            "segment",
        ):
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                sample = decode(EXAMPLE.read_bytes())
                members = sample["members"]["stdlib"]
                ref = members["relationship/create"]
                desc = sample["operations"]["stdlib/relationship/create"]
                doc = sample["packages"]["stdlib"]
                if mutation == "missing":
                    del members["relationship/create"]
                elif mutation == "case":
                    members["Relationship/create"] = members.pop("relationship/create")
                elif mutation == "duplicate":
                    ref["id"] = members["graph"]["id"]
                elif mutation == "pinned":
                    ref["rev"] = "demo"
                elif mutation == "foreign":
                    ref["scope"] = "https://foreign.invalid"
                elif mutation == "authority":
                    desc["packageAuthority"]["rev"] = "other"
                elif mutation == "cli":
                    desc["memberName"] = "link create"
                elif mutation == "pointer":
                    desc["memberPointer"] = "/body/members/relationship/create"
                elif mutation == "collision":
                    doc["operations"]["relationship"] = {}
                elif mutation == "segment":
                    doc["operations"]["relationship/new"] = {}
                resolve(sample)


if __name__ == "__main__":
    unittest.main()
