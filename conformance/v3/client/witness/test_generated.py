"""Deterministic public-contract and fixture controls."""

import unittest

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from . import reflected
from .catalog import catalog
from .contract import FLOOR, VERSION, paired, select
from .core_peer import Core, vectors
from .generated import TYPES, generate, validator
from .qualify import inventory


class Fixtures(unittest.TestCase):
    def test_floor(self):
        self.assertEqual(select([FLOOR]), FLOOR)

    def test_newer(self):
        self.assertEqual(select(["0.2.3-rc.8.1.10"]), "0.2.3-rc.8.1.10")

    def test_bad_version(self):
        for headers in [[VERSION, VERSION], ["0.2.3-rc.8.1.0"], ["0.2.3-rc.08.1.1"], [""]]:
            with self.assertRaises(ValueError):
                select(headers)

    def test_catalog(self):
        for version in [FLOOR, VERSION]:
            rows = catalog(version)
            self.assertEqual(len(rows), 26)
            for row in rows.values():
                self.assertEqual(row["authority"], paired(reflected.MODEL, version))
                if version == FLOOR:
                    import json
                    from jsonschema import Draft202012Validator
                    from pathlib import Path
                    path = Path(__file__).resolve().parents[1] / "fixtures/rc812/specs/generated/combined/set1.schema.json"
                    schema = json.loads(path.read_bytes())
                    Draft202012Validator(schema).evolve(schema=schema["$defs"]["model." + row["type"]]).validate(row["body"])
                else:
                    validator("model." + row["type"]).validate(row["body"])

    def test_inventory(self):
        ids = inventory(812, "full")["ids"]
        self.assertEqual(ids, sorted(set(ids)))
        root = {x.split("/", 1)[1] for x in ids if x.startswith("0-root/")}
        self.assertEqual(sum(x.startswith("reflection.") for x in root), 41)
        self.assertEqual(len(ids), 2 * len(root))
        self.assertTrue(all("0-mounted/" + x in ids for x in root))

    def test_seed(self):
        self.assertEqual(generate(812), generate(812))
        self.assertNotEqual(generate(811)[1], generate(812)[1])
        self.assertEqual(inventory(811, "full")["ids"], inventory(812, "full")["ids"])

    def test_types(self):
        _, ops, cases = generate(8)
        for label in TYPES:
            for suffix in ["typed", "literal", "missing", "help"]:
                self.assertIn(label + "." + suffix, {c.name for c in cases})
        self.assertEqual(len(ops), len({row["id"]["id"] for row in ops}))

    def test_profiles(self):
        cases = list(vectors(1))
        self.assertEqual({c.profile for c in cases}, {c.profile for c in cases if c.exit == 0})

    def fixture(self, label):
        peer = Core("/", VERSION, 812)
        peer.prepare(next(c for c in vectors(812) if c.name == "core-vector." + label))
        return peer

    def test_alias(self):
        s = self.fixture("list.type3")
        packages = {p["body"]["name"]: p["body"] for p in s.packages}
        self.assertEqual(packages["n"]["members"]["review/Note"], {"id": "opaque/17"})
        self.assertEqual(packages["n"]["members"], packages["second"]["members"])
        for row in s.types:
            validator("model.BeadType").validate(row["body"])

    def test_filter_hints(self):
        for label, flag in [("list.hint", "count"), ("list.hinted", "priority-at-least")]:
            peer = self.fixture(label)
            props = [p for t in peer.types for p in t["body"]["bodySchema"].get("properties", [])]
            self.assertTrue(
                any(
                    f["flag"] == flag
                    for p in props
                    for f in p.get("metadata", {}).get("extern.cli", {}).get("filters", [])
                )
            )

    def test_moved(self):
        peer = self.fixture("call.list.fields")
        core = next(p for p in peer.packages if p["body"]["name"] == "core")
        self.assertEqual(core["body"]["members"]["list"], {"id": "actions/list"})
        self.assertNotEqual(core["id"], catalog()["sys/packages/core"]["id"])

    def test_disabled_list_does_not_disable_show(self):
        for prefix in ("", "core."):
            for i in range(3):
                rows = {c.name: c for c in vectors(812)}
                base = "core-vector." + prefix
                self.assertEqual(rows[base + "list.disabled" + str(i)].exit, 1)
                self.assertEqual(rows[base + "show.independent" + str(i)].exit, 0)

    def test_fault_code_and_retry(self):
        peer = self.fixture("list.refused")
        peer.case = next(c for c in vectors(812) if c.name == "core-vector.list.refused")
        code, reply = peer.answer("list", peer.case.arguments, False)
        problem = reply["outcome"]["problem"]
        self.assertEqual(
            (code, problem["code"], problem["retry"]), (403, "forbidden", "after-state-change")
        )

    def test_retirement(self):
        peer = self.fixture("delete.commit")
        for suffix in ["guard0", "changed", "commit"]:
            c = next(c for c in vectors(812) if c.name == "core-vector.delete." + suffix)
            peer.prepare(c)
            peer.case = c
            status, result = peer.answer("delete", c.arguments, False)
            self.assertEqual(status, c.status)
            self.assertEqual(peer.effects, ["item", "child"] if suffix == "commit" else [])


if __name__ == "__main__":
    unittest.main()
