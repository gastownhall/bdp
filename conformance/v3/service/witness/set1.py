"""Provisional independent Set 1 smoke. Missing required suites keep the run incomplete."""

import json
import sys
from pathlib import Path
from urllib.parse import urlencode

from .blocks import execute
from .bounds import SHA, SOURCE, call
from .five import BASE, disposable
from .frozen import ROOT, canonical, digest
from .joined import verify
from .service_cases import decode, require
from .set1_client import capture
from .set1_model import run as model
from .set1_protocol import exchange, protocol
from .set1_stdlib import inventory

FOLDER = ROOT / "fixtures/set1"


def suite(port, tree):
    trace = []

    def read(op, args):
        if op == "core/show":
            target = args["target"]
            params = {}
            if "rev" in target:
                params["revision"] = target["rev"]
            if "select" in args:
                params["select"] = canonical(args["select"])
            path = target["id"] + ("?" + urlencode(params) if params else "")
            status, _, raw = exchange(port, path)
            trace.append(["GET", path, status])
            require(status == 200, "show")
            return decode(raw)
        require(op == "core/list", "wrong profile")
        status, _, reply = call(port, "list", args)
        trace.append(["POST", op, status])
        require(status == 200 and reply["outcome"]["kind"] == "success", "list")
        return reply["outcome"]["value"]

    result = execute(tree, read)
    return {
        "case": "ordered-readback",
        "trace": trace,
        "observed": result,
        "passed": canonical(result)
        == canonical({"titles": ["Alpha", "Zulu"], "first": "Alpha"})
        and len(trace) == 2,
    }


def run(beads, rust, folder):
    result = verify(Path(folder))
    require(digest(Path(beads).read_bytes()) == SHA, "Beads drift")
    result.update(
        runtime="provisional", beads=SOURCE, binary=SHA, model=model(FOLDER / "model")
    )
    with disposable(beads) as (stack, _, _, port):
        result["protocol"] = protocol(port)
        for title in ["Zulu", "Alpha"]:
            status, _, reply = call(
                port, "create", {"type": "issue/task", "body": {"title": title}}
            )
            require(status == 200, "missing seed")
            ident = reply["outcome"]["value"]["id"]["id"]
        status, _, raw = exchange(port, ident)
        require(status == 200, "seed get")
        data = (FOLDER / "core.json").read_bytes()
        result["core"] = {**suite(port, decode(data)), "sha256": digest(data)}
        result["rust"] = capture(
            stack, port, rust, ident, decode(raw), BASE.rstrip("/")
        )
        status, _, raw = exchange(
            port,
            "sys/packages/stdlib/reflect/-/call",
            canonical({"arguments": {}, "idempotencyKey": "set1-reflection"}),
        )
        require(status == 200, "reflection failed")
        members = decode(raw)["outcome"]["value"]
        result["stdlib"] = inventory(members)
    cases = [
        *result["model"],
        *result["protocol"],
        result["core"],
        *result["rust"]["cases"],
    ]
    result["incomplete"] = bool(result["stdlib"]["pending"])
    print(json.dumps(result, indent=2))
    return int(result["incomplete"] or any(not c["passed"] for c in cases))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
