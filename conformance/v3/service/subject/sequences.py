"""Core sequence profile. See core023 for source pins.

Loopback, one anonymous principal. PUT seeds the existing V3 store and log.
Cursors address immutable materialized reads for this process's lifetime.
"""
import copy
import json
import re
import secrets
import threading
import sys
from urllib.parse import urlsplit, parse_qsl

from . import app, core023, operations, provenancing, reads

MEDIA = {"json": "application/json", "jsonl": "application/jsonl",
         "sse": "text/event-stream"}
NO_STORE = (("Cache-Control", "no-store"),)
VARY = (("Vary", "Accept"),)
# Deliberately small visible history to exercise cursor-expired on loopback.
RETAIN = 4
MODES = {"sequence", "empty", "late", "fault", "cancel", "early", "live", "bind"}


def negotiate(accept, offers):
    ranges = []
    for entry in (accept if accept is not None else "*/*").lower().split(","):
        name, *params = map(str.strip, entry.split(";"))
        q = next((p[2:] for p in params if p.startswith("q=")), "1")
        if re.fullmatch(r"0(?:\.\d{0,3})?|1(?:\.0{0,3})?", q):
            ranges.append((name, float(q)))

    def weight(fmt):
        mime = MEDIA[fmt]
        for pattern in (mime, mime.split("/")[0] + "/*", "*/*"):
            matches = [q for name, q in ranges if name == pattern]
            if matches:
                return max(matches)
        return 0

    winner = max(offers, key=weight)
    return winner if weight(winner) else None


def operation(mode):
    record = {"kind": "record", "open": True, "properties": []}
    return {"memberName": "demo/" + mode, "safe": True,
            "signature": {"parameters": core023.parameters() if mode == "bind" else [],
                          "success": {"kind": "array", "element": record},
                          "failure": record},
            "produces": ["jsonl", "sse"] if mode == "live" else ["json", "jsonl", "sse"]}


def decimal(raw, minimum=0):
    if not re.fullmatch(r"[0-9]+", raw) or int(raw) < minimum:
        raise ValueError("invalid position or limit")
    return int(raw)


class SequenceHandler(app.Handler):
    def _problem(self, status, code, detail=None):
        self.refuse(status, code)

    def refuse(self, status, code):
        self.close_connection = True
        self._send(status, {"type": "tag:bdp.dev,2026:problem/"+code, "title": code, "status": status,
                            "code": code, "retry": "never"}, "application/problem+json",
                   VARY + NO_STORE)

    def do_POST(self):
        match = re.fullmatch(r"/demo/(\w+)/-/call", urlsplit(self.path).path)
        if not match or match[1] not in MODES:
            return self.refuse(404, "resource-not-found")
        mode = match[1]
        if self.headers.get_content_type() != MEDIA["json"]:
            return self.refuse(415, "unsupported-media-type")
        fmt = negotiate(self.headers.get("Accept"), operation(mode)["produces"])
        if not fmt:
            return self.refuse(406, "not-acceptable")
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))),
                             object_pairs_hook=core023.unique)
            if (not isinstance(req, dict) or
                    not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", req.get("idempotencyKey", ""))):
                raise ValueError()
            args = core023.arguments(req.get("arguments"), self.server.named)
        except (ValueError, TypeError):
            return self.refuse(400, "malformed-request")

        try:
            provenancing.validate(req.get("provenance"))
        except provenancing.BadProvenance:
            return self.refuse(400, "invalid-parameter")
        if not (core023.accepts(args) if mode == "bind" else not args):
            return self.refuse(400, "invalid-parameter")
        cause = req.get("causedBy") or secrets.token_hex(8)
        if mode == "early":
            return self._send(409, operations.reply(operations.refuses([]), cause),
                              extra_headers=VARY)
        # An open record can itself be a Reply. It must survive as ordinary data.
        items = [] if mode == "empty" else [
            {"index": 1}, operations.reply({"kind": "success", "value": None}, "nested")]
        if mode == "bind":
            items = [args]
        outcome = {"kind": "success", "value": items if fmt == "json" else None}
        if mode == "late":
            outcome = operations.refuses([])
        elif mode == "fault":
            outcome = operations.faults([])
        elif mode == "cancel":
            outcome = {"kind": "canceled", "reason": "stopped"}
        reply = operations.reply(outcome, cause)
        if fmt == "json":
            return self._send(operations.status_for(outcome, False), reply, extra_headers=VARY)
        if fmt == "jsonl":
            text = "".join(json.dumps(x) + "\n" for x in items) + json.dumps(reply)
        else:
            text = "".join("data: " + json.dumps(x) + "\n\n" for x in items)
            text += "event: reply\ndata: " + json.dumps(reply) + "\n\n"
        self._send_raw(200, text, MEDIA[fmt], VARY)

    def _condition_kinds(self):
        return core023.capabilities()["core"]["enumerate"]["conditions"]

    def _precondition(self, ident):
        try:
            conditions, _ = self._where("precondition")
        except reads.BadRequest as exc:
            return (400, exc.code, exc.detail)
        if conditions is not None:
            row = self.server.store.head(ident)
            if row is None or not core023.matches(row, conditions):
                return (412, "precondition-failed", "guard failed")

    def do_PUT(self):
        if "revive" in dict(parse_qsl(urlsplit(self.path).query, keep_blank_values=True)):
            return self.refuse(400, "invalid-parameter")
        with self.server.committed:
            super().do_PUT()
            self.server.committed.notify_all()

    def do_PATCH(self):
        self.refuse(405, "capability-not-supported")

    do_DELETE = do_PATCH

    def log_rows(self):
        return self.server.feed.events("sys/changes")

    def changes(self, params, limit):
        fmt = negotiate(self.headers.get("Accept"), ["jsonl", "sse"])
        if not fmt:
            return self.refuse(406, "not-acceptable")
        position = params.get("after")
        if fmt == "sse" and "Last-Event-ID" in self.headers:
            position = self.headers["Last-Event-ID"]
        after = decimal(position) if position is not None else None
        with self.server.committed:
            events = self.log_rows()
            floor = events[-RETAIN-1]["ordinal"] if len(events) > RETAIN else 0
            if after is not None and after < floor:
                return self.refuse(410, "cursor-expired")
            if after is None:
                after = floor
        if fmt == "jsonl":
            rows = [r for r in events if r["ordinal"] > after][:limit]
            return self._send_raw(200, "".join(json.dumps(r) + "\n" for r in rows),
                                  MEDIA[fmt], VARY + NO_STORE)

        self.send_response(200)
        self.send_header("Connection", "close")
        for key, value in VARY + NO_STORE:
            self.send_header(key, value)
        self.send_header("Content-Type", MEDIA[fmt])
        self.end_headers()
        sent = 0
        try:
            while limit is None or sent < limit:
                with self.server.committed:
                    rows = [r for r in self.log_rows() if r["ordinal"] > after]
                    if not rows:
                        self.server.committed.wait(timeout=10)
                if not rows:
                    self.wfile.write(b": keep-alive\n\n")
                for row in rows:
                    after = row["ordinal"]
                    self.wfile.write(("id: %d\ndata: %s\n\n" % (after, json.dumps(row))).encode())
                    sent += 1
                    if sent == limit:
                        return
        except (ConnectionError, TimeoutError):
            return

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            return self._send(200, {"version": "0.2.3", "revision": self.server.revision, "base": self._base(),
                                    "links": {"serviceMeta": self._base()+"/sys/capabilities",
                                              "changes": self._base()+"/-/changes"}})
        target = url.path.removesuffix("/-/revisions")
        match = re.fullmatch(r"/demo/(\w+)", target)
        special = None
        if match and match[1] in MODES:
            special = core023.intrinsic(target[1:], "operation", operation(match[1]), self.server.revision)
        elif target == "/sys/capabilities":
            special = core023.intrinsic(target[1:], "capabilities", core023.capabilities(), self.server.revision)
        try:
            params = dict(parse_qsl(url.query, keep_blank_values=True))
            if special or "/-/" not in url.path:
                if params.keys() - {"revision"} or (special and (params or target != url.path)):
                    return self.refuse(400, "invalid-parameter")
                row = special
                if not row:
                    store = self.server.store
                    row = (store.at_revision(target[1:], params["revision"])
                           if params else store.head(target[1:]))
                if not row:
                    return self.refuse(404, "resource-not-found")
                tag = '"'+row["id"]["rev"]+'"'
                if self.headers.get("If-None-Match") == tag:
                    return self._send(304, extra_headers=(("ETag", tag),))
                return self._send(200, row, extra_headers=(("ETag", tag),))
            limit = decimal(params.pop("limit"), 1) if "limit" in params else None
            if url.path == "/-/changes":
                return self.changes(params, limit)
            with self.server.committed:
                return self.page(url.path, params, limit)
        except (ValueError, reads.BadRequest):
            return self.refuse(400, "invalid-parameter")

    def page(self, path, params, limit):
        export = path == "/-/export"
        allowed = {"after", "where", "include", "omit", "expand", "select"}
        allowed.add("revisions" if export else "sort")
        if params.keys() - allowed or params.get("revisions", "false") not in ("true", "false"):
            return self.refuse(400, "invalid-parameter")
        backup_history = params.get("revisions") == "true"
        if backup_history and params.keys() - {"after", "revisions"}:
            return self.refuse(400, "invalid-parameter")
        history = re.fullmatch(r"/(.+)/-/revisions", path)
        if not history and not export and path != "/-/enumerate":
            return self.refuse(404, "resource-not-found")
        after = params.pop("after", None)
        if history and {"sort", "where"} & params.keys():
            return self.refuse(400, "invalid-parameter")
        include, omit = core023.selector(params)
        where, raw = self._where()
        keys, order = self._sort() if "sort" in params else (None, None)
        selection = (include, omit, json.loads(raw) if raw else None,
                     json.loads(order) if order else None, backup_history)
        if after is not None:
            saved = self.server.cuts.get(after)
            if not saved:
                return self.refuse(410, "cursor-expired")
            route, original, rows, offset = saved
            if route != path or (params and not core023.equal(original, selection)):
                return self.refuse(400, "invalid-parameter")
            selection = original
        else:
            store = self.server.store
            if history:
                if not store.known(history[1]):
                    return self.refuse(404, "resource-not-found")
                rows = store.revisions(history[1])
            else:
                rows = [r for k in sorted(store.live_ids())
                        for r in (store.revisions(k) if backup_history else [store.head(k)])]
            if export:
                rows = [r for r in rows if r.get("storageClass", "durable") == "durable"]
            if where is not None:
                rows = [r for r in rows if core023.matches(r, where)]
            if keys:
                rows = core023.ordered(list(rows), keys)
            rows = copy.deepcopy([core023.project(r, include, omit) for r in rows])
            offset = 0
        size = (limit or len(rows)) if export else min(limit or reads.MAX_LIMIT, reads.MAX_LIMIT)
        chunk = rows[offset:offset + size]
        cursor = None
        if offset + size < len(rows):
            cursor = secrets.token_urlsafe(24)
            self.server.cuts[cursor] = (path, selection, rows, offset + size)
        if not export:
            page = {"items": chunk}
            if cursor:
                page["cursor"] = cursor
            return self._send(200, page, extra_headers=NO_STORE)

        if not offset:
            events = self.log_rows()
            begin = {"kind": "export-begin", "scope": self._base(),
                     "cursor": secrets.token_urlsafe(24),
                     "changeOrdinal": events[-1]["ordinal"] if events else 0}
            if where is not None:
                begin["filtered"] = True
            if include is not None or omit is not None:
                begin["projected"] = True
            chunk.insert(0, begin)
        if not cursor:
            chunk.append({"kind": "export-end", "count": len(rows)})
        headers = (("BDP-Cursor", cursor),) if cursor else ()
        self._send_raw(200, "".join(json.dumps(r) + "\n" for r in chunk), MEDIA["jsonl"],
                       NO_STORE + headers)


if __name__ == "__main__":
    with app.serve() as server:
        server.RequestHandlerClass = SequenceHandler
        server.named = "--named" in sys.argv[1:]
        server.revision = ("334454a4fbece71f7b3c6ec14532acecd91de4b7" if server.named
                           else "5b19f782483408860fd06a8897e5da698cdf0f4d")
        server.committed = threading.Condition()
        server.cuts = {}
        print("LISTENING", server.server_address[1], flush=True)
        server.serve_forever()
