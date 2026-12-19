"""Independent isolated identity replay and keyed body round trips."""

import json
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from jsonschema import Draft202012Validator

from .frozen import canonical, digest
from .identity_cases import FOREIGN, exercise
from .operation_probe import postgres
from .rc6_reads import run as verify
from .service_cases import decode, require
from .service_smoke import launch
from .set1_protocol import exchange
from .set1_trial import MODEL_RENAME

SOURCE = "0a5c0eaa04f8d517bf9bc225a7e5348378de5d85"
SHA = "4b0e6b270379bc6fbcc0617e600855ad7829a95377dbcccdbd41edddc4a463d5"
CASES = {
    "far": {"scope": FOREIGN, "id": "far"},
    "pinned": {"scope": FOREIGN, "id": "pinned", "rev": "r3"},
    "data": {"id": "data", "caption": "plain"},
    "bare": {"id": "bare"},
}


@contextmanager
def server(binary, name):
    with (
        postgres() if name == "pg" else tempfile.TemporaryDirectory() as db,
        tempfile.TemporaryDirectory() as home,
        launch(
            [
                binary,
                "--scope",
                "rust:" + name + ":" + ("demo" if name == "inmem" else db),
                "serve",
                "--rc6",
                "--bind",
            ],
            home,
            {"HOME": home, "PATH": os.environ["PATH"]},
        ) as port,
    ):
        yield port


def roundtrip(port, defs, key, link, model):
    def valid(name, value):
        return Draft202012Validator(
            {"$defs": defs, "$ref": "#/$defs/core." + name}
        ).is_valid(value)

    args = {
        "type": "note",
        "requestedId": {"kind": "exact", "value": key},
        "body": {"link": link},
    }
    req = {"arguments": args, "idempotencyKey": uuid4().hex}
    require(valid("Request", req) and valid("create.arguments", args), key)
    events = []
    for _ in range(2):
        code, _, raw = exchange(
            port, "sys/packages/core/create/-/call", canonical(req), base="/"
        )
        reply = decode(raw)
        outcome = reply.get("outcome", {})
        rep = outcome.get("value")
        status, _, raw = exchange(port, key, base="/")
        got = decode(raw)
        events.append(
            {
                "status": [code, status],
                "reply": valid("Reply", reply),
                "success": outcome.get("kind") == "success"
                and valid("create.success", rep),
                "resource": valid("Resource", got),
                "same": rep == got,
                "read": got,
            }
        )
    first, last = events
    ok = all(
        e["status"] == [200, 200]
        and all(e[k] for k in ("reply", "success", "resource", "same"))
        for e in events
    )
    row = first["read"]
    return {
        "events": events,
        "revisionModel": model,
        "passed": ok
        and row == last["read"]
        and row["body"] == args["body"]
        and row["id"]["id"] == key
        and (
            bool(row["id"].get("rev"))
            if model == "versioned"
            else "rev" not in row["id"]
        ),
    }


def run(binary, folder):
    require(digest(Path(binary).read_bytes()) == SHA, "binary")
    lock = verify(folder)
    require(lock["manifest"] == MODEL_RENAME, "manifest")
    defs = decode((folder / "set1.schema.json").read_bytes())["$defs"]
    baseline = Path(__file__).parents[1] / "fixtures/regression/identity-keys.json"
    prior = decode(baseline.read_bytes())
    runs, focus = {}, {}
    for name in ("inmem", "pg"):
        with server(binary, name) as port:
            result = exercise(port)
            require(result["checks"].keys() == set(prior["checks"]), "check drift")
            require(result["trace"].keys() == set(prior["trace"]), "trace drift")
            runs[name] = result
    for name in ("inmem", "fs", "pg"):
        with server(binary, name) as port:
            status, _, raw = exchange(port, "sys/capabilities", base="/")
            model = decode(raw)["body"]["scope"]["revisionModel"]
            require(
                status == 200
                and model == ("unversioned" if name == "fs" else "versioned"),
                "revision model " + model,
            )
            focus[name] = {
                k: roundtrip(port, defs, k, v, model) for k, v in CASES.items()
            }
    print(
        json.dumps(
            {
                "provider": SOURCE,
                "binary": SHA,
                "spec": lock["source"],
                "manifest": lock["manifest"],
                "wire": lock["wireAuthority"],
                "runs": runs,
                "focus": focus,
            },
            indent=2,
        )
    )
    return int(
        not all(all(r["checks"].values()) for r in runs.values())
        or not all(e["passed"] for cases in focus.values() for e in cases.values())
    )


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
