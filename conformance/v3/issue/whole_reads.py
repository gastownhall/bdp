"""Audit unselected current Issue GETs in a saved V3 capture without replay."""

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from cases import corpus
from grade import loads, need
from identities import ROOT, reviewed_index, replay_gaps
from run import inventory, report, steps

INDEX = "917ea0eb85f0cc941aafb776109b98ec0eb3863bf5425a4df222ad5d02d434a6"

# Audited against the pinned Issue declaration, never against the subject.
REQUIRED = {
    "title": str,
    "status": str,
    "priority": int,
    "dependencies": list,
    "children": list,
    "dependents": list,
    "blockedBy": list,
    "blocks": list,
    "blockedByCount": int,
    "isBlocked": bool,
    "ready": bool,
    "labels": list,
    "comments": list,
    "createdBy": str,
    "updatedAt": str,
}
EXTRA = {
    "Epic": {"totalChildren": int, "closedChildren": int, "closeable": bool},
    "Milestone": {"closeable": bool},
}


def instant(value):
    # Keep sub-microsecond digits. datetime alone drops them.
    if not isinstance(value, str):
        return None
    parts = re.fullmatch(
        r"(\d{4}-\d\d-\d\d[Tt]\d\d:\d\d:\d\d)(?:\.(\d+))?([Zz]|[+-]\d\d:\d\d)",
        value,
    )
    if not parts:
        return None
    if parts[3][0] in "+-" and int(parts[3][-2:]) >= 60:
        return None
    try:
        whole = datetime.fromisoformat((parts[1] + parts[3]).upper())
    except ValueError:
        return None
    return whole, (parts[2] or "").rstrip("0")


def inspect_read(response, resource, kind, authority):
    errors = {}
    if response.get("media") != "application/json":
        errors["/media"] = "expected application/json"
    rep = response.get("body")
    if not isinstance(rep, dict):
        return {**errors, "": "expected a representation"}
    if not isinstance(rep.get("id"), dict) or rep["id"].get("id") != resource:
        errors["/id/id"] = "wrong resource"
    if rep.get("authority") != authority:
        errors["/authority"] = "wrong Issue authority"
    if rep.get("type") != kind:
        errors["/type"] = "wrong relative type"
    body = rep.get("body")
    if not isinstance(body, dict):
        return {**errors, "/body": "expected a record"}
    for name, expected in (REQUIRED | EXTRA.get(kind, {})).items():
        if name not in body:
            errors["/body/" + name] = "missing"
        elif type(body[name]) is not expected:
            errors["/body/" + name] = "wrong JSON type"
    provenance = rep.get("provenance")
    stamp = provenance.get("committedAt") if isinstance(provenance, dict) else None
    if stamp is not None and instant(stamp) is None:
        errors["/provenance/committedAt"] = "invalid timestamp"
    if isinstance(body.get("updatedAt"), str):
        actual = instant(body["updatedAt"])
        if actual is None:
            errors["/body/updatedAt"] = "invalid timestamp"
        elif stamp is not None and actual != instant(stamp):
            errors["/body/updatedAt"] = "different commit instant"
    return errors


def audit(rows, capture):
    inventory(rows)
    narrow = report(rows, capture)
    need(
        re.fullmatch("[0-9a-f]{64}", capture["providerSha256"]),
        "invalid provider digest",
    )
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(replay_gaps(index["sources"]).values()), "review changed sources")
    if capture.get("snapshotSha256") is not None:
        need(capture["snapshotSha256"] == index["manifest"], "wrong snapshot")
    authority = index["authorities"]["issue"]
    kinds = index["members"]["issue"]["BeadType"]
    totals = Counter()
    failures = []
    unexpected = []
    for case in rows:
        name = case["id"]
        if name not in capture["observations"]:
            continue
        # The fixture specifies the expected type. A provider cannot evade
        # the audit by dropping its own type or changing the authority.
        targets = {}
        for step in steps(case):
            if step.get("op") != "core/create":
                continue
            args = step["arguments"]
            prefix, _, kind = args.get("type", "").partition("/")
            if prefix == "issue":
                need(kind in kinds, "unknown fixture type")
                target = args["requestedId"]
                need(target["kind"] == "exact", "requires exact fixture IDs")
                need(
                    targets.setdefault(target["value"], kind) == kind,
                    "conflicting fixture types",
                )
        answers = capture["observations"][name]
        need(len(answers) <= len(case["steps"]), "extra response")
        for i, step in enumerate(case["steps"]):
            if "get" not in step:
                continue
            if "revision" in step or step["get"] not in targets:
                totals["outsideProfile"] += 1
                continue
            if i >= len(answers):
                totals["notReached"] += 1
                continue
            answer = answers[i]
            expected_status = step["expect"].get("missing", 200)
            if answer["status"] != expected_status:
                unexpected.append(
                    {
                        "case": name,
                        "step": i + 1,
                        "expected": expected_status,
                        "actual": answer["status"],
                    }
                )
            if answer["status"] != 200:
                totals["nonSuccess"] += 1
                continue
            totals["checked"] += 1
            errors = inspect_read(answer, step["get"], targets[step["get"]], authority)
            if errors:
                failures.append({"case": name, "step": i + 1, "errors": errors})
    return {
        "providerSha256": capture["providerSha256"],
        "corpus": narrow["corpus"],
        "index": INDEX,
        "skippedCases": len(narrow["skipped"]),
        "checked": totals["checked"],
        "outsideProfile": totals["outsideProfile"],
        "nonSuccess": totals["nonSuccess"],
        "notReached": totals["notReached"],
        "unexpectedStatus": unexpected,
        "failed": len(failures),
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    result = audit(list(corpus()), loads(args.capture.read_bytes()))
    print(json.dumps(result, indent=2))
    if result["failed"] or result["unexpectedStatus"]:
        return 1
    return 0 if result["checked"] and not result["notReached"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
