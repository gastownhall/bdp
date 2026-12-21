"""Opt-in disposable PostgreSQL run for a single candidate 0 Issue suite."""

import argparse
import json
import re
from pathlib import Path
from uuid import uuid4

import postgres
import type_lookup
from beads import Intrinsic, handle_termination
from candidate_admission import INDEX, VERSION, profile
from candidate_cases import SUITES, selection
from grade import loads, need
from graph_profile import read, resolve_members
from identities import ROOT, reviewed_index
from run import digest, pin, report, steps

PROFILE = "candidate-0-safe-reads-v1"
# Closed list from the reviewed cases. No provider flag can unkey a write.
READS = {
    "core/list": "list",
    "issue/blocked": "listBlockedIssues",
    "issue/context": "getContext",
    "issue/dep/count": "countDependencyEdges",
    "issue/dep/cycles": "listDependencyCycles",
    "issue/dep/edges": "listDependencies",
    "issue/dep/list": "listRelatedIssues",
    "issue/dep/tree": "getDependencyTree",
    "issue/listBlockingDependencies": "listBlockingDependencies",
    "issue/ready": "listReadyWork",
    "issue/ready-count": "countReadyWork",
    "issue/stats": "getStats",
    "stdlib/count": "count",
    "stdlib/graph": "graph",
    "stdlib/query": "query",
}


WRITES = {
    "annotation/comment": "addComment",
    "core/create": "create",
    "core/update": "update",
    "core/delete": "delete",
    "issue/claim": "claimIssue",
    "issue/claim-next": "claimNextIssue",
    "issue/unclaim": "releaseIssue",
    "issue/heartbeat": "heartbeatIssue",
    "issue/close": "closeIssue",
    "issue/reopen": "reopenIssue",
    "issue/defer": "deferIssue",
    "issue/reclaim": "reclaimIssues",
    "issue/dep/add": "addDependency",
    "issue/dep/remove": "removeDependency",
}


def policy(rows, owners, get):
    service = read(get(Intrinsic.ROOT), "service")
    caps = read(get(Intrinsic.CAPABILITIES), "capabilities")
    need(
        service["version"] == VERSION
        and "call" in caps["basis"]
        and caps["scope"]["revisionModel"] == "versioned",
        "wrong PG profile",
    )
    inventory = get(Intrinsic.OPERATIONS)
    used = {s["op"] for case in rows for s in steps(case) if "op" in s}
    expected = {op: name for op, name in (READS | WRITES).items() if op in used}
    need(expected.keys() == used, "review unclassified operation")
    paths = resolve_members(inventory, get, expected, owners)
    need(
        paths == {op: "sys/packages/" + op for op in expected},
        "missing or relocated operation",
    )
    bodies = {r["id"]["id"]: r["body"] for r in inventory["body"]}
    omit = set()
    for op, path in paths.items():
        if op not in READS:
            continue
        body = bodies[path]
        for field in ("safe", "idempotency"):
            need(type(body.get(field, False)) is bool, f"invalid {field} on {op}")
        if body.get("safe") is True and not body.get("idempotency", False):
            omit.add(op)
    return omit


def keyed(step, omit):
    return "key" in step or step["op"] not in omit


def key_plan(case, omit):
    return [[s["op"], keyed(s, omit)] for s in steps(case) if "op" in s]


def dispatch(request, case, omit):
    # Establish replay groups before starting either branch of a race.
    aliases = {s["key"]: str(uuid4()) for s in steps(case) if "key" in s}

    def context(step):
        if "key" in step:
            return {"idempotencyKey": aliases[step["key"]]}
        return {"idempotencyKey": str(uuid4())} if keyed(step, omit) else {}

    return postgres.scenario(request, case, key_context=context)


def batches(rows, suite):
    shared, isolated, skipped = [], [], {}
    for case in rows:
        exclusions = sorted(
            set(case["requires"]) & {"clock", "unversioned", "no-service-defaults"}
        )
        if exclusions:
            skipped[case["id"]] = exclusions
        elif (
            suite in {"binding", "views", "lookup"}
            or "empty" in case["requires"]
            or any(
                s.get("op") in postgres.GLOBAL | {"issue/dep/cycles"}
                for s in steps(case)
            )
        ):
            isolated.append([case])
        else:
            shared.append(case)
    return ([shared] if shared else []) + isolated, skipped


def verify_batch(rows, owners, evidence, request=None):
    consumed = set()

    def get(path):
        consumed.add(path)
        if request is not None:
            evidence[path] = request(path)
        return evidence[path]

    omit = policy(rows, owners, get)
    need(consumed == evidence.keys(), "unexpected discovery evidence")
    return omit


def capture(binary, rows, owners, lock):
    batches_to_run, skipped = batches(rows, lock["suite"])
    data = dict(
        lock,
        providerSha256=digest(binary.read_bytes()),
        discovery=[],
        observations={},
        skipped=skipped,
        keyPlan={},
    )
    with postgres.databases(binary) as fresh:
        for group in batches_to_run:
            with fresh() as request:
                evidence = {}
                omit = verify_batch(group, owners, evidence, request)
                data["discovery"].append(evidence)
                for case in group:
                    key = case["id"]
                    data["keyPlan"][key] = key_plan(case, omit)
                    data["observations"][key] = dispatch(request, case, omit)
    return data


def grade(rows, owners, lock, data):
    fields = {"providerSha256", "discovery", "observations", "skipped", "keyPlan"}
    need(data.keys() == lock.keys() | fields, "unexpected capture fields")
    for key, value in lock.items():
        need(data[key] == value, "wrong " + key)
    need(re.fullmatch("[0-9a-f]{64}", data["providerSha256"]), "bad provider digest")
    groups, skipped = batches(rows, lock["suite"])
    need(data["skipped"] == skipped, "incorrect exclusions")
    plans = {}
    for group, evidence in zip(groups, data["discovery"], strict=True):
        omit = verify_batch(group, owners, evidence)
        plans.update({c["id"]: key_plan(c, omit) for c in group})
    need(
        json.dumps(data["keyPlan"], sort_keys=True)
        == json.dumps(plans, sort_keys=True),
        "key policy disagrees with discovery",
    )
    evidence = dict(data)
    if lock["suite"] == "default":
        evidence["updateDescriptor"] = data["discovery"][0]["sys/packages/core/update"]
    grader = type_lookup.lookup_report if lock["suite"] == "lookup" else report
    return dict(grader(rows, evidence, spec_hashes=lock["specHashes"]), **lock)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", required=True, choices=[*SUITES, "lookup"])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--pg", type=Path)
    action.add_argument("--grade", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if bool(args.pg) != bool(args.save):
        parser.error("--save is required only with --pg")
    owners, _ = profile()
    index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", INDEX)
    rows = (
        list(type_lookup.cases(index=index))
        if args.suite == "lookup"
        else selection()["suites"][args.suite]
    )
    lock = dict(
        pin(rows),
        specHashes=index["sources"],
        suite=args.suite,
        executionProfile=PROFILE,
        candidateIndex=INDEX,
    )
    if args.pg:
        handle_termination()
        with args.save.open("x") as out:
            data = capture(args.pg.resolve(), rows, owners, lock)
            json.dump(data, out, allow_nan=False)
    else:
        data = loads(args.grade.read_bytes())
    result = grade(rows, owners, lock, data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(
        bool(result["failed"] or result["inconclusive"] or result["contractGaps"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
