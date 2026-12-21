"""Check Label identity across retirement on fresh PostgreSQL and Beads stores."""

import argparse
import json
import re
import sys
from contextlib import contextmanager
from pathlib import Path

from beads import Intrinsic, handle_termination
from grade import loads, need
from identities import ROOT, reviewed_index, replay_gaps
from run import digest
from whole_reads import INDEX


def authorities():
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(replay_gaps(index["sources"]).values()), "review changed sources")
    return index["authorities"]


def exercise(request, owners, *, unversioned=False):
    def read(path, **kwargs):
        response = request(path, **kwargs)
        need(response["status"] == 200, f"GET failed for {path}")
        return response["body"]

    if unversioned:
        scope = read("sys/capabilities")["body"]["scope"]
        need(
            scope["revisionModel"] == "unversioned" and scope["idModel"] == "reusable",
            "expected an unversioned store with reusable IDs",
        )

    def valid_revision(ref):
        if unversioned:
            return ref.get("rev") is None
        return isinstance(ref.get("rev"), str) and bool(ref["rev"])

    def check_retired(key):
        expected = 404 if unversioned else 410
        need(request(key)["status"] == expected, "expected retired application")

    inventory = read(Intrinsic.OPERATIONS)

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
        original["id"] == target["id"] and valid_revision(original),
        "wrong target identity or revision",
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
            and isinstance(ref.get("id"), str)
            and ref["id"]
            and valid_revision(ref),
            "wrong application identity or revision",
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
        check_retired(key)
        check_target()
        application(args)
        retired.append(row)
    for key, expected in live.items():
        need(read(key) == expected, "surviving application changed")
    for row in retired:
        ref = row["id"]
        check_retired(ref["id"])
        if not unversioned:
            need(read(ref["id"], revision=ref["rev"]) == row, "prior pin changed")
    return {
        "applications": len(retired) + len(live),
        "live": len(live),
        "retained": None if unversioned else len(retired),
    }


def replay(data):
    unversioned = data["format"] == "label-lifecycle-reusable-v1"
    need(
        (unversioned or data["format"] == "label-lifecycle-v1")
        and data["index"] == INDEX,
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

    report = exercise(request, authorities(), unversioned=unversioned)
    need(next(records, end) is end, "extra exchanges")
    return {**report, "providerSha256": data["providerSha256"]}


@contextmanager
def store(args):
    if args.bd:
        sys.path.insert(0, str(ROOT / "conformance/v3/service"))
        from witness.five import disposable
        from beads import connect_http

        with disposable(str(args.bd.resolve()), issue_snapshot=True) as (_, _, _, port):
            yield connect_http(port)
    else:
        from postgres import disposable

        with disposable(args.pg) as send:
            yield send


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pg", type=Path)
    group.add_argument("--bd", type=Path)
    group.add_argument("--grade", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.pg or args.bd
    if bool(binary) != bool(args.save):
        parser.error("use --save only with --pg or --bd")
    if binary:
        data = {
            "format": "label-lifecycle-reusable-v1"
            if args.bd
            else "label-lifecycle-v1",
            "index": INDEX,
            "providerSha256": digest(binary.read_bytes()),
            "exchanges": [],
        }
        with args.save.open("x") as out:
            try:
                with store(args) as send:

                    def request(path, args=None, *, revision=None):
                        response = send(path, args, revision=revision)
                        data["exchanges"].append(
                            {"request": [path, args, revision], "response": response}
                        )
                        return response

                    exercise(request, authorities(), unversioned=bool(args.bd))
            finally:
                json.dump(data, out, allow_nan=False)
    else:
        data = loads(args.grade.read_bytes())
    print(json.dumps(replay(data), sort_keys=True))


if __name__ == "__main__":
    handle_termination()
    main()
