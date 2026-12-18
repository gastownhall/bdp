"""Replay a reviewed package of independent named Calls against a disposable peer."""

import json
import re
import sys
from pathlib import Path
from uuid import uuid4

from jsonschema import ValidationError

from .corpus import SAFE, Runner
from .frozen import PIN, ROOT, Contracts, canonical, digest, read
from .service_smoke import provider


def require(ok, message):
    if not ok:
        raise ValueError(message)


def decode(data):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate JSON key")
        return obj

    obj = json.loads(data, object_pairs_hook=unique)
    canonical(obj)  # Reject non-finite numbers, including overflow.
    return obj


class Peer(Runner):
    decode = staticmethod(decode)


def tokens(path):
    require(
        isinstance(path, str)
        and (not path or path.startswith("/"))
        and not re.search("~(?![01])", path),
        "bad JSON pointer",
    )
    return [x.replace("~1", "/").replace("~0", "~") for x in path.split("/")[1:]]


MISSING = object()


def lookup(body, path):
    for key in tokens(path):
        if isinstance(body, list):
            require(re.fullmatch("0|[1-9][0-9]*", key), "invalid array index")
            body = body[int(key)] if int(key) < len(body) else MISSING
        elif isinstance(body, dict):
            body = body.get(key, MISSING)
        else:
            raise TypeError("non-container in " + path)
        if body is MISSING:
            return MISSING
    return body


def preflight(cases, lock, lines):
    ids = [c["id"] for c in cases]
    require(ids and ids == lock["ids"] and len(ids) == len(set(ids)), "case inventory")
    for c in cases:
        require(
            set(c) == {"id", "operation", "arguments", "expect", "sources"}
            and re.fullmatch("[a-zA-Z0-9_-]+", c["id"])
            and isinstance(c["arguments"], dict),
            "case shape",
        )
        op = c["operation"]
        require(
            SAFE.fullmatch(op) and lock["routes"].get(op) == "sys/packages/" + op,
            "unreviewed route",
        )
        require(isinstance(c["sources"], list) and c["sources"], "missing citations")
        for ref in c["sources"]:
            m = re.fullmatch(r"([\w-]+):(\d+)(?:-(\d+))?", ref)
            require(
                m and 1 <= int(m[2]) <= int(m[3] or m[2]) <= lines.get(m[1], 0),
                "bad citation " + ref,
            )
        e = c["expect"]
        absent = e.get("absent", [])
        require(
            set(e) <= {"status", "eq", "absent"}
            and type(e["status"]) is int
            and 100 <= e["status"] <= 599
            and isinstance(e["eq"], dict)
            and e["eq"]
            and isinstance(absent, list),
            "expectation shape",
        )
        require(
            len(set(absent)) == len(absent) and not set(absent).intersection(e["eq"]),
            "conflicting pointers",
        )
        for p in [*absent, *e["eq"]]:
            tokens(p)


def plan(folder):
    raw = (folder / "manifest.json").read_bytes()
    lock = decode(raw)
    data = (folder / "corpus.json").read_bytes()
    require(
        lock["pin"] == PIN and digest(data) == lock["sha256"], "corpus or pin drift"
    )
    lines = {}
    for name, (path, sha) in lock["sources"].items():
        doc = read(path)
        require(digest(doc) == sha, "source drift")
        lines[name] = len(doc.splitlines())
    payload = decode(data)
    require(set(payload) <= {"cases", "questions"}, "unknown corpus field")
    preflight(payload["cases"], lock, lines)
    return payload["cases"], lock, digest(raw)


def grade(contracts, status, body, e):
    errors = []
    if status != e["status"]:
        errors.append(["HTTP", e["status"], status])
    schema = (
        "core.Problem"
        if isinstance(body, dict) and "outcome" not in body and status >= 400
        else "core.Reply"
    )
    try:
        contracts.validate(schema, body)
    except ValidationError as exc:
        errors.append([schema, list(exc.absolute_path), exc.validator])
    for p in [*e["eq"], *e.get("absent", [])]:
        want = e["eq"].get(p, MISSING)
        try:
            got = lookup(body, p)
        except (ValueError, TypeError) as exc:
            errors.append([p, str(exc)])
            continue
        if got is MISSING or want is MISSING:
            if got is not want:
                errors.append(
                    [p, "missing" if got is MISSING else "unexpectedly present"]
                )
        elif canonical(got) != canonical(want):
            errors.append([p, want, canonical(got)[:160]])
    return errors


def run(kind, binary, package="stdlib"):
    folder = ROOT / "fixtures" / package
    cases, lock, manifest = plan(folder)
    baseline = (ROOT / "fixtures/baseline.json").read_bytes()
    sha, revision, model = decode(baseline)[kind]
    require(digest(Path(binary).read_bytes()) == sha, "binary drift")
    contracts = Contracts()
    rows = []
    with provider(kind, binary) as (port, actual):
        peer = Peer(port, contracts)
        peer.setup()
        require(
            (sha, revision, model) == (actual, peer.revision, peer.model),
            "profile drift",
        )
        for c in cases:
            op = c["operation"]
            route = lock["routes"][op]
            row = {"id": c["id"], "path": "/" + route + "/-/call"}
            rows.append(row)
            if peer.catalog.get(op) != route:
                row["errors"] = [["missing installed operation", op]]
                continue
            request = {
                "arguments": c["arguments"],
                "idempotencyKey": uuid4().hex,
                "provenance": {"principals": [{"id": "urn:v3:runner"}]},
            }
            contracts.validate("core.Request", request)
            status, body = peer.exchange(row["path"], "POST", request)
            if isinstance(body, dict):
                outcome = body.get("outcome")
                if isinstance(outcome, dict):
                    row["outcome"] = outcome.get("kind")
                    if outcome.get("kind") == "fault":
                        row["diagnostic"] = canonical(outcome)[:450]
                    elif status != c["expect"]["status"]:
                        row["valueType"] = type(outcome.get("value")).__name__
                elif "code" in body:
                    row["problem"] = body["code"]
            row.update(
                status=status, errors=grade(contracts, status, body, c["expect"])
            )
    print(
        json.dumps(
            {
                "target": PIN,
                "provider": kind,
                "binary": sha,
                "advertised": revision,
                "model": model,
                "baseline": digest(baseline),
                "manifest": manifest,
                "corpus": lock["sha256"],
                "cases": rows,
            },
            indent=2,
        )
    )
    return int(any(row["errors"] for row in rows))


if __name__ == "__main__":
    try:
        sys.exit(run(*sys.argv[1:]))
    except Exception as exc:  # noqa: BLE001 - CLI maps incomplete runs to exit 2.
        print(
            json.dumps(
                {
                    "incomplete": True,
                    "error": type(exc).__name__,
                    "detail": str(exc)[:200],
                }
            )
        )
        sys.exit(2)
