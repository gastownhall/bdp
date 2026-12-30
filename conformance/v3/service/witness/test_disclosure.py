"""#1465 offline contrasts. Fixed public projections, not provider evidence.

Compare like-for-like requests with fixed correlation, time and framing.
Each state observation is private and compared only with its own baseline.
"""
import json
import unittest
from copy import deepcopy
from itertools import product


def image(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def response(status, **body):
    return dict(status=status, headers=[["Cache-Control", "no-store"]], body=body)


def changes(log, after, visible, last=None):
    # One retained epoch. last models an already validated SSE checkpoint.
    position = after if last is None else last
    return response(200, events=[dict(ordinal=n, subject=name) for n, name in log
                                 if n > position and name in visible])


def create(state, allowed):
    if not allowed:
        return response(403, code="forbidden")
    if state['head'] is not None:
        return response(409, code="identity-taken")
    state["head"] = "r1"
    state["history"].append("r1")
    state["events"].append(1)
    return response(200, created=True)


def delete(state, disclose, permitted, preview, consent, saved=None, guard=None):
    # Links are surviving restrictions. The separate cascade has one dependent.
    if state.get("links"):
        return response(409, code="referential-integrity")
    if not disclose or not permitted:
        return response(403, code="forbidden")
    if saved is not None:
        return saved
    if preview:
        return response(200, affected=["target", "child"], cascadeRequired=True,
                        affectedToken="token")
    if guard is not None and guard != "token":
        return response(412, code="precondition-failed")
    if not consent:
        return response(409, code="referential-integrity")
    state["heads"] = []
    state["events"].extend([3, 4])
    state["history"].extend(["tombstone-t", "tombstone-c"])
    return response(200, affected=["target", "child"])


class Disclosure(unittest.TestCase):
    def unchanged(self, observed, expected, before, after):
        self.assertEqual(image(observed), image(expected))
        self.assertEqual(image(before), image(after))

    def test_sparse_resume(self):
        left = [(2, "a"), (7, "b"), (13, "c")]
        right = [(2, "a"), (4, "private"), (7, "b"), (13, "c")]
        for log in (left, right):
            for checkpoint in (2, 4, 6):
                for args in ((checkpoint, None), (0, checkpoint)):
                    after, last = args
                    hidden = changes(log, after, {"a", "c"}, last)
                    self.assertEqual(hidden, response(200, events=[
                        dict(ordinal=13, subject="c")]))
                    restored = changes(log, after, {"a", "b", "c"}, last)
                    self.assertEqual(restored, response(200, events=[
                        dict(ordinal=7, subject="b"), dict(ordinal=13, subject="c")]))
            self.assertEqual(changes(log, 0, {"a", "b", "c"}, 13),
                             response(200, events=[]))

    def test_allocation(self):
        for occupant in (None, "live", "concealed", "permanent tombstone"):
            state = dict(history=[occupant], head=occupant, events=[])
            before = deepcopy(state)
            self.unchanged(create(state, False), response(403, code="forbidden"),
                           before, state)
            if occupant is not None:
                self.unchanged(create(state, True), response(409, code="identity-taken"),
                               before, state)
        state = dict(head=None, history=[], events=[])
        self.assertEqual(create(state, True), response(200, created=True))
        self.assertEqual(state, dict(head="r1", history=["r1"], events=[1]))

    def test_restriction(self):
        for links, preview, consent in product(
                (["visible"], ["private"], ["visible", "private"]),
                (False, True), (False, True)):
            state = dict(links=links, heads=["target"], history=["r1"], events=[1])
            before = deepcopy(state)
            self.unchanged(delete(state, True, True, preview, consent),
                           response(409, code="referential-integrity"), before, state)

    def test_revoke_and_replay(self):
        live = dict(heads=["target", "child"], events=[1, 2], history=["r1", "r2"])
        state = deepcopy(live)
        preview = delete(state, True, True, True, False)
        self.unchanged(preview, response(200, affected=["target", "child"],
                                         cascadeRequired=True, affectedToken="token"),
                       live, state)
        token = preview["body"]["affectedToken"]
        self.unchanged(delete(state, True, True, True, False, preview), preview, live, state)
        self.unchanged(delete(state, True, True, False, True, guard="wrong"),
                       response(412, code="precondition-failed"), live, state)
        committed = delete(state, True, True, False, True, guard=token)
        self.assertEqual(committed, response(200, affected=["target", "child"]))
        retired = deepcopy(state)
        self.assertEqual(retired["events"], [1, 2, 3, 4])
        self.unchanged(delete(state, True, True, False, True, committed, token),
                       committed, retired, state)
        for rights in ((True, False), (False, True), (False, False)):
            attempts = [(dry, consent, None) for dry, consent in product((False, True), repeat=2)]
            attempts.extend([(True, False, preview), (False, True, committed)])
            for dry, consent, saved in attempts:
                state = deepcopy(retired if saved is committed else live)
                state["receipt"] = deepcopy(saved)
                before = deepcopy(state)
                observed = delete(state, *rights, dry, consent, state["receipt"],
                                  None if dry else token)
                self.unchanged(observed, response(403, code="forbidden"), before, state)

    def test_detect_disclosure_and_effects(self):
        public = response(403, code="forbidden")
        state = dict(heads=["target"], history=["r1"], events=[1], receipt=None)
        for field, value in (("affected", []), ("count", 0), ("cascadeRequired", False),
                             ("affectedToken", "token"), ("hiddenCount", 1),
                             ("detail", "a hidden blocker exists")):
            leak = deepcopy(public)
            leak["body"][field] = value
            with self.assertRaises(AssertionError):
                self.unchanged(leak, public, state, state)
        for header in ("Location", "Link", "ETag", "BDP-Call-Id"):
            leak = deepcopy(public)
            leak["headers"].append([header, "private"])
            with self.assertRaises(AssertionError):
                self.unchanged(leak, public, state, state)
        for field in state:
            with self.assertRaises(AssertionError):
                self.unchanged(public, public, state, {**state, field: True})


if __name__ == "__main__":
    unittest.main()
