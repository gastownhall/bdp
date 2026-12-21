"""Loopback discovery with operator-provided inventories, independent of frozen RC6."""

import json
import sys
import threading
import unittest
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import product
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .discovery import Failure, Incomplete, JSON, LINES, check


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        key = self.path, self.headers["Accept"]
        self.server.requests.append(key)
        status, data, links = self.server.routes.get(key, (404, b"", []))
        self.send_response(status)
        self.send_header("Content-Type", key[1])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Vary", "Accept")
        for link in links:
            self.send_header("Link", link)
        self.end_headers()
        self.wfile.write(data)


def encode(doc):
    return json.dumps(doc).encode()


class Discovery(unittest.TestCase):
    def setUp(self):
        peer = HTTPServer(("127.0.0.1", 0), Peer)
        self.routes = peer.routes = {}
        self.requests = peer.requests = []
        worker = threading.Thread(target=peer.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(peer.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(peer.shutdown)
        self.origin = f"http://127.0.0.1:{peer.server_port}"
        self.mount = "/edge/a%20b/tenant/"
        self.root = self.origin + self.mount
        self.seed()

    def seed(self, types=True, operations=True, scope="urn:test:dataset"):
        self.requests.clear()
        root = {"version": "0.2.3", "links": {"serviceMeta": self.root + "sys/capabilities"}}
        if scope:
            root["scope"] = scope
        self.routes[self.mount, JSON] = 200, encode(root), []
        self.links = [f'<{self.mount}>; rel="service"']
        self.caps = {
            "id": {"id": "sys/capabilities"}, "type": "Capabilities",
            "body": {
                "basis": {"show": {}, "list": {}, "types": {}, "operations": {}},
                "scope": {"storageClasses": ["intrinsic"], "revisionModel": "unversioned",
                          "idModel": "permanent"},
            },
        }
        self.routes[self.mount + "sys/capabilities", JSON] = 200, encode(self.caps), self.links
        self.expected = {"types": [], "operations": []}
        self.members = {}
        for kind, present in (("types", types), ("operations", operations)):
            role = "BeadType" if kind == "types" else "Operation"
            rows = []
            for name in (("a", "b") if present else ()):
                identifier = f"sys/{name}/{role}"
                self.expected[kind].append(identifier)
                body = {"memberName": "sameName", "packageAuthority": "urn:test:package"}
                if kind == "types":
                    body.update(bodySchema={"kind": "record", "open": True, "properties": []}, supertypes=[])
                else:
                    body.update(signature={"parameters": []})
                row = {"id": {"id": identifier}, "type": role, "body": body,
                       "metadata": {"flag": False}}
                self.routes[self.mount + identifier, JSON] = 200, encode(row), self.links
                rows.append(row)
            self.members[kind] = rows
            self.routes[self.mount + "-/" + kind, JSON] = 200, encode(rows), []
            lines = b"".join(encode(row) + b"\n" for row in reversed(rows))
            self.routes[self.mount + "-/" + kind, LINES] = 200, lines, []

    def test_four_read_only_inventories(self):
        for types, operations in product((False, True), repeat=2):
            with self.subTest(types=types, operations=operations):
                self.seed(types, operations)
                self.assertEqual(check(self.root, self.expected), "urn:test:dataset")
                self.assertCountEqual(self.requests, [
                    (self.mount, JSON), (self.mount + "sys/capabilities", JSON),
                    *((self.mount + "-/" + kind, media)
                      for kind in self.expected for media in (JSON, LINES)),
                    *((self.mount + identifier, JSON)
                      for ids in self.expected.values() for identifier in ids),
                ])

    def test_required_inventory(self):
        for kind in self.expected:
            self.seed()
            del self.caps["body"]["basis"][kind]
            self.routes[self.mount + "sys/capabilities", JSON] = 200, encode(self.caps), self.links
            with self.assertRaisesRegex(Failure, "required"):
                check(self.root, self.expected)
            for media, status in product((JSON, LINES), (404, 405, 501, 401, 403)):
                self.seed(False, False)
                self.routes[self.mount + "-/" + kind, media] = status, b"", []
                error = Incomplete if status in (401, 403) else Failure
                with self.assertRaisesRegex(error, str(status)):
                    check(self.root, self.expected)

    def test_hidden_duplicate_missing_and_partial(self):
        for kind, media in product(self.expected, (JSON, LINES)):
            self.seed()
            first, second = self.members[kind]
            hidden = dict(first, id={"id": "sys/hidden"})
            partial = dict(first, metadata={"flag": 0})
            for rows in ([], [first, first], [first], [first, second, hidden], [partial, second]):
                with self.subTest(kind=kind, media=media, count=len(rows)):
                    data = encode(rows) if media == JSON else b"".join(encode(r) + b"\n" for r in rows)
                    self.routes[self.mount + "-/" + kind, media] = 200, data, []
                    with self.assertRaises(Failure):
                        check(self.root, self.expected)
                    self.assertNotIn((self.mount + "sys/hidden", JSON), self.requests)

    def test_point_parity(self):
        for kind in self.expected:
            self.seed()
            changed = deepcopy(self.members[kind][0])
            changed["body"]["about"] = "visible only in point GET"
            key = self.mount + changed["id"]["id"], JSON
            self.routes[key] = 200, encode(changed), self.links
            with self.assertRaisesRegex(Failure, "differs"):
                check(self.root, self.expected)
            del self.routes[key]
            with self.assertRaisesRegex(Failure, "404"):
                check(self.root, self.expected)

    def test_effective_public_mount(self):
        self.seed(scope=None)
        self.assertIsNone(check(self.root, self.expected))
        # Never use a legacy base to override the current descriptor schema.
        legacy = {"version": "0.2.3", "base": self.origin + "/private/",
                  "links": {"serviceMeta": self.root + "sys/capabilities"}}
        self.routes[self.mount, JSON] = 200, encode(legacy), []
        with self.assertRaisesRegex(Failure, "additionalProperties"):
            check(self.root, self.expected)
        # A tenant front door can select a different dataset at this address.
        self.seed(scope="urn:test:tenant-b")
        self.assertEqual(check(self.root, self.expected), "urn:test:tenant-b")
        # Relative, absolute and repeated links with a single distinct target agree.
        self.links.extend([f'<{self.root}>; rel=service', '<../>; rel="alternate"'])
        check(self.root, self.expected)
        for target in (self.origin + "/", self.root.rstrip("/"), "https://internal.invalid/"):
            key = self.mount, JSON
            wrong = {"version": "0.2.3", "links": {"serviceMeta": target + "sys/capabilities"}}
            original = self.routes[key]
            self.routes[key] = 200, encode(wrong), []
            with self.assertRaisesRegex(Failure, "serviceMeta"):
                check(self.root, self.expected)
            self.routes[key] = original
            for path in ("sys/capabilities", "sys/a/Operation"):
                key = self.mount + path, JSON
                status, data, links = self.routes[key]
                bad = f'<{target}>; rel="service"'
                for altered in ([], [bad], links + [bad]):
                    self.routes[key] = status, data, altered
                    with self.assertRaisesRegex(Failure, "service target"):
                        check(self.root, self.expected)
                self.routes[key] = status, data, links


if __name__ == "__main__":
    unittest.main()
