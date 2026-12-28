"""Grade instrumented, disposable provider observations for the Call refusal profile."""

import argparse
from functools import cache
import json
import sys
from pathlib import Path

from bdp_provider import Failure, Incomplete, decode, require

from jsonschema import Draft202012Validator, FormatChecker

V3 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V3))
from public_set1 import load


@cache
def current_schema():
    """Use the reviewed Set 1 pin. Legacy discovery retains its own C0 schema."""
    _, files = load(V3.parents[1] / "specs/generated/set1", (V3 / "set1.sha256").read_text().strip())
    return json.loads(files["set1.schema.json"])


def validate(name, value):
    validator = Draft202012Validator(current_schema(), format_checker=FormatChecker())
    error = next(validator.evolve(schema={"$ref": "#/$defs/" + name}).iter_errors(value), None)
    if error:
        raise Failure(f"{name} {error.json_path}: {error.validator}")


JSON = "application/json"
PROBLEM = "application/problem+json"
FORMAT = "call-refusals-v1"
# Protocol problem-response, call-dispatch-rule and call-stream-retry.
CASES = {
    "challenge": (401, "unauthenticated"),
    "forbid": (403, "forbidden"),
    "conceal": (404, "resource-not-found"),
    "accept": (200, None),
    "mismatch": (400, "invalid-parameter"),
    "control": (200, None),
}


def inputs(denial):
    # Both logical argument sets must work on their own. Only the conflicting
    # reuse of A should fail for the authorized caller.
    return {
        "format": FORMAT,
        "denial": denial,
        "steps": [
            {
                "id": name,
                "access": access,
                "request": {"arguments": {"value": value}, "idempotencyKey": key},
            }
            for name, access, value, key in (
                ("challenge", "anonymous", 17, "A"),
                (denial, "denied", 17, "A"),
                ("accept", "allowed", 17, "A"),
                ("mismatch", "allowed", 23, "A"),
                ("control", "allowed", 23, "B"),
            )
        ],
    }


def capture(denial, post, counters):
    """Use a trusted adapter. Sample cumulative counters outside the HTTP response."""
    rows = {}
    for step in inputs(denial)["steps"]:
        entered, committed = counters()
        response = post(step["access"], step["request"])
        after_entry, after_commit = counters()
        rows[step["id"]] = {
            **response,
            "dispatch": after_entry - entered,
            "effects": after_commit - committed,
        }
    return {"format": FORMAT, "denial": denial, "observations": rows}


def check(name, row):
    status, code = CASES[name]
    require(isinstance(row, dict), "expected observation")
    require(type(row["status"]) is int and row["status"] == status, "HTTP status")
    for key in ("dispatch", "effects"):
        require(type(row[key]) is int and row[key] == int(code is None), key)
    body = row["body"]
    if code is None:
        require(row["media"] == JSON, "expected JSON Reply")
        validate("core.Reply", body)
        require(body["callId"] and body["cause"], "missing Reply identity")
        require(body["outcome"]["kind"] == "success", "positive control failed")
        return

    require(row["media"] == PROBLEM, "expected Problem media type")
    validate("core.Problem", body)
    require("callId" not in body and "outcome" not in body, "expected bare Problem")
    require(body["status"] == status and body["code"] == code, "wrong Problem")
    require(body["type"] == "tag:bdp.dev,2026:problem/" + code, "wrong Problem type")
    expected_retry = "never" if status == 400 else "after-state-change"
    require(body["retry"] == expected_retry, "wrong retry hint")
    if status == 401:
        headers = row.get("headers", [])
        require(
            isinstance(headers, list)
            and any(
                isinstance(pair, list) and len(pair) == 2
                and all(isinstance(v, str) for v in pair)
                and pair[0].lower() == "www-authenticate" and pair[1].strip()
                for pair in headers
            ),
            "missing WWW-Authenticate challenge",
        )


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def provider_trace(rows, retry=None):
    """Adapt ordered instrumented traces, allowing other valid operation signatures."""
    names = ["anonymous", "denied", "accepted", "conflict", "fresh"]
    require([r["name"] for r in rows] == names, "wrong provider step order")
    for row in rows:
        validate("core.Request", row["request"])
    first, denied, accepted, conflict, fresh = (r["request"] for r in rows)
    require(same(first, accepted) and same(denied, accepted), "changed access control")
    require(isinstance(accepted.get("idempotencyKey"), str), "expected accepted key")
    require(not same(conflict["arguments"], accepted["arguments"])
            and same(conflict, {**accepted, "arguments": conflict["arguments"]}),
            "conflict must change only arguments")
    require(isinstance(fresh.get("idempotencyKey"), str)
            and fresh["idempotencyKey"] != accepted["idempotencyKey"]
            and same(fresh, {**conflict, "idempotencyKey": fresh["idempotencyKey"]}),
            "positive control must change only the key")
    if retry is not None:
        require([r["name"] for r in retry] == ["revoked", "restored"], "wrong retry order")
        require(all(same(r["request"], accepted) for r in retry), "changed retry")
        check("forbid", retry[0])
        restored = retry[1]
        for key in ("dispatch", "effects"):
            require(type(restored[key]) is int and restored[key] == 0, "retry " + key)
        require(restored["status"] == 200 and restored["media"] == JSON
                and same(restored["body"], rows[2]["body"]), "changed recovered Reply")
    return {
        "format": FORMAT,
        "denial": "forbid",
        "observations": dict(zip(("challenge", "forbid", "accept", "mismatch", "control"),
                                 rows, strict=True)),
    }


def grade(capture, denial):
    require(isinstance(capture, dict), "expected capture")
    require(capture["format"] == FORMAT and capture["denial"] == denial, "wrong profile")
    names = [step["id"] for step in inputs(denial)["steps"]]
    rows = capture["observations"]
    if not isinstance(rows, dict) or set(rows) != set(names):
        raise Incomplete("expected exactly " + ", ".join(names))
    failures = []
    for name in names:
        try:
            check(name, rows[name])
        except Failure as error:
            failures.append(f"{name}: {error}")
    if failures:
        raise Failure(", ".join(failures))
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", action="store_true")
    mode.add_argument("--grade", type=Path, metavar="CAPTURE")
    mode.add_argument("--provider-trace", type=Path)
    parser.add_argument("--retry-trace", type=Path)
    parser.add_argument("--denial", choices=("forbid", "conceal"), default="forbid")
    args = parser.parse_args()
    if args.retry_trace and not args.provider_trace:
        parser.error("--retry-trace requires --provider-trace")
    if args.provider_trace and args.denial != "forbid":
        parser.error("ordered provider traces require forbid")
    if args.inputs:
        print(json.dumps(inputs(args.denial), indent=2))
        return 0
    try:
        if args.provider_trace:
            observed = provider_trace(
                decode(args.provider_trace.read_bytes()),
                decode(args.retry_trace.read_bytes()) if args.retry_trace else None,
            )
        else:
            observed = decode(args.grade.read_bytes())
        names = grade(observed, args.denial)
        if args.retry_trace:
            names.extend(["revoked", "restored"])
    except Failure as error:
        print("FAIL", error)
        return 1
    except (Incomplete, KeyError, TypeError, OSError, ValueError) as error:
        print("INCOMPLETE", error)
        return 2
    print("PASS", ", ".join(names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
