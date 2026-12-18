"""Raw Core list boundary replay against one pinned disposable Beads service."""

import http.client
import json
import sys
from pathlib import Path
from uuid import uuid4

from .five import BASE, CORE, HOST, disposable
from .frozen import canonical, digest
from .joined import verify
from .service_cases import decode, require

SOURCE = "8024af718f3647ae662fec089f95864b95db81f3"
SHA = "ca167f20212dba54c85d4fc206e485aa41fcb81b30e5c4b9608ca2ac58d1951d"


def call(port, member, args):
    payload = {
        "arguments": args,
        "idempotencyKey": uuid4().hex,
        "provenance": {"principals": [{"id": "urn:v3:runner"}]},
    }
    conn = http.client.HTTPConnection(HOST, port, timeout=90)
    try:
        conn.request(
            "POST",
            CORE + member + "/-/call",
            canonical(payload),
            {"Content-Type": "application/json", "Accept": "application/json"},
        )
        r = conn.getresponse()
        raw = r.read()
        return r.status, r.getheader("Content-Type", "").split(";")[0], decode(raw)
    finally:
        conn.close()


def run(binary, folder):
    report = verify(Path(folder))
    require(digest(Path(binary).read_bytes()) == SHA, "wrong binary")
    report.update(runtime="Core list bounds", binary=SHA, beads=SOURCE, checks=[])
    ids = set()
    with disposable(binary) as (_, _, _, port):
        conn = http.client.HTTPConnection(HOST, port, timeout=20)
        conn.request("GET", BASE + "sys/packages/core/list")
        member = decode(conn.getresponse().read())
        conn.close()
        require(member["body"]["limits"]["maxLimit"] == 1000, "wrong maximum")

        def seed(n):
            for i in range(len(ids), n):
                status, _, body = call(
                    port,
                    "create",
                    {"type": "issue/task", "body": {"title": "Bounds " + str(i)}},
                )
                require(status == 200, str(body)[:230])
                ident = body["outcome"]["value"]["id"]["id"]
                require(ident not in ids, "duplicate seed")
                ids.add(ident)
                if len(ids) % 100 == 0:
                    print("seeded", len(ids), file=sys.stderr, flush=True)

        status, _, reply = call(port, "list", {})
        intrinsic = sorted(v["id"]["id"] for v in reply["outcome"]["value"])
        require(
            status == 200
            and intrinsic
            == sorted(
                ["sys/capabilities"]
                + [
                    "sys/packages/core/" + op
                    for op in ("create", "show", "list", "update", "delete")
                ]
            ),
            "unexpected initial store",
        )
        report["initialIds"] = intrinsic
        task = {"kind": "compare", "field": ["type"], "op": "eq", "value": "issue/task"}

        def probe(limit, kind, where=None):
            args = {} if limit is None else {"limit": limit}
            if kind != "bare":
                args["where"] = [task, *(where or [])]
            status, media, body = call(port, "list", args)
            row = {
                "seededIssues": len(ids),
                "args": args,
                "status": status,
                "media": media,
                "expected": kind,
            }
            outcome = body.get("outcome", {})
            if kind == "bare":
                row["problem"] = body
                ok = (
                    status == 400
                    and media == "application/problem+json"
                    and body.get("status") == 400
                    and body.get("code") == "invalid-parameter"
                    and "outcome" not in body
                    and "callId" not in body
                )
            elif kind == "overflow":
                row["fault"] = outcome.get("problem")
                row["hasCallId"] = bool(body.get("callId"))
                ok = (
                    outcome.get("kind") == "fault"
                    and row["fault"]["code"] == "limit-exceeded"
                    and "value" not in outcome
                    and row["hasCallId"]
                    and status == row["fault"]["status"]
                )
            else:
                vals = outcome.get("value", [])
                found = {v["id"]["id"] for v in vals}
                row["count"] = len(vals)
                ok = (
                    status == 200
                    and outcome.get("kind") == "success"
                    and isinstance(outcome.get("value"), list)
                    and len(found) == len(vals) == kind
                    and found <= ids
                )
                if where:
                    ok = ok and all(v["body"]["title"] != "Bounds 1000" for v in vals)
            row["passed"] = ok
            report["checks"].append(row)

        for n in [0, 1000, 1001]:
            seed(n)
            for limit in [-1, 1001]:
                probe(limit, "bare")
            for limit in [None, 0]:
                probe(limit, n if n <= 1000 else "overflow")
            probe(1000, min(n, 1000))
        probe(
            0,
            1000,
            [
                {
                    "kind": "compare",
                    "field": ["body", "title"],
                    "op": "ne",
                    "value": "Bounds 1000",
                }
            ],
        )
        print(json.dumps(report, indent=2), flush=True)
    return int(any(not row["passed"] for row in report["checks"]))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
