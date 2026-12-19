"""Client replay on two frozen disposable Beads providers."""

import json
import sys
from pathlib import Path

from .bounds import SHA, SOURCE, call
from .five import BASE, disposable
from .frozen import canonical, digest
from .joined import verify
from .service_cases import decode, require
from .set1_client import capture
from .set1_protocol import exchange

CLIENT = (
    "070c0a8da6f1c493e91f60e7d3f0567bc75c3de6",
    "5b58e3cf14c7a5f99c07742d34dcef8ae739246f962e280bdf2dedf532f1bbf1",
)
FROZEN = (
    "840b4b250857968d4707d7c23afc8f94c79d50f9",
    "ee259c20b5758aabc3a49bee30107091d16c7b58fa2ef7a37aabede912962b04",
)


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(a.keys() | b.keys()):
            child = path + "/" + k.replace("~", "~0").replace("/", "~1")
            if k not in a or k not in b:
                yield {"path": child, "missing": "create" if k not in a else "get"}
            else:
                yield from differences(a[k], b[k], child)
    elif canonical(a) != canonical(b):
        yield {"path": path, "create": a, "get": b}


def replay(client, provider, source, sha):
    require(digest(Path(provider).read_bytes()) == sha, "provider drift")
    drift = []
    with disposable(provider) as (stack, _, _, port):
        for title in ("Zulu", "Alpha"):
            status, _, reply = call(
                port, "create", {"type": "issue/task", "body": {"title": title}}
            )
            require(status == 200 and reply["outcome"]["kind"] == "success", "create")
            created = reply["outcome"]["value"]
            ident = created["id"]["id"]
            status, _, raw = exchange(port, ident)
            expected = decode(raw)
            require(
                status == 200
                and expected["id"]["id"] == ident
                and expected["body"]["title"] == title,
                "get",
            )
            drift.append(list(differences(created, expected)))
        result = capture(
            stack, port, client, ident, expected, BASE.rstrip("/"), pin=CLIENT
        )
        return {"beads": source, "binary": sha, "createVsGet": drift, "client": result}


def run(client, frozen, bounds, folder):
    result = verify(Path(folder))
    result["runtime"] = "client-only"
    result["runs"] = [
        replay(client, frozen, *FROZEN),
        replay(client, bounds, SOURCE, SHA),
    ]
    print(json.dumps(result, indent=2))
    return int(
        any(not c["passed"] for row in result["runs"] for c in row["client"]["cases"])
    )


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
