"""Opt-in execution of the three existing Issue graph scenarios."""

import json
import sys
from pathlib import Path

from beads import Intrinsic, connect_http
from grade import need
from identities import ROOT, reviewed_index, replay_gaps
from whole_reads import INDEX

MEMBERS = {
    "stdlib/graph": "graph",
    "core/create": "create",
    "issue/dep/add": "addDependency",
}


def read(response, path):
    need(
        isinstance(response, dict)
        and response.get("status") == 200
        and response.get("media") == "application/json",
        f"discovery GET failed for {path}",
    )
    return response.get("body")


def resolve(inventory, point, members=MEMBERS):
    """Resolve by definition, then confirm each local address before any write."""
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(replay_gaps(index["sources"]).values()), "review changed sources")
    return resolve_members(inventory, point, members, index["authorities"])


def resolve_members(inventory, point, members, owners):
    """Require a unique installed binding under the caller's reviewed authority set."""
    entries = read(inventory, "-/operations")
    need(isinstance(entries, list), "expected operation inventory")
    addresses = {}
    bindings = {}
    for row in entries:
        need(isinstance(row, dict), "invalid operation")
        ref, body = row.get("id"), row.get("body")
        need(
            isinstance(ref, dict) and isinstance(body, dict),
            "invalid operation descriptor",
        )
        path = ref.get("id")
        need(
            isinstance(path, str)
            and ref.get("scope") is None
            and not {"", ".", ".."}.intersection(path.split("/"))
            and path not in addresses,
            "invalid or duplicate installed operation address",
        )
        addresses[path] = row
        for op, name in members.items():
            owner = owners[op.split("/")[0]]
            matches = (
                body.get("packageAuthority") == owner and body.get("memberName") == name
            )
            if path == "sys/packages/" + op:
                need(matches, f"conflicting descriptor for {op}")
            if not matches:
                continue
            need(op not in bindings, f"ambiguous {op}")
            need(
                row.get("authority") == owners["model"]
                and row.get("type") == "Operation"
                and isinstance(body.get("signature"), dict)
                and isinstance(body["signature"].get("parameters"), list)
                and "success" in body["signature"],
                f"invalid {op} descriptor",
            )
            bindings[op] = path

    for op, path in bindings.items():
        row = addresses[path]
        actual = read(point(path), path)
        need(
            json.dumps(actual, sort_keys=True) == json.dumps(row, sort_keys=True),
            f"descriptor mismatch for {op} at {path}",
        )
    return bindings


def selection(rows, bindings):
    cases = [c for c in rows if c["requires"] == ["graph"]]
    ids = {c["id"] for c in cases}
    need(
        len(cases) == 3 and ids == {"graph-all", "graph-parent", "graph-reverse"},
        "review Issue graph selection",
    )
    missing = sorted(MEMBERS.keys() - bindings.keys())
    skipped = {
        c["id"]: missing if c["id"] in ids else ["outside Beads graph profile"]
        for c in rows
        if missing or c["id"] not in ids
    }
    return ([] if missing else cases), skipped


def execute(request, rows):
    inventory = request(Intrinsic.OPERATIONS)
    points = {}

    def point(path):
        points[path] = request(path)
        return points[path]

    bindings = resolve(inventory, point)
    cases, skipped = selection(rows, bindings)
    seen = {}
    for case in cases:
        seen[case["id"]] = [
            request(step["get"])
            if "get" in step
            else request(bindings[step["op"]], step["arguments"])
            for step in case["steps"]
        ]
    return {
        "graphProfile": {
            "inventory": inventory,
            "points": points,
            "bindings": bindings,
        },
        "observations": seen,
        "skipped": skipped,
    }


def verify(rows, capture):
    data = capture.get("graphProfile")
    need(isinstance(data, dict), "missing Beads graph evidence")
    points = data.get("points")
    need(isinstance(points, dict), "missing graph point reads")
    bindings = resolve(data.get("inventory"), points.get)
    need(
        bindings == data.get("bindings") and set(points) == set(bindings.values()),
        "inconsistent graph bindings",
    )
    cases, skipped = selection(rows, bindings)
    need(
        capture.get("skipped") == skipped
        and set(capture["observations"]) == {c["id"] for c in cases},
        "inconsistent graph selection",
    )


def live(binary, rows):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.five import disposable

    with disposable(str(binary.resolve()), issue_snapshot=True) as (_, _, env, port):
        return {
            **execute(connect_http(port), rows),
            "snapshotSha256": env.get("BD_EXPERIMENTAL_GENERIC_SHA256"),
        }
