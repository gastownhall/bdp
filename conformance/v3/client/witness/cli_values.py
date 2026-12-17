"""Exercise JSON results, every optional argument and adverse HTTP replies."""

import hashlib
import json
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

from jsonschema import ValidationError

from .cli_package import (
    PIN,
    REFLECT,
    Contracts,
    arguments,
    canonical,
    client,
    digest,
    fixture,
    hints,
    prefix,
    unique,
    valid_request,
)
from .cli_samples import sample
from .frozen import valid


def envelope(outcome):
    return dict(cause="v3", callId="v3-sample", outcome=outcome)


def route(path):
    return "/sys/packages/" + path + "/-/call"


def success(c):
    replies = {}
    for name, types in c.types.items():
        value = sample(c, types["returns"])
        reply = envelope(dict(kind="success", value=value))
        c.validate("core.Reply", reply)
        replies[route(name)] = dict(status=200, body=reply)
    return replies


def option(kind, p, value):
    cli = hints(p)
    flag = cli.get("flag", p["name"])
    if kind == "bdp":
        flag = re.sub("([A-Z])", r"-\1", flag).lower()
    if p["type"] == "bool":
        return ["--" + flag + "=" + canonical(value)]
    if kind == "bdp" and p["type"].startswith("[") and "positional" not in cli:
        item = value[0]
        if isinstance(item, str):
            word = item
        elif p["type"] == "[ SortKey ]":
            word = '"' + canonical(item).replace('"', '""') + '"'
        elif p["type"].startswith("[ ref<"):
            word = canonical(value)
        else:
            word = canonical(item)
    elif isinstance(value, str) and p["type"] != "any":
        word = value
    elif p["type"].startswith("ref<"):
        word = value["id"]
    elif "positional" in cli and p["type"].startswith("[ ref<"):
        word = value[0]["id"]
    else:
        word = canonical(value)
    return [word] if "positional" in cli else ["--" + flag, word]


def check_settlement(proc, label, response):
    """Frozen CLI §10. Preserve a wrapped or direct Problem/Outcome on either channel."""
    errors = []
    expected_exit = {
        "failure": 4,
        "fault": 4,
        "problem": 4,
        "future": 5,
        "canceled": 0,
        "gateway": 5,
        "empty-503": 5,
        "lost-reply": 5,
    }.get(label)
    if expected_exit is not None and proc.returncode != expected_exit:
        errors.append("expected exit " + str(expected_exit))
    if label in ("failure", "fault", "problem", "future", "canceled"):
        body = response["body"]
        expected = body.get("outcome", body)
        for channel in (proc.stdout, proc.stderr):
            try:
                value = json.loads(channel, object_pairs_hook=unique)
                if canonical(value) == canonical(expected):
                    break
                if label == "problem":
                    # The CLI may wrap a bare Problem in a single field.
                    if isinstance(value, dict) and set(value) == {"problem"}:
                        value = valid("Problem", value["problem"])
                    else:
                        continue
                else:
                    value = valid("Reply", value)["outcome"]
                if canonical(value) == canonical(expected):
                    break
            except (ValueError, ValidationError):
                pass
        else:
            errors.append("lost Problem or Outcome body")
    return errors


def run_case(invoke, argv, target, expected, value, mode="success", settlement=None):
    errors = []
    record = dict(argv=argv, target=target, errors=errors, expected=expected)
    if settlement:
        record["response"] = settlement[1]
    try:
        proc, events = (
            invoke(argv, "demo-sample\n") if mode == "stdin" else invoke(argv)
        )
        if mode == "stdin":
            record["stdin"] = "demo-sample\n"
            mode = "success"
    except (subprocess.TimeoutExpired, ValueError) as exc:
        errors.append(type(exc).__name__)
        return record
    record["exit"] = proc.returncode
    calls = [e for e in events if e[0] == "POST" and e[1] != REFLECT]
    record["routes"] = [e[1] for e in calls]
    if record["routes"] != [target]:
        errors.append(
            "no dispatch" if not calls else "unexpected dispatch count or target"
        )
    keys = []
    for _, _, raw in calls:
        try:
            req = json.loads(raw, object_pairs_hook=unique)
            if not valid_request(req):
                errors.append("invalid Request")
                continue
            keys.append(req["idempotencyKey"])
            record["actual"] = req["arguments"]
            if canonical(expected) != canonical(req["arguments"]):
                errors.append("argument mismatch")
        except ValueError:
            errors.append("invalid JSON request")
    if len(keys) > 1 and any(k != keys[0] for k in keys):
        errors.append("retry changed key")
    if mode == "success" and calls:
        if proc.returncode != 0:
            errors.append("success exit")
        try:
            result = json.loads(proc.stdout, object_pairs_hook=unique)
            if canonical(result) != canonical(value):
                errors.append("changed JSON result")
        except ValueError:
            errors.append("invalid JSON output")
    elif mode != "success":
        if settlement:
            label, response = settlement
            record["stdout"] = proc.stdout[:640]
            record["stderr"] = proc.stderr[:640]
            errors.extend(check_settlement(proc, label, response))
        if (
            proc.returncode <= 0
            and (not settlement or settlement[0] != "canceled")
            or not (proc.stdout + proc.stderr).strip()
        ):
            errors.append("false success or silent error")
    if errors or mode == "error":
        record["diagnostic"] = (proc.stderr or proc.stdout)[:220]
    return record


def vectors(c, kind, cwd):
    for row in c.calls:
        path = row["path"]
        args, want, defaults = arguments(kind, row, cwd)
        start = prefix(kind, row)
        expected = {**defaults, **want}
        yield path, path, start + args + ["--json"], expected, "success"
        for p, (key, t) in zip(
            row["parameters"], c.types[path]["parameters"], strict=True
        ):
            if p["required"]:
                continue
            if p["name"] != key:
                raise ValueError("parameter mismatch")
            values = [False, True] if t == "builtin.bool" else [sample(c, t)]
            for i, v in enumerate(values):
                cmd = start + args + option(kind, p, v) + ["--json"]
                mode = "success"
                expected_case = {**expected, key: v}
                if hints(p).get("source") == {"stdin": True}:
                    cmd = start + args + ["--flags=true", "--json"]
                    expected_case["flags"] = True
                    mode = "stdin"
                yield path + "#" + key + "/" + str(i), path, cmd, expected_case, mode


def adverse(c):
    problem = dict(
        type="tag:bdp.dev,2026:problem/invalid-parameter",
        title="invalid-parameter",
        status=400,
        code="invalid-parameter",
        retry="never",
        detail="v3 refusal",
    )
    c.validate("core.Problem", problem)
    for label, outcome in [
        ("failure", dict(kind="failure", error="v3-failure")),
        ("fault", dict(kind="fault", problem=problem)),
        ("canceled", dict(kind="canceled", reason="v3-canceled")),
        ("future", dict(kind="v3-future")),
    ]:
        body = envelope(outcome)
        c.validate("core.Reply", body)
        yield (
            label,
            dict(
                status={"failure": 409, "fault": 400, "canceled": 202}.get(label, 200),
                body=body,
            ),
        )
    yield "gateway", dict(status=502, raw="upstream unavailable", media="text/plain")
    yield "empty-503", dict(status=503, raw="")
    yield "empty-200", dict(status=200, raw="")
    yield "bare-200", dict(status=200, body=problem)
    yield "problem", dict(status=400, body=problem)
    yield "truncated", dict(status=200, raw='{"outcome":')
    yield "missing-outcome", dict(status=200, body={"cause": "v3", "callId": "c"})
    yield "missing-value", dict(status=200, body=envelope(dict(kind="success")))
    yield "lost-reply", dict(drop=True)


def main(kind, binary):
    if kind not in ("bd", "bd-reflected", "bdp"):
        raise ValueError("use bd, bd-reflected or bdp")
    binary = str(Path(binary).resolve(strict=True))
    with open(binary, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    c = Contracts()
    catalog = fixture(c)
    replies = success(c)
    records = {}
    with client(kind, binary, catalog + [replies]) as (invoke, cwd):
        for key, path, cmd, want, mode in vectors(c, kind, cwd):
            if key in records:
                raise ValueError("duplicate case")
            value = replies[route(path)]["body"]["outcome"]["value"]
            records[key] = run_case(invoke, cmd, route(path), want, value, mode)
    path = "stdlib/show"
    row = next(r for r in c.calls if r["path"] == path)
    faults = dict(adverse(c))
    for label, response in faults.items():
        variant = deepcopy(catalog)
        if label == "failure":
            member = variant[2]["/sys/packages/" + path]
            member["body"]["signature"]["failure"] = dict(kind="scalar", of="string")
            member["id"]["rev"] = digest(canonical(member["body"]).encode())
            c.validate("core.Operation", member["body"])
        with client(kind, binary, variant + [{route(path): response}]) as (invoke, cwd):
            records["http/" + label] = run_case(
                invoke,
                prefix(kind, row) + ["demo-a", "--json"],
                route(path),
                dict(scope=None, refs=[dict(id="demo-a")]),
                None,
                "error",
                (label, response),
            )
    print(
        json.dumps(
            dict(
                client=kind,
                sha256=sha,
                target=PIN,
                records=records,
                fixtures=digest(canonical([catalog, replies, faults]).encode()),
            ),
            indent=2,
        )
    )
    return int(any(r["errors"] for r in records.values()))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
