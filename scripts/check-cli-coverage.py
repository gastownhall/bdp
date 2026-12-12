#!/usr/bin/env python3
"""Gate: the canonical CLI spec must cover the wire surface it claims to.

The wire is the producer. `specs/generated/openapi/core.openapi.json` is generated
from `core/core.lumen`, so every core operation and every request field it carries is
read FROM the wire here, never re-typed. `specs/src/cli-coverage.json` is the coverage
ledger: for each wire op it names the CLI command (§3 route table) and gives every wire
field a disposition. The gate asserts the mapping BOTH ways so neither side can drift
silently from the other, the same discipline `check-generated.py` applies to the
generated artifacts.

What it checks (core; packs are cli3):

  A. Op coverage, both ways. The set of wire operationIds equals the set of ledger ops.
     A wire op with no ledger row, or a ledger row naming no wire op, is a finding.
  B. Field coverage, both ways, per op. Every wire request field (path/query param, and
     the request body as a whole) has a ledger disposition; every ledger field names a
     real wire field. A new wire field with no disposition FAILS — a gap cannot pass by
     being unmeasured.
  C. Disposition validity. Each field is `spelled` (CLI has a spelling — needs `via`),
     `omit` (deliberately not surfaced — needs `reason`), or `open` (a genuine gap
     awaiting a ruling — needs `reason` and SHOULD carry `ref`). Nothing else.
  D. Spec-text tie. Each ledger op's `route` string appears verbatim in bdp-cli.md, and
     each `spelled` field whose `via` is a `--flag` has that flag documented in the spec.
     (Deep implementation conformance — the `bdp` binary's actual flags/exit codes — is
     cli2, not here.)

The `open` disposition keeps the gate green while a ruling is pending, but the gate
COUNTS and PRINTS the open set every run, so an unresolved gap is loud, never hidden.
Driving the open count to zero is the cli1 exit criterion.

Not protocol-semantic or implementation conformance; a structural/consistency check.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPENAPI = os.path.join(ROOT, "specs/generated/openapi/core.openapi.json")
LEDGER = os.path.join(ROOT, "specs/src/cli-coverage.json")
CLI_SPEC = os.path.join(ROOT, "specs/src/bdp-cli.lumen.md")

VALID_DISP = {"spelled", "omit", "open"}


def wire_surface():
    """{opId: {"route": "METHOD path", "fields": {name: kind}}} read from the OpenAPI."""
    doc = json.load(open(OPENAPI))
    ops = {}
    for path, methods in doc.get("paths", {}).items():
        for method, op in methods.items():
            if method in ("parameters", "summary", "description"):
                continue
            opid = op.get("operationId")
            if not opid:
                raise SystemExit(f"OpenAPI {method.upper()} {path} has no operationId")
            fields = {}
            for pr in op.get("parameters", []):
                fields[pr["name"]] = "query" if pr.get("in") == "query" else "header/path"
            rb = op.get("requestBody")
            if rb:
                fields["<body>"] = "body"
            ops[opid] = {"route": f"{method.upper()} {path}", "fields": fields}
    return ops


def main():
    fail = []
    wire = wire_surface()

    try:
        ledger = json.load(open(LEDGER))
    except FileNotFoundError:
        print(f"coverage ledger missing: {os.path.relpath(LEDGER, ROOT)}", file=sys.stderr)
        return 1
    led_ops = ledger.get("operations", {})
    spec_text = open(CLI_SPEC).read()

    # A. op coverage, both ways
    for opid in sorted(set(wire) - set(led_ops)):
        fail.append(f"[op uncovered] wire op '{opid}' ({wire[opid]['route']}) has no "
                    f"ledger row in cli-coverage.json")
    for opid in sorted(set(led_ops) - set(wire)):
        fail.append(f"[op stale] ledger op '{opid}' names no wire op — removed or renamed "
                    f"on the wire?")

    open_count = 0
    omit_count = 0
    spelled_count = 0

    for opid in sorted(set(wire) & set(led_ops)):
        wfields = wire[opid]["fields"]
        lrow = led_ops[opid]
        lfields = lrow.get("fields", {})

        # D (route). the ledger's route must be the wire's route AND appear in the spec.
        if lrow.get("route") != wire[opid]["route"]:
            fail.append(f"[route mismatch] {opid}: ledger route '{lrow.get('route')}' != "
                        f"wire route '{wire[opid]['route']}'")
        route_path = wire[opid]["route"].split(" ", 1)[1]
        if route_path not in spec_text:
            fail.append(f"[route absent from spec] {opid}: '{route_path}' is not in bdp-cli.md")

        # B. field coverage, both ways
        for fname in sorted(set(wfields) - set(lfields)):
            fail.append(f"[field uncovered] {opid}.{fname} ({wfields[fname]}) has no "
                        f"disposition in the ledger — a wire field a reader cannot reach "
                        f"or a gap nobody decided")
        for fname in sorted(set(lfields) - set(wfields)):
            fail.append(f"[field stale] {opid}.{fname} is in the ledger but not on the wire")

        # C + D (flag). disposition validity and the spelled-flag tie
        for fname in sorted(set(wfields) & set(lfields)):
            d = lfields[fname]
            disp = d.get("disp")
            if disp not in VALID_DISP:
                fail.append(f"[bad disposition] {opid}.{fname}: disp={disp!r} not in {sorted(VALID_DISP)}")
                continue
            if disp == "spelled":
                spelled_count += 1
                via = d.get("via")
                if not via:
                    fail.append(f"[spelled w/o via] {opid}.{fname} is spelled but names no CLI spelling")
                else:
                    for flag in re.findall(r"--[a-z][a-z0-9-]*", via):
                        if flag not in spec_text:
                            fail.append(f"[flag absent from spec] {opid}.{fname}: "
                                        f"'{flag}' (via={via!r}) is not documented in bdp-cli.md")
            elif disp == "omit":
                omit_count += 1
                if not d.get("reason"):
                    fail.append(f"[omit w/o reason] {opid}.{fname} is omitted but gives no reason")
            elif disp == "open":
                open_count += 1
                if not d.get("reason"):
                    fail.append(f"[open w/o reason] {opid}.{fname} is open but gives no reason")

    if fail:
        print("\n".join(fail), file=sys.stderr)
        print(f"\nCLI coverage: {len(fail)} finding(s) over {len(wire)} wire ops.", file=sys.stderr)
        return 1

    total_fields = sum(len(v["fields"]) for v in wire.values())
    print(f"CLI coverage current: {len(wire)} core wire ops, {total_fields} request fields "
          f"— {spelled_count} spelled, {omit_count} reasoned omission(s), {open_count} OPEN "
          f"(awaiting ruling). Ledger and wire agree both ways.")
    if open_count:
        print(f"\n{open_count} field(s) OPEN — gate is green but these are unresolved gaps:")
        for opid in sorted(led_ops):
            for fname, d in sorted(led_ops[opid].get("fields", {}).items()):
                if d.get("disp") == "open":
                    ref = f" [{d['ref']}]" if d.get("ref") else ""
                    print(f"  - {opid}.{fname}: {d['reason']}{ref}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
