"""Bounded #1335 and #1344 controls on one fresh permanent, versioned record.

The observer supplies ordered exchanges, the negotiated version, the installed
Delete address, trusted installation and a comparison of independent durable snapshots per write
(resources, links, frames and receipts). The final four reads follow a service
reopen. Bare refusal and unchanged durable state cannot rule out a transient
lookup or a rolled-back dispatch. CI uses synthetic observations only.
"""
from copy import deepcopy
import json
from urllib.parse import quote
import unittest


OLD = "0.2.3-rc.8.1.2"
NEW = "0.2.3-rc.8.1.3"
RETIRED = {OLD: "resource-erased", NEW: "resource-retired"}
CAPABILITY = "capability-not-supported"


def same(actual, expected, label):
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError(label)


def verify(rows, wire, mount, delete):
    """Single closed Bin fixture with optional capacity and no dependent records."""
    # Trusted installation, complete inventory, scoped endpoints and durable
    # snapshot comparison come from the observer. Validate this specific trace.
    sequence = iter(rows)

    def take(name, suffix, status=200, args=None, *, bare=False, mutation=False):
        same(next(sequence, None), name, "missing, repeated or reordered exchange")
        row = rows[name]
        same(row["wire"], wire, name)
        path = suffix if args is None else suffix + "/-/call"
        same(row["path"], mount + path, name)
        same(row["method"], "GET" if args is None else "POST", name)
        same(row["status"], status, name)
        same(row["media"], "application/problem+json" if bare else "application/json", name)
        body = row["body"]
        if args is not None:
            same(row["arguments"], args, name)
            same(row["unchanged"], not mutation, name)
            if not bare:
                if not body.get("callId") or not body.get("cause"):
                    raise ValueError(name)
                outcome = body["outcome"]
                same(outcome["kind"], "success" if status == 200 else "fault", name)
                return outcome["value" if status == 200 else "problem"]
        if bare and {"callId", "cause", "outcome", "transaction"} & body.keys():
            raise ValueError(name)
        return body

    def problem(value, status, code):
        same([value["status"], value["code"], value["retry"]],
             [status, code, "never" if status == 501 else "after-state-change"], code)

    inventory = take("inventory", "-/operations")
    item, = [op for op in inventory if op["id"]["id"] == delete]
    same(take("delete", delete), item, "Delete point")
    same(item["body"]["memberName"], "delete", "member")
    same(item["body"]["limits"]["ifAffected"], False, "unsupported membership guard")
    same(item["body"]["limits"]["ifRevision"], True, "revision guard")
    same(item["body"]["limits"]["precondition"], False, "unsupported predicate")

    old = {"rack": "A", "capacity": 9}
    first = take("create", "sys/packages/core/create", args={
        "requestedId": {"kind": "exact", "value": "z"}, "type": "Bin", "body": old},
        mutation=True)
    same(first["body"], old, "creation")
    same(first["id"]["id"], "z", "target")
    rev = first["id"]["rev"]
    for prefix, dry in (("preview", True), ("commit", False)):
        args = {"target": {"id": "z"}, "dryRun": dry}
        guarded = dict(args, ifRevision=rev)
        for case, key, pin in (("valid", "z", rev), ("stale", "z", "stale"),
                               ("missing", "missing", rev)):
            supplied = dict(args, ifRevision=pin, target={"id": key}, ifAffected="opaque")
            problem(take(prefix + "-" + case, delete, 501, supplied, bare=True), 501, CAPABILITY)
        predicate = dict(args, precondition=[{"kind": "has", "field": ["type"]}])
        problem(take(prefix + "-predicate", delete, 501, predicate, bare=True), 501, CAPABILITY)
        problem(take(prefix + "-revision", delete, 412, dict(args, ifRevision="stale")),
                412, "revision-mismatch")
        result = take(prefix, delete, args=guarded, mutation=not dry)
        same(result["dryRun"], dry, prefix)
        same(result["cascadeRequired"], False, prefix)
        if "affectedToken" in result:
            raise ValueError(prefix)
        if dry:
            same(result["affected"], [{"id": "z"}], prefix)
    affected, = result["affected"]
    same(affected["id"], "z", "retired target")
    tomb = affected["rev"]
    problem(take("retired", "z", 410, bare=True), 410, RETIRED[wire])
    prior = "z?revision=" + quote(rev, safe="")
    retired = "z?revision=" + quote(tomb, safe="")
    same(take("old", prior), first, "retained creation")
    deleted = take("tomb", retired)
    same(deleted["id"], affected, "tombstone")
    same([deleted["retired"], deleted["body"]], [True, None], "tombstone")

    update = "sys/packages/core/update"
    fresh = {"rack": "B"}
    args = dict(target={"id": "z"}, type="Bin", upsert=True, ifRevision=rev,
                body={"kind": "merge", "value": fresh})
    problem(take("plain", update, 410, dict(args, upsert=False)), 410, RETIRED[wire])
    problem(take("stale", update, 412, args), 412, "revision-mismatch")
    live = take("revive", update, args=dict(args, ifRevision=tomb), mutation=True)
    same([live["body"], live["createdAt"], live["id"]["id"]],
         [fresh, first["createdAt"], "z"], "revival")
    for image in (first, deleted, live):
        same([image.get("type"), image.get("authority")],
             ["Bin", "urn:example:warehouse"], "retained envelope")
    if len({rev, tomb, live["id"]["rev"]}) != 3:
        raise ValueError("distinct revisions")
    same(live["provenance"]["inception"], "revive", "new inception")
    same(live["provenance"]["previousRevision"], tomb, "previous revision")
    same(take("live", "z"), live, "current")
    history = [first, deleted, live]
    same(take("history", "z/-/revisions"), history, "retained history")
    same(take("reopen", "z"), live, "reopened current")
    same(take("prior", prior), first, "reopened prior")
    same(take("deleted", retired), deleted, "reopened tombstone")
    same(take("revisions", "z/-/revisions"), history, "reopened history")
    same(list(sequence), [], "extra exchanges")


DELETE = "sys/packages/core/delete"


def example(mount, wire):
    """Model an independent, unpaged trace with abbreviated JSON bodies."""
    rows = {}
    descriptor = {"id": {"id": DELETE}, "body": {"memberName": "delete", "limits": {
        "ifRevision": True, "ifAffected": False, "precondition": False}}}
    target = {"id": "z"}
    seed = {"id": dict(target, rev="v1"), "body": {"rack": "A", "capacity": 9},
            "createdAt": "2026-01-01T00:00:00Z"}
    tomb = {"id": dict(target, rev="v2"), "retired": True, "body": None}
    new = {"id": dict(target, rev="v3"), "body": {"rack": "B"}, "createdAt": seed["createdAt"],
           "provenance": {"inception": "revive", "previousRevision": "v2"}}

    for image in (seed, tomb, new):
        image.update(type="Bin", authority="urn:example:warehouse")

    def observation(name, path, body, args=None, code=200):
        method = "GET" if args is None else "POST"
        bare = code == 501 or name == "retired"
        if code != 200:
            body = {"status": code, "code": body,
                    "retry": "never" if code == 501 else "after-state-change"}
        if method == "POST":
            path += "/-/call"
            if not bare:
                result = ({"kind": "success", "value": body} if code == 200
                          else {"kind": "fault", "problem": body})
                body = {"callId": name, "cause": name, "outcome": result}
        rows[name] = deepcopy(dict(method=method, path=mount + path, status=code, arguments=args,
                                   wire=wire, body=body, unchanged=name not in {"create", "commit", "revive"},
                                   media="application/problem+json" if bare else "application/json"))

    observation("inventory", "-/operations", [descriptor])
    observation("delete", DELETE, descriptor)
    observation("create", "sys/packages/core/create", seed, {
        "type": "Bin", "requestedId": {"kind": "exact", "value": "z"}, "body": seed["body"]})
    for dry, prefix, affected in [(True, "preview", target), (False, "commit", tomb["id"])]:
        args = dict(target=target, dryRun=dry)
        token = dict(args, ifAffected="opaque", ifRevision="v1")
        observation(prefix + "-valid", DELETE, CAPABILITY, token, 501)
        observation(prefix + "-stale", DELETE, CAPABILITY, dict(token, ifRevision="stale"), 501)
        observation(prefix + "-missing", DELETE, CAPABILITY, dict(token, target={"id": "missing"}), 501)
        observation(prefix + "-predicate", DELETE, CAPABILITY,
                    dict(args, precondition=[{"kind": "has", "field": ["type"]}]), 501)
        observation(prefix + "-revision", DELETE, "revision-mismatch", dict(args, ifRevision="stale"), 412)
        observation(prefix, DELETE, dict(dryRun=dry, cascadeRequired=False, affected=[affected]),
                    dict(args, ifRevision="v1"))
    observation("retired", "z", RETIRED[wire], code=410)
    observation("old", "z?revision=v1", seed)
    observation("tomb", "z?revision=v2", tomb)
    edit = {"target": target, "upsert": True, "type": "Bin", "ifRevision": "v1",
            "body": {"kind": "merge", "value": {"rack": "B"}}}
    update = "sys/packages/core/update"
    observation("plain", update, RETIRED[wire], dict(edit, upsert=False), 410)
    observation("stale", update, "revision-mismatch", edit, 412)
    observation("revive", update, new, dict(edit, ifRevision="v2"))
    observation("live", "z", new)
    observation("history", "z/-/revisions", [seed, tomb, new])
    observation("reopen", "z", new)
    observation("prior", "z?revision=v1", seed)
    observation("deleted", "z?revision=v2", tomb)
    observation("revisions", "z/-/revisions", [seed, tomb, new])
    return rows


class GuardRevival(unittest.TestCase):
    def test_supported_revision_unsupported_membership(self):
        for mount in ("/", "/v-bdp/"):
            for wire in RETIRED:
                rows = example(mount, wire)
                verify(rows, wire, mount, DELETE)
                for name in ("preview", "commit"):
                    for suffix in ("-valid", "-stale", "-missing", "-predicate", "-revision"):
                        for patch in ({"unchanged": False}, {"status": 404}, {"arguments": {}}):
                            key = name + suffix
                            with self.subTest(key=key, patch=patch), self.assertRaises(ValueError):
                                verify({**rows, key: {**rows[key], **patch}}, wire, mount, DELETE)
                for limits in ({}, {"ifAffected": 0}, {"ifAffected": True}):
                    forged = deepcopy(rows)
                    for op in (forged["inventory"]["body"][0], forged["delete"]["body"]):
                        op["body"]["limits"].pop("ifAffected")
                        op["body"]["limits"].update(limits)
                    with self.assertRaises((KeyError, ValueError)):
                        verify(forged, wire, mount, DELETE)
                for key, path, value in [
                    ("delete", ["body", "body", "limits", "ifAffected"], 0),
                    ("preview-valid", ["body", "callId"], "dispatched"),
                    ("preview", ["body", "outcome", "value", "affectedToken"], "token"),
                    ("preview", ["unchanged"], False),
                    ("commit-stale", ["body", "retry"], "after-state-change"),
                    ("commit", ["path"], "/alternate/-/call"),
                ]:
                    self.reject(rows, wire, mount, key, path, value)

    def reject(self, rows, wire, mount, key, path, value):
        changed = deepcopy(rows)
        obj = changed[key]
        for field in path[:-1]:
            obj = obj[field]
        obj[path[-1]] = value
        with self.subTest(key=key, path=path), self.assertRaises(ValueError):
            verify(changed, wire, mount, DELETE)

    def test_guarded_revival_and_reopen(self):
        for mount in ("/", "/v-bdp/"):
            for wire, other in ((OLD, NEW), (NEW, OLD)):
                rows = example(mount, wire)
                verify(rows, wire, mount, DELETE)
                for key, path, value in [
                    ("stale", ["status"], 410), ("stale", ["unchanged"], False),
                    ("plain", ["body", "outcome", "problem", "code"], RETIRED[other]),
                    ("revive", ["arguments", "ifRevision"], "v1"),
                    ("revive", ["body", "outcome", "value", "body", "capacity"], 9),
                    ("revive", ["body", "outcome", "value", "provenance", "inception"], "create"),
                    ("reopen", ["body", "createdAt"], "other"), ("prior", ["body"], {}),
                    ("tomb", ["body", "type"], None), ("tomb", ["body", "authority"], "foreign"),
                    ("tomb", ["body", "body"], {}), ("deleted", ["body", "retired"], False),
                    ("revisions", ["body"], []),
                ]:
                    self.reject(rows, wire, mount, key, path, value)


if __name__ == "__main__":
    unittest.main()
