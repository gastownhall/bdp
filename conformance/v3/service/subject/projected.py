"""Synthetic installed operation for the client witness. Loopback only."""
import json
import sys
from http.server import HTTPServer
from urllib.parse import urlsplit

from . import core023, operations
from .sequences import SequenceHandler


def trace(*args):
    print(json.dumps(args), file=sys.stderr, flush=True)


class Handler(SequenceHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        trace("GET", self.path)
        if path in ("/", "/sys/capabilities"):
            return super().do_GET()
        if path == "/-/enumerate":
            return self._send(200, {"items": [member]})
        if path == address:
            return self._send(200, member)
        self.refuse(404, "resource-not-found")

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        trace("POST", self.path, raw)
        if self.path == "/sys/packages/stdlib/reflect/-/call":
            return self._send(200, operations.reply({"kind": "success", "value": [member]}, "probe"))
        if self.path != address + "/-/call":
            return self.refuse(404, "resource-not-found")
        self._send(200, operations.reply({"kind": "success", "value": "violet"}, "probe"))


if __name__ == "__main__":
    revision, binding, body = sys.argv[1:]
    body = json.loads(body)
    address = "/sys/packages/" + binding + "/" + body["memberName"]
    member = core023.intrinsic(address[1:], "operation", body, revision)
    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.revision = revision
    print(server.server_port, flush=True)
    server.serve_forever()
