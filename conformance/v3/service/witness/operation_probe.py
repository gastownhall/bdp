"""Compare trusted read-only fixtures on a fresh experimental PostgreSQL service."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .blocks import execute
from .frozen import canonical
from .service_cases import ROOT, Contracts, Peer, decode, digest, require
from .service_smoke import launch

SHA = "0f11858feeba2adc82673f39230250581215a83951b83e5f811b43b5fbc8cad7"
EXPECTED = {
    "tags": [False, None],
    "values": [
        {"key": "a", "value": False},
        {"key": "b", "value": None},
        {"key": "a", "value": False},
        {"key": "c", "value": 0},
    ],
}


def fixture(name):
    return (ROOT / "fixtures/blocks" / (name + ".json")).read_bytes()


@contextmanager
def postgres():
    """Fresh private database. Never use a developer's configured scope."""
    with tempfile.TemporaryDirectory(dir="/tmp") as root:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        password = secrets.token_hex(20)
        pw = Path(root) / "pw"
        pw.write_text(password + "\n")
        data = root + "/data"
        subprocess.run(
            [
                "initdb",
                "-D",
                data,
                "-U",
                "v3",
                "--auth-host=scram-sha-256",
                "--auth-local=trust",
                "--pwfile=" + str(pw),
                "--no-locale",
                "-E",
                "UTF8",
            ],
            check=True,
            stdout=sys.stderr,
        )
        ctl = ["pg_ctl", "-D", data, "-w"]
        subprocess.run(
            [
                *ctl,
                "-o",
                f"-p {port} -k {root} -h 127.0.0.1",
                "-l",
                root + "/log",
                "start",
            ],
            check=True,
            stdout=sys.stderr,
        )
        try:
            yield f"postgresql://v3:{password}@127.0.0.1:{port}/postgres"
        finally:
            subprocess.run([*ctl, "-m", "fast", "stop"], check=True, stdout=sys.stderr)


def run(binary, db, *, sha=SHA, flags=None, extra=None):
    require(digest(Path(binary).read_bytes()) == sha, "binary drift")
    with (
        tempfile.TemporaryDirectory() as tmp,
        launch(
            [
                binary,
                "--scope",
                "rust:pg:" + db,
                "serve",
                "--operations",
                "--bind",
            ],
            tmp,
            {"HOME": tmp, "PATH": os.environ["PATH"], **(flags or {})},
        ) as port,
    ):
        p = Peer(port, Contracts())
        log = []

        def call(op, args):
            status, reply = p.exchange(
                "/sys/packages/" + op + "/-/call",
                "POST",
                {
                    "arguments": args,
                    "idempotencyKey": uuid4().hex,
                    "provenance": {"principals": [{"id": "urn:v3:runner"}]},
                },
            )
            result = reply.get("outcome", {})
            log.append([op, status, result.get("kind")])
            require(status == 200 and result.get("kind") == "success", str(reply)[:350])
            p.contracts.validate("core.Reply", reply)
            return result["value"]

        report = {
            "binary": sha,
            "advertised": p.exchange("/")[1]["revision"],
            "runs": [],
        }
        rows = decode(fixture("ordered"))["args"]["rows"]
        saved = {}
        for i in reversed(range(len(rows))):
            path = "/row" + str(i)
            resource = {
                "type": "sample",
                "body": {**rows[i], "suite": "blocks", "rank": i // 2, "ordinal": i},
            }
            require(p.exchange(path, "PUT", resource)[0] in (200, 201), "seed failed")
            saved[path] = p.exchange(path)
            require(
                saved[path][0] == 200 and saved[path][1]["body"] == resource["body"],
                "seed mismatch",
            )
        for label in ("ordered", "query"):
            data = fixture(label)
            tree = decode(data)
            log = []
            external = execute(tree, call)
            native = call("operation/exec", tree)
            expected = EXPECTED if label == "ordered" else {**EXPECTED, "readback": 0}
            require(
                canonical(expected) == canonical(native) == canonical(external),
                repr((expected, native, external)),
            )
            report["runs"].append(
                {
                    "name": label,
                    "sha256": digest(data),
                    "calls": log,
                    "matched": external,
                }
            )
        report["controls"] = []
        for label, row in [
            ("selected-missing", {"key": "x", "keep": True}),
            ("nonboolean", {"key": "x", "keep": 1, "value": 1}),
        ]:
            tree = decode(fixture("ordered"))
            tree["args"]["rows"] = [row]
            try:
                execute(tree, call)
            except ValueError as exc:
                local = str(exc)
            else:
                raise AssertionError("accepted invalid fixture")
            status, body = p.exchange(
                "/sys/packages/operation/exec/-/call",
                "POST",
                {"arguments": tree, "idempotencyKey": uuid4().hex},
            )
            problem = body.get("outcome", {}).get("problem", body)
            require(
                status == 400 and problem.get("code") == "invalid-parameter",
                "negative control failed",
            )
            report["controls"].append(
                [label, local, status, problem.get("code"), problem.get("detail")]
            )
        if extra:
            report["extended"] = extra(p,call)
        require(
            all(p.exchange(path) == value for path, value in saved.items()),
            "seed changed",
        )
        return report


if __name__ == "__main__":
    with postgres() as url:
        print(json.dumps(run(sys.argv[1], url), indent=2))
