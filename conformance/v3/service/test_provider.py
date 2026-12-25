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
        if hasattr(server, "metadata"):
            server.metadata.extend(
                key for key in self.headers if key.lower().startswith("bdp-meta-")
            )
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


class CandidateCheck(unittest.TestCase):
    root = PublicCheck.root

    def setUp(self):
        PublicCheck.setUp(self)
        self.peer.mount = "/blog/"
        self.next_override = None
        self.peer.metadata = []
        self.request_metadata = []
        self.basis["list"] = {}
        self.rows["list"] = [
            {"id": {"id": key}, "type": "Post", "body": {"title": "private text"}}
            for key in ("-/list", "articles/hello world")
        ]
        self.rows["types"] = [
            {
                "id": {"id": "custom/post"},
                "type": "BeadType",
                "body": {
                    "packageAuthority": "urn:example:editorial",
                    "memberName": "article/Post",
                    "bodySchema": {"kind": "scalar", "of": "string"},
                    "supertypes": [],
                },
            }
        ]
        self.rows["operations"] = [
            {
                "id": {"id": "custom/read"},
                "type": "Operation",
                "body": {
                    "packageAuthority": "https://example.org/catalog/v1",
                    "memberName": "Read",
                    "signature": {},
                },
            }
        ]

    def fixture(self, path, accept):
        if (path, accept) in self.overrides:
            return self.overrides[path, accept]
        headers = {"Vary": "Origin, Accept", "Link": f'<{self.root}>; rel="service"'}
        route = path.split("?")[0]
        if path.endswith("?pageSize=0"):
            return problem(400, "invalid-parameter")
        if route in ("", "-/capabilities"):
            if accept == LINES:
                return problem(406, "not-acceptable")
            value = (
                {
                    "version": "0.2.3-rc.7.0",
                    "links": {"serviceMeta": self.root + "-/capabilities"},
                }
                if not route
                else {
                    "scope": {
                        "storageClasses": ["durable"],
                        "revisionModel": "unversioned",
                        "idModel": "reusable",
                    },
                    "basis": self.basis,
                    "requestMetadata": self.request_metadata,
                }
            )
        elif route == "-/pages/opaque" and path.endswith("?a=%2B"):
            value = {"items": self.rows["list"][1:]}
        elif route in ("-/types", "-/operations", "-/list"):
            value = self.rows[route[2:]]
            if "&after=" in path:
                value = value[1:2]
            if path.endswith("pageSize=1"):
                value = {"items": value[:1]}
                if route == "-/list":
                    value["next"] = (
                        self.next_override or self.root + "-/pages/opaque?a=%2B"
                    )
        else:
            from urllib.parse import unquote

            choices = [
                r
                for rows in self.rows.values()
                for r in rows
                if r["id"]["id"] == unquote(path)
            ]
            if not choices:
                return problem(404, "resource-not-found")
            (value,) = choices
        if (
            accept == "text/markdown"
            or accept is None
            and route in ("", "-/capabilities", "-/types", "-/operations")
        ):
            return 200, "text/markdown", b"# Index\n", headers
        if accept == LINES:
            return (
                200,
                LINES,
                b"".join(json.dumps(r).encode() + b"\n" for r in value),
                headers,
            )
        return 200, JSON, json.dumps(value).encode(), headers

    def run_cli(self, code=0, calls=False):
        script = os.environ.get("BDP_CHECK_BIN")
        cmd = (
            [script]
            if script
            else [
                sys.executable,
                "-c",
                "from bdp_provider import main; raise SystemExit(main())",
            ]
        )
        r = subprocess.run(
            cmd
            + ["--profile", "c0", self.root, "--json"]
            + (["--read-calls"] if calls else []),
            cwd=None if script else Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(r.returncode, code, r.stderr + r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("private text", r.stdout)
        self.assertFalse(self.peer.calls)
        self.assertTrue(
            all(
                method == "GET" and auth is None and path.startswith(self.peer.mount)
                for method, path, _, auth in self.peer.seen
            )
        )
        if calls:
            self.assertFalse(self.peer.seen)
            return
        report = json.loads(r.stdout)
        self.assertEqual(report["profile"], "c0")
        self.assertFalse(report["readCalls"])
        self.assertEqual(report["exit"], code)
        self.details = {r["case"]: r["detail"] for r in report["results"]}
        return {r["case"]: r["status"] for r in report["results"]}

    def test_custom_types_both_mounts(self):
        for mount in ("/", "/stores/my%20blog/"):
            self.peer.mount = mount
            self.peer.seen.clear()
            result = self.run_cli()
            self.assertEqual(result["call"], "unsupported")
            self.assertEqual(result["GET /-/list pages"], "pass")
            paths = [r[1] for r in self.peer.seen]
            self.assertEqual(paths.count(mount + "-/pages/opaque?a=%2B"), 2)
            for key in (
                "%2D/list",
                "custom/read",
                "custom/post",
                "articles/hello%20world",
            ):
                self.assertIn(mount + key, paths)

    def test_consistently_missing_authority(self):
        # Equality across formats cannot detect a field absent everywhere.
        for kind in ("types", "operations"):
            del self.rows[kind][0]["body"]["packageAuthority"]
        result = self.run_cli(1)
        for kind in ("types", "operations"):
            label = f"GET /-/{kind} JSON"
            self.assertEqual(result[label], "fail")
            self.assertIn("/body/packageAuthority", self.details[label])

    def test_member_address(self):
        # Keep the envelope authority available as a decoy. The installed
        # member's defining authority must be explicit in its own body.
        for kind in ("types", "operations"):
            self.rows[kind][0]["authority"] = "urn:example:model"
        for mount in ("/", "/blog/"):
            self.peer.mount = mount
            for field in ("packageAuthority", "memberName"):
                for surface in ("index", "variants", "point wildcard"):
                    with self.subTest(mount=mount, field=field, surface=surface):
                        self.peer.seen.clear()
                        self.overrides.clear()
                        wanted = []
                        for kind in ("types", "operations"):
                            row = self.rows[kind][0]
                            bad = dict(row, body=dict(row["body"]))
                            del bad["body"][field]
                            index = "-/" + kind
                            point = row["id"]["id"]
                            headers = {
                                "Vary": "Accept",
                                "Link": f'<{self.root}>; rel="service"',
                            }

                            def override(path, accept, doc, label):
                                media = LINES if accept == LINES else JSON
                                raw = (json.dumps(doc) + "\n").encode()
                                self.overrides[path, accept] = 200, media, raw, headers
                                wanted.append(f"GET /{index} {label}")

                            if surface == "index":
                                override(index, JSON, [bad], "JSON")
                            elif surface == "variants":
                                override(index, LINES, bad, LINES)
                                override(index, "*/*", [bad], "*/*")
                                override(
                                    index + "?pageSize=1", JSON, {"items": [bad]}, "pages"
                                )
                                override(point, JSON, bad, "item 0 point GET")
                            else:
                                override(point, "*/*", bad, "item 0 point GET")
                        result = self.run_cli(1)
                        self.assertCountEqual(
                            [k for k, v in result.items() if v == "fail"], wanted
                        )
                        for label in wanted:
                            self.assertIn("/body/" + field, self.details[label])

    def test_empty(self):
        self.rows = {k: [] for k in self.rows}
        self.overrides["-/list?limit=2&pageSize=1", JSON] = (
            200,
            JSON,
            b'{"items":[]}',
            {"Vary": "Accept"},
        )
        result = self.run_cli()
        for k in self.rows:
            self.assertEqual(result[k + " point"], "untested")

    def test_forbidden_next(self):
        for suffix in (
            "../other",
            "-/pages/..",
            "-/pages/a#fragment",
            "-/pages/a/b",
            "-/pages/%2e%2e",
        ):
            self.next_override = self.root + suffix
            self.assertEqual(self.run_cli(1)["GET /-/list pages"], "fail")
            self.assertFalse(any(suffix in x[1] for x in self.peer.seen))

    def test_foreign_origin(self):
        self.next_override = (
            self.root.replace("127.0.0.1", "user@127.0.0.1") + "-/pages/secret"
        )
        self.assertEqual(self.run_cli(1)["GET /-/list pages"], "fail")
        self.next_override = self.root.replace("/blog/", "/else/") + "-/pages/secret"
        self.assertEqual(self.run_cli(1)["GET /-/list pages"], "fail")
        self.assertFalse(any("secret" in x[1] for x in self.peer.seen))

    def test_different_port(self):
        with HTTPServer(("127.0.0.1", 0), Peer) as other:
            self.next_override = (
                f"http://127.0.0.1:{other.server_port}/blog/-/pages/secret"
            )
            self.assertEqual(self.run_cli(1)["GET /-/list pages"], "fail")

    def test_capability_and_media_gaps(self):
        self.basis["call"] = {}
        self.overrides["-/operations", JSON] = problem(
            501, "capability-not-supported"
        )
        self.overrides["-/types", None] = (200, "text/markdown", b"ok", {})
        result = self.run_cli(1)
        self.assertEqual(result["GET /-/operations JSON"], "fail")
        self.assertEqual(result["GET /-/types default"], "fail")
        self.assertEqual(result["call"], "untested")

    def test_budget_and_empty_intermediate(self):
        for suffix, token in [("opaque?a=%2B", "third"), ("third", "fourth")]:
            body = {"items": [], "next": self.root + "-/pages/" + token}
            self.overrides["-/pages/" + suffix, None] = (
                200, JSON, json.dumps(body).encode(), {"Vary": "Accept"}
            )
        result = self.run_cli()
        self.assertEqual(result["list remaining pages"], "untested")
        self.assertFalse(any("fourth" in x[1] for x in self.peer.seen))

    def test_bad_values(self):
        self.rows["list"].reverse()
        del self.rows["types"][0]["body"]["bodySchema"]
        self.rows["operations"][0]["body"]["extra"] = True
        result = self.run_cli(1)
        for k in self.rows:
            self.assertEqual(result["GET /-/" + k + " JSON"], "fail")

    def test_authenticated_scope(self):
        self.overrides["-/capabilities", JSON] = (
            401,
            "application/problem+json",
            b"{}",
            {"WWW-Authenticate": "Bearer"},
        )
        result = self.run_cli()
        self.assertEqual(result["GET /-/capabilities JSON"], "untested")
        self.assertEqual(result["dependent checks"], "untested")

    def test_loop_and_null(self):
        self.next_override = self.root + "-/pages/opaque?a=%2B"
        for page in (
            {"items": [], "next": self.next_override},
            {"items": [], "next": None},
            {"items": self.rows["list"]},
        ):
            self.overrides["-/pages/opaque?a=%2B", None] = (
                200,
                JSON,
                json.dumps(page).encode(),
                {"Vary": "Accept"},
            )
            self.assertEqual(self.run_cli(1)["GET /-/list pages"], "fail")

    def test_required_metadata(self):
        required = dict(
            name="workspaceId", type=dict(kind="scalar", of="string"), required=True
        )
        self.request_metadata = [dict(required, name="other", default="ok"), required]
        for mount in ("/", "/blog/"):
            self.peer.mount = mount
            self.peer.seen.clear()
            self.overrides["-/types?pageSize=1", JSON] = (
                200,
                JSON,
                json.dumps(
                    {"items": [], "next": self.root + "-/pages/secret"}
                ).encode(),
                {"Vary": "Accept"},
            )
            result = self.run_cli()
            paths = {path[len(mount) :] for _, path, _, _ in self.peer.seen}
            self.assertEqual(
                {path.partition("?")[0] for path in paths},
                {"", "-/capabilities", "-/types", "-/operations"},
            )
            for kind in ("types", "operations"):
                self.assertIn("-/" + kind + "?pageSize=1", paths)
                self.assertEqual(result[f"GET /-/{kind} JSON"], "pass")
                self.assertEqual(result[f"GET /-/{kind} item 0 point GET"], "untested")
            self.assertEqual(result["types continuation"], "untested")
            self.assertEqual(result["GET /-/list JSON"], "untested")
            self.assertFalse(self.peer.metadata)

    def test_metadata_defaults(self):
        self.request_metadata = [
            dict(name=name, type=dict(kind="scalar", of=kind), required=True, default=v)
            for name, kind, v in (
                ("workspaceId", "string", ""),
                ("count", "integer", 0),
                ("flag", "bool", False),
            )
        ] + [
            dict(name="opt", type=dict(kind="scalar", of="string")),
            dict(
                name="nullable",
                required=True,
                default=None,
                type=dict(
                    kind="union",
                    options=[
                        dict(kind="literal", value=None),
                        dict(kind="scalar", of="string"),
                    ],
                ),
            ),
        ]
        for mount in ("/", "/blog/"):
            self.peer.mount = mount
            self.peer.seen.clear()
            result = self.run_cli()
            self.assertEqual(result["GET /-/list JSON"], "pass")
            self.assertEqual(result["GET /-/types item 0 point GET"], "pass")
            self.assertEqual(result["GET /-/operations item 0 point GET"], "pass")
            self.assertEqual(
                sum(
                    path == mount + "-/pages/opaque?a=%2B"
                    for _, path, _, _ in self.peer.seen
                ),
                2,
            )
            self.assertFalse(self.peer.metadata)

    def test_missing_metadata_does_not_hide_bootstrap_failure(self):
        self.request_metadata = [
            dict(
                name="workspaceId", type=dict(kind="scalar", of="string"), required=True
            )
        ]
        self.overrides["-/types", JSON] = problem(400, "invalid-parameter")
        result = self.run_cli(1)
        self.assertEqual(result["GET /-/types JSON"], "fail")
        self.assertEqual(result["GET /-/list JSON"], "untested")

    def test_wrong_link_and_after(self):
        self.overrides["custom/post", JSON] = (
            200,
            JSON,
            json.dumps(self.rows["types"][0]).encode(),
            {"Vary": "Accept", "Link": '</>; rel="service"'},
        )
        self.overrides["-/list?limit=1&after=-%2Flist", JSON] = (
            200,
            JSON,
            json.dumps(self.rows["list"][:1]).encode(),
            {"Vary": "Accept"},
        )
        result = self.run_cli(1)
        self.assertEqual(result["GET /-/types item 0 point GET"], "fail")
        self.assertEqual(result["GET /-/list after"], "fail")

    def test_no_post(self):
        self.run_cli(2, True)

    def test_wrong_version_stops(self):
        self.overrides["", JSON] = (
            200,
            JSON,
            json.dumps(
                {
                    "version": "0.2.3",
                    "links": {"serviceMeta": self.root + "-/capabilities"},
                }
            ).encode(),
            {"Vary": "Accept"},
        )
        self.run_cli(1)
        self.assertEqual(len(self.peer.seen), 1)

    def test_denied_redirect_and_budget(self):
        self.overrides["-/types", JSON] = problem(403, "forbidden")
        self.overrides["custom/read", JSON] = (
            302,
            JSON,
            b"",
            {"Location": self.root + "never"},
        )
        self.overrides["-/list?limit=2", LINES] = (
            200,
            LINES,
            b"{}",
            {"Vary": "Accept"},
        )
        result = self.run_cli(1)
        self.assertEqual(result["GET /-/types JSON"], "untested")
        self.assertEqual(result["GET /-/operations item 0 point GET"], "fail")
        self.assertEqual(result["GET /-/list application/jsonl"], "fail")
        self.assertFalse(any("never" in x[1] for x in self.peer.seen))
        self.overrides["", JSON] = problem(429, "rate-limited")
        self.run_cli(2)


if __name__ == "__main__":
    unittest.main()
