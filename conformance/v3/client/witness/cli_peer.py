"""Local client test double. Takes whole operation beads on stdin. No provider code."""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit
from uuid import uuid4


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, value):
        raw = json.dumps(value, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json"
            if status == 200 or "outcome" in value
            else "application/problem+json",
        )
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def problem(self, status, code, detail):
        self.send(
            status,
            dict(
                type="tag:bdp.dev,2026:problem/" + code,
                title=code,
                status=status,
                code=code,
                retry="never",
                detail=detail,
            ),
        )

    def do_GET(self):
        path = urlsplit(self.path).path
        print(json.dumps(["GET", self.path]), file=events, flush=True)
        if path == "/":
            base = "http://127.0.0.1:" + str(server.server_port)
            return self.send(
                200,
                dict(
                    base=base,
                    revision=pin,
                    version="0.2.3",
                    links={"serviceMeta": base + "/sys/capabilities"},
                ),
            )
        if path == "/sys/capabilities":
            return self.send(200, capabilities)
        if path in members:
            return self.send(200, members[path])
        self.problem(404, "resource-not-found", "absent")

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size < 0:
                raise ValueError("invalid length")
            raw = self.rfile.read(size).decode()
            request = json.loads(raw)
        except ValueError:
            raw, request = "", None
        print(json.dumps(["POST", self.path, raw]), file=events, flush=True)
        if not isinstance(request, dict) or not isinstance(
            request.get("arguments"), dict
        ):
            return self.problem(400, "malformed-request", "invalid Request")
        if self.path == "/sys/packages/stdlib/reflect/-/call":
            return self.send(
                200,
                dict(
                    cause="reflection",
                    callId=uuid4().hex,
                    outcome={"kind": "success", "value": list(members.values())},
                ),
            )
        if self.path in responses:
            response = responses[self.path]
            if response.get("drop"):
                self.close_connection = True
                return
            if "raw" in response:
                self.send_response(response["status"])
                self.send_header(
                    "Content-Type", response.get("media", "application/json")
                )
                self.end_headers()
                self.wfile.write(response["raw"].encode())
                return
            return self.send(response["status"], response["body"])
        if self.path == "/sys/packages/stdlib/show/-/call" and request["arguments"].get(
            "refs"
        ) == [{"id": "demo-hit"}]:
            identity = {"id": "demo-hit"}
            resource = dict(
                id=dict(identity, rev="r1"),
                type="sample",
                body={"title": "v3-wire-marker"},
            )
            value = dict(found=[dict(ref=identity, resource=resource)], missing=[])
            return self.send(
                200,
                dict(
                    cause="show",
                    callId=uuid4().hex,
                    outcome={"kind": "success", "value": value},
                ),
            )
        if self.path.endswith("/-/call") and self.path[:-7] in members:
            return self.problem(400, "invalid-parameter", "fixture refusal")
        self.problem(404, "resource-not-found", "absent")


if __name__ == "__main__":
    pin, capabilities, members, *config = json.load(sys.stdin)
    responses = config[0] if config else {}
    server = HTTPServer(("127.0.0.1", 0), Peer)
    with open(sys.argv[1], "x") as events:
        print(server.server_port, flush=True)
        server.serve_forever()
