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
        self.server.headers.append(self.headers)
        status, doc, *extra = self.server.responses.get(
            self.path, (404, {"code": "resource-not-found", "status": 404})
        )
        data = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
        self.send_response(status)
        for key, value in extra or [("Content-Type", "application/json")]:
            self.send_header(key, value)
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
        self.headers = server.headers = []
        self.caps = self.responses["/store/sys/capabilities"][1]["body"]
        worker = threading.Thread(
            target=server.serve_forever, args=(0.01,), daemon=True
        )
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/store"
        self.client = Client(self.url)

    def test_candidate_bootstrap(self):
        link = self.url + "/-/capabilities"
        root = {"version": "0.2.3-rc.7.0", "links": {"serviceMeta": link}}
        self.responses["/store/"] = (200, root)
        document = {"scope": {"revisionModel": "unversioned", "idModel": "reusable",
                              "storageClasses": ["durable"]},
                    "basis": {"list": {}, "show": {}, "operations": {}, "types": {}}}
        self.responses["/store/-/capabilities"] = (200, document)
        self.assertEqual(self.client.bootstrap(), document)
        self.assertEqual(self.events[-1][1], "/store/-/capabilities")
        self.responses["/store/-/capabilities"] = (200, {"body": document})
        with self.assertRaises(ProtocolError):
            self.client.bootstrap()
        for bad in ({"version": "0.2.3-rc.7.1"},
                    {"version": "0.2.3-rc.8"},
                    {"version": "0.2.3-rc.8.1"},
                    {"version": "0.2.3-rc.8.1.1"},
                    {"version": "0.2.3-rc.8.1.2"},
                    {"links": {"serviceMeta": self.url + "/sys/capabilities"}}):
            self.responses["/store/"] = (200, root | bad)
            self.events.clear()
            with self.assertRaises(ProtocolError):
                self.client.bootstrap()
            self.assertEqual([e[1] for e in self.events], ["/store/"])

    def test_candidate_sequence(self):
        self.responses["/store/"] = (200, {
            "version": "0.2.3-rc.7.0",
            "links": {"serviceMeta": self.url + "/-/capabilities"},
        })
        self.responses["/store/-/capabilities"] = (200, {"scope": {}, "basis": {"call": {}}})
        marker = {"$bdp": "urn:bdp:stream:error"}
        nested = {"data": marker}
        values = [False, None, nested, {"$bdp": "ordinary"}]
        reply = {"callId": "c7", "cause": "a1", "metadata": {"trace": "x"}}
        for mode, media in (("jsonl", "application/jsonl"), ("sse", "text/event-stream")):
            def record(value, failure=False):
                data = json.dumps(value).encode()
                if mode == "jsonl":
                    return data + b"\n"
                prefix = b"event: failure\n" if failure else b""
                return prefix + b"data: " + data + b"\n\n"

            def read(raw):
                self.responses["/store/demo/-/call"] = (200, raw, ("Content-Type", media))
                return self.client.call("demo", {}, mode=mode)

            data = b"".join(map(record, values))
            self.assertEqual(read(b""), [])
            self.assertEqual(read(data), values)
            self.assertEqual(self.client.last_transfer, data)
            self.assertIsNone(self.client.last_reply)
            for outcome in (
                {"kind": "failure", "error": False},
                {"kind": "fault", "problem": {
                    "type": "urn:problem", "title": "Unavailable", "status": 503,
                    "code": "unavailable", "retry": "after-delay",
                }},
                {"kind": "canceled", "reason": "stop"},
            ):
                error = marker | reply | {"outcome": outcome}
                with self.assertRaises(Settlement) as caught:
                    read(data + record(error, True))
                self.assertEqual(caught.exception.body, outcome)
                self.assertEqual(self.client.last_reply, reply | {"outcome": outcome})
                self.assertEqual(self.client.last_metadata, reply["metadata"])
            malformed = [
                data[:-1], record(marker, True), record(error, True) + data,
                record(error | {"outcome": {"kind": "success", "value": None}}, True),
                record(error | {"metadata": None}, True),
                record(error | {"callId": ""}, True),
            ]
            if mode == "sse":
                malformed.extend([record(error), record(1, True)])
            for raw in malformed:
                with self.subTest(mode=mode, raw=raw), self.assertRaises(ProtocolError):
                    read(raw)
            self.assertEqual(read(data), values)
            self.assertIsNone(self.client.last_reply)

    def test_empty_collections(self):
        self.assertEqual(self.client.catalog(), [])
        self.assertEqual(self.client.types(), [])
        self.assertEqual([event[0] for event in self.events], ["GET"] * 4)

    def test_redirect(self):
        self.responses["/store/"] = (302, {})
        with self.assertRaises(ProtocolError):
            self.client.discover()
        self.assertEqual(len(self.events), 1)

    def test_discovery_uses_effective_public_mount(self):
        # Two public origins and an alias reach the same logical dataset.
        # Even on a legacy response, base cannot redirect follow-up requests.
        public = self.url.removesuffix("/store")
        mounts = [
            (public, "/proxy/export%20one/"),
            (public.replace("127.0.0.1", "localhost"), "/proxy/alias/"),
            (public, "/front/tenant/"),
        ]
        for origin, path in mounts:
            with self.subTest(origin=origin, path=path):
                self.events.clear()
                root = origin + path
                self.responses[path] = (200, {
                    "version": "0.2.3",
                    "scope": "urn:test:dataset",
                    "base": public + "/wrong/",
                    "links": {"serviceMeta": root + "sys/capabilities"},
                })
                self.responses[path + "sys/capabilities"] = self.responses["/store/sys/capabilities"]
                self.responses[path + "-/operations"] = (200, [])
                client = Client(root)
                self.assertEqual(client.catalog(allow_legacy=False), [])
                self.assertEqual(self.events, [
                    ("GET", path + suffix, None)
                    for suffix in ("", "sys/capabilities", "-/operations")
                ])
                self.assertEqual([h["Host"] for h in self.headers[-3:]],
                                 [client.base.netloc] * 3)

    def test_redirect_requires_explicit_target_selection(self):
        # A front door redirects to the authorized tenant. The caller must
        # independently trust the final URL before reconnecting there.
        self.responses["/front/"] = (
            307, {}, ("Location", self.url + "/"), ("Content-Type", "application/json")
        )
        with self.assertRaises(ProtocolError):
            Client(self.url.removesuffix("store") + "front/").discover()
        self.assertEqual(self.events, [("GET", "/front/", None)])
        self.assertEqual(Client(self.url + "/").catalog(allow_legacy=False), [])
        self.assertEqual(self.events[1:], [
            ("GET", "/store/" + suffix, None)
            for suffix in ("", "sys/capabilities", "-/operations")
        ])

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

    def test_literal_hyphens_do_not_invoke_actions(self):
        for identifier, path in (
            ("-/list", "%2D/list"),
            ("-/operations", "%2D/operations"),
            ("a/-/call", "a/%2D/call"),
            ("-/-/-", "%2D/%2D/%2D"),
            ("a-b/--/%2D", "a-b/--/%252D"),
        ):
            with self.subTest(identifier=identifier):
                url = "/store/" + path
                item = {"id": {"id": identifier}}
                self.responses[url] = (200, item)
                self.assertEqual(self.client.show(identifier), item)
                self.assertEqual(self.events[-1], ("GET", url, None))
        target = "/store/a/%2D/call/-/call"
        self.responses[target] = (200, {
            "cause": "c", "callId": "k", "outcome": {"kind": "success", "value": 7}
        })
        self.assertEqual(self.client.call("a/-/call", {}), 7)
        self.assertEqual(self.events[-1], ("POST", target, {"arguments": {}}))
        self.assertEqual(self.client.operations(), [])
        self.assertEqual(self.events[-1], ("GET", "/store/-/operations", None))

    def test_local_only(self):
        for path in ("../a", "/elsewhere", "a/../call", "a//b", "foo/./bar"):
            with self.assertRaises(ValueError):
                self.client.call(path, {})
        self.assertFalse(self.events)

    def invoke(self, *words, status=0, tty=False):
        out = io.StringIO()
        with (
            patch.object(sys, "argv", ["bdp-python", *words]),
            patch.dict(os.environ, BDP_SCOPE=self.url),
            patch.object(out, "isatty", return_value=tty),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            self.assertEqual(main(), status, out.getvalue())
        return out.getvalue()

    def install(self, package, name, ident=None):
        row = {
            "id": {"id": ident or f"sys/packages/{package}/{name}"},
            "metadata": {"extern": {"cli": {"name": f"{package} {name}"}}},
            "body": {
                "packageAuthority": {
                    "scope": "uri",
                    "id": f"https://pkg.gastownhall.dev/{package}",
                    "rev": "v1",
                },
                "memberName": name,
                "signature": {"parameters": []},
            },
        }
        self.responses["/store/-/operations"][1].append(row)
        return row

    def test_candidate_multi_show(self):
        self.responses["/store/"] = (200, {
            "version": "0.2.3-rc.7.0",
            "links": {"serviceMeta": self.url + "/-/capabilities"},
        })
        self.responses["/store/-/capabilities"] = (200, {"scope": {}, "basis": {"operations": {}}})
        body = self.install("core", "show", "opaque/show")["body"]
        body["signature"]["parameters"] = [
            {"name": "target", "type": {"kind": "ref"}, "required": True},
            {"name": "select", "type": {"kind": "json-type"}},
        ]
        current, old = {"title": "Current"}, {"title": "Old"}
        missing = {"status": 404, "code": "resource-not-found"}
        retired = {"status": 410, "code": "resource-retired"}
        paths = ["item", "absent", "item?revision=r7", "gone", "item"]
        expected = [current, missing, old, retired, current]
        for path, value in zip(paths, expected):
            self.responses["/store/" + path] = (value.get("status", 200), value)
        for prefix in ([], ["reflected", "core"]):
            self.events.clear()
            out = self.invoke(*prefix, "show", "item", "absent", "item@r7", "gone", "item", status=4)
            self.assertEqual(json.loads(out), expected)
            self.assertEqual(self.events[3:], [("GET", "/store/" + path, None) for path in paths])
        self.events.clear()
        suffix = "select=%7B%22include%22%3A%5B%22%2Ftitle%22%5D%7D"
        selected = ["/store/item?" + suffix, "/store/item?revision=r7&" + suffix]
        for path, value in zip(selected, (current, old)):
            self.responses[path] = (200, value)
        out = self.invoke("show", "item", "--select", '{"include":["/title"]}', "item@r7")
        self.assertEqual(json.loads(out), [current, old])
        self.assertEqual(self.events[3:], [("GET", path, None) for path in selected])
        self.events.clear()
        self.invoke("show", "item", "../invalid", status=1)
        self.assertEqual(len(self.events), 3)
        self.events.clear()
        out = self.invoke("show", "item", "item@r7", "item", "--json")
        self.assertEqual(json.loads(out), [current, old, current])
        self.assertEqual(len(self.events), 6)
        self.responses["/store/item"] = (200, b"# Current\n", ("Content-Type", "text/markdown"))
        out = self.invoke("show", "item", "absent", "item", tty=True, status=4)
        self.assertEqual(out.count("# Current"), 2)
        self.assertLess(out.index("# Current"), out.index("resource-not-found"))
        self.assertLess(out.index("resource-not-found"), out.rindex("# Current"))

    def test_candidate_missing_revision_is_usage_before_dispatch(self):
        self.responses["/store/"] = (200, {
            "version": "0.2.3-rc.7.0",
            "links": {"serviceMeta": self.url + "/-/capabilities"},
        })
        self.responses["/store/-/capabilities"] = (200, {"scope": {}, "basis": {"operations": {}, "call": {}}})
        root = Path(__file__).resolve().parents[1]
        pins = json.loads((root / "specs/generated/set1/manifest.json").read_text())["authorities"]
        for name in ("update", "delete"):
            body = self.install("core", name)["body"]
            body["packageAuthority"] = pins["core"]
            body["signature"]["parameters"] = [
                {"name": "target", "type": {"kind": "ref"}, "required": True,
                 "metadata": {"extern.cli": {"positional": 0}}},
                {"name": "ifRevision", "type": {"kind": "scalar", "of": "string"}},
            ]
            for prefix in ([], ["reflected", "core"]):
                with self.subTest(name=name, prefix=prefix):
                    self.events.clear()
                    out = io.StringIO()
                    err = io.StringIO()
                    argv = ["bdp-python", "--scope", self.url, *prefix, name, "a", "--if-revision"]
                    with (patch.object(sys, "argv", argv), contextlib.redirect_stdout(out),
                          contextlib.redirect_stderr(err)):
                        status = main()
                    self.assertEqual(status, 1, err.getvalue())
                    self.assertEqual(out.getvalue(), "")
                    self.assertIn("missing value for --if-revision", err.getvalue())
                    self.assertEqual([e[0] for e in self.events], ["GET"] * 3)

    def test_inventory_problem_and_call_fault_exit(self):
        self.responses["/store/"] = (200, {
            "version": "0.2.3-rc.7.0",
            "links": {"serviceMeta": self.url + "/-/capabilities"},
        })
        self.responses["/store/-/capabilities"] = (
            200, {"scope": {}, "basis": {"operations": {}, "call": {}}}
        )
        self.install("core", "list")
        for status, expected in ((400, 4), (405, 4), (501, 3), (503, 5)):
            problem = {"status": status, "code": "fixture", "title": "Fixture"}
            for name in ("types", "operations"):
                path = "/store/-/" + name
                previous = self.responses[path]
                self.responses[path] = (status, problem, ("Content-Type", "application/problem+json"))
                output = self.invoke(name, "--output-mode", "json", status=expected)
                self.assertEqual(json.loads(output), problem)
                self.responses[path] = previous
            fault = {"kind": "fault", "problem": problem}
            self.responses["/store/sys/packages/core/list/-/call"] = (
                status, {"callId": "id", "cause": "c", "outcome": fault}
            )
            self.assertEqual(json.loads(self.invoke("list", status=expected)), fault)
            with patch("bdp.cli.project", side_effect=Settlement(200, fault)):
                self.assertEqual(json.loads(self.invoke("list", status=expected)), fault)

    def test_terminal_call(self):
        body = self.install("core", "list")["body"]
        path = "/store/sys/packages/core/list/-/call"
        for kind in ("array", "sequence"):
            body["signature"]["success"] = {"kind": kind}
            self.responses[path] = (200, b"# Result", ("Content-Type", "text/markdown"))
            self.assertEqual(self.invoke("list", tty=True), "# Result")
            self.assertEqual(
                [h["Accept"] for h in self.headers[-4:]],
                ["application/json"] * 3 + ["text/markdown, application/json;q=0.5"],
            )
            self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))
            self.responses[path] = (
                200,
                {
                    "cause": "c",
                    "callId": "id",
                    "outcome": {"kind": "success", "value": []},
                },
            )
            for tty, args in [
                (True, []),
                (False, []),
                (True, ["--json"]),
                (True, ["--output-mode=json"]),
            ]:
                self.assertEqual(self.invoke("list", *args, tty=tty), "[]\n")
                if args or not tty:
                    self.assertEqual(self.headers[-1]["Accept"], "application/json")
            self.invoke("list", "--output-mode=markdown", status=5)
        self.responses[path] = (406, {"code": "not-acceptable", "status": 406})
        self.events.clear()
        self.invoke("list", tty=True, status=4)
        self.assertEqual([e[0] for e in self.events], ["GET"] * 3 + ["POST"])

    def test_terminal_discovery(self):
        self.responses["/store/-/types"] = (
            200,
            b"# Types",
            ("Content-Type", "text/markdown"),
        )
        self.assertEqual(self.invoke("types", tty=True), "# Types")
        self.assertEqual(self.invoke("types", "--output-mode", "markdown"), "# Types")
        self.assertEqual(
            [h["Accept"] for h in self.headers],
            [
                "application/json",
                "application/json",
                "text/markdown, application/json;q=0.5",
                "application/json",
                "application/json",
                "text/markdown",
            ],
        )
        self.events.clear()
        self.invoke("discover", "--output-mode=jsonl", status=1)
        self.assertEqual(len(self.events), 2)

    def test_terminal_show(self):
        self.install("core", "show")["body"]["signature"]["parameters"] = [
            {"name": "target", "type": {"kind": "ref"}, "required": True}
        ]
        path = "/store/a?revision=r7"
        self.responses[path] = (200, b"# Item", ("Content-Type", "text/markdown"))
        self.assertEqual(self.invoke("show", "a@r7", tty=True), "# Item")
        self.assertEqual(
            self.headers[-1]["Accept"], "text/markdown, application/json;q=0.5"
        )
        self.responses[path] = (200, "literal")
        self.assertEqual(self.invoke("show", "a@r7", tty=True), '"literal"\n')
        self.invoke("show", "a@r7", "--output-mode=markdown", status=5)
        self.assertEqual(self.headers[-1]["Accept"], "text/markdown")
        self.assertEqual(self.events.count(("GET", path, None)), 3)

    def test_root_help(self):
        names = [
            "show",
            "list",
            "create",
            "update",
            "delete",
            "query",
            "search",
            "graph",
            "count",
        ]
        for name in names[:5]:
            self.install("core", name)
        for name in names[5:]:
            self.install("stdlib", name)
        self.install("other", "show")
        self.install("other", "publish")
        self.assertEqual(self.invoke("--help").splitlines(), sorted(names))
        self.assertIn("core/show", self.invoke("show", "--help"))
        self.assertIn("other publish", self.invoke("reflected", "--help"))
        self.assertFalse(any(e[0] == "POST" for e in self.events))

    def test_root_calls_keep_installed_ids(self):
        for package, name, ident in (
            ("core", "list", "sys/packages/core/list"),
            ("stdlib", "count", "sys/packages/stdlib/count"),
            ("stdlib", "query", "actions/42"),
        ):
            self.install(package, name, ident)
            path = "/store/" + ident + "/-/call"
            self.responses[path] = (
                200,
                {
                    "cause": "c",
                    "callId": "id",
                    "outcome": {"kind": "success", "value": 0},
                },
            )
            for words in [(name,), ("reflected", package, name)]:
                self.assertEqual(
                    self.invoke("--scope", self.url, *words, "--json").strip(), "0"
                )
                self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))

    def test_operation_hints_on_mounted_peer(self):
        row = self.install("issue", "countReadyWork", "actions/42")
        path = "/store/actions/42/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": 0}})
        hints = {"name": "ready-count", "aliases": ["/pending/count"]}
        for metadata in (
            {"extern.cli": hints},
            {"extern": {"cli": hints}},
            {"extern.cli": hints, "extern": {"cli": dict(reversed(hints.items()))}},
        ):
            row["metadata"] = metadata
            for words in (("ready-count",), ("pending", "count")):
                self.assertEqual(self.invoke("reflected", *words).strip(), "0")
                self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))
        row["body"]["metadata"] = row.pop("metadata")
        self.assertIn("ready-count", self.invoke("reflected", "--help").splitlines())
        self.assertNotIn("ready-count", self.invoke("--help").splitlines())

    def test_hidden_operation_is_callable_but_unlisted(self):
        row = self.install("issue", "addComment", "installed/append")
        row["metadata"] = {"extern.cli": {
            "name": "comment", "aliases": ["/comments/add"], "hidden": True,
        }}
        path = "/store/installed/append/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": {}}})
        self.assertEqual(self.invoke("reflected", "--help").strip(), "")
        self.invoke("reflected", "comments", "add")
        self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))

    def test_literal_operation_and_parameter_names(self):
        for member, command in (("deferIssue", "defer"), ("releaseIssue", "unclaim")):
            row = self.install("issue", member, "installed/" + member)
            row["metadata"] = {"extern.cli": {"name": command, "mount": "/"}}
            row["body"]["signature"]["parameters"] = [
                {"name": "issue", "required": True, "type": {"kind": "ref"},
                 "metadata": {"extern.cli": {"positional": 0}}}
            ]
            path = "/store/installed/" + member + "/-/call"
            self.responses[path] = (200, {"outcome": {"kind": "success", "value": {}}})
            self.invoke("reflected", command, "item@r5")
            self.assertEqual(self.events[-1], ("POST", path, {
                "arguments": {"issue": {"id": "item", "rev": "r5"}}
            }))

    def test_conflicting_operation_hints_refused_before_dispatch(self):
        row = self.install("issue", "countDependencyEdges")
        old = {"name": "dep count"}
        for other in ({"name": "other"}, {}, [], None):
            row["metadata"] = {"extern.cli": other, "extern": {"cli": old}}
            self.assertIn("operation hints", self.invoke("reflected", "dep", "count", status=5))
        for invalid in ({"name": 1}, {"aliases": "foo"}, {"aliases": [None]}, {"hidden": 1}):
            row["metadata"] = {"extern.cli": invalid}
            self.assertIn("operation hints", self.invoke("reflected", "--help", status=5))
        row["metadata"] = {"extern.cli": old}
        row["body"]["metadata"] = {"extern": {"cli": {"name": "other"}}}
        self.assertIn("operation hints", self.invoke("reflected", "dep", "count", status=5))
        self.assertFalse(any(event[0] == "POST" for event in self.events))

    def test_root_ignores_reflected_operation_names(self):
        row = self.install("core", "list", "mounted/custom")
        row["metadata"] = {"extern.cli": {"name": "browse items"}}
        path = "/store/mounted/custom/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": []}})
        for words in (("list",), ("reflected", "browse", "items")):
            self.invoke(*words)
            self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))

    def test_list_include_system(self):
        row = self.install("core", "list", "mounted/read")
        row["body"]["signature"]["parameters"] = [
            {"name": "includeSystem", "type": {"kind": "scalar", "of": "bool"},
             "default": False, "metadata": {"extern.cli": {"flag": "include-system"}}},
        ]
        path = "/store/mounted/read/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": []}})
        for words in (("list",), ("reflected", "core", "list")):
            for flags, args in (([], {}), (["--include-system"], {"includeSystem": True})):
                self.invoke(*words, *flags)
                self.assertEqual(self.events[-1], ("POST", path, {"arguments": args}))
            self.events.clear()
            self.invoke(*words, "--include-system", "--include-system", status=1)
            self.assertFalse(any(event[0] == "POST" for event in self.events))

    def test_literal_parameter_hints(self):
        row = self.install("memory", "remember", "actions/42")
        title = {"positional": 0}
        row["body"]["signature"]["parameters"] = [
            {"name": "title", "required": True, "type": {"kind": "scalar", "of": "string"},
             "metadata": {"extern.cli": title}},
            {"name": "key", "type": {"kind": "ref"},
             "metadata": {"extern.cli": {"flag": "identifier"}}},
        ]
        path = "/store/actions/42/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": True}})
        words = ("reflected", "memory", "remember")
        self.assertIn("--identifier key", self.invoke(*words, "--help"))
        for metadata in ({"extern.cli": title}, {"extern": {"cli": title}},
                         {"extern.cli": title, "extern": {"cli": title}}):
            row["body"]["signature"]["parameters"][0]["metadata"] = metadata
            self.invoke(*words, "Note", "--identifier", "item")
            self.assertEqual(self.events[-1], ("POST", path, {
                "arguments": {"title": "Note", "key": {"id": "item"}}
            }))

    def test_projected_array_flags_and_positionals(self):
        row = self.install("label", "add", "actions/42")
        row["body"]["signature"]["parameters"] = [
            {"name": "refs", "type": {"kind": "array", "element": {"kind": "ref"}},
             "metadata": {"extern.cli": {"positional": 0, "flag": "refs"}}},
            {"name": "labels", "type": {"kind": "array", "element": {"kind": "scalar", "of": "string"}},
             "metadata": {"extern.cli": {"positional": 1, "flag": "labels"}}},
        ]
        path = "/store/actions/42/-/call"
        self.responses[path] = (200, {"outcome": {"kind": "success", "value": []}})
        words = ("reflected", "label", "add")
        self.invoke(*words, "A", "B", "red,blue", '"green","gold"', '["test"]')
        self.assertEqual(self.events[-1], ("POST", path, {"arguments": {
            "refs": [{"id": "A"}], "labels": ["B", "red,blue", '"green","gold"', '["test"]']
        }}))
        self.invoke(*words, "--refs", "A,B@r1", "--labels", "red,blue",
                    '--labels="hot,pink",green', "--refs=C")
        self.assertEqual(self.events[-1], ("POST", path, {"arguments": {
            "refs": [{"id": "A"}, {"id": "B", "rev": "r1"}, {"id": "C"}],
            "labels": ["red", "blue", "hot,pink", "green"]
        }}))
        self.invoke(*words, "A", "--labels", '"x,y","he said ""hi"""', "--labels", "end")
        self.assertEqual(
            self.events[-1][2]["arguments"]["labels"], ["x,y", 'he said "hi"', "end"]
        )
        for malformed in ('red,"unfinished', 'bare"quote', "a,b\nc,d", "\nno", ""):
            with self.subTest(malformed=malformed):
                start = len(self.events)
                self.invoke(*words, "A", "--labels", "end", "--labels", malformed, status=1)
                self.assertFalse(any(method == "POST" for method, *_ in self.events[start:]))

    def test_inconsistent_parameter_hints_refused_before_call(self):
        row = self.install("memory", "recall")
        for literal in ({"positional": 1}, {"positional": False}, [], None):
            row["body"]["signature"]["parameters"] = [
                {"name": "key", "required": True, "type": {"kind": "ref"},
                 "metadata": {"extern.cli": literal, "extern": {"cli": {"positional": 0}}}}
            ]
            self.assertIn("parameter hints", self.invoke(
                "reflected", "memory", "recall", "item", status=5
            ))
        self.assertFalse(any(e[0] == "POST" for e in self.events))

    def test_root_ambiguity(self):
        self.install("core", "list")
        self.install("core", "list", "other/list")
        self.assertIn("ambiguous", self.invoke("list", status=5))
        self.assertFalse(any(e[0] == "POST" for e in self.events))

    def test_dedicated_core_bindings_are_not_call_commands(self):
        manifest = Path(__file__).resolve().parents[1] / "specs/generated/set1/manifest.json"
        pins = json.loads(manifest.read_text())["authorities"]
        names = ("types", "operations", "revisions", "changes", "export", "import", "invoke")
        for name in names:
            row = self.install("core", name, "relocated/" + name)
            row["body"]["packageAuthority"] = pins["core"]
        self.assertEqual(self.invoke("--help").strip(), "")
        for name in names:
            self.assertIn("unknown operation", self.invoke("reflected", "core", name, status=1))
        self.assertIn("unknown operation", self.invoke("invoke", status=1))
        self.assertFalse(any(e[0] == "POST" for e in self.events))
        row["body"]["packageAuthority"] = pins["stdlib"]
        self.assertEqual(self.invoke("--help").strip(), "invoke")

    def test_standard_authorities_require_exact_generated_pin(self):
        from bdp.cli import standard_package

        manifest = Path(__file__).resolve().parents[1] / "specs/generated/set1/manifest.json"
        pins = json.loads(manifest.read_text())["authorities"]
        for name in ("core", "stdlib"):
            authority = pins[name]
            self.assertEqual(standard_package({"packageAuthority": authority}), name)
            prefix, digest, suffix = authority.rsplit(":", 2)
            changed = ("0" if digest[0] != "0" else "1") + digest[1:]
            for other in (f"{prefix}:{changed}:{suffix}", authority + ":extra"):
                self.assertIsNone(standard_package({"packageAuthority": other}))

    def test_current_standard_packages(self):
        root = Path(__file__).resolve().parents[1]
        pins = json.loads((root / "specs/generated/set1/manifest.json").read_text())[
            "authorities"
        ]
        show = self.install("core", "show", "opaque/12")["body"]
        show["packageAuthority"] = pins["core"]
        show["signature"]["parameters"] = [
            {"name": "target", "type": {"kind": "ref"}, "required": True}
        ]
        count = self.install("stdlib", "count", "opaque/37")["body"]
        count["packageAuthority"] = pins["stdlib"]
        self.responses["/store/a?revision=r7"] = (200, {"id": {"id": "a", "rev": "r7"}})
        self.responses["/store/opaque/37/-/call"] = (
            200, {"outcome": {"kind": "success", "value": 3}}
        )
        self.assertEqual(self.invoke("--help").splitlines(), ["count", "show"])
        self.invoke("show", "a@r7")
        self.assertEqual(self.events[-1], ("GET", "/store/a?revision=r7", None))
        self.assertIn("duplicate", self.invoke("show", "a", "--target", "b", status=1))
        for prefix in ([], ["reflected", "core"]):
            self.invoke(*prefix, "show", "--target", "a@r7")
            self.assertEqual(self.events[-1], ("GET", "/store/a?revision=r7", None))
        self.assertEqual(self.invoke("count").strip(), "3")
        self.assertEqual(
            self.events[-1], ("POST", "/store/opaque/37/-/call", {"arguments": {}})
        )

    def test_standard_show_target_without_parameter_hints(self):
        row = self.install("core", "show", "actions/42")
        row["body"]["signature"]["parameters"] = [{
            "name": "target", "required": True,
            "type": {"kind": "json-type", "jsonSchema": {
                "kind": "inline", "text": '{"type":"object"}',
            }},
        }]
        self.responses["/store/a?revision=r7"] = (200, {"id": {"id": "a", "rev": "r7"}})
        for args in (("a@r7",), ("--target", "a@r7"), ('{"id":"a","rev":"r7"}',)):
            self.invoke("show", *args)
            self.assertEqual(self.events[-1], ("GET", "/store/a?revision=r7", None))

    def test_rc6_standard_packages(self):
        root = Path(__file__).resolve().parents[1]
        path = root / "conformance/v3/service/fixtures/rc6/manifest.json"
        pins = json.loads(path.read_text())["authorities"]
        for package, name in (("core", "show"), ("stdlib", "count")):
            body = self.install(package, name)["body"]
            body["packageAuthority"] = pins[package]
        self.assertEqual(self.invoke("--help").splitlines(), ["count", "show"])

    def test_standard_package_requires_exact_authority(self):
        row = self.install("core", "show")["body"]
        legacy = row["packageAuthority"]
        for value in (
            legacy["id"], "urn:example:other:core", None,
            {**legacy, "scope": "https://other.example/"},
            {**legacy, "rev": "different"}, {"id": legacy["id"]},
        ):
            with self.subTest(authority=value):
                row["packageAuthority"] = value
                self.assertIn("unknown operation", self.invoke("show", status=1))
        self.assertFalse(any(e[0] == "POST" for e in self.events))

    def test_root_show(self):
        row = self.install("core", "show")
        row["body"]["signature"]["parameters"] = [
            {
                "name": "target",
                "type": {"kind": "ref"},
                "required": True,
                "metadata": {"extern": {"cli": {"positional": 0}}},
            }
        ]
        self.responses["/store/item"] = (200, {"id": {"id": "item"}})
        self.assertEqual(
            json.loads(self.invoke("show", "item")), {"id": {"id": "item"}}
        )
        self.assertEqual(self.events[-1], ("GET", "/store/item", None))
        for target in ("bdp/notes", "bdp/openapi"):
            path = "/store/" + target
            item = {"id": {"id": target}}
            self.responses[path] = (200, item)
            self.assertEqual(json.loads(self.invoke("show", target)), item)
            self.assertEqual(self.events[-1], ("GET", path, None))
        self.assertFalse(any(e[0] == "POST" for e in self.events))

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

    def test_direct_discovery_and_refresh(self):
        self.caps["requestMetadata"] = [
            {
                "name": "workspace",
                "required": True,
                "type": {"kind": "scalar", "of": "string"},
            }
        ]
        self.client.catalog()
        self.assertFalse(any("BDP-Meta-workspace" in h for h in self.headers))
        self.client.operations(metadata={"workspace": "été"})
        self.assertEqual(self.headers[-1]["BDP-Meta-workspace"], json.dumps("été"))
        with self.assertRaises(ValueError):
            self.client.show("note", metadata={})
        self.caps["requestMetadata"] = []
        self.client.bootstrap()
        with self.assertRaises(ValueError):
            self.client.operations(metadata={"workspace": "old"})
        self.assertEqual(self.events[-1][1], "/store/sys/capabilities")

    def test_mirrors(self):
        self.caps["requestMetadata"] = [
            {"name": "trace", "type": {"kind": "scalar", "of": "bool"}, "default": True}
        ]
        self.responses["/store/demo/-/call"] = (
            200,
            {"outcome": {"kind": "success", "value": 0}},
        )
        self.client.call("demo", {}, metadata={})
        self.assertNotIn("metadata", self.events[-1][2])
        values = {"trace": False, "extra": [0, None, ""]}
        self.client.call("demo", {}, metadata=values)
        self.assertEqual(self.events[-1][2]["metadata"], values)
        self.assertEqual(self.headers[-1]["BDP-Meta-trace"], "false")
        self.assertNotIn("BDP-Meta-extra", self.headers[-1])
        before = len(self.events)
        with self.assertRaises(ValueError):
            self.client.call("demo", {}, metadata={"trace": 0})
        self.assertEqual(len(self.events), before)

    def test_duplicate_reply_header(self):
        self.caps["replyMetadata"] = [
            {"name": "trace", "type": {"kind": "scalar", "of": "string"}}
        ]
        self.responses["/store/note"] = (
            200,
            {},
            ("Content-Type", "application/json"),
            ("BDP-Meta-trace", '"a"'),
            ("bdp-meta-Trace", '"a"'),
        )
        with self.assertRaises(ProtocolError):
            self.client.show("note", metadata={})

    def test_empty_readonly_indexes(self):
        self.caps["basis"] = {"types": {}, "operations": {}, "list": {}, "show": {}}
        self.assertEqual(self.client.catalog(), [])
        self.assertEqual(self.client.types(), [])
        for name in ("types", "operations"):
            self.responses["/store/-/" + name] = (
                200,
                b"",
                ("Content-Type", "application/jsonl"),
            )
            self.assertEqual(getattr(self.client, name)(mode="jsonl"), [])
            self.assertEqual(self.headers[-1]["Accept"], "application/jsonl")
        self.assertTrue(all(e[0] == "GET" for e in self.events))

    def test_only_accept_selects_output(self):
        path = "/store/demo/-/call"
        self.responses[path] = (200, b"- 17\n", ("Content-Type", "text/markdown"))
        self.assertEqual(self.client.call("demo", {}, mode="markdown"), "- 17\n")
        self.assertEqual(self.events[-1], ("POST", path, {"arguments": {}}))
        self.assertEqual(self.headers[-1]["Accept"], "text/markdown")
        self.assertEqual(self.headers[-1]["Content-Type"], "application/json")
        self.assertNotIn("BDP-Meta-outputMode", self.headers[-1])
        before = len(self.events)
        for name in ("outputMode", "OUTPUTMODE", "outputmode"):
            with self.assertRaises(ValueError):
                self.client.call("demo", {}, metadata={name: "json"})
        with self.assertRaises(ValueError):
            self.client.types(metadata={"outputMode": "json"})
        self.assertEqual(len(self.events), before)

    def test_cancellation_before_opening(self):
        path = "/store/demo/-/call"
        reply = {
            "cause": "a",
            "callId": "c",
            "outcome": {"kind": "canceled"},
            "metadata": {"note": "stopped"},
        }
        self.responses[path] = (200, reply)
        for mode in ("json", "markdown", "jsonl", "sse"):
            with self.assertRaises(Settlement) as exc:
                self.client.call("demo", {}, mode=mode)
            self.assertEqual(exc.exception.status, 200)
            self.assertEqual(self.client.last_metadata, reply["metadata"])
            self.assertIsNone(self.client.last_transfer)
        self.responses[path] = (409, reply)
        with self.assertRaises(ProtocolError):
            self.client.call("demo", {})

    def test_sse_opening_and_settlement(self):
        path = "/store/demo/-/call"
        media = ("Content-Type", "text/event-stream")
        opening = {
            "callId": "c",
            "cause": "a",
            "outcome": {"kind": "success", "value": None},
        }
        for changed in ({}, {"callId": "other"}, {"cause": "other"}):
            end = dict(opening, **changed)
            body = f"event: start\ndata: {json.dumps(opening)}\n\ndata: 23\n\nevent: reply\ndata: {json.dumps(end)}\n\n"
            self.responses[path] = (200, body.encode(), media)
            if changed:
                with self.assertRaises(ProtocolError):
                    self.client.call("demo", {}, mode="sse")
            else:
                self.assertEqual(self.client.call("demo", {}, mode="sse"), [23])

    def test_terminal_metadata(self):
        self.caps["replyMetadata"] = [
            {
                "name": "trace",
                "required": True,
                "type": {"kind": "scalar", "of": "string"},
            }
        ]
        path = "/store/demo/-/call"
        media = ("Content-Type", "application/jsonl")
        for kind in ("success", "failure", "fault", "canceled"):
            outcome = {"kind": kind}
            if kind == "success":
                outcome["value"] = None
            opening = b'{"callId":"c","cause":"a","outcome":{"kind":"success","value":null}}\nfalse\n'
            reply = {
                "callId": "c",
                "cause": "a",
                "outcome": outcome,
                "metadata": {"trace": "done"},
            }
            self.responses[path] = (200, opening + json.dumps(reply).encode(), media)
            if kind == "success":
                self.assertEqual(
                    self.client.call("demo", {}, mode="jsonl"),
                    [False],
                )
            else:
                with self.assertRaises(Settlement):
                    self.client.call("demo", {}, mode="jsonl")
            self.assertEqual(self.client.last_metadata, {"trace": "done"})
            self.assertEqual(self.client.last_reply, reply)
            del reply["metadata"]
            self.responses[path] = (200, opening + json.dumps(reply).encode(), media)
            with self.assertRaises(ProtocolError):
                self.client.call("demo", {}, mode="jsonl")

    def test_incomplete_streams(self):
        for mode, media, raw in [
            ("sse", "text/event-stream", b"data: 1\n\n"),
            (
                "jsonl",
                "application/jsonl",
                b'{"outcome":{"kind":"success","value":null}}\n',
            ),
            (
                "jsonl",
                "application/jsonl",
                b'{"outcome":{"kind":"success","value":[]}}',
            ),
        ]:
            self.responses["/store/demo/-/call"] = (200, raw, ("Content-Type", media))
            with self.assertRaises(ProtocolError):
                self.client.call("demo", {}, mode=mode)
        self.assertEqual(sum(e[0] == "POST" for e in self.events), 3)


if __name__ == "__main__":
    unittest.main()
