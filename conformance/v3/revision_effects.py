"""Report-only #1329 state examples. Run with python3.11 -B conformance/v3/revision_effects.py.

Each input uses a fresh versioned target, no dependents, no idempotency key
and an isolated store. The observer supplies whole reads and durable snapshots.
History is normalized oldest first, with id, rev, prev_rev, op and properties.
The synthetic fixture records an empty receipt list for the fresh unkeyed fixture and a boolean
bystander observation in both snapshots. These comparisons
cannot establish dispatch timing or exclude writes rolled back between reads.
"""
import json
from copy import deepcopy
from itertools import product


def equal(actual, expected, label):
    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)
    if encode(actual) != encode(expected):
        raise ValueError(label)


def cases():
    for op, shape, guarded in product(("update", "preview", "delete"),
                                      ("null", "string", "omit", "stale"), (False, True)):
        if shape != "stale" or guarded:
            yield op, shape, guarded


def check(case, row):
    """Compare one observation to a separately selected case, never its reported verdict."""
    op, shape, guarded = case
    if case not in cases():
        raise ValueError("unknown case")
    seed = row["seed"]
    target, rev = seed["id"]["id"], seed["id"]["rev"]
    if seed["body"]["title"] == "edited":
        raise ValueError("fixture needs a distinct edit")
    if not isinstance(rev, str) or not rev or rev == "different":
        raise ValueError("initial revision")
    before, after = row["before"], row["after"]
    equal(sorted(before), ["history", "other"], "snapshot inputs")
    equal(sorted(after), ["history", "other"], "snapshot outputs")
    for snapshot in (before, after):
        other = snapshot["other"]
        if (not isinstance(other, dict) or other.get("receipts") != []
                or not isinstance(other.get("bystander"), bool)):
            raise ValueError("missing receipt or bystander observation")
    first, = before["history"]
    equal([first["id"], first["rev"], first["op"], first["properties"]["title"]],
          [target, rev, "create", seed["body"]["title"]], "seed read and storage")
    equal(row["pin"], seed, "retained pin")
    equal(row["operation"], "update" if op == "update" else "delete", "operation")
    args = {"target": {"id": target}}
    if shape in ("null", "string"):
        args["target"]["rev"] = None if shape == "null" else rev
    if guarded:
        args["ifRevision"] = "different" if shape == "stale" else rev
    if op == "update":
        args["body"] = {"kind": "merge", "value": {"title": "edited"}}
    else:
        args["dryRun"] = op == "preview"
    equal(row["arguments"], args, "invocation")

    if shape != "omit" or op == "preview":
        equal(after, before, "durable effects")
        equal(row["head"], seed, "current read")
    reply = row["reply"]
    if shape in ("null", "string"):
        equal([row["status"], reply["status"], reply["code"], "outcome" in reply,
               "callId" in reply], [400, 400, "invalid-parameter", False, False], "target refusal")
        return
    result = reply["outcome"]
    if shape == "stale":
        equal([row["status"], result["kind"], result["problem"]["code"]],
              [412, "fault", "revision-mismatch"], "stale guard")
        return
    equal([row["status"], result["kind"]], [200, "success"], "accepted guard control")
    value = result["value"]
    if op == "preview":
        equal(value["affected"], [{"id": target}], "preview identities")
        equal([value["dryRun"], value["cascadeRequired"]], [True, False], "preview")
        return

    equal(after["other"], before["other"], "unrelated effects")
    if len(after["history"]) != 2:
        raise ValueError("missing commit")
    original, change = after["history"]
    equal(original, first, "original stored revision")
    new = change["rev"]
    if not isinstance(new, str) or not new or new == rev:
        raise ValueError("new revision")
    equal([change["id"], change["prev_rev"], change["op"]], [target, rev, op], "history link")
    new_id = {"id": target, "rev": new}
    if op == "update":
        equal(change["properties"], dict(first["properties"], title="edited"), "stored edit")
        equal(value, row["head"], "update readback")
        equal([value["id"], value["body"]["title"]], [new_id, "edited"], "updated identity")
    else:
        equal(change["properties"], None, "tombstone")
        equal(value, {"affected": [new_id], "cascadeRequired": False, "dryRun": False}, "commit")
        equal(row["head"], {"status": 410, "code": "resource-retired"}, "retired read")


def example(case):
    op, shape, guarded = case
    seed = {"id": {"id": "item", "rev": "r1"}, "body": {"title": "original"}}
    first = {"id": "item", "rev": "r1", "op": "create", "properties": {"title": "original"}}
    store = {"history": [first], "other": {"receipts": [], "bystander": False}}
    args = {"target": {"id": "item"}}
    if shape == "null":
        args["target"]["rev"] = None
    if shape == "string":
        args["target"]["rev"] = "r1"
    if guarded:
        args["ifRevision"] = "different" if shape == "stale" else "r1"
    if op == "update":
        args["body"] = {"kind": "merge", "value": {"title": "edited"}}
    else:
        args["dryRun"] = op != "delete"
    row = dict(seed=seed, pin=deepcopy(seed), head=deepcopy(seed), before=store,
               after=deepcopy(store), arguments=args, operation="delete" if op == "preview" else op)
    if shape in ("null", "string"):
        return dict(row, status=400, reply={"status": 400, "code": "invalid-parameter"})
    if shape == "stale":
        return dict(row, status=412, reply={"outcome": {"kind": "fault",
                                                       "problem": {"code": "revision-mismatch"}}})
    if op == "preview":
        value = {"affected": [{"id": "item"}], "cascadeRequired": False, "dryRun": True}
    else:
        identity = {"id": "item", "rev": "r2"}
        body = {"title": "edited"} if op == "update" else None
        row["after"]["history"].append(dict(identity, prev_rev="r1", op=op, properties=body))
        if op == "update":
            value = {"id": identity, "body": deepcopy(body)}
            row["head"] = deepcopy(value)
        else:
            value = {"affected": [identity], "cascadeRequired": False, "dryRun": False}
            row["head"] = {"status": 410, "code": "resource-retired"}
    return dict(row, status=200, reply={"outcome": {"kind": "success", "value": value}})


def challenge(case, row):
    """Keep the original response and reads, change only the observed durable state."""
    bad = deepcopy(row)
    if case[1] != "omit" or case[0] == "preview":
        bad["after"]["history"][0]["properties"]["title"] = "unexpected write"
        expected = "durable effects"
    else:
        bad["after"]["history"].pop()
        expected = "missing commit"
    try:
        check(case, bad)
    except ValueError as error:
        if str(error) != expected:
            raise
        return
    raise AssertionError("storage mutation escaped")


def missing_observations():
    # Two equally incomplete snapshots cannot demonstrate unchanged storage.
    case = ("update", "null", True)
    for incomplete in (None, {}, {"receipts": [None], "bystander": False},
                       {"receipts": ["unexpected"], "bystander": False}, {"receipts": []}, {"bystander": False},
                       {"receipts": None, "bystander": False}, {"receipts": [], "bystander": 0}):
        row = example(case)
        for side in ("before", "after"):
            row[side]["other"] = deepcopy(incomplete)
        try:
            check(case, row)
        except ValueError as error:
            if str(error) != "missing receipt or bystander observation":
                raise
        else:
            raise AssertionError("incomplete observations escaped")


if __name__ == "__main__":
    missing_observations()
    for item in cases():
        sample = example(item)
        check(item, sample)
        challenge(item, sample)
    print(f"{len(list(cases()))} synthetic state cases and matching storage mutations passed")
