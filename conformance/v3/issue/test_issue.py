"""Independent controls. No backend required and no product evidence implied."""

import json
import re
import unittest
from copy import deepcopy

from beads import Intrinsic
from cases import KINDS, corpus
from crosswalk import mapping
from grade import check, evaluate, grade, loads
from run import SPEC, inputs, inventory, pin, report, steps


def http(body, status=200, media="application/json"):
    return {"status": status, "media": media, "body": body}


def wire_problem(status, code):
    return {
        "status": status,
        "code": code,
        "type": "tag:bdp.dev,2026:problem/" + code,
        "title": "Refused",
        "retry": "never",
    }


def success(value):
    return http(
        {"callId": "a", "cause": "b", "outcome": {"kind": "success", "value": value}}
    )


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(corpus())
        cls.by_id = {c["id"]: c for c in cls.rows}

    def test_beads_workflow_selection(self):
        from beads import workflow_groups
        from bindings import binding_cases

        original = deepcopy(self.rows)
        groups, skipped = workflow_groups(self.rows)
        self.assertEqual([len(g) for g in groups], [36] + [1] * 14)
        ids = [c["id"] for g in groups for c in g]
        self.assertEqual(len(set(ids)), 50)
        self.assertEqual(set(skipped), set(self.by_id) - set(ids))
        self.assertEqual(self.rows, original)
        created = [
            s["arguments"]["requestedId"]
            for case in groups[0]
            for s in steps(case)
            if s.get("op") == "core/create"
        ]
        self.assertTrue(all(ref["kind"] == "exact" for ref in created))
        self.assertEqual(len(created), len({ref["value"] for ref in created}))
        shared = {c["id"] for c in groups[0]}
        self.assertTrue(
            {
                "lease-end-unclaim",
                "lease-end-defer",
                "race-claim",
                "closed-owner",
                "closed-free",
            }
            <= shared
        )
        self.assertEqual(skipped["close-owner"], ["requires authorized force"])
        self.assertFalse(workflow_groups([self.by_id["closed-free"]])[0])
        self.assertTrue(
            {"stats", "claim-next", "context", "reclaim-empty"}
            <= {g[0]["id"] for g in groups[1:]}
        )
        groups, skipped = workflow_groups(list(binding_cases()))
        self.assertEqual([len(g) for g in groups], [1] * 9)
        self.assertIn("bind-unclaim-force", {g[0]["id"] for g in groups})
        self.assertEqual(len(skipped), 6)

    def test_beads_workflow_provenance(self):
        from unittest.mock import patch

        from beads import asserted_actor, execute, workflow_groups

        rows = [self.by_id[n] for n in ("claim-fence-assignee", "race-claim")]
        group = workflow_groups(rows)[0][0]
        calls = []
        installed = {
            "sys/packages/" + s["op"] for c in group for s in steps(c) if "op" in s
        }

        def request(path, args=None, **context):
            if path is Intrinsic.OPERATIONS:
                return http([{"id": {"id": p}} for p in installed])
            if args is None:
                self.assertFalse(context)
            else:
                calls.append(
                    (path.split("/")[-1], context["provenance"]["principals"][0]["id"])
                )
            return http({})

        with patch("beads.connect_http", return_value=request):
            execute(1, group, context=asserted_actor)
            self.assertEqual(
                calls[:3],
                [
                    ("create", "urn:demo:alice"),
                    ("claim", "urn:demo:bob"),
                    ("update", "urn:demo:alice"),
                ],
            )
            self.assertCountEqual(
                calls[-2:], [("claim", "urn:demo:alice"), ("claim", "urn:demo:bob")]
            )
            calls.clear()
            self.assertFalse(execute(1, rows)["observations"])
            installed.remove("sys/packages/issue/claim")
            missing = execute(1, group, context=asserted_actor)
            self.assertEqual(
                missing["skipped"]["race-claim"], ["sys/packages/issue/claim"]
            )
            self.assertFalse(calls)

    def test_beads_workflow_drift(self):
        from unittest.mock import patch

        from beads import workflow_groups, workflows

        rows = [self.by_id[n] for n in ("stats", "context")]
        first = {
            "operations": [],
            "snapshotSha256": "a",
            "observations": {},
            "skipped": {},
        }
        for change in ({"operations": ["extra"]}, {"snapshotSha256": "b"}):
            with (
                patch("beads.live", side_effect=[first, first | change]),
                self.assertRaisesRegex(ValueError, "installation changed"),
            ):
                workflows(None, rows)
        bad = deepcopy(rows)
        bad[0]["steps"][0]["clock"] = 1
        with self.assertRaisesRegex(ValueError, "unsupported workflow step"):
            workflow_groups(bad)

    def test_pinned_inventory(self):
        self.assertEqual(len(inventory(self.rows)), 25)
        self.assertGreaterEqual(len(self.rows), 361)
        self.assertGreaterEqual(sum(1 for c in self.rows for _ in steps(c)), 2779)
        from identities import historical_input

        spec = historical_input("specs/src/packages/issue/rc7/issue.lumen.md").decode()
        requirements = set(re.findall(r"^#### \[(issue-.*?)\]", spec, re.MULTILINE))
        self.assertEqual(len(requirements), 12)
        self.assertEqual(
            requirements,
            {c["rule"] for c in self.rows if c["rule"].startswith("issue-")},
        )
        current = (SPEC / "issue.lumen.md").read_text()
        self.assertEqual(
            set(re.findall(r"^#### \[(issue-.*?)\]", current, re.MULTILINE)),
            requirements | {"issue-creation-evidence"},
        )
        kinds = re.findall(
            r'"([\w-]+)"',
            spec.split("type DependencyTypeName is")[1].split("type DependencyEntry")[
                0
            ],
        )
        self.assertCountEqual(kinds, KINDS)
        for k in kinds:
            self.assertIn("kind-" + k, self.by_id)
        self.assertEqual(len(mapping(self.rows)), 156)

    def test_argument_drift(self):
        rows = deepcopy(self.rows)
        rows[0]["steps"][2]["arguments"]["scope"] = None
        with self.assertRaises(ValueError):
            inventory(rows)

    def test_blind_export(self):
        wire = json.dumps(inputs(self.rows))
        for key in ('"expect":', '"same":', '"$set":'):
            self.assertNotIn(key, wire)
        self.assertIn('"save":', wire)
        self.assertEqual(pin(self.rows), pin(list(corpus())))

    def test_closed_issue_requires_time_on_full_reads_and_writes(self):
        for route in ("core/create", "core/update", "issue/close", "get"):
            step = {"get": "a"} if route == "get" else {"op": route}
            step["expect"] = {"value": {"body": {"status": "closed"}}}
            wrap = http if route == "get" else success
            for fields in ({}, {"closedAt": None}, {"closedAt": "invalid"}):
                with (
                    self.subTest(route=route, fields=fields),
                    self.assertRaises(ValueError),
                ):
                    grade(step, wrap({"body": {"status": "closed", **fields}}), {})
            body = {"status": "closed", "closedAt": "2026-12-19T21:01:01Z"}
            grade(step, wrap({"body": body}), {})

    def test_guard_requires_live_positive(self):
        from run import CONTROLS

        for guard in ("owner", "child", "blocks"):
            self.assertEqual(CONTROLS["closed-" + guard], "closed-free")
        c = self.by_id["closed-create"]
        rep = {
            "id": {"id": "demo-closed-create-a"},
            "body": {
                "status": "closed",
                "title": "work a",
                "priority": 2,
                "dependencies": [],
                "closedAt": "2026-01-01T00:00:00Z",
            },
        }
        answers = [success(rep), http(deepcopy(rep))]
        self.assertEqual(evaluate(c, answers), [])
        answers[-1]["body"]["body"]["closedAt"] = "2026-01-02T00:00:00Z"
        self.assertTrue(evaluate(c, answers))

    def test_problem_codes_match_wire(self):
        from grade import PROBLEM_CODES
        from identities import historical_input

        def codes(wire):
            declaration = re.search(r"^type ProblemCode is (.+)$", wire, re.MULTILINE)
            return set(re.findall(r'"([^"]+)"', declaration[1]))

        # The historical grader must still reject codes introduced after C0.
        frozen = historical_input("specs/src/packages/core/wire.lumen.md").decode()
        current = (SPEC.parents[1] / "core" / "wire.lumen.md").read_text()
        self.assertEqual(codes(frozen), PROBLEM_CODES)
        self.assertNotIn("outcome-unknown", PROBLEM_CODES)
        added = {"outcome-unknown", "unsupported-version", "method-not-allowed"}
        self.assertTrue(added.isdisjoint(PROBLEM_CODES))
        self.assertIn("resource-erased", PROBLEM_CODES)
        self.assertEqual(codes(current), (PROBLEM_CODES - {"resource-erased"}) |
                         added | {"resource-retired"})

    def test_required_problem_fields(self):
        for path in ("bare", "missing", "refuse", "fault"):
            missing = path == "missing"
            code = "resource-not-found" if missing else "invalid-parameter"
            status = 404 if missing else 400
            step = (
                {"get": "absent", "expect": {"missing": status}}
                if missing
                else {
                    "op": "core/update",
                    "expect": {"bare" if path == "bare" else "refuse": code},
                }
            )

            def response(problem, *, nested=path == "fault", http_status=status):
                if not nested:
                    return http(problem, http_status, "application/problem+json")
                fault = {"kind": "fault", "problem": problem}
                return http(
                    {"callId": "id", "cause": "root", "outcome": fault}, http_status
                )

            problem = wire_problem(status, code)
            extended = dict(
                problem,
                detail="detail",
                instance="urn:test:example",
                extension={"ok": True},
                status=float(status),
            )
            for retry in ("never", "after-state-change", "after-delay"):
                grade(step, response(dict(extended, retry=retry)), {})
            for field, wrong in (
                ("status", status + 1),
                ("type", "tag:bdp.dev,2026:problem/forbidden"),
                ("title", None),
                ("retry", "sometimes"),
                ("code", "other"),
            ):
                for bad in (
                    {k: v for k, v in problem.items() if k != field},
                    problem | {field: wrong},
                ):
                    with (
                        self.subTest(path=path, field=field, missing=field not in bad),
                        self.assertRaises(ValueError),
                    ):
                        grade(step, response(bad), {})
        # An unconstrained refusal still requires a registered Problem code.
        with self.assertRaises(ValueError):
            grade(
                {"op": "core/update", "expect": {"refuse": None}},
                http(wire_problem(400, "other"), 400, "application/problem+json"),
                {},
            )

    def test_unsupported_revision_must_be_bare(self):
        step = self.by_id["unsupported-revision-update"]["steps"][2]
        body = wire_problem(501, "capability-not-supported")
        grade(step, http(body, 501, "application/problem+json"), {})
        for bad in (
            dict(body, status=400),
            dict(body, callId="bad"),
            dict(body, outcome={}),
            dict(body, code="invalid-parameter"),
        ):
            with self.assertRaises(ValueError):
                grade(step, http(bad, bad["status"], "application/problem+json"), {})

    def test_unversioned_capability_required(self):
        from unittest.mock import patch

        from beads import execute

        case = self.by_id["unsupported-revision-update"]
        ops = http(
            [{"id": {"id": "sys/packages/core/" + op}} for op in ("create", "update")]
        )
        cap = http({"body": {"scope": {"revisionModel": "versioned"}}})
        with patch("beads.connect_http") as connect:
            connect.return_value.side_effect = [ops, cap]
            record = execute(1, [case])
            self.assertEqual(record["observations"], {})
            self.assertEqual(record["skipped"][case["id"]], ["unversioned"])
            self.assertEqual(connect.return_value.call_count, 2)
        cap["body"]["body"]["scope"]["revisionModel"] = "unversioned"
        with patch("beads.connect_http") as connect:
            connect.return_value.side_effect = [ops, cap] + [http({})] * 4
            record = execute(1, [case])
            self.assertEqual(record["skipped"], {})
            self.assertEqual(
                connect.return_value.call_args_list[4].args[1]["ifRevision"], "r-test"
            )
            self.assertEqual(connect.return_value.call_count, 6)

    def test_beads_upsert_signature_survives_skipped_fixture(self):
        from unittest.mock import call, patch

        from beads import execute

        rows = [self.by_id["core-absent-fresh"]]
        address = "sys/packages/core/update"
        inventory = http(
            [{"id": {"id": path}} for path in ("sys/packages/core/create", address)]
        )

        def signature(*names):
            return http(
                {
                    "body": {
                        "packageAuthority": "urn:core",
                        "signature": {"parameters": [{"name": n} for n in names]},
                    }
                }
            )

        for descriptor, expected in (
            (
                signature("upsert"),
                {"missingParameter": "ifAbsent", "packageAuthority": "urn:core"},
            ),
            (signature("upsert", "ifAbsent"), None),
            (
                http({}, 404, "application/problem+json"),
                "installed signature unavailable",
            ),
        ):
            with (
                self.subTest(expected=expected),
                patch("beads.connect_http") as connect,
            ):
                request = connect.return_value
                request.side_effect = [inventory, descriptor]
                capture = execute(1, rows)
                self.assertEqual(
                    request.call_args_list, [call("-/operations"), call(address)]
                )
                self.assertEqual(capture["updateDescriptor"], descriptor)
                result = report(rows, {**pin(rows), **capture})
                self.assertEqual(result["contractGaps"].get("core/update"), expected)
                self.assertEqual(
                    result["skipped"], {"core-absent-fresh": ["generic", "upsert"]}
                )
                self.assertEqual(result["executed"], 0)

        with patch("beads.connect_http") as connect:
            connect.return_value.return_value = http([])
            capture = execute(1, rows)
            connect.return_value.assert_called_once_with("-/operations")
            self.assertNotIn("updateDescriptor", capture)

    def test_closed_inventory(self):
        rows = [self.by_id["show-missing"]]
        data = {
            **pin(rows),
            "observations": {},
            "skipped": {"show-missing": ["offline"]},
        }
        self.assertEqual(report(rows, data)["passed"], 0)
        for change in (
            {"corpus": "changed"},
            {"skipped": {}},
            {"observations": {"show-missing": []}},
            {"skipped": {"other": ["x"]}},
        ):
            with self.assertRaises(ValueError):
                report(rows, data | change)

    def test_untrusted_capture(self):
        for data in ('{"x":2,"x":1}', "[NaN]", "[1e400]"):
            with self.assertRaises(ValueError):
                loads(data)

    def test_typed_equality(self):
        for actual, want in [
            (False, 0),
            (True, 1),
            ({}, {"x": None}),
            ({"x": None}, {"x": {"$absent": True}}),
            ([1, 1], {"$set": [1, 2]}),
            ([2, 1], {"$layers": [[1], [2]]}),
        ]:
            with self.assertRaises(ValueError):
                check(actual, want)
        check([1, 3, 2], {"$layers": [[1], [2, 3]]})

    def test_isolated_scalars_have_independent_effects(self):
        from harvest import SCALARS
        from run import CONTROLS

        for label, delta in SCALARS.items():
            self.assertEqual(len(delta), 1)
            case = self.by_id["scalar-edit-" + label]
            self.assertEqual(case["steps"][1]["arguments"]["body"]["value"], delta)
            self.assertLessEqual(
                delta.items(), case["steps"][2]["expect"]["value"]["body"].items()
            )
        for name, control in CONTROLS.items():
            if name.startswith("invalid-edit-"):
                self.assertIn(control, self.by_id)
                self.assertEqual(self.by_id[name]["steps"][-1]["same"], "original")

    def test_invalid_edit_must_leave_whole_state_intact(self):
        case = self.by_id["invalid-edit-owner"]
        resource = {
            "id": {"id": "demo-invalid-edit-owner-a", "rev": "1"},
            "body": {
                "title": "work a",
                "priority": 2,
                "status": "open",
                "dependencies": [],
            },
        }
        answers = [
            success(resource),
            http(resource),
            http(
                wire_problem(400, "invalid-parameter"),
                400,
                "application/problem+json",
            ),
            http(deepcopy(resource)),
        ]
        self.assertEqual(evaluate(case, answers), [])
        report_data = {
            **pin([case]),
            "observations": {case["id"]: answers},
            "skipped": {},
        }
        self.assertEqual(
            report([case], report_data)["inconclusive"],
            {"invalid-edit-owner": "scalar-edit-owner-limit"},
        )
        answers[-1]["body"]["body"]["title"] = "must roll back"
        self.assertTrue(evaluate(case, answers))

    def test_default_edge(self):
        a, b = ({"id": "demo-default-kind-" + n} for n in "ab")

        def seed(ref, name):
            return success(
                {
                    "id": ref,
                    "body": {
                        "title": "work " + name,
                        "priority": 2,
                        "status": "open",
                        "dependencies": [],
                    },
                }
            )

        answers = [
            seed(a, "a"),
            seed(b, "b"),
            success({"id": a, "body": {}}),
            http(
                {"id": a, "body": {"dependencies": [{"target": b, "kind": "blocks"}]}}
            ),
        ]
        case = self.by_id["default-kind"]
        self.assertEqual(evaluate(case, answers), [])
        self.assertTrue(evaluate(case, answers[:-1]))
        answers[-1]["body"]["body"]["dependencies"][0]["target"] = a
        self.assertTrue(evaluate(case, answers))

    def test_revision_winner_matches_storage(self):
        from grade import single_winner

        step = self.by_id["race-disjoint"]["steps"][2]
        target = step["parallel"][0]["arguments"]["target"]
        saved = {"original": {"id": dict(target, rev="r1")}}
        loss = http(
            {
                "callId": "lost",
                "cause": "c",
                "outcome": {
                    "kind": "fault",
                    "problem": wire_problem(412, "revision-mismatch"),
                },
            },
            412,
        )
        for winner in (0, 1):
            patch = step["parallel"][winner]["arguments"]["body"]["value"]
            stored = {
                "id": dict(target, rev="r2"),
                "body": {"title": "work a", "priority": 2, **patch},
            }
            replies = [loss, loss]
            replies[winner] = success(stored)
            single_winner(step, replies, http(stored), saved)
            malformed = deepcopy(replies)
            del malformed[1 - winner]["body"]["outcome"]["problem"]["retry"]
            with self.assertRaises(ValueError):
                single_winner(step, malformed, http(stored), saved)
            for bad in (
                dict(stored, id=dict(target, rev="r3")),
                dict(stored, body={"priority": 0, "title": "first"}),
            ):
                with self.assertRaises(ValueError):
                    single_winner(step, replies, http(bad), saved)
            with self.assertRaises(ValueError):
                single_winner(step, [success(stored)] * 2, http(stored), saved)
            with self.assertRaises(ValueError):
                single_winner(step, replies[::-1], http(stored), saved)

    def test_claim_race_checks_owner_and_error(self):
        from grade import single_winner

        step = self.by_id["race-claim"]["steps"][1]
        stored = {
            "id": step["parallel"][1]["arguments"]["issue"],
            "body": {
                "assignee": "urn:demo:bob",
                "leaseExpiresAt": "2030-01-01T00:00:00Z",
            },
        }
        loss = http(
            {
                "callId": "lost",
                "cause": "c",
                "outcome": {"kind": "failure", "error": {"kind": "already-claimed"}},
            },
            409,
        )
        replies = [loss, success(stored)]
        single_winner(step, replies, http(stored), {})
        with self.assertRaises(ValueError):
            single_winner(step, replies[::-1], http(stored), {})
        loss["body"]["outcome"]["error"]["kind"] = "closed"
        with self.assertRaises(ValueError):
            single_winner(step, replies, http(stored), {})

    def test_race_requires_effect(self):
        case = {"steps": self.by_id["race-opposite"]["steps"][2:]}
        attempts = case["steps"][0]["parallel"]
        for lost in (0, 1):
            args = attempts[lost]["arguments"]
            source, blocker = args["source"], args["target"]
            error = {
                "kind": "would-cycle",
                "source": source,
                "blocker": blocker,
                "blockerIsAncestor": False,
            }
            refusal = http(
                {
                    "callId": "c",
                    "cause": "d",
                    "outcome": {"kind": "failure", "error": error},
                },
                409,
            )
            winner = {
                "id": blocker,
                "body": {"dependencies": [{"kind": "blocks", "target": source}]},
            }
            loser = {"id": source, "body": {"dependencies": []}}
            calls = [success(winner)]
            calls.insert(lost, refusal)
            reads = [http(winner)]
            reads.insert(lost, http(loser))
            self.assertEqual(evaluate(case, [calls, *reads]), [])
            two_winners = list(calls)
            two_winners[lost] = success(loser)
            self.assertTrue(evaluate(case, [two_winners, *reads]))
            changed = deepcopy(reads)
            changed[lost]["body"]["body"]["dependencies"].append(
                {"target": blocker, "kind": "blocks"}
            )
            self.assertTrue(evaluate(case, [calls, *changed]))
            for j in (0, 1):
                for key in ("callId", "cause"):
                    with self.subTest(lost=lost, call=j, key=key):
                        altered = deepcopy(calls)
                        altered[j]["body"][key] = ""
                        self.assertTrue(evaluate(case, [altered, *reads]))
            with self.subTest(lost=lost, swapped=True):
                altered = deepcopy(calls)
                detail = altered[lost]["body"]["outcome"]["error"]
                detail["source"], detail["blocker"] = blocker, source
                self.assertTrue(evaluate(case, [altered, *reads]))
            for field, wrong in (
                ("source", blocker),
                ("blocker", source),
                ("blockerIsAncestor", 0),
            ):
                with self.subTest(lost=lost, field=field):
                    altered = deepcopy(calls)
                    detail = altered[lost]["body"]["outcome"]["error"]
                    del detail[field]
                    self.assertTrue(evaluate(case, [altered, *reads]))
                    detail[field] = wrong
                    self.assertTrue(evaluate(case, [altered, *reads]))

    def test_rejection_not_crash(self):
        step = {"expect": {"refuse": None}}
        for status in (401, 404, 503):
            with self.assertRaises(ValueError):
                grade(
                    step,
                    http(
                        wire_problem(status, "invalid-parameter"),
                        status,
                        "application/problem+json",
                    ),
                    {},
                )

    def test_readback_includes_metadata(self):
        step = {"get": "a", "expect": {"value": {"id": {"id": "a"}}}, "same": "before"}
        with self.assertRaises(ValueError):
            grade(
                step,
                http({"id": {"id": "a"}, "metadata": {"unexpected": True}}),
                {"before": {"id": {"id": "a"}}},
            )

    def test_local_identity(self):
        for extra in ({"rev": "r1"}, {"scope": "https://other.invalid/"}):
            with self.assertRaises(ValueError):
                check(
                    {"target": {"id": "demo-a", **extra}}, {"target": {"id": "demo-a"}}
                )

    def test_failed_positive_control(self):
        row = self.by_id["invalid-estimate"]
        denied = http(
            wire_problem(400, "invalid-parameter"),
            400,
            "application/problem+json",
        )
        missing = http(
            wire_problem(404, "resource-not-found"),
            404,
            "application/problem+json",
        )
        capture = {
            **pin([row]),
            "observations": {row["id"]: [denied, missing]},
            "skipped": {},
        }
        result = report([row], capture)
        self.assertEqual(result["passed"], 0)
        self.assertEqual(
            result["inconclusive"], {"invalid-estimate": "field-estimate-zero"}
        )

    def test_revision(self):
        saved = {"original": {"id": {"id": "a", "rev": "r1"}}}
        step = {"get": "a", "revision": "original", "expect": {"value": {}}}
        grade(step, http(saved["original"]), saved)
        with self.assertRaises(ValueError):
            grade(step, http({"id": {"id": "a", "rev": "r2"}}), saved)

    def test_claim_next_identifies_the_requesting_actor(self):
        steps = self.by_id["ready-assigned-only"]["steps"][-3:-1]
        claim, read = steps
        self.assertEqual(claim["op"], "issue/claim-next")
        self.assertEqual(claim["actor"], "alice")
        case = {"steps": steps}
        row = {"id": {"id": read["get"]}, "body": {"assignee": "urn:demo:alice"}}
        self.assertEqual(evaluate(case, [success(row), http(row)]), [])
        for actor in ("urn:demo:bob", "alice", ""):
            wrong = dict(row, body={"assignee": actor})
            for receipt, stored in ((wrong, row), (row, wrong), (wrong, wrong)):
                errors = evaluate(case, [success(receipt), http(stored)])
                self.assertIn("/assignee", " ".join(errors))

    def test_claim_next_does_not_bind_unrelated_reads(self):
        from grade import check_claim_holder

        steps = self.by_id["ready-assigned-only"]["steps"]
        claim, read, assigned = steps[-3:]
        other = http({"body": {"assignee": "someone"}})
        for separate in (assigned, dict(read, revision="prior")):
            check_claim_holder([claim, separate], 1, other)
        failed = next(s for s in steps if s.get("op") == "issue/claim-next")
        self.assertIn("failure", failed["expect"])
        check_claim_holder([failed, read], 1, other)

    def test_release_receipts_match_required_clears(self):
        for op in ("unclaim", "defer", "close", "reopen"):
            name = "lease-end-" + ("close" if op == "reopen" else op)
            steps = self.by_id[name]["steps"]
            i = next(i for i, s in enumerate(steps) if s.get("op") == "issue/" + op)
            step, read = steps[i : i + 2]
            case = {"steps": [step, read]}
            row = {"id": {"id": read["get"]}, "body": {}}
            self.assertEqual(evaluate(case, [success(row), http(row)]), [])
            retained = deepcopy(row)
            retained["body"]["startedAt"] = "2026-01-01T00:00:00Z"
            if op == "close":
                retained["body"]["assignee"] = "urn:demo:alice"
            self.assertEqual(evaluate(case, [success(retained), http(retained)]), [])
            for field in read["expect"]["value"]["body"]:
                with self.subTest(op=op, field=field):
                    stale = dict(row, body={field: "stale"})
                    errors = evaluate(case, [success(stale), http(row)])
                    self.assertIn("/" + field, " ".join(errors))

    def test_release_receipt_uses_only_adjacent_live_owner_read(self):
        from grade import check_release_receipt

        steps = self.by_id["lease-end-unclaim"]["steps"]
        i = next(i for i, s in enumerate(steps) if s.get("op") == "issue/unclaim")
        release, read = steps[i : i + 2]
        receipt = success({"body": {"assignee": "urn:demo:alice"}})
        for other in (
            dict(read, get="other"),
            dict(read, revision="historical"),
            dict(read, actor="bob"),
            {"op": "issue/ready"},
        ):
            check_release_receipt([release, other, read], 0, receipt)
        with self.assertRaisesRegex(ValueError, "/assignee"):
            check_release_receipt([release, read], 0, receipt)

    def test_transferred_claim_identifies_the_new_holder(self):
        def holder(target, actor):
            return {"id": target, "body": {"assignee": actor}}

        for name in ("former-claim", "former-heartbeat", "former-unclaim"):
            steps = self.by_id[name]["steps"][4:6]
            claim, read = steps
            self.assertEqual(claim["actor"], "bob")
            case = {"steps": steps}
            target = {"id": read["get"]}

            bob = holder(target, "urn:demo:bob")
            self.assertEqual(evaluate(case, [success(bob), http(bob)]), [])
            for wrong in ("bob", "urn:demo:alice", ""):
                with self.subTest(case=name, wrong=wrong):
                    other = holder(target, wrong)
                    for receipt, stored in ((other, bob), (bob, other), (other, other)):
                        errors = evaluate(case, [success(receipt), http(stored)])
                        self.assertIn("/assignee", " ".join(errors))

    def test_lease_renewal_preserves_fixture_principal_and_extends_expiry(self):
        from postgres import scenario

        case = self.by_id["lease-renew"]
        expiry = "2026-01-01T01:00:00Z"
        renewed = "2026-01-01T01:01:00Z"
        callers = {}

        def request(path, args=None, *, provenance=None, **context):
            if args is not None:
                (principal,) = provenance["principals"]
                callers[path] = principal["id"]
                body = {**args.get("body", {}), "dependencies": []}
                if path == "sys/packages/issue/claim":
                    body["assignee"] = principal["id"]
                return success({"id": {"id": "demo-lease-renew-a"}, "body": body})
            body = {"assignee": "urn:demo:alice", "leaseExpiresAt": expiry}
            if "sys/packages/issue/heartbeat" in callers:
                body.update(heartbeatAt="2026-01-01T00:01:00Z", leaseExpiresAt=renewed)
            return http({"id": {"id": path}, "body": body})

        trace = scenario(request, case)
        for op in ("claim", "heartbeat"):
            self.assertEqual(callers["sys/packages/issue/" + op], "urn:demo:alice")
        self.assertEqual(evaluate(case, trace), [])
        for field, wrong, error in (
            ("assignee", "alice", "/assignee"),
            ("assignee", "urn:demo:bob", "/assignee"),
            ("leaseExpiresAt", expiry, "lease did not advance"),
        ):
            with self.subTest(field=field, wrong=wrong):
                altered = deepcopy(trace)
                altered[-1]["body"]["body"][field] = wrong
                self.assertIn(error, " ".join(evaluate(case, altered)))

    def test_lease(self):
        saved = {"old": {"body": {"leaseExpiresAt": "2026-01-01T00:00:00Z"}}}
        step = {
            "get": "a",
            "expect": {"value": {"body": {"leaseExpiresAt": {"$later": "old"}}}},
        }
        with self.assertRaises(ValueError):
            grade(step, http(saved["old"]), saved)
        grade(step, http({"body": {"leaseExpiresAt": "2026-01-02T00:00:00Z"}}), saved)


class PairedControls(unittest.TestCase):
    def test_same_inputs_and_separate_observations(self):
        from paired import projected

        case = {
            "steps": [{"get": "demo-a", "expect": {"value": {"body": {"flag": False}}}}]
        }
        good = {"body": {"flag": False}}
        bad = {"body": {"flag": 0}}

        def invoke(step):
            self.assertEqual(step, {"get": "demo-a"})
            return 0, json.dumps(good), ""

        self.assertEqual(projected(case, invoke, lambda _: http(good)), [])
        self.assertTrue(projected(case, invoke, lambda _: http(bad)))
        self.assertTrue(
            projected(case, lambda _: (0, json.dumps(bad), ""), lambda _: http(good))
        )
        self.assertTrue(
            projected(case, lambda _: (1, json.dumps(good), ""), lambda _: http(good))
        )

    def test_pilot_inventory(self):
        from paired import PILOT, bd_args

        pilot = [c for c in corpus() if c["id"] in PILOT]
        self.assertEqual(len(pilot), 5)
        commands = [bd_args(step) for c in pilot for step in c["steps"]]
        self.assertEqual(len(commands), 49)
        self.assertEqual(sum(args[1:3] == ["core", "show"] for args in commands), 9)
        self.assertEqual(
            len({args[3] for args in commands if args[1:3] == ["issue", "dep"]}), 7
        )
        with self.assertRaises(ValueError):
            bd_args(
                {
                    "op": "issue/dep/add",
                    "arguments": {"source": {"id": "a", "rev": "pinned"}},
                }
            )


class CheckpointControls(unittest.TestCase):
    def test_pilot_rejects_evidence_drift(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        from checkpoint import plan, product

        rows = list(corpus())
        manifest = plan(rows)
        binary = "a" * 64
        capture = {"providerSha256": binary}
        pair = {
            **pin(rows),
            "binary": binary,
            **{
                mode: {name: [] for name in manifest["paired"]}
                for mode in ("cli", "http")
            },
        }
        passes = manifest["http"].copy()
        full = {
            "passedCases": passes,
            "passed": len(passes),
            "failed": 1,
            "inconclusive": {},
            "skipped": {},
        }
        with patch("checkpoint.report", return_value=full), redirect_stdout(StringIO()):
            self.assertEqual(product(rows, manifest, capture, pair, binary), 0)
            with self.assertRaises(ValueError):
                product(rows, manifest, capture, pair, "b" * 64)
            with self.assertRaises(ValueError):
                product(
                    rows, manifest, capture, {**pair, "snapshotSha256": binary}, binary
                )
            passes[0] = "unrelated"
            self.assertEqual(product(rows, manifest, capture, pair, binary), 1)
            passes[0] = manifest["http"][0]
            case = manifest["paired"][0]
            pair["cli"][case] = ["wrong value"]
            self.assertEqual(product(rows, manifest, capture, pair, binary), 1)
            del pair["cli"][case]
            with self.assertRaises(ValueError):
                product(rows, manifest, capture, pair, binary)


class HarvestControls(unittest.TestCase):
    def test_backend_inventory(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from crosswalk import ROUTES, backend_inventory, backend_links

        routes = backend_inventory()
        self.assertEqual(len(routes), 761)
        self.assertEqual({r for _, r in routes.values()}, ROUTES)
        self.assertTrue(backend_links(corpus()).keys() <= routes.keys())
        lines = Path(__file__).with_name("backend.tsv").read_text().splitlines()
        with TemporaryDirectory() as root:
            path = Path(root) / "backend.tsv"
            for bad in (lines[:-1], lines + lines[1:2], lines[:-1] + [lines[-1] + "?"]):
                path.write_text("\n".join(bad))
                with self.assertRaises(ValueError):
                    backend_inventory(path)

    def test_backend_contract_content_and_file_set(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from crosswalk import check_sources, source_manifest

        self.assertEqual(len(source_manifest()), 51)
        with TemporaryDirectory() as root:
            directory = Path(root)
            path = directory / "reader_contract.go"
            data = b"func RunReader(t *testing.T) { check(t, 1) }\n"
            expected = {path.name: sha256(data).hexdigest()}
            path.write_bytes(data)
            self.assertEqual(
                check_sources(directory, expected), [("RunReader", "reader")]
            )
            path.write_bytes(data.replace(b"1", b"2"))
            with self.assertRaisesRegex(ValueError, "reader_contract.go"):
                check_sources(directory, expected)
            path.write_bytes(data)
            extra = directory / "empty_contract.go"
            extra.write_bytes(b"package conformance\n")
            with self.assertRaisesRegex(ValueError, "empty_contract.go"):
                check_sources(directory, expected)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "reader_contract.go"):
                check_sources(directory, expected)

    def test_backend_mapping_rejects_valid_swaps(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from crosswalk import backend_inventory, backend_mapping

        routes = backend_inventory()
        cases = list(corpus())
        original, links = backend_mapping(cases)
        self.assertEqual(len(original), 89)
        self.assertEqual(len(links), 238)
        self.assertEqual(sum(routes[n][1] == "issue" for n in links), 203)
        self.assertEqual(sum(routes[n][1] == "core" for n in links), 35)
        self.assertEqual(
            links["RunBlockingAnnotatorReportsTheInboundDirection"],
            {"default": ["annotate-blocks"], "queue-views": ["view-inherited"]},
        )
        with TemporaryDirectory() as root:
            for name, field, left, right, verify in (
                ("backend.tsv", 2, "issue", "core", backend_inventory),
                (
                    "backend-links.tsv",
                    2,
                    "reject-foreign",
                    "missing-priority",
                    lambda p: backend_mapping(cases, p),
                ),
            ):
                with self.subTest(name=name):
                    rows = [
                        line.split("\t")
                        for line in Path(__file__)
                        .with_name(name)
                        .read_text()
                        .splitlines()
                    ]
                    prefix = "batch_apply" if name == "backend.tsv" else "RunBatchApply"
                    group = [row for row in rows if row[0].startswith(prefix)]
                    a = next(row for row in group if row[field] == left)
                    b = next(row for row in group if row[field] == right)
                    a[field], b[field] = b[field], a[field]
                    path = Path(root) / name
                    path.write_text("".join("\t".join(row) + "\n" for row in rows))
                    with self.assertRaisesRegex(ValueError, "review changed"):
                        verify(path)

    def test_replay_identity(self):
        saved = {}
        call = {"op": "core/update", "expect": {"value": {}}}
        original = success({"stamp": 1})
        grade(dict(call, remember="original"), original, saved)
        for mutation in (
            {"cause": "different"},
            {"callId": "other"},
            {"transaction": "new"},
            {"metadata": {"trace": 2}},
            {"outcome": {"kind": "success", "value": {"stamp": 2}}},
        ):
            replay = dict(call, replay="original")
            grade(replay, original, saved)
            with self.assertRaises(ValueError):
                grade(replay, http(original["body"] | mutation), saved)

    def test_reject_wrapped_conflict(self):
        step = {"op": "core/update", "expect": {"bare": "invalid-parameter"}}
        problem = wire_problem(400, "invalid-parameter")
        grade(step, http(problem, 400, "application/problem+json"), {})
        for extra in ({"callId": "oops"}, {"outcome": {}}, {"status": 412}):
            with self.assertRaises(ValueError):
                grade(step, http(problem | extra, 400, "application/problem+json"), {})

    def test_extended_pg_partitions_inventory(self):
        from contextlib import nullcontext

        from postgres import execute, expand_profile

        def request(path, args=None, **kwargs):
            return http({"id": {"rev": "real-revision"}})

        rows = list(corpus())
        result = execute(request, rows)
        original = deepcopy(result["observations"])
        expand_profile(lambda: nullcontext(request), rows, result)
        self.assertEqual(len(result["observations"]), 353)
        self.assertEqual(
            result["skipped"],
            {
                "missing-status": ["no-service-defaults"],
                "missing-priority": ["no-service-defaults"],
                "lease-renew": ["clock"],
                "heartbeat-expired": ["clock"],
                "reclaim-expired": ["clock"],
                **{
                    "unsupported-revision-" + k: ["unversioned"]
                    for k in ("update", "preview", "delete")
                },
            },
        )
        for name, evidence in original.items():
            self.assertEqual(evidence, result["observations"][name])

    def test_queue_fixtures_are_disjoint_and_read_only_after_seed(self):
        from unittest.mock import patch

        from beads import queue_case, queues

        rows = list(corpus())
        selected = [c for c in rows if queue_case(c)]
        self.assertEqual(len(selected), 12)
        self.assertFalse(queue_case(dict(selected[0], requires=["workflow", "clock"])))
        self.assertFalse(
            queue_case(
                dict(
                    selected[0],
                    steps=[
                        *selected[0]["steps"],
                        {"op": "issue/claim", "actor": "alice"},
                    ],
                )
            )
        )

        def fake_live(binary, subset):
            (case,) = subset
            self.assertEqual(case["requires"], [])
            return {
                "operations": ["sys/packages/issue/ready"],
                "snapshotSha256": "a" * 64,
                "observations": {},
                "skipped": {case["id"]: ["unsupported"]},
            }

        with patch("beads.live", side_effect=fake_live) as run:
            result = queues("bd", rows)
        self.assertEqual(run.call_count, len(selected))
        self.assertEqual(len(result["skipped"]), len(rows))
        self.assertEqual(result["skipped"]["ready-default"], ["unsupported"])
        self.assertEqual(
            result["skipped"]["claim-next"], ["outside isolated queue profile"]
        )
        self.assertTrue(all(c["requires"] == ["workflow"] for c in selected))
        for key, change in (("snapshotSha256", "b" * 64), ("operations", [])):
            fixture = fake_live(None, [dict(selected[0], requires=[])])
            with (
                patch("beads.live", side_effect=[fixture, fixture | {key: change}]),
                self.assertRaises(ValueError),
            ):
                queues("bd", selected)
        with self.assertRaises(ValueError):
            queues("bd", [])

    def test_isolate_global_queries_and_explain_skips(self):
        from contextlib import contextmanager

        from postgres import expand_profile

        used = []

        @contextmanager
        def fresh():
            calls = []
            used.append(calls)

            def request(path, args=None, **kwargs):
                calls.append(path)
                return http({})

            yield request

        names = {
            "ready-empty",
            "list-status",
            "type-task",
            "field-notes",
            "lease-renew",
            "missing-status",
        }
        rows = [c for c in corpus() if c["id"] in names]
        result = {"observations": {}, "skipped": dict.fromkeys(names)}
        expand_profile(fresh, rows, result)
        self.assertEqual(
            result["skipped"],
            {"lease-renew": ["clock"], "missing-status": ["no-service-defaults"]},
        )
        self.assertEqual(set(result["observations"]), names - result["skipped"].keys())
        self.assertEqual(len(used), 3)
        self.assertIn("sys/packages/core/create", used[0])
        self.assertCountEqual(
            [calls[-1] for calls in used[1:]],
            ["sys/packages/core/list", "sys/packages/issue/claim-next"],
        )

    def test_fence_encodes_literal_segments_once(self):
        from unittest.mock import patch

        from beads import connect_http

        with patch("beads.http.client.HTTPConnection") as client:
            conn = client.return_value
            conn.getresponse.return_value.read.return_value = b"{}"
            request = connect_http(9999)
            request(Intrinsic.OPERATIONS)
            request("-/operations")
            request("bdp/notes")
            request("bdp/-/list", revision="r/+")
            request("demo-1/%2D/-/-/call", {})
            with self.assertRaises(ValueError):
                request(Intrinsic.OPERATIONS, {})
            with self.assertRaises(ValueError):
                request(Intrinsic.OPERATIONS, revision="r")
            self.assertEqual(
                [call.args[:2] for call in conn.request.call_args_list],
                [
                    ("GET", "/-/operations"),
                    ("GET", "/%2D/operations"),
                    ("GET", "/bdp/notes"),
                    ("GET", "/bdp/%2D/list?revision=r%2F%2B"),
                    ("POST", "/demo-1/%252D/%2D/%2D/call/-/call"),
                ],
            )
            self.assertEqual(json.dumps(Intrinsic.OPERATIONS), '"-/operations"')

    def test_pinned_read_uses_saved_revision(self):
        from unittest.mock import patch

        from beads import connect_http
        from postgres import scenario

        with patch("beads.http.client.HTTPConnection") as client:
            reply = client.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = b'{"id":{"id":"a","rev":"one/+&?"}}'
            scenario(
                connect_http(9999),
                {
                    "steps": [
                        {"get": "a", "save": "first"},
                        {"get": "a", "revision": "first"},
                    ]
                },
            )
            self.assertEqual(
                client.return_value.request.call_args.args[:2],
                ("GET", "/a?revision=one%2F%2B%26%3F"),
            )

    def test_missing_setup_stops_dependent_writes(self):
        from postgres import scenario

        case = next(c for c in corpus() if c["id"] == "guarded-update")
        calls = []

        def request(path, args=None, **kwargs):
            calls.append(path)
            return http(
                wire_problem(404, "resource-not-found"),
                404,
                "application/problem+json",
            )

        answers = scenario(request, case)
        self.assertEqual(len(calls), 2)
        self.assertNotIn("sys/packages/core/update", calls)
        errors = evaluate(case, answers)
        self.assertTrue(any("wrong step count" in e for e in errors))
        self.assertTrue(any("resource-not-found" in e for e in errors))

    def test_repeated_pairs(self):
        from cases import KINDS

        names = {c["id"]: c for c in corpus()}
        for kind in KINDS:
            sequence = names["repeat-" + kind]["steps"]
            adds = [s["arguments"] for s in sequence if s.get("op") == "issue/dep/add"]
            self.assertEqual(len(adds), 2)
            self.assertEqual(adds[0], adds[1])
            self.assertEqual("metadata" in adds[0], kind != "parent-child")
            self.assertEqual(sequence[-3]["expect"], {"refuse": "resource-not-found"})
            self.assertEqual(
                [s["same"] for s in sequence if "same" in s],
                ["source", "target", "removed", "other"],
            )

    def test_expansion_dispatch(self):
        from harvest import expansion
        from postgres import execute

        keys = []

        def request(path, args=None, **context):
            if args is not None:
                keys.append(context["idempotencyKey"])
            return http({"id": {"id": "x", "rev": "real-revision"}})

        rows = list(corpus())
        result = execute(request, rows)
        names = [case.name for case in expansion()]
        self.assertEqual(len(names), 148)
        from checkpoint import plan

        names[1:1] = plan(rows)["http"]
        self.assertEqual(list(result["observations"]), names)
        self.assertEqual(len(result["skipped"]), 156)
        self.assertEqual(len(result["observations"]["race-opposite"][2]), 2)
        from collections import Counter

        repeats = [v for v in Counter(keys).values() if v > 1]
        self.assertEqual(repeats, [3])
        self.assertEqual(names[0], "ready-assigned-only")
        self.assertIn("core-sort", names)

    def test_diamond_uses_minimum_distance_and_rejects_a_second_visit(self):
        case = next(c for c in corpus() if c["id"] == "tree-loop-tracks")
        trees = [s for s in case["steps"] if s.get("op") == "issue/dep/tree"]
        want = trees[-1]["expect"]["value"]
        root, siblings, leaf = want["$layers"]
        a, b, c, d = root[0], siblings[0], siblings[1], leaf[0]
        check([a, c, b, d], want)
        for wrong in (
            [a, b, d, c],
            [a, b, c, c, d],
            [a, b, c, d, a],
            [a, b, c],
            [a, c, c, d],
        ):
            with self.assertRaises(ValueError):
                check(wrong, want)
        with self.assertRaises(ValueError):
            check([a, b, c, d], trees[0]["expect"]["value"])

    def test_beads_inventory_links(self):
        from crosswalk import backend_links

        rows = list(corpus())
        self.assertEqual(len(backend_links(rows)), 89)
        with self.assertRaises(ValueError):
            backend_links([c for c in rows if c["id"] != "lease-end-close"])

    def test_absence_guard_requires_positive_control(self):
        row = next(c for c in corpus() if c["id"] == "core-absent-plain")
        value = row["steps"][0]["expect"]["value"]
        responses = [
            success(value),
            http(value),
            http(
                wire_problem(400, "invalid-parameter"),
                400,
                "application/problem+json",
            ),
            http(value),
        ]
        capture = {
            **pin([row]),
            "updateDescriptor": http(
                {"body": {"signature": {"parameters": [{"name": "upsert"}]}}}
            ),
            "observations": {row["id"]: responses},
            "skipped": {},
        }
        result = report([row], capture)
        self.assertEqual(
            result["inconclusive"], {"core-absent-plain": "core-absent-fresh"}
        )
        self.assertEqual(result["passed"], 0)
        self.assertEqual(
            result["contractGaps"]["core/update"]["missingParameter"], "ifAbsent"
        )


class StartupControls(unittest.TestCase):
    def test_interrupt_before_postgres_ready(self):
        import signal
        from unittest.mock import patch

        from postgres import cluster

        with (
            patch("postgres.subprocess.Popen") as popen,
            patch("postgres.subprocess.run", side_effect=KeyboardInterrupt),
        ):
            child = popen.return_value.__enter__.return_value
            child.poll.return_value = None
            with self.assertRaises(KeyboardInterrupt), cluster("/db", "/root", {}):
                self.fail("opened before ready")
            child.send_signal.assert_called_once_with(signal.SIGINT)
            child.wait.assert_called_once_with(timeout=20)


class RelationshipRefControls(unittest.TestCase):
    def test_imported_comment_target(self):
        from relationship_refs import audit

        owners = {k: "urn:test:" + k for k in ("issue", "annotation", "memory")}
        families = {"annotation": {"AnnotationTarget": {}}, "issue": {}, "memory": {}}

        def record(name, t):
            return {"kind": "record", "properties": [{"name": name, "type": t}]}

        def operation(name):
            ref = {"authority": owners["annotation"], "type": "AnnotationTarget"}
            result = record(
                "body", record("target", {"kind": "link", "relationship": ref})
            )
            if name == "listComments":
                result = {"kind": "array", "element": result}
            return {
                "type": "Operation",
                "body": {
                    "memberName": name,
                    "signature": {"parameters": [], "success": result},
                },
            }, ref

        append, target = operation("addComment")
        timeline, _ = operation("listComments")
        rows = {"issue": [append], "annotation": [timeline], "memory": []}
        self.assertEqual(audit(owners, families, rows)["failures"], [])
        target["authority"] = owners["issue"]
        (failure,) = audit(owners, families, rows)["failures"]
        self.assertEqual(failure["unresolved"], target)
        self.assertEqual(
            failure["path"],
            "/body/signature/success/properties/0/type/properties/0/type/relationship",
        )
        families["issue"]["AnnotationTarget"] = {}
        (failure,) = audit(owners, families, rows)["failures"]
        self.assertNotIn("unresolved", failure)
        self.assertEqual(failure["expectedTarget"]["authority"], owners["annotation"])
        rows["annotation"] = []
        with self.assertRaisesRegex(ValueError, "missing comment"):
            audit(owners, families, rows)

    def test_graph_schema_positions(self):
        from relationship_refs import member_links, comment_target

        identity = {"authority": "urn:example", "memberName": "Comment"}
        edge = dict(identity, memberName="AnnotationTarget")
        link = {"kind": "link", "relationship": edge, "compact": True}
        record = {"kind": "record", "properties": [{"name": "target", "type": link}]}
        comment = {"packageAuthority": identity["authority"], "bodySchema": record}
        ref = {"kind": "type-ref", "id": identity}
        rep = {"kind": "rep", "body": ref}
        op = {"type": "Operation", "body": {
            "memberName": "addComment", "signature": {"parameters": [], "success": rep}
        }}
        self.assertEqual(comment_target(op, comment), edge)
        self.assertEqual(list(member_links(op)), [])
        ref["id"] = dict(identity, authority="urn:other")
        with self.assertRaisesRegex(ValueError, "wrong Comment"):
            comment_target(op, comment)
        ref["id"] = identity
        ref["arguments"] = [link]
        self.assertEqual(list(member_links(op)), [
            ("/body/signature/success/body/arguments/0/relationship", edge)])
        with self.assertRaisesRegex(ValueError, "wrong Comment"):
            comment_target(op, comment)
        descriptor = {"type": "RelationshipType", "body": {"bodySchema": record}}
        self.assertEqual(list(member_links(descriptor)), [
            ("/body/bodySchema/properties/0/type/relationship", edge)])

    def test_nested_schema_positions_only(self):
        from relationship_refs import member_links

        ref = {"authority": "urn:fixture", "type": "Edge"}
        link = {"kind": "link", "relationship": ref}
        nested = {
            "kind": "d-u",
            "arms": [
                {"tag": "none"},
                {
                    "tag": "yes",
                    "payload": {
                        "kind": "union",
                        "options": [{"kind": "set", "element": link}],
                    },
                },
            ],
        }
        op = {
            "type": "Operation",
            "body": {
                "signature": {
                    "parameters": [{"type": nested, "default": link}],
                    "failure": link,
                    "success": {"kind": "literal", "value": link},
                }
            },
        }
        self.assertEqual(
            list(member_links(op)),
            [
                (
                    "/body/signature/parameters/0/type/arms/1/payload/options/0/element/relationship",
                    ref,
                ),
                ("/body/signature/failure/relationship", ref),
            ],
        )
        bead = {
            "type": "BeadType",
            "body": {"bodySchema": {"kind": "record", "properties": [{"type": link}]}},
        }
        self.assertEqual(
            list(member_links(bead)),
            [("/body/bodySchema/properties/0/type/relationship", ref)],
        )
        nested["kind"] = "new"
        with self.assertRaisesRegex(ValueError, "review new"):
            list(member_links(op))


class IdentityControls(unittest.TestCase):
    def test_graph_binding_kind(self):
        from identities import bindings, compare, PACKAGES

        owners = {name: "urn:" + name for name in (*PACKAGES, "model")}
        expected = {("RelationshipType", owners["issue"], "Blocks"): "issue/Blocks"}
        edge = {"authority": owners["model"], "id": {"id": "local/7"},
                "type": "RelationshipType", "body": {
                    "memberName": "Blocks", "packageAuthority": owners["issue"]}}
        pkg = {"type": "Package", "id": {"id": "here"}, "authority": owners["model"],
               "body": {"packageAuthority": owners["issue"], "members": {"Blocks": edge["id"]}}}
        result = compare(owners, expected, [], [], relationships=[edge])
        self.assertEqual(result, {"matched": 1, "expected": 1, "invalid": [], "unmatched": []})
        self.assertEqual(bindings(owners, expected, [pkg], [], [], relationships=[edge])["errors"], [])
        self.assertEqual(compare(owners, expected, [edge], [])["matched"], 0)
        wrong = dict(edge, type="BeadType")
        self.assertTrue(bindings(owners, expected, [pkg], [wrong], [])["errors"])
        self.assertEqual(compare(owners, expected, [wrong], [])["matched"], 0)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            compare(owners, expected, [wrong], [], relationships=[edge])

    def test_public_reference(self):
        from identities import C0, ROOT, REPLAY_INPUTS, replay_gaps, reviewed_index, source_gaps

        path = ROOT / "conformance/v3/qualification/identities.json"
        digest = "917ea0eb85f0cc941aafb776109b98ec0eb3863bf5425a4df222ad5d02d434a6"
        index, members = reviewed_index(path, digest)
        self.assertEqual(len(members), 73)
        self.assertEqual(sum(k[0] == "Operation" for k in members), 50)
        sources = index["sources"]
        self.assertEqual(source_gaps(sources, C0)["changed"], sorted(REPLAY_INPUTS))
        self.assertFalse(any(replay_gaps(sources).values()))
        for key in REPLAY_INPUTS:
            changed = dict(sources)
            changed[key] = "0" * 64
            self.assertEqual(replay_gaps(changed)["changed"], [key])
        with self.assertRaises(ValueError):
            reviewed_index(path, "0" * 64)

    def test_match_identity_independently_of_mount(self):
        from identities import compare

        authorities = {
            name: "urn:fixture:" + name
            for name in ("model", "issue", "annotation", "memory")
        }
        key = ("BeadType", authorities["issue"], "Task")
        expected = {key: "issue/Task"}
        row = {
            "id": {"id": "actions/42"},
            "type": "BeadType",
            "authority": authorities["model"],
            "body": {"packageAuthority": authorities["issue"], "memberName": "Task"},
        }
        second = dict(row, id={"id": "other"})
        self.assertEqual(
            compare(authorities, expected, [row, second], [])["matched"], 1
        )
        with self.assertRaises(ValueError):
            compare(authorities, expected, [row, row], [])
        for change in (
            {"memberName": "task"},
            {"memberName": "issue/Task"},
            {"packageAuthority": authorities["memory"]},
            {"packageAuthority": {"scope": "uri", "id": authorities["issue"]}},
        ):
            result = compare(
                authorities, expected, [dict(row, body=row["body"] | change)], []
            )
            self.assertEqual(result["matched"], 0)
            self.assertEqual(result["unmatched"], ["issue/Task"])
            self.assertTrue(result["invalid"])
        self.assertEqual(
            compare(authorities, expected, [dict(row, authority="urn:other")], [])[
                "invalid"
            ][0]["pointers"],
            ["/authority"],
        )
        self.assertEqual(compare(authorities, expected, [], [])["matched"], 0)

    def test_exact_installations(self):
        from identities import PACKAGES, bindings, incomplete

        auth = {p: "urn:test:" + p for p in (*PACKAGES, "model")}
        expected = {("BeadType", auth[p], "Foo"): p + "/Foo" for p in PACKAGES}
        expected["Operation", auth["issue"], "archive/read"] = "issue/archive/read"

        def row(address, kind, owner, **body):
            return {
                "id": {"id": address},
                "type": kind,
                "authority": auth["model"],
                "body": {"packageAuthority": auth[owner], **body},
            }

        types = [
            row(str(i), "BeadType", p, memberName="Foo") for i, p in enumerate(PACKAGES)
        ]
        operations = [
            row("actions/42", "Operation", "issue", memberName="archive/read")
        ]
        packages = [
            row(p, "Package", p, members={"Foo": types[i]["id"]})
            for i, p in enumerate(PACKAGES)
        ]
        members = packages[0]["body"]["members"]
        members["archive/read"] = operations[0]["id"]
        alias = row("alias", "Package", "issue", members=members.copy())

        def check(selected):
            return bindings(auth, expected, selected, types, operations)

        self.assertFalse(incomplete(check(packages + [alias])))
        self.assertEqual(check(packages[1:])["missingPackages"], [auth["issue"]])
        for change, reason in (
            ({"id": "0"}, "wrong-target"),
            ({"id": "unknown"}, "unresolved"),
            ({"id": "actions/42", "rev": "1"}, "unresolved"),
            ({"id": "actions/42", "scope": "foreign"}, "unresolved"),
            (None, "missing"),
        ):
            table = alias["body"]["members"]
            if change:
                table["archive/read"] = change
            else:
                del table["archive/read"]
            self.assertEqual(
                check(packages + [alias])["errors"], [["alias", reason, "archive/read"]]
            )
        table["archive~1read"] = operations[0]["id"]
        self.assertIn(
            ["alias", "unknown", "archive~1read"], check(packages + [alias])["errors"]
        )
        members["Foo"] = types[1]["id"]
        self.assertEqual(check(packages)["unbound"], ["0"])
        with self.assertRaisesRegex(ValueError, "collision"):
            bindings(
                auth,
                expected | {("Operation", auth["issue"], "Foo"): "issue/Foo"},
                packages,
                types,
                operations,
            )

    def test_identity_artifact_pin(self):
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from identities import source_gaps, verified

        with TemporaryDirectory() as root:
            file = Path(root) / "member"
            file.write_bytes(b"one")
            digest = sha256(file.read_bytes()).hexdigest()
            self.assertEqual(verified(file, digest), b"one")
            file.write_bytes(b"two")
            with self.assertRaises(ValueError):
                verified(file, digest)
        result = source_gaps(
            {"specs/src/protocol.lumen.md": "0" * 64, "unrelated": "extra"}
        )
        self.assertEqual(result["changed"], ["specs/src/protocol.lumen.md"])
        self.assertEqual(result["unverified"], ["unrelated"])
        self.assertIn("specs/src/packages/issue/rc7/issue.lumen.md", result["missing"])


class ImportReads(unittest.TestCase):
    def setUp(self):
        from identities import PACKAGES, ROOT, reviewed_index
        from whole_reads import INDEX

        manifest, _ = reviewed_index(
            ROOT / "conformance/v3/qualification/identities.json", INDEX
        )
        self.auth = manifest["authorities"]

        def package(key, version="0.2.3"):
            return {
                "id": {"id": "mount/" + key, "rev": "r2"},
                "type": "Package",
                "authority": self.auth["model"],
                "body": {
                    "name": key,
                    "version": version,
                    "packageAuthority": self.auth[key],
                    "members": {},
                    "imports": {},
                },
            }

        self.packages = [
            package(p, "0.1.0" if p == "annotation" else "0.1.0-draft.1")
            for p in PACKAGES
        ]
        self.reads = {}
        for source in self.packages:
            address = source["id"]["id"]
            self.reads[address] = {}
            for alias in ("core", "model"):
                ref = {"id": "mount/" + alias}
                source["body"]["imports"][alias] = ref
                self.reads[address][alias] = package(alias)
        # The import uses an older revision, not the current Annotation map.
        self.issue = self.packages[0]
        self.issue["body"]["imports"]["annotation"] = {
            "id": "mount/annotation",
            "rev": "r1",
        }
        prior = package("annotation", "0.1.0")
        prior["id"]["rev"] = "r1"
        self.reads["mount/issue"]["annotation"] = prior

    def check(self):
        from identities import import_errors

        return import_errors(self.auth, self.packages, self.reads)

    def test_pinned_import_per_alias(self):
        alias = deepcopy(self.issue)
        alias["id"]["id"] = "extra"
        self.packages.append(alias)
        self.reads["extra"] = deepcopy(self.reads["mount/issue"])
        self.assertEqual(self.check(), [])
        self.reads["extra"]["annotation"]["id"]["rev"] = "r2"
        self.assertEqual(self.check(), [["extra", "annotation", "revision"]])

    def test_explicit_scope_and_version(self):
        ref = self.issue["body"]["imports"]["annotation"]
        target = self.reads["mount/issue"]["annotation"]
        ref["scope"] = None
        self.assertEqual(self.check(), [])
        ref["scope"] = "https://example.org/catalog/"
        self.assertTrue(self.check())
        target["id"]["scope"] = ref["scope"]
        self.assertEqual(self.check(), [])
        self.issue["body"]["version"] = "0.2.0"
        self.assertEqual(self.check(), [["mount/issue", None, "version"]])

    def test_foreign_pin_relative_to_observed_store(self):
        scope = "https://example.org/catalog/"
        ref = self.issue["body"]["imports"]["annotation"]
        target = self.reads["mount/issue"]["annotation"]
        ref["scope"] = scope
        self.assertTrue(self.check())  # Same ID and pin alone are insufficient.
        capture = {"observedScope": scope, "response": target}
        self.reads["mount/issue"]["annotation"] = capture
        for value in (None, scope):
            target["id"]["scope"] = value
            self.assertEqual(self.check(), [])
        target["id"]["scope"] = "https://other.example/"
        self.assertTrue(self.check())
        del target["id"]["scope"]
        self.assertEqual(self.check(), [])
        self.assertNotIn("scope", target["id"])
        capture["observedScope"] = scope + "other/"
        self.assertTrue(self.check())
        capture["observedScope"] = scope
        target["id"]["rev"] = "r2"
        self.assertTrue(self.check())
        target["id"]["rev"] = "r1"
        del ref["scope"]
        self.assertTrue(self.check())

    def test_unreadable_imports_are_incomplete_per_mount(self):
        from identities import incomplete

        reads = self.reads["mount/annotation"]
        for alias, status, code in (
            ("core", 404, "resource-not-found"),
            ("model", 403, "forbidden"),
        ):
            reads[alias] = {
                "type": f"tag:bdp.dev,2026:problem/{code}",
                "status": status,
                "title": "Cannot read package",
                "code": code,
                "retry": "never",
                "detail": "private diagnostic",
            }
        errors = self.check()
        self.assertEqual(
            errors,
            [
                ["mount/annotation", "core", "unverified-404"],
                ["mount/annotation", "model", "unverified-403"],
            ],
        )
        self.assertTrue(
            incomplete(
                {
                    "errors": [],
                    "missingPackages": [],
                    "unbound": [],
                    "importErrors": errors,
                }
            )
        )
        # Other mounts' successful reads cannot stand in for these two GETs.
        reads["model"] = deepcopy(self.reads["mount/memory"]["model"])
        reads["model"]["body"]["version"] = "9.0.0"
        self.assertEqual(
            self.check(), [errors[0], ["mount/annotation", "model", "identity"]]
        )

    def test_unreadable_pinned_import_in_foreign_scope(self):
        scope = "https://example.org/catalog/"
        self.issue["body"]["imports"]["annotation"]["scope"] = scope
        self.reads["mount/issue"]["annotation"] = {
            "observedScope": scope,
            "response": {
                "type": "tag:bdp.dev,2026:problem/resource-not-found",
                "status": 404,
                "title": "No such resource",
                "code": "resource-not-found",
                "retry": "never",
            },
        }
        self.assertEqual(
            self.check(), [["mount/issue", "annotation", "unverified-404"]]
        )

    def test_disagreeing_shared_import(self):
        from identities import incomplete

        core = self.reads["mount/memory"]["core"]
        core["body"]["members"]["unknown"] = {"id": "unexpected"}
        errors = self.check()
        self.assertTrue(errors)
        self.assertTrue(
            incomplete(
                dict(errors=[], missingPackages=[], unbound=[], importErrors=errors)
            )
        )

    def test_wrong_import_target(self):
        target = self.reads["mount/issue"]["annotation"]
        for path, key, value in (
            ("id", "id", "unrelated"),
            ("id", "scope", "https://other.example/"),
            ("body", "version", "9.0.0"),
            ("body", "packageAuthority", self.auth["memory"]),
        ):
            with self.subTest(key=key):
                saved = deepcopy(target[path])
                target[path][key] = value
                self.assertTrue(self.check())
                target[path] = saved
        target["authority"] = self.auth["issue"]
        self.assertTrue(self.check())

    def test_incomplete_and_redirected_reads(self):
        source = self.issue["body"]["imports"]
        ref = source.pop("annotation")
        target = self.reads["mount/issue"].pop("annotation")
        self.assertTrue(self.check())
        source["annotation"] = ref
        self.assertTrue(self.check())
        self.reads["mount/issue"]["annotation"] = target
        self.assertFalse(self.check())
        ref["id"] = target["id"]["id"] = "mount/memory"
        ref.pop("rev")
        self.assertTrue(self.check())


class TypeLookupControls(unittest.TestCase):
    def test_reclaim_lookup_requires_both_installed_controls_and_stable_reads(self):
        from type_lookup import lookup_index, lookup_report, reclaim_cases

        problem = wire_problem(400, "invalid-parameter")
        bare = http(problem, 400, "application/problem+json")
        fault = http(
            {
                "callId": "c",
                "cause": "b",
                "outcome": {"kind": "fault", "problem": problem},
            },
            400,
        )
        missing = http(
            wire_problem(404, "resource-not-found"), 404, "application/problem+json"
        )
        rows = list(reclaim_cases())
        authority = lookup_index()["authorities"]["issue"]
        self.assertEqual(
            {row["id"] for row in rows},
            {
                f"lookup-reclaim-{fixture}-{shape}"
                for fixture in ("empty", "held")
                for shape in ("direct", "masked", "negated")
            },
        )
        for row in rows:
            name = row["id"]
            held = "-held-" in name
            shape = name.split("-")[-1]
            steps = row["steps"]
            initial = http(
                {
                    "id": {"id": steps[-1]["get"]},
                    "body": {
                        "assignee": "urn:demo:alice",
                        "leaseExpiresAt": "2030-01-01T00:00:00Z",
                    },
                }
            )
            prefix = []
            if held:
                initial["body"].update(type="Task", authority=authority)
                created = steps[0]["arguments"]["body"]
                prefix = [
                    success(
                        {
                            "id": initial["body"]["id"],
                            "body": {**created, "dependencies": []},
                        }
                    ),
                    success(initial["body"]),
                ]
            read = initial if held else missing
            start = len(prefix) + 1
            for offset, member in enumerate(("Task", "Bug", "TaskX")):
                step = steps[start + 2 * offset]
                self.assertEqual(step["op"], "issue/reclaim")
                where = step["arguments"]["where"]
                self.assertEqual(len(where), 2 if shape == "masked" else 1)
                leaf = {
                    "kind": "is-type",
                    "match": "exact",
                    "type": {"type": member, "authority": authority},
                }
                if shape == "masked":
                    self.assertEqual(where[0]["field"], ["id", "id"])
                    self.assertEqual(where[0]["op"], "eq")
                    self.assertNotEqual(where[0]["value"], steps[-1]["get"])
                if shape == "negated":
                    leaf = {"kind": "not", "condition": leaf}
                self.assertEqual(where[-1], leaf)
            for refusal in (bare, fault):
                trace = prefix + [
                    read,
                    success([]),
                    read,
                    success([]),
                    read,
                    refusal,
                    read,
                ]
                data = {**pin([row]), "observations": {name: trace}, "skipped": {}}
                result = lookup_report([row], data)
                self.assertEqual(result["passed"], 1, result)
                self.assertEqual(
                    result["unresolvedPair"][name],
                    {
                        "status": 400,
                        "envelope": "bare-problem"
                        if refusal is bare
                        else "reply-fault",
                    },
                )
                for i, replacement in (
                    (start, refusal),
                    (start + 2, refusal),
                    (start + 4, success([])),
                ):
                    altered = trace.copy()
                    altered[i] = replacement
                    self.assertTrue(evaluate(row, altered), (name, i))
                blanket = trace.copy()
                blanket[start::2] = [refusal] * 3
                self.assertTrue(evaluate(row, blanket))
                for i in range(start + 1, len(trace), 2):
                    altered = trace.copy()
                    changed = deepcopy(initial)
                    changed["body"]["metadata"] = {"unexpected": True}
                    altered[i] = changed
                    self.assertTrue(evaluate(row, altered), (name, i))

    def test_unresolved_is_not_known_false(self):
        from type_lookup import cases

        invalid = http(
            wire_problem(400, "invalid-parameter"),
            400,
            "application/problem+json",
        )
        false_guard = http(
            {
                "callId": "c",
                "cause": "c",
                "outcome": {
                    "kind": "fault",
                    "problem": wire_problem(412, "precondition-failed"),
                },
            },
            412,
        )
        rows = list(cases())
        self.assertEqual(len(rows), 4)
        for case in rows:
            steps = case["steps"]
            initial = steps[0]["expect"]["value"]
            self.assertEqual(len(steps), 8)
            self.assertEqual(steps[2]["expect"], {"refuse": "invalid-parameter"})
            op = steps[2]["op"]
            if op == "core/update":
                mismatch = false_guard
                final = steps[6]["expect"]["value"]
                match = success(final)
            else:
                mismatch = success(0 if op == "stdlib/count" else [])
                final = initial
                match = success(1 if op == "stdlib/count" else [initial])
            trace = [
                success(initial),
                http(initial),
                invalid,
                http(initial),
                mismatch,
                http(initial),
                match,
                http(final),
            ]
            self.assertFalse(evaluate(case, trace))
            wrapped = deepcopy(false_guard)
            wrapped["status"] = 400
            wrapped["body"]["outcome"]["problem"] = invalid["body"]
            trace[2] = wrapped
            self.assertFalse(evaluate(case, trace))
            for i, wrong in (
                (
                    2,
                    http(
                        {**invalid["body"], "callId": "mixed"},
                        400,
                        "application/problem+json",
                    ),
                ),
                (2, false_guard),
                (2, mismatch),
                (4, invalid),
                (6, mismatch),
                (3, http({**initial, "metadata": {"changed": True}})),
            ):
                broken = trace.copy()
                broken[i] = wrong
                self.assertTrue(evaluate(case, broken))


class QueueViewControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from queue_views import queue_cases

        cls.rows = list(queue_cases())
        cls.by_id = {c["id"]: c for c in cls.rows}

    def test_distinct_profile(self):
        self.assertEqual(len(inventory(self.rows, queues=True)), 6)
        self.assertEqual(sum(len(c["steps"]) for c in self.rows), 121)
        with self.assertRaisesRegex(ValueError, "incomplete queue"):
            inventory(self.rows[1:], queues=True)
        with self.assertRaisesRegex(ValueError, "wrong corpus"):
            report(self.rows, pin(list(corpus())))

    def test_unknown_type_is_not_an_empty_success(self):
        for state in ("empty", "populated"):
            case = self.by_id["view-missing-" + state]
            probes = [
                s for s in case["steps"] if "BugX" in s.get("arguments", {}).values()
            ]
            self.assertEqual(len(probes), 5)
            for s in probes:
                with self.assertRaises(ValueError):
                    grade(s, success(0 if s["op"] == "issue/ready-count" else []), {})
                grade(
                    s,
                    http(
                        wire_problem(400, "invalid-parameter"),
                        400,
                        "application/problem+json",
                    ),
                    {},
                )

    def test_declared_supertype_and_exact_assignee(self):
        case = self.by_id["view-ancestry"]
        calls = [s for s in case["steps"] if s.get("op") == "issue/ready-count"]
        self.assertEqual([s["expect"]["value"] for s in calls], [3, 0, 2])
        for label, name in [("short", "Bug"), ("mounted", "sys/packages/issue/Bug")]:
            case = self.by_id["view-" + label]
            selected = next(
                s
                for s in case["steps"]
                if s.get("arguments")
                == {"excludeType": name, "assignee": "amy", "limit": 1}
            )
            self.assertEqual(
                selected["expect"]["value"]["$set"][0]["id"]["id"],
                "demo-view-" + label + "-a",
            )
            with self.assertRaises(ValueError):
                grade(
                    selected,
                    success(
                        [
                            {
                                "id": {"id": "demo-view-" + label + "-b"},
                                "body": {"ready": True},
                            }
                        ]
                    ),
                    {},
                )

    def test_correct_ids_require_computed_queue_fields(self):
        for op, field in [("ready", "ready"), ("blocked", "isBlocked")]:
            step = next(
                s
                for s in self.by_id["view-inherited"]["steps"]
                if s.get("op") == "issue/" + op
            )
            rows = step["expect"]["value"]["$set"]
            grade(step, success(list(reversed(rows))), {})
            for body in [{}, {field: False}, {field: 1}]:
                with self.subTest(op=op, body=body), self.assertRaises(ValueError):
                    grade(step, success([{**rows[0], "body": body}, *rows[1:]]), {})

    def test_inherited_is_not_direct(self):
        case = self.by_id["view-inherited"]
        annotations = [
            s for s in case["steps"] if s.get("op") == "issue/blocking-annotations"
        ]
        direct = annotations[1]["expect"]["value"]
        self.assertEqual(len(direct), 1)
        self.assertEqual(annotations[-1]["expect"]["value"], direct)
        grade(annotations[1], success(direct), {})
        with self.assertRaises(ValueError):
            grade(annotations[0], success(direct), {})
        with self.assertRaises(ValueError):
            grade(annotations[1], success([]), {})


class CoreEditControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core_edits import core_edits

        cls.rows = list(core_edits())
        cls.cases = {c["id"]: c["steps"] for c in cls.rows}

    def test_pinned_write_signatures(self):
        self.assertEqual(
            inventory(self.rows, edits=True),
            {"core/create": 12, "core/update": 25, "core/delete": 4},
        )
        self.assertEqual(sum(len(c["steps"]) for c in self.rows), 83)
        with self.assertRaisesRegex(ValueError, "wrong corpus"):
            report(self.rows, pin(list(corpus())))
        bad = deepcopy(self.rows)
        bad[0]["steps"][0]["arguments"]["scope"] = None
        with self.assertRaisesRegex(ValueError, "invalid core/create"):
            inventory(bad, edits=True)
        with self.assertRaisesRegex(ValueError, "incomplete Core edit"):
            inventory(self.rows[1:], edits=True)

    def test_metadata_presence_and_nested_replacement(self):
        for kind in ("merge", "replace", "jsonpatch"):
            body = {"id": {"id": f"demo-meta-{kind}-a"}, "body": {"title": "edited"}}
            if kind == "jsonpatch":
                meta = {
                    "empty": None,
                    "group": {"keep": False},
                    "items": [1, 2, 3],
                    "zero": 0,
                }
            else:
                meta = {"empty": None, "null": "", "group": {"new": True}, "items": []}
                if kind == "merge":
                    meta["zero"] = 0
            for step, reply in zip(
                self.cases["meta-" + kind][-2:], (success, http), strict=True
            ):
                grade(step, reply({**body, "metadata": meta}), {})
                bad_values = [dict(meta, empty=""), dict(meta, null=None)]
                if kind != "jsonpatch":
                    bad_values.append(dict(meta, group={"new": True, "keep": False}))
                if kind == "replace":
                    bad_values.append(dict(meta, zero=0))
                for bad in bad_values:
                    with self.assertRaises(ValueError):
                        grade(step, reply({**body, "metadata": bad}), {})

    def test_rollback_requires_a_working_edit_and_unchanged_state(self):
        for side in ("body", "metadata"):
            steps = self.cases["rollback-" + side]
            broken, unchanged, repaired = steps[3:6]
            self.assertEqual(unchanged["same"], "before")
            fixed = deepcopy(broken["arguments"])
            self.assertEqual(
                fixed[side]["operations"].pop(), {"op": "remove", "path": "/absent"}
            )
            self.assertEqual(fixed, repaired["arguments"])
            original = {
                "id": {"id": "demo-rollback-" + side + "-a"},
                "body": {"title": "work a"},
                "metadata": {"flag": False},
            }
            for delta in ({"body": {"title": "won"}}, {"metadata": {"flag": True}}):
                with self.assertRaisesRegex(ValueError, "state changed"):
                    grade(unchanged, http({**original, **delta}), {"before": original})

    def test_revision_precedes_predicate_even_on_noop(self):
        for mode, code in [
            ("both", "revision-mismatch"),
            ("current", "precondition-failed"),
        ]:
            steps = self.cases["revision-" + mode]
            saved = {
                "original": {"id": {"rev": "old"}},
                "edited": {"id": {"rev": "new"}},
            }

            def fault(reason):
                return http(
                    {
                        "callId": "x",
                        "cause": "y",
                        "outcome": {
                            "kind": "fault",
                            "problem": wire_problem(412, reason),
                        },
                    },
                    412,
                )

            grade(steps[4], fault(code), saved)
            wrong = "precondition-failed" if mode == "both" else "revision-mismatch"
            with self.assertRaises(ValueError):
                grade(steps[4], fault(wrong), saved)
            self.assertEqual(
                steps[4]["arguments"]["body"], steps[6]["arguments"]["body"]
            )
            self.assertEqual(steps[7]["same"], "edited")

    def test_missing_resource_is_not_a_false_guard(self):
        for mode in ("update", "preview", "delete"):
            steps = self.cases["missing-before-" + mode]
            self.assertEqual(steps[3]["expect"], {"refuse": "resource-not-found"})
            self.assertEqual(steps[6]["expect"], {"refuse": "precondition-failed"})
            args = deepcopy(steps[3]["arguments"])
            args["target"]["id"] += "a"
            self.assertEqual(args, steps[6]["arguments"])


class DependencyInputControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from dependency_inputs import dependency_cases

        cls.rows = list(dependency_cases())

    def test_inventory_and_independent_pin(self):
        from bindings import binding_cases

        self.assertEqual(len(inventory(self.rows, dependencies=True)), 7)
        self.assertEqual(len(self.rows), 35)
        self.assertEqual(sum(len(c["steps"]) for c in self.rows), 374)
        for other in (list(corpus()), list(binding_cases())):
            with self.assertRaisesRegex(ValueError, "wrong corpus"):
                report(self.rows, pin(other))
        with self.assertRaisesRegex(ValueError, "incomplete dependency"):
            inventory(self.rows[:-1], dependencies=True)

    def test_one_fault_with_control_and_unchanged_endpoints(self):
        examples = 0
        for case in self.rows:
            steps = case["steps"]
            for i, step in enumerate(steps):
                if "bare" not in step["expect"]:
                    continue
                examples += 1
                positive = steps[i + 3]
                self.assertEqual(positive["op"], step["op"])
                self.assertIn("value", positive["expect"])
                for shift in (1, 2):
                    before, after = steps[i - 3 + shift], steps[i + shift]
                    self.assertEqual(before["save"], after["same"])
                    self.assertEqual(before["get"], after["get"])
                bad, good = step["arguments"], positive["arguments"]
                sentinel = object()
                self.assertEqual(
                    sum(
                        bad.get(k, sentinel) != good.get(k, sentinel)
                        for k in bad.keys() | good.keys()
                    ),
                    1,
                )
        self.assertEqual(examples, 30)

    def test_reject_faulty_test_inputs(self):
        rows = deepcopy(self.rows)
        case = next(c for c in rows if c["id"] == "arg-add-null-type")
        step = next(s for s in case["steps"] if "bare" in s["expect"])
        step["arguments"]["type"] = "blocks"
        with self.assertRaisesRegex(ValueError, "one dependency input fault"):
            inventory(rows, dependencies=True)
        step["arguments"].update(type=None, unknown=True)
        with self.assertRaisesRegex(ValueError, "one dependency input fault"):
            inventory(rows, dependencies=True)

    def test_refusal_is_before_dispatch(self):
        step = next(s for c in self.rows for s in c["steps"] if "bare" in s["expect"])
        problem = wire_problem(400, "invalid-parameter")
        grade(step, http(problem, 400, "application/problem+json"), {})
        wrapped = {
            "callId": "a",
            "cause": "b",
            "outcome": {"kind": "fault", "problem": problem},
        }
        for answer in [
            success([]),
            http(wrapped, 400),
            http(dict(problem, callId="x"), 400, "application/problem+json"),
        ]:
            with self.assertRaises(ValueError):
                grade(step, answer, {})

    def test_mutation_or_blanket_refusal_loses_credit(self):
        case = next(c for c in self.rows if c["id"] == "arg-count-null-type")
        answers = []
        for step in case["steps"]:
            if "bare" in step["expect"]:
                bad = len(answers)
                answers.append(
                    http(
                        wire_problem(400, "invalid-parameter"),
                        400,
                        "application/problem+json",
                    )
                )
                continue
            value = deepcopy(step["expect"]["value"])
            if step.get("op") == "core/create":
                value["body"]["dependencies"] = []
            answers.append(http(value) if "get" in step else success(value))
        self.assertEqual(evaluate(case, answers), [])
        for offset in (1, 2):
            changed = deepcopy(answers)
            changed[bad + offset]["body"]["body"]["priority"] = 4
            self.assertIn("state changed", " ".join(evaluate(case, changed)))
        answers[bad + 3] = answers[bad]
        self.assertTrue(evaluate(case, answers))

    def test_longer_anchor_cannot_supply_exact_reads(self):
        for case in self.rows:
            if not case["id"].startswith("exact-"):
                continue
            step = case["steps"][-3]
            value = step["expect"]["value"]
            grade(step, success(value), {})
            with self.assertRaises(ValueError):
                grade(step, success(2 if value == 1 else value + value), {})


class BindingControls(unittest.TestCase):
    def test_isolated_metadata_selection(self):
        from unittest.mock import patch

        from beads import metadata, metadata_case, queue_case
        from bindings import binding_cases

        for rows, count in ((list(corpus()), 7), (list(binding_cases()), 3)):
            selected = [c for c in rows if metadata_case(c)]
            self.assertEqual(len(selected), count)
            self.assertFalse(any(queue_case(c) for c in selected))
            self.assertFalse(
                metadata_case(dict(selected[0], requires=["workflow", "clock"]))
            )
            self.assertFalse(
                metadata_case(
                    dict(
                        selected[0],
                        steps=[
                            *selected[0]["steps"],
                            {"actor": "alice", "op": "issue/claim"},
                        ],
                    )
                )
            )
            missing = ["sys/packages/issue/metadata/compare-and-set"]
            fixture = {"skipped": {c["id"]: missing for c in selected}}
            with patch("beads.live", return_value=fixture) as live:
                captured = metadata("binary", rows)
            live.assert_called_once_with(
                "binary", [dict(c, requires=[]) for c in selected]
            )
            self.assertEqual(len(captured["skipped"]), len(rows))
            for case in selected:
                self.assertEqual(captured["skipped"][case["id"]], missing)
                self.assertEqual(case["requires"], ["workflow"])

    def test_argument_inventory(self):
        from beads import queue_case
        from bindings import binding_cases

        rows = list(binding_cases())
        self.assertEqual(len(inventory(rows, bindings=True)), 5)
        self.assertEqual(sum(len(c["steps"]) for c in rows), 96)
        self.assertEqual(sum(map(queue_case, rows)), 3)
        self.assertNotEqual(pin(rows), pin(list(corpus())))
        with self.assertRaisesRegex(ValueError, "wrong corpus"):
            report(rows, pin(list(corpus())))
        step = rows[0]["steps"][2]
        for args in ({}, {"limit": 1, "offset": 1}):
            step["arguments"] = args
            with self.assertRaisesRegex(ValueError, "one argument fault"):
                inventory(rows, bindings=True)

    def test_binding_traces(self):
        from bindings import binding_cases

        problem = http(
            wire_problem(400, "invalid-parameter"),
            400,
            "application/problem+json",
        )
        wrapped = http(
            {
                "callId": "x",
                "cause": "y",
                "outcome": {"kind": "fault", "problem": problem["body"]},
            },
            400,
        )
        for case in binding_cases():
            with self.subTest(case=case["id"]):
                before = None
                holder = None
                responses = []
                for step in case["steps"]:
                    if "bare" in step["expect"]:
                        responses.append(problem)
                        continue
                    value = deepcopy(step["expect"]["value"])
                    if step.get("op") == "core/create":
                        value["body"]["dependencies"] = []
                    if step.get("op") == "issue/claim":
                        holder = "urn:demo:" + step["actor"]
                        value["body"]["assignee"] = holder
                    if step.get("op") == "issue/unclaim":
                        holder = None
                    if "get" in step:
                        if step.get("same"):
                            value = deepcopy(before)
                        value.setdefault("id", {"id": step["get"]})
                        value.setdefault("body", {})
                        if holder:
                            value["body"]["assignee"] = holder
                        if value["body"].get("assignee") == {"$clear": True}:
                            del value["body"]["assignee"]
                        if step.get("save"):
                            before = deepcopy(value)
                        responses.append(http(value))
                    else:
                        responses.append(success(value))
                self.assertFalse(evaluate(case, responses))
                i = responses.index(problem)
                self.assertEqual(case["steps"][i]["op"], case["steps"][i + 2]["op"])
                for bad in (
                    wrapped,
                    success(None),
                    http(
                        wire_problem(400, "malformed-request"),
                        400,
                        "application/problem+json",
                    ),
                ):
                    changed = deepcopy(responses)
                    changed[i] = bad
                    self.assertTrue(evaluate(case, changed))
                changed = deepcopy(responses)
                changed[i + 1]["body"]["metadata"] = {"lane": "mutated"}
                self.assertTrue(evaluate(case, changed))
                responses[i + 2] = problem
                self.assertTrue(evaluate(case, responses))


class GraphValueControls(unittest.TestCase):
    def test_declared_paths_and_no_projection(self):
        rows = [c for c in corpus() if c["requires"] == ["graph"]]
        self.assertEqual(len(rows), 3)
        for case in rows:
            (step,) = [s for s in case["steps"] if s.get("op") == "stdlib/graph"]
            want = step["expect"]["value"]
            nodes = list(reversed(want["nodes"]["$set"]))
            edges = [
                {
                    **edge,
                    "type": "parent"
                    if edge["pointer"] == "/parent"
                    else "dependencies/target",
                }
                for edge in reversed(want["edges"]["$set"])
            ]
            value = {"nodes": nodes, "edges": edges}
            grade(step, success(value), {})
            for i in range(len(nodes)):
                for extra in (None, {}):
                    with self.subTest(case=case["id"], node=i, representation=extra):
                        bad = deepcopy(value)
                        bad["nodes"][i]["representation"] = extra
                        with self.assertRaisesRegex(ValueError, "representation"):
                            grade(step, success(bad), {})
            for i in range(len(edges)):
                for wrong in (None, "blocks", edges[i]["pointer"]):
                    with self.subTest(case=case["id"], edge=i, wrong=wrong):
                        bad = deepcopy(value)
                        edge = bad["edges"][i]
                        if wrong is None:
                            del edge["type"]
                        else:
                            edge["type"] = wrong
                        with self.assertRaisesRegex(ValueError, "type"):
                            grade(step, success(bad), {})


class GraphProfileControls(unittest.TestCase):
    def setUp(self):
        from graph_profile import MEMBERS, execute
        from label_lifecycle import authorities

        self.execute = execute
        self.rows = list(corpus())
        self.owners = authorities()
        self.inventory = []
        self.points = {}
        self.writes = []
        for op, member in MEMBERS.items():
            path = "sys/packages/" + op
            row = {
                "id": {"id": path},
                "type": "Operation",
                "authority": self.owners["model"],
                "body": {
                    "packageAuthority": self.owners[op.split("/")[0]],
                    "memberName": member,
                    "signature": {"parameters": [], "success": {}},
                    "safe": True,
                },
            }
            self.inventory.append(row)
            self.points[path] = http(deepcopy(row))
        self.graph = "sys/packages/stdlib/graph"

    def request(self, path, args=None):
        if args is not None:
            self.writes.append(path)
            return http({}, 501)
        if path is Intrinsic.OPERATIONS:
            return http(self.inventory)
        return self.points.get(path, http({}, 404))

    def test_inventory_and_identically_named_graph_member(self):
        from unittest.mock import patch

        from beads import connect_http
        from graph_profile import verify

        self.inventory[0]["id"]["id"] = "-/operations"
        with patch("beads.http.client.HTTPConnection") as client:
            conn = client.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"

            def answer():
                method, route = conn.request.call_args.args[:2]
                if method == "POST" or route.startswith("/demo-"):
                    return b"{}"
                if route == "/-/operations":
                    return json.dumps(self.inventory).encode()
                if route == "/%2D/operations":
                    return json.dumps(self.inventory[0]).encode()
                return json.dumps(self.points[route[1:]]["body"]).encode()

            response.read.side_effect = answer
            capture = self.execute(connect_http(9999), self.rows)
            routes = [call.args[:2] for call in conn.request.call_args_list]
            self.assertEqual(routes.count(("GET", "/-/operations")), 1)
            self.assertEqual(routes.count(("GET", "/%2D/operations")), 1)
            self.assertEqual(routes.count(("POST", "/%2D/operations/-/call")), 3)
            self.assertNotIn(("POST", "/-/operations/-/call"), routes)
            verify(self.rows, json.loads(json.dumps(capture)))

    def test_absent_graph_runs_no_setup(self):
        self.inventory.pop(0)
        capture = self.execute(self.request, self.rows)
        self.assertEqual(self.writes, [])
        result = report(self.rows, {**pin(self.rows), **capture})
        self.assertEqual(result["executed"], 0)
        self.assertEqual(result["skipped"]["graph-all"], ["stdlib/graph"])

    def test_conflicts_before_writes_and_on_replay(self):
        from graph_profile import verify

        for fault in (
            "authority",
            "member",
            "outer",
            "duplicate",
            "collision",
            "foreign",
            "missing",
            "drift",
            "setup",
        ):
            with self.subTest(fault=fault):
                inventory, points = deepcopy((self.inventory, self.points))
                row = inventory[0]
                if fault == "authority":
                    row["body"]["packageAuthority"] = self.owners["issue"]
                elif fault == "member":
                    row["body"]["memberName"] = "other"
                elif fault == "outer":
                    row["authority"] = self.owners["stdlib"]
                elif fault == "duplicate":
                    inventory.append({**row, "id": {"id": "another"}})
                elif fault == "collision":
                    inventory[1]["id"] = row["id"]
                elif fault == "foreign":
                    row["id"]["scope"] = "https://example.org"
                elif fault == "missing":
                    del points[self.graph]
                elif fault == "drift":
                    points[self.graph]["body"]["body"]["safe"] = 1
                else:
                    points["sys/packages/core/create"]["status"] = 404

                def request(path, args=None, *, inventory=inventory, points=points):
                    self.assertIsNone(args)
                    return (
                        http(inventory)
                        if path is Intrinsic.OPERATIONS
                        else points.get(path)
                    )

                with self.assertRaises(ValueError):
                    self.execute(request, self.rows)
                capture = {
                    "graphProfile": {"inventory": http(inventory), "points": points}
                }
                with self.assertRaisesRegex(
                    ValueError, "descriptor|ambiguous|address|GET"
                ):
                    verify(self.rows, capture)

    def test_use_installed_address_and_keep_failed_cases(self):
        installed = "mount/actual"
        self.inventory[0]["id"]["id"] = installed
        self.points[installed] = http(deepcopy(self.inventory[0]))
        before = pin(self.rows)
        capture = {**before, **self.execute(self.request, self.rows)}
        self.assertEqual(self.writes.count(installed), 3)
        self.assertNotIn(self.graph, self.writes)
        self.assertEqual(pin(self.rows), before)
        result = report(self.rows, capture)
        self.assertEqual(len(result["skipped"]), 358)
        self.assertEqual(
            set(result["failures"]), {"graph-parent", "graph-reverse", "graph-all"}
        )
        for mutation in ("point", "binding", "skip"):
            changed = deepcopy(capture)
            data = changed["graphProfile"]
            if mutation == "point":
                data["points"][installed]["body"]["metadata"] = {}
            elif mutation == "binding":
                data["bindings"]["stdlib/graph"] = self.graph
            else:
                del changed["observations"]["graph-all"]
                changed["skipped"]["graph-all"] = ["unsupported"]
            with self.assertRaises(ValueError):
                report(self.rows, changed)


class RetirementControls(unittest.TestCase):
    def setUp(self):
        from retirement import reusable_cases

        self.rows = list(reusable_cases())
        self.scope = {"revisionModel": "unversioned", "idModel": "reusable"}
        self.cap = http(
            {"id": {"id": "sys/capabilities"}, "body": {"scope": self.scope}}
        )

    def test_same_requests_separate_profiles(self):
        original = [c for c in corpus() if c["requires"] == ["retirement"]]
        self.assertEqual(len(original), 10)
        self.assertNotEqual(pin(original)["corpus"], pin(self.rows)["corpus"])
        inventory(self.rows, retirement=True)
        for old, new in zip(inputs(original), inputs(self.rows), strict=True):
            self.assertEqual(old["id"], new["id"])
            self.assertEqual(old["steps"], new["steps"])
        for old, new in zip(original, self.rows, strict=True):
            self.assertEqual(old["steps"][-1]["expect"], {"missing": 410})
            self.assertEqual(new["steps"][-1]["expect"], {"missing": 404})
            step = new["steps"][-3]
            self.assertEqual(step["op"], "core/delete")
            value = {
                "affected": [step["arguments"]["target"]],
                "dryRun": False,
                "cascadeRequired": False,
            }
            grade(step, success(value), {})
            for rev in (None, "tombstone"):
                wrong = deepcopy(value)
                wrong["affected"][0]["rev"] = rev
                with self.assertRaisesRegex(ValueError, "rev"):
                    grade(step, success(wrong), {})

    def test_scope_checked_before_writes_and_replay(self):
        from unittest.mock import patch
        from beads import execute

        capture = {
            **pin(self.rows),
            "observations": {},
            "skipped": {c["id"]: ["unavailable"] for c in self.rows},
        }
        with self.assertRaises(ValueError):
            report(self.rows, capture)
        capture["capabilities"] = self.cap
        self.assertEqual(report(self.rows, capture)["passed"], 0)
        for field, value in (("revisionModel", "versioned"), ("idModel", "permanent")):
            with self.subTest(field=field), patch.dict(self.scope, {field: value}):
                with self.assertRaises(ValueError):
                    report(self.rows, capture)
                with patch("beads.connect_http") as connect:
                    request = connect.return_value
                    request.side_effect = [http([]), self.cap]
                    with self.assertRaises(ValueError):
                        execute(1, self.rows)
                    self.assertEqual(
                        [call.args for call in request.call_args_list],
                        [("-/operations",), ("sys/capabilities",)],
                    )


class EntryPinControls(unittest.TestCase):
    def setUp(self):
        self.owner = {"id": "demo-owner", "rev": "before"}
        self.entry = {
            "source": deepcopy(self.owner),
            "dependency": {"target": {"id": "demo-target"}, "kind": "blocks"},
        }
        expected = deepcopy(self.entry)
        del expected["source"]["rev"]
        self.steps = [
            {"actor": "alice", "get": "demo-owner"},
            {
                "actor": "alice",
                "op": "issue/dep/edges",
                "arguments": {},
                "expect": {"value": {"$set": [expected]}},
            },
        ]
        self.answers = [
            http({"id": self.owner, "body": {}}),
            success([self.entry]),
        ]

    def test_candidate_blocking_read_and_witness_scope(self):
        import entry_pins as pins

        op = "issue/listBlockingDependencies"
        self.steps[-1]["op"] = op
        self.steps.insert(1, {"actor": "alice", "op": op, "arguments": {}})
        self.answers.insert(1, success([]))
        self.assertNotIn(op, pins.READS | pins.SAFE)
        self.assertNotIn("issue/blocking-annotations", pins.CANDIDATE_SAFE)
        self.assertIsNone(pins.inspect(self.steps, self.answers, 2, "versioned"))

        def examine(model):
            return pins.inspect(self.steps, self.answers, 2, model, safe=pins.CANDIDATE_SAFE)

        self.assertEqual(examine("versioned"), {"get": 1})
        self.entry["source"]["rev"] = "other"
        with self.assertRaisesRegex(ValueError, "differs from owner"):
            examine("versioned")
        del self.entry["source"]["rev"]
        with self.assertRaisesRegex(ValueError, "source/rev"):
            examine("versioned")
        del self.owner["rev"]
        self.assertEqual(examine("unversioned"), {"get": 1})
        self.entry["source"]["rev"] = None
        with self.assertRaisesRegex(ValueError, "omitted"):
            examine("unversioned")
        del self.entry["source"]["rev"]
        self.steps[1]["op"] = "issue/claim"
        self.assertIsNone(examine("unversioned"))
        self.steps[1].update(op=op, actor="bob")
        self.assertIsNone(examine("unversioned"))

    def test_candidate_entry_evidence_exclusions(self):
        import entry_pins as pins

        self.steps[1]["op"] = "issue/listBlockingDependencies"
        rows = [{"id": "read", "steps": self.steps}]
        data = {"observations": {}}

        def compare():
            return pins.compare(
                rows, data, "versioned", {"providerSha256": "a" * 64, "corpus": "test"},
                pins.CANDIDATE_READS, pins.CANDIDATE_SAFE,
            )

        self.assertEqual(compare()["excludedReads"], {"skipped": 1})
        data["observations"]["read"] = self.answers[:1]
        self.assertEqual(compare()["excludedReads"], {"notReached": 1})
        data["observations"]["read"] = self.answers
        self.assertEqual(compare()["byOperation"], {"issue/listBlockingDependencies": 1})
        self.steps[0]["revision"] = "before"
        self.assertEqual(compare()["excludedReads"], {"noWitness": 1})
        self.assertEqual(compare()["matchedEntries"], 0)

    def test_candidate_entry_capture_lock(self):
        from candidate_admission import INDEX, VERSION
        from candidate_cases import selection
        from entry_pins import candidate
        from identities import C0, reviewed_index

        index, _ = reviewed_index(C0 / "combined-identities.json", INDEX)
        rows = selection()["suites"]["views"]
        capture = dict(
            pin(rows), specHashes=index["sources"], suite="views", candidateIndex=INDEX,
            providerSha256="a" * 64, service=http({"version": VERSION}),
            capabilities=http({"scope": {"revisionModel": "unversioned"}}),
            observations={}, skipped={c["id"]: ["fixture unavailable"] for c in rows},
        )
        result = candidate(capture, "unversioned", "views")
        self.assertGreater(result["excludedReads"]["skipped"], 0)
        self.assertEqual(result["matchedEntries"], 0)
        with self.assertRaisesRegex(ValueError, "revision model"):
            candidate(capture, "versioned", "views")
        for key in ("candidateIndex", "corpus", "suite", "specHashes", "providerSha256"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                candidate(dict(capture, **{key: "wrong"}), "unversioned", "views")

    def test_queue_reads_keep_the_current_owner(self):
        from entry_pins import inspect

        self.steps[-1]["op"] = "issue/blocking-annotations"
        for op in ("issue/ready", "issue/ready-count", "issue/blocked"):
            self.steps.insert(-1, {"actor": "alice", "op": op, "arguments": {}})
            self.answers.insert(-1, success(0 if op == "issue/ready-count" else []))
        self.assertEqual(inspect(self.steps, self.answers, 4, "versioned"), {"get": 1})
        self.entry["source"]["rev"] = "wrong"
        with self.assertRaisesRegex(ValueError, "source/rev"):
            inspect(self.steps, self.answers, 4, "versioned")
        self.steps[1]["actor"] = "bob"
        self.assertIsNone(inspect(self.steps, self.answers, 4, "versioned"))
        self.steps[1].update(actor="alice", op="issue/claim-next")
        self.assertIsNone(inspect(self.steps, self.answers, 4, "versioned"))

    def test_unobserved_source_cannot_mask_a_bad_sibling(self):
        from entry_pins import inspect

        other = deepcopy(self.entry)
        other["source"] = {"id": "other", "rev": "other-rev"}
        expected = self.steps[1]["expect"]["value"]["$set"]
        expected.append({**other, "source": {"id": "other"}})
        entries = self.answers[1]["body"]["outcome"]["value"]
        entries.append(other)
        for model in ("versioned", "unversioned"):
            if model == "unversioned":
                for ref in (self.owner, self.entry["source"], other["source"]):
                    del ref["rev"]
            for op in ("issue/dep/edges", "issue/blocking-annotations"):
                self.steps[1]["op"] = op
                for _ in range(2):
                    entries.reverse()
                    self.assertIsNone(inspect(self.steps, self.answers, 1, model))
                    self.entry["source"]["rev"] = "wrong"
                    with self.assertRaisesRegex(ValueError, "source/rev"):
                        inspect(self.steps, self.answers, 1, model)
                    self.entry["source"] = deepcopy(self.owner)

    def test_missing_owner_still_requires_the_declared_revision_shape(self):
        from entry_pins import inspect

        for model in ("versioned", "unversioned"):
            self.entry["source"]["rev"] = None
            with self.assertRaisesRegex(ValueError, "source/rev"):
                inspect(self.steps[1:], self.answers[1:], 0, model)
        del self.entry["source"]["rev"]
        with self.assertRaisesRegex(ValueError, "source/rev"):
            inspect(self.steps[1:], self.answers[1:], 0, "versioned")
        self.assertIsNone(inspect(self.steps[1:], self.answers[1:], 0, "unversioned"))

    def test_owner_revision_is_exact(self):
        from entry_pins import inspect

        for op in ("issue/dep/edges", "issue/blocking-annotations"):
            self.steps[-1]["op"] = op
            self.entry["source"] = deepcopy(self.owner)
            self.assertEqual(
                inspect(self.steps, self.answers, 1, "versioned"), {"get": 1}
            )
            for wrong in (None, "after", False):
                self.entry["source"]["rev"] = wrong
                with self.assertRaisesRegex(ValueError, "source/rev"):
                    inspect(self.steps, self.answers, 1, "versioned")
            del self.entry["source"]["rev"]
            with self.assertRaisesRegex(ValueError, "source/rev"):
                inspect(self.steps, self.answers, 1, "versioned")

    def test_omission_is_distinct_from_null(self):
        from entry_pins import inspect

        del self.owner["rev"]
        for wrong in (None, "etag"):
            self.entry["source"]["rev"] = wrong
            with self.assertRaisesRegex(ValueError, "omitted"):
                inspect(self.steps, self.answers, 1, "unversioned")
        del self.entry["source"]["rev"]
        self.assertEqual(
            inspect(self.steps, self.answers, 1, "unversioned"), {"get": 1}
        )
        with self.assertRaisesRegex(ValueError, "missing owner revision"):
            inspect(self.steps, self.answers, 1, "versioned")

    def test_matching_but_wrong_id_is_not_a_witness(self):
        from entry_pins import inspect

        self.owner["id"] = self.entry["source"]["id"] = "demo-target"
        with self.assertRaises(ValueError):
            inspect(self.steps, self.answers, 1, "versioned")

    def test_intervening_edit_replaces_or_invalidates_witness(self):
        from entry_pins import inspect

        edit = {
            "actor": "alice",
            "op": "core/update",
            "arguments": {"target": {"id": "demo-owner"}},
        }
        self.steps.insert(1, edit)
        self.answers.insert(
            1, success({"id": {**self.owner, "rev": "after"}, "body": {}})
        )
        with self.assertRaisesRegex(ValueError, "source/rev"):
            inspect(self.steps, self.answers, 2, "versioned")
        self.entry["source"]["rev"] = "after"
        self.assertEqual(inspect(self.steps, self.answers, 2, "versioned"), {"edit": 1})
        for change in (
            {"actor": "bob"},
            {"replay": "first"},
            {"key": "k"},
            {"op": "issue/dep/add"},
        ):
            self.steps[1] = {**edit, **change}
            self.assertIsNone(inspect(self.steps, self.answers, 2, "versioned"))

    def test_declared_model_and_capture_coverage(self):
        from entry_pins import audit

        rows = list(corpus())
        capture = {
            **pin(rows),
            "providerSha256": "a" * 64,
            "observations": {},
            "skipped": {c["id"]: ["isolated"] for c in rows},
            "capabilities": http({"body": {"scope": {"revisionModel": "unversioned"}}}),
        }
        with self.assertRaisesRegex(ValueError, "differs from discovery"):
            audit(rows, capture, "versioned")
        result = audit(rows, capture, "unversioned")
        self.assertEqual(result["matchedEntries"], 0)
        self.assertGreater(result["excludedReads"]["skipped"], 0)


class WholeReadControls(unittest.TestCase):
    def setUp(self):
        from whole_reads import INDEX, ROOT, reviewed_index

        index, _ = reviewed_index(
            ROOT / "conformance/v3/qualification/identities.json", INDEX
        )
        self.authority = index["authorities"]["issue"]
        self.rep = {
            "id": {"id": "demo-type-task-a"},
            "authority": self.authority,
            "type": "Task",
            "provenance": {"committedAt": "2026-01-01T01:00:00.123456789+01:00"},
            "body": {
                "title": "work a",
                "status": "open",
                "priority": 2,
                "dependencies": [],
                "children": [],
                "dependents": [],
                "blockedBy": [],
                "blocks": [],
                "blockedByCount": 0,
                "isBlocked": False,
                "ready": True,
                "labels": [],
                "comments": [],
                "createdBy": "alice",
                "updatedAt": "2026-01-01T00:00:00.1234567890Z",
            },
        }

    def check_body(self):
        from whole_reads import inspect_read

        return inspect_read(
            http(self.rep), "demo-type-task-a", self.rep["type"], self.authority
        )

    def test_inherited_fields_and_rollups(self):
        self.assertEqual(self.check_body(), {})
        self.rep["type"] = "Epic"
        self.assertEqual(
            set(self.check_body()),
            {"/body/totalChildren", "/body/closedChildren", "/body/closeable"},
        )
        self.rep["body"].update(totalChildren=0, closedChildren=0, closeable=True)
        for name in ("comments", "labels", "createdBy", "updatedAt"):
            saved = self.rep["body"].pop(name)
            self.assertEqual(self.check_body(), {"/body/" + name: "missing"})
            self.rep["body"][name] = saved
        self.rep["body"].update(priority=False, isBlocked=0, comments=None)
        self.assertEqual(
            set(self.check_body()),
            {"/body/priority", "/body/isBlocked", "/body/comments"},
        )

    def test_commit_instant_precision(self):
        self.rep["body"]["updatedAt"] = "2026-01-01T00:00:00.123456788Z"
        self.assertIn("/body/updatedAt", self.check_body())
        self.rep.pop("provenance")
        self.assertEqual(self.check_body(), {})
        self.rep["body"]["updatedAt"] = "2026-01-01T00:00:00"
        self.assertIn("/body/updatedAt", self.check_body())

    def test_write_target_independent_of_both_responses(self):
        from write_reads import audit

        rows = list(corpus())
        write = deepcopy(self.rep)
        capture = {
            **pin(rows),
            "providerSha256": "a" * 64,
            "observations": {"type-task": [success(write), http(self.rep)]},
            "skipped": {c["id"]: ["isolated"] for c in rows if c["id"] != "type-task"},
        }
        result = audit(rows, capture)
        self.assertEqual((result["checked"], result["failed"]), (1, 0))
        self.assertEqual(result["excluded"]["replay"], 1)
        self.assertGreater(result["excluded"]["differentCaller"], 0)
        write["body"].pop("ready")
        self.assertEqual(
            audit(rows, capture)["failures"][0]["differences"], ["/body/ready"]
        )
        write.pop("id")
        self.assertEqual(audit(rows, capture)["failed"], 1)
        self.rep["id"] = write["id"] = {"id": "wrong"}
        self.assertIn("/id/id", audit(rows, capture)["failures"][0]["differences"])
        capture["observations"]["type-task"].pop()
        self.assertEqual(
            audit(rows, capture)["unfinished"], [{"case": "type-task", "step": 1}]
        )

    def test_write_sets_sequences_and_scalar_types(self):
        from write_reads import compare

        resource = self.rep["id"]["id"]
        refs = [{"id": "a"}, {"id": "b"}]
        self.rep["body"].update(children=refs, comments=refs)
        write = deepcopy(self.rep)
        write["body"]["children"] = refs[::-1]
        self.assertEqual(compare(write, self.rep, resource, True), [])
        self.assertEqual(compare(write, self.rep, resource, False), ["/body/children"])
        write["body"]["children"].append(refs[0])
        write["body"].update(comments=refs[::-1], ready=1)
        self.assertEqual(
            compare(write, self.rep, resource, True),
            ["/body/children", "/body/comments", "/body/ready"],
        )
        self.assertEqual(compare(None, self.rep, resource, True), [""])

    def test_grade_independence_and_scope(self):
        from whole_reads import audit

        rows = list(corpus())
        capture = {
            **pin(rows),
            "providerSha256": "a" * 64,
            "observations": {"type-task": [success(self.rep), http(self.rep)]},
            "skipped": {c["id"]: ["isolated"] for c in rows if c["id"] != "type-task"},
        }
        self.assertEqual(audit(rows, capture)["failed"], 0)
        self.rep["body"].pop("labels")
        self.assertEqual(report(rows, capture)["passedCases"], ["type-task"])
        self.rep.pop("authority")
        result = audit(rows, capture)
        self.assertEqual(result["checked"], 1)
        self.assertEqual(
            set(result["failures"][0]["errors"]), {"/authority", "/body/labels"}
        )
        self.rep["type"] = "task"
        self.assertIn("/type", audit(rows, capture)["failures"][0]["errors"])
        capture["observations"]["type-task"][-1] = http(
            {}, 404, "application/problem+json"
        )
        outcome = audit(rows, capture)
        self.assertEqual(outcome["checked"], 0)
        self.assertEqual(
            outcome["unexpectedStatus"],
            [{"case": "type-task", "step": 2, "expected": 200, "actual": 404}],
        )
        capture["observations"]["type-task"].pop()
        self.assertEqual(audit(rows, capture)["notReached"], 1)
        capture["snapshotSha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "wrong snapshot"):
            audit(rows, capture)


class LabelLifecycleControls(unittest.TestCase):
    def capture(self):
        from label_lifecycle import INDEX, authorities

        owners = authorities()
        data = {
            "format": "label-lifecycle-v1",
            "index": INDEX,
            "providerSha256": "a" * 64,
            "exchanges": [],
        }
        target = {"id": "demo-label-target"}
        refs = []

        def emit(path, value, args=None, revision=None, status=200):
            if args is not None:
                value = {"outcome": {"kind": "success", "value": value}}
            data["exchanges"].append(
                deepcopy(
                    {
                        "request": [path, args, revision],
                        "response": {"status": status, "body": value},
                    }
                )
            )

        def task():
            return {"id": {**target, "rev": "r1"}, "body": {"labels": refs}}

        inventory = [
            {
                "id": {"id": path},
                "body": {"packageAuthority": owners[package], "memberName": member},
            }
            for path, package, member in [
                ("x/create", "core", "create"),
                ("x/add", "annotation", "addLabels"),
                ("x/remove", "annotation", "removeLabels"),
            ]
        ]
        emit("-/operations", inventory)
        for row in inventory:
            emit(row["id"]["id"], row)
        emit(
            "x/create",
            task(),
            {
                "type": "Task",
                "authority": owners["issue"],
                "requestedId": {"kind": "exact", "value": target["id"]},
                "body": {"title": "Label target"},
            },
        )
        emit(target["id"], task())
        survivors = []
        retired = []
        for i, name in enumerate(("area/cli", "area%2Fcli")):
            args = {"labels": [name], "refs": [target]}
            for j in range(2):
                key = f"applications/{i}-{j}"
                label = {
                    "id": {"id": key, "rev": "r2"},
                    "type": "Label",
                    "authority": owners["annotation"],
                    "body": {"target": target, "name": name},
                }
                emit("x/add", [label], args)
                emit("x/add", [label], args)
                emit(key, label)
                refs.append({"id": key})
                emit(target["id"], task())
                if j == 0:
                    retired.append(label)
                    emit("x/remove", [refs.pop()], args)
                    emit(target["id"], task())
                    emit("x/remove", [], args)
                    emit(key, {"code": "resource-erased"}, status=410)
                    emit(target["id"], task())
                else:
                    survivors.append(label)
        for label in survivors:
            emit(label["id"]["id"], label)
        for label in retired:
            key = label["id"]["id"]
            emit(key, {"code": "resource-erased"}, status=410)
            emit(key, label, revision="r2")
        return data

    def test_lifecycle(self):
        from label_lifecycle import replay

        data = self.capture()
        self.assertEqual(
            replay(data),
            {"applications": 4, "live": 2, "retained": 2, "providerSha256": "a" * 64},
        )
        for i in range(len(data["exchanges"])):
            damaged = deepcopy(data)
            damaged["exchanges"][i]["response"]["status"] = 503
            with self.subTest(step=i), self.assertRaises(ValueError):
                replay(damaged)

    def test_reusable_label_lifecycle(self):
        from label_lifecycle import replay

        data = self.capture()
        data["format"] = "label-lifecycle-reusable-v1"
        with self.assertRaises(ValueError):
            replay(data)
        rows = data["exchanges"]
        rows[:] = [r for r in rows if r["request"][2] is None]
        scope = {"revisionModel": "unversioned", "idModel": "reusable"}
        rows.insert(
            0,
            {
                "request": ["sys/capabilities", None, None],
                "response": {"status": 200, "body": {"body": {"scope": scope}}},
            },
        )
        for row in rows:
            response = row["response"]
            if response["status"] == 410:
                response.update(status=404, body={"code": "resource-not-found"})
            body = response["body"]
            if "outcome" in body:
                body = body["outcome"]["value"]
            for item in body if isinstance(body, list) else [body]:
                if isinstance(item.get("id"), dict):
                    item["id"].pop("rev", None)
        self.assertEqual(
            replay(data),
            {
                "applications": 4,
                "live": 2,
                "retained": None,
                "providerSha256": "a" * 64,
            },
        )
        for i in range(len(rows)):
            damaged = deepcopy(data)
            damaged["exchanges"][i]["response"]["status"] = 503
            with self.subTest(step=i), self.assertRaises(ValueError):
                replay(damaged)
        with self.assertRaises(ValueError):
            replay(dict(data, format="label-lifecycle-v1"))
        for key, value in [("revisionModel", "versioned"), ("idModel", "permanent")]:
            previous = scope[key]
            scope[key] = value
            with self.assertRaises(ValueError):
                replay(data)
            scope[key] = previous
        adds = [
            row["response"]["body"]["outcome"]["value"][0]
            for row in rows
            if row["request"][0] == "x/add" and row["request"][1] is not None
        ]
        original = adds[2]["id"]
        adds[2]["id"] = adds[0]["id"]
        with self.assertRaisesRegex(ValueError, "reused application ID"):
            replay(data)
        adds[2]["id"] = original
        adds[0]["id"]["rev"] = "invented"
        with self.assertRaises(ValueError):
            replay(data)

    def test_lifecycle_mutations(self):
        from label_lifecycle import replay

        for what in (
            "identity",
            "repeat",
            "pin",
            "revision",
            "labels",
            "name",
            "missing",
            "extra",
            "query",
            "absent",
        ):
            data = self.capture()
            trace = data["exchanges"]

            def responses(path):
                return [r["response"]["body"] for r in trace if r["request"][0] == path]

            adds = [
                r["outcome"]["value"][0] for r in responses("x/add") if "outcome" in r
            ]
            tasks = responses("demo-label-target")
            if what == "identity":
                adds[2]["id"] = adds[0]["id"]
            elif what == "repeat":
                adds[1]["id"]["rev"] = "r3"
            elif what == "pin":
                trace[-1]["response"]["body"]["body"]["name"] = "wrong"
            elif what == "revision":
                tasks[1]["id"]["rev"] = "advanced"
            elif what == "labels":
                tasks[2]["body"]["labels"] = [{"id": "orphan"}]
            elif what == "name":
                adds[4]["body"]["name"] = "area/cli"
            elif what == "missing":
                trace.pop()
            elif what == "extra":
                trace.append(trace[-1])
            elif what == "query":
                trace[-1]["request"][2] = None
            elif what == "absent":
                responses("x/remove")[2]["outcome"]["value"].append({"id": "orphan"})
            with self.subTest(what=what), self.assertRaises(ValueError):
                replay(data)


class CascadeControls(unittest.TestCase):
    def setUp(self):
        import cascade
        from label_lifecycle import authorities

        self.c = cascade
        self.rows = list(cascade.cases())
        self.key = self.rows[0]["id"]
        self.paths = {}
        owners = self.owners = authorities()
        params = {
            "core/create": ["requestedId", "type", "body"],
            "annotation/label/add": ["refs", "labels"],
            "core/delete": [
                "target",
                "ifRevision",
                "precondition",
                "cascade",
                "dryRun",
            ],
        }
        for op, member in cascade.MEMBERS.items():
            path = "installed/" + op
            self.paths[path] = dict(
                id=dict(id=path),
                authority=owners["model"],
                type="Operation",
                body=dict(
                    memberName=member,
                    packageAuthority=owners[op.split("/")[0]],
                    limitsFor="0.2.3",
                    signature=dict(
                        parameters=[dict(name=k) for k in params[op]], success={}
                    ),
                ),
            )
        self.scope = dict(idModel="permanent", revisionModel="versioned")
        self.writes = 0

    def discovery(self, path, args=None, **kw):
        if args is not None:
            self.writes += 1
            self.fail("unexpected write")
        if path == "sys/capabilities":
            return http(dict(body=dict(scope=self.scope)))
        if path is Intrinsic.OPERATIONS:
            return http(deepcopy(list(self.paths.values())))
        return http(deepcopy(self.paths[path]))

    def test_preflight(self):
        def run():
            return self.c.execute(self.discovery, self.rows)

        self.scope["revisionModel"] = "unversioned"
        with self.assertRaisesRegex(ValueError, "unsupported ID"):
            run()
        self.scope["idModel"] = "reusable"
        body = self.paths["installed/core/delete"]["body"]
        body["limits"] = {"precondition": False}
        data = run()
        self.assertIn(
            self.key,
            self.c.cascade_report(self.rows, {**pin(self.rows), **data})["skipped"],
        )
        body["limits"] = {}
        body["signature"]["parameters"].pop()
        with self.assertRaisesRegex(ValueError, "signature"):
            run()
        del self.paths["installed/core/delete"]
        self.assertEqual(run()["skipped"][self.key], ["core/delete"])
        self.assertEqual(self.writes, 0)

    def fixture(self, versioned):
        from unittest.mock import patch

        target = self.c.TASK
        if not versioned:
            self.scope = dict(idModel="reusable", revisionModel="unversioned")
        status, code = (
            (410, "resource-erased") if versioned else (404, "resource-not-found")
        )

        def fault(n, reason):
            return http(
                dict(
                    callId="c",
                    cause="c",
                    outcome=dict(kind="fault", problem=wire_problem(n, reason)),
                ),
                n,
            )

        def ref(key, rev="live"):
            return dict(id=key, rev=rev) if versioned else dict(id=key)

        def owner(*labels):
            return dict(
                type="Task",
                authority=self.owners["issue"],
                id=ref(target),
                body=dict(
                    self.c.CREATE["body"],
                    comments=[],
                    labels=[dict(id=k) for k in labels],
                ),
            )

        def label(k):
            return dict(
                type="Label",
                authority=self.owners["annotation"],
                id=ref(k),
                body=dict(name=k, target=dict(id=target)),
            )

        def deleted(keys, dry):
            affected = [dict(id=k) if dry else ref(k, "gone") for k in keys]
            return success(dict(dryRun=dry, cascadeRequired=True, affected=affected))

        keys = [target, "seed", "late"]
        absent = http(wire_problem(status, code), status, "application/problem+json")
        pair = [http(owner("seed")), http(label("seed"))]
        answers = [
            success(owner()),
            http(owner()),
            success([label("seed")]),
            http(label("seed")),
            http(owner("seed")),
            deleted(keys[:2], True),
            *deepcopy(pair),
            fault(409, "referential-integrity"),
            *deepcopy(pair),
            success([label("late")]),
            http(label("late")),
            http(owner("seed", "late")),
            absent,
            absent,
            absent,
        ]
        if versioned:
            for k in keys:
                old = owner() if k == target else label(k)
                answers.append(
                    http(dict(old, id=ref(k, "gone"), retired=True, body=None))
                )
            answers.extend([fault(409, "identity-taken"), absent, absent, absent])
        else:
            answers.extend([success(owner()), http(owner()), absent, absent])

        def request(path, args=None, **kw):
            if (path in self.paths and args is None) or path in (
                "sys/capabilities",
                "-/operations",
            ):
                return self.discovery(path)
            return deepcopy(answers.pop(0))

        race = [fault(status, code), deleted(keys[::-1], False)]
        with patch.object(self.c, "compete", return_value=race):
            data = self.c.execute(request, self.rows)
        self.assertEqual(answers, [])
        return {**pin(self.rows), **data}

    def test_replay(self):
        for versioned in (True, False):
            data = self.fixture(versioned)
            grade = self.c.cascade_report
            self.assertEqual(grade(self.rows, data)["passed"], 1)
            for mutate in (
                lambda r: r[5][0][1].update(cascade=True),
                lambda r: r[6][1]["body"]["body"].update(priority=0),
                lambda r: r[10][1]["body"]["body"].update(name="changed"),
                lambda r: r[14][0]["parallel"][1][1].update(cascade=False),
                lambda r: r[14][1].__setitem__(0, r[14][1][1]),
                lambda r: r[14][1][1]["body"]["outcome"]["value"]["affected"].pop(),
                lambda r: r[14][1][1]["body"]["outcome"]["value"]["affected"][0].update(
                    id="seed"
                ),
                lambda r: r[16].__setitem__(1, r[3][1]),
                lambda r: (
                    r[18][1]["body"].update(retired=False)
                    if versioned
                    else r[19][1]["body"]["body"].update(labels=[dict(id="seed")])
                ),
                lambda r: (
                    r[18][1]["body"].update(authority="other")
                    if versioned
                    else r[0][1]["body"]["outcome"]["value"].update(authority="other")
                ),
                lambda r: r.pop(),
            ):
                damaged = deepcopy(data)
                mutate(damaged["observations"][self.key])
                self.assertEqual(grade(self.rows, damaged)["failed"], 1)
            data["points"]["installed/core/delete"]["body"]["memberName"] = "other"
            with self.assertRaisesRegex(ValueError, "descriptor mismatch"):
                grade(self.rows, data)


class ReleaseGuardControls(unittest.TestCase):
    def setUp(self):
        import release_guard as handoff
        from label_lifecycle import authorities

        self.profile = handoff
        self.rows = list(handoff.cases())
        (self.case,) = self.rows
        self.ops = {}
        owners = authorities()
        for op, member in handoff.MEMBERS.items():
            names = sorted(
                {
                    k
                    for step in self.case["steps"]
                    if step.get("op") == op
                    for k in step["arguments"]
                }
            )
            path = "installed/" + op
            self.ops[path] = dict(
                id={"id": path},
                type="Operation",
                authority=owners["model"],
                body=dict(
                    packageAuthority=owners[op.split("/")[0]],
                    memberName=member,
                    signature=dict(
                        parameters=[dict(name=k) for k in names], success={}
                    ),
                ),
            )
        self.calls = []
        self.answers = []
        for i, owner in enumerate([None, "alice", None, "bob", "bob", "bob", None]):
            body = dict(title="work a", status="open", priority=2, dependencies=[])
            if owner:
                body.update(
                    assignee="urn:demo:" + owner, leaseExpiresAt="2099-01-01T00:00:00Z"
                )
            whole = dict(
                id={"id": "demo-release-guard-a", "rev": str([1, 2, 3, 4, 4, 4, 5][i])},
                body=body,
            )
            reply = success(deepcopy(whole))
            if i in (4, 5):
                reply["status"] = 409 if i == 4 else 412
                reply["body"]["outcome"] = (
                    dict(kind="failure", error=dict(kind="not-owner"))
                    if i == 4
                    else dict(
                        kind="fault", problem=wire_problem(412, "precondition-failed")
                    )
                )
            self.answers.extend([reply, http(whole)])

    def request(self, path, args=None, **context):
        if path is Intrinsic.OPERATIONS:
            return http(list(self.ops.values()))
        if path in self.ops and args is None:
            return http(deepcopy(self.ops[path]))
        if args is not None:
            self.calls.append(
                (path, args, context["provenance"]["principals"][0]["id"])
            )
        else:
            self.assertEqual(path, "demo-release-guard-a")
        return self.answers.pop(0)

    def capture(self):
        return {**pin(self.rows), **self.profile.execute(self.request, self.rows)}

    def test_handoff(self):
        data = self.capture()
        replay = self.profile.guard_report
        self.assertEqual(replay(self.rows, data)["passed"], 1)
        for call, (actor, guard) in zip(
            self.calls[-3:],
            [("alice", "bob"), ("bob", "alice"), ("bob", "bob")],
            strict=True,
        ):
            self.assertEqual(
                call,
                (
                    "installed/issue/unclaim",
                    {
                        "issue": {"id": "demo-release-guard-a"},
                        "ifAssignee": "urn:demo:" + guard,
                    },
                    "urn:demo:" + actor,
                ),
            )
        for mutate in (
            lambda r: r.__setitem__(8, r[10]),
            lambda r: r.__setitem__(10, r[8]),
            lambda r: r.__setitem__(
                10,
                http(
                    wire_problem(412, "precondition-failed"),
                    412,
                    "application/problem+json",
                ),
            ),
            lambda r: r[9]["body"]["body"].update(assignee="urn:demo:alice"),
            lambda r: r[11]["body"]["id"].update(rev="other"),
            lambda r: r[7]["body"]["body"].update(assignee="urn:demo:alice"),
            lambda r: r[12]["body"]["outcome"]["value"].update(
                metadata={"changed": True}
            ),
            lambda r: r[13]["body"]["body"].update(leaseGrantedNode="leftover"),
        ):
            bad = deepcopy(data)
            mutate(bad["observations"][self.case["id"]])
            self.assertEqual(replay(self.rows, bad)["failed"], 1)
        for mutate in (
            lambda d: d["calls"][-1]["provenance"]["principals"][0].update(
                id="urn:demo:alice"
            ),
            lambda d: d["calls"][-2]["arguments"].update(ifAssignee="urn:demo:bob"),
            lambda d: d["observations"][self.case["id"]].pop(),
            lambda d: d["points"].clear(),
        ):
            bad = deepcopy(data)
            mutate(bad)
            with self.assertRaises(ValueError):
                replay(self.rows, bad)

    def test_handoff_preflight(self):
        path = "installed/issue/unclaim"
        missing = self.ops.pop(path)
        result = self.profile.guard_report(self.rows, self.capture())
        self.assertEqual(result["skipped"], {"release-guard": ["issue/unclaim"]})
        self.ops[path] = missing
        missing["body"]["signature"]["parameters"] = [{"name": "issue"}]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.capture()
        self.assertEqual(self.calls, [])

    def test_handoff_stop_on_change(self):
        self.answers[9]["body"]["body"]["status"] = "closed"
        data = self.capture()
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(self.profile.guard_report(self.rows, data)["failed"], 1)


class ComputedGuardControls(unittest.TestCase):
    def setUp(self):
        from computed_guards import MEMBERS, authorities, cases

        self.rows = list(cases())
        self.owners = authorities()
        self.ops = {}
        for op, member in MEMBERS.items():
            params = sorted(
                {
                    k
                    for c in self.rows
                    for s in c["steps"]
                    if s.get("op") == op
                    for k in s["arguments"]
                }
            )
            self.ops[op] = {
                "id": {"id": "sys/packages/" + op},
                "type": "Operation",
                "authority": self.owners["model"],
                "body": {
                    "memberName": member,
                    "packageAuthority": self.owners[op.split("/")[0]],
                    "signature": {
                        "parameters": [{"name": k} for k in params],
                        "success": {},
                    },
                    "limitsFor": "0.2.3",
                },
            }

    def request(self, path, args=None):
        self.assertIsNone(args, "unexpected write")
        if path is Intrinsic.OPERATIONS:
            return http(list(self.ops.values()))
        return http(deepcopy(self.ops[path.removeprefix("sys/packages/")]))

    def test_discovery_before_setup_and_replay(self):
        from computed_guards import execute, guard_report

        for op in ("core/delete", "core/update"):
            self.ops[op]["body"]["limits"] = {"precondition": False}
        data = {**pin(self.rows), **execute(self.request, self.rows)}
        self.assertEqual(len(guard_report(self.rows, data)["skipped"]), 13)
        for fault in (
            "limits",
            "authority",
            "signature",
            "point",
            "binding",
            "selection",
        ):
            damaged = deepcopy(data)
            row = damaged["inventory"]["body"][-1]
            body = row["body"]
            address = row["id"]["id"]
            if fault == "limits":
                body["limits"]["precondition"] = 0
            elif fault == "authority":
                body["packageAuthority"] = self.owners["issue"]
            elif fault == "signature":
                body["signature"]["parameters"] = []
            elif fault == "point":
                damaged["points"][address]["status"] = 404
            elif fault == "binding":
                damaged["bindings"]["core/delete"] = "other"
            else:
                damaged["skipped"].pop("guard-edit-count")
            if fault in ("limits", "authority", "signature"):
                damaged["points"][address] = http(row)
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                guard_report(self.rows, damaged)
        del self.ops["issue/dep/add"]
        self.assertEqual(len(execute(self.request, self.rows)["skipped"]), 13)

    def test_bad_inventory_or_point_never_writes(self):
        from computed_guards import execute

        def drift(path, args=None):
            response = self.request(path, args)
            if path.endswith("/delete"):
                response["body"]["body"]["limits"] = {"precondition": False}
            return response

        with self.assertRaises(ValueError):
            execute(drift, self.rows)
        self.ops["core/delete"]["body"]["limitsFor"] = "unknown"
        with self.assertRaises(ValueError):
            execute(self.request, self.rows)

    def test_setup_failure_stops_before_guard(self):
        from computed_guards import execute

        def failed(path, args=None):
            if path.startswith(("sys/packages/", "-/")) and args is None:
                return self.request(path)
            self.assertNotIn(
                path, ("sys/packages/core/delete", "sys/packages/core/update")
            )
            return http({}, 500)

        result = report(self.rows, {**pin(self.rows), **execute(failed, self.rows)})
        self.assertEqual(result["failed"], 13)

    def test_commit_refusal_needs_all_three_unchanged(self):
        c = next(c for c in self.rows if c["id"] == "guard-commit-missing")
        # Isolate the read/guard/read sequence from fixture setup.
        case = {**c, "steps": c["steps"][5:]}
        target, x, y = [s["get"] for s in case["steps"][:3]]
        rows = [
            http(
                {
                    "id": {"id": target},
                    "authority": self.owners["issue"],
                    "type": "Task",
                    "body": {
                        "priority": 2,
                        "title": "work a",
                        "blockedByCount": 2,
                        "blockedBy": [{"id": y}, {"id": x}],
                        "ready": False,
                        "isBlocked": True,
                    },
                }
            )
        ]
        rows.extend(
            http({"id": {"id": k}, "body": {"blocks": [{"id": target}]}})
            for k in (x, y)
        )
        refusal = http(
            {
                "callId": "a",
                "cause": "b",
                "outcome": {
                    "kind": "fault",
                    "problem": wire_problem(412, "precondition-failed"),
                },
            },
            412,
        )
        trace = rows + [refusal] + deepcopy(rows)
        self.assertEqual(evaluate(case, trace), [])
        for i in (4, 5, 6):
            changed = deepcopy(trace)
            changed[i]["body"]["metadata"] = {"leak": True}
            self.assertTrue(evaluate(case, changed))
        for r in (
            success({"dryRun": False}),
            http(
                wire_problem(412, "precondition-failed"),
                412,
                "application/problem+json",
            ),
        ):
            self.assertTrue(evaluate(case, rows + [r] + deepcopy(rows)))


class WriteAdmissionControls(unittest.TestCase):
    def setUp(self):
        from label_lifecycle import authorities
        from write_admission import OPS, cases

        self.rows = list(cases())
        self.data = dict(pin(self.rows), providerSha256="a" * 64)
        self.ops = {}
        self.posts = []
        self.store = {}
        owners = authorities()
        for op, verb in OPS.items():
            path = "installed/" + verb
            fields = next(c["arguments"] for c in self.rows if c["op"] == op)
            self.ops[path] = {
                "id": {"id": path},
                "type": "Operation",
                "authority": owners["model"],
                "body": {
                    "atomic": True,
                    "memberName": verb,
                    "packageAuthority": owners["core"],
                    "signature": {
                        "parameters": [{"name": k} for k in fields],
                        "success": {},
                    },
                },
            }

    def request(self, path, args=None, **kw):
        def error(status, code):
            return http(wire_problem(status, code), status, "application/problem+json")

        if path == "sys/capabilities":
            return http({"body": {"scope": {"idModel": "reusable", "revisionModel": "unversioned"}}})
        if path is Intrinsic.OPERATIONS:
            return http(list(self.ops.values()))
        if args is None:
            if path in self.ops:
                return http(deepcopy(self.ops[path]))
            return self.store.get(path, error(404, "resource-not-found"))

        self.posts.append((path, args, kw))
        headers = kw["media_headers"]
        if headers.get("Content-Type") != "application/json":
            return error(415, "unsupported-media-type")
        if headers["Accept"] != "application/json":
            return error(406, "not-acceptable")
        if path == "installed/create":
            rid = args["requestedId"]["value"]
            value = {"id": {"id": rid}, "body": args["body"]}
        elif path == "installed/update":
            rid = args["target"]["id"]
            value = deepcopy(self.store[rid]["body"])
            value["body"].update(args["body"]["value"])
        else:
            self.assertEqual(path, "installed/delete")
            del self.store[args["target"]["id"]]
            return success({"affected": [args["target"]], "cascadeRequired": False, "dryRun": False})
        self.store[rid] = http(value)
        return success(value)

    def test_full_media_cross_product_and_replay(self):
        from write_admission import run

        report = run(self.data, self.request)
        self.assertEqual(report["passed"], 30)
        self.assertEqual(len(self.posts), 77)  # 20 seeds, 30 probes, 27 controls
        self.assertEqual(run(self.data), report)
        for op in ("create", "update", "delete"):
            trials = [r for r in self.rows if r["op"] == "core/" + op and r["expected"] == 415]
            self.assertEqual(
                {(r["headers"].get("Content-Type"), r["headers"]["Accept"]) for r in trials},
                {(ct, accept) for ct in (None, "text/plain", "application/jsonl")
                 for accept in ("application/json", "image/png")},
            )

    def test_bad_preflight_prevents_all_writes(self):
        from write_admission import run

        del self.ops["installed/delete"]
        with self.assertRaises(ValueError):
            run(self.data, self.request)
        self.assertFalse(self.posts)

    def test_unexpected_effect_stops_control(self):
        from write_admission import VALID, run

        def faulty(path, args=None, **kw):
            if args is not None and path == "installed/delete" and "Content-Type" not in kw["media_headers"]:
                return self.request(path, args, **dict(kw, media_headers=VALID))
            return self.request(path, args, **kw)

        report = run(self.data, faulty)
        self.assertEqual(set(report["failures"]), {"delete-missing", "delete-bothmissing"})
        self.assertEqual(len(self.posts), 75)
        self.assertEqual(run(self.data), report)

    def test_capture_tampering(self):
        from write_admission import run

        run(self.data, self.request)
        for mutate in (
            lambda r: r.pop(),
            lambda r: r.append(r[-1]),
            lambda r: r[1][0][2]["media_headers"].update(Accept="text/plain"),
            lambda r: r[1][1]["body"].update(status=406),
            lambda r: r[2][1]["body"].update(leaked=True),
            lambda r: r[3][0][1]["body"].update(title="different"),
            lambda r: r[3][1]["body"]["outcome"]["value"]["id"].update(id="wrong"),
            lambda r: r[4][1]["body"]["body"].update(title="lost"),
        ):
            copy = json.loads(json.dumps(self.data))
            mutate(copy["traces"]["create-missing"])
            self.assertIn("create-missing", run(copy)["failures"])


class CandidateAdmissionControls(unittest.TestCase):
    def setUp(self):
        import candidate_admission as c

        self.c = c
        self.root = "http://127.0.0.1:47139/stores/a/"
        self.data = dict(c.lock(list(c.cases())), providerSha256="a" * 64, root=self.root)
        self.descriptor = dict(version=c.VERSION, links={"serviceMeta": self.root + "-/capabilities"})
        self.caps = dict(
            scope=dict(idModel="reusable", revisionModel="unversioned", storageClasses=["durable"]),
            basis=dict(show={}, types={}, operations={}, list={}, call={}),
        )
        self.fixture = WriteAdmissionControls()
        self.fixture.setUp()
        owners, _ = c.profile()
        for row in self.fixture.ops.values():
            row["authority"] = owners["model"]
            row["body"]["packageAuthority"] = owners["core"]
        self.sent = []

        def request(path, args=None, **kw):
            return deepcopy(self.respond(path, args, **kw))

        request.root = self.root
        self.request = request

    def respond(self, path, args=None, **kw):
        self.sent.append(path)
        if path is Intrinsic.ROOT:
            return http(self.descriptor)
        if path is Intrinsic.CAPABILITIES:
            return http(self.caps)
        if kw.get("call_query") and kw["media_headers"]["Content-Type"] == "application/json":
            return http(wire_problem(400, "invalid-parameter"), 400, "application/problem+json")
        return self.fixture.request(path, args, **kw)

    def test_candidate_controls_and_replay(self):
        result = self.c.run(self.data, self.request)
        self.assertEqual(result["passed"], 18)
        self.assertEqual(result, self.c.run(loads(json.dumps(self.data))))
        self.assertEqual(len(self.fixture.posts), 18)  # seeds, plain controls and text/plain
        for case, trace in self.data["traces"].items():
            if case == "discovery" or case.endswith("-plain"):
                continue
            self.assertEqual(len(trace), 3 if case.startswith("create-") else 4)
            for mutate in (
                lambda t: t[-2][0][2].pop("call_query"),
                lambda t: t[-2][1].update(status=200),
                lambda t: t[-2][1]["body"].update(callId="unexpected"),
                lambda t: t[-1][1]["body"].update(metadata={"wrong": True}),
            ):
                changed = deepcopy(self.data)
                mutate(changed["traces"][case])
                self.assertEqual(list(self.c.run(changed)["failures"]), [case])

    def test_replay_cannot_switch_profiles_or_mount(self):
        from write_admission import run

        self.c.run(self.data, self.request)
        with self.assertRaises(ValueError):
            run(self.data)
        with self.assertRaises(ValueError):
            self.c.run(self.fixture.data)
        for key, value in [("indexSha256", "0" * 64), ("root", "http://127.0.0.1:47139/")]:
            with self.assertRaises(ValueError):
                self.c.run({**self.data, key: value})

    def test_stop_before_protected_discovery(self):
        for version in ["0.2.3", "0.2.3-rc.7.01", "0.2.3-rc.7.1"]:
            self.descriptor.update(version=version, unknown=True)
            self.sent.clear()
            with self.assertRaisesRegex(ValueError, "unsupported Protocol version"):
                self.c.run(self.data, self.request)
            self.assertEqual(self.sent, [Intrinsic.ROOT])
        self.descriptor = dict(version=self.c.VERSION)
        for link in ["http://127.0.0.1:47139/-/capabilities", "https://example.org/-/capabilities"]:
            self.descriptor["links"] = {"serviceMeta": link}
            self.sent.clear()
            with self.assertRaisesRegex(ValueError, "wrong mounted"):
                self.c.run(self.data, self.request)
            self.assertEqual(self.sent, [Intrinsic.ROOT])

    def test_stop_before_writes(self):
        original = self.caps
        for value in [{"body": original}, dict(original, id={"id": "sys/capabilities"}),
                      dict(original, basis={"show": {}, "list": {}, "operations": {}, "types": {}})]:
            self.caps = value
            with self.assertRaises(ValueError):
                self.c.run(self.data, self.request)
        self.caps = original
        self.fixture.ops["installed/update"]["body"]["packageAuthority"] = "wrong"
        with self.assertRaisesRegex(ValueError, "missing Core writes"):
            self.c.run(self.data, self.request)
        self.assertFalse(self.fixture.posts)

    def test_query_bytes_on_mounted_calls(self):
        from unittest.mock import patch
        from beads import connect_http

        with patch("beads.http.client.HTTPConnection") as client:
            conn = client.return_value
            conn.getresponse.return_value.read.return_value = b"{}"
            request = connect_http(47139, mount="/stores/a/")
            self.assertEqual(request.root, self.root)
            request(Intrinsic.ROOT)
            request(Intrinsic.CAPABILITIES)
            request("-/capabilities")
            request("ops/delete", {}, call_query=[["pageSize", "1"], ["pageSize", "2"]])
            self.assertEqual([c.args[1] for c in conn.request.call_args_list], [
                "/stores/a/", "/stores/a/-/capabilities", "/stores/a/%2D/capabilities",
                "/stores/a/ops/delete/-/call?pageSize=1&pageSize=2",
            ])
            self.assertEqual(loads(conn.request.call_args.args[2]), {"arguments": {}})


if __name__ == "__main__":
    unittest.main()
