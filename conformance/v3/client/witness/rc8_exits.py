"""Exercise CLI §8 against a synthetic RC8 peer. See EXITS.md for the profile."""

import argparse
import json
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

VERSION = "0.2.3-rc.8.1.2"
MANIFEST = Path(__file__).resolve().parents[1] / "fixtures/rc812/specs/generated/combined/manifest.json"
MODEL = json.loads(MANIFEST.read_bytes())["authorities"]["model"]
MOUNTS = ("/", "/v-bdp/")
MEMBER = "actions/rename"
CALL = f"/{MEMBER}/-/call"
STRING = {"kind": "scalar", "of": "string"}
OPERATION = {
    "id": {"id": MEMBER, "rev": "v1"},
    "type": "Operation",
    "authority": MODEL,
    "body": {
        "packageAuthority": "urn:example:rc8-exits",
        "definition": {"id": "definitions/example", "rev": "v1"},
        "memberName": "rename",
        "safe": False,
        "idempotent": False,
        "idempotency": False,
        "signature": {
            "parameters": [{"name": "ifRevision", "type": STRING, "required": True}],
            "success": STRING,
            "failure": STRING,
        },
    },
}
DISCOVERY = {
    "/": {"version": VERSION},
    "/-/capabilities": {
        "pages": {"maxPageSize": 100, "minLifetimeSeconds": 60},
        "scope": {"storageClasses": ["durable"], "revisionModel": "versioned",
                  "idModel": "permanent", "provenance": True},
        "intrinsics": {"show": {}, "list": {}, "types": {}, "operations": {}, "call": {}},
    },
    "/-/operations": [OPERATION],
    "/-/types": [],
    "/" + MEMBER: OPERATION,
}


@dataclass(frozen=True)
class Case:
    name: str
    exit: int
    status: int | None = None
    body: dict | None = None


def reply(**outcome):
    return {"callId": "call-17", "cause": "cause-9", "outcome": outcome}


def problem(status, code, retry):
    return {"type": "tag:bdp.dev,2026:problem/" + code, "title": code, "status": status,
            "code": code, "retry": retry, "detail": "fixture occurrence 27"}


def cases():
    yield Case("success", 0, 200, reply(kind="success", value="renamed-17"))
    yield Case("usage", 1)
    for status, code, retry, expected in [
        (404, "resource-not-found", "after-state-change", 4),
        (412, "revision-mismatch", "after-state-change", 4),
        (422, "limit-exceeded", "never", 4),
        (501, "capability-not-supported", "never", 3),
    ]:
        refusal = problem(status, code, retry)
        yield Case(f"bare-{status}", expected, status, refusal)
        yield Case(f"fault-{status}", expected, status, reply(kind="fault", problem=refusal))
    upstream = problem(502, "upstream-failure", "never")
    yield Case("upstream", 5, 502, reply(kind="fault", problem=upstream))
    yield Case("failure", 4, 409, reply(kind="failure", error="name reserved"))
    yield Case("canceled", 0, 200, reply(kind="canceled"))
    yield Case("reason", 0, 200, reply(kind="canceled", reason="operator stopped"))
    yield Case("interrupted", 5)


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate member")
    return obj


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_float=Decimal)


def diagnostic(raw):
    """Allow plain diagnostics but no second structured result or embedded object."""
    text = raw.decode(errors="replace")
    decoder = json.JSONDecoder()
    end = 0
    for i, char in enumerate(text):
        if i < end:
            continue
        if char == '"':
            try:
                _, end = decoder.raw_decode(text, i)
            except ValueError:
                pass
            continue
        if char in "{[":
            try:
                decoder.raw_decode(text, i)
            except ValueError:
                continue
            except RecursionError:
                return False
            return False
    for line in raw.splitlines():
        try:
            decode(line)
        except ValueError:
            continue
        return False
    return True


def output_ok(case, stdout, stderr):
    if case.body is None:
        return diagnostic(stdout) and diagnostic(stderr)
    allowed = [case.body]
    if "outcome" in case.body:
        outcome = case.body["outcome"]
        allowed.append(outcome)
        if outcome["kind"] == "success":
            allowed.append(outcome["value"])
    else:
        allowed.append({"problem": case.body})
    for channel, other in ((stdout, stderr), (stderr, stdout)):
        try:
            value = decode(channel)
        except (ValueError, RecursionError):
            continue
        if value in allowed and diagnostic(other):
            return True
    return False


class Peer(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def send_json(self, status, body, page=False):
        raw = json.dumps({"items": body} if page else body).encode()
        self.send_response(status)
        self.send_header("BDP-Version", VERSION)
        self.send_header("Vary", "Accept, BDP-Version")
        self.send_header("Cache-Control", "no-store")
        bare = isinstance(body, dict) and "code" in body
        media = "application/problem+json" if bare else "application/json"
        self.send_header("Content-Type", media + (";bdp=page" if page else ""))
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def respond(self):
        mount = self.server.mount
        route = "/" + self.path[len(mount):] if self.path.startswith(mount) else None
        if self.command == "GET" and route in DISCOVERY:
            self.server.discovery.append(self.path)
            page = (route in ("/-/operations", "/-/types")
                    and self.headers.get("Accept") == "application/json;bdp=page")
            self.send_json(200, DISCOVERY[route], page)
            return
        event = {"method": self.command, "path": self.path, "matched": False}
        self.server.events.append(event)
        case = self.server.case
        if self.command == "POST" and route == CALL and case.name != "usage":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if 0 < length <= 65536 else b""
                request = decode(raw) if len(raw) == length else None
            except (ValueError, RecursionError):
                request = None
            if (isinstance(request, dict)
                    and request.get("arguments") == {"ifRevision": "r7"}
                    and request.get("outputFormat") == "json"
                    and "idempotencyKey" not in request
                    and [v.lower().strip() for v in self.headers.get_all("Accept", [])]
                    == ["application/json"]):
                event["matched"] = True
                if case.name == "interrupted":
                    # The peer read the write. Close without sending even a status line.
                    self.close_connection = True
                    return
                self.send_json(case.status, case.body)
                return
        self.send_json(400, problem(400, "invalid-parameter", "never"))

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = respond


def exercise(command, case, mount="/"):
    with HTTPServer(("127.0.0.1", 0), Peer) as server, tempfile.TemporaryDirectory() as home:
        server.mount = mount
        server.case = case
        server.discovery = []
        server.events = []
        base = f"http://127.0.0.1:{server.server_port}{mount}"
        arg = "bad" if case.name == "usage" else "ifRevision=r7"
        args = ["--output-format", "json", "call", MEMBER, "--arg", arg]
        worker = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        def invoke(argv):
            return subprocess.run(
                [*command, *argv], cwd=home, env={"HOME": home, "PATH": "/usr/bin:/bin"},
                stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
            )

        try:
            setup = invoke(["connect", base])
            if setup.returncode or mount not in server.discovery or server.events:
                raise ValueError("connect failed or did not verify the requested root")
            bootstrap = server.discovery
            server.discovery = []
            proc = invoke(args)
        finally:
            server.shutdown()
            worker.join()
    sends = 0 if case.name == "usage" else 1
    checks = {
        "exit": proc.returncode == case.exit,
        "output": output_ok(case, proc.stdout, proc.stderr),
        "requests": len(server.events) == sends and all(e["matched"] for e in server.events),
    }
    return {
        "mount": mount, "bootstrap": bootstrap,
        "case": case.name, "expectedExit": case.exit, "exit": proc.returncode,
        "status": case.status, "expectedBody": case.body,
        "stdout": proc.stdout.decode(errors="backslashreplace"),
        "stderr": proc.stderr.decode(errors="backslashreplace"),
        "discovery": server.discovery, "requests": server.events, "checks": checks,
    }


def run(command):
    passed = True
    for mount in MOUNTS:
        for case in cases():
            try:
                row = exercise(command, case, mount)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                print(json.dumps({"mount": mount, "case": case.name, "error": str(error)}))
                return 2
            print(json.dumps(row), flush=True)
            if not all(row["checks"].values()):
                if case.name == "success":
                    return 2
                passed = False
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path, help="trusted bdp-style CLI")
    return run([parser.parse_args().executable.resolve()])


if __name__ == "__main__":
    raise SystemExit(main())
