"""Compare successful writes with immediately adjacent GETs in a saved capture."""

import argparse
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

from cases import corpus
from grade import loads
from whole_reads import audit as check_capture

ISSUE_SETS = {"children", "dependencies", "dependents", "blockedBy", "blocks", "labels"}
WORKFLOW = {
    "issue/claim",
    "issue/unclaim",
    "issue/heartbeat",
    "issue/close",
    "issue/reopen",
    "issue/defer",
    "issue/metadata/compare-and-set",
}


def target(step):
    """Select from the fixture alone, including the deterministic queue winner."""
    op = step.get("op")
    args = step.get("arguments", {})
    if op == "core/create":
        requested = args["requestedId"]
        if requested["kind"] == "exact":
            return requested["value"]
    if op == "core/update":
        return args["target"]["id"]
    if op in {"issue/dep/add", "issue/dep/remove"}:
        return args["source"]["id"]
    if op in WORKFLOW:
        return args["issue"]["id"]
    if op == "issue/claim-next":
        value = step["expect"].get("value")
        if isinstance(value, dict):
            return value["id"]["id"]
    return None


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def differences(left, right, issue, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(left.keys() | right.keys()):
            pointer = path + "/" + key.replace("~", "~0").replace("/", "~1")
            if key not in left or key not in right:
                result.append(pointer)
            elif (
                issue
                and path == "/body"
                and key in ISSUE_SETS
                and isinstance(left[key], list)
                and isinstance(right[key], list)
            ):
                if Counter(map(encode, left[key])) != Counter(map(encode, right[key])):
                    result.append(pointer)
            else:
                result.extend(differences(left[key], right[key], issue, pointer))
        return result
    return [] if encode(left) == encode(right) else [path]


def compare(write, read, resource, issue):
    errors = set()
    for rep in (write, read):
        if not isinstance(rep, dict):
            return [""]
        if not isinstance(rep.get("id"), dict) or rep["id"].get("id") != resource:
            errors.add("/id/id")
        if not isinstance(rep.get("body"), dict):
            errors.add("/body")
    return sorted(errors.union(differences(write, read, issue)))


def audit(rows, capture):
    validated = check_capture(rows, capture)
    counts = Counter()
    checked = Counter()
    failures = []
    unfinished = []
    for case in rows:
        name = case["id"]
        steps = case["steps"]
        answers = capture["observations"].get(name)
        issues = {
            target(s)
            for s in steps
            if s.get("op") == "core/create"
            and s["arguments"]["type"].startswith("issue/")
        }
        for i, (step, read) in enumerate(pairwise(steps)):
            if "get" not in read or "revision" in read:
                continue
            resource = target(step)
            if resource != read["get"]:
                continue
            if step.get("actor") != read["actor"]:
                counts["differentCaller"] += 1
                continue
            if "replay" in step:
                counts["replay"] += 1
                continue
            if answers is None:
                counts["skipped"] += 1
                continue
            if i >= len(answers):
                counts["notReached"] += 1
                unfinished.append({"case": name, "step": i + 1})
                continue
            write = answers[i]
            envelope = write["body"]
            outcome = envelope.get("outcome") if isinstance(envelope, dict) else None
            if not isinstance(outcome, dict) or outcome.get("kind") != "success":
                counts["noSuccessOutcome"] += 1
                continue
            if i + 1 >= len(answers):
                counts["notReached"] += 1
                unfinished.append({"case": name, "step": i + 1})
                continue
            get = answers[i + 1]
            errors = compare(
                outcome.get("value"), get["body"], resource, resource in issues
            )
            if write["status"] != 200 or get["status"] != 200:
                errors.append("HTTP status")
            if any(a.get("media") != "application/json" for a in (write, get)):
                errors.append("media type")
            checked[step["op"]] += 1
            if errors:
                failures.append(
                    {
                        "case": name,
                        "step": i + 1,
                        "op": step["op"],
                        "differences": errors,
                    }
                )
    return {k: validated[k] for k in ("providerSha256", "corpus", "index")} | {
        "excluded": dict(counts),
        "unfinished": unfinished,
        "byOperation": dict(checked),
        "checked": sum(checked.values()),
        "failed": len(failures),
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    result = audit(list(corpus()), loads(args.capture.read_bytes()))
    print(json.dumps(result, indent=2))
    if result["failed"]:
        return 1
    return 0 if result["checked"] and not result["excluded"].get("notReached") else 2


if __name__ == "__main__":
    raise SystemExit(main())
