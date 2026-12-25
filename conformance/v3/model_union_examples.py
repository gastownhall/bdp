"""Finite activation examples for Model [relationship-union]."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Role:
    family: str
    acyclic: bool = True
    retirement: str = "restrict"


PARENT = Role("urn:example:tree#Parent")


def activate(installed, arms):
    # Each arm in this example accepts every local ID under one literal
    # tag (None for bare IDs). Roles are already resolved through aliases.
    policies = {}
    for tag, role in arms:
        if role and role.retirement != "restrict":
            raise ValueError("unsupported retirement")
        if tag in policies and policies[tag] != role:
            raise ValueError("ambiguous occurrence")
        policies[tag] = role
    installed["node"] = policies


def effects(installed, tag):
    # A -> B is proposed with an existing managed B -> A.
    role = installed["node"][tag]
    cycle = role == PARENT and role.acyclic
    # Separately, try retiring B with only the proposed A -> B present.
    restricted = role is not None and role.retirement == "restrict"
    return cycle, restricted


class UnionTests(unittest.TestCase):
    def test_refusal_preserves_binding(self):
        for other, reason in [(None, "ambiguous occurrence"),
                              (Role("urn:example:other#Parent"), "ambiguous occurrence"),
                              (replace(PARENT, acyclic=False), "ambiguous occurrence"),
                              # Invalid even alone under the current vocabulary.
                              (replace(PARENT, retirement="cascade"), "unsupported retirement")]:
            pair = [(None, PARENT), (None, other)]
            for arms in (pair, pair[::-1]):
                installed = {"node": {"old": PARENT}}
                with self.assertRaisesRegex(ValueError, reason):
                    activate(installed, arms)
                self.assertEqual(installed, {"node": {"old": PARENT}})

    def test_disjoint_and_equivalent(self):
        pair = [("citation", None), ("parent", PARENT)]
        for arms in (pair, pair[::-1]):
            installed = {}
            activate(installed, arms)
            self.assertEqual(effects(installed, "citation"), (False, False))
            self.assertEqual(effects(installed, "parent"), (True, True))
            activate(installed, [(None, PARENT), (None, replace(PARENT))])
            self.assertEqual(installed["node"], {None: PARENT})
            self.assertEqual(effects(installed, None), (True, True))


if __name__ == "__main__":
    unittest.main()
