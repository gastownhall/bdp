"""Opt-in Core write-upsert checks on fresh candidate 0 Task and Memory stores."""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

from jsonschema import Draft202012Validator

from beads import Intrinsic, asserted_actor, connect_http, handle_termination
from candidate_admission import INDEX, SET1, VERSION, profile
from grade import grade, loads, need
from graph_profile import read, resolve_members
from identities import ROOT, reviewed_index
from run import digest

OPS = {f"core/{v}": v for v in ("create", "update", "delete")}
TYPES = {"issue": "Task", "memory": "Memory"}
FORMAT = "candidate-0-typed-upsert-v1"


def pin(rows):
    return dict(
        format=FORMAT,
        version=VERSION,
        index=INDEX,
        set1=SET1,
        corpus=digest(json.dumps(rows, sort_keys=True).encode()),
    )


CONFLICTS = ("implicit", "disabled", "condition", "empty", "revision")


def cases():
    for pkg, member in TYPES.items():
        for state in ("fresh", "deleted", "live"):
            live = state == "live"
            for i, variant in enumerate(
                (
                    "body",
                    "metadata",
                    "untyped",
                    *(("false",) if live else CONFLICTS[:2]),
                    *CONFLICTS[2:],
                    "occupied" if live else "create",
                )
            ):
                name = f"{pkg}-{state}-{variant}"
                target = {"id": f"demo-up-{pkg[0]}-{state}-{i}"}
                typ = f"{pkg}/{member}"
                body = {"body": "abc"} if pkg == "memory" else {"status": "open", "priority": 2}
                fresh = dict(body, title="new")
                seed = dict(
                    type=typ,
                    body=dict(body, title="old"),
                    requestedId=dict(kind="exact", value=target["id"]),
                    metadata={"old": "yes"},
                )
                edit = dict(
                    type=typ,
                    target=target,
                    upsert=True,
                    body=dict(kind="merge", value=fresh),
                    metadata=dict(kind="merge", value={"stamp": name}),
                )
                if not live or variant in (*CONFLICTS, "occupied"):
                    edit["ifAbsent"] = True
                if variant == "body":
                    op = (
                        dict(op="replace", path="/title", value="new")
                        if live
                        else dict(op="add", path="", value=fresh)
                    )
                    edit["body"] = dict(kind="jsonpatch", operations=[op])
                elif variant == "metadata":
                    edit["metadata"] = dict(
                        kind="jsonpatch",
                        operations=[dict(op="add", path="/stamp", value=name)],
                    )
                elif variant == "untyped":
                    del edit["type"]
                elif variant == "implicit":
                    del edit["upsert"]
                elif variant == "disabled":
                    edit["upsert"] = False
                elif variant == "false":
                    edit["ifAbsent"] = False
                elif variant == "condition":
                    edit["precondition"] = [
                        dict(
                            kind="compare",
                            field=["body", "title"],
                            op="eq",
                            value="old",
                        )
                    ]
                elif variant == "empty":
                    edit["precondition"] = []
                elif variant == "revision":
                    edit["ifRevision"] = "r1"
                expect = (
                    {"bare": "invalid-parameter"}
                    if variant in CONFLICTS
                    else (
                        {"refuse": "precondition-failed"}
                        if variant == "occupied"
                        else (
                            {"refuse": None}
                            if not live and variant != "create"
                            else {"value": {"body": fresh}}
                        )
                    )
                )
                yield dict(
                    id=name,
                    rule="write-upsert",
                    state=state,
                    seed=seed,
                    edit=edit,
                    expect=expect,
                )


def preflight(rows, root, get, owners, defs):
    def discover(path, schema):
        obj = read(get(path), schema)
        validator = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/core." + schema})
        error = next(validator.iter_errors(obj), None)
        need(error is None, f"invalid {schema}")
        return obj

    service = discover(Intrinsic.ROOT, "ServiceDescriptor")
    need(service["version"] == VERSION, "unexpected candidate version")
    need(
        service["links"]["serviceMeta"] == root + "-/capabilities",
        "wrong mounted capabilities link",
    )
    caps = discover(Intrinsic.CAPABILITIES, "Capabilities")
    need(
        {"show", "call", "operations", "types"} <= caps["basis"].keys(),
        "missing required capability",
    )
    profile = caps["scope"]
    pair = (profile["idModel"], profile["revisionModel"])
    need(
        pair in (("permanent", "versioned"), ("reusable", "unversioned")),
        "unsupported ID profile",
    )
    # This fixture requires exact installed addresses for the two type arguments.
    types = read(get(Intrinsic.TYPES), "types")
    need(isinstance(types, list), "expected type inventory")
    for package, member in TYPES.items():
        path = f"sys/packages/{package}/{member}"
        matches = [
            r
            for r in types
            if r["id"]["id"] == path
            or (
                r["body"].get("memberName") == member
                and r["body"].get("packageAuthority") == owners[package]
            )
        ]
        need(len(matches) == 1, f"missing or ambiguous {member}")
        row = matches[0]
        need(
            row["id"].get("scope") is None
            and row["id"]["id"] == path
            and row["type"] == "BeadType"
            and row["authority"] == owners["model"]
            and row["body"]["memberName"] == member
            and row["body"]["packageAuthority"] == owners[package],
            f"wrong {member} binding",
        )
        exact(read(get(path), path), row, f"{member} descriptor mismatch")
    inventory = get(Intrinsic.OPERATIONS)
    bindings = resolve_members(inventory, get, OPS, owners)
    need(bindings.keys() == OPS.keys(), "missing Core installation")
    for path in bindings.values():
        body = next(d["body"] for d in inventory["body"] if d["id"]["id"] == path)
        names = [a["name"] for a in body["signature"]["parameters"]]
        required = {
            "create": set(rows[0]["seed"]),
            "delete": {"target", "cascade", "dryRun"},
            "update": set().union(*(r["edit"] for r in rows)),
        }
        need(
            len(names) == len(set(names)) and required[body["memberName"]] <= set(names),
            "incomplete signature",
        )
        if body["memberName"] == "update":
            need(body.get("limitsFor") == "0.2.3", "unverified limits")
            limits = body.get("limits")
            need(
                limits is None
                or isinstance(limits, dict)
                and all(
                    limits.get(k, True) is True for k in ("upsert", "ifAbsent", "precondition")
                ),
                "unsupported guard",
            )
    return bindings, pair[0] == "permanent"


def exact(a, b, why):
    need(json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True), why)


def exercise(row, permanent, exchange, owners):
    state = row["state"]
    seed = row["seed"]
    pkg, member = seed["type"].split("/")
    edit = dict(row["edit"])
    target = edit["target"]
    key = target["id"]

    def get(label, rev=None):
        return exchange(label, key, None, rev)

    def call(label, op, args):
        return exchange(label, "core/" + op, args, None)

    def verify(label, response, want):
        grade({"op": label, "expect": want}, response, {})

    def whole(response, body, metadata):
        grade(
            {
                "get": key,
                "expect": {
                    "value": {
                        "id": target,
                        "type": member,
                        "authority": owners[pkg],
                        "body": body,
                    }
                },
            },
            response,
            {},
        )
        obj = response["body"]
        exact(obj["metadata"], metadata, "metadata mismatch")
        if permanent:
            rev = obj["id"]["rev"]
            need(isinstance(rev, str) and rev, "missing revision")
        else:
            need("rev" not in obj["id"], "unexpected revision")
        return obj

    def gone(response, status):
        grade({"get": key, "expect": {"missing": status}}, response, {})
        need(
            response["body"]["code"]
            == ("resource-erased" if status == 410 else "resource-not-found"),
            "wrong missing code",
        )
        if status == 410:
            rev = response["body"]["revision"]
            need(isinstance(rev, str) and rev, "missing tombstone revision")
            return rev

    oldrev = None
    if state != "fresh":
        created = call("seed", "create", seed)
        initial = get("initial")
        old = whole(initial, seed["body"], seed["metadata"])
        verify("create", created, {"value": {"id": target}})
        exact(created["body"]["outcome"]["value"], old, "seed receipt")
        if permanent:
            oldrev = old["id"]["rev"]
            need(old["provenance"]["inception"] == "create", "initial inception")
            if "ifRevision" in edit:
                edit["ifRevision"] = oldrev
    if state == "deleted":
        deleted = call("retire", "delete", dict(target=target, cascade=False, dryRun=False))
        verify(
            "delete",
            deleted,
            {"value": dict(dryRun=False, cascadeRequired=False, affected=[target])},
        )
    before = get("before")
    previous = oldrev
    if state == "live":
        exact(before, initial, "setup drift")
    else:
        status = 410 if permanent and state == "deleted" else 404
        previous = gone(before, status)
        if state == "deleted":
            affected = deleted["body"]["outcome"]["value"]["affected"][0]
            need(affected.get("rev") == previous, "retirement identity")
            if permanent:
                need(previous != oldrev, "missing retirement transition")
    reply = call("upsert", "update", edit)
    after = get("after")
    if oldrev:
        exact(get("pin", oldrev), initial, "old revision changed")
    verify("update", reply, row["expect"])
    if "value" not in row["expect"]:
        if state == "live":
            exact(after, before, "refusal changed state")
        else:
            need(gone(after, status) == previous, "refusal changed tombstone")
        return
    metadata = {"stamp": row["id"]}
    if state == "live":
        metadata.update(seed["metadata"])
    obj = whole(after, row["expect"]["value"]["body"], metadata)
    exact(reply["body"]["outcome"]["value"], obj, "receipt differs from GET")
    if permanent:
        provenance = obj["provenance"]
        need(
            provenance["inception"] == ("revive" if state == "deleted" else "create"),
            "period inception",
        )
        if previous:
            need(
                obj["id"]["rev"] not in (oldrev, previous)
                and provenance["previousRevision"] == previous,
                "broken revision chain",
            )
            need(obj.get("createdAt") == old.get("createdAt"), "createdAt drift")


def run(data, request=None):
    owners, defs = profile()
    rows = list(cases())
    live = request is not None
    root = data["root"]
    need(
        re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/(?:[a-zA-Z0-9_-]+/)*", root),
        "expected disposable loopback root",
    )
    need(re.fullmatch("[0-9a-f]{64}", data["providerSha256"]), "invalid provider digest")
    need(data["adapter"] in ("pg", "bd"), "unknown adapter")
    if live:
        need(request.root == root, "unexpected mount")
        data.update(pin(rows), discovery={}, observations={})
    for k, v in pin(rows).items():
        exact(data[k], v, k)

    discovery = data["discovery"]
    consumed = set()

    def get(path):
        # Separate intrinsic routes from ordinary IDs, even with identical spelling.
        key = ("route:" if isinstance(path, Intrinsic) else "id:") + str(path)
        consumed.add(key)
        if live:
            discovery[key] = request(path)
        return discovery[key]

    bindings, permanent = preflight(rows, root, get, owners, defs)
    need(consumed == discovery.keys(), "unexpected discovery evidence")
    obs = data["observations"]
    need(live or obs.keys() == {r["id"] for r in rows}, "case inventory mismatch")
    failed = {}
    keys = set()
    for row in rows:
        name = row["id"]
        if live:
            obs[name] = {}
        trace = obs[name]
        used = set()

        def exchange(label, path, args, rev):
            used.add(label)
            address = bindings[path] if args is not None else path
            descriptor = dict(path=address, arguments=args, revision=rev)
            context = {}
            if args is not None:
                context = asserted_actor({"actor": "alice"})
                if data["adapter"] == "pg":
                    key = (
                        str(uuid4())
                        if live
                        else trace[label]["request"]["context"]["idempotencyKey"]
                    )
                    need(
                        isinstance(key, str) and key and key not in keys,
                        "missing or reused key",
                    )
                    keys.add(key)
                    context["idempotencyKey"] = key
            descriptor["context"] = context
            if live:
                response = (
                    request(address, args, **context)
                    if args is not None
                    else request(address, revision=rev)
                )
                trace[label] = dict(request=descriptor, response=response)
            exact(trace[label]["request"], descriptor, "wire request changed")
            return trace[label]["response"]

        try:
            exercise(row, permanent, exchange, owners)
            need(used == trace.keys(), "unexpected observations")
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            failed[name] = str(exc)
    return {
        **pin(rows),
        "providerSha256": data["providerSha256"],
        "adapter": data["adapter"],
        "scope": "permanent/versioned" if permanent else "reusable/unversioned",
        "passed": len(rows) - len(failed),
        "failures": failed,
        "cases": len(rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for name in ("bd", "pg", "grade"):
        group.add_argument("--" + name, type=Path)
    group.add_argument("--export", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.bd or args.pg
    if bool(binary) != bool(args.save):
        parser.error("use --save only with a disposable provider executable")
    if args.export:
        profile()
        rows = list(cases())
        print(json.dumps({**pin(rows), "scenarios": rows}, indent=2))
        return 0
    if binary:
        if args.bd:
            index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", INDEX)
            need(
                os.environ.get("V3_ISSUE_SHA256") == index["manifest"]
                and os.environ.get("V3_ISSUE_SNAPSHOT"),
                "set both reviewed Issue snapshot variables",
            )
        data = dict(
            providerSha256=digest(binary.read_bytes()),
            adapter="bd" if args.bd else "pg",
        )

        def capture(request, out):
            data["root"] = request.root
            try:
                return run(data, request)
            finally:
                json.dump(data, out, allow_nan=False)

        with args.save.open("x") as out:
            if args.bd:
                sys.path.insert(0, str(ROOT / "conformance/v3/service"))
                from witness.five import disposable

                with disposable(str(binary.resolve()), issue_snapshot=True) as (
                    _,
                    _,
                    _,
                    port,
                ):
                    result = capture(connect_http(port), out)
            else:
                from postgres import disposable

                with disposable(binary.resolve()) as request:
                    result = capture(request, out)
    else:
        result = run(loads(args.grade.read_bytes()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(bool(result["failures"]))


if __name__ == "__main__":
    handle_termination()
    try:
        raise SystemExit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
    ) as exc:
        raise SystemExit(f"candidate upsert: {exc}")
