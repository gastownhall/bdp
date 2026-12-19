"""Issue package corpus, adapter interchange and independent grading."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from cases import corpus
from grade import evaluate, loads, need

SPEC = Path(__file__).resolve().parents[3] / "specs/src/packages/issue/rc7"
HASHES = {
    "issue": "86324f25c423274017fcc43af283f39148c658da150f868499e2be859fbafc90",
    "operations": "a753054f0fe70cc4fad22e20956532aa7292e41e843ddcaf46495490aef817b6",
}
CONTROLS = {
    "special-timer": "type-gate",
    "special-sender": "type-message",
    "special-molecule": "type-molecule",
    "special-event": "type-event",
    "invalid-owner-size": "field-max-owner",
    "invalid-estimate": "field-estimate-zero",
    "invalid-assignee-size": "field-max-assignee",
    "invalid-title-size": "field-max-title",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def steps(c):
    for step in c["steps"]:
        yield from step.get("parallel", [step])


def inventory(rows):
    for k, h in HASHES.items():
        need(
            digest((SPEC / (k + ".lumen.md")).read_bytes()) == h,
            "review changed " + k + " spec",
        )
    spec = (SPEC / "operations.lumen.md").read_text()
    clean = "\n".join(
        line
        for line in spec.splitlines()
        if not line.lstrip().startswith("---") or line.startswith("---bdp.path:")
    )
    signatures = {}
    for op, params in re.findall(
        r"^---bdp\.path: (issue/\S+)\n(?:readonly )?operation \w+\((.*?)\)",
        clean,
        re.MULTILINE | re.DOTALL,
    ):
        signatures[op] = (
            {
                k
                for k, _, _ in re.findall(
                    r"^\s*(\w+)(\??):([^\n]*)", params, re.MULTILINE
                )
            },
            {
                k
                for k, opt, t in re.findall(
                    r"^\s*(\w+)(\??):([^\n]*)", params, re.MULTILINE
                )
                if not opt and "=" not in t
            },
        )
    need(len({c["id"] for c in rows}) == len(rows), "duplicate scenario")
    counts = dict.fromkeys(signatures, 0)
    for c in rows:
        for s in steps(c):
            op = s.get("op", "")
            if op.startswith("issue/"):
                allowed, required = signatures[op]
                need(
                    required <= set(s["arguments"]) <= allowed,
                    f"{c['id']} {op} expects {required} within {allowed}",
                )
                counts[op] += 1
    need(
        len(counts) == 25 and all(counts.values()),
        "uncovered Issue operations " + str(counts),
    )
    return counts


def pin(rows):
    return {
        "format": "issue-v1",
        "specHashes": HASHES,
        "corpus": digest(json.dumps(rows, sort_keys=True).encode()),
    }


def inputs(rows):
    result = loads(json.dumps(rows))
    for c in result:
        for step in c["steps"]:
            step.pop("expect", None)
        for s in steps(c):
            s.pop("expect", None)
            s.pop("same", None)
    return result


def report(rows, capture):
    need(isinstance(capture, dict), "expected capture object")
    for k, v in pin(rows).items():
        need(capture[k] == v, "wrong " + k)
    seen = capture["observations"]
    skipped = capture["skipped"]
    need(
        isinstance(seen, dict)
        and isinstance(skipped, dict)
        and not seen.keys() & skipped.keys()
        and seen.keys() | skipped.keys() == {c["id"] for c in rows},
        "incomplete or overlapping case inventory",
    )
    need(
        all(
            isinstance(rs, list)
            and rs
            and all(isinstance(reason, str) and reason.strip() for reason in rs)
            for rs in skipped.values()
        ),
        "missing skip reason",
    )
    errors = {}
    for c in rows:
        name = c["id"]
        if name in seen:
            need(isinstance(seen[name], list), "invalid trace")
            failed = evaluate(c, seen[name])
            if failed:
                errors[name] = failed
    passed = set(seen) - errors.keys()
    inconclusive = {
        k: v
        for k, v in CONTROLS.items()
        if k in passed and v not in passed and k.startswith("invalid-")
    }
    passed -= inconclusive.keys()
    affected = {k: v for k, v in CONTROLS.items() if k in errors and v in errors}
    covered = {
        s["op"]
        for c in rows
        if c["id"] in passed
        for s in steps(c)
        if s.get("op", "").startswith("issue/")
    }
    return {
        **pin(rows),
        "providerSha256": capture.get("providerSha256"),
        "cases": len(rows),
        "executed": len(seen),
        "passed": len(passed),
        "passedCases": sorted(passed),
        "failed": len(errors),
        "failures": errors,
        "alsoFailedControl": affected,
        "inconclusive": inconclusive,
        "skipped": skipped,
        "passingIssuePaths": sorted(covered),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    g = parser.add_mutually_exclusive_group()
    for key in ("inputs", "export"):
        g.add_argument("--" + key, action="store_true")
    for key in ("bd", "grade", "compare-beads"):
        g.add_argument("--" + key, type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if bool(args.bd) != bool(args.save):
        parser.error("use --bd and --save together")
    rows = list(corpus())
    counts = inventory(rows)
    result = {
        **pin(rows),
        "cases": len(rows),
        "requests": sum(1 for c in rows for _ in steps(c)),
        "issueCalls": counts,
    }
    code = 0
    if args.export or args.inputs:
        result["scenarios"] = inputs(rows) if args.inputs else rows
    elif args.compare_beads:
        from crosswalk import compare

        result["comparison"] = compare(rows, args.compare_beads)
    elif args.grade or args.bd:
        if args.bd:
            from beads import live

            with args.save.open("x") as out:
                capture = {
                    **pin(rows),
                    "providerSha256": digest(args.bd.read_bytes()),
                    **live(args.bd, rows),
                }
                json.dump(capture, out, allow_nan=False)
        else:
            capture = loads(args.grade.read_bytes())
        result = report(rows, capture)
        code = (
            1
            if result["failed"]
            else 2
            if result["inconclusive"] or result["skipped"]
            else 0
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit(f"invalid run: {e}")
