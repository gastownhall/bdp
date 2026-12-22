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
    "annotation": "f54e0909615fabac5a73a058d79217187091ac1feec5cfc5b3b7dd0cf0b0c433",
    "protocol": "df3c4c258a75b1c8879aad0ff9eac617dd6664e86efb22afddfa1cf782d5fd32",
    "issue": "2423f63da8c494a1d578acbbd50fd21e6a7c4d3695d5084ec4bc343edacbb77b",
    "operations": "5008f3fb1947d7b8458069f59c3032883feb9d949323d0998644ab2a5792dbdb",
    "core": "be4063b3a4b2f2a63c7cf515a64e36595a0b26fd4d881b9835d2daedf7ec5dda",
    "wire": "38a0d784bde6c4700dd573c4e3377d04d99acaa9043510152bea4ff455473e1f",
    "stdlib": "ad40a8d5d4d0ca9b051af1eefad7443e05c0a2633b1c31490e73cca4057b3e73",
}
CONTROLS = {
    **{"closed-" + guard: "closed-free" for guard in ("blocks", "child", "owner")},
    **{
        f"invalid-title-{width}-{op}": f"title-{width}-{op}"
        for width in (3, 4)
        for op in ("create", "edit")
    },
    "invalid-title-2-create": "scalar-create-unicode-title",
    "invalid-title-2-edit": "scalar-edit-unicode-title",
    "invalid-edit-title": "scalar-edit-unicode-title",
    "invalid-edit-owner": "scalar-edit-owner-limit",
    "invalid-edit-assignee": "scalar-edit-assignee-limit",
    "invalid-edit-estimate": "scalar-edit-zero",
    "invalid-edit-priority": "scalar-edit-priority",
    "invalid-edit-status": "scalar-edit-status",
    "core-absent-plain": "core-absent-fresh",
    "core-absent-guard": "core-absent-fresh",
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


def inventory(
    rows, *, bindings=False, dependencies=False, edits=False, queues=False, retirement=False
):
    packages = SPEC.parents[1]
    roots = {
        "annotation": packages / "annotation" / "rc7",
        "core": packages / "core",
        "wire": packages / "core",
        "stdlib": packages / "stdlib",
        "protocol": packages.parent,
    }
    from identities import ROOT, historical_input, replay_hash

    for k, h in HASHES.items():
        path = roots.get(k, SPEC) / (k + ".lumen.md")
        need(
            digest(historical_input(path.relative_to(ROOT).as_posix())) == replay_hash(path.relative_to(ROOT).as_posix(), h),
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
    # The original corpus replays the pre-move Issue inputs from 90bc586a.
    # These are offline argument checks only. Never redirect a historical
    # request to a different installed operation or infer candidate coverage.
    blocking = signatures.pop("issue/listBlockingDependencies")
    need(blocking == ({"issue"}, set()), "review changed blocking arguments")
    prior = {
        "issue/blocking-annotations": blocking,
        "issue/advance": ({"issue"}, {"issue"}),
        "issue/metadata/compare-and-set": ({"issue", "key", "expected", "value"},
                                           {"issue", "key", "value"}),
        "issue/comment": ({"issue", "body", "author"}, {"issue", "body"}),
        "issue/sweepIssues": ({"tier", "dryRun"}, set()),
    }
    need(not signatures.keys() & prior.keys(), "unexpected legacy Issue member")
    signatures.update(prior)
    need(len({c["id"] for c in rows}) == len(rows), "duplicate scenario")
    if edits:
        from core_edits import check_inventory

        return check_inventory(rows, (packages / "core/core.lumen.md").read_text())
    counts = dict.fromkeys(signatures, 0)
    for c in rows:
        for s in steps(c):
            op = s.get("op", "")
            if op.startswith("issue/"):
                allowed, required = signatures[op]
                if (bindings or dependencies) and s["expect"] == {
                    "bare": "invalid-parameter"
                }:
                    if dependencies:
                        from dependency_inputs import validate_fault
                    else:
                        from bindings import validate_fault

                    validate_fault(s, allowed, required)
                else:
                    need(
                        required <= set(s["arguments"]) <= allowed,
                        f"{c['id']} {op} expects {required} within {allowed}",
                    )
                counts[op] += 1
    if retirement:
        selected = {op: n for op, n in counts.items() if n}
        need(
            len(rows) == 10
            and selected == {"issue/dep/add": 18, "issue/dep/remove": 18},
            "incomplete retirement inventory",
        )
        return selected
    if queues:
        from beads import QUEUE_OPS

        selected = {op: n for op, n in counts.items() if n}
        need(
            len(rows) == 7
            and set(selected) == QUEUE_OPS | {"issue/dep/add", "issue/dep/remove"},
            "incomplete queue view inventory",
        )
        return selected
    if dependencies:
        selected = {op: n for op, n in counts.items() if n}
        need(
            len(rows) == 35
            and len(selected) == 7
            and all(op.startswith("issue/dep/") for op in selected),
            "incomplete dependency inventory",
        )
        return selected
    if bindings:
        need(len(counts) == 25 and len(rows) == 15, "incomplete binding inventory")
        return {op: n for op, n in counts.items() if n}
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
            for key in ("same", "remember", "replay", "compareClosedAt"):
                s.pop(key, None)
    return result


def report(rows, capture, *, evaluator=evaluate, spec_hashes=None):
    need(isinstance(capture, dict), "expected capture object")
    reviewed = pin(rows)
    if spec_hashes is not None:
        reviewed["specHashes"] = spec_hashes
    for k, v in reviewed.items():
        need(capture[k] == v, "wrong " + k)
    if "graphProfile" in capture:
        from graph_profile import verify

        verify(rows, capture)
    if any(c["requires"] == ["reusable-retirement"] for c in rows):
        from retirement import require_scope

        require_scope(capture.get("capabilities"))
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
            failed = evaluator(c, seen[name])
            if failed:
                errors[name] = failed
    passed = set(seen) - errors.keys()
    inconclusive = {
        k: v
        for k, v in CONTROLS.items()
        if k in passed
        and v not in passed
        and k.startswith(("invalid-", "core-absent-", "closed-"))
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
    gaps = {}
    if "updateDescriptor" in capture:
        descriptor = capture["updateDescriptor"]
        if descriptor["status"] != 200:
            gaps["core/update"] = "installed signature unavailable"
        else:
            body = descriptor["body"]["body"]
            if "ifAbsent" not in {p["name"] for p in body["signature"]["parameters"]}:
                gaps["core/update"] = {
                    "missingParameter": "ifAbsent",
                    "packageAuthority": body.get("packageAuthority"),
                }
    return {
        **reviewed,
        "contractGaps": gaps,
        "snapshotSha256": capture.get("snapshotSha256"),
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
    for key in (
        "bd",
        "bd-queues",
        "bd-cas",
        "bd-workflows",
        "pg",
        "pg-extended",
        "grade",
        "compare-beads",
        "compare-backend",
    ):
        g.add_argument("--" + key, type=Path)
    parser.add_argument("--save", type=Path)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument(
        "--graph", action="store_true", help="Issue graph on disposable Beads"
    )
    profile.add_argument(
        "--reusable-retirement",
        action="store_true",
        help="Issue retirement on an unversioned scope with reusable IDs",
    )
    profile.add_argument(
        "--dependency-inputs",
        action="store_true",
        help="dependency argument and exact-ID controls",
    )
    profile.add_argument(
        "--queue-views",
        action="store_true",
        help="isolated Issue queue, type and dependency views",
    )
    profile.add_argument(
        "--core-edits",
        action="store_true",
        help="Core metadata edits and guard order on Issue resources",
    )
    profile.add_argument(
        "--bindings", action="store_true", help="isolated Issue call-input supplement"
    )
    args = parser.parse_args()
    binary = (
        args.pg_extended
        or args.pg
        or args.bd_queues
        or args.bd_cas
        or args.bd_workflows
        or args.bd
    )
    if bool(binary) != bool(args.save):
        parser.error(
            "use --bd, --bd-queues, --bd-cas, --bd-workflows, --pg or --pg-extended with --save together"
        )
    if args.graph and not (args.bd or args.grade):
        parser.error("use --graph with --bd or --grade")
    if args.reusable_retirement:
        if (binary and not args.bd) or args.compare_backend or args.compare_beads:
            parser.error("use --reusable-retirement with --bd or offline modes")
        from retirement import reusable_cases

        rows = list(reusable_cases())
    elif args.dependency_inputs or args.core_edits or args.queue_views:
        if (
            args.compare_backend
            or args.compare_beads
            or args.bd_queues
            or args.bd_cas
            or args.bd_workflows
            or args.pg_extended
        ):
            parser.error("use this profile with --bd, --pg or offline modes")
        if args.queue_views:
            from queue_views import queue_cases

            rows = list(queue_cases())
        elif args.core_edits:
            from core_edits import core_edits

            rows = list(core_edits())
        else:
            from dependency_inputs import dependency_cases

            rows = list(dependency_cases())
    elif args.bindings:
        if args.compare_backend or args.compare_beads or args.bd or args.pg:
            parser.error(
                "use --bindings with --bd-queues, --bd-cas, --bd-workflows, --pg-extended or offline modes"
            )
        from bindings import binding_cases

        rows = list(binding_cases())
    else:
        rows = list(corpus())
    counts = inventory(
        rows,
        bindings=args.bindings,
        dependencies=args.dependency_inputs,
        edits=args.core_edits,
        queues=args.queue_views,
        retirement=args.reusable_retirement,
    )
    result = {
        **pin(rows),
        "cases": len(rows),
        "requests": sum(1 for c in rows for _ in steps(c)),
        ("coreCalls" if args.core_edits else "issueCalls"): counts,
    }
    code = 0
    if args.export or args.inputs:
        result["scenarios"] = inputs(rows) if args.inputs else rows
    elif args.compare_backend:
        from crosswalk import compare_backend

        result["comparison"] = compare_backend(rows, args.compare_backend)
    elif args.compare_beads:
        from crosswalk import compare

        result["comparison"] = compare(rows, args.compare_beads)
    elif args.grade or binary:
        if binary:
            if args.queue_views:
                from functools import partial

                from type_lookup import capture as isolated_capture

                live = partial(isolated_capture, beads=args.bd is not None)
            elif args.graph:
                from graph_profile import live
            elif args.bd_workflows:
                from beads import workflows as live
            elif args.bd_cas:
                from beads import metadata as live
            elif args.bd_queues:
                from beads import queues as live
            elif args.pg_extended and args.bindings:
                from bindings import isolated as live
            elif args.pg_extended:
                from postgres import extended as live
            elif args.pg and (args.dependency_inputs or args.core_edits):
                from postgres import supplement as live
            elif args.pg:
                from postgres import live
            else:
                from beads import live

            with args.save.open("x") as out:
                capture = {
                    **pin(rows),
                    "providerSha256": digest(binary.read_bytes()),
                    **live(binary, rows),
                }
                json.dump(capture, out, allow_nan=False)
        else:
            capture = loads(args.grade.read_bytes())
        if args.graph:
            need("graphProfile" in capture, "missing Beads graph profile")
        result = report(rows, capture)
        code = (
            1
            if result["failed"]
            else 2
            if result["inconclusive"] or result["skipped"] or result["contractGaps"]
            else 0
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return code


if __name__ == "__main__":
    from beads import handle_termination

    handle_termination()
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError) as e:
        sys.exit(f"invalid run: {e}")
