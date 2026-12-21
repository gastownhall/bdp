"""Run the installed console script or the checkout against a recording loopback peer."""

import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

JSON = "application/json"
LINES = "application/jsonl"


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, self.headers["Content-Type"], data))
        self.do_GET()

    def do_GET(self):
        server = self.server
        accept = self.headers["Accept"]
        server.seen.append(
            (self.command, self.path, accept, self.headers.get("Authorization"))
        )
        status, media, body, headers = server.fixture(
            self.path[len(server.mount) :], accept
        )
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(body)))
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)


def problem(status, code):
    doc = {
        "status": status,
        "title": "refused",
        "code": code,
        "type": "tag:bdp.dev,2026:problem/" + code,
        "retry": "never",
    }
    return status, "application/problem+json", json.dumps(doc).encode(), {}


class PublicCheck(unittest.TestCase):
    def setUp(self):
        self.peer = HTTPServer(("127.0.0.1", 0), Peer)
        self.peer.seen = []
        self.peer.calls = []
        self.peer.mount = "/stores/my%20blog/"
        self.peer.fixture = self.fixture
        worker = threading.Thread(
            target=self.peer.serve_forever, args=(0.02,), daemon=True
        )
        worker.start()
        self.addCleanup(self.peer.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.peer.shutdown)
        self.basis = {
            "show": {},
            "list": {"maxLimit": 1},
            "types": {},
            "operations": {},
        }
        self.rows = {"types": [], "operations": []}
        self.overrides = {}

    @property
    def root(self):
        return f"http://127.0.0.1:{self.peer.server_port}" + self.peer.mount

    def fixture(self, path, accept):
        if (path, accept) in self.overrides:
            return self.overrides[path, accept]
        headers = {"Vary": "Accept"}
        caps = {
            "id": {"id": "sys/capabilities"},
            "type": "Capabilities",
            "storageClass": "intrinsic",
            "body": {
                "scope": {
                    "storageClasses": ["durable"],
                    "revisionModel": "unversioned",
                    "idModel": "reusable",
                },
                "basis": self.basis,
            },
        }
        if not path:
            value = {
                "version": "0.2.3",
                "base": self.root,
                "links": {"serviceMeta": self.root + "sys/capabilities"},
            }
        elif path == "sys/capabilities":
            value = caps
            headers["Link"] = '<../>; rel="service", <doc>; rel="help"'
        elif path.startswith("-/list?"):
            value = [caps]
        elif path[2:] in self.rows:
            value = self.rows[path[2:]]
        else:
            return problem(404, "resource-not-found")
        body = (
            json.dumps(value)
            if accept == JSON
            else "".join(json.dumps(item) + "\n" for item in value)
        )
        return 200, accept, body.encode(), headers

    def check(self, code=0, *, text=False, calls=False):
        script = os.environ.get("BDP_CHECK_BIN")
        args = (
            [script]
            if script
            else [
                sys.executable,
                "-c",
                "from bdp_provider import main; raise SystemExit(main())",
            ]
        )
        command = args + [self.root.rstrip("/")] + ([] if text else ["--json"])
        if calls:
            command.append("--read-calls")
        out = subprocess.run(
            command,
            check=False,
            cwd=None if script else Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(out.returncode, code, out.stdout + out.stderr)
        self.assertNotIn("Traceback", out.stderr)
        if text:
            return out.stdout
        report = json.loads(out.stdout)
        self.assertEqual(report["exit"], code)
        return report["results"]

    def install(self):
        self.basis["call"] = {}
        folder = Path(__file__).parent / "fixtures/rc6"
        index = json.loads((folder / "operations.json").read_bytes())
        defs = json.loads((folder / "set1.schema.json").read_bytes())["$defs"]
        ref = {"id": "sys/capabilities"}
        item = {"id": ref, "type": "Capabilities"}
        values = {
            "core/list": [item],
            "stdlib/query": [item],
            "stdlib/count": 1,
            "stdlib/search": [],
            "stdlib/graph": {"nodes": [{"resource": ref, "depth": 0}], "edges": []},
        }
        members = {}
        scalar = {"kind": "scalar", "of": "string"}
        for key, entry in index.items():
            args = defs[entry["arguments"].split("/")[-1]]
            params = [
                {"name": n, "required": n in args.get("required", []), "type": scalar}
                for n in args["properties"]
            ]
            ident = "sys/packages/" + key
            body = {
                "memberName": entry["memberName"],
                "packageAuthority": entry["packageAuthority"],
                "signature": {"parameters": params, "success": scalar},
                "safe": True,
            }
            members[key] = {
                "id": {"id": ident},
                "type": "Operation",
                "storageClass": "intrinsic",
                "body": body,
            }
            if key in values:
                self.reply(key, values[key])
        self.rows["operations"] = list(members.values())
        return members

    def reply(self, key, value):
        reply = {
            "outcome": {"kind": "success", "value": value},
            "cause": "c",
            "callId": "id",
        }
        self.overrides["sys/packages/" + key + "/-/call", JSON] = (
            200,
            JSON,
            json.dumps(reply).encode(),
            {},
        )

    def test_packages_get_only(self):
        self.install()
        results = self.check()
        self.assertEqual(
            len(
                [
                    r
                    for r in results
                    if r["case"].endswith(" declaration") and r["status"] == "pass"
                ]
            ),
            9,
        )
        self.assertEqual(self.peer.calls, [])

    def test_read_calls(self):
        self.install()
        results = self.check(calls=True)
        self.assertEqual(
            len(
                [
                    r
                    for r in results
                    if r["case"].endswith(" Call") and r["status"] == "pass"
                ]
            ),
            5,
        )
        self.assertEqual(len(self.peer.calls), 5)
        self.assertEqual(
            {p for p, _, _ in self.peer.calls},
            {
                self.peer.mount + "sys/packages/" + key + "/-/call"
                for key in (
                    "core/list",
                    "stdlib/query",
                    "stdlib/count",
                    "stdlib/search",
                    "stdlib/graph",
                )
            },
        )
        for _, media, request in self.peer.calls:
            self.assertEqual(media, JSON)
            self.assertEqual(list(request), ["arguments"])
            self.assertNotIn("scope", request["arguments"])

    def test_no_untrusted_post(self):
        rows = self.install()
        rows["core/list"]["body"]["safe"] = False
        rows["stdlib/count"]["id"]["id"] = "../outside"
        rows["stdlib/search"]["body"]["packageAuthority"]["rev"] = "other"
        rows["stdlib/query"]["id"]["scope"] = "https://example.invalid/"
        rows["stdlib/graph"]["body"]["signature"]["parameters"].reverse()
        self.assertIn("parameters", self.check(1, text=True, calls=True))
        self.assertEqual(self.peer.calls, [])

    def test_no_call_capability(self):
        self.install()
        del self.basis["call"]
        self.assertIn("Call absent", self.check(text=True, calls=True))
        self.assertEqual(self.peer.calls, [])

    def test_limits_and_access(self):
        rows = self.install()
        rows["core/list"]["body"]["limits"] = {"conditions": ["is-type"]}
        self.overrides["sys/packages/stdlib/count/-/call", JSON] = problem(
            403, "forbidden"
        )
        results = self.check(calls=True)
        self.assertEqual(len(self.peer.calls), 4)
        self.assertTrue(
            any(
                r["status"] == "unsupported" and "comparison" in r["detail"]
                for r in results
            )
        )
        self.assertTrue(
            any(r["status"] == "untested" and "403" in r["detail"] for r in results)
        )

    def test_foreign_discovery_blocks_calls(self):
        self.install()
        self.overrides["", JSON] = (
            200,
            JSON,
            b'{"version":"0.2.3","links":{"serviceMeta":"https://example.invalid/sys/capabilities"}}',
            {},
        )
        self.check(1, calls=True)
        self.assertEqual(self.peer.calls, [])

    def test_wrong_successes(self):
        self.install()
        for key, value in [
            ("core/list", []),
            ("stdlib/query", False),
            ("stdlib/count", 0),
            ("stdlib/search", [{}, {}]),
            ("stdlib/graph", {"nodes": [], "edges": []}),
        ]:
            self.reply(key, value)
        results = self.check(1, calls=True)
        self.assertEqual(
            len(
                [
                    r
                    for r in results
                    if r["status"] == "fail" and r["case"].endswith(" Call")
                ]
            ),
            5,
        )

    def test_rate_limit_stops_posts(self):
        self.install()
        self.overrides["sys/packages/core/list/-/call", JSON] = problem(429, "busy")
        self.check(2, calls=True)
        self.assertEqual(len(self.peer.calls), 1)

    def test_mounted(self):
        rows = self.check()
        self.assertEqual(sum(r["status"] == "pass" for r in rows), 9)
        self.assertTrue(any("empty inventory" in r["detail"] for r in rows))
        expected = [("", JSON), ("sys/capabilities", JSON)] + [
            (path, media)
            for path in ("-/list?limit=1", "-/types", "-/operations")
            for media in (JSON, LINES)
        ]
        self.assertEqual(
            self.peer.seen, [("GET", self.peer.mount + p, m, None) for p, m in expected]
        )

    def test_frozen_root_profile(self):
        minimum = {
            "version": "0.2.3",
            "links": {"serviceMeta": self.root + "sys/capabilities"},
        }
        auth = {"methods": [{"scheme": "Bearer", "flow": "manual"}]}
        baseline = self.check()
        requests = self.peer.seen.copy()
        for fields, failure in [
            ({}, None),
            ({"base": self.root}, None),
            ({"authentication": auth}, "additionalProperties"),
            ({"metadata": {}}, "additionalProperties"),
            ({"version": "0.2.3-rc.7.0", "authentication": auth,
              "links": {"serviceMeta": self.root + "-/capabilities"}}, "unsupported wire version"),
            ({"version": "0.2.3-rc.7"}, "/version must be 0.2.3"),
        ]:
            with self.subTest(fields=fields):
                body = json.dumps(minimum | fields).encode()
                self.overrides["", JSON] = (200, JSON, body, {})
                self.peer.seen.clear()
                code = int(failure is not None)
                rows = self.check(code)
                unsupported = "version" in fields
                expected = requests[:1] if unsupported else requests
                self.assertEqual(self.peer.seen, expected)
                self.assertEqual(rows[1:], baseline[-1:] if unsupported else baseline[1:])
                self.peer.seen.clear()
                output = self.check(code, text=True)
                self.assertEqual(self.peer.seen, expected)
                notice = "cannot determine validity under another profile"
                if failure:
                    self.assertEqual(rows[0]["case"], "GET / json")
                    self.assertEqual(rows[0]["status"], "fail")
                    self.assertIn(failure, rows[0]["detail"])
                    self.assertNotIn(notice, rows[0]["detail"])
                    self.assertIn(rows[0]["detail"], output)
                    self.assertEqual(output.count(notice), 1)
                else:
                    self.assertEqual(rows, baseline)
                    self.assertNotIn(notice, output)

    def test_root(self):
        self.peer.mount = "/"
        self.rows["types"] = [
            {
                "type": "BeadType",
                "id": {"id": "types/post"},
                "body": {
                    "memberName": "post",
                    "bodySchema": {"kind": "scalar", "of": "string"},
                    "supertypes": [],
                },
            }
        ]
        self.rows["operations"] = [
            {
                "type": "Operation",
                "id": {"id": "commands/publish"},
                "body": {"memberName": "publish", "signature": {}},
            }
        ]
        self.assertIn("PASS", self.check(text=True))

    def test_unsupported_and_denied(self):
        del self.basis["operations"]
        for media in (JSON, LINES):
            self.overrides["-/operations", media] = problem(
                501, "capability-not-supported"
            )
            self.overrides["-/types", media] = problem(403, "forbidden")
        rows = self.check()
        self.assertEqual(sum(r["status"] == "unsupported" for r in rows), 2)
        self.assertEqual(sum("denied" in r["detail"] for r in rows), 2)

    def test_advertised_but_missing(self):
        self.overrides["-/types", JSON] = problem(501, "capability-not-supported")
        self.assertIn("501", self.check(1, text=True))

    def test_undeclared_success(self):
        del self.basis["types"]
        self.assertIn("absent from", self.check(1, text=True))

    def test_no_redirect_or_foreign_link(self):
        self.overrides["", JSON] = (302, JSON, b"", {"Location": "/elsewhere"})
        self.overrides["sys/capabilities", JSON] = (
            200,
            JSON,
            b'{"id":{},"body":{},"type":"private-content"}',
            {"Link": '<https://outside.invalid/>; rel="service"'},
        )
        output = self.check(1, text=True)
        self.assertIn("302", output)
        self.assertIn("/id", output)
        self.assertNotIn("private-content", output)
        self.assertEqual(len(self.peer.seen), 8)
        self.assertTrue(
            all(p.startswith(self.peer.mount) for _, p, _, _ in self.peer.seen)
        )

    def test_bad_member_and_jsonl(self):
        self.rows["operations"] = [
            {"type": "Operation", "id": {"id": "ops/a"}, "body": {}}
        ]
        self.overrides["-/types", LINES] = (200, LINES, b"{}", {"Vary": "Accept"})
        output = self.check(1, text=True)
        self.assertIn("/0/body", output)
        self.assertIn("LF", output)

    def test_rate_limit(self):
        self.overrides["", JSON] = problem(429, "rate-limited")
        self.assertEqual(self.check(2)[0]["status"], "incomplete")
        self.assertEqual(len(self.peer.seen), 1)

    def test_wrong_service_link(self):
        status, media, raw, headers = self.fixture("sys/capabilities", JSON)
        headers["Link"] = '</>; rel="service"'
        self.overrides["sys/capabilities", JSON] = (status, media, raw, headers)
        self.assertIn('Link rel="service"', self.check(1, text=True))

    def test_duplicate_and_out_of_order(self):
        self.basis["list"]["maxLimit"] = 2
        row = {"id": {"id": "a"}, "type": "post", "body": {"title": "example"}}
        self.overrides["-/list?limit=2", JSON] = (
            200,
            JSON,
            json.dumps([row, row]).encode(),
            {"Vary": "Accept"},
        )
        self.overrides["-/list?limit=2", LINES] = (
            200,
            LINES,
            (
                json.dumps({**row, "id": {"id": "z"}}) + "\n" + json.dumps(row) + "\n"
            ).encode(),
            {"Vary": "Accept"},
        )
        output = self.check(1, text=True)
        self.assertIn("duplicate local ID", output)
        self.assertIn("ascending UTF-8", output)

    def test_no_foreign_service_meta(self):
        self.overrides["", JSON] = (
            200,
            JSON,
            b'{"version":"0.2.3","links":{"serviceMeta":"https://example.invalid/sys/capabilities"}}',
            {},
        )
        self.assertIn("serviceMeta", self.check(1, text=True))
        self.assertEqual(len(self.peer.seen), 8)

    def test_invalid_url(self):
        import argparse

        from bdp_provider import scope

        for url in (
            "ftp://example.test",
            "https://a:pw@host/",
            "http://host/?key=x",
            "http://host/a/%2e%2e/",
            "/local",
            "https://host/#x",
        ):
            with self.assertRaises(argparse.ArgumentTypeError):
                scope(url)


if __name__ == "__main__":
    unittest.main()
