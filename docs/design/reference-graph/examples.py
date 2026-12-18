"""Executable examples for the reference graph draft, independent of Lumen."""

import unittest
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
