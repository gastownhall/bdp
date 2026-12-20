"""Focused usage checks on a trusted local executable, independent of the frozen gate."""

import argparse
import json
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

MEMBER = "sys/packages/asbuilt/measure"
CALL = f"/{MEMBER}/-/call"
REFLECT = "/sys/packages/stdlib/reflect/-/call"
AUTHORITY = "https://github.com/gastownhall/beads/blob/main/internal/httpapi/spec/openapi.v0.yaml"
PREFIX = {
    "bd-package": "package asbuilt",
    "bd-asbuilt": "asbuilt",
    "bdp-reflected": "reflected",
    "bdp-asbuilt": "asbuilt",
    "bdp-direct": "",
}
PROJECTED = [
    "measure --value 17",
    "missing",
    "measure --value 17 --bogus",
    "measure",
    "measure --value 17 one two",
    "measure --value nope",
]
DIRECT = [
    f"call {MEMBER} --arg-json value=17",
    "core unknown",
    "core show --bogus",
    "core show",
    "core show one two",
    "core revisions one --limit nope",
    "core list --where bad",
    "core show one --select bad",
    f"call {MEMBER} --arg bad",
    f"call {MEMBER} --arg-json value=bad",
]


def resource(identity, kind, body):
    return {"id": {"id": identity, "rev": "v1"}, "type": kind,
            "body": body, "storageClass": "intrinsic"}


def reply(value):
    return {"callId": "id", "cause": "id", "outcome": {"kind": "success", "value": value}}


def documents(base, profile):
    body = {
        "packageAuthority": {"scope": "uri", "id": AUTHORITY, "rev": "r1"},
        "memberName": "measure", "safe": True,
        "signature": {
            "parameters": [{"name": "value", "required": True,
                            "type": {"kind": "scalar", "of": "integer"}}],
            "success": {"kind": "scalar", "of": "string"},
        },
    }
    member = resource(MEMBER, "operation", body)
    capabilities = {
        "scope": {"storageClasses": ["durable"], "revisionModel": "versioned",
                  "idModel": "permanent"},
        ("core" if profile.endswith("-asbuilt") else "basis"):
            {"show": {}, "types": {}, "operations": {}, "list": {}, "call": {}},
    }
    return {
        ("GET", "/"): {"version": "0.2.3", "revision": "334454a4fbece71f7b3c6ec14532acecd91de4b7",
                       "links": {"serviceMeta": base + "/sys/capabilities"}},
        ("GET", "/sys/capabilities"): resource("sys/capabilities", "capabilities", capabilities),
        ("GET", "/-/operations"): [member],
        ("GET", "/-/types"): [],
        ("POST", REFLECT): reply([body if profile == "bd-asbuilt" else member]),
        ("POST", CALL): reply("violet"),
    }


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def respond(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        event = (self.command, self.path)
        self.server.events.append(event)
        doc = self.server.docs.get(event)
        missing = doc is None
        if missing:
            doc = {"status": 404, "code": "resource-not-found", "title": "Absent",
                   "retry": "never", "type": "tag:bdp.dev,2026:problem/resource-not-found"}
        raw = json.dumps(doc).encode()
        self.send_response(404 if missing else 200)
        self.send_header("Content-Type", "application/problem+json" if missing else "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = respond


def problem(output):
    for candidate in [output, *output.splitlines()]:
        try:
            value = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(value, dict) and {"status", "code"} <= value.keys():
            return True
    return False


def check(server, binary, profile, home):
    base = f"http://127.0.0.1:{server.server_port}"
    server.docs = documents(base, profile)
    go = profile.startswith("bd-")
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "BD_DISABLE_METRICS": "1",
           "BD_DISABLE_EVENT_FLUSH": "1"}
    if not go:
        env["BDP_SCOPE"] = base

    def run(args):
        server.events = []
        return subprocess.run([binary, *args], cwd=home, env=env, text=True,
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=15)

    if go:
        setup = run(["connect", base, "--protocol", "bdp"])
        if setup.returncode or any(path == CALL for _, path in server.events):
            raise RuntimeError("bd connect failed or invoked measure during setup")

    passed = True
    discovery = set(server.docs) - {("POST", CALL)}
    for i, command in enumerate(DIRECT if profile == "bdp-direct" else PROJECTED):
        args = PREFIX[profile].split() + command.split() + (["--json"] if go else [])
        result = run(args)
        invocations = [event for event in server.events if event not in discovery]
        if i == 0:
            ok = (result.returncode == 0 and invocations == [("POST", CALL)]
                  and "violet" in result.stdout)
        else:
            ok = (result.returncode == 1 and not invocations
                  and not problem(result.stdout) and not problem(result.stderr))
        print(json.dumps({"args": args, "exit": result.returncode, "passed": ok,
                          "discovery": len(server.events) - len(invocations),
                          "invocations": invocations}))
        if i == 0 and not ok:
            raise RuntimeError("positive control failed, no refusal credit")
        passed &= ok
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PREFIX)
    parser.add_argument("executable", type=Path)
    args = parser.parse_args()
    with HTTPServer(("127.0.0.1", 0), Peer) as server, tempfile.TemporaryDirectory() as home:
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        try:
            return 0 if check(server, args.executable.resolve(), args.profile, home) else 1
        finally:
            server.shutdown()
            worker.join()


if __name__ == "__main__":
    raise SystemExit(main())
