"""Core 0.2.3 wire probes. Run python -m unittest -v witness.test_sequences."""
from contextlib import contextmanager
import http.client as http
import json
import socket
import os
import subprocess
import sys
import unittest

from jsonschema import ValidationError
from urllib.parse import urlencode
from uuid import uuid4

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .oracle import Oracle, openapi_catalog

PINS = {"candidate": "5b19f782483408860fd06a8897e5da698cdf0f4d",
        "named": "334454a4fbece71f7b3c6ec14532acecd91de4b7"}
PROFILE = os.environ.get("V3_CORE_PROFILE", "candidate")
PIN = PINS[PROFILE]
NAMED = PROFILE == "named"
JSON, LINES, SSE = "application/json", "application/jsonl", "text/event-stream"
SCHEMA = Oracle(commit=PIN)
PATHS = openapi_catalog(PIN)["paths"]
# Without optional URI checks, Scope's literal "uri" matches two oneOf arms.
checker = SCHEMA.validator("Resource").format_checker
if checker.conforms("uri", "uri") or checker.conforms("never", "date-time"):
    raise RuntimeError("Install jsonschema[format-nongpl] to validate URI and date-time")


def valid(name, obj):
    SCHEMA.validator(name).validate(obj)
    return obj


def complete(response):
    if response.length is None and not response.chunked:
        raise ValueError("no explicit HTTP completion framing")
    return response.read()


def events(response):
    kind, ident, data = "message", None, []
    while line := response.readline():
        if not line.endswith(b"\n"):
            raise ValueError("partial field")
        field, _, value = line.rstrip(b"\r\n").decode().partition(":")
        value = value.removeprefix(" ")
        if field == "data":
            data.append(value)
        elif field == "event":
            kind = value
        elif field == "id":
            ident = value
        elif not field and data:
            yield kind, ident, json.loads("\n".join(data))
            kind, ident, data = "message", None, []
    if data:
        raise ValueError("partial event")


def delivery(response, items):
    """Yield complete items into items even if terminal state stays unknown."""
    mime = response.headers.get_content_type()
    if mime == LINES:
        if response.length is None and not response.chunked:
            raise ValueError("unframed")
        # HTTPResponse.readline can swallow a missing chunk terminator.
        # read1 checks the next chunk header even after a complete JSON value.
        pending = bytearray()
        while data := response.read1(8192):
            pending.extend(data)
            lines = pending.split(b"\n")
            pending = lines.pop()
            for line in lines:
                items.append(json.loads(line))
        if response.length or not pending:
            raise ValueError("incomplete reply")
        reply = json.loads(pending)
    elif mime == SSE:
        for kind, _, obj in events(response):
            if kind == "reply":
                reply = obj
                break
            if kind != "message":
                raise ValueError("unexpected event")
            items.append(obj)
        else:
            raise ValueError("missing reply")
    else:
        raise ValueError("unexpected format")
    valid("Reply", reply)
    outcome = reply["outcome"]
    if outcome["kind"] == "success" and outcome["value"] is not None:
        raise ValueError("streamed success must be null")
    return reply


@contextmanager
def interrupted(mime, body, framing=b""):
    """Feed an actual HTTP parser controlled end-of-transport failures."""
    rx, tx = socket.socketpair()
    with rx, tx:
        tx.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: " + mime.encode() +
                   b"\r\n" + framing + b"\r\n" + body)
        tx.shutdown(socket.SHUT_WR)
        with http.HTTPResponse(rx) as response:
            response.begin()
            yield response


class Wire(unittest.TestCase):
    def setUp(self):
        command = [sys.executable, "-m", "subject.sequences"]
        if NAMED:
            command.append("--named")
        child = subprocess.Popen(command,
                                 stdout=subprocess.PIPE, text=True)
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait, timeout=5)
        self.addCleanup(child.terminate)
        self.port = int(child.stdout.readline().split()[1])

    def request(self, path, method="GET", body=None, accept=None, status=200,
                content=JSON, code=None, **headers):
        conn = http.HTTPConnection("127.0.0.1", self.port, timeout=4)
        self.addCleanup(conn.close)
        if accept is not None:
            headers["Accept"] = accept
        if body is not None:
            headers["Content-Type"] = content
        headers["Connection"] = "close"
        conn.request(method, path, body if isinstance(body, bytes) or body is None else json.dumps(body), headers)
        r = conn.getresponse()
        self.addCleanup(r.close)
        self.assertEqual(r.status, status, path)
        url = path.split("?")[0]
        if method == "PUT":
            url = "/{id}"
        elif url.endswith("/-/call"):
            url = "/{opPath}/-/call"
        elif url.endswith("/-/revisions"):
            url = "/{id}/-/revisions"
        elif not url.startswith("/-/"):
            url = "/{id}"
        if path == "/":
            return r  # Discovery is prose-defined, absent from generated paths.
        if status == 304:
            self.assertEqual(r.read(), b"")
            return r
        contract = PATHS[url][method.lower()]["responses"][str(status)]
        self.assertIn(r.headers.get_content_type(), contract["content"])
        if status >= 400 and (status != 409 or method != "POST"):
            problem = valid("Problem", json.loads(complete(r)))
            self.assertEqual(problem["status"], status)
            self.assertEqual(problem["type"], "tag:bdp.dev,2026:problem/"+problem["code"])
            self.assertNotIn("outcome", problem)
            self.assertEqual(problem["code"], code or {404: "resource-not-found", 400: "invalid-parameter", 406: "not-acceptable",
                                               410: "cursor-expired", 415: "unsupported-media-type"}[status])
        return r

    def call(self, mode="sequence", accept=None, **opts):
        req = valid("Request", {"arguments": {} if NAMED else [], "idempotencyKey": uuid4().hex,
                                "causedBy": "origin"})
        r = self.request("/demo/" + mode + "/-/call", "POST", req, accept, **opts)
        self.assertIn("accept", r.getheader("Vary", "").lower())
        self.assertIsNone(r.getheader("Location"))
        return r

    def test_reflection_and_negotiation(self):
        rep = valid("Resource", json.loads(complete(self.request("/demo/sequence"))))
        op = valid("Operation", rep["body"])
        self.assertEqual(op["produces"], ["json", "jsonl", "sse"])
        success = op["signature"]["success"]
        self.assertEqual((success["kind"], success["element"]["kind"]), ("array", "record"))
        for accept, mime in [(None, JSON), ("*/*", JSON), (SSE + "," + LINES, LINES),
                             ("application/*;q=0.4,text/event-stream;q=0.8", SSE),
                             ("*/*,application/json;q=0", LINES)]:
            self.assertEqual(self.call(accept=accept).headers.get_content_type(), mime)
        self.call("live", JSON, status=406)
        self.call(accept="image/png", status=406)
        self.call(content=LINES, status=415)
        early = self.call("early", SSE, status=409)
        self.assertEqual(early.headers.get_content_type(), JSON)
        self.assertEqual(valid("Reply", json.loads(complete(early)))["outcome"]["kind"], "failure")

    def test_settlement(self):
        self.assertEqual(self.changes(), [])
        whole = valid("Reply", json.loads(complete(self.call())))
        self.assertEqual(whole["outcome"]["kind"], "success")
        self.assertEqual(len(whole["outcome"]["value"]), 2)
        for mime in (LINES, SSE):
            for mode, kind in (("sequence", "success"), ("empty", "success"),
                               ("late", "failure"), ("fault", "fault"), ("cancel", "canceled")):
                with self.subTest(mime=mime, mode=mode):
                    r = self.call(mode, mime)
                    self.assertEqual(r.headers.get_content_type(), mime)
                    items = []
                    reply = delivery(r, items)
                    self.assertEqual(r.read(), b"")
                    self.assertEqual(reply["outcome"]["kind"], kind)
                    self.assertEqual(reply["cause"], "origin")
                    self.assertTrue(reply["callId"])
                    if mode == "empty":
                        self.assertEqual(items, [])
                    else:
                        self.assertEqual(len(items), 2)
                        self.assertEqual(items[0], whole["outcome"]["value"][0])
                        valid("Reply", items[1])
                        self.assertEqual(items[1]["cause"], "nested")

        self.assertEqual(self.changes(), [], "safe operations emitted frames")

    def test_interrupted(self):
        raw = complete(self.call(accept=LINES))
        prefix, terminal = raw.rsplit(b"\n", 1)
        prefix += b"\n"
        valid("Reply", json.loads(terminal))
        for body, size in [(raw, None), (raw, len(raw)+1), (prefix, len(prefix)),
                           (raw+b"\n", len(raw)+1), (raw[:-1], len(raw))]:
            headers = b"" if size is None else b"Content-Length: %d\r\n" % size
            with interrupted(LINES, body, headers) as r:
                items = []
                with self.assertRaises((ValueError, http.IncompleteRead)):
                    delivery(r, items)
                if size:
                    self.assertGreaterEqual(len(items), 2)
        # Clean HTTP completion cannot make an invalid Reply a settlement.
        for invalid in (b"{}", terminal.replace(b"null", b"[]")):
            body = prefix + invalid
            with interrupted(LINES, body, b"Content-Length: %d\r\n" % len(body)) as r:
                with self.assertRaises((ValidationError, ValueError)):
                    delivery(r, [])
        # HTTP chunk completion is independent of the last JSON byte.
        chunk = b"%x\r\n" % len(raw) + raw + b"\r\n"
        with interrupted(LINES, chunk, b"Transfer-Encoding: chunked\r\n") as r:
            with self.assertRaises(http.IncompleteRead):
                delivery(r, [])
        with interrupted(LINES, chunk+b"0\r\n\r\n", b"Transfer-Encoding: chunked\r\n") as r:
            self.assertEqual(delivery(r, [])["cause"], "origin")
        sse = complete(self.call(accept=SSE))
        for body in [sse.split(b"event: reply")[0], sse[:-1]]:
            with interrupted(SSE, body) as r:
                items = []
                with self.assertRaises(ValueError):
                    delivery(r, items)
                self.assertEqual(len(items), 2)

    def put(self, name, n):
        r = self.request("/"+name, "PUT", {"type": "Sample", "body": {"n": n}})
        valid("ResourceRef", json.loads(complete(r)))

    def changes(self, query="", accept=None):
        r = self.request("/-/changes"+query, accept=accept)
        self.assertEqual(r.headers.get_content_type(), LINES)
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertIn("accept", r.getheader("Vary", "").lower())
        body = complete(r)
        if body:
            self.assertTrue(body.endswith(b"\n"))
        rows = [valid("ChangeEvent", json.loads(line)) for line in body.splitlines()]
        positions = [x["ordinal"] for x in rows]
        self.assertTrue(all(a < b for a, b in zip([0]+positions, positions)))
        return rows

    def test_changes(self):
        self.assertEqual(self.changes(), [])
        self.put("a", 1)
        self.put("a", 2)
        self.put("a", 2)
        rows = self.changes()
        self.assertEqual([x["kind"] for x in rows], ["created", "updated"])
        self.assertEqual(self.changes("?after=0&limit=1", "*/*"), rows[:1])
        self.assertEqual(self.changes("?after="+str(rows[0]["ordinal"])), rows[1:])
        # Truncate during the next event. Only the last complete line is safe.
        body = complete(self.request("/-/changes"))
        with interrupted(LINES, body[:-4], b"Content-Length: %d\r\n" % len(body)) as partial:
            first = json.loads(partial.readline())
            self.assertEqual(first, rows[0])
            with self.assertRaises(http.IncompleteRead):
                complete(partial)
        with interrupted(LINES, body) as unframed:
            with self.assertRaises(ValueError):
                complete(unframed)
        r = self.request("/-/changes?after=0&limit=2", accept=SSE,
                         **{"Last-Event-ID": str(rows[0]["ordinal"])})
        self.assertEqual(r.headers.get_content_type(), SSE)
        self.assertEqual(r.getheader("Cache-Control"), "no-store")
        self.assertIn("accept", r.getheader("Vary", "").lower())
        stream = events(r)
        self.assertEqual(next(stream), ("message", str(rows[1]["ordinal"]), rows[1]))
        self.put("b", 3)
        latest = self.changes()[-1]
        self.assertEqual(next(stream), ("message", str(latest["ordinal"]), latest))
        self.assertEqual(list(stream), [])
        for bad in ("after=-1", "after=bad", "limit=0", "limit=-1"):
            self.request("/-/changes?"+bad, status=400)
        self.request("/-/changes", accept=SSE, status=400, **{"Last-Event-ID": "bad"})
        self.request("/-/changes", accept=JSON, status=406)
        for name in ("c", "d", "e"):
            self.put(name, 1)
        retained = self.changes()
        self.assertEqual([r["subject"]["id"] for r in retained], ["b", "c", "d", "e"])
        self.assertEqual(self.changes("?after=" + str(rows[-1]["ordinal"])), retained)
        for mime in (LINES, SSE):
            self.request("/-/changes?after=0", accept=mime, status=410)

    def test_export(self):
        def chunk(query):
            r = self.request("/-/export"+query)
            return [json.loads(line) for line in complete(r).splitlines()], r.getheader("BDP-Cursor")
        empty, _ = chunk("")
        self.assertEqual(empty[0]["changeOrdinal"], 0)
        for n, key in enumerate("abc"):
            self.put(key, n)
        rows, cursor = chunk("?limit=1")
        begin = valid("ExportBegin", rows.pop(0))
        self.assertEqual(begin["changeOrdinal"], self.changes()[-1]["ordinal"])
        self.assertEqual(len(rows), 1)
        self.assertTrue(cursor)
        self.put("c", 42)
        self.put("d", 4)
        for i in range(2):
            tail, cursor = chunk("?limit=1&after="+cursor)
            self.assertEqual(bool(cursor), i == 0)
            rows.extend(tail)
        self.assertEqual(valid("ExportEnd", rows.pop()), {"kind": "export-end", "count": 3})
        self.assertEqual([valid("Resource", x)["body"]["n"] for x in rows], [0, 1, 2])
        delta = self.changes("?after="+str(begin["changeOrdinal"]))
        self.assertEqual([x["subject"]["id"] for x in delta], ["c", "d"])

    def test_pages(self):
        def page(route, **params):
            r = self.request(route+"?"+urlencode(params))
            self.assertEqual(r.getheader("Cache-Control"), "no-store")
            return valid("ResourcePage", json.loads(complete(r)))
        route, history = "/-/enumerate", "/a/-/revisions"
        self.put("a", 1)
        self.put("a", 2)
        self.put("b", 3)
        first = page(route, limit=1)
        hist = page(history, limit=1, select=json.dumps({"omit": ["/body"]}))
        self.put("a", 4)
        self.put("b", 5)
        self.put("c", 6)
        second = page(route, after=first["cursor"], limit=5)
        self.assertNotIn("cursor", second)
        self.assertEqual([x["body"]["n"] for x in first["items"]+second["items"]], [2, 3])
        end = page(history, after=hist["cursor"])
        self.assertNotIn("cursor", end)
        items = hist["items"]+end["items"]
        self.assertEqual(len(items), 2)
        self.assertTrue(all("body" not in x for x in items))
        self.assertEqual([x["id"] for x in items], [x["id"] for x in page(history)["items"][:2]])
        for bad in [route+"?limit=0", history+"?limit=-2", history+"?after="+first["cursor"],
                    "/b/-/revisions?after="+hist["cursor"], route+"?include=id&after="+first["cursor"]]:
            self.request(bad, status=400)
        self.request(route+"?after=expired", status=410)

    def test_discovery(self):
        base = "http://127.0.0.1:%s" % self.port
        descriptor = valid("ServiceDescriptor", json.loads(complete(self.request("/"))))
        self.assertEqual(descriptor["links"]["serviceMeta"], base+"/sys/capabilities")
        self.assertEqual(descriptor["links"]["changes"], base+"/-/changes")
        route = "/sys/capabilities"
        r = self.request(route)
        resource = valid("Resource", json.loads(complete(r)))
        self.assertEqual(resource["id"]["id"], "sys/capabilities")
        self.assertEqual(resource["storageClass"], "intrinsic")
        self.assertEqual(resource["type"], "capabilities")
        self.assertEqual(descriptor["revision"], PIN)
        self.assertEqual(resource["authority"], {"scope": "uri", "rev": PIN,
                         "id": "https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md"})
        caps = valid("Capabilities", resource["body"])
        self.assertEqual(caps["scope"]["revisionModel"], "versioned")
        self.assertEqual(caps["scope"]["idModel"], "permanent")
        self.assertNotIn("intrinsic", caps["scope"]["storageClasses"])
        self.assertTrue(caps["core"]["changes"]["sse"])
        self.assertFalse(caps["core"]["show"]["selector"])
        tag = '"%s"' % resource["id"]["rev"]
        self.assertEqual(r.getheader("ETag"), tag)
        self.request(route, status=304, **{"If-None-Match": tag})
        self.request(route+"?revision="+resource["id"]["rev"], status=400)
        self.request(route+"/-/revisions", status=400)
        for target in (route, "/absent"):
            self.request(target+"?include=id", status=400)
        self.assertEqual(self.changes(), [])

    def test_bind(self):
        target = "/demo/bind"
        op = valid("Operation", json.loads(complete(self.request(target)))["body"])
        params = op["signature"]["parameters"]
        self.assertEqual([(p["name"], p["required"]) for p in params],
                         [("tags", True), ("limit", False)])
        self.assertEqual(params[0]["type"]["kind"], "array")
        for props in ({"tags": ["a","b"]}, {"limit": 2, "tags": []}, {"tags": [], "limit": 2}):
            args = props if NAMED else [{"name": k, "value": v} for k, v in props.items()]
            doc = valid("Request", {"arguments": args, "idempotencyKey": uuid4().hex})
            r = self.request(target+"/-/call", "POST", doc)
            reply = valid("Reply", json.loads(complete(r)))
            self.assertEqual(reply["outcome"], {"kind": "success", "value": [props]})
        wrong = [] if NAMED else {}
        with self.assertRaises(ValidationError):
            valid("Request", {"arguments": wrong, "idempotencyKey": "wrong"})
        if not NAMED:
            return
        for raw in (b'[]', b'null', b'1', b'[{"name":"tags","value":[]}]',
                    b'{"tags":[],"tags":[]}', br'{"tags":[],"t\u0061gs":[]}'):
            body = b'{"idempotencyKey":"'+uuid4().hex.encode()+b'","arguments":'+raw+b'}'
            self.request(target+"/-/call", "POST", body, status=400, code="malformed-request")
        self.request(target+"/-/call", "POST", {"idempotencyKey": "missing"},
                     status=400, code="malformed-request")
        for bad in ({}, {"Tags": []}, {"tags": [], "extra": 1}, {"tags": [3]},
                    {"tags": "a"}, {"tags": [], "limit": None}, {"tags": [], "limit": True}):
            self.request(target+"/-/call", "POST",
                         {"arguments": bad, "idempotencyKey": uuid4().hex}, status=400)

    def test_order(self):
        data = [10, "10", True, 2, False, None, {}, [], "2", 9007199254740993, 9007199254740992]
        for i, value in enumerate(data):
            self.put("r%d" % i, value)
        self.request("/missing", "PUT", {"type": "Sample", "body": {}})
        def ids(**query):
            route = "/-/enumerate?"+urlencode({k: json.dumps(v) for k,v in query.items()})
            page = valid("ResourcePage", json.loads(complete(self.request(route))))
            found = []
            for _ in range(len(data)+2):
                found.extend(row["id"]["id"] for row in page["items"])
                if "cursor" not in page:
                    return found
                route = "/-/enumerate?"+urlencode({"after":page["cursor"]})
                page = valid("ResourcePage", json.loads(complete(self.request(route))))
            self.fail("enumeration did not terminate")
        field = ["body", "n"]
        scalars = ["r5","r4","r2","r3","r0","r10","r9","r1","r8"]
        for direction in ("asc", "desc"):
            order = ids(sort=[{"field": field, "direction": direction}])
            if direction == "desc":
                order.reverse()
            self.assertCountEqual(order[:3], ["missing","r6","r7"])
            self.assertEqual(order[3:], scalars)
        for value in ("body/n:asc", "{}", '[{"field":["bad"]}]'):
            self.request("/-/enumerate?"+urlencode({"sort": value}), status=400)
        for op, value, expected in (("lt",10,["r3"]), ("lt","2",["r1"]),
                                    ("eq",1,[]), ("eq",False,["r4"]), ("eq",{},["r6"])):
            cond = {"kind":"compare", "field":field, "op":op, "value":value}
            self.assertEqual(ids(where=[cond]), expected)
        self.request("/-/enumerate?"+urlencode({"where": '[{"compare":{}}]'}), status=400)
        self.request("/-/enumerate?"+urlencode({"where": '[{"kind":"has","field":"body.n"}]'}),
                     status=400)

    def test_export_controls(self):
        self.put("x", 1)
        self.put("x", 2)
        self.put("y", 3)
        def export(**params):
            r = self.request("/-/export?"+urlencode(params))
            self.assertEqual(r.headers.get_content_type(), LINES)
            return [json.loads(x) for x in complete(r).splitlines()], r.getheader("BDP-Cursor")
        rows, _ = export(revisions="true")
        self.assertEqual([v["body"]["n"] for v in rows[1:-1]], [1,2,3])
        self.assertEqual(rows[-1]["count"], 3)
        for k in ("sort", "request", "filter"):
            self.request("/-/export?"+k+"=%5B%5D", status=400)
        for k in ("where", "select"):
            self.request("/-/export?revisions=true&"+k+"=%5B%5D", status=400)
        where = [{"kind":"compare","field":["body","n"],"op":"eq","value":2}]
        filtered, _ = export(where=json.dumps(where))
        self.assertTrue(filtered[0]["filtered"])
        self.assertEqual(filtered[0]["changeOrdinal"], self.changes()[-1]["ordinal"])
        self.assertEqual([v["id"]["id"] for v in filtered[1:-1]], ["x"])
        first, cursor = export(select='{"omit":["/body"]}', limit=1)
        self.assertTrue(first[0]["projected"])
        self.assertTrue(cursor)
        self.request("/-/export?after="+cursor+"&include=id", status=400)
        last, _ = export(after=cursor)
        self.assertEqual([r["id"]["id"] for r in (first[1],last[0])], ["x","y"])
        self.assertTrue(all("body" not in r for r in (first[1],last[0])))

    def test_pins(self):
        self.put("a", 1)
        old = valid("Resource", json.loads(complete(self.request("/a"))))
        self.put("a", 2)
        current = valid("Resource", json.loads(complete(self.request("/a"))))
        self.assertNotEqual(old["id"]["rev"], current["id"]["rev"])
        self.assertEqual(json.loads(complete(self.request("/a?revision="+old["id"]["rev"]))), old)
        self.put("a", 2)
        self.assertEqual(json.loads(complete(self.request("/a"))), current)
        self.request("/a?revision=never", status=404)

    def test_state_equality(self):
        def write(body, meta):
            self.request("/state", "PUT", {"type": "Sample", "body": body, "metadata": meta})
            return valid("Resource", json.loads(complete(self.request("/state"))))
        old = write({"x": [1], "y": 2}, {"priority": 1})
        self.assertEqual(write({"y": 2, "x": [1.0]}, {"priority": 1}), old)
        new = write({"x": [True], "y": 2}, {"priority": 1})
        self.assertNotEqual(old["id"]["rev"], new["id"]["rev"])
        self.assertIs(new["body"]["x"][0], True)
        latest = write(new["body"], {"priority": 2})
        self.assertNotEqual(new["id"]["rev"], latest["id"]["rev"])
        self.assertEqual(latest["metadata"], {"priority": 2})
        self.assertEqual(len(self.changes()), 3)

    def test_selector(self):
        original = {"xs":[{"n":0},{"n":1},{"n":2,"drop":3}], "a,b":4}
        self.request("/sel", "PUT", {"type":"Sample", "body":original})
        selector = {"include":["body/xs","body/absent"], "omit":["/body/xs/1","/body/xs/2/drop"]}
        for path in ("/-/enumerate", "/sel/-/revisions"):
            for params in ({"select":json.dumps(selector)}, {"include":"body/xs,body/absent",
                                                           "omit":"/body/xs/1,/body/xs/2/drop"}):
                page = valid("ResourcePage", json.loads(complete(self.request(path+"?"+urlencode(params)))))
                self.assertEqual(len(page["items"]), 1)
                item = page["items"][0]
                self.assertEqual(item["id"]["id"], "sel")
                self.assertEqual(item["type"], "Sample")
                self.assertEqual(item["body"], {"xs":[{"n":0},{"n":2}]})
            self.request(path+"?include=id&select=%7B%7D", status=400)
            self.request(path+"?expand=notKnown", status=400)
            comma = urlencode({"select":json.dumps({"include":["body/a,b"]})})
            self.assertEqual(json.loads(complete(self.request(path+"?"+comma)))["items"][0]["body"],
                             {"a,b":4})
        self.assertEqual(json.loads(complete(self.request("/sel")))["body"], original)

    def test_guarded_put(self):
        big = 2**100 + 17
        doc = {"type":"Sample", "body":{"n":big,"k":"old"}, "metadata":{"n":big}}
        self.request("/guard", "PUT", doc, **{"If-None-Match":"*"})
        first = valid("Resource", json.loads(complete(self.request("/guard"))))
        self.assertEqual(first["body"]["n"], big)
        self.assertEqual(first["metadata"]["n"], big)
        repeated = self.request("/guard", "PUT", dict(first, retired=True, storageClass="ephemeral"))
        self.assertIsNone(repeated.getheader("BDP-Transaction"))
        self.assertEqual(json.loads(complete(self.request("/guard"))), first)
        updated = {"type":"Sample", "body":{"n":1}}
        for key in ("unknown", "requestedId"):
            self.request("/guard", "PUT", dict(updated, **{key:"no"}), status=400)
        self.request("/guard", "PUT", updated, status=409, code="identity-taken",
                     **{"If-None-Match":"*"})
        self.request("/guard", "PUT", updated, status=412, code="revision-mismatch",
                     **{"If-Match":'"stale"'})
        cond = [{"kind":"compare","field":["body","n"],"op":"eq","value":str(big)}]
        self.request("/guard?"+urlencode({"precondition":json.dumps(cond)}), "PUT", updated,
                     status=412, code="precondition-failed")
        self.assertEqual(len(self.changes()), 1)
        cond[0]["value"] = big
        self.request("/guard?"+urlencode({"precondition":json.dumps(cond)}), "PUT", updated,
                     **{"If-Match":'"'+first["id"]["rev"]+'"'})
        final = valid("Resource", json.loads(complete(self.request("/guard"))))
        self.assertEqual(final["body"], {"n":1})
        self.assertNotIn("metadata", final)
        self.assertEqual(len(self.changes()), 2)

    def test_input_and_problem(self):
        for prov in ({"inception":"create"}, {"committedAt":"2026-01-01T12:00:00Z"},
                     {"principals":[{"id":"urn:x","basis":"channel-authenticated"}]}):
            doc = {"arguments":{} if NAMED else [], "idempotencyKey":uuid4().hex, "provenance":prov}
            r = self.request("/demo/sequence/-/call", "POST", doc, status=400)
            self.assertEqual(r.headers.get_content_type(), "application/problem+json")
        self.call(accept="image/png", status=406)
        self.request("/-/changes?after=no", status=400)
        self.assertEqual(self.changes(), [])

    def test_export_storage(self):
        self.put("permanent", 1)
        self.request("/temporary","PUT",{"type":"ephemeral-note","body":{"n":2}})
        self.assertEqual(json.loads(complete(self.request("/temporary")))["storageClass"], "ephemeral")
        for route in ("/-/export", "/-/export?revisions=true"):
            rows = [json.loads(line) for line in complete(self.request(route)).splitlines()]
            self.assertEqual([r["id"]["id"] for r in rows[1:-1]], ["permanent"])
            self.assertEqual(rows[-1]["count"], 1)
            self.assertEqual(rows[0]["changeOrdinal"], self.changes()[-1]["ordinal"])


if __name__ == "__main__":
    unittest.main()
