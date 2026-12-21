"""Opt-in computed Issue guard checks on a fresh, disposable provider."""

import argparse
import json
import sys
from pathlib import Path

from beads import Intrinsic, connect_http, handle_termination
from cases import Case, refuse, unordered
from grade import evaluate, loads, need
from graph_profile import resolve
from label_lifecycle import authorities
from run import digest, pin, report

MEMBERS = {
    "core/create": "create",
    "issue/dep/add": "addDependency",
    "core/update": "update",
    "core/delete": "delete",
}


def cases():
    owner = authorities()["issue"]
    tests = [
        ("stored", "priority", 2, True),
        ("missing", "blockedByCount", None, False),
        ("count", "blockedByCount", 2, True),
        ("wrong", "blockedByCount", 0, False),
        ("blocked", "isBlocked", True, True),
        ("ready", "ready", False, True),
    ]
    for action in ("edit", "preview", "commit"):
        for label, field, expected, match in tests:
            if action == "commit" and label != "missing":
                continue
            c = Case(f"guard-{action}-{label}", "write-atomic")
            c.seed("axy").edge("a", "x", "blocks").edge("a", "y", "blocks")
            facts = dict(
                blockedByCount=2,
                isBlocked=True,
                ready=False,
                blockedBy=unordered(c.ref("x"), c.ref("y")),
            )
            c.get(
                "a",
                save="before",
                expect={
                    "value": {
                        **c.rep("a", title="work a", priority=2, **facts),
                        "authority": owner,
                        "type": "Task",
                    }
                },
            )
            for n in "xy":
                c.get(n, save=n, blocks=unordered(c.ref("a")))
            guard = {"kind": "missing", "field": ["body", field]}
            if expected is not None:
                guard.update(kind="compare", op="eq", value=expected)
            refusal = None if match else refuse("precondition-failed")
            if action == "edit":
                c.update(
                    "a",
                    {"title": "changed"},
                    expect=refusal,
                    fields=dict(title="changed", **facts),
                    precondition=[guard],
                )
            else:
                preview = action == "preview"
                c.call(
                    "core/delete",
                    dict(
                        target=c.ref("a"),
                        dryRun=preview,
                        cascade=False,
                        precondition=[guard],
                    ),
                    dict(dryRun=preview, affected=[c.ref("a")], cascadeRequired=False),
                    expect=refusal,
                )
            if action == "edit" and match:
                c.get("a", title="changed", **facts)
            else:
                c.get("a", same="before")
            for n in "xy":
                c.get(n, same=n)
            yield c.export()


def preflight(rows, inventory, point, members=MEMBERS):
    bindings = resolve(inventory, point, members)
    descriptors = {r["id"]["id"]: r["body"] for r in inventory["body"]}
    disabled = set()
    for op, address in bindings.items():
        body = descriptors[address]
        names = [p["name"] for p in body["signature"]["parameters"]]
        need(len(set(names)) == len(names), f"duplicate parameter on {op}")
        for case in rows:
            for step in case["steps"]:
                if step.get("op") == op:
                    need(
                        set(step["arguments"]) <= set(names),
                        f"incomplete {op} signature",
                    )
        if op in ("core/update", "core/delete"):
            need(body.get("limitsFor") == "0.2.3", f"unverified guard limits on {op}")
            limits = body.get("limits")
            if limits is None:
                limits = {}
            need(isinstance(limits, dict), f"invalid limits on {op}")
            enabled = limits.get("precondition", True)
            need(type(enabled) is bool, f"invalid precondition limit on {op}")
            if not enabled:
                disabled.add(op)
    skipped = {}
    for case in rows:
        ops = {s["op"] for s in case["steps"] if "op" in s}
        reasons = sorted(ops - bindings.keys()) + [
            op + " precondition disabled" for op in sorted(ops & disabled)
        ]
        if reasons:
            skipped[case["id"]] = reasons
    return bindings, skipped


def execute(request, rows):
    inventory = request(Intrinsic.OPERATIONS)
    points = {}

    def point(path):
        points[path] = request(path)
        return points[path]

    bindings, skipped = preflight(rows, inventory, point)
    seen = {}
    for case in rows:
        if case["id"] in skipped:
            continue
        answers = seen[case["id"]] = []
        for i, step in enumerate(case["steps"]):
            if "precondition" in step.get("arguments", {}):
                # Never test a guard after failed setup. A short trace fails grading.
                if evaluate({**case, "steps": case["steps"][:i]}, answers):
                    break
            if "get" in step:
                answers.append(request(step["get"]))
            else:
                answers.append(request(bindings[step["op"]], step["arguments"]))
    return dict(
        inventory=inventory,
        points=points,
        bindings=bindings,
        observations=seen,
        skipped=skipped,
    )


def guard_report(rows, data):
    points = data["points"]
    bindings, skipped = preflight(rows, data["inventory"], points.get)
    need(
        bindings == data["bindings"] and set(points) == set(bindings.values()),
        "inconsistent guard discovery",
    )
    need(skipped == data["skipped"], "inconsistent guard selection")
    return report(rows, data)


def capture(binary, rows, beads, execute=execute):
    if not beads:
        from postgres import disposable

        with disposable(binary.resolve()) as request:
            return execute(request, rows)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.five import disposable as workspace

    with workspace(str(binary.resolve()), issue_snapshot=True) as (_, _, env, port):
        return dict(
            execute(connect_http(port), rows),
            snapshotSha256=env.get("BD_EXPERIMENTAL_GENERIC_SHA256"),
        )


def run_profile(description, cases, execute, grade):
    parser = argparse.ArgumentParser(description=description)
    group = parser.add_mutually_exclusive_group(required=True)
    for key in ("bd", "pg", "grade"):
        group.add_argument("--" + key, type=Path)
    group.add_argument("--export", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.bd or args.pg
    if bool(binary) != bool(args.save):
        parser.error("use --save with a disposable provider executable only")
    rows = list(cases())
    if args.export:
        print(json.dumps({**pin(rows), "scenarios": rows}, indent=2))
        return 0
    if binary:
        with args.save.open("x") as out:
            data = {
                **pin(rows),
                "providerSha256": digest(binary.read_bytes()),
                **capture(binary, rows, args.bd is not None, execute),
            }
            json.dump(data, out, allow_nan=False)
    else:
        data = loads(args.grade.read_bytes())
    result = grade(rows, data)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["failed"] else 2 if result["skipped"] else 0


def main():
    return run_profile(__doc__, cases, execute, guard_report)


if __name__ == "__main__":
    handle_termination()
    raise SystemExit(main())
