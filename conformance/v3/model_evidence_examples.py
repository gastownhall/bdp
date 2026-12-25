"""Offline expression examples. Inputs are verified facts for one read point."""
import unittest


A = "urn:example:work"
BUG, TICKET, NOTE = [(A, name) for name in ("Bug", "Ticket", "Note")]
TEST = {"kind": "isType", "match": "is-a", "type": {"type": "Ticket"}}
NOT = {"kind": "not", "expr": TEST}
SKIP = {"kind": "any", "of": [{"kind": "literal", "value": True}, NOT]}
BINDINGS = {BUG, TICKET, NOTE}
PARENTS = {BUG: {TICKET}, TICKET: {None}, NOTE: {None}}


def evaluate(expr, subject, parents, bindings=BINDINGS):
    # This fragment uses only single-segment shorthand and Boolean literals.
    def bind(node):
        kind = node["kind"]
        if kind == "literal":
            return lambda: node["value"]
        if kind == "not":
            child = bind(node["expr"])
            return lambda: not child()
        if kind == "any":
            children = [bind(child) for child in node["of"]]
            return lambda: any(child() for child in children)
        if kind != "isType" or bindings is None:
            raise ValueError("missing inventory")
        matches = [key for key in bindings if key[1] == node["type"]["type"]]
        if len(matches) != 1:
            raise ValueError("unresolved operand")
        target, = matches

        def check():
            current = subject
            seen = set()
            while current is not None:
                if current not in bindings or current in seen:
                    raise ValueError("unverified identity")
                if current == target:
                    return True
                if node["match"] == "exact":
                    return False
                seen.add(current)
                facts = parents.get(current, set())
                if len(facts) != 1:
                    raise ValueError("insufficient or conflicting ancestry")
                current, = facts
            if not seen:
                raise ValueError("missing subject")
            return False
        return check

    return bind(expr)()


class Evidence(unittest.TestCase):
    def test_decisions(self):
        self.assertTrue(evaluate(TEST, BUG, PARENTS))
        self.assertFalse(evaluate(TEST, NOTE, PARENTS))
        self.assertTrue(evaluate(NOT, NOTE, PARENTS))
        self.assertFalse(evaluate(TEST | {"match": "exact"}, BUG, {}))

    def test_not_cannot_grant(self):
        for parents in ({}, {BUG: {NOTE}}, {BUG: {TICKET, NOTE}}, {BUG: {BUG}}):
            for expr in (TEST, NOT):
                with self.assertRaises(ValueError):
                    evaluate(expr, BUG, parents)
        with self.assertRaises(ValueError):
            evaluate(NOT, ("urn:wrong", "Bug"), PARENTS)

    def test_bind_before_short_circuit(self):
        self.assertTrue(evaluate(SKIP, BUG, {}))
        for inventory in (None, {BUG}, BINDINGS | {("urn:another", "Ticket")}):
            with self.assertRaises(ValueError):
                evaluate(SKIP, BUG, {}, inventory)


if __name__ == "__main__":
    unittest.main()
