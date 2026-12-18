"""Observe public Rust CLI requests via a disposable loopback relay."""

import os
import subprocess
import tempfile
from pathlib import Path

from .five import relay
from .frozen import canonical, digest
from .lowering import SHA, SOURCE
from .service_cases import decode, require


def capture(stack, port, binary, ident, expected, base="", *, pin=(SOURCE, SHA)):
    source, sha = pin
    require(digest(Path(binary).read_bytes()) == sha, "Rust build drift")
    tmp = stack.enter_context(tempfile.TemporaryDirectory())
    events = []
    responses = []
    url = relay(stack, port, events, responses) + base
    rows = []
    for surface in ("reflected", "asdesired"):
        for verb in ("show", "list"):
            args = (
                ["--target", canonical({"id": ident})]
                if verb == "show"
                else ["--limit", "2"]
            )
            events.clear()
            responses.clear()
            r = subprocess.run(
                [binary, "--scope", url, surface, "core", verb, *args, "--json"],
                cwd=tmp,
                env={"HOME": tmp, "PATH": os.environ["PATH"]},
                text=True,
                capture_output=True,
                timeout=20,
                check=False,
            )
            trace = [
                (m, path.removeprefix(base), status, a)
                for m, path, status, a in events
                if path.endswith("/" + ident)
                or "/core/" in path
                or path.endswith("/-/call")
                and "/reflect/" not in path
            ]
            want = (
                [("GET", "/" + ident, 200, None)]
                if verb == "show"
                else [("POST", "/sys/packages/core/list/-/call", 200, {"limit": 2})]
            )
            row = {"case": surface + "." + verb, "exit": r.returncode, "trace": trace}
            try:
                if verb == "list":
                    replies = [
                        decode(raw)["outcome"]
                        for path, raw in responses
                        if path == base + want[0][1]
                    ]
                    if len(replies) != 1 or replies[0]["kind"] != "success":
                        raise ValueError("missing unique success")
                    reference = replies[0]["value"]
                else:
                    reference = expected
                value = decode(r.stdout)
                row["referenceSHA256"] = digest(canonical(reference).encode())
                row["outputSHA256"] = digest(canonical(value).encode())
                output = canonical(value) == canonical(reference) and (
                    verb == "show" or isinstance(value, list) and len(value) == 2
                )
            except (ValueError, KeyError, TypeError):
                output = False
            row["output"] = output
            row["passed"] = r.returncode == 0 and output and trace == want
            if not row["passed"]:
                row["diagnostic"] = r.stderr.replace(tmp, "<temp>").replace(
                    url, "<root>"
                )[:250]
            rows.append(row)
    return {"source": source, "binary": sha, "cases": rows}
