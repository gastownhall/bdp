import json
import shutil
import tempfile
import unittest
from pathlib import Path

from check_memory_graph import check
from rc7 import ROOT, build


def ref(name):
    return {"id": name}


class Graph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build(ROOT, memory=True)
        cls.members = json.loads(cls.files["memory.members.json"])
        cls.authority = cls.members[0]["body"]["packageAuthority"]

    def row(self, key, kind="Requirement", **fields):
        return {"authority": self.authority, "type": kind, "id": ref(key), "body": {"body": "", **fields}}

    def test_declared_graphs(self):
        self.assertEqual(check(self.members, []),
                         {("Memory", "supersededBy"), ("Constraint", "subrequirementOf")})

    def test_independent_graphs_and_mutual_requirements(self):
        check(self.members, [
            self.row("a", supersededBy=ref("b"), requirements=[ref("b")]),
            self.row("b", subrequirementOf=ref("a"), requirements=[ref("a")]),
            self.row("c", supersededBy=ref("b")),
        ])

    def test_self_requirement(self):
        with self.assertRaisesRegex(ValueError, "self-link"):
            check(self.members, [self.row("a", requirements=[ref("a")])])

    def test_cycles_across_subtypes(self):
        for field in ("supersededBy", "subrequirementOf"):
            for size in (1, 2, 3, 2000):
                rows = [self.row(str(i), "Policy" if i % 2 else "Scenario",
                                 **{field: ref(str((i + 1) % size))}) for i in range(size)]
                with self.subTest(field=field, size=size), self.assertRaisesRegex(ValueError, "cycle"):
                    check(self.members, rows)
                del rows[-1]["body"][field]
                check(self.members, rows)

    def test_unverified_hops(self):
        for target in (ref("missing"), dict(ref("b"), scope="https://other.example"), dict(ref("b"), rev="1")):
            with self.assertRaises(ValueError):
                check(self.members, [self.row("a", supersededBy=target), self.row("b")])

    def test_compact_bindings(self):
        from copy import deepcopy

        for field in ("subjectTo", "requirements"):
            for invalid in ([ref("missing")], [ref("b")], [ref("c"), ref("c")]):
                with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                    check(self.members, [self.row("a", **{field: invalid}),
                                         self.row("b", "Memory"), self.row("c")])
        # A citation is traversable but does not restrict retirement.
        check(self.members, [self.row("a", references=[ref("retired")])])
        members = deepcopy(self.members)
        memory = next(m["body"] for m in members if m["body"].get("memberName") == "Memory")
        prop = next(p for p in memory["bodySchema"]["properties"] if p["name"] == "supersededBy")
        prop["type"]["relationship"]["authority"] = "urn:other"
        with self.assertRaisesRegex(ValueError, "invalid graph declaration"):
            check(members, [])

    def test_bad_annotations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "specs/src", root / "specs/src")
            source = root / "specs/src/packages/memory/rc7/memory.lumen.md"
            text = source.read_text()
            for field in ("body: Markdown", "computed current: ref<Memory>"):
                source.write_text(text.replace(field, "---extern.bdp.acyclic: true\n  " + field, 1))
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "invalid extern.bdp.acyclic"):
                    build(root, memory=True)
            for value in ('"true"', "false", "null"):
                source.write_text(text.replace("acyclic: true", "acyclic: " + value, 1))
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid extern.bdp.acyclic"):
                    build(root, memory=True)


if __name__ == "__main__":
    unittest.main()
