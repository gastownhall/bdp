"""Independent loopback-only five-operation smoke and regression checks."""

import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode
from uuid import uuid4

from jsonschema import Draft202012Validator

from .corpus import Runner
from .frozen import ROOT, canonical, digest
from .joined import AUTHORITY, BUILD, verify
from .service_cases import decode, require
from .service_smoke import HOST, launch

SHA = "a1b6ef67067fa35f955f3d66c8dd83239190e94fa2fc67fb637bd638fd20abb8"
SOURCE = "16f85a8c81660956e5c4ff94c9ed6befecb2a027"
BASE = "/v-bdp/"
CORE = BASE + "sys/packages/core/"


def relay(stack, port, events, responses=None):
    class Capture(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def forward(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            conn = http.client.HTTPConnection(HOST, port, timeout=15)
            try:
                conn.request(self.command, self.path, body, dict(self.headers))
                reply = conn.getresponse()
                data = reply.read()
                if responses is not None:
                    responses.append((self.path, data))
                events.append(
                    (
                        self.command,
                        self.path,
                        reply.status,
                        decode(body).get("arguments") if body else None,
                    )
                )
                self.send_response(reply.status)
                for key, value in reply.getheaders():
                    if key.lower() not in (
                        "connection",
                        "transfer-encoding",
                        "content-length",
                        "date",
                        "server",
                    ):
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            finally:
                conn.close()

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = forward

    server = stack.enter_context(ThreadingHTTPServer((HOST, 0), Capture))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    return f"http://{HOST}:{server.server_port}"


def compare(report, previous):
    require(
        report["build"] == previous["build"]
        and report["manifest"] == previous["manifest"],
        "different contract",
    )
    require(
        report["checks"].keys() == previous["checks"].keys(), "check inventory drift"
    )
    require(report["cli"].keys() == set(previous["cli"]), "CLI inventory drift")
    return {
        "original": previous["binary"],
        "protocol": {
            k: report["checks"][k] for k in ["capabilities.body", "protocol.list"]
        },
        "regressions": [
            k
            for k, v in previous["checks"].items()
            if v is True and report["checks"][k] is not True
        ],
    }


@contextmanager
def disposable(binary, *, issue_snapshot=False):
    with ExitStack() as s:
        root = Path(s.enter_context(tempfile.TemporaryDirectory()))
        s.callback(
            time.sleep, 2
        )  # Dolt can finish writing its private config after shutdown.
        for name in ["sql", "home", "service", "client", "user"]:
            (root / name).mkdir()
        env = {
            "HOME": str(root / "home"),
            "PATH": os.environ["PATH"],
            "BD_DISABLE_METRICS": "1",
            "BD_DISABLE_EVENT_FLUSH": "1",
            "BD_EXPERIMENTAL_CORE_WRITES": "1",
            "DOLT_CLI_DISABLE_METRICS": "1",
        }
        db = s.enter_context(
            launch(
                [shutil.which("dolt"), "sql-server", "--host", HOST, "--port"],
                root / "sql",
                env,
                verify=issue_snapshot,
            )
        )
        subprocess.run(
            [
                binary,
                "init",
                "--server",
                "--external",
                "--server-host",
                HOST,
                "--server-port",
                str(db),
                "--prefix",
                "demo",
                "--quiet",
                "--non-interactive",
                "--skip-hooks",
                "--skip-agents",
            ],
            cwd=root / "service",
            env=env,
            check=True,
            timeout=120,
            stdout=sys.stderr,
        )
        server = env.copy()
        if issue_snapshot:
            snapshot = os.environ.get("V3_ISSUE_SNAPSHOT")
            sha = os.environ.get("V3_ISSUE_SHA256")
            if snapshot or sha:
                if not snapshot or not sha:
                    raise ValueError("set both V3_ISSUE_SNAPSHOT and V3_ISSUE_SHA256")
                root_path = Path(snapshot).resolve()
                if (
                    hashlib.sha256(
                        (root_path / "manifest.json").read_bytes()
                    ).hexdigest()
                    != sha
                ):
                    raise ValueError("wrong Issue snapshot")
                env.update(
                    BD_EXPERIMENTAL_GENERIC_SHA256=sha,
                    BD_EXPERIMENTAL_GENERIC_SNAPSHOT=str(root_path),
                )
                server.update(env, BD_EXPERIMENTAL_GENERIC_INDEX="1")
            server.update(
                BD_EXPERIMENTAL_GENERIC_SNAPSHOT=env.get(
                    "BD_EXPERIMENTAL_GENERIC_SNAPSHOT", "builtin:rc7"
                ),
                BD_EXPERIMENTAL_GENERIC_MODE="provision",
            )
        port = s.enter_context(
            launch(
                [binary, "serve", "--protocol", "bdp", "--addr"],
                root / "service",
                server,
                verify=issue_snapshot,
            )
        )
        yield s, root, env, port


def run(binary, folder, source=SOURCE, sha=SHA):
    folder = Path(folder)
    report = verify(folder)
    require(
        re.fullmatch("[a-f0-9]{40}", source) and re.fullmatch("[a-f0-9]{64}", sha),
        "full pins required",
    )
    require((sha == SHA) == (source == SOURCE), "mixed original and replacement pins")
    require(digest(Path(binary).read_bytes()) == sha, "wrong executable")
    report.update(runtime="diagnostic", binary=sha, beads=source, checks={}, cli={})
    schema = decode((folder / "split.schema.json").read_bytes())
    ops = decode((folder / "operations.json").read_bytes())
    checks = report["checks"]

    def check(key, ok, detail=None):
        require(key not in checks, "duplicate check")
        checks[key] = True if ok else {"error": detail or "mismatch"}

    def validate(key, kind, data):
        validator = Draft202012Validator(
            {"$defs": schema["$defs"], "$ref": "#/$defs/" + kind}
        )
        err = next(validator.iter_errors(data), None)
        check(
            key,
            err is None,
            [list(err.absolute_path), err.validator, err.message[:120]]
            if err
            else None,
        )

    with disposable(binary) as (s, root, env, port):
        get = Runner(port, SimpleNamespace(calls=[])).exchange

        def post(path, args):
            return get(
                path + "/-/call",
                "POST",
                {
                    "arguments": args,
                    "idempotencyKey": uuid4().hex,
                    "provenance": {"principals": [{"id": "urn:v3:runner"}]},
                },
            )

        status, desc = get(BASE)
        check("discovery", status == 200 and desc["version"] == "0.2.3")
        report["advertised"] = desc["revision"]
        validate("descriptor", "ServiceDescriptor", desc)
        status, caps = get(BASE + "sys/capabilities")
        check(
            "capabilities.identity",
            status == 200
            and caps["authority"] == AUTHORITY
            and caps["type"] == "capabilities",
        )
        report["capabilityKeys"] = sorted(caps["body"])
        validate("capabilities.body", "Capabilities", caps["body"])
        status, walk = get(BASE + "-/list?limit=2")
        report["intrinsicList"] = [
            status,
            walk.get("code") if isinstance(walk, dict) else None,
        ]
        check(
            "protocol.list",
            status == 200 and isinstance(walk, list) and len(walk) <= 2,
            report["intrinsicList"],
        )
        status, reply = post(BASE + "sys/packages/stdlib/reflect", {})
        members = reply["outcome"]["value"]
        check(
            "inventory",
            status == 200
            and sorted(m["id"]["id"] for m in members)
            == sorted("sys/packages/" + op for op in ops),
        )
        for m in members:
            ident = m["id"]["id"]
            name = ident.split("/")[-1]
            body = m["body"]
            status, item = get(BASE + ident)
            check(name + ".get", status == 200 and item == m)
            check(
                name + ".identity",
                body["memberName"] == name
                and body["packageAuthority"] == AUTHORITY
                and m["id"].get("rev") == BUILD,
            )
            validate(name + ".descriptor", "Operation", body)
            check(
                name + ".parameters",
                [(p["name"], p["required"]) for p in body["signature"]["parameters"]]
                == [
                    (p["name"], p["required"])
                    for p in ops["core/" + name]["parameters"]
                ],
            )
            check(
                name + ".limits",
                (
                    body.get("limitsFor") == "0.2.3"
                    and body.get("limits") == {"maxLimit": 1000}
                )
                if name == "list"
                else "limitsFor" not in body and "limits" not in body,
            )

        def success(label, op, args):
            validate(label + ".args", "Args_" + op, args)
            status, reply = post(CORE + op, args)
            validate(label + ".reply", "Reply", reply)
            outcome = reply.get("outcome", {})
            require(
                status == 200 and outcome.get("kind") == "success", str(reply)[:280]
            )
            value = outcome["value"]
            validate(label + ".value", "Success_" + op, value)
            return value

        def refuse(label, op, args, expected):
            status, body = post(CORE + op, args)
            problem = body.get("outcome", {}).get("problem", body)
            report.setdefault("refusals", {})[label] = [
                status,
                problem.get("code"),
                body.get("outcome", {}).get("kind"),
            ]
            check(
                label,
                status == expected
                and problem.get("code")
                == (
                    "invalid-parameter"
                    if expected == 400
                    else "capability-not-supported"
                )
                and (label.startswith("bound.") or "outcome" not in body),
            )

        for title in ["Zulu", "Alpha", "Bravo"]:
            value = success(
                "seed." + title,
                "create",
                {"type": "issue/task", "body": {"title": title}},
            )
            rid = value["id"]["id"]
            status, item = get(BASE + rid)
            check("read." + title, status == 200 and item["body"]["title"] == title)
            validate("show." + title, "Success_show", item)
        target = {"id": rid}
        refuse("show.call", "show", {"target": target}, 405)
        selector = {"include": ["/body/title"]}
        status, selected = get(
            BASE + rid + "?" + urlencode({"select": canonical(selector)})
        )
        check(
            "show.select",
            status == 200
            and selected
            == {"id": target, "type": "issue/task", "body": {"title": "Bravo"}},
        )
        cond = {
            "kind": "compare",
            "field": ["body", "title"],
            "op": "ne",
            "value": "Alpha",
        }
        query = {
            "where": [cond, {"kind": "has", "field": ["body", "title"]}],
            "sort": [{"field": ["body", "title"]}],
            "select": selector,
        }
        for key, limit, titles in [
            ("all", None, ["Bravo", "Zulu"]),
            ("zero", 0, ["Bravo", "Zulu"]),
            ("one", 1, ["Bravo"]),
        ]:
            results = success(
                "list." + key,
                "list",
                query if limit is None else {**query, "limit": limit},
            )
            check(
                "order." + key,
                [v["body"] for v in results] == [{"title": t} for t in titles],
            )
        for limit in (-1, 1001):
            refuse("bound." + str(limit), "list", {"limit": limit}, 400)
        for label, invalid in [
            ("mixed", {"scope": None}),
            ("fraction", {"limit": 1.5}),
            ("null", {"limit": None}),
        ]:
            refuse("list." + label, "list", invalid, 400)
        check(
            "list.empty",
            success(
                "nohits", "list", {"where": [{**cond, "op": "eq", "value": "Nobody"}]}
            )
            == [],
        )
        edit = {
            "target": target,
            "body": {"kind": "merge", "value": {"title": "Updated"}},
        }
        success("update", "update", edit)
        status, current = get(BASE + rid)
        check("updated", status == 200 and current["body"]["title"] == "Updated")
        status, error = post(
            CORE + "update",
            {
                **edit,
                "body": {"kind": "merge", "value": {"title": "wrong"}},
                "precondition": [{**cond, "op": "eq", "value": "Bravo"}],
            },
        )
        report["guard"] = [
            status,
            error.get("outcome", {}).get("problem", error).get("code"),
        ]
        check("guard", report["guard"] == [412, "precondition-failed"])
        check("guard.unchanged", get(BASE + rid) == (200, current))
        for key, extra in [
            ("pinned", {"target": {**target, "rev": "unversioned"}}),
            ("revision", {"ifRevision": "unversioned"}),
        ]:
            code, reply = post(
                CORE + "update",
                {
                    **edit,
                    **extra,
                    "body": {"kind": "merge", "value": {"title": "wrong"}},
                },
            )
            check(
                "reject." + key,
                400 <= code < 500 and get(BASE + rid) == (200, current),
                code,
            )
        for preview in [True, False]:
            result = success(
                "delete." + str(preview),
                "delete",
                {"target": target, "dryRun": preview, "cascade": False},
            )
            check(
                "receipt." + str(preview),
                result
                == {"affected": [target], "dryRun": preview, "cascadeRequired": False},
            )
            check(
                "effects." + str(preview),
                get(BASE + rid) == (200, current)
                if preview
                else get(BASE + rid)[0] == 404,
            )
        events = []
        url = relay(s, port, events)

        def cli(*args):
            return subprocess.run(
                [binary, *args],
                cwd=root / "client",
                env={**env, "HOME": str(root / "user")},
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
            )

        require(
            cli("connect", url, "--protocol", "bdp").returncode == 0, "connect failed"
        )
        for surface, prefix in [
            ("native", []),
            ("package", ["package", "core"]),
            ("reflected", ["reflected"]),
        ]:
            native = not prefix

            def invoke(label, op, *args, prefix=prefix, surface=surface):
                events.clear()
                r = cli(*prefix, op, *args, "--json")
                key = surface + "." + label
                trace = [
                    e
                    for e in events
                    if e[1].startswith(
                        (CORE, BASE + "demo-", "/sys/packages/core/", "/demo-")
                    )
                    or e[1].endswith("/-/call")
                    and not e[1].endswith("/stdlib/reflect/-/call")
                ]
                report["cli"][key] = {"exit": r.returncode, "trace": trace}
                if r.returncode:
                    report["cli"][key]["stderr"] = r.stderr[:220]
                expected = (
                    ("GET", BASE + args[0])
                    if op == "show"
                    else ("POST", CORE + op + "/-/call")
                )
                check(
                    key,
                    r.returncode == 0
                    and [
                        (m, BASE + path.split("?")[0].removeprefix(BASE).lstrip("/"))
                        for m, path, _, _ in trace
                    ]
                    == [expected]
                    and trace[0][2] == 200,
                )
                if op == "delete":
                    check(
                        key + ".consent",
                        len(trace) == 1
                        and (trace[0][3] or {}).get("dryRun") is (label == "preview"),
                    )
                if r.returncode:
                    return {}
                value = decode(r.stdout)
                validate(key + ".schema", "Success_" + op, value)
                return value

            title = "Initial-" + surface
            value = invoke(
                "create",
                "create",
                *(
                    [title, "--type", "task"]
                    if native
                    else ["issue/task", "--body", canonical({"title": title})]
                ),
            )
            if "id" not in value:
                continue
            cid = value["id"]["id"]
            initial = get(BASE + cid)
            check(
                surface + ".created",
                initial[0] == 200 and initial[1]["body"]["title"] == title,
            )
            shown = invoke("show", "show", cid)
            check(surface + ".shown", shown == initial[1])
            items = invoke("list", "list")
            check(surface + ".listed", any(item["id"]["id"] == cid for item in items))
            invoke(
                "update",
                "update",
                cid,
                *(
                    ["--title", "Edited"]
                    if native
                    else [
                        "--body",
                        canonical({"kind": "merge", "value": {"title": "Edited"}}),
                    ]
                ),
            )
            before = get(BASE + cid)
            check(surface + ".updated", before[1]["body"]["title"] == "Edited")
            preview = invoke(
                "preview", "delete", cid, *(["--dry-run"] if native else [])
            )
            check(
                surface + ".safe",
                preview.get("dryRun") is True
                and before == get(BASE + cid)
                and any(e[3] and e[3].get("dryRun") is True for e in events),
            )
            commit = invoke(
                "commit", "delete", cid, "--force" if native else "--dryRun=false"
            )
            check(
                surface + ".deleted",
                commit.get("dryRun") is False and get(BASE + cid)[0] == 404,
            )
        check("cli.inventory", len(report["cli"]) == 18)
        if sha != SHA:
            report["comparison"] = compare(
                report, decode((ROOT / "fixtures/rc51/five.json").read_bytes())
            )
        print(json.dumps(report, indent=2), flush=True)
    return int(not all(c is True for c in checks.values()))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
