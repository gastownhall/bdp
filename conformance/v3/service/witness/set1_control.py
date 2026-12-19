"""Mixed PostgreSQL control only. No joined Set 1 credit."""

import json
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from .corpus import Runner
from .frozen import digest
from .lowering import SHA
from .operation_probe import postgres
from .service_cases import require
from .service_smoke import launch
from .set1_client import capture
from .set1_stdlib import query_cases


def run(binary):
    require(digest(Path(binary).read_bytes()) == SHA, "Rust build drift")
    with postgres() as db, tempfile.TemporaryDirectory() as tmp, ExitStack() as s:
        port = s.enter_context(
            launch(
                [binary, "--scope", "rust:pg:" + db, "serve", "--operations", "--bind"],
                tmp,
                {"HOME": tmp, "PATH": os.environ["PATH"]},
            )
        )
        get = Runner(port, SimpleNamespace(calls=[])).exchange
        for k in ["rowb", "rowa"]:
            require(
                get(
                    "/" + k,
                    "PUT",
                    {"type": "sample", "body": {"title": k, "suite": "trial"}},
                )[0]
                in (200, 201),
                "seed",
            )
        saved = {k: get("/" + k) for k in ("rowa", "rowb")}
        result = capture(s, port, binary, "rowa", saved["rowa"][1])
        result["profile"] = "mixed-control"
        result["advertised"] = get("/")[1]["revision"]

        def query(args):
            return get(
                "/sys/packages/stdlib/query/-/call",
                "POST",
                {"arguments": args, "idempotencyKey": uuid4().hex},
            )

        result["query"] = query_cases(query)
        require(all(get("/" + k) == v for k, v in saved.items()), "seed changed")
        print(json.dumps(result, indent=2))
        return int(any(not c["passed"] for c in result["query"] + result["cases"]))


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
