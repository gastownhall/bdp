"""Run ordinary saved clients against a disposable current-protocol peer."""

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

from .process import invocation, unique

VERSION = "0.2.3-rc.8.1.2"
PATHS = "bdp.cli.paths"
GENERATED = Path(__file__).resolve().parents[1] / "fixtures/rc812/specs/generated/combined"
AUTHORITIES = json.loads((GENERATED / "manifest.json").read_text())["authorities"]
MODEL = AUTHORITIES["model"]
CORE = AUTHORITIES["core"]
CAPS = dict(
    scope=dict(
        storageClasses=["durable"], revisionModel="versioned", idModel="permanent", provenance=True
    ),
    intrinsics=dict(show={}, list={}, types={}, operations={}, call={}),
    pages=dict(maxPageSize=100, minLifetimeSeconds=60),
)


def fixture(binding, address):
    """Independent expected words. No authored CLI hints on the primary case."""

    def operation(member, target, words, hints=None):
        scalar = dict(kind="scalar", of="string")
        body = dict(
            memberName=member,
            packageAuthority="urn:example:survey:1",
            definition=dict(id="definitions/survey", rev="v1"),
            safe=False,
            idempotent=True,
            about="Measure a sample.",
            signature=dict(
                parameters=[
                    dict(name="sampleName", type=scalar, required=True, about="Sample to measure.")
                ],
                success=scalar,
            ),
        )
        metadata = {PATHS: [dict(words=path, outside=path[0] != binding) for path in words]}
        if hints:
            metadata["extern.cli"] = hints
        return dict(
            type="Operation",
            authority=MODEL,
            storageClass="intrinsic",
            id=dict(id=target),
            body=body,
            metadata=metadata,
        )

    unresolved = operation("orphan", "sys/packages/" + binding + "/orphan", [[binding, "orphan"]])
    del unresolved["metadata"][PATHS]
    # Help must not depend on a scalar-only argument or return-value codec.
    duplicates = operation("duplicates", "actions/check", [[binding, "duplicates"]])
    duplicates["body"].update(
        about="Find repeated samples.",
        signature=dict(
            parameters=[
                dict(
                    name="fields",
                    required=True,
                    about="Field paths to compare.",
                    type=dict(
                        kind="array",
                        element=dict(kind="array", element=dict(kind="scalar", of="string")),
                    ),
                ),
                dict(
                    name="where",
                    required=False,
                    about="Choose samples.",
                    type=dict(
                        kind="type-ref",
                        id=dict(authority=AUTHORITIES["stdlib"], memberName="QueryExpr"),
                    ),
                ),
            ],
            success=dict(
                kind="array",
                element=dict(
                    kind="record",
                    open=False,
                    properties=[
                        dict(
                            name="members",
                            required=True,
                            type=dict(kind="array", element=dict(kind="ref")),
                        )
                    ],
                ),
            ),
        ),
    )
    return [
        unresolved,
        duplicates,
        operation("notes/audit/asOf", address, [[binding, "notes", "audit", "as-of"]]),
        operation(
            "measure",
            "actions/measure",
            [[binding, "size"], [binding, "weigh"], ["weigh-sample"]],
            dict(name="size", aliases=["weigh", "/weigh-sample"]),
        ),
        operation(
            "privateMeasure", "actions/private", [[binding, "private-measure"]], dict(hidden=True)
        ),
    ]


def search_operation(binding, address):
    """An unannotated safe search with optional inputs and structured results."""
    row = fixture(binding, address)[1]
    row.pop("metadata")
    row["id"] = dict(id=address + "-search")
    string = dict(kind="scalar", of="string")
    hit = dict(
        kind="record",
        open=False,
        properties=[
            dict(
                name="resource",
                type=dict(
                    kind="union",
                    options=[
                        dict(kind="ref"),
                        dict(kind="record", properties=[], open=True),
                    ],
                ),
                required=True,
            ),
            dict(name="score", type=dict(kind="scalar", of="number"), required=True),
            dict(name="snippet", type=string, required=False),
        ],
    )
    row["body"].update(
        memberName="search",
        safe=True,
        about="Search the passages.",
        signature=dict(
            parameters=[
                dict(name="text", type=string, required=True, about="Words to find."),
                dict(
                    name="where",
                    type=dict(
                        kind="type-ref",
                        id=dict(authority=AUTHORITIES["stdlib"], memberName="QueryExpr"),
                    ),
                    required=False,
                    about="Choose passages.",
                ),
                dict(
                    name="mode",
                    type=dict(
                        kind="union",
                        options=[dict(kind="literal", value=m) for m in ("lexical", "semantic")],
                    ),
                    required=False,
                    default="lexical",
                    about="Ranking mode.",
                ),
                dict(
                    name="select",
                    type=dict(kind="type-ref", id=dict(authority=CORE, memberName="selector")),
                    required=False,
                    about="Choose resource fields.",
                ),
                dict(
                    name="sort",
                    type=dict(
                        kind="array",
                        element=dict(
                            kind="json-type",
                            jsonSchema=dict(kind="inline", text='{"$ref":"#/$defs/core.SortKey"}'),
                        ),
                    ),
                    required=False,
                    about="Order the results.",
                ),
                dict(
                    name="limit",
                    type=dict(kind="scalar", of="integer"),
                    required=False,
                    about="Maximum hits.",
                ),
            ],
            success=dict(
                kind="record",
                open=False,
                properties=[
                    dict(name="hits", type=dict(kind="array", element=hit), required=True),
                    dict(name="more", type=dict(kind="scalar", of="bool"), required=True),
                ],
            ),
        ),
    )
    return row


def search_result(token):
    return dict(
        hits=[dict(resource=dict(id="passages/" + token), score=0.75, snippet="ATL")],
        more=True,
    )


def inventory(binding, address, label):
    """Change placement between processes while keeping the saved service."""
    if label.startswith("auto-search"):
        return [search_operation(binding, address)]
    if label.startswith("auto-"):
        # No service CLI metadata. Neither the binding nor the caller's address
        # can be recovered by splitting an installed ID.
        rows = fixture(binding, address)[1:]
        for row in rows:
            del row["metadata"][PATHS]
            if not row["metadata"]:
                del row["metadata"]
        if label == "auto-default":
            return rows[:2]  # Neither Operation nor Package has any CLI metadata.
        if label == "auto-empty":
            rows[1]["metadata"] = {PATHS: []}
        return rows
    if label.startswith("rebound"):
        return fixture(binding + "new", address + "new")[1:]
    rows = fixture(binding, address)
    if label.startswith("unresolved"):
        return rows
    if label.startswith("contradiction"):
        # An unchanged installed identity is advertised at two different paths.
        rows[2]["id"]["rev"] = "r1"
        conflicting = fixture(binding, address)[2]
        conflicting["id"]["rev"] = "r1"
        conflicting["metadata"][PATHS][0]["words"][-1] = "conflict"
        rows.append(conflicting)
    if label.startswith("collision"):
        rival = fixture(binding + "rival", "unused")[3]
        rival["body"].update(
            packageAuthority="urn:example:rival:1",
            definition=dict(id="definitions/rival", rev="v1"),
        )
        rival["id"]["id"] = "actions/rival"
        rows.append(rival)
        if label == "collision-reversed":
            return rows[:0:-1]
    return rows[1:]


def package(binding, rows, label):
    members = {r["body"]["memberName"]: dict(id=r["id"]["id"]) for r in rows}
    if label == "auto-wrong-id":
        members["notes/audit/asOf"]["id"] = "actions/other"
    return dict(
        id=dict(id="bindings/local"),
        authority=MODEL,
        type="Package",
        storageClass="intrinsic",
        body=dict(
            name=binding + ("changed" if label.startswith("auto-rebind") else "local"),
            definition=dict(id="definitions/survey", rev="v0" if label == "auto-pin" else "v1"),
            version="1.0.0",
            imports={},
            members=members,
            packageAuthority="urn:example:unrelated"
            if label == "auto-authority"
            else "urn:example:survey:1",
        ),
    )


def search_query(query):
    """Decode only the two input types in the safe search probes."""
    try:
        fields = parse_qs(query, keep_blank_values=True, strict_parsing=True, errors="strict")
        if any(len(v) != 1 for v in fields.values()):
            return None
        if fields.pop("bdp-format", ["json"]) != ["json"]:
            return None
        if set(fields) == {"bdp-args"}:
            return json.loads(fields["bdp-args"][0], object_pairs_hook=unique)
        args = {k: v[0] for k, v in fields.items()}
        if "limit" in args:
            args["limit"] = json.loads(args["limit"])
            if type(args["limit"]) is not int:
                return None
        return args
    except ValueError:
        return None


def peer(binding, address, result, version, mount, events):
    class Handler(BaseHTTPRequestHandler):
        timeout = 4
        label = "connect"

        def log_message(self, *args):
            pass

        def handle_request(self):
            from .contract import paired
            rows = paired(inventory(binding, address, self.label), version)
            points = {r["id"]["id"]: r for r in rows}
            packages = []
            if self.label.startswith("auto-"):
                packages.append(paired(package(binding, rows, self.label), version))
                points["bindings/local"] = packages[0]
            path = urlsplit(self.path)
            route = path.path.removeprefix(mount) if path.path.startswith(mount) else None
            event = dict(
                method=self.command,
                path=self.path,
                accept=self.headers.get_all("Accept", []),
                version=self.headers.get_all("BDP-Version", []),
                status=404,
                kind="unexpected",
            )
            events.append(event)
            status, body, page = 404, None, False
            search_get = (
                self.command == "GET"
                and self.label.startswith("auto-search")
                and route == address + "-search/-/call"
            )
            if search_get:
                event["kind"] = "application"
                if self.headers.get_all("Content-Length", []) in (
                    [],
                    ["0"],
                ) and not self.headers.get_all("Transfer-Encoding"):
                    status = 200
                    event["correlation"] = str(uuid4())
                    body = dict(kind="success", value=search_result(result))
                    event["outcome"] = body
            elif self.command == "GET" and route is not None:
                if route == "":
                    body = dict(version=version, about="Sample service.")
                elif route == "-/capabilities":
                    body = CAPS
                elif route in ("-/types", "-/operations") or (
                    route == "-/list" and parse_qs(path.query).get("includeSystem") == ["true"]
                ):
                    items = rows if route == "-/operations" else []
                    if route == "-/list" and parse_qs(path.query).get("type") == ["Package"]:
                        items = packages
                    page = (
                        "bdp=page" in self.headers.get("Accept", "")
                        or "bdp-format=page" in path.query
                    )
                    body = dict(items=items) if page else items
                elif route in points:
                    body = points[route]
                if body is not None:
                    status, event["kind"] = 200, "discovery"
            elif self.command == "POST":
                event["kind"] = "application"
                try:
                    length = int(self.headers.get("Content-Length", "-1"))
                    if 0 < length <= 65536:
                        event["body"] = json.loads(
                            self.rfile.read(length), object_pairs_hook=unique
                        )
                except (ValueError, UnicodeError):
                    pass
                if route and route.removesuffix("/-/call") in points and route.endswith("/-/call"):
                    call = str(uuid4())
                    status = 200
                    value = (
                        search_result(result) if self.label.startswith("auto-search") else result
                    )
                    body = dict(
                        callId=call,
                        cause=call,
                        outcome=dict(kind="success", value=value),
                    )
                    event["reply"] = body
            if status != 200:
                body = dict(
                    type="tag:bdp.dev,2026:problem/not-found",
                    title="Not found",
                    code="not-found",
                    status=status,
                    retry="never",
                )
            event["status"] = status
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("BDP-Version", version)
            if "correlation" in event:
                self.send_header("BDP-Call-Id", json.dumps(event["correlation"]))
                self.send_header("BDP-Cause", json.dumps(event["correlation"]))
            self.send_header("Vary", "Accept, BDP-Version")
            media = "application/json" if status == 200 else "application/problem+json"
            self.send_header("Content-Type", media + (";bdp=page" if page else ""))
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = handle_request

    return Handler


def cases(binding, address):
    leaf = [binding, "notes", "audit", "as-of"]
    yield "root", ["--help"], [binding, "weigh-sample"], ["as-of", "duplicates"], None
    yield (
        "branch",
        [binding, "--help"],
        ["duplicates", "notes", "size", "weigh"],
        ["private-measure", "as-of", "orphan"],
        None,
    )
    yield "module", [binding, "notes", "--help"], ["audit"], ["as-of"], None
    yield "nested", leaf[:-1] + ["--help"], ["as-of"], [], None
    yield "leaf", leaf + ["--help"], ["--sample-name"], [], None
    yield ("structured", [binding, "duplicates", "--help"], ["--fields", "--where"], [], None)
    yield "missing", leaf, [], [], None
    for label, words, target in [
        ("default", leaf, address),
        ("override", [binding, "size"], "actions/measure"),
        ("alias", [binding, "weigh"], "actions/measure"),
        ("absolute", ["weigh-sample"], "actions/measure"),
    ]:
        yield (
            label,
            ["--output-format", "json", *words, "--sample-name", "rose quartz"],
            [],
            [],
            target,
        )

    yield ("unresolved", [binding, "orphan", "--sample-name", "rose quartz"], [], [], None)
    flags = ["--output-format", "json"]
    sample = ["--sample-name", "rose quartz"]
    local = binding + "local"
    auto = [local, *leaf[1:]]
    yield "auto-root", ["--help"], [local, "weigh-sample"], [binding, "as-of"], None
    yield (
        "auto-tree",
        [local, "--help"],
        ["notes", "duplicates", "size", "weigh"],
        ["measure", "private-measure", "as-of"],
        None,
    )
    yield "auto-module", auto[:-1] + ["--help"], ["as-of"], [], None
    yield (
        "auto-structured",
        [local, "duplicates", "--help"],
        ["--fields", "--where"],
        [],
        None,
    )
    search = [local, "search"]
    yield (
        "auto-search-help",
        search + ["--help"],
        ["--text", "--where", "--limit"],
        [],
        None,
    )
    yield "auto-search-missing", search, [], [], None
    yield "auto-search", search + ["--text", "ATL"], [], [], address + "-search"
    yield (
        "auto-search-limit",
        flags + search + ["--text", "ATL", "--limit", "5"],
        [],
        [],
        address + "-search",
    )
    yield "auto-default", flags + auto + sample, [], [], address
    yield "auto-alias", flags + [local, "weigh"] + sample, [], [], "actions/measure"
    yield ("auto-rebind", flags + [binding + "changed", *leaf[1:]] + sample, [], [], address)
    for label in ("auto-empty", "auto-rebind-old", "auto-pin", "auto-authority", "auto-wrong-id"):
        yield label, flags + auto + sample, [], [], None
    yield ("unresolved-help", [binding, "--help"], ["duplicates", "notes"], ["orphan"], None)
    yield "contradiction", flags + leaf + sample, [], [], None
    yield "contradiction-alt", flags + leaf[:-1] + ["conflict"] + sample, [], [], None
    yield (
        "contradiction-others",
        [binding, "--help"],
        ["duplicates", "size", "weigh"],
        ["notes"],
        None,
    )
    yield ("contradiction-kept", flags + [binding, "size"] + sample, [], [], "actions/measure")
    yield ("collision-help", ["--help"], [binding, binding + "rival"], ["weigh-sample"], None)
    for label in ("collision", "collision-reversed"):
        yield label, flags + ["weigh-sample"] + sample, [], [], None
    yield ("collision-qualified", flags + [binding, "size"] + sample, [], [], "actions/measure")
    yield "rebound-help", ["--help"], [binding + "new"], [binding], None
    yield "rebound-old", flags + leaf + sample, [], [], None
    yield ("rebound", flags + [binding + "new", *leaf[1:]] + sample, [], [], address + "new")


def grade(case, observation, mount, version, result):
    label, _, expected, absent, target = case
    problems = []
    requests = observation["requests"]
    refusals = {
        "auto-empty",
        "auto-pin",
        "auto-authority",
        "auto-wrong-id",
        "auto-rebind-old",
        "unresolved",
        "contradiction",
        "contradiction-alt",
        "collision",
        "collision-reversed",
        "rebound-old",
    }
    allowed = (
        (1, 3, 5)
        if label in refusals
        else (1,)
        if label in ("missing", "auto-search-missing")
        else (0,)
    )
    if label.startswith("auto-"):
        discovery = [urlsplit(r["path"]) for r in requests if r["method"] == "GET"]
        if not any(u.path == mount + "-/operations" for u in discovery) or not any(
            u.path == mount + "-/list"
            and parse_qs(u.query).get("type") == ["Package"]
            and parse_qs(u.query).get("includeSystem") == ["true"]
            for u in discovery
        ):
            problems.append("missing binding discovery")
    if observation["exit"] not in allowed:
        problems.append("exit")
    apps = [r for r in requests if r["kind"] == "application"]
    for req in requests:
        if req["kind"] == "unexpected" or req["status"] != 200:
            problems.append("unexpected request")
        if req["version"] != [version] and not (req["path"] == mount and not req["version"]):
            problems.append("version")
    if not target:
        if apps:
            problems.append("application traffic during help or refusal")
        text = observation["stdout"]
        if label == "leaf" and (
            "Measure a sample." not in text or "Sample to measure." not in text
        ):
            problems.append("operation and parameter help")
        if label in ("structured", "auto-structured") and any(
            phrase not in text
            for phrase in ("Find repeated samples.", "Field paths to compare.", "Choose samples.")
        ):
            problems.append("structured operation and parameter help")
        # Count entries rather than mentions in examples, descriptions or usage.
        prefix = case[1][:-1]
        for word in expected + absent:
            if label in ("leaf", "structured", "auto-structured", "auto-search-help"):
                if word not in text:
                    problems.append("help " + word)
                continue
            path = r"\s+".join(map(re.escape, [*prefix, word]))
            pattern = (
                r"^\s*(?:[-*]\s+)?(?:(?:bdp?|\S+/bdp?)\s+)?(?:"
                + path
                + "|"
                + re.escape(word)
                + r")(?=\s|$|:)"
            )
            count = sum(bool(re.match(pattern, line)) for line in text.splitlines())
            if count != int(word in expected):
                problems.append("listing count " + word)
    else:
        arguments = {"sampleName": "rose quartz"}
        search = label in ("auto-search", "auto-search-limit")
        if search:
            arguments = {"text": "ATL"}
            if label == "auto-search-limit":
                arguments["limit"] = 5
            result = search_result(result)
        error = "single bound Call" if search else "single bound POST"
        if len(apps) != 1:
            return problems + [error]
        app = apps[0]
        route = mount + target + "/-/call"
        outcome = dict(kind="success", value=result)
        if search and app["method"] == "GET":
            path, _, query = app["path"].partition("?")
            if path != route or not app.get("correlation"):
                problems.append(error)
            if search_query(query) != arguments:
                problems.append("arguments")
            expected_reply = app.get("outcome")
            if expected_reply != outcome:
                problems.append("outcome")
        else:
            if app["method"] != "POST" or app["path"] != route:
                problems.append(error)
            body = app.get("body")
            if not isinstance(body, dict) or body.get("arguments") != arguments:
                problems.append("arguments")
            elif (label != "auto-search" or "outputFormat" in body) and body.get(
                "outputFormat"
            ) != "json":
                problems.append("explicit JSON")
            expected_reply = app.get("reply")
            if not isinstance(expected_reply, dict) or expected_reply.get("outcome") != outcome:
                problems.append("outcome")
        if app["accept"] != ["application/json"] and not (
            label == "auto-search" and app["accept"] in ([], ["*/*"])
        ):
            problems.append("JSON Accept")
        try:
            reply = json.loads(observation["stdout"], object_pairs_hook=unique)
            if json.dumps(reply, sort_keys=True) != json.dumps(expected_reply, sort_keys=True):
                problems.append("outcome")
        except ValueError:
            problems.append("JSON Reply")
    return problems


def run(binary, mount, version=VERSION, invoke=invocation, *, seed=None, only=None):
    key = hashlib.sha256(str(seed).encode()).hexdigest() if seed is not None else uuid4().hex
    binding = "survey" + key[:8]
    address = "actions/" + key[8:20]
    result = "measured-" + key[20:]
    events, observations = [], {}
    handler = peer(binding, address, result, version, mount, events)
    with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), handler) as server:
        base = f"http://127.0.0.1:{server.server_port}{mount}"
        home = Path(tmp) / "home"
        work = Path(tmp) / "work"
        home.mkdir()
        work.mkdir()
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            for case in [("connect", ["connect", base], [], [], None), *cases(binding, address)]:
                label, argv = case[:2]
                if only and label not in ("connect", only):
                    continue
                handler.label = label
                start = len(events)
                try:
                    proc = invoke(str(binary), argv, home, work)
                    row = dict(exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
                except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
                    row = dict(exit=None, stdout="", stderr=str(exc))
                row.update(argv=argv, requests=events[start:])
                row["errors"] = grade(case, row, mount, version, result)
                observations[label] = row
                if label == "connect" and row["errors"]:
                    break
        finally:
            server.shutdown()
            worker.join()
    if not any(
        r["path"] == mount and r["method"] == "GET" for r in observations["connect"]["requests"]
    ):
        observations["connect"]["errors"].append("missing bootstrap")
    errors = [key for key, row in observations.items() if row["errors"]]
    if only not in ("connect","unresolved") and not any(
        urlsplit(r["path"]).path == mount + "-/operations" and r["method"] == "GET"
        for label, row in observations.items()
        if label != "unresolved"
        for r in row["requests"]
    ):
        errors.append("missing Operations discovery")
    from .contract import paired
    report = dict(
        base=base,
        version=version,
        binding=binding,
        operations=fixture(binding, address)[1:],
        search=search_operation(binding, address),
        automatic=inventory(binding, address, "auto-tree"),
        binding_records={
            label: package(binding, inventory(binding, address, label), label)
            for label in observations
            if label.startswith("auto-")
        },
        negative=fixture(binding, address)[0],
        contradictory=inventory(binding, address, "contradiction"),
        collision=inventory(binding, address, "collision"),
        rebound=inventory(binding, address, "rebound"),
        observations=observations,
        failures=errors,
    )
    for field in ("operations", "search", "automatic", "binding_records", "negative",
                  "contradictory", "collision", "rebound"):
        report[field] = paired(report[field], version)
    return report


def provider(base, mount, version=VERSION, expected=None):
    """Inspect the controlled playtest services, never an arbitrary public URL."""
    url = urlsplit(base)
    if not url.port or base != f"http://127.0.0.1:{url.port}{mount}":
        raise ValueError("expected an exact loopback playtest URL")
    checks = []

    def read(route):
        connection = HTTPConnection("127.0.0.1", url.port, timeout=10)
        try:
            connection.request(
                "GET", mount + route, headers={"Accept": "application/json", "BDP-Version": version}
            )
            response = connection.getresponse()
            raw = response.read(8_388_609)
            checks.append(
                dict(route=route, status=response.status, sha256=hashlib.sha256(raw).hexdigest())
            )
            if (
                response.status != 200
                or len(raw) > 8_388_608
                or response.headers.get_all("BDP-Version") != [version]
                or response.headers.get_content_type() != "application/json"
                or response.headers.get_param("bdp") is not None
            ):
                raise ValueError("invalid discovery response")
            return json.loads(raw, object_pairs_hook=unique)
        finally:
            connection.close()

    def point(identifier):
        segments = identifier.split("/")
        if any(s in ("", ".", "..", "-") for s in segments):
            raise ValueError("invalid installed ID")
        return read("/".join(quote(s, safe="") for s in segments))

    outcome = dict(base=base, requests=checks)
    try:
        rows = read("-/operations")
        bindings = []
        if any(PATHS not in r.get("metadata", {}) for r in rows):
            bindings = read("-/list?includeSystem=true&type=Package")
        outcome.update(check_paths(rows, point, expected, bindings))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as err:
        outcome.update(status="FAIL", detail=str(err))
    return outcome


def inferred(row, bindings):
    """Derive paths from ordinary visible Model data in the controlled installation."""
    op = row["body"]
    pin = op.get("definition")
    if not isinstance(pin, dict) or any(
        not isinstance(pin.get(k), str) or not pin[k].strip() for k in ("id", "rev")
    ):
        raise ValueError("need pinned definition ID and revision")
    matches = [
        p
        for p in bindings
        if p["type"] == "Package"
        and p["authority"] == MODEL
        and p["body"]["packageAuthority"] == op["packageAuthority"]
        and p["body"]["definition"] == op["definition"]
        and p["body"]["members"].get(op["memberName"], {}).get("id") == row["id"]["id"]
    ]
    if len(matches) != 1:
        raise ValueError("no unique visible package binding")
    package = matches[0]
    package_hints = package.get("metadata", {}).get("extern.cli", {})
    root = [package["body"]["name"]]
    if "mount" in package_hints:
        mount = package_hints["mount"]
        if not isinstance(mount, str) or not mount.startswith("/"):
            raise ValueError("expected absolute package mount")
        root = [] if mount == "/" else mount[1:].split("/")
    hints = row.get("metadata", {}).get("extern.cli", {})
    relative = [
        re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", word).lower() for word in op["memberName"].split("/")
    ]
    primary = hints["name"].split(" ") if "name" in hints else relative
    spellings = [root + primary]
    for alias in hints.get("aliases", []):
        spellings.append(
            ([] if alias.startswith("/") else root) + alias.removeprefix("/").split("/")
        )
    return [dict(words=words, outside=words[: len(root)] != root) for words in spellings]


def check_paths(rows, point, expected=None, bindings=()):
    """A domain fixture is needed to qualify a provider beyond Core."""
    if not isinstance(rows, list):
        raise ValueError("expected Operations array")
    seen, domains, installed = set(), [], {}
    for row in rows:
        identifier = row["id"]["id"]
        if (
            not identifier
            or identifier in seen
            or row["type"] != "Operation"
            or row["authority"] != MODEL
        ):
            raise ValueError("invalid or repeated operation")
        seen.add(identifier)
        hints = row.get("metadata", {}).get("extern.cli", {})
        if "modeOf" in hints:
            continue
        metadata = row.get("metadata", {})
        paths = metadata[PATHS] if PATHS in metadata else inferred(row, bindings)
        if not isinstance(paths, list) or not paths:
            raise ValueError(f"{identifier}: invalid {PATHS}")
        for placement in paths:
            words = placement["words"]
            if (
                set(placement) != {"words", "outside"}
                or type(placement["outside"]) is not bool
                or not isinstance(words, list)
                or not words
                or any(
                    not isinstance(w, str) or not w or w == "-" or re.search(r"[\s/]", w)
                    for w in words
                )
            ):
                raise ValueError(f"{identifier}: malformed placement")
        whole = point(identifier)
        if json.dumps(whole, sort_keys=True) != json.dumps(row, sort_keys=True):
            raise ValueError(f"{identifier}: index and whole disagree")
        authority = row["body"].get("packageAuthority")
        if isinstance(authority, str) and authority and authority != CORE:
            installed[identifier] = dict(
                authority=authority, member=row["body"]["memberName"], hints=hints, paths=paths
            )
            if not hints.get("hidden"):
                domains.append(identifier)
    if expected is not None and json.dumps(installed, sort_keys=True) != json.dumps(
        expected, sort_keys=True
    ):
        raise ValueError("domain placement differs from independent installation plan")
    reason = ""
    if not domains:
        reason = "no visible domain command installed"
    elif not expected:
        reason = "no independent domain installation plan"
    return dict(
        status="BLOCKED" if reason else "PASS",
        installed=installed,
        expected=expected,
        domains=domains,
        count=len(seen),
        detail=reason,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bd", "bdp", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument(
        "--ready", type=Path, required=True, help="live PG, PG_M, DOLT, DOLT_M loopback addresses"
    )
    parser.add_argument("--expect", type=Path, help="independent domain installation plans by role")
    args = parser.parse_args()
    plans = json.loads(args.expect.read_text(), object_pairs_hook=unique) if args.expect else {}
    args.out.mkdir(mode=0o700, parents=True, exist_ok=False)
    failed = False
    for name in ("bd", "bdp"):
        binary = getattr(args, name).resolve(strict=True)
        with binary.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        for scope, mount in (("root", "/"), ("mounted", "/v-bdp/")):
            report = run(binary, mount)
            with binary.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    raise ValueError("candidate binary changed during testing")
            report.update(binary=str(binary), sha256=digest)
            (args.out / f"{name}-{scope}.json").write_text(json.dumps(report, indent=2))
            failed |= bool(report["failures"])
            print(name, mount, report["failures"] or "PASS")
    services = json.loads(args.ready.read_text(), object_pairs_hook=unique)
    if set(services) != {"PG", "PG_M", "DOLT", "DOLT_M"} or len(set(services.values())) != 4:
        parser.error("expected four distinct service targets")
    blocked = False
    for role in ("PG", "PG_M", "DOLT", "DOLT_M"):
        report = provider(
            services[role], "/v-bdp/" if role.endswith("_M") else "/", expected=plans.get(role)
        )
        (args.out / f"{role}.json").write_text(json.dumps(report, indent=2))
        print(role, report["status"], report["detail"])
        failed |= report["status"] == "FAIL"
        blocked |= report["status"] == "BLOCKED"
    return 1 if failed else 2 if blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
