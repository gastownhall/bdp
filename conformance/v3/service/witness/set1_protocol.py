"""Raw HTTP probes. Preserve duplicate JSON names until the peer decodes them."""

import http.client
from uuid import uuid4

from .five import BASE, CORE, HOST
from .frozen import canonical
from .service_cases import decode


def exchange(
    port,
    path,
    body=None,
    accept="application/json",
    *,
    base=BASE,
    media="application/json",
):
    c = http.client.HTTPConnection(HOST, port, timeout=12)
    try:
        c.request(
            "GET" if body is None else "POST",
            base + path,
            body,
            {"Content-Type": media, "Accept": accept},
        )
        r = c.getresponse()
        return r.status, r.getheader("Content-Type", "").split(";")[0], r.read()
    finally:
        c.close()


def protocol(port, *, expected_ids=None):
    rows = []

    def check(case, source, observed, expected):
        rows.append(
            {
                "case": case,
                "requirement": source,
                "observed": observed,
                "expected": expected,
                "passed": canonical(observed) == canonical(expected),
            }
        )

    def read(path):
        status, _, data = exchange(port, path)
        return status, decode(data)

    status, desc = read("")
    check(
        "root", "service-descriptor-root", [status, desc.get("version")], [200, "0.2.3"]
    )
    status, caps = read("sys/capabilities")
    basis = caps["body"].get("basis", {})
    check(
        "capabilities",
        "capabilities-served-as-rep",
        [status, sorted(caps["body"]), sorted(set(basis) & {"list", "show"})],
        [200, ["basis", "scope"], ["list", "show"]],
    )
    for base in (BASE, "/"):
        code, _, data = exchange(port, "sys/capabilities", base=base)
        offered = decode(data)["body"].get("basis", {})
        check(
            base + "basis",
            "capabilities-presence-means-support",
            [code, sorted(offered)],
            [200, sorted(basis)],
        )
        for name in (
            "types",
            "operations",
            "changes",
            "export",
            "import",
            "revisions",
            "unknown",
        ):
            if name in offered:
                continue
            path = {
                "unknown": "absent-v3-id",
                "revisions": "sys/capabilities/-/revisions",
                "import": "-/import?dryRun=true",
            }.get(name, "-/" + name)
            backup = '{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a"}\n{"kind":"export-end","count":0}\n'
            code, media, payload = exchange(
                port,
                path,
                backup if name == "import" else None,
                accept="*/*",
                base=base,
                media="application/jsonl" if name == "import" else "application/json",
            )
            try:
                problem = decode(payload) if code >= 400 else {}
            except ValueError:
                problem = {}
            if not isinstance(problem, dict):
                problem = {}
            check(
                base + "absent-" + name,
                "show-resolution"
                if name == "unknown"
                else "capabilities-presence-means-support",
                [
                    code,
                    problem.get("code"),
                    media,
                    "outcome" in problem or "callId" in problem,
                ],
                [
                    404 if name == "unknown" else 501,
                    "resource-not-found"
                    if name == "unknown"
                    else "capability-not-supported",
                    "application/problem+json",
                    False,
                ],
            )
    rows_expected = ["sys/capabilities"] + [
        "sys/packages/core/" + n for n in ["create", "delete", "list", "show", "update"]
    ]

    if expected_ids is not None:
        rows_expected = sorted(expected_ids)

    def ids(records):
        return [r["id"]["id"] for r in records]

    status, first = read("-/list?limit=2")
    check("window", "list-window", [status, ids(first)], [200, rows_expected[:2]])
    status, second = read("-/list?after=sys%2Fpackages%2Fcore%2Fcreate&limit=2")
    check("exclusive", "list-live", [status, ids(second)], [200, rows_expected[2:4]])
    for suffix, want in [("limit=2", first), ("after=zzz", [])]:
        status, media, data = exchange(
            port, "-/list?" + suffix, accept="application/jsonl"
        )
        try:
            matches = [decode(line) for line in data.splitlines()] == want and (
                data.endswith(b"\n") if want else not data
            )
        except ValueError:
            matches = False
        check(
            "jsonl-" + suffix,
            "3.3/4.3",
            [status, media, matches],
            [200, "application/jsonl", True],
        )
    path = CORE.removeprefix(BASE) + "create/-/call"
    inputs = {
        "duplicate": r'{"type":"issue/task","\u0074ype":"issue/task","body":{"title":"duplicate"}}',
        "array": "[]",
        "missing": "{}",
        "unknown": '{"type":"issue/task","scope":null}',
        "null": '{"type":null}',
        "wrong": '{"type":false}',
    }
    for key, args in inputs.items():
        wire = '{"idempotencyKey":"' + uuid4().hex + '","arguments":' + args + "}"
        status, media, raw = exchange(port, path, wire)
        value = decode(raw)
        check(
            key,
            "call-input",
            [status, media, value.get("code"), "outcome" in value, "callId" in value],
            [
                400,
                "application/problem+json",
                "malformed-request"
                if key in ("duplicate", "array")
                else "invalid-parameter",
                False,
                False,
            ],
        )
    status, items = read("-/list?limit=20")
    check(
        "no-new-resources",
        "call-dispatch-rule",
        [status, ids(items)],
        [200, rows_expected],
    )
    return rows
