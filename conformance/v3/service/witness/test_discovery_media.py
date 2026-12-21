"""Exercise anonymous negotiation on a deterministic caller-visible installation."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from .discovery_media import (
    CAPS, JSON, LINES, MARKDOWN, Failure, Incomplete, check, markdown, member_titles, path_for,
)


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        request = self.path, self.headers.get("Accept")
        self.server.requests.append((request, self.headers.get("Authorization")))
        status, media, body, extra = self.server.routes.get(request, (404, JSON, b"", []))
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)


def encode(x):
    return json.dumps(x).encode()


class Media(unittest.TestCase):
    def setUp(self):
        self.peer = HTTPServer(("127.0.0.1", 0), Peer)
        self.origin = "http://127.0.0.1:%s" % self.peer.server_port
        worker = threading.Thread(target=self.peer.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(self.peer.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.peer.shutdown)
        self.seed()

    def seed(self, mount="/stores/a%20b/", types=True, operations=True):
        self.peer.requests = []
        self.routes = self.peer.routes = {}
        self.root = self.origin + mount
        self.mount = mount
        self.expected = {
            "types": ["types/café", "another/card"] if types else [],
            "operations": ["run/this?"] if operations else [],
        }
        vary = [("Vary", "Origin, ACCEPT")]
        links = [("Link", f'<{mount}>; rel="other service"'),
                 ("Link", f'<{self.root}>; rel=service')]

        def add(path, accept, media, data, *, point=False):
            status = 200 if media else 406
            self.routes[mount + path, accept] = (
                status, media or JSON, data, vary + (links if point else [])
            )

        doc = {"version": "0.2.3", "links": {"serviceMeta": self.root + CAPS}}
        overview = b"# BDP 0.2.3\n\n[C](sys/capabilities) [T](-/types) [O](-/operations)"
        caps = {"id": {"id": CAPS}, "body": {"basis": {}}}
        for path, value, text in [("", doc, overview), (CAPS, caps, b"# Features")]:
            for accept in (JSON, "*/*"):
                add(path, accept, JSON, encode(value), point=bool(path))
            for accept in (None, MARKDOWN):
                add(path, accept, MARKDOWN, text, point=bool(path))
            add(path, LINES, None, b"")
        for kind, ids in self.expected.items():
            rows = []
            text = "# Installed\n\n"
            for identifier in ids:
                path = path_for(identifier)
                row = {"id": {"id": identifier}, "body": {"memberName": "same"}}
                rows.append(row)
                add(path, JSON, JSON, encode(row), point=True)
                text += f"- [same]({mount}{path}) — Installed member\n"
            if not rows:
                text += "None visible."
            path = "-/" + kind
            for accept in (None, MARKDOWN):
                add(path, accept, MARKDOWN, text.encode())
            add(path, JSON, JSON, encode(rows))
            add(path, "*/*", JSON, encode(rows[::-1]))
            add(path, LINES, LINES, b"".join(encode(r) + b"\n" for r in reversed(rows)))
        for accept in (None, JSON, "*/*"):
            add("-/list?limit=1", accept, JSON, encode([caps]))
        add("-/list?limit=1", LINES, LINES, encode(caps) + b"\n")
        add("-/list?limit=1", MARKDOWN, None, b"")
        self.sample = "cards/1"
        self.pin = "r +&"
        selection = "select=%7B%22include%22%3A%20%5B%22%2Fbody%2Ftitle%22%5D%7D"
        for pinned in (False, True):
            ref = {"id": self.sample}
            if pinned:
                ref["rev"] = self.pin
            for selected in (False, True):
                parts = (["revision=r%20%2B%26"] if pinned else []) + (
                    [selection] if selected else [])
                path = self.sample + ("?" + "&".join(parts) if parts else "")
                add(path, JSON, JSON, encode({"id": ref}), point=True)
        add(self.sample, MARKDOWN, MARKDOWN, b"# Card", point=True)

    def run_check(self):
        check(self.root, self.expected, sample=self.sample, revision=self.pin)

    def test_mounts_and_empty_inventories(self):
        for mount in ("/", "/stores/a%20b/"):
            for types in (True, False):
                for operations in (True, False):
                    with self.subTest(mount=mount, types=types, operations=operations):
                        self.seed(mount, types, operations)
                        self.run_check()
                        self.assertEqual(len(self.peer.requests), len(self.routes))
                        self.assertTrue(all(auth is None for _, auth in self.peer.requests))
                        self.assertCountEqual([k for k, _ in self.peer.requests], self.routes.keys())

    def test_negotiation_needs_vary_and_successful_points_need_links(self):
        for key, route in list(self.routes.items()):
            status, media, body, headers = route
            for field in {h[0] for h in headers}:
                with self.subTest(key=key, field=field):
                    changed = [h for h in headers if h[0] != field]
                    self.routes[key] = status, media, body, changed
                    with self.assertRaisesRegex(Failure, "service target|Vary"):
                        self.run_check()
                    self.routes[key] = route

    def test_malformed_results(self):
        for path, accept, data in [
            ("", None, b"# BDP 0.2.3"),
            ("-/types", MARKDOWN, b"# Installed\n\n[one](/types/caf%C3%A9)"),
            ("-/operations", None, b"# Installed\n\n[run](../run/this%3F/-/call)"),
            ("-/operations", MARKDOWN, b"# Installed\n\n`[run](../run/this%3F)`"),
            ("-/types", JSON, b"[]"),
            ("-/types", "*/*", b"[]"),
            ("-/operations", LINES, b""),
            ("-/list?limit=1", LINES, b"{}\n"),
        ]:
            with self.subTest(path=path, accept=accept):
                self.seed()
                key = self.mount + path, accept
                s, m, _, h = self.routes[key]
                self.routes[key] = s, m, data, h
                with self.assertRaises(Failure):
                    self.run_check()

    def test_conflict_and_duplicate_ids(self):
        key = self.mount + CAPS, JSON
        self.routes[key][3].append(("Link", "</>; rel=service"))
        with self.assertRaisesRegex(Failure, "service target"):
            self.run_check()
        self.seed()
        key = self.mount + "-/types", LINES
        s, m, b, h = self.routes[key]
        self.routes[key] = s, m, b + b, h
        with self.assertRaisesRegex(Failure, "duplicate"):
            self.run_check()

    def test_same_document_wrong_media_and_refused_format(self):
        for path, accept in [("", None), ("-/types", MARKDOWN), (CAPS, "*/*"),
                             ("-/operations", LINES), ("-/list?limit=1", None)]:
            with self.subTest(path=path, accept=accept):
                self.seed()
                key = self.mount + path, accept
                s, _, b, h = self.routes[key]
                self.routes[key] = s, "text/plain", b, h
                with self.assertRaisesRegex(Failure, "expected"):
                    self.run_check()
        self.seed()
        self.routes[self.mount, LINES] = self.routes[self.mount, JSON]
        with self.assertRaisesRegex(Failure, "406"):
            self.run_check()

    def test_empty_inventories_require_messages_and_complete_ids(self):
        self.seed(operations=False, types=False)
        self.expected["types"].append("absent")
        with self.assertRaises(Failure):
            self.run_check()
        self.seed(operations=False, types=False)
        self.routes[self.mount + "-/types", None] = (
            200, MARKDOWN, b"# Types\n", [("Vary", "Accept")])
        with self.assertRaisesRegex(Failure, "empty inventory"):
            self.run_check()

    def test_encoding_and_index_parity(self):
        key = self.mount + "-/operations", LINES
        s, m, b, h = self.routes[key]
        for data in (b[:-1], b.replace(b"same", b"different")):
            self.routes[key] = s, m, data, h
            with self.assertRaises(Failure):
                self.run_check()
        self.seed()
        key = self.mount + "-/operations", MARKDOWN
        s, m, b, h = self.routes[key]
        for target in (b"this%3F/-/call", b"this%253F", b"same"):
            self.routes[key] = s, m, b.replace(b"this%3F", target), h
            with self.assertRaisesRegex(Failure, "index links"):
                self.run_check()

    def test_rendered_member_content_both_mounts_and_offers(self):
        for mount in ("/", "/stores/a%20b/"):
            for accept in (None, MARKDOWN):
                self.seed(mount)
                key = mount + "-/types", accept
                status, media, text, headers = self.routes[key]
                for altered, error in (
                    (text.replace(b"[same]", b"[Same]", 1), "wrong title"),
                    (text.replace(" — Installed member".encode(), b"", 1), "missing description"),
                ):
                    with self.subTest(mount=mount, accept=accept, error=error):
                        self.routes[key] = status, media, altered, headers
                        with self.assertRaisesRegex(Failure, error):
                            self.run_check()
                        self.assertTrue(all(auth is None for _, auth in self.peer.requests))

    def test_rendered_title_by_target_with_fallback(self):
        rows = {
            "one": {"body": {"memberName": "A[B]"}},
            "two": {"body": {"memberName": "C & D"}},
            "third/id": {"body": {"memberName": "  "}},
            "four": {"body": {}},
        }
        titles = member_titles(self.root, rows)
        text = (
            "# Types\n\n"
            "A paraphrase [C &amp; D](../two)\n\n"
            r"[A\[B\]](../one) **Installed type**" "\n\n"
            "1. [third/id](../third/id) — Installed type\n"
            "2. [four](../four)\n\n   Another description.\n"
        )
        def verify(doc):
            markdown(self.root, "-/types", doc, list(titles), titles)

        verify(text)
        swapped = text.replace("../one", "../tmp").replace("../two", "../one")
        with self.assertRaisesRegex(Failure, "wrong title"):
            verify(swapped.replace("../tmp", "../two"))
        with self.assertRaisesRegex(Failure, "wrong title"):
            verify(text.replace("[third/id]", "[id]"))

    def test_unclear_description_association_is_incomplete(self):
        titles = {self.root + key: key for key in ("a", "b")}
        text = "# Operations\n\n[a](../a) [b](../b)"
        with self.assertRaisesRegex(Incomplete, "associate"):
            markdown(self.root, "-/operations", text + " Some prose", list(titles), titles)
        with self.assertRaisesRegex(Failure, "missing description"):
            markdown(self.root, "-/operations", text, list(titles), titles)

    def test_unauthorized_is_incomplete(self):
        self.routes[self.mount + CAPS, JSON] = 401, JSON, b"", []
        with self.assertRaises(Incomplete):
            self.run_check()

    def test_pinned_refusal_is_not_a_link_failure(self):
        key = next(k for k in self.routes if parse_qs(urlsplit(k[0]).query).get("revision"))
        self.routes[key] = 400, JSON, b"{}", []
        with self.assertRaisesRegex(Incomplete, "no successful pin"):
            self.run_check()

    def test_no_redirect_or_peer_url_requests(self):
        key = self.mount, JSON
        self.routes[key] = 302, JSON, b"", [("Location", "/elsewhere")]
        with self.assertRaisesRegex(Failure, "302"):
            self.run_check()
        self.assertEqual(len(self.peer.requests), 1)
        self.seed()
        self.routes[key][3].append(("Link", "</elsewhere>; rel=service"))
        foreign = encode({"version": "0.2.3", "links": {"serviceMeta": self.origin + "/elsewhere"}})
        for accept in (JSON, "*/*"):
            self.routes[self.mount, accept] = 200, JSON, foreign, [("Vary", "Accept")]
        with self.assertRaisesRegex(Failure, "serviceMeta"):
            self.run_check()
        self.assertTrue(all(path == self.mount for (path, _), _ in self.peer.requests))
