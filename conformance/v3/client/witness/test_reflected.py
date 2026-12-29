"""Positive control and mutations for the current saved-client gate."""

import json
import subprocess
import unittest
from copy import deepcopy
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler

from jsonschema import Draft202012Validator

from .reflected import CAPS, PATHS, VERSION, cases, check_paths, fixture, grade, provider, run


def control(binary, argv, home, cwd, *, require_unique=True, reject_inventory=False):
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
            return json.load(reply)

    def done(text="", code=0):
        return subprocess.CompletedProcess(argv, code, text, "")

    if argv[0] == "connect":
        saved.write_text(argv[1])
        send("")
        send("-/capabilities")
        return done()
    rows = send("-/operations")
    identities = [row["id"] for row in rows]
    paths = {}
    for row in rows:
        if require_unique and identities.count(row["id"]) != 1:
            if reject_inventory:
                return done(code=1)
            continue
        for placement in row["metadata"].get(PATHS, []):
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
                        and not r["metadata"].get("extern.cli", {}).get("hidden")
                    }
                )
            )
        )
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
        self.assertIn("ServiceDescriptor.version` MUST be\n`" + VERSION + "`", spec.read_text())

    def test_round_trip(self):
        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=control)
            self.assertEqual(report["failures"], [], report)
            self.assertEqual(len(report["observations"]), 25)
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
        schema = Path(__file__).resolve().parents[4] / "specs/generated/combined/set1.schema.json"
        defs = json.loads(schema.read_text())["$defs"]
        for name, value in [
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

    def test_structured_help(self):
        def scalar_only(binary, argv, home, cwd):
            result = control(binary, argv, home, cwd)
            if argv[1:] == ["duplicates", "--help"]:
                result.stdout = "Usage: duplicates --fields --where"
            return result

        for mount in ("/", "/v-bdp/"):
            report = run("control", mount, invoke=scalar_only)
            self.assertEqual(report["failures"], ["structured"])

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
        with self.assertRaisesRegex(ValueError, "missing bdp.cli.paths"):
            check_paths(rows, by_id.get)
        for bad in ([], [{"words": [], "outside": False}], [{"words": ["x"], "outside": 0}]):
            row = deepcopy(rows[1])
            row["metadata"][PATHS] = bad
            with self.assertRaises(ValueError):
                check_paths([row], by_id.get)
        with self.assertRaisesRegex(ValueError, "disagree"):
            check_paths(rows[1:], lambda _: rows[0])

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
