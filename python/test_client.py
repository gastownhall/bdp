"""Mounted JSON protocol controls for the Python client."""

import contextlib
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from bdp import Client, ProtocolError, Settlement
from bdp.cli import main


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.do_GET()

    def do_GET(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.events.append(
            (self.command, self.path, json.loads(raw) if raw else None)
        )
        status, doc = self.server.responses.get(
            self.path, (404, {"code": "resource-not-found", "status": 404})
        )
        data = json.dumps(doc).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Mounted(unittest.TestCase):
    def setUp(self):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.responses = server.responses = {
            "/store/": (200, {"version": "0.2.3"}),
            "/store/sys/capabilities": (
                200,
                {"body": {"basis": {"operations": {}, "call": {}}}},
            ),
            "/store/-/operations": (200, []),
            "/store/-/types": (200, []),
        }
        self.events = server.events = []
        worker = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/store"
        self.client = Client(self.url)

    def test_empty_collections(self):
        self.assertEqual(self.client.catalog(), [])
        self.assertEqual(self.client.types(), [])
        self.assertEqual([event[0] for event in self.events], ["GET"] * 4)

    def test_redirect(self):
        self.responses["/store/"] = (302, {})
        with self.assertRaises(ProtocolError):
            self.client.discover()
        self.assertEqual(len(self.events), 1)

    def test_problem(self):
        with self.assertRaises(Settlement) as result:
            self.client.show("missing")
        self.assertEqual(result.exception.status, 404)

    def test_keys(self):
        path = "/store/actions/42/-/call"
        self.responses[path] = (
            200,
            {
                "cause": "c",
                "callId": "k",
                "outcome": {"kind": "success", "value": False},
            },
        )
        args = {"optional": None, "limit": 0}
        self.assertIs(self.client.call("actions/42", args), False)
        self.assertIs(self.client.call("actions/42", args, key="retry-me"), False)
        self.assertEqual(
            self.events,
            [
                ("POST", path, {"arguments": args}),
                ("POST", path, {"arguments": args, "idempotencyKey": "retry-me"}),
            ],
        )

    def test_local_only(self):
        for path in ("../a", "/elsewhere", "a/-/call", "a//b", "foo/./bar"):
            with self.assertRaises(ValueError):
                self.client.call(path, {})
        self.assertFalse(self.events)

    def test_show_is_intrinsic(self):
        self.responses["/store/-/operations"] = (
            200,
            [
                {
                    "id": {"id": "custom/show"},
                    "body": {
                        "packageAuthority": {
                            "scope": "uri",
                            "id": "https://pkg.gastownhall.dev/core",
                            "rev": "v1",
                        },
                        "memberName": "show",
                        "signature": {
                            "parameters": [
                                {
                                    "name": "target",
                                    "type": {"kind": "ref"},
                                    "required": True,
                                }
                            ]
                        },
                    },
                }
            ],
        )
        path = "/store/item%201?revision=r7"
        self.responses[path] = (200, {"id": {"id": "item 1", "rev": "r7"}})
        out = io.StringIO()
        with (
            patch.object(
                sys,
                "argv",
                ["bdp-python", "reflected", "show", "--target", "item 1@r7"],
            ),
            patch.dict(os.environ, BDP_SCOPE=self.url),
            contextlib.redirect_stdout(out),
        ):
            self.assertEqual(main(), 0)
        self.assertEqual(json.loads(out.getvalue())["id"]["rev"], "r7")
        self.assertEqual(self.events[-1], ("GET", path, None))
        self.assertFalse(any(evt[0] == "POST" for evt in self.events))


if __name__ == "__main__":
    unittest.main()
