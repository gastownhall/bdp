"""Disposable Call peer. One process per mount, with an optional shared journal."""

import json
import sqlite3
import sys
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import uuid4

from corpus import CALL, FIXTURE, MEDIA, dumps

AT = "2026-12-19T00:00:00Z"
PROBLEM = "application/problem+json"
EPOCH = "fixture-1"


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS keys (
            caller, key, signature, accepted, invocation UNIQUE, reply, committed DEFAULT 0,
            PRIMARY KEY (caller,key)
        );
        CREATE TABLE IF NOT EXISTS dispatch (invocation, arguments, effective);
        CREATE TABLE IF NOT EXISTS revisions (rev INTEGER PRIMARY KEY, value, invocation);
        CREATE TABLE IF NOT EXISTS events (event);
        INSERT OR IGNORE INTO revisions VALUES (1,0,NULL);
    """)


def event(db, identity, kind, **fields):
    ordinal = db.execute("SELECT count(*)+1 FROM events").fetchone()[0]
    doc = dict(identity, kind=kind, epoch=EPOCH, ordinal=ordinal, at=AT, **fields)
    db.execute("INSERT INTO events VALUES (?)", (dumps(doc),))


def problem(status, code, pending=False):
    return {
        "status": status,
        "type": "tag:bdp.dev,2026:problem/" + code,
        "title": code,
        "code": code,
        "retry": (
            "after-delay" if code == "temporarily-unavailable" or pending
            else "after-state-change" if code == "forbidden" else "never"
        ),
    }


def frame(media, start, item):
    if media == MEDIA["jsonl"]:
        return dumps(item) + ("\n" if start != "reply" else "")
    prefix = f"event: {start}\n" if start else ""
    return prefix + "data: " + dumps(item) + "\n\n"


def wire(reply, media):
    if media == MEDIA["json"]:
        return dumps(reply)
    items = reply["outcome"]["value"]
    outcome = {"kind": "success", "value": None}
    start = {"cause": reply["cause"], "callId": reply["callId"], "outcome": outcome}
    return (
        frame(media, "start", start)
        + "".join(frame(media, "", i) for i in items)
        + frame(media, "reply", dict(reply, outcome=outcome))
    )


class Peer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, data, media=MEDIA["json"]):
        raw = (data if isinstance(data, str) else dumps(data)).encode()
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Vary", "Accept")
        if self.path == "/-/changes" and status == 200:
            self.send_header("BDP-Change-Epoch", EPOCH)
        self.end_headers()
        self.wfile.write(raw)

    def refuse(self, status, code, *, pending=False):
        self.send(status, problem(status, code, pending), PROBLEM)

    def do_GET(self):
        if self.path == "/-/capabilities":
            changes = {"sse": False}
            if self.server.tracing is not None:
                changes["tracing"] = self.server.tracing
            body = {
                "scope": {
                    "storageClasses": ["durable"],
                    "revisionModel": "versioned",
                    "idModel": "permanent",
                    "provenance": True,
                },
                "intrinsics": {
                    "show": {},
                    "list": {},
                    "types": {},
                    "operations": {},
                    "call": {},
                    "changes": changes,
                },
            }
            return self.send(200, body)
        if self.path == "/-/changes":
            rows = self.server.db.execute("SELECT event FROM events ORDER BY rowid")
            return self.send(
                200, "".join(row[0] + "\n" for row in rows), MEDIA["jsonl"]
            )
        return self.send_error(404)

    def do_POST(self):
        root = self.server.directory
        config = json.loads((root / "settings").read_text())
        db = self.server.db
        caller = "writer"  # A single fixed test principal, with independently controlled rights.
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        key = body.get("idempotencyKey")
        if "idempotencyKey" in body and not isinstance(key, str):
            return self.refuse(400, "malformed-request")
        body.setdefault("metadata", {})
        signature = json.dumps([self.path, body], sort_keys=True)
        media = self.headers["Accept"]
        mode = next(name for name, value in MEDIA.items() if value == media)
        safe = self.path == "/peek/-/call"
        trace = bool(self.server.tracing and not safe)
        with db:
            db.execute("BEGIN IMMEDIATE")
            # Virtual seconds are supplied by the isolated harness. Keep pending
            # reservations beyond expiry. This peer may forget settled keys later.
            db.execute(
                "DELETE FROM keys WHERE accepted+168*3600<? AND committed=1",
                (config["clock"],),
            )
            bound = db.execute(
                "SELECT signature,reply,committed FROM keys WHERE caller=? AND key=?",
                (caller, key),
            ).fetchone()
            if config.get("deny"):
                return self.refuse(403, "forbidden")
            if bound:
                prior, saved, committed = bound
                if signature != prior:
                    return self.refuse(400, "invalid-parameter")
                if saved is None:
                    return self.refuse(
                        503,
                        "committed-result-unavailable"
                        if committed
                        else "outcome-unknown",
                        pending=not committed and config.get("pending", False),
                    )
                result = json.loads(saved)
                status = result["outcome"].get("problem", {}).get("status", 200)
                return self.send(status, wire(result, media), media)
            if key is not None and config.get("unsupported"):
                return self.refuse(501, "capability-not-supported")
            if config.get("unavailable"):
                return self.refuse(503, "temporarily-unavailable")
            # A replacement owner only accepts its own new signature.
            if self.server.upgraded or not safe and self.path != "/" + CALL:
                return self.refuse(400, "invalid-parameter")
            args = {"limit": 2, **body["arguments"]}
            if type(args["limit"]) is not int:
                return self.refuse(400, "invalid-parameter")
            effective = {
                p["name"]: p["default"]
                for p in FIXTURE["requestMetadata"]
                if "default" in p
            }
            effective.update(body["metadata"])
            token = uuid4().hex
            identity = {"callId": token, "cause": token}
            if key is not None:
                db.execute(
                    "INSERT INTO keys(caller,key,signature,accepted,invocation) VALUES (?,?,?,?,?)",
                    (caller, key, signature, config["clock"], token),
                )
            db.execute(
                "INSERT INTO dispatch VALUES (?,?,?)",
                (token, dumps(args), dumps(effective)),
            )
            if trace:
                event(
                    db, identity, "call-enter", outputFormat=mode,
                    operation={"id": "actions/42"},
                )

        # Hold the handler after the durable reservation, before any resource effect.
        if config.get("hold"):
            until = time.monotonic() + 10
            while not (root / "continue").exists() and time.monotonic() < until:
                time.sleep(0.01)
            if not (root / "continue").exists():
                # Already dispatched. A fixture timeout cannot become a refusal.
                self.close_connection = True
                return

        reply = dict(
            identity,
            metadata={"traceId": "t1", "extra": {"sequence": [1, 2]}},
            outcome={"kind": "success", "value": [17, 23]},
        )
        streamed = media != MEDIA["json"]
        if config.get("drop"):
            # Send the opening and first value, then wait for the caller's actual EOF.
            # The HTTP body is incomplete because the stream still lacks its tail.
            raw = wire(reply, media).encode()
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw.split(b"23\n", 1)[0])
            self.connection.settimeout(5)
            if self.connection.recv(1):
                raise ValueError("expected peer disconnect")

        with db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT value FROM revisions ORDER BY rev DESC LIMIT 1"
            ).fetchone()[0]
            if not safe and args["limit"] != old:
                rev = db.execute(
                    "INSERT INTO revisions(value,invocation) VALUES (?,?)",
                    (args["limit"], token),
                ).lastrowid
                db.execute("UPDATE keys SET committed=1 WHERE invocation=?", (token,))
                reply["transaction"] = f"tx-{rev}"
                ref = {"id": "item", "rev": str(rev)}
                resource = {"id": ref, "type": "Item", "body": {"value": args["limit"]}}
                event(
                    db,
                    identity,
                    "updated",
                    subject=ref,
                    transaction=reply["transaction"],
                    lastInTransaction=True,
                    content={"kind": "full", "representation": resource},
                )
            status = 200
            if config.get("fault"):
                status = 502
                reply["outcome"] = {
                    "kind": "fault",
                    "problem": problem(status, "upstream-failure"),
                }
            if trace:
                outcome = (
                    dict(reply["outcome"], value=None) if streamed else reply["outcome"]
                )
                event(
                    db, identity, "call-leave", outputFormat=mode,
                    outcome=outcome, streamed=streamed,
                )
            db.execute(
                "UPDATE keys SET reply=? WHERE invocation=?", (dumps(reply), token)
            )
        if not config.get("drop"):
            self.send(status, wire(reply, media), media)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    with (
        closing(sqlite3.connect(directory / "ledger.db")) as connection,
        HTTPServer(("127.0.0.1", 0), Peer) as server,
    ):
        setup(connection)
        server.directory = directory
        server.tracing = json.loads(sys.argv[2])
        server.upgraded = sys.argv[3] == "new"
        server.db = connection
        print(server.server_port, flush=True)
        server.serve_forever()
