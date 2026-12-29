"""Single-flight disposable peer. Request observations and expected operands stay separate."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.parse import urlsplit, parse_qs, unquote

from decimal import Decimal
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
            return 200, dict(
                callId="job-1", cause="job-1", outcome=dict(kind="success", value=case.value)
            )
        return 404, problem(404, "resource-not-found", "after-state-change")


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
            selected = select(version, scope.version or scope.default)
            if scope.version and selected != scope.version or not url.path.startswith(scope.mount):
                raise ValueError("version or mount drift")
            if not scope.version:
                from .contract import paired

                scope.operations = paired(scope.operations, selected)
                scope.packages = paired(scope.packages, selected)
            scope.version = selected
            if self.command == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1048576:
                    raise ValueError("missing or large body")
                event["raw"] = self.rfile.read(length).decode("utf-8")
                event["body"] = parse(event["raw"])
            status, body = scope.route(unquote(url.path[len(scope.mount) :]), event)
        except (UnicodeError, ValueError, RecursionError) as exc:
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
        data = compact(body).encode()
        if event["application"]:
            kind = scope.case.fault
            if kind == "malformed":
                data = b"{"
            if kind == "duplicate":
                data = b'{"callId":"duplicate",' + data[1:]
        self.send_response(status)
        if scope.version:
            self.send_header("BDP-Version", scope.version)
        self.send_header("Vary", "Accept, BDP-Version")
        media = (
            "application/problem+json"
            if status >= 400 and "outcome" not in body
            else "application/json"
        )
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
