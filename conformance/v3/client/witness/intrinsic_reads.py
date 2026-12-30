"""Saved CLI reads on an anonymous RC8.1.2 peer. See CLI §3 and #1315–1316."""

import argparse
from copy import deepcopy
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from .catalog import pin
from .contract import VERSION
from .core_peer import Core, resource
from .generated import Case, JSON
from .loopback import json_query, parse, serve
from .process import invocation
from .rc8_exits import problem

NUMBER = 900719925474099312345
META_NUMBER = 18446744073709551617
LAST = "-/pages/last"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Reads(Core):
    def setup(self, mode, verb):
        self.events.clear()
        self.case = Case(mode, [], profile="writes")
        self.prepare(self.case)
        self.verb = verb
        if mode in ("empty", "other", "denied", "interrupted"):
            self.operations = [
                row for row in self.operations
                if mode == "other" and row["body"]["memberName"] == ("list" if verb == "show" else "show")
            ]
            self.documents, self.types, self.packages = [], [], []
        if mode == "incompatible":
            op = next(x for x in self.operations if x["body"]["memberName"] == verb)
            op["body"]["safe"] = False
            pin(op)
        self.key = "bdp/1" if mode == "other" else "a/one"
        self.row = resource(self.key, {
            "n": NUMBER,
            "nested": [-NUMBER, {"neighbors": [NUMBER - 1, NUMBER + 1, 2**53, 2**53 + 1]}],
        }, kind="Value")
        self.row["metadata"] = {"example.org": {"serial": META_NUMBER}}
        self.rows = [self.row]
        if mode == "other":
            self.rows.append(resource("bdp/2", {"n": 42}, kind="Value"))
        raw = dict(self.row, id=self.key)
        self.case.value = raw if verb == "show" else [raw]

    def route(self, route, event):
        mode = self.case.name
        if mode in ("duplicate", "interrupted", "paged") and route in ("-/operations", LAST):
            if route == "-/operations" and "bdp=page" not in event["accept"]:
                return super().route(route, event)
            event["page"] = True
            if route == "-/operations":
                rows = self.operations[:-1] if mode == "paged" else self.operations
                return 200, dict(items=rows, next=self.base + LAST)
            if mode == "paged":
                return 200, dict(items=self.operations[-1:])
            if mode == "interrupted":
                return 0, None
            op = deepcopy(next(x for x in self.operations if x["body"]["memberName"] == self.verb))
            op["id"]["id"] = "z/another"
            pin(op)
            return 200, dict(items=[op])
        inventory = event["query"].get("type") in (["Package"], ["PackageDefinition"])
        if route == self.key or (route == "-/list" and not inventory):
            event["application"] = True
            if mode == "denied":
                return 403, problem(403, "forbidden", "after-state-change")
            if route == self.key:
                return 200, self.row
            return 200, self.rows[:1] if event["query"].get("limit") == ["1"] else self.rows
        return super().route(route, event)


def reference(base, route):
    address = urlsplit(base)
    peer = HTTPConnection(address.hostname, address.port, timeout=5)
    try:
        peer.request("GET", address.path + route,
                     headers={"BDP-Version": VERSION, "Accept": "application/json"})
        reply = peer.getresponse()
        require(reply.status == 200 and reply.getheader("BDP-Version") == VERSION, "direct read")
        return parse(reply.read(), exact=True)
    finally:
        peer.close()


def verify(peer, result, route, expected):
    events = peer.events
    require(not peer.error and not any(e.get("invalid") for e in events), "invalid exchange")
    paths = [e["path"].split("?")[0] for e in events]
    require(peer.mount + "-/operations" in paths, "no discovery")
    mode = peer.case.name
    if mode in ("empty", "other", "paged"):
        for event, path in zip(events, paths):
            if path in (peer.mount + "-/operations", peer.mount + LAST):
                require(event["method"] == "GET" and event["version"] == [VERSION]
                        and event["status"] == 200, "invalid inventory")
    apps = [e for e in events if e["application"]]
    if apps:
        first = events.index(apps[0])
        require(paths.index(peer.mount + "-/operations") < first, "late discovery")
        if mode == "paged":
            require(peer.mount + LAST in paths[:first], "incomplete discovery")
    if mode in ("duplicate", "interrupted", "incompatible"):
        if mode != "incompatible":
            require(peer.mount + LAST in paths, "skipped continuation")
        require(not apps and result.returncode == 5 and not result.stdout, "unsafe fallback")
        return
    require(len(apps) == 1, "expected one request")
    app = apps[0]
    require(app["version"] == [VERSION], "wrong version")
    path, _, limit = route.partition("?limit=")
    if mode == "paged" and limit and app["method"] == "POST":
        require(app["path"] == peer.mount + "sys/packages/core/list/-/call", "wrong binding")
        arguments = app["body"]["arguments"]
        require(type(arguments.get("limit")) is int and arguments == {"limit": int(limit)},
                "wrong limit")
        reply = parse(result.stdout, exact=True)
        require(result.returncode == 0 and reply == app["response"], "wrong installed reply")
        require(reply["outcome"] == {"kind": "success", "value": expected}, "wrong outcome")
        return
    require(app["method"] == "GET" and app["path"].split("?")[0] == peer.mount + path,
            "wrong intrinsic")
    require(json_query(app["query"]) == ({"limit": [limit]} if limit else {}), "wrong query")
    if mode == "denied":
        require(result.returncode == 4 and app["status"] == 403, "denial")
        require(parse(result.stdout, exact=True) == app["response"], "wrong Problem")
        return
    require(result.returncode == 0 and app["status"] == 200, "failed read")
    require(parse(result.stdout, exact=True) == expected, "JSON value drift")


def run(binary, mount):
    peer = Reads(mount, VERSION, 812)
    with TemporaryDirectory() as tmp, serve(peer) as base:
        peer.setup("empty", "show")
        require(invocation(binary, ["connect", base], tmp, tmp).returncode == 0, "connect")
        require(peer.events and not any(e["application"] for e in peer.events), "bad bootstrap")
        for mode in ("empty", "other", "denied", "paged", "duplicate", "interrupted", "incompatible"):
            for verb, limit in (("show", ""), ("list", "1"), ("list", "0")):
                peer.setup(mode, verb)
                route = "-/list?limit=" + limit if limit else peer.key
                args = ["--limit", limit] if limit else [peer.key]
                expected = None
                if mode in ("empty", "other", "paged"):
                    expected = reference(base, route)
                    wanted = peer.rows if limit == "0" else [peer.row] if limit else peer.row
                    require(expected == wanted, "wrong reference")
                    peer.events.clear()
                result = invocation(binary, JSON + [verb, *args], tmp, tmp)
                try:
                    verify(peer, result, route, expected)
                except ValueError as error:
                    raise ValueError((mount, mode, route, result.returncode, result.stderr,
                                      [x["path"] for x in peer.events], str(error))) from error
                print(mount, mode, route, "passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    binary = parser.parse_args().executable.resolve(strict=True)
    for prefix in ("/", "/v-bdp/"):
        run(binary, prefix)
