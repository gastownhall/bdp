"""Opt-in Core write admission probes on fresh disposable Issue stores only."""

import argparse
import json
import re
import sys
from pathlib import Path

from beads import Intrinsic, asserted_actor, connect_http, handle_termination
from grade import check_problem, loads, need
from graph_profile import read, resolve
from run import digest, pin

JSON = "application/json"
OPS = {"core/" + name: name for name in ("create", "update", "delete")}
VALID = {"Content-Type": JSON, "Accept": JSON}


def cases():
    # Protocol §3.2 and call-format-selection. No request or response sequence.
    offers = [
        ("good", JSON, JSON),
        ("missing", None, JSON),
        ("text", "text/plain", JSON),
        ("jsonl", "application/jsonl", JSON),
        ("both", "text/plain", "image/png"),
        ("bothmissing", None, "image/png"),
        ("bothjsonl", "application/jsonl", "image/png"),
        ("image", JSON, "image/png"),
        ("zero", JSON, "*/*;q=0"),
        ("sse", JSON, "text/event-stream"),
    ]
    for op, verb in OPS.items():
        for name, content, accept in offers:
            key = verb + "-" + name
            rid = "demo-media-" + key
            target = {"id": rid}
            seed = dict(
                type="issue/Task",
                requestedId=dict(kind="exact", value=rid),
                body=dict(title="before", priority=2, status="open"),
            )
            args = {
                "create": seed,
                "update": dict(target=target, body=dict(kind="merge", value=dict(title="after"))),
                "delete": dict(target=target, dryRun=False, cascade=False),
            }
            headers = {"Accept": accept}
            if content is not None:
                headers["Content-Type"] = content
            yield dict(
                id=key, op=op, rid=rid, headers=headers, seed=seed, arguments=args[verb],
                expected=415 if content != JSON else 406 if accept != JSON else 200,
            )


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def problem(response, status, code):
    body = response["body"]
    need(response["status"] == status, f"expected HTTP {status}, got {response['status']}")
    need(response["media"] == "application/problem+json", "expected bare Problem")
    check_problem(body, status)
    need(body["code"] == code and not {"outcome", "callId"} & body.keys(), "wrong Problem")


def committed(row, response, after, versioned, seed=False):
    reply = read(response, "write")
    outcome = reply["outcome"]
    for key in ("callId", "cause"):
        need(isinstance(reply[key], str) and reply[key], f"missing {key}")
    need(outcome["kind"] == "success", "expected success")
    value = outcome["value"]
    if not seed and row["op"] == "core/delete":
        need(value["dryRun"] is False and value["cascadeRequired"] is False, "not committed")
        ref, = value["affected"]
        if versioned:
            problem(after, 410, "resource-erased")
        else:
            problem(after, 404, "resource-not-found")
    else:
        need(same(value, read(after, row["rid"])), "receipt differs from GET")
        ref = value["id"]
        title = "after" if not seed and row["op"] == "core/update" else "before"
        need(value["body"]["title"] == title, "unexpected title")
    need(ref["id"] == row["rid"] and ref.get("scope") is None, "wrong effect target")
    revision = ref.get("rev")
    if versioned:
        need(isinstance(revision, str) and revision, "missing revision")
    else:
        need(revision is None, "unexpected revision")


def trial(row, versioned, paths, exchange):
    rid = row["rid"]

    def post(op, args, headers, **query):
        return exchange(
            paths[op], args, media_headers=headers, **query, **asserted_actor({"actor": "alice"})
        )

    rev = None
    if row["op"] != "core/create":
        seed = post("core/create", row["seed"], VALID)
        before = exchange(rid)
        committed(row, seed, before, versioned, seed=True)
        rev = before["body"]["id"].get("rev")
    else:
        before = exchange(rid)
        problem(before, 404, "resource-not-found")

    def check_pin():
        if rev:
            need(same(exchange(rid, revision=rev), before), "prior pin changed")

    check_pin()
    query = {"call_query": row["query"]} if row.get("query") else {}
    resp = post(row["op"], row["arguments"], row["headers"], **query)
    after = exchange(rid)
    check_pin()
    expected = row["expected"]
    if expected != 200:
        # Stop on any changed state. Never repeat a possibly committed write.
        need(same(before, after), f"state changed on expected {expected}, HTTP {resp['status']}")
        if query:
            problem(resp, expected, {400: "invalid-parameter", 415: "unsupported-media-type"}[expected])
            return
        need(resp["status"] in (406, 415), "unexpected admission result")
        control = post(row["op"], row["arguments"], VALID)
        final = exchange(rid)
        check_pin()
        committed(row, control, final, versioned)
        problem(resp, expected, {415: "unsupported-media-type", 406: "not-acceptable"}[expected])
    else:
        committed(row, resp, after, versioned)
        final = after
    if rev and row["op"] == "core/update":
        need(final["body"]["id"]["rev"] != rev, "edit retained previous revision")


def run(data, request=None):
    rows = list(cases())

    def bootstrap(get):
        scope = read(get("sys/capabilities"), "capabilities")["body"]["scope"]
        return scope, resolve

    return execute(data, request, rows, pin(rows), bootstrap)


def execute(data, request, rows, lock, bootstrap):
    need(re.fullmatch("[a-f0-9]{64}", data["providerSha256"]), "invalid provider digest")
    if request is None:
        need(set(data["traces"]) == {"discovery", *(row["id"] for row in rows)}, "case drift")
    else:
        data["traces"] = {}
    for k, value in lock.items():
        need(data[k] == value, f"changed {k}")

    def trace(name, fn):
        records = data["traces"].setdefault(name, [])
        pos = 0

        def exchange(path, args=None, **kw):
            nonlocal pos
            sent = [path, args, kw]
            if request is not None:
                records.append([sent, request(path, args, **kw)])
            need(pos < len(records), f"short trace at {name}/{pos}")
            original, answer = records[pos]
            need(same(sent, original), f"changed input at {name}/{pos}")
            pos += 1
            return answer

        try:
            return fn(exchange)
        finally:
            need(pos == len(records), f"extra trace at {name}/{pos}")

    def discovery(get):
        scope, resolver = bootstrap(get)
        profile = (scope["idModel"], scope["revisionModel"])
        need(profile in (("permanent", "versioned"), ("reusable", "unversioned")), "unsupported scope")
        inventory = get(Intrinsic.OPERATIONS)
        paths = resolver(inventory, get, OPS)
        need(paths.keys() == OPS.keys(), "missing Core writes")
        descriptors = {r["id"]["id"]: r["body"] for r in inventory["body"]}
        for op, address in paths.items():
            body = descriptors[address]
            names = [p["name"] for p in body["signature"]["parameters"]]
            need(len(set(names)) == len(names), f"duplicate parameters on {op}")
            need(body.get("atomic") is True, f"non-atomic {op}")
            for row in rows:
                if row["op"] == op:
                    need(row["arguments"].keys() <= set(names), f"incomplete {op}")
        return profile[1] == "versioned", paths

    versioned, paths = trace("discovery", discovery)
    failures = {}
    for row in rows:
        try:
            trace(row["id"], lambda exchange: trial(row, versioned, paths, exchange))
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            failures[row["id"]] = str(exc)
    return dict(
        **lock, providerSha256=data["providerSha256"], versioned=versioned,
        cases=len(rows), passed=len(rows) - len(failures), failures=failures,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for key in ("bd", "pg", "grade"):
        group.add_argument("--" + key, type=Path)
    group.add_argument("--export", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.bd or args.pg
    if bool(binary) != bool(args.save):
        parser.error("use --save only with a disposable provider executable")
    rows = list(cases())
    if args.export:
        print(json.dumps({**pin(rows), "scenarios": rows}, indent=2))
        return 0
    if binary:
        data = {**pin(rows), "providerSha256": digest(binary.read_bytes())}
        with args.save.open("x") as out:
            if args.bd:
                sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
                from witness.five import disposable

                with disposable(str(binary.resolve()), issue_snapshot=True) as (_, _, env, port):
                    data["snapshotSha256"] = env.get("BD_EXPERIMENTAL_GENERIC_SHA256")
                    result = run(data, connect_http(port))
            else:
                from postgres import disposable

                with disposable(binary.resolve()) as request:
                    result = run(data, request)
            json.dump(data, out, allow_nan=False)
    else:
        result = run(loads(args.grade.read_bytes()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(bool(result["failures"]))


if __name__ == "__main__":
    handle_termination()
    raise SystemExit(main())
