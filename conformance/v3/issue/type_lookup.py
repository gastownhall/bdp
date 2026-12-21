"""Compare an unresolved pair, a known nonmatch and an exact type on fresh stores."""

import argparse
import json
from pathlib import Path

from beads import handle_termination
from cases import Case, refuse
from grade import loads, need
from identities import ROOT, reviewed_index, replay_gaps
from run import digest, pin, report
from whole_reads import INDEX


def lookup_index():
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(replay_gaps(index["sources"]).values()), "review changed sources")
    return index


def cases(*, index=None):
    if index is None:
        index = lookup_index()
    authority = index["authorities"]["memory"]
    types = index["members"]["memory"]["BeadType"]
    need(
        {"Constraint", "Memory"} <= set(types) and "MemoryX" not in types,
        "review Memory controls",
    )
    for op in ("core/list", "stdlib/query", "stdlib/count", "core/update"):
        c = Case("lookup-" + op.replace("/", "-"), "type-lookup")
        ref = c.ref("a")
        pair = {"type": "Memory", "authority": authority}
        rep = {**pair, **c.rep("a", body="initial")}
        c.call(
            "core/create",
            {
                **pair,
                "requestedId": {"kind": "exact", "value": ref["id"]},
                "body": {"title": "Lookup", "body": "initial"},
            },
            rep,
        )
        c.get("a", save="before", expect={"value": rep})
        for name in ("MemoryX", "Constraint", "Memory"):
            cond = {"kind": "is-type", "match": "is-a", "type": {**pair, "type": name}}
            expect = refuse("invalid-parameter")
            match = name == "Memory"
            if op == "core/update":
                args = {
                    "target": ref,
                    "precondition": [cond],
                    "body": {"kind": "merge", "value": {"body": "edited"}},
                }
                if name == "Constraint":
                    expect = refuse("precondition-failed")
                if match:
                    expect = {"value": {**pair, **c.rep("a", body="edited")}}
            else:
                args = {
                    "where": [cond]
                    if op == "core/list"
                    else {"kind": "cond", "condition": cond}
                }
                if name != "MemoryX":
                    results = [rep] if match else []
                    expect = {
                        "value": len(results) if op == "stdlib/count" else results
                    }
            c.call(op, args, expect=expect)
            if match and op == "core/update":
                c.get("a", expect=expect)
            else:
                c.get("a", same="before")
        yield c.export()


def reclaim_cases():
    index = lookup_index()
    authority = index["authorities"]["issue"]
    types = index["members"]["issue"]["BeadType"]
    need(
        {"Task", "Bug"} <= set(types) and "TaskX" not in types,
        "review Issue controls",
    )
    for fixture in ("empty", "held"):
        for shape in ("direct", "masked", "negated"):
            c = Case(f"lookup-reclaim-{fixture}-{shape}", "type-lookup")
            if fixture == "held":
                claim = dict(assignee="urn:demo:alice", leaseExpiresAt={"$time": True})
                c.create("a").action("claim", body=claim)
                c.get(
                    "a",
                    save="before",
                    expect={
                        "value": {
                            **c.rep("a", **claim),
                            "type": "Task",
                            "authority": authority,
                        }
                    },
                )
            else:
                c.get("a", expect={"missing": 404})
            # All three lookups must pass together. A decoder rejecting every
            # scalar authority cannot establish that TaskX was resolved.
            for name in ("Task", "Bug", "TaskX"):
                leaf = {
                    "kind": "is-type",
                    "type": {"type": name, "authority": authority},
                    "match": "exact",
                }
                where = [leaf]
                if shape == "masked":
                    where.insert(
                        0,
                        {
                            "kind": "compare",
                            "field": ["id", "id"],
                            "op": "eq",
                            "value": "demo-missing",
                        },
                    )
                elif shape == "negated":
                    where = [{"kind": "not", "condition": leaf}]
                expected = (
                    refuse("invalid-parameter") if name == "TaskX" else {"value": []}
                )
                c.call("reclaim", {"where": where}, expect=expected)
                if fixture == "held":
                    c.get("a", same="before")
                else:
                    c.get("a", expect={"missing": 404})
            yield c.export()


def capture(binary, rows, beads, *, reclaim=False):
    if not beads:
        from bindings import isolated

        return isolated(binary, rows)
    from beads import asserted_actor, live

    result = {"observations": {}, "skipped": {}}
    for case in rows:
        current = live(binary, [case], context=asserted_actor if reclaim else None)
        for key in ("operations", "snapshotSha256"):
            need(
                result.setdefault(key, current[key]) == current[key],
                "installation changed",
            )
        for key in ("observations", "skipped"):
            result[key].update(current[key])
    return result


def lookup_report(rows, data, *, spec_hashes=None):
    result = report(rows, data, spec_hashes=spec_hashes)
    observed = {}
    for case in rows:
        key = case["id"]
        trace = data["observations"].get(key, [])
        at = next(
            i
            for i, step in enumerate(case["steps"])
            if step["expect"] == refuse("invalid-parameter")
        )
        if len(trace) <= at:
            continue
        response = trace[at]
        doc = response.get("body")
        kind = "other"
        if isinstance(doc, dict):
            if isinstance(doc.get("outcome"), dict):
                kind = "reply-" + str(doc["outcome"].get("kind"))
            elif response.get("media") == "application/problem+json":
                kind = "bare-problem"
        observed[key] = {"status": response["status"], "envelope": kind}
    result["unresolvedPair"] = observed
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for key in ("bd", "pg", "grade"):
        group.add_argument("--" + key, type=Path)
    group.add_argument("--export", action="store_true")
    parser.add_argument(
        "--reclaim", action="store_true", help="select Issue reclaim instead of Memory"
    )
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.bd or args.pg
    if bool(binary) != bool(args.save):
        parser.error("use --save with a disposable provider executable only")
    rows = list(reclaim_cases() if args.reclaim else cases())
    if args.export:
        print(json.dumps({**pin(rows), "scenarios": rows}, indent=2))
        return 0
    if binary:
        with args.save.open("x") as out:
            data = {
                **pin(rows),
                "providerSha256": digest(binary.read_bytes()),
                **capture(binary, rows, args.bd is not None, reclaim=args.reclaim),
            }
            json.dump(data, out, allow_nan=False)
    else:
        data = loads(args.grade.read_bytes())
    result = lookup_report(rows, data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["failed"] else 2 if result["skipped"] else 0


if __name__ == "__main__":
    handle_termination()
    raise SystemExit(main())
