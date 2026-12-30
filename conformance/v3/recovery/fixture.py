"""Small local test peer for the six fixed history cases, not a general BDP service."""

import json
import sqlite3
import threading
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from run import check, encode, unique


def initialize(db):
    with closing(sqlite3.connect(db)) as conn:
        conn.execute("CREATE TABLE revisions (id, rev, doc, PRIMARY KEY(id,rev))")


def write(conn, doc):
    ref = doc["id"]
    conn.execute(
        "INSERT INTO revisions VALUES (?,?,?)", (ref["id"], ref["rev"], encode(doc))
    )


def seed(db, txn, *changes):
    """Each group is committed before it can be read by the HTTP peer."""
    with closing(sqlite3.connect(db)) as conn, conn:
        for name, rev, body in changes:
            prev = lookup(conn, name)
            at = f"2026-12-19T00:00:0{int(txn[1:])}Z"
            provenance = {
                "inception": "create",
                "committedAt": at,
                "principals": [
                    {"id": "urn:test:writer", "basis": "channel-authenticated"}
                ],
            }
            if prev:
                provenance["previousRevision"] = prev["id"]["rev"]
            write(
                conn,
                {
                    "id": {"id": name, "rev": rev},
                    "transaction": txn,
                    "provenance": provenance,
                    "createdAt": prev["createdAt"] if prev else at,
                    "type": "Holder" if name == "H" else "Item",
                    "body": body,
                    "retired": body is None,
                    "metadata": {"stamp": "stamp-" + rev},
                },
            )


def lookup(conn, name, rev=None):
    row = conn.execute(
        "SELECT doc FROM revisions WHERE id=? AND (? IS NULL OR rev=?) "
        "ORDER BY rowid DESC LIMIT 1",
        (name, rev, rev),
    ).fetchone()
    return json.loads(row[0]) if row else None


def inspect(db):
    with closing(sqlite3.connect(db)) as conn:
        return [
            json.loads(row[0])
            for row in conn.execute("SELECT doc FROM revisions ORDER BY rowid")
        ]


def export(scope, records):
    heads = {doc["id"]["id"]: doc["id"]["rev"] for doc in records}
    lines = [
        {"kind": "export-begin", "history": True, "scope": scope, "cursor": "snapshot"}
    ]
    for doc in records:
        lines.append(dict(doc, current=heads[doc["id"]["id"]] == doc["id"]["rev"]))
    lines.append({"kind": "export-end", "count": len(records)})
    return b"".join(encode(row).encode() + b"\n" for row in lines)


def restore(db, data, supported):
    header, *rows, end = [
        json.loads(line, object_pairs_hook=unique) for line in data.splitlines()
    ]
    check(header["kind"], "export-begin", "opening")
    check(header["history"], True, "history")
    for frame in (header, end):
        if not isinstance(frame.pop("metadata", {}), dict):
            return 400, {"status": 400, "code": "invalid-parameter",
                         "type": "urn:test:invalid-parameter", "retry": "never",
                         "title": "Expected a transfer metadata object"}
    check(end, {"kind": "export-end", "count": len(rows)}, "closing")
    if not supported:
        return 501, {
            "type": "urn:test:unsupported",
            "title": "History unavailable",
            "code": "capability-not-supported",
            "status": 501,
            "retry": "never",
        }
    # File order is chronological in this fixture. Validate heads at the source cut.
    heads = {doc["id"]["id"]: doc["id"]["rev"] for doc in rows}
    for doc in rows:
        check(doc.pop("current"), heads[doc["id"]["id"]] == doc["id"]["rev"], "head")
    with closing(sqlite3.connect(db)) as conn, conn:
        added = 0
        for index, doc in enumerate(rows, 1):
            ref = doc["id"]
            existing = lookup(conn, ref["id"], ref["rev"])
            if existing == doc:
                continue
            head = lookup(conn, ref["id"])
            prev = head["id"]["rev"] if head else None
            if existing or doc["provenance"].get("previousRevision") != prev:
                conn.rollback()
                return 200, {
                    "imported": 0,
                    "identities": 0,
                    "revisions": 0,
                    "skipped": len(rows),
                    "conflicts": [{"ordinal": index, "reason": "divergent pin"}],
                }
            write(conn, doc)
            added += 1
        pins = {(doc["id"]["id"], doc["id"]["rev"]) for doc in rows}
        return 200, {
            "imported": added, "skipped": 0, "conflicts": [],
            "identities": len({key for key, _ in pins}), "revisions": len(pins),
        }


@contextmanager
def mounted(stores, supported):
    """Serve only the fixture stores on a newly assigned loopback port."""

    class Peer(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data):
            if isinstance(data, bytes):
                media = "application/jsonl"
            else:
                media = (
                    "application/json" if status == 200 else "application/problem+json"
                )
                data = encode(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(data)))
            self.send_header(
                "Link", f'<{base}/{self.path.split("/")[1]}/>; rel="service"'
            )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlsplit(self.path)
            _, mount, key = url.path.split("/", 2)
            db = stores[mount]
            if key == "-/export" and url.query == "history=true":
                return self.reply(200, export(f"{base}/{mount}/", inspect(db)))
            rev = parse_qs(url.query).get("revision", [None])[0]
            with closing(sqlite3.connect(db)) as conn:
                doc = lookup(conn, key, rev)
            if doc is None:
                return self.send_error(404)
            if rev is None and doc["retired"]:
                return self.reply(
                    410,
                    {
                        "status": 410,
                        "title": "Retired",
                        "retry": "after-state-change",
                        "code": "resource-retired",
                        "type": "urn:test:retired",
                    },
                )
            self.reply(200, doc)

        def do_POST(self):
            if self.path not in ("/dst/-/import", "/dst/-/import?conflict=replace"):
                return self.send_error(404)
            data = self.rfile.read(int(self.headers["Content-Length"]))
            self.reply(*restore(stores["dst"], data, supported))

    with HTTPServer(("127.0.0.1", 0), Peer) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def request(port, path, data=None):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as client:
        headers = {
            "Accept": "application/jsonl" if "-/export" in path else "application/json"
        }
        if data is not None:
            headers["Content-Type"] = "application/jsonl"
        client.request("GET" if data is None else "POST", path, data, headers)
        response = client.getresponse()
        raw = response.read()
        if response.headers.get_content_type() == "application/jsonl":
            return response.status, raw
        return response.status, json.loads(raw, object_pairs_hook=unique)
