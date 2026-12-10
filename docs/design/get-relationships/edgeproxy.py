#!/usr/bin/env python3
"""A stand-in for a BDP service that returns a resource's relationships with it.

It sits in front of a real BDP service and passes every request through,
except that `get` also takes the two selector clauses in README.md beside
this file (`outbound`, `inbound`) and answers them. It finds the
edges with the upstream's own `list` (an edge is a resource whose body holds
`source` and `target`), so one request from the client is several here. A
real service would use an index.

THIS IS NOT CORE. The clause names, the answer shape and the two capability
names are a proposal, here so a client's side can be tried. Nothing is ruled.
It has no authorization, and it reads every edge on each request.

    edgeproxy.py --upstream http://127.0.0.1:56587 --port 56588
    edgeproxy.py --upstream http://127.0.0.1:56587 --port 56589 --no-far

--no-far is the narrow form: each edge is its type, its id and a reference
to the far end, and a `far` selector is refused.
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ARGS = None
HOP = {"connection", "keep-alive", "transfer-encoding", "content-length", "host", "accept-encoding"}


def upstream(method, path_and_query, headers=None, body=None):
    """Send one request upstream. Returns (status, headers, body bytes)."""
    req = urllib.request.Request(ARGS.upstream.rstrip("/") + path_and_query, data=body, method=method)
    for k, v in (headers or {}).items():
        if k.lower() not in HOP:
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, dict(res.headers.items()), res.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read()


def problem(status, code, detail):
    return status, {
        "type": "tag:bdp.dev,2026:problem/" + code,
        "code": code,
        "title": code.replace("-", " "),
        "status": status,
        "retry": "never",
        "detail": detail,
    }


def list_edges(end, rid):
    """Every edge whose `end` (source or target) is rid, following cursors."""
    where = json.dumps([{"kind": "compare", "field": ["body", end, "id"], "op": "eq", "value": rid}])
    items, cursor = [], None
    while True:
        q = {"where": where, "limit": "200"}
        if cursor:
            q["cursor"] = cursor
        status, _, raw = upstream("GET", "/-/list?" + urllib.parse.urlencode(q))
        if status != 200:
            raise RuntimeError("upstream list answered %d: %s" % (status, raw[:200]))
        page = json.loads(raw)
        items.extend(page.get("items", []))
        cursor = page.get("cursor")
        if not cursor or not page.get("items"):
            return items


def pointer_get(doc, pointer):
    cur = doc
    for token in pointer.lstrip("/").split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(cur, dict) or token not in cur:
            return None, False
        cur = cur[token]
    return cur, True


def pointer_set(doc, pointer, value):
    tokens = [t.replace("~1", "/").replace("~0", "~") for t in pointer.lstrip("/").split("/")]
    cur = doc
    for token in tokens[:-1]:
        cur = cur.setdefault(token, {})
    cur[tokens[-1]] = value


def far_rep(rid, include):
    """The far end, cut to id, type and the included members. None when it
    cannot be read (retired, missing or hidden)."""
    status, _, raw = upstream("GET", "/" + urllib.parse.quote(rid, safe="/"))
    if status != 200:
        return None
    full = json.loads(raw)
    if include is None:
        return full
    out = {"id": full.get("id"), "type": full.get("type")}
    for p in include:
        v, ok = pointer_get(full, p)
        if ok:
            pointer_set(out, p, v)
    return out


def edges_for(direction, rid, clause):
    """Answer one clause: {"total": n, "items": [{type, id, far, rep?}]}."""
    end, other = ("source", "target") if direction == "outbound" else ("target", "source")
    edges = [e for e in list_edges(end, rid) if isinstance(e.get("body", {}).get(other), dict)]
    types = clause.get("types")
    if types:
        edges = [e for e in edges if any(e.get("type", "") == t or e.get("type", "").startswith(t + "/") for t in types)]
    edges.sort(key=lambda e: (e.get("type", ""), e["body"][other].get("id", "")))
    total = len(edges)
    limit = clause.get("limit")
    if isinstance(limit, int) and limit >= 0:
        edges = edges[:limit]
    far = clause.get("far")
    items = []
    for e in edges:
        item = {"type": e.get("type"), "id": e.get("id"), "far": {"id": e["body"][other].get("id")}}
        if far is not None:
            rep = far_rep(item["far"]["id"], far.get("include"))
            if rep is not None:
                item["rep"] = rep
        items.append(item)
    return {"total": total, "items": items}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))

    def send(self, status, headers, body):
        self.send_response(status)
        for k, v in headers.items():
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status, doc, headers=None):
        h = dict(headers or {})
        h["Content-Type"] = "application/problem+json" if status >= 400 else "application/json"
        self.send(status, h, json.dumps(doc, separators=(",", ":")).encode())

    def passthrough(self, body=None):
        self.send(*upstream(self.command, self.path, dict(self.headers.items()), body))

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query, keep_blank_values=True)

        if url.path.rstrip("/") == "/sys/capabilities":
            status, headers, raw = upstream("GET", self.path, dict(self.headers.items()))
            if status == 200:
                doc = json.loads(raw)
                caps = doc.get("body", doc)
                get = caps.setdefault("core", {}).setdefault("get", {})
                get["relationships"] = True
                get["relationshipsFar"] = not ARGS.no_far
                raw = json.dumps(doc, separators=(",", ":")).encode()
            return self.send(status, headers, raw)

        sel = None
        if "select" in query:
            try:
                sel = json.loads(query["select"][0])
            except ValueError:
                sel = None
        if not isinstance(sel, dict) or not ("outbound" in sel or "inbound" in sel):
            return self.passthrough()
        if "/-/" in url.path:
            return self.send_json(*problem(400, "invalid-parameter", "the relationship clauses are taken on `get` only"))

        clauses = {d: sel.pop(d) for d in ("outbound", "inbound") if d in sel}
        for d, clause in clauses.items():
            if not isinstance(clause, dict):
                return self.send_json(*problem(400, "invalid-parameter", "`%s`: want an object" % d))
            if "far" in clause and ARGS.no_far:
                return self.send_json(*problem(400, "invalid-parameter", "`%s.far`: this service returns a reference to the far end only" % d))
            unknown = set(clause.get("far") or {}) - {"include"}
            if unknown:
                return self.send_json(*problem(400, "invalid-parameter", "`%s.far`: this stand-in takes `include` only" % d))
        if "revision" in query:
            return self.send_json(*problem(400, "invalid-parameter", "relationships are read at the current revision only"))

        rest = {k: v for k, v in query.items() if k != "select"}
        if sel:
            rest["select"] = [json.dumps(sel, separators=(",", ":"))]
        path = url.path + ("?" + urllib.parse.urlencode(rest, doseq=True) if rest else "")
        status, headers, raw = upstream("GET", path, dict(self.headers.items()))
        if status != 200:
            return self.send(status, headers, raw)
        doc = json.loads(raw)
        rid = urllib.parse.unquote(url.path.lstrip("/"))
        try:
            for d, clause in clauses.items():
                doc[d] = edges_for(d, rid, clause)
        except RuntimeError as e:
            return self.send_json(*problem(502, "upstream-failed", str(e)))
        # The resource's revision does not cover its edges, so it cannot
        # validate this answer.
        headers = {k: v for k, v in headers.items() if k.lower() != "etag"}
        self.send(200, headers, json.dumps(doc, separators=(",", ":")).encode())

    def with_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.passthrough(self.rfile.read(n) if n else None)

    do_HEAD = passthrough
    do_POST = do_PUT = do_PATCH = do_DELETE = with_body


def main():
    global ARGS
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--upstream", required=True, help="the BDP service to stand in front of")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--no-far", action="store_true", help="the narrow form: no far-end summary")
    ARGS = ap.parse_args()
    ThreadingHTTPServer(("127.0.0.1", ARGS.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
