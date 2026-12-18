"""Non-blind inventory13 feature isolation. Report observations without grading."""

import json
import sys
from pathlib import Path
from uuid import uuid4

from .service_cases import ROOT, Contracts, Peer, decode, digest, provider, require


def equality(assignee):
    return {
        "kind": "all",
        "of": [
            {
                "kind": "cond",
                "condition": {
                    "kind": "compare",
                    "field": ["body", "assignee"],
                    "op": "eq",
                    "value": assignee,
                },
            }
        ],
    }


def run(binary):
    sha, revision, model = decode((ROOT / "fixtures/baseline.json").read_bytes())["bd"]
    require(digest(Path(binary).read_bytes()) == sha, "wrong binary")
    contracts = Contracts()
    with provider("bd", binary) as (port, actual):
        peer = Peer(port, contracts)
        peer.setup()
        require(
            (actual, peer.revision, peer.model) == (sha, revision, model),
            "wrong profile",
        )
        for step in decode((ROOT / "cases/issue-seed.json").read_bytes()):
            peer.execute(step)
        seed = peer.saved["initial"]
        issue = {"id": seed["id"]["id"]}
        intrinsic = {"id": "sys/capabilities"}
        status, caps = peer.exchange("/sys/capabilities")
        require(status == 200, "missing intrinsic")
        rows = []

        def probe(name, op, **args):
            path = "/" + peer.catalog["stdlib/" + op] + "/-/call"
            request = {
                "arguments": {"scope": None, **args},
                "idempotencyKey": uuid4().hex,
                "provenance": {"principals": [{"id": "urn:v3:runner"}]},
            }
            contracts.validate("core.Request", request)
            status, body = peer.exchange(path, "POST", request)
            outcome = body.get("outcome", {})
            value = outcome.get("value")
            if op == "show" and value:
                value = {
                    k: [v["ref"]["id"] for v in value[k]] for k in ["found", "missing"]
                }
            if op == "list" and isinstance(value, list):
                value = [v.get("id", {}).get("id") for v in value]
            rows.append(
                {
                    "name": name,
                    "status": status,
                    "path": path,
                    "arguments": request["arguments"],
                    "kind": outcome.get("kind"),
                    "value": value,
                    "detail": outcome.get("problem", body).get("detail"),
                }
            )

        probe("alone", "show", refs=[intrinsic])
        probe("paired", "show", refs=[issue, intrinsic])
        probe("hit", "show", refs=[issue])
        probe("omit", "show", refs=[issue], select={"omit": ["/body/assignee"]})
        probe("list-hit", "list")
        probe("include", "list", select={"include": ["/type"]})
        probe(
            "missing",
            "list",
            where={
                "kind": "all",
                "of": [
                    {"kind": "cond", "condition": {"kind": "missing", "field": ["id"]}}
                ],
            },
            limit=1,
        )
        for user in ["alex", "nobody-v3"]:
            probe("plain-" + user, "count", where=equality(user))
            probe(
                "group-" + user,
                "count",
                where=equality(user),
                groupBy=["body", "status"],
            )
        require(peer.exchange("/" + issue["id"]) == (200, seed), "changed seed")
        print(
            json.dumps(
                {
                    "binary": sha,
                    "advertised": revision,
                    "seedUnchanged": True,
                    "capabilitiesGET": status,
                    "intrinsicType": caps["type"],
                    "intrinsicId": caps["id"],
                    "rows": rows,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    run(*sys.argv[1:])
