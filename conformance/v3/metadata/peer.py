"""Capture a single projected command in a fresh scope on a disposable peer."""

import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from corpus import CALL, MEDIA, SHOW, TRACE, dumps


def reply(kind, mode):
    outcome = {"kind": kind}
    if kind == "success":
        outcome["value"] = [17, 23] if mode == "json" else None
    if kind == "failure":
        outcome["error"] = "declined"
    if kind == "fault":
        outcome["problem"] = problem(400)
    return {"cause": "c", "callId": "c1", "outcome": outcome, "metadata": TRACE}


def problem(status):
    code = {
        400: "invalid-parameter",
        403: "forbidden",
        501: "capability-not-supported",
        503: "committed-result-unavailable",
        406: "not-acceptable",
    }[status]
    return {
        "status": status,
        "code": code,
        "type": "tag:bdp.dev,2026:problem/" + code,
        "title": code,
        "retry": "after-state-change" if status == 403 else "never",
    }


def frames(mode, doc):
    start = dumps(
        {
            "callId": doc["callId"],
            "cause": doc["cause"],
            "outcome": {"kind": "success", "value": None},
        }
    )
    tail = dumps(doc)
    if mode == "jsonl":
        return start + "\n17\n23\n" + tail
    if mode == "sse":
        return (
            "event: start\ndata: "
            + start
            + "\n\ndata: 17\n\ndata: 23\n\nevent: reply\ndata: "
            + tail
            + "\n\n"
        )
    return tail


def member(name, params):
    return {
        "id": {
            "id": "actions/42" if name == "list" else "sys/packages/core/show",
            "rev": "v1",
        },
        "type": "Operation",
        "storageClass": "intrinsic",
        "body": {
            "packageAuthority": {
                "scope": "uri",
                "id": "https://pkg.gastownhall.dev/core",
                "rev": "v1",
            },
            "memberName": name,
            "safe": True,
            "signature": {
                "parameters": params,
                "success": {
                    "kind": "sequence",
                    "element": {"kind": "scalar", "of": "integer"},
                }
                if name == "list"
                else {
                    "kind": "json-type",
                    "jsonSchema": {"kind": "inline", "text": "{}"},
                },
            },
        },
    }


class Capture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.do_GET()

    def do_GET(self):
        prefix = "/demo/"
        path = self.path.removeprefix(prefix)
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        self.server.events.append(
            {
                "method": self.command,
                "path": path,
                "headers": list(self.headers.raw_items()),
                "body": raw,
            }
        )
        root = f"http://127.0.0.1:{self.server.server_port}" + prefix
        f = self.server.fixture
        caps = {
            "scope": {
                "storageClasses": ["durable"],
                "revisionModel": "unversioned",
                "idModel": "reusable",
            },
            "basis": {
                "show": {},
                "list": {},
                "call": {},
                "operations": {},
                "types": {},
            },
            "requestMetadata": f["requestMetadata"],
            "replyMetadata": f["replyMetadata"],
        }
        target = {
            "name": "target",
            "required": True,
            "type": {"kind": "ref"},
            "metadata": {"extern": {"cli": {"positional": 0}}},
        }
        docs = {
            "": {
                "version": "0.2.3",
                "base": root,
                "links": {"serviceMeta": root + "sys/capabilities"},
            },
            "sys/capabilities": {
                "id": {"id": "sys/capabilities"},
                "storageClass": "intrinsic",
                "type": "Capabilities",
                "body": caps,
            },
            "-/operations": [member("list", f["parameters"]), member("show", [target])],
            "-/types": [],
            SHOW: {"id": {"id": SHOW}, "type": "note", "body": {"title": "hello"}},
        }
        mode = next(
            (k for k, v in MEDIA.items() if self.headers.get("Accept") == v), "json"
        )
        if path == CALL:
            body = frames(mode, reply("success", mode))
        elif path in docs:
            body = "# hello" if mode == "markdown" else dumps(docs[path])
        else:
            self.send_error(404)
            return
        data = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", MEDIA[mode])
        self.send_header("Content-Length", str(len(data)))
        if self.command == "GET":
            self.send_header("BDP-Meta-traceId", '"t1"')
            if path:
                self.send_header("Link", "<" + root + '>; rel="service"')
        self.end_headers()
        self.wfile.write(data)


def capture(binary, stimulus):
    with (
        tempfile.TemporaryDirectory() as d,
        HTTPServer(("127.0.0.1", 0), Capture) as server,
    ):
        server.events = []
        server.fixture = stimulus["fixture"]
        thread = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/demo/"
            proc = subprocess.run(
                [str(Path(binary).resolve()), *stimulus["argv"]],
                env={"PATH": "/usr/bin:/bin", "HOME": d, "BDP_SCOPE": url},
                cwd=d,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            return {
                "events": server.events,
                "exit": proc.returncode,
                "help": proc.stdout,
            }
        finally:
            server.shutdown()
            thread.join()
