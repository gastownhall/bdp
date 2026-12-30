"""Offline RC8.1.3 contrasts for #1449 and #1475. No service or generated output required.

Run python3.11 -B conformance/v3/service/witness/test_call_retirement.py with service dependencies.
The effect rows normalize independently observed pins, selected implementation,
appends and current state for a fresh permanent versioned ID per case.
"""
import re
import sys
import unittest
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "issue"))
from safe_call import call_refusal
from revision_effects import check, equal, example

SRC = HERE.parents[1] / "specs/src"
PROTOCOL = (SRC / "protocol.lumen.md").read_text()
CORE = (SRC / "packages/core/core.lumen.md").read_text()
OLD = "0.2.3-rc.8.1.2"
NEW = "0.2.3-rc.8.1.3"
MOUNTS = ("/", "/v-bdp/")
SPECIAL = ("types", "operations", "revisions", "changes", "export", "import", "invoke")
RETIRED = {OLD: "resource-erased", NEW: "resource-retired"}
CODES = {401: "unauthenticated", 403: "forbidden", 404: "resource-not-found",
         405: "method-not-allowed", 409: "identity-taken", 412: "revision-mismatch",
         501: "capability-not-supported"}


def problem(version, status):
    if version not in RETIRED:
        raise ValueError("unsupported fixture version")
    code = RETIRED[version] if status == 410 else CODES[status]
    return status, code, "never" if status in (405, 501) else "after-state-change"


def verify_refusal(version, mount, target, method, expected, observed):
    """One application attempt. Allow is the list of observed field values."""
    status, methods = expected
    equal(observed["attempts"], [[method, mount + target + "/-/call"]], "route or retry")
    equal(observed["problem"], problem(version, status), "Problem")
    equal(observed["effects"], {"dispatch": 0, "frames": 0, "receipts": 0}, "dispatch")
    if status == 404:
        equal(observed["allow"], [], "endpoint disclosure")
    if status == 405:
        if not isinstance(observed["allow"], list):
            raise ValueError("Allow fields")
        if not methods:
            if version != OLD:
                raise ValueError("no endpoint")
            equal(observed["allow"], [""], "historical empty Allow")
        else:
            tokens = [s.strip() for field in observed["allow"] for s in field.split(",")]
            equal(sorted(tokens), sorted(methods), "Allow")


def refusal(mount, name, method, status, allow=(), version=NEW):
    return dict(attempts=[[method, mount + name + "/-/call"]], problem=problem(version, status),
                effects=dict(dispatch=0, frames=0, receipts=0), allow=list(allow))


# A normalized committed history includes full immutable rows, not just revision counts.
IDENTITY = {"id": "x", "createdAt": "2026-01-01T00:00:00Z"}
LIVE = {**IDENTITY, "rev": "r1", "body": {"old": True}, "metadata": {"old": True}, "type": "Old"}
TOMB = {**IDENTITY, "rev": "t", "body": None, "retired": True, "previousRevision": "r1"}
FRESH = {**IDENTITY, "rev": "r3", "previousRevision": "t", "type": "New", "body": {"n": 0},
         "inception": "revive"}


def request(action):
    # Normalized operands. Each case starts from a different disposable fixture.
    if action == "create-exact":
        return "create", {"type": "New", "requestedId": {"kind": "exact", "value": "x"}}
    if action == "import-replace":
        return "import", {"conflict": "replace"}
    args = {"target": {"id": "x"}}
    if action == "delete":
        return "delete", dict(args, dryRun=False)
    if action.startswith("upsert"):
        args.update(upsert=True, type="New")
    if action in ("upsert-stale", "update-stale", "upsert-both"):
        args["ifRevision"] = "r1"
    if action == "upsert-tomb":
        args["ifRevision"] = "t"
    if action in ("upsert-predicate", "upsert-both"):
        args["precondition"] = [{"kind": "has", "field": ["body", "old"]}]
    if action == "upsert-ifAbsent":
        args["ifAbsent"] = True
    return "update", args


def decision(op, args, reusable=False):
    if op == "create":
        return 200 if reusable else 409
    if op == "import":
        equal(args, {"conflict": "replace"}, "current replace")
        return 200
    if not args.get("upsert") or "precondition" in args:
        return 410
    if "ifRevision" in args and args["ifRevision"] != TOMB["rev"]:
        return 412
    return 200


def image(action):
    if action == "import-replace":
        return dict(FRESH, inception="import")
    return FRESH


def verify_write(mount, action, row):
    op, args = request(action)
    status = decision(op, args)
    equal(row["mount"], mount, "mount")
    equal(row["attempts"], [(op, args)], "guard removal or retry")
    equal(row["events"], [("created", image(action))] if status == 200 else [], "event")
    equal(row["before"], [LIVE, TOMB], "prior state")
    equal(row["pins"], [LIVE, TOMB], "retained pins")
    equal(row["history"], [LIVE, TOMB] + ([image(action)] if status == 200 else []), "history")
    equal(row["head"], image(action) if status == 200 else problem(NEW, 410), "current")
    equal(row["result"], 200 if status == 200 else problem(NEW, status), "settlement")
    if action != "import-replace":
        equal(row["internal"], ["New.create"] if status == 200 else [], "type dispatch")


class CallRetirement(unittest.TestCase):
    def test_source(self):
        for v, root in [(OLD, HERE / "client/fixtures/rc812/specs/src"), (NEW, SRC)]:
            wire = (root / "packages/core/wire.lumen.md").read_text()
            codes = re.search(r"^type ProblemCode is (.+)$", wire, re.M)[1]
            self.assertEqual([x for x in RETIRED.values() if f'"{x}"' in codes], [RETIRED[v]])
        self.assertNotIn("resource-erased", CORE + PROTOCOL)
        self.assertIn("| resource-retired | 410 | after-state-change |", PROTOCOL)
        self.assertIn("| cursor-expired | 410 | never |", PROTOCOL)
        self.assertIn("404 `resource-not-found` for both GET and POST", PROTOCOL)
        self.assertNotIn("empty `Allow` at the Call suffix", PROTOCOL)
        self.assertIn("| Create with exact ID | Create | 409 `identity-taken` | 409 `identity-taken` |", CORE)
        self.assertIn("| Update with upsert | Create | Edit | Revive |", CORE)
        self.assertIn("| Retired | Stop on conflict | Skip this record | Request revival |", PROTOCOL)

    def test_no_endpoint(self):
        for mount, target, method in product(MOUNTS, ("note", *SPECIAL), ("GET", "POST")):
            name = "moved/" + target
            expected = call_refusal("authorized", True, "live", (), method)
            self.assertEqual(expected, (404, ()))
            row = refusal(mount, name, method, 404)
            verify_refusal(NEW, mount, name, method, expected, row)
            old = refusal(mount, name, method, 405, [""], OLD)
            verify_refusal(OLD, mount, name, method, (405, ()), old)
            with self.assertRaises(ValueError):
                verify_refusal(OLD, mount, name, method, (405, ()), row)
            for bad in (old, dict(row, attempts=row["attempts"] + [["POST", mount + "other/-/call"]]),
                        dict(row, effects=dict(dispatch=1, frames=1, receipts=1))):
                with self.assertRaises(ValueError):
                    verify_refusal(NEW, mount, name, method, expected, bad)

    def test_order(self):
        for mount, method, methods in product(MOUNTS, ("GET", "POST"), ((), ("POST",))):
            for access, capability, state, status in [
                ("challenge", False, "retired", 401), ("deny", False, "live", 403),
                ("conceal", False, "retired", 404), ("conceal", True, "live", 404),
                ("conceal", True, "retired", 404), ("authorized", False, "retired", 501),
                ("authorized", False, "live", 501), ("authorized", True, "missing", 404),
                ("authorized", True, "retired", 410),
            ]:
                expected = call_refusal(access, capability, state, methods, method)
                self.assertEqual(expected, (status, ()))
                verify_refusal(NEW, mount, "x", method, expected, refusal(mount, "x", method, status))

                if access == "conceal":
                    with self.assertRaises(ValueError):
                        verify_refusal(NEW, mount, "x", method, expected,
                                       refusal(mount, "x", method, status, ["POST"]))

    def test_method(self):
        for mount in MOUNTS:
            # Callable namesake under another authority. No implicit Core classification.
            expected = call_refusal("authorized", True, "live", ("POST",), "GET")
            self.assertEqual(expected, (405, ("POST",)))
            self.assertIsNone(call_refusal("authorized", True, "live", ("POST",), "POST"))
            both = call_refusal("authorized", True, "live", ("GET", "POST"), "PUT")
            self.assertEqual(both, (405, ("GET", "POST")))
            verify_refusal(NEW, mount, "safe", "PUT", both,
                           refusal(mount, "safe", "PUT", 405, ["POST,GET"]))
            for allow in [["POST"], [], [""], ["GET"], ["GET, POST"]]:
                args = NEW, mount, "other/invoke", "GET", expected, refusal(mount, "other/invoke", "GET", 405, allow)
                if allow == ["POST"]:
                    verify_refusal(*args)
                else:
                    with self.assertRaises(ValueError):
                        verify_refusal(*args)

    def test_retired_read(self):
        case = ("delete", "omit", True)
        sample = example(case)
        check(case, sample)
        for mount, version in product(MOUNTS, (OLD, NEW)):
            self.assertEqual(problem(version, 410)[2], "after-state-change")
            for spelling in RETIRED.values():
                actual = (410, spelling, "after-state-change")
                if spelling == RETIRED[version]:
                    equal(actual, problem(version, 410), mount)
                else:
                    with self.assertRaises(ValueError):
                        equal(actual, problem(version, 410), mount)
            with self.assertRaises(ValueError):
                equal((410, "cursor-expired", "never"), problem(version, 410), mount)
            if version == NEW:
                with self.assertRaises(ValueError):
                    check(case, dict(sample, head=dict(status=410, code=RETIRED[OLD])))

    def test_write_matrix(self):
        for mount in MOUNTS:
            for action, status in [("create-exact", 409), ("delete", 410), ("update", 410),
                                   ("update-stale", 410), ("upsert-predicate", 410), ("upsert-both", 410),
                                   ("upsert-stale", 412), ("upsert", 200), ("upsert-tomb", 200),
                                   ("upsert-ifAbsent", 200), ("import-replace", 200)]:
                row = dict(mount=mount, attempts=[request(action)], before=[LIVE, TOMB], pins=[LIVE, TOMB],
                           history=[LIVE, TOMB], head=problem(NEW, 410), internal=[], events=[])
                if status == 200:
                    row.update(result=200, head=image(action), history=[LIVE, TOMB, image(action)],
                               events=[("created", image(action))])
                    if action.startswith("upsert"):
                        row["internal"] = ["New.create"]
                else:
                    row["result"] = problem(NEW,status)
                verify_write(mount, action, row)
                if status == 200:
                    fresh = image(action)
                    other = "revive" if action == "import-replace" else "import"
                    for bad in (dict(fresh, inception=other), dict(fresh, previousRevision="r1"),
                                dict(fresh, createdAt="2026-02-01T00:00:00Z"), dict(fresh, id="y")):
                        with self.assertRaises(ValueError):
                            verify_write(mount, action, dict(row, head=bad, history=[LIVE, TOMB, bad],
                                                            events=[("created", bad)]))
                    for events in ([("updated", fresh)], [("created", fresh)] * 2):
                        with self.assertRaises(ValueError):
                            verify_write(mount, action, dict(row, events=events))
                if action in ("upsert-stale", "upsert-tomb"):
                    with self.assertRaises(ValueError):
                        verify_write(mount, action, dict(row, attempts=[request("upsert")]))
                for change in (dict(history=[LIVE]), dict(pins=[FRESH, TOMB]), dict(head=LIVE),
                               dict(internal=["Old.update"]) if action != "import-replace" else dict(result=409),
                               dict(events=[("updated", FRESH)]),
                               dict(attempts=[request(action), request("upsert")]), dict(result=problem(NEW, 404))):
                    with self.assertRaises(ValueError):
                        verify_write(mount, action, dict(row, **change))

    def test_released_reusable(self):
        for mount in MOUNTS:
            # Unversioned, released identity. No old pins and no revival context.
            op, args = request("create-exact")
            expected = [mount, op, decision(op, args, reusable=True), "create", {"id": "x"}]
            equal([mount, "create", 200, "create", {"id": "x"}], expected, "fresh allocation")
            for bad in (409, "revive", {"id": "x", "rev": "t"}):
                row = expected.copy()
                row[{int: 2, str: 3, dict: 4}[type(bad)]] = bad
                with self.assertRaises(ValueError):
                    equal(row, expected, "released identity")


if __name__ == "__main__":
    unittest.main()
