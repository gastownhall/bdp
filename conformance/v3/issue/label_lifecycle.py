"""Check Label identity across retirement on a fresh versioned PostgreSQL store."""

import argparse
import json
import re
from pathlib import Path

from beads import handle_termination
from grade import loads, need
from identities import ROOT, reviewed_index, source_gaps
from run import digest
from whole_reads import INDEX


def authorities():
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(source_gaps(index["sources"]).values()), "review changed sources")
    return index["authorities"]


def exercise(request, owners):
    def read(path, **kwargs):
        response = request(path, **kwargs)
        need(response["status"] == 200, f"GET failed for {path}")
        return response["body"]

    inventory = read("-/operations")

    def operation(package, member):
        matches = [
            r
            for r in inventory
            if r["body"]["packageAuthority"] == owners[package]
            and r["body"]["memberName"] == member
        ]
        need(len(matches) == 1, f"expected one installed {package}/{member}")
        row = matches[0]
        path = row["id"]["id"]
        need(
            row["id"].get("scope") is None and read(path) == row, "descriptor mismatch"
        )
        return path

    create = operation("core", "create")
    add = operation("annotation", "addLabels")
    remove = operation("annotation", "removeLabels")
    need(len({create, add, remove}) == 3, "overlapping operation IDs")

    def call(path, **args):
        response = request(path, args)
        need(response["status"] == 200, f"Call failed for {path}")
        outcome = response["body"]["outcome"]
        need(outcome["kind"] == "success", f"unsuccessful Call for {path}")
        return outcome["value"]

    target = {"id": "demo-label-target"}
    created = call(
        create,
        type="Task",
        authority=owners["issue"],
        body={"title": "Label target"},
        requestedId={"kind": "exact", "value": target["id"]},
    )
    original = created["id"]
    need(
        original["id"] == target["id"]
        and isinstance(original.get("rev"), str)
        and original["rev"],
        "versioned target required",
    )
    live, seen = {}, {target["id"]}

    def check_target():
        task = read(target["id"])
        need(task["id"] == original, "Label change advanced the target revision")
        labels = [ref["id"] for ref in task["body"]["labels"]]
        need(sorted(labels) == sorted(live), "unexpected target labels")

    def application(args):
        rows = call(add, **args)
        need(isinstance(rows, list) and len(rows) == 1, "expected one application")
        row = rows[0]
        ref = row["id"]
        need(
            row["type"] == "Label" and row["authority"] == owners["annotation"],
            "unexpected Label type",
        )
        need(
            row["body"]["name"] == args["labels"][0]
            and row["body"]["target"] == target,
            "wrong Label key",
        )
        need(
            ref.get("scope") is None
            and all(isinstance(ref[k], str) and ref[k] for k in ("id", "rev")),
            "expected local pin",
        )
        key = ref["id"]
        need(key not in seen, "reused application ID")
        seen.add(key)
        live[key] = row
        need(
            call(add, **args) == [row] and read(key) == row,
            "repeat add changed application",
        )
        check_target()
        return row

    check_target()
    retired = []
    for name in ("area/cli", "area%2Fcli"):
        args = {"refs": [target], "labels": [name]}
        row = application(args)
        key = row["id"]["id"]
        removed = call(remove, **args)
        need([r["id"] for r in removed] == [key], "wrong retired ID")
        del live[key]
        check_target()
        need(call(remove, **args) == [], "repeat removal returned an application")
        need(request(key)["status"] == 410, "expected retired application")
        check_target()
        application(args)
        retired.append(row)
    for key, expected in live.items():
        need(read(key) == expected, "surviving application changed")
    for row in retired:
        ref = row["id"]
        need(request(ref["id"])["status"] == 410, "old ID became live again")
        need(read(ref["id"], revision=ref["rev"]) == row, "prior pin changed")
    return {
        "applications": len(retired) + len(live),
        "live": len(live),
        "retained": len(retired),
    }


def replay(data):
    need(
        data["format"] == "label-lifecycle-v1" and data["index"] == INDEX,
        "wrong profile",
    )
    need(
        re.fullmatch("[0-9a-f]{64}", data["providerSha256"]), "invalid provider digest"
    )
    records = iter(data["exchanges"])
    end = object()

    def request(path, args=None, *, revision=None):
        entry = next(records, None)
        need(entry is not None, "incomplete capture")
        need(entry["request"] == [path, args, revision], "request mismatch")
        return entry["response"]

    report = exercise(request, authorities())
    need(next(records, end) is end, "extra exchanges")
    return {**report, "providerSha256": data["providerSha256"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pg", type=Path)
    group.add_argument("--grade", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if bool(args.pg) != bool(args.save):
        parser.error("use --save with --pg only")
    if args.pg:
        from postgres import disposable

        data = {
            "format": "label-lifecycle-v1",
            "index": INDEX,
            "providerSha256": digest(args.pg.read_bytes()),
            "exchanges": [],
        }
        with args.save.open("x") as out:
            try:
                with disposable(args.pg) as send:

                    def request(path, args=None, *, revision=None):
                        response = send(path, args, revision=revision)
                        data["exchanges"].append(
                            {"request": [path, args, revision], "response": response}
                        )
                        return response

                    exercise(request, authorities())
            finally:
                json.dump(data, out, allow_nan=False)
    else:
        data = loads(args.grade.read_bytes())
    print(json.dumps(replay(data), sort_keys=True))


if __name__ == "__main__":
    handle_termination()
    main()
