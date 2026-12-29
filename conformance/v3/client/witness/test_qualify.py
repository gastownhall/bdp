"""Observation mutations and a real isolated child talking to the loopback peer."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .contract import VERSION
from .generated import Case, generate
from .loopback import Scope, parse, serve
from .qualify import grade, exercise, main, same
from .rc8_exits import diagnostic


class Witness(unittest.TestCase):
    def test_same(self):
        for a, b in [(True, 1), (False, 0), ({"x": None}, {}), ([1, 2], [2, 1]), ("42", 42)]:
            self.assertFalse(same(a, b))

    def test_wrong_branch_is_not_an_operand_check(self):
        from .qualify import bind_controls

        def result(route, exit, profile):
            return dict(
                errors=[],
                exit=exit,
                case=dict(
                    argv=["--output-format", "json", *route],
                    profile=profile,
                    target="" if exit else "actions/create",
                    exit=exit,
                ),
            )

        for key in ["modifier.core.create.bad0", "core-vector.core.create.invalid3"]:
            for same_profile in [True, False]:
                positive = result(
                    ["create"] if same_profile else ["core", "create"],
                    0,
                    "x" if same_profile else "y",
                )
                refusal = result(["core", "create"], 1, "x")
                bind_controls({"positive": positive, key: refusal})
                self.assertIn("blocked", refusal)

    def test_precise_decimal(self):
        self.assertFalse(same(parse("1.00000000000000001", exact=True), 1.0))

    def test_duplicate(self):
        for doc in ['{"k":1,"k":1}', "NaN", "true false"]:
            with self.assertRaises(ValueError):
                parse(doc)

    def test_diagnostic(self):
        self.assertTrue(diagnostic(b'Error: bad input "[[],[]]"'))
        self.assertFalse(diagnostic(b'Error: {"problem":{"status":400}}'))

    def setUp(self):
        self.case = Case("read", [], "x", {"v": False})
        self.req = dict(
            path="/x/-/call",
            method="POST",
            accept="application/json",
            query={},
            version=[VERSION],
            application=True,
            status=200,
            body=dict(arguments={"v": False}, outputFormat="json"),
            response={"value": 0},
        )
        self.obs = dict(exit=0, stdout='{"value":0}', stderr="", requests=[self.req])

    def check(self):
        return grade(self.case, self.obs, "/", VERSION)

    def test_positive(self):
        self.assertEqual(self.check(), [])

    def test_attempts(self):
        for n in [0, 2]:
            self.obs["requests"] = [self.req] * n
            self.assertIn("application count", self.check())

    def test_type(self):
        self.req["body"]["arguments"]["v"] = 0
        self.assertIn("request", self.check())

    def test_binding(self):
        self.req["path"] = "/y/-/call"
        self.assertIn("binding", self.check())

    def test_version(self):
        self.req["version"] = []
        self.assertIn("contract", self.check())

    def test_render(self):
        self.obs["stdout"] = '{"value":false}'
        self.assertIn("JSON value", self.check())

    def test_no_dispatch(self):
        self.case = Case("local", [], exit=1)
        self.obs.update(exit=1, stdout="", stderr="invalid flag")
        self.assertIn("application count", self.check())
        self.obs["requests"] = []
        self.assertEqual(self.check(), [])

    def test_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(
                sys,
                "argv",
                [
                    "test",
                    "--seed",
                    "2",
                    "--profile",
                    "quick",
                    "--executable",
                    sys.executable,
                    "--output",
                    tmp + "/results",
                ],
            ):
                self.assertEqual(main(), 1)
            data = json.loads(Path(tmp, "results/report.json").read_text())
            self.assertEqual(data["counts"]["FAIL"], 2)
            self.assertNotIn("PASS", data["counts"])

    def test_http(self):
        binding, ops, cs = generate(7)
        for mount in ("/", "/v-bdp/"):
            peer = Scope(binding, ops, mount)
            with tempfile.TemporaryDirectory() as tmp, serve(peer) as base:
                c = next(x for x in cs if x.name == "text.typed")
                # This child discovers the input name and destination from the peer.
                code = """
import json,sys,urllib.request as http
url,version,value=sys.argv[1:]
def visit(path,data=None):
    req=http.Request(url+path,data,headers={"Accept":"application/json","Content-Type":"application/json","BDP-Version":version})
    return json.load(http.urlopen(req,timeout=3))
op=visit("-/operations")[0]
param=op["body"]["signature"]["parameters"][0]["name"]
print(json.dumps(visit(op["id"]["id"]+"/-/call",json.dumps(dict(arguments={param:value},outputFormat="json")).encode())))
"""
                for value, errors in [("false", []), ("true", ["request"])]:
                    c.argv = ["-I", "-c", code, base, VERSION, value]
                    row = exercise(peer, sys.executable, c, Path(tmp), Path(tmp))
                    self.assertEqual(row["errors"], errors, row["stderr"])


class Complete(unittest.TestCase):
    """Check that the oracle can reach PASS, separate from executable evidence."""

    def test_all_profiles_have_a_passing_path(self):
        from . import qualify
        from .test_reflected import control
        from .generated import compact

        def simulate(scope, binary, c, home, work):
            scope.case = c
            scope.version = VERSION
            requests = []

            def send(route, method="GET", body=None):
                from urllib.parse import quote

                event = dict(
                    method=method,
                    path=scope.mount + quote(route),
                    query=c.query,
                    version=[VERSION],
                    application=False,
                    accept="application/json",
                    body=body,
                )
                if route == "-/import":
                    event.update(
                        raw=c.arguments["upload"], headers=[("Content-Type", "application/jsonl")]
                    )
                if route == "-/export":
                    event["accept"] = "application/jsonl"
                status, value = scope.route(route, event)
                event.update(status=status, response=value)
                requests.append(event)
                return value

            if c.name in ("connect", "core-connect") or c.name.startswith("connect.setup"):
                send("")
            if c.name == "scope":
                send("")
                send("-/capabilities")
            if c.name in ("types", "operations"):
                send("-/" + c.name)
            value = c.value
            if c.target:
                if c.profile == "transfer":
                    value = send(c.target, c.method)
                elif c.method == "GET":
                    value = send(c.target)
                else:
                    value = send(
                        c.target + "/-/call",
                        "POST",
                        dict(arguments=c.arguments, outputFormat="json", **c.fields),
                    )
            stdout = (
                "".join(compact(x) + "\n" for x in value)
                if c.target == "-/export"
                else compact(value)
            )
            if c.name == "saved" or c.name.startswith("unchanged"):
                stdout = value
            if c.help:
                stdout = (
                    "\n".join(word + "  Summary" for word in c.help)
                    if len(c.argv) < 4
                    else " ".join(c.help)
                )
            if c.exit == 1 or c.fault in (
                "truncated",
                "interrupted",
                "duplicate",
                "malformed",
                "unterminated",
            ):
                stdout = ""
            result = dict(
                exit=c.exit,
                stdout=stdout,
                stderr=" ".join(c.diagnostics),
                requests=requests,
                case=vars(c),
            )
            result["errors"] = grade(c, result, scope.mount, VERSION)
            return result

        reflect = qualify.reflected.run

        def fake(binary, mount, version, seed):
            return reflect(binary, mount, version, invoke=control, seed=seed)

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            qualify, "exercise", simulate
        ), patch.object(qualify.reflected, "run", fake):
            expected = qualify.inventory(812, "stress")["ids"]
            for key, mount in (("0-root", "/"), ("0-mounted", "/v-bdp/")):
                _, rows = qualify.run_mount(None, 812, mount, "stress", Path(tmp) / key, VERSION)
                self.assertEqual(
                    sorted(key + "/" + k for k in rows),
                    [n for n in expected if n.startswith(key + "/")],
                )
                self.assertEqual(
                    [
                        (k, r.get("errors"), r.get("blocked"))
                        for k, r in rows.items()
                        if r.get("errors") or r.get("blocked")
                    ],
                    [],
                )


class ProductGate(unittest.TestCase):
    def test_complete_evidence_and_missing_or_invalid_rows(self):
        import product_ci as gate
        from .qualify import inventory

        data = inventory(812, "full")
        ids = gate.inventory(json.dumps(data))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            binary = Path(sys.executable)
            sha = gate.digest(binary)
            report = dict(
                profile="full",
                seed=812,
                versions=dict.fromkeys(gate.MOUNTS, VERSION),
                binary=str(binary),
                sha256=sha,
                results=dict.fromkeys(ids, "PASS"),
                counts={"PASS": len(ids)},
            )

            def save():
                (folder / "report.json").write_text(json.dumps(report))

            save()
            for name in gate.MOUNTS:
                (folder / name).mkdir()
                path = folder / name / "observations.json"
                rows = {
                    k.split("/", 1)[1]: dict(errors=[], exit=0)
                    for k in ids
                    if k.startswith(name + "/")
                }
                path.write_text(json.dumps(rows))

            def verify():
                gate.verify(folder, binary, sha, ids)

            verify()
            for key, value in [
                ("sha256", ""),
                ("versions", {}),
                ("results", {}),
                ("seed", True),
                ("counts", {}),
            ]:
                old = report[key]
                report[key] = value
                save()
                with self.assertRaises(ValueError):
                    verify()
                report[key] = old
            save()
            for mutation in [dict(blocked=True), dict(errors=["wrong binding"]), dict(exit=False)]:
                changed = rows.copy()
                changed["reflection.auto-search"] = {
                    **changed["reflection.auto-search"],
                    **mutation,
                }
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    verify()
            rows.pop("connect")
            path.write_text(json.dumps(rows))
            with self.assertRaises(ValueError):
                verify()


class Review(unittest.TestCase):
    def test_independent_inventory(self):
        import product_ci as gate
        from .qualify import inventory

        manifest = inventory(812, "full")
        for replacement in ("", "reflection.fabricated"):
            ids = [i for i in manifest["ids"] if not i.endswith("/reflection.auto-search-missing")]
            if replacement:
                ids.extend(m + "/" + replacement for m in gate.MOUNTS)
            with self.assertRaisesRegex(ValueError, "required case IDs"):
                gate.inventory(json.dumps(dict(manifest, ids=sorted(ids))))

    def test_modifier_controls(self):
        from .qualify import bind_controls
        from .modifiers import modifiers

        for prefix in ("modifier.update.", "modifier.core.update."):
            for flag in (
                "--replace-properties",
                "--set-property",
                "--unset-property",
                "--patch-properties",
                "--replace-metadata",
                "--unset-metadata",
            ):
                rows = {
                    c.name: dict(
                        case=vars(c),
                        exit=c.exit,
                        errors=["unknown"] if not c.exit and flag in c.argv else [],
                    )
                    for c in modifiers()
                }
                bind_controls(rows)
                affected = [
                    r
                    for k, r in rows.items()
                    if k.startswith(prefix) and r["exit"] == 1 and flag in r["case"]["argv"]
                ]
                self.assertTrue(affected)
                for r in affected:
                    self.assertIn(flag, r["blocked"])

    def test_bodyless_read(self):
        from .core_peer import lifecycle, Core
        from http.client import HTTPConnection
        from contextlib import closing
        from urllib.parse import urlsplit

        for mount in ("/", "/v-bdp/"):
            c = next(lifecycle())
            peer = Core(mount, VERSION, 812)
            peer.prepare(c)
            peer.case = c
            with serve(peer) as base:
                for data, accept in [
                    (None, "application/json"),
                    (b"{}", "application/json"),
                    (None, "text/markdown"),
                ]:
                    with closing(HTTPConnection(urlsplit(base).netloc, timeout=3)) as conn:
                        conn.request(
                            "GET",
                            mount + "item",
                            body=data,
                            headers={"Accept": accept, "BDP-Version": VERSION},
                        )
                        response = conn.getresponse()
                        body = response.read()
                        self.assertEqual(response.status, 400 if data else 200)
                    obs = dict(requests=peer.events[-1:], exit=0, stdout=body.decode(), stderr="")
                    self.assertEqual(
                        bool(grade(c, obs, mount, VERSION)),
                        bool(data or accept != "application/json"),
                    )

    def test_format_independent_of_arguments(self):
        from .core_peer import Core, lifecycle
        from urllib.request import Request, urlopen
        from urllib.error import HTTPError

        for mount in ("/", "/v-bdp/"):
            peer = Core(mount, VERSION, 812)
            with serve(peer) as base:
                correlations = set()
                for c in list(lifecycle())[:2]:
                    peer.prepare(c)
                    peer.case = c
                    direct = c.method == "GET"
                    route = "item" if direct else c.target + "/-/call"
                    headers = {"Accept": "application/json", "BDP-Version": VERSION}
                    for extra in ([""] if direct else ["", "bdp-args=%7B%7D&"]):
                        with urlopen(
                            Request(
                                base + route + "?" + extra + "bdp-format=json", headers=headers
                            ),
                            timeout=4,
                        ) as reply:
                            obs = dict(
                                requests=peer.events[-1:],
                                exit=0,
                                stdout=reply.read().decode(),
                                stderr="",
                            )
                            self.assertEqual(grade(c, obs, mount, VERSION), [])
                            if not direct:
                                correlations.add(reply.headers["BDP-Call-Id"])
                    for query in (
                        "bdp-format=",
                        "bdp-format=json&bdp-format=json",
                        "bdp-format=markdown",
                    ):
                        with self.assertRaises(HTTPError) as error:
                            urlopen(Request(base + route + "?" + query, headers=headers), timeout=4)
                        error.exception.close()
                        self.assertTrue(
                            grade(c, dict(obs, requests=peer.events[-1:]), mount, VERSION)
                        )
                self.assertEqual(len(correlations), 2)

    def test_safe_read(self):
        from .core_peer import lifecycle, Core, vectors
        from .loopback import read_arguments
        from urllib.request import Request, urlopen
        from urllib.parse import urlencode

        for mount in ("/", "/v-bdp/"):
            for c in [
                list(lifecycle())[1],
                next(x for x in vectors(812) if x.name == "core-vector.core.show.sugar"),
            ]:
                peer = Core(mount, VERSION, 812)
                peer.prepare(c)
                peer.case = c
                with serve(peer) as base:
                    url = (
                        base
                        + c.target
                        + "/-/call?"
                        + urlencode({"bdp-args": json.dumps(c.arguments)})
                    )
                    with urlopen(
                        Request(
                            url, headers={"Accept": "application/json", "BDP-Version": VERSION}
                        ),
                        timeout=4,
                    ) as reply:
                        self.assertEqual(
                            json.loads(reply.headers["BDP-Cause"]),
                            json.loads(reply.headers["BDP-Call-Id"]),
                        )
                        obs = dict(
                            requests=peer.events, exit=0, stdout=reply.read().decode(), stderr=""
                        )
                    self.assertEqual(grade(c, obs, mount, VERSION), [])
                    event = peer.events[0]
                    event.pop("correlation")
                    self.assertIn("correlation", grade(c, obs, mount, VERSION))
                    event["query"]["limit"] = ["1"]
                    self.assertIn("request", grade(c, obs, mount, VERSION))
        self.assertEqual(
            read_arguments({"limit": ["1"], "includeSystem": ["false"]}),
            {"limit": 1, "includeSystem": False},
        )
        self.assertEqual(
            read_arguments({"target": ["item@r@1"]}), {"target": {"id": "item", "rev": "r@1"}}
        )
        for query in (
            {"limit": ["false"]},
            {"limit": ["1", "2"]},
            {"bdp-args": ["[]"]},
            {"bdp-format": ["json", "json"]},
            {"bdp-format": [""]},
            {"bdp-format": ["page"]},
        ):
            with self.assertRaises(ValueError):
                read_arguments(query)


class Replay(unittest.TestCase):
    def test_source_ledger(self):
        import hashlib
        import re
        from . import evidence
        from .qualify import inventory

        data = evidence.requirements()
        source = (evidence.ROOT / evidence.SOURCE).read_bytes()
        self.assertEqual(
            data["sourceSHA256"],
            hashlib.sha256(source).hexdigest(),
            "Review the requirement inventory against changed CLI prose",
        )
        lines = source.decode().splitlines()
        cursor = 15
        ids = {x.split("/")[1] for x in inventory(812, "stress")["ids"]}
        unassigned = ids.copy()
        seen = set()
        for rule in data["rules"]:
            self.assertEqual(cursor, rule["start"])
            self.assertNotIn(rule["id"], seen)
            seen.add(rule["id"])
            text = "\n".join(lines[cursor - 1 : rule["end"]])
            self.assertEqual(re.findall(r"\[(cli-[\w-]+)\]", text), rule["clauses"])
            self.assertEqual(sorted(set(re.findall(r"(?<!-)--[a-z][\w-]*", text))), rule["flags"])
            selected = {i for i in ids if evidence.covered(i, rule)}
            self.assertTrue(selected)
            unassigned -= selected
            cursor = rule["end"] + 1
        self.assertEqual(cursor, len(lines) + 1)
        self.assertFalse(unassigned)

    def test_replay_uses_only_inventory_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            opts = ["test", "--executable", sys.executable, "--output"]
            key = "0-mounted/connect"
            with patch.object(
                sys, "argv", [*opts, str(dest / "one"), "--seed", "12", "--case", key]
            ):
                self.assertEqual(main(), 1)
            file = next((dest / "one/failures").iterdir())
            failure = json.loads(file.read_text())
            self.assertEqual(failure["case"], key)
            self.assertTrue(failure["details"]["clauses"])
            failure["details"]["argv"] = ["not", "trusted"]
            file.write_text(json.dumps(failure))
            with patch.object(sys, "argv", [*opts, str(dest / "two"), "--replay", str(file)]):
                self.assertEqual(main(), 1)
            self.assertFalse((dest / "two/0-root").exists())
            result = json.loads((dest / "two/report.json").read_text())
            self.assertEqual(result["results"], {key: "FAIL"})
            self.assertEqual(result["seed"], 12)
            row = json.loads((dest / "two/0-mounted/observations.json").read_text())["connect"]
            self.assertEqual(row["case"]["argv"][0], "connect")

    def test_focused_setup(self):
        from .qualify import prerequisite

        for focus, parent in [
            ("write.stale", "write.edit"),
            ("unchanged0", "connect.invalid0"),
            ("read.whole", "core-connect"),
            ("reflection.auto-search", "reflection.connect"),
        ]:
            rows = {
                name: dict(errors=[], exit=0)
                for name in ("connect", "connect.setup0", "core-connect", parent)
            }
            self.assertIsNone(prerequisite(focus, rows))
            rows[parent]["errors"] = ["missing Operations discovery"]
            self.assertEqual(prerequisite(focus, rows), parent)
            del rows[parent]
            self.assertEqual(prerequisite(focus, rows), parent)

    def test_focus_reflection_requires_bootstrap(self):
        import subprocess
        from . import qualify
        from .test_reflected import control

        original = qualify.reflected.run

        def setup(scope, binary, c, home, work):
            scope.version = VERSION
            return dict(errors=[], exit=0, case=vars(c))

        def invoke(binary, argv, home, cwd):
            if skip and argv[0] == "connect":
                (home / "control").write_text(argv[1])
                return subprocess.CompletedProcess(argv, 0, "", "")
            return control(binary, argv, home, cwd)

        def reflect(*a, **kw):
            return original(*a, **kw, invoke=invoke)

        with patch.object(qualify, "exercise", setup), patch.object(
            qualify.reflected, "run", reflect
        ):
            for m in ("0-root", "0-mounted"):
                for skip in (True, False):
                    with tempfile.TemporaryDirectory() as tmp:
                        d = Path(tmp) / "run"
                        key = m + "/reflection.auto-search"
                        with patch.object(
                            sys,
                            "argv",
                            [
                                "x",
                                "--seed",
                                "812",
                                "--case",
                                key,
                                "--executable",
                                sys.executable,
                                "--output",
                                str(d),
                            ],
                        ):
                            self.assertEqual(main(), 2 if skip else 0)
                        rows = json.loads((d / m / "observations.json").read_text())
                        self.assertEqual(
                            rows["reflection.connect"]["errors"],
                            ["missing bootstrap"] if skip else [],
                        )
                        self.assertFalse(rows["reflection.auto-search"]["errors"])
                        self.assertEqual(
                            json.loads((d / "report.json").read_text())["results"],
                            {key: "BLOCKED" if skip else "PASS"},
                        )

    def test_focused_control(self):
        from . import qualify
        from .test_reflected import control
        from .reflected import run

        with tempfile.TemporaryDirectory() as tmp:
            for name in ("root", "auto-search", "unresolved"):
                result = run(None, "/v-bdp/", VERSION, invoke=control, seed=9, only=name)
                self.assertEqual(set(result["observations"]), {"connect", name})
                self.assertFalse(result["failures"])


if __name__ == "__main__":
    unittest.main()
