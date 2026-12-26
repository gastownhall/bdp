"""Offline RC8 [relationship] and [write-delete] examples for #1272.

Run python3 conformance/v3/restrict.py. The scope is versioned. No registered
cascade, membership token or link removal on Delete is installed here.
"""
from copy import deepcopy
from itertools import product

from jsonschema import Draft202012Validator

from combined_gate import HERE, INDEX, ROOT, need, reviewed_index
from stored_records import payload, same


def fixture():
    # The two fields store identical compact values. Only peer is managed.
    return {
        "target": [{"rev": "t1", "body": {"title": "keep"}}],
        "first": [{"rev": "a1", "body": {"peer": {"id": "target"}}}],
        "private": [{"rev": "b1", "body": {"peer": {"id": "target"}}}],
        "reader": [{"rev": "c1", "body": {"citation": {"id": "target"}}}],
    }


def edit(history, owner, actor, linked):
    # This fixture allows the caller to edit first but not private.
    if actor != {"first": "caller", "private": "other"}[owner]:
        return "denied"
    rows = history[owner]
    rev = rows[-1]["rev"][0] + str(len(rows) + 1)
    rows.append({"rev": rev, "body": {"peer": {"id": "target"}} if linked else {}})
    return rev


def remove(history, args):
    # Target deletion is authorized. Validation sees even the owners
    # outside the caller's view, without returning those owners' IDs.
    target = args["target"]["id"]
    if history[target][-1]["rev"] != args["ifRevision"]:
        return 412, "revision-mismatch"
    for key, rows in history.items():
        if key != target and rows[-1]["body"].get("peer") == args["target"]:
            return 409, "referential-integrity"
    ref = dict(args["target"])
    if not args["dryRun"]:
        history[target].append({"rev": "t2", "retired": True})
        ref["rev"] = "t2"
    return 200, {"affected": [ref], "cascadeRequired": False, "dryRun": args["dryRun"]}


def exercise():
    index, _ = reviewed_index(HERE / "combined-identities.json", INDEX, graph=True)
    _, _, defs = payload(ROOT / "specs/generated/combined", index["manifest"], "issue")
    validator = Draft202012Validator({"$defs": defs})

    def check_schema(name, value):
        validator.evolve(schema=defs["core.delete." + name]).validate(value)

    for cascade, returning in product((False, True), ("private", "first")):
        state = fixture()

        def attempt(preview, blocked):
            args = dict(target={"id": "target"}, ifRevision="t1", cascade=cascade, dryRun=preview)
            check_schema("arguments", args)
            before = deepcopy(state)
            actual = remove(state, args)
            if blocked:
                same(list(actual), [409, "referential-integrity"], "no disclosure or implicit cascade")
            else:
                ref = {"id": "target"} if preview else {"id": "target", "rev": "t2"}
                expected = dict(affected=[ref], dryRun=preview, cascadeRequired=False)
                same(list(actual), [200, expected], "target alone")
                check_schema("success", actual[1])
                if not preview:
                    before["target"].append({"rev": "t2", "retired": True})
            same(state, before, "whole history including citation and both owners")

        def refused():
            for preview in (True, False):
                attempt(preview, blocked=True)

        refused()
        need(edit(state, "first", "caller", False) == "a2", "first removal")
        expected = fixture()
        expected["first"].append({"rev": "a2", "body": {}})
        same(state, expected, "first only")
        need(edit(state, "private", "caller", False) == "denied", "unauthorized owner edit")
        same(state, expected, "denied edit")
        refused()
        need(edit(state, "private", "other", False) == "b2", "last removal")
        expected["private"].append({"rev": "b2", "body": {}})
        same(state, expected, "both explicitly removed")
        attempt(True, blocked=False)

        # A new link wins after preview. The target's own guard still matches.
        actor, prefix = ("other", "b") if returning == "private" else ("caller", "a")
        need(edit(state, returning, actor, True) == prefix + "3", "new incoming link")
        expected[returning].append({"rev": prefix + "3", "body": {"peer": {"id": "target"}}})
        same(state, expected, "winner before commit")
        attempt(False, blocked=True)
        need(edit(state, returning, actor, False) == prefix + "4", "remove winner")
        expected[returning].append({"rev": prefix + "4", "body": {}})
        same(state, expected, "prior revisions retained")
        attempt(True, blocked=False)
        attempt(False, blocked=False)


if __name__ == "__main__":
    exercise()
    print("Verified surviving owners, explicit edits, commit recheck and ordinary citation")
