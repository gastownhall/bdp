"""Positive control and mutations for the current saved-client gate."""

import json
import subprocess
import unittest
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from jsonschema import Draft202012Validator

from .reflected import (
    CAPS,
    PATHS,
    VERSION,
    cases,
    check_paths,
    fixture,
    grade,
    package,
    inventory,
    provider,
    run,
    search_operation,
)


def control(
    binary,
    argv,
    home,
    cwd,
    *,
    require_unique=True,
    reject_inventory=False,
    legacy=False,
    search_route="post",
):
    """Minimal fixture consumer. Read the actual paths and follow the actual ID."""
    saved = home / "control"
    opener = build_opener(ProxyHandler({}))

    def send(route, data=None):
        req = Request(
            saved.read_text() + route,
            data=data,
            headers={
                "BDP-Version": VERSION,
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
        )
        with opener.open(req, timeout=2) as reply:
            if "/-/call?" in route:
                correlation = []
                for header in ("BDP-Call-Id", "BDP-Cause"):
                    values = reply.headers.get_all(header, [])
                    if len(values) != 1 or not values[0].isascii():
                        raise ValueError(header)
                    decoded = json.loads(values[0])
                    if not isinstance(decoded, str) or not decoded:
                        raise ValueError(header)
                    correlation.append(decoded)
                if correlation[0] != correlation[1]:
                    raise ValueError("unexpected cause for direct search")
            return json.load(reply)

    def done(text="", code=0):
        return subprocess.CompletedProcess(argv, code, text, "")

    if argv[0] == "connect":
        saved.write_text(argv[1])
        send("")
        send("-/capabilities")
        return done()
    rows = send("-/operations")
    packages = (
        []
        if legacy or all(PATHS in r.get("metadata", {}) for r in rows)
        else send("-/list?includeSystem=true&type=Package")
    )
    identities = [row["id"] for row in rows]
    paths = {}
    for row in rows:
        if require_unique and identities.count(row["id"]) != 1:
            if reject_inventory:
                return done(code=1)
            continue
        metadata = row.get("metadata", {})
        placements = metadata.get(PATHS, [])
        if PATHS not in metadata:
            op = row["body"]
            for pkg in packages:
                b = pkg["body"]
                if (
                    b["definition"] != op["definition"]
                    or b["packageAuthority"] != op["packageAuthority"]
                    or b["members"].get(op["memberName"]) != {"id": row["id"]["id"]}
                ):
                    continue
                hints = metadata.get("extern.cli", {})
                command = hints.get(
                    "name",
                    op["memberName"]
                    .replace("asOf", "as-of")
                    .replace("privateMeasure", "private-measure"),
                )
                for spelling in [command, *hints.get("aliases", [])]:
                    prefix = [] if spelling.startswith("/") else [b["name"]]
                    placements.append(dict(words=prefix + spelling.lstrip("/").split("/")))
        for placement in placements:
            key = tuple(placement["words"])
            paths[key] = row if key not in paths else None
    paths = {key: row for key, row in paths.items() if row is not None}
    if argv[-1] == "--help":
        prefix = tuple(argv[:-1])
        if prefix in paths:
            body = paths[prefix]["body"]
            lines = [body["about"]]
            for parameter in body["signature"]["parameters"]:
                name = parameter["name"].replace("sampleName", "sample-name")
                lines.append("--" + name + " " + parameter["about"])
            return done("\n".join(lines))
        return done(
            "\n".join(
                sorted(
                    {
                        k[len(prefix)]
                        for k, r in paths.items()
                        if k[: len(prefix)] == prefix
                        and len(k) > len(prefix)
                        and not r.get("metadata", {}).get("extern.cli", {}).get("hidden")
                    }
                )
            )
        )
    if "search" in argv:
        i = argv.index("search")
        row = paths.get(tuple(argv[2 if argv[0] == "--output-format" else 0 : i + 1]))
        if not row or "--text" not in argv:
            return done(code=1)
        args = dict(text=argv[argv.index("--text") + 1])
        if "--limit" in argv:
            args["limit"] = int(argv[argv.index("--limit") + 1])
        if search_route in ("form", "object"):
            fields = args if search_route == "form" else {"bdp-args": json.dumps(args)}
            if "--limit" in argv:
                fields["bdp-format"] = "json"
            return done(json.dumps(send(row["id"]["id"] + "/-/call?" + urlencode(fields))))
        payload = dict(arguments=args, outputFormat="json")
        if search_route == "implicit" and "--output-format" not in argv:
            del payload["outputFormat"]
        return done(json.dumps(send(row["id"]["id"] + "/-/call", json.dumps(payload).encode())))
    if "--sample-name" not in argv:
        return done(code=1)
    row = paths.get(tuple(argv[2:-2]))
    if not row or not any(
        p["name"] == "sampleName" for p in row["body"]["signature"]["parameters"]
    ):
        return done(code=1)
    payload = dict(arguments=dict(sampleName=argv[-1]), outputFormat="json")
    return done(json.dumps(send(row["id"]["id"] + "/-/call", json.dumps(payload).encode())))


class Reflection(unittest.TestCase):
    def test_protocol_pin(self):
        spec = Path(__file__).resolve().parents[4] / "specs/src/protocol.lumen.md"
        self.assertEqual(VERSION, "0.2.3-rc.8.1.2")  # Frozen inline-schema peer
        self.assertIn("ServiceDescriptor.version` MUST be\n`0.2.3-rc.8.1.3`", spec.read_text())

    def test_round_trip(self):
        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=control)
            self.assertEqual(report["failures"], [], report)
            self.assertEqual(len(report["observations"]), 41)
            self.assertEqual(
                report["observations"]["default"]["requests"][-1]["path"],
                mount + report["operations"][1]["id"]["id"] + "/-/call",
            )

            self.assertEqual(
                report["observations"]["rebound"]["requests"][-1]["path"],
                mount + report["rebound"][1]["id"]["id"] + "/-/call",
            )

    def test_collision_and_rebinding(self):
        report = run("control", "/", invoke=control)
        lookup = {c[0]: c for c in cases(report["binding"], report["operations"][1]["id"]["id"])}
        for key in ("collision", "collision-reversed", "rebound-old", "rebound"):
            self.assertTrue(grade(lookup[key], report["observations"]["default"], "/", VERSION, ""))
        for key in ("collision-help", "rebound-help"):
            self.assertTrue(grade(lookup[key], report["observations"]["root"], "/", VERSION, ""))

    def test_schema(self):
        schema = Path(__file__).resolve().parents[1] / "fixtures/rc812/specs/generated/combined/set1.schema.json"
        defs = json.loads(schema.read_text())["$defs"]
        for name, value in [
            ("core.rep__model.Operation", search_operation("work", "actions/42")),
            ("core.Capabilities", CAPS),
            ("core.ServiceDescriptor", {"version": VERSION}),
        ] + [("core.rep__model.Operation", r) for r in fixture("work", "actions/42")]:
            Draft202012Validator({"$defs": defs, "$ref": "#/$defs/" + name}).validate(value)

    def test_bad_help(self):
        lookup = {case[0]: case for case in cases("work", "actions/42")}
        for label, text in [
            ("root", "work work weigh-sample"),
            ("branch", "duplicates"),
            ("branch", "duplicates\nnotes\nsize\nweigh\nduplicates"),
            ("module", "audit\nwork notes audit"),
            ("branch", "notes duplicates size weigh private-measure"),
            ("leaf", "usage --sample-name"),
        ]:
            self.assertTrue(
                grade(lookup[label], dict(exit=0, stdout=text, requests=[]), "/", VERSION, "")
            )

        text = "Usage: work duplicates\nduplicates  Find duplicates\nnotes\nsize\nweigh"
        self.assertFalse(
            grade(lookup["branch"], dict(exit=0, stdout=text, requests=[]), "/", VERSION, "")
        )

    def test_traffic(self):
        report = run("control", "/", invoke=control)
        cases_by_label = {
            c[0]: c for c in cases(report["binding"], report["operations"][1]["id"]["id"])
        }
        original = report["observations"]["default"]
        result = json.loads(original["stdout"])["outcome"]["value"]
        for mutate in (
            lambda rs: rs.append(rs[-1]),
            lambda rs: rs[-1].update(path="/sys/packages/work/asOf/-/call"),
            lambda rs: rs[-1]["body"].update(arguments={"sample-name": "rose quartz"}),
            lambda rs: rs[-1].update(version=[]),
            lambda rs: rs[-1].update(accept=["*/*"]),
            lambda rs: rs[-1].pop("body"),
            lambda rs: rs[-1].update(kind="unexpected"),
        ):
            row = deepcopy(original)
            mutate(row["requests"])
            self.assertTrue(grade(cases_by_label["default"], row, "/", VERSION, result))
        for label in ("leaf", "structured", "missing", "unresolved"):
            row = deepcopy(report["observations"][label])
            row["requests"].append(original["requests"][-1])
            self.assertTrue(grade(cases_by_label[label], row, "/", VERSION, result))

    def test_conflicting_identity_with_valid_arguments(self):
        def ignores_conflict(*args):
            return control(*args, require_unique=False)

        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=ignores_conflict)
            self.assertEqual(
                report["failures"], ["contradiction", "contradiction-alt", "contradiction-others"]
            )
            for name in ("contradiction", "contradiction-alt"):
                self.assertIn(
                    "application traffic during help or refusal",
                    report["observations"][name]["errors"],
                )

    def test_unrelated_commands_survive_a_conflict(self):
        def rejects_all(*args):
            return control(*args, reject_inventory=True)

        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=rejects_all)
            self.assertEqual(report["failures"], ["contradiction-others", "contradiction-kept"])

    def test_help_only_search_fails(self):
        def help_only(binary, argv, home, cwd):
            if "search" in argv and "--text" in argv:
                return subprocess.CompletedProcess(
                    argv, 1, "", "unsupported installed command signature"
                )
            return control(binary, argv, home, cwd)

        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=help_only)
            self.assertEqual(report["failures"], ["auto-search", "auto-search-limit"])
            for label in report["failures"]:
                self.assertIn("single bound Call", report["observations"][label]["errors"])

    def test_safe_search_transport(self):
        for route in ("form", "object", "implicit"):
            for mount in ("/", "/v-bdp/"):

                def invoke(*args, choice=route):
                    return control(*args, search_route=choice)

                report = run("control", mount, invoke=invoke)
                self.assertEqual(report["failures"], [], (route, mount, report["failures"]))
                rows = report["observations"]
                case = next(
                    c
                    for c in cases(report["binding"], report["operations"][1]["id"]["id"])
                    if c[0] == "auto-search-limit"
                )
                token = json.loads(rows["default"]["stdout"])["outcome"]["value"]
                original = rows["auto-search-limit"]
                row = deepcopy(original)
                app = row["requests"][-1]
                if route == "implicit":
                    del app["body"]["outputFormat"]
                    self.assertIn("explicit JSON", grade(case, row, mount, VERSION, token))
                else:
                    path = app["path"]
                    for invalid in (
                        path + "&text=ATL",
                        path + "&bdp-format=json",
                        path.replace("bdp-format=json", "bdp-format=page"),
                        path.replace("bdp-format=json", "bdp-format="),
                    ):
                        app["path"] = invalid
                        self.assertIn("arguments", grade(case, row, mount, VERSION, token))
                    app["path"] = path.replace("&bdp-format=json", "")
                    self.assertEqual(grade(case, row, mount, VERSION, token), [])

    def test_search_arguments_and_reply(self):
        report = run("control", "/", invoke=control)
        lookup = {c[0]: c for c in cases(report["binding"], report["operations"][1]["id"]["id"])}
        token = json.loads(report["observations"]["default"]["stdout"])["outcome"]["value"]
        for label in ("auto-search", "auto-search-limit"):
            original = report["observations"][label]
            for change in (dict(text="other"), dict(limit="5"), dict(where=None)):
                row = deepcopy(original)
                row["requests"][-1]["body"]["arguments"].update(change)
                self.assertIn("arguments", grade(lookup[label], row, "/", VERSION, token))
            for change in (dict(hits=[]), dict(more=1)):
                row = deepcopy(original)
                reply = json.loads(row["stdout"])
                reply["outcome"]["value"].update(change)
                row["stdout"] = json.dumps(reply)
                self.assertIn("outcome", grade(lookup[label], row, "/", VERSION, token))

    def test_structured_help(self):
        def scalar_only(binary, argv, home, cwd):
            result = control(binary, argv, home, cwd)
            if argv[1:] == ["duplicates", "--help"]:
                result.stdout = "Usage: duplicates --fields --where"
            return result

        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=scalar_only)
            self.assertEqual(report["failures"], ["structured", "auto-structured"])

    def test_service_paths(self):
        rows = fixture("work", "actions/42")
        self.assertEqual(check_paths([], None)["status"], "BLOCKED")
        by_id = {r["id"]["id"]: r for r in rows}
        self.assertEqual(check_paths(rows[1:], by_id.get)["status"], "BLOCKED")

        def member(key, *spellings, **hints):
            return dict(
                authority="urn:example:survey:1",
                member=key,
                hints=hints,
                paths=[
                    dict(words=words.split(), outside=not words.startswith("work "))
                    for words in spellings
                ],
            )

        plan = {
            "actions/check": member("duplicates", "work duplicates"),
            "actions/42": member("notes/audit/asOf", "work notes audit as-of"),
            "actions/measure": member(
                "measure",
                "work size",
                "work weigh",
                "weigh-sample",
                name="size",
                aliases=["weigh", "/weigh-sample"],
            ),
            "actions/private": member("privateMeasure", "work private-measure", hidden=True),
        }
        self.assertEqual(check_paths(rows[1:], by_id.get, plan)["status"], "PASS")
        wrong = deepcopy(rows[1:])
        for row in wrong:
            row["metadata"][PATHS] = [dict(words=["wrong"], outside=True)]
        wrong_point = {row["id"]["id"]: row for row in wrong}.get
        self.assertEqual(check_paths(wrong, wrong_point)["status"], "BLOCKED")
        with self.assertRaisesRegex(ValueError, "independent installation"):
            check_paths(wrong, wrong_point, plan)
        with self.assertRaisesRegex(ValueError, "no unique visible package"):
            check_paths(rows, by_id.get)
        for bad in ([], [{"words": [], "outside": False}], [{"words": ["x"], "outside": 0}]):
            row = deepcopy(rows[1])
            row["metadata"][PATHS] = bad
            with self.assertRaises(ValueError):
                check_paths([row], by_id.get)
        with self.assertRaisesRegex(ValueError, "disagree"):
            check_paths(rows[1:], lambda _: rows[0])

    def test_client_inference_required(self):
        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=lambda *args: control(*args, legacy=True))
            self.assertEqual(
                set(report["failures"]),
                {k for k in report["observations"] if k.startswith("auto-")},
            )
            self.assertIn("single bound POST", report["observations"]["auto-default"]["errors"])

    def test_ordinary_provider(self):
        rows = inventory("work", "actions/42", "auto-tree")
        pkg = package("work", rows, "auto-default")
        schema = Path(__file__).resolve().parents[1] / "fixtures/rc812/specs/generated/combined/set1.schema.json"
        defs = json.loads(schema.read_text())["$defs"]
        Draft202012Validator({"$defs": defs, "$ref": "#/$defs/model.Package"}).validate(pkg["body"])
        plan = {
            r["id"]["id"]: dict(
                authority=r["body"]["packageAuthority"],
                member=r["body"]["memberName"],
                hints=r["metadata"].get("extern.cli", {}),
                paths=r["metadata"][PATHS],
            )
            for r in fixture("worklocal", "actions/42")[1:]
        }
        point = {r["id"]["id"]: r for r in rows}.get
        self.assertEqual(check_paths(rows, point, plan, [pkg])["status"], "PASS")
        for label in ("auto-wrong-id", "auto-authority", "auto-pin", "auto-rebind"):
            with self.assertRaises(ValueError):
                check_paths(rows, point, plan, [package("work", rows, label)])
        for field in ("id", "rev"):
            for invalid in (None, "", 1):
                changed, binding = deepcopy((rows, pkg))
                for row in [binding, *changed]:
                    pin = row["body"]["definition"]
                    if invalid is None:
                        del pin[field]
                    else:
                        pin[field] = invalid
                lookup = {r["id"]["id"]: r for r in changed}.get
                with self.assertRaisesRegex(ValueError, "pinned definition"):
                    check_paths(changed, lookup, plan, [binding])
        for mount in ("worklocal", "", None, False):
            binding = dict(pkg, metadata={"extern.cli": {"mount": mount}})
            with self.assertRaisesRegex(ValueError, "absolute package mount"):
                check_paths(rows, point, plan, [binding])
        for invalid in (None, [], False):
            broken = deepcopy(rows)
            broken[0]["metadata"] = {PATHS: invalid}
            with self.assertRaisesRegex(ValueError, "invalid bdp.cli.paths"):
                check_paths(broken, point, plan, [pkg])

    def test_incomplete_coverage(self):
        def fake(binary, argv, home, cwd):
            return subprocess.CompletedProcess(argv, 0, "", "")

        report = run("noop", "/", invoke=fake)
        self.assertIn("connect", report["failures"])
        self.assertIn("missing Operations discovery", report["failures"])

    def test_no_remote_provider(self):
        for base in ("https://example.org/", "http://127.0.0.1:42/v-bdp/"):
            with self.assertRaises(ValueError):
                provider(base, "/")
