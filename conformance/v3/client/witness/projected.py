"""Observe projected command generation and named Call requests on loopback."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from .frozen import PIN, contracts, valid

REFLECT = "/sys/packages/stdlib/reflect/-/call"
CONTEXT = "/sys/packages/asbuilt/getContext/-/call"


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate request key")
    return dict(pairs)


def invocation(binary, argv, home, cwd, url=None):
    env = dict(
        PATH="/usr/bin:/bin",
        HOME=str(home),
        BD_DISABLE_METRICS="1",
        BD_DISABLE_EVENT_FLUSH="1",
    )
    if url:
        env["BDP_SCOPE"] = url
    return subprocess.run(
        [binary, *argv],
        cwd=cwd,
        env=env,
        timeout=6,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )


def exercise(kind, binary, binding, operation, word, parameter, flag):
    body = dict(
        memberName=operation,
        safe=True,
        about="Measure a sample.",
        signature=dict(
            parameters=[
                dict(
                    name=parameter, required=True, type=dict(kind="scalar", of="string")
                ),
                dict(
                    name="sealed", required=False, type=dict(kind="scalar", of="bool")
                ),
            ],
            success=dict(kind="scalar", of="string"),
        ),
    )
    address = "/sys/packages/" + binding + "/" + operation
    bd = kind == "bd"
    prefix = ["package", binding, operation] if bd else ["reflected", word]
    base = ["--" + (parameter if bd else flag), "rose quartz"]
    expected = {parameter: "rose quartz"}
    cases = [
        ("help", ["--help"], None),
        ("omitted", base, expected),
        ("false", base + ["--sealed=false"], dict(expected, sealed=False)),
        ("true", base + ["--sealed=true"], dict(expected, sealed=True)),
        ("missing", [], None),
        ("unknown", base + ["--bogus"], None),
    ]
    rows = []
    from .cli_package import client, fixture

    catalog = fixture(contracts())
    member = dict(
        id=dict(id=address[1:], rev="v1"),
        type="operation",
        storageClass="intrinsic",
        authority=catalog[1]["authority"],
        body=body,
    )
    valid("Resource", member)
    valid("Operation", body)
    catalog[2] = {address: member}
    reply = valid(
        "Reply",
        dict(
            cause="probe", callId="probe", outcome=dict(kind="success", value="violet")
        ),
    )
    catalog.append({address + "/-/call": dict(status=200, body=reply)})
    with client(kind, binary, catalog) as (invoke, _):
        for name, args, want in cases:
            argv = prefix + args + (["--json"] if bd and name != "help" else [])
            try:
                result, seen = invoke(argv)
            except (ValueError, subprocess.TimeoutExpired) as exc:
                rows.append(
                    dict(
                        case=name,
                        argv=argv,
                        reflected=False,
                        errors=[type(exc).__name__],
                    )
                )
                continue
            calls = [e for e in seen if e[0] == "POST" and e[1] != REFLECT]
            errors = []
            actual = []
            for _, route, raw in calls:
                try:
                    req = json.loads(raw, object_pairs_hook=unique)
                except ValueError:
                    req = None
                if not isinstance(req, dict):
                    errors.append("invalid Core Request")
                    continue
                actual.append([route, req.get("arguments")])
                if not valid_request(req):
                    errors.append("invalid Core Request")
            if want is None:
                if calls:
                    errors.append("unexpected dispatch")
                if name == "help":
                    if result.returncode or not all(
                        s in result.stdout for s in [prefix[-1], base[0], "--sealed"]
                    ):
                        errors.append("incomplete help")
                elif result.returncode <= 0:
                    errors.append("missing refusal")
            else:
                if json.dumps(actual, sort_keys=True) != json.dumps(
                    [[address + "/-/call", want]], sort_keys=True
                ):
                    errors.append("wrong dispatch or arguments")
                if result.returncode or "violet" not in result.stdout:
                    errors.append("missing success")
            rows.append(
                dict(
                    case=name,
                    argv=argv,
                    exit=result.returncode,
                    calls=actual,
                    reflected=any(e[1] == REFLECT for e in seen),
                    errors=errors,
                    diagnostic=result.stderr[:180] if errors else "",
                )
            )
        if not any(row["reflected"] for row in rows):
            raise RuntimeError("no reflection observed")
    return rows


def valid_request(req):
    from jsonschema import ValidationError

    try:
        valid("Request", req)
        return True
    except ValidationError:
        return False


if __name__ == "__main__":
    kind, path = sys.argv[1:]
    if kind not in ("bd", "bdp"):
        raise SystemExit("use bd or bdp")
    binary = str(Path(path).resolve(strict=True))
    with open(binary, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    rows = []
    for package in [
        ("flora", "findPetal", "find-petal", "colorName", "color-name"),
        ("kiln", "inspectTile", "inspect-tile", "glazeCode", "glaze-code"),
    ]:
        rows.extend(exercise(kind, binary, *package))
    print(json.dumps(dict(pin=PIN, client=kind, sha256=digest, rows=rows), indent=2))
    sys.exit(int(any(r["errors"] for r in rows)))
