"""Executable examples for the reference graph draft, independent of Lumen."""

import json
import sqlite3
import unittest
from pathlib import Path
from collections import Counter


def walk(start, edges, names, lower=1, upper=None):
    """Reachable resources after a number of selected single steps."""
    pending = [(start, 0)]
    seen = set()
    result = set()
    while pending:
        node, depth = pending.pop()
        state = (node, depth if upper is not None else min(lower, depth))
        if state in seen:
            continue
        seen.add(state)
        if depth >= lower:
            result.add(node)
        if depth != upper:
            pending.extend(
                (target, depth + 1)
                for source, name, target in edges
                if source == node and name in names
            )
    return result


class Examples(unittest.TestCase):
    def test_type_membership(self):
        # Relational example only. The production query plan needs Dolt tests.
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""
            CREATE TABLE bead_types (id INTEGER PRIMARY KEY, authority TEXT, name TEXT);
            CREATE TABLE bead_type_closure (ancestor_id INTEGER, descendant_id INTEGER,
                depth INTEGER, PRIMARY KEY(ancestor_id, descendant_id));
            CREATE TABLE issues (id TEXT PRIMARY KEY, bead_type_id INTEGER);
            CREATE INDEX by_type ON issues(bead_type_id);
        """)
        for key, authority, name, parent in [
            (1, "A", "ReadyAffecting", None), (2, "A", "HardBlocking", 1),
            (3, "A", "Blocks", 2), (4, "A", "ConditionalBlocks", 2),
            (5, "A", "WaitsFor", 2), (6, "A", "ParentChild", 1),
            (7, "IANA", "image/png", None), (8, None, "image/png", None),
            (9, "B", "Blocks", None),
        ]:
            db.execute("INSERT INTO bead_types VALUES (?, ?, ?)", (key, authority, name))
            db.execute("INSERT INTO bead_type_closure VALUES (?, ?, 0)", (key, key))
            db.execute("""INSERT INTO bead_type_closure
                SELECT ancestor_id, ?, depth + 1 FROM bead_type_closure
                WHERE descendant_id = ?""", (key, parent))
            if key > 2:
                db.execute("INSERT INTO issues VALUES (?, ?)", (str(key), key))
        sql = Path(__file__).with_name("beads-oss.md").read_text().split("```sql\n", 1)[1].split("```")[0]
        for key, expected in [(1, "3456"), (2, "345"), (3, "3"), (7, "7"), (8, "8"), (9, "9")]:
            self.assertEqual({r[0] for r in db.execute(sql, (key,))}, set(expected))
        self.assertEqual(db.execute("SELECT id FROM issues WHERE bead_type_id = 2").fetchall(), [])

    def test_memory_occurrences(self):
        fixture = json.loads(Path(__file__).with_name("memory-storage.json").read_text())
        owners = {row["id"]: row for row in fixture["writes"]}
        rows = []
        for owner, row in owners.items():
            for path in fixture["installedTypes"][row["type"]]["references"]:
                field, *steps = path
                pointer = "/" + field.replace("~", "~0").replace("/", "~1")
                value = row["body"][field]
                if steps:
                    self.assertEqual(steps, ["*"])
                    values = [(f"{pointer}/{i}", ref) for i, ref in enumerate(value)]
                else:
                    values = [(pointer, value)]
                for location, ref in values:
                    rows.append([owner, location, ref.get("scope") or fixture["scope"],
                                 ref["id"], ref.get("rev")])
        self.assertEqual(sorted(rows), fixture["expected"])
        inverse = {o for o, _, scope, target, _ in rows
                   if scope == fixture["scope"] and target == "asof-mem"}
        self.assertEqual(sorted(inverse), fixture["inverseLocalMemory"])

    def test_memory_race_both_serial_orders(self):
        fixture = json.loads(Path(__file__).with_name("memory-storage.json").read_text())
        race = fixture["race"]
        for order in (race["concurrent"], reversed(race["concurrent"])):
            edges = [(a, race["type"], b) for a, b in race["initial"]]
            accepted = 0
            for a, b in order:
                if a not in walk(b, edges, {race["type"]}, lower=0):
                    edges.append((a, race["type"], b))
                    accepted += 1
            self.assertEqual(accepted, race["commits"])
            self.assertEqual(len(edges), race["finalArcCount"])

    def test_projection(self):
        people = {"Alice", "Bob", "Carol", "David"}
        owners = dict(enumerate(["Alice"] * 3 + ["Bob", "Carol"], 1))
        opened = {1, 2, 4}
        inverse = {p: {i for i in owners if owners[i] == p} for p in people}
        self.assertEqual(len(set(owners.values())), 3)
        self.assertEqual({p for p in people if inverse[p] & opened}, {"Alice", "Bob"})
        self.assertEqual({p for p in people if not inverse[p] & opened}, {"Carol", "David"})
        self.assertEqual({i for i, p in owners.items() if len(inverse[p] & opened) > 1},
                         {1, 2, 3})
        bag = [i for p in owners.values() for i in inverse[p]]
        self.assertEqual(Counter(bag), {1: 3, 2: 3, 3: 3, 4: 1, 5: 1})
        self.assertEqual(len(bag), 11)
        self.assertEqual(set(bag), set(owners))
        self.assertEqual(sum(len(inverse[p]) for p in set(owners.values())), 5)

    def test_alternative_each_step(self):
        edges = [("A", "parent", "B"), ("B", "assignee", "C")]
        self.assertEqual(walk("A", edges, {"parent", "assignee"}), {"B", "C"})
        self.assertEqual(walk("A", edges, {"parent"}) |
                         walk("A", edges, {"assignee"}), {"B"})

    def test_depth_and_cycles(self):
        edges = [("A", "blocks", "B"), ("B", "parent", "A")]
        names = {"blocks", "parent"}
        self.assertEqual(walk("A", edges, names, 2, 2), {"A"})
        self.assertEqual(walk("A", edges, names, 3, 3), {"B"})
        self.assertEqual(walk("A", edges, names), {"A", "B"})
        self.assertEqual(walk("A", [], names, 0), {"A"})

    def test_mixed_cycle(self):
        edges = [("A", "blocks", "B"), ("B", "parent", "C")]
        family = {"blocks", "parent", "conditional-blocks"}
        self.assertIn("C", walk("A", edges, family))
        self.assertNotIn("C", walk("A", edges, {"blocks"}))
        self.assertNotIn("C", walk("A", edges, {"parent"}))


if __name__ == "__main__":
    unittest.main()
