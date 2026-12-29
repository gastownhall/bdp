"""Single-flight disposable peer. Request observations and expected operands stay separate."""

import json
import re
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.parse import urlsplit, parse_qs, unquote

from decimal import Decimal
from uuid import uuid4
from .contract import select, VERSION
from .generated import compact
from .process import unique
from .rc8_exits import problem
from .reflected import CAPS, package


def invalid(value):
    raise ValueError(value)


def parse(text, *, exact=False):
    return json.loads(
        text,
        parse_float=Decimal if exact else float,
        object_pairs_hook=unique,
        parse_constant=invalid,
    )


class Scope:
    def __init__(self, binding, rows, mount, default=VERSION):
        self.mount = mount
        self.default = default
        self.version = None
        self.events = []
        self.operations = rows
        self.packages = [package(binding, rows, "fixed")]
        self.packages[0]["body"].update(
            name=binding, packageAuthority=rows[0]["body"]["packageAuthority"]
        )
        self.types = []
        self.documents = []
        self.capabilities = CAPS
        self.case = None
        self.state = {}
        self.effects = []
        self.error = None

    def route(self, route, event):
        case = self.case
        if event["method"] == "GET":
            points = {
                x["id"]["id"]: x
                for x in self.operations + self.packages + self.types + self.documents
            }
            if route == "":
                return 200, dict(version=self.version, about="Client test scope.")
            if route == "-/capabilities":
                return 200, self.capabilities
            if route in points:
                return 200, points[route]
            if route in ("-/types", "-/operations") or (
                route == "-/list"
                and event["query"].get("type") in (["Package"], ["PackageDefinition"])
            ):
                rows = {
                    "-/types": self.types,
                    "-/operations": self.operations,
                    "-/list": (
                        self.documents
                        if event["query"].get("type") == ["PackageDefinition"]
                        else self.packages
                    ),
                }[route]
                if "bdp=page" in event["accept"] or event["query"].get("bdp-format") == ["page"]:
                    event["page"] = True
                    return 200, dict(items=rows)
                return 200, rows
        event["application"] = True
        if (
            event["method"] == "POST"
            and route.endswith("/-/call")
            and any(row["id"]["id"] == route[:-7] for row in self.operations)
        ):
            if case.fault:
                return case.status, case.value
            correlation = str(uuid4())
            return 200, dict(
                callId=correlation,
                cause=correlation,
                outcome=dict(kind="success", value=case.value),
            )
        return 404, problem(404, "resource-not-found", "after-state-change")


def read_post(headers, stream, limit=1048576):
    """Read one complete bounded request body before exposing it to the peer."""
    lengths = headers.get_all("Content-Length", [])
    codings = [v.lower().strip() for v in headers.get_all("Transfer-Encoding", [])]
    if not codings:
        if len(lengths) != 1 or not re.fullmatch("[0-9]+", lengths[0]):
            raise ValueError("missing or invalid length")
        size = int(lengths[0])
        if not 0 < size <= limit:
            raise ValueError("missing or large body")
        data = stream.read(size)
        if len(data) != size:
            raise ValueError("short body")
        return data
    if lengths or codings != ["chunked"]:
        raise ValueError("ambiguous or unsupported framing")
    budget = 6 * limit + 8192

    def line():
        nonlocal budget
        raw = stream.readline(8193)
        budget -= len(raw)
        if budget < 0 or len(raw) > 8192 or not raw.endswith(b"\r\n"):
            raise ValueError("incomplete or excessive chunk framing")
        return raw[:-2]

    data = bytearray()
    while True:
        size = line().partition(b";")[0].rstrip(b" \t")
        if not re.fullmatch(b"[0-9a-fA-F]+", size):
            raise ValueError("invalid chunk size")
        count = int(size, 16)
        if count == 0:
            trailers = 0
            while trailer := line():
                trailers += len(trailer) + 2
                key, sep, _ = trailer.partition(b":")
                if (
                    not sep
                    or not key
                    or trailers > 8192
                    or key.lower() in (b"content-length", b"transfer-encoding")
                ):
                    raise ValueError("invalid chunk trailer")
            if not data:
                raise ValueError("missing body")
            return bytes(data)
        if len(data) + count > limit:
            raise ValueError("large body")
        part = stream.read(count)
        if len(part) != count or stream.read(2) != b"\r\n":
            raise ValueError("incomplete chunk")
        data.extend(part)


class Handler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *args):
        pass

    def handle_request(self):
        scope = self.server.scope
        url = urlsplit(self.path)
        version = self.headers.get_all("BDP-Version", [])
        event = dict(
            method=self.command,
            path=self.path,
            version=version,
            query=parse_qs(url.query, keep_blank_values=True),
            accept=self.headers.get("Accept", ""),
            headers=list(self.headers.items()),
            application=False,
        )
        scope.events.append(event)
        try:
            if self.command == "GET":
                if not empty_get(event):
                    raise ValueError("GET body framing")
                if event["path"].split("?")[0].endswith("/-/call"):
                    event["query"] = parse_qs(
                        url.query, keep_blank_values=True, strict_parsing=True, errors="strict"
                    )
            selected = select(version, scope.version or scope.default)
            if scope.version and selected != scope.version or not url.path.startswith(scope.mount):
                raise ValueError("version or mount drift")
            if not scope.version:
                from .contract import paired

                scope.operations = paired(scope.operations, selected)
                scope.packages = paired(scope.packages, selected)
            scope.version = selected
            if self.command == "POST":
                event["raw"] = read_post(self.headers, self.rfile).decode("utf-8")
                if url.path != scope.mount + "-/import":
                    event["body"] = parse(event["raw"])
            status, body = scope.route(unquote(url.path[len(scope.mount) :]), event)
        except (UnicodeError, ValueError, RecursionError, TimeoutError) as exc:
            event["invalid"] = str(exc)
            status, body = 400, problem(400, "invalid-parameter", "never")
        except Exception as exc:
            scope.error = repr(exc)
            raise
        event["status"] = status
        if event["application"]:
            event["response"] = body
        else:
            from hashlib import sha256

            event["digest"] = sha256(compact(body).encode()).hexdigest()
        if not status:
            return
        data = (
            "".join(compact(line) + "\n" for line in body) if event.get("jsonl") else compact(body)
        ).encode()
        if event["application"]:
            kind = scope.case.fault
            if kind == "malformed":
                data = b"{"
            if kind == "duplicate":
                data = b'{"callId":"duplicate",' + data[1:]
        self.send_response(status)
        if scope.version:
            self.send_header("BDP-Version", scope.version)
        if event.get("correlation"):
            for field in ("BDP-Call-Id", "BDP-Cause"):
                self.send_header(field, compact(event["correlation"]))
        self.send_header("Vary", "Accept, BDP-Version")
        media = (
            "application/problem+json"
            if status >= 400 and "outcome" not in body and not event.get("correlation")
            else "application/json"
        )
        if event.get("jsonl"):
            media = "application/jsonl"
        self.send_header("Content-Type", media + (";bdp=page" if event.get("page") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if event["application"] and scope.case.fault == "truncated":
            data = data[:-1]
        self.wfile.write(data)

    do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = do_OPTIONS = do_HEAD = handle_request


@contextmanager
def serve(scope):
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.scope = scope
        scope.base = f"http://127.0.0.1:{server.server_port}{scope.mount}"
        worker = Thread(target=server.serve_forever, args=(0.03,), daemon=True)
        worker.start()
        try:
            yield scope.base
        finally:
            server.shutdown()
            worker.join()


def empty_get(event):
    headers = event.get("headers", [])
    lengths = [v for k, v in headers if k.lower() == "content-length"]
    return (
        lengths in ([], ["0"])
        and not any(k.lower() == "transfer-encoding" for k, v in headers)
        and event.get("body") is None
        and not event.get("raw")
    )


def json_query(query):
    args = dict(query)
    if args.pop("bdp-format", ["json"]) != ["json"]:
        raise ValueError("expected one json format control")
    return args


def read_arguments(query):
    """Bind only query-expressible parameters of the installed Show and List."""
    query = json_query(query)
    if any(len(values) != 1 for values in query.values()):
        raise ValueError("duplicate read control or operand")
    if "bdp-args" in query:
        if set(query) != {"bdp-args"}:
            raise ValueError("mixed argument encoding")
        args = parse(query["bdp-args"][0], exact=True)
        if not isinstance(args, dict):
            raise ValueError("expected arguments object")
        return args
    args = {}
    for key, (value,) in query.items():
        if key == "target":
            name, at, rev = value.partition("@")
            args[key] = {"id": name}
            if at:
                args[key]["rev"] = rev
        elif key in ("limit", "includeSystem"):
            args[key] = parse(value)
            if type(args[key]) != (int if key == "limit" else bool):
                raise ValueError("invalid typed query")
        else:
            raise ValueError("unsupported ordinary read argument")
    return args
