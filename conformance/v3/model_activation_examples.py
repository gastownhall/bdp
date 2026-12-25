"""Offline examples for [package-resolution] and [package-activation].

Inputs are preselected versions and trusted facts. No range grammar,
authority allocation algorithm or transfer encoding is implied.
"""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Selection:
    alias: str
    version: str
    authority: str
    imports: tuple = ()


@dataclass(frozen=True)
class Binding:
    publication: str
    installed: str
    imports: tuple
    signature: str = "run(n: integer)"
    ceiling: int = 10


def activate(scope, candidate, allowed, evidence, implementations):
    shared, = candidate.imports
    if shared.version not in allowed or not shared.authority:
        raise ValueError("unsatisfied dependency")
    if evidence.get(candidate.installed) != (candidate.publication, candidate.imports):
        raise ValueError("unverified closure")
    if candidate not in implementations:
        raise ValueError("unsupported behavior")
    scope["active"] = candidate


class Installation(unittest.TestCase):
    def setUp(self):
        leaf = Selection("leaf", "1.0.0", "urn:leaf:1")
        self.a = Binding("urn:published", "urn:installed:a",
                         (Selection("shared", "1.0.0", "urn:shared:a", (leaf,)),))
        self.b = replace(self.a, installed="urn:installed:b", imports=(
            Selection("shared", "1.1.0", "urn:shared:b",
                      (Selection("leaf", "1.1.0", "urn:leaf:2"),)),))
        self.allowed = {"1.0.0", "1.1.0"}
        self.evidence = {x.installed: (x.publication, x.imports) for x in (self.a, self.b)}
        self.handlers = {self.a: lambda n: n + 1, self.b: lambda n: n + 1}

    def test_two_scopes_and_replay(self):
        first, second = {}, {}
        for scope, binding in [(first, self.a), (second, self.b)]:
            activate(scope, binding, self.allowed, self.evidence, self.handlers)
        self.assertEqual(first["active"].publication, second["active"].publication)
        self.assertNotEqual(first["active"].installed, second["active"].installed)
        historical = first["active"]
        remounted = {}
        activate(remounted, historical, self.allowed | {"1.2.0"}, self.evidence, self.handlers)
        self.assertEqual(remounted["active"].imports[0].imports[0].authority, "urn:leaf:1")
        self.assertEqual(remounted, first)

    def test_exact_existing_identity(self):
        pinned = replace(self.a, installed=self.a.publication)
        scope = {}
        activate(scope, pinned, {"1.0.0"},
                 {pinned.installed: (pinned.publication, pinned.imports)},
                 {pinned: self.handlers[self.a]})
        self.assertEqual(scope["active"].installed, pinned.publication)

    def test_exact_and_refusals(self):
        scope = {}
        exact = {"1.0.0"}
        activate(scope, self.a, exact, self.evidence, self.handlers)
        changed = replace(self.a.imports[0], imports=self.b.imports[0].imports)
        for candidate, allowed, evidence in [
            (self.b, exact, self.evidence),
            (self.b, self.allowed, {}),
            (replace(self.b, installed=self.a.installed), self.allowed, self.evidence),
            (replace(self.a, imports=(changed,)), exact, self.evidence),
            (replace(self.a, imports=()), exact, self.evidence),
        ]:
            # Even an available handler cannot excuse missing resolution evidence.
            handlers = self.handlers | {candidate: self.handlers[self.b]}
            with self.assertRaises(ValueError):
                activate(scope, candidate, allowed, evidence, handlers)
            self.assertEqual(scope, {"active": self.a})

    def test_definition_is_not_implementation(self):
        document = "Run a batch. Preserve this published algorithm verbatim."
        archive = {self.a.publication: document}
        scope = {}
        self.assertNotIn("active", scope)
        activate(scope, self.a, self.allowed, self.evidence, self.handlers)
        wider = replace(self.b, ceiling=100)
        self.assertEqual(wider.signature, self.b.signature)
        with self.assertRaisesRegex(ValueError, "unsupported behavior"):
            activate(scope, wider, self.allowed, self.evidence, self.handlers)
        self.assertEqual(scope, {"active": self.a})
        active = scope["active"]
        self.assertEqual(self.handlers[active](2), 3)
        self.assertEqual(archive[active.publication], document)
        self.assertNotIn("handler", vars(active))


if __name__ == "__main__":
    unittest.main()
