"""Offline discovery, key selection and evidence controls."""

import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import candidate_pg as pg
from beads import Intrinsic


def response(body):
    return dict(status=200, media="application/json", body=body)


def call(op="core/list", **kw):
    return dict(op=op, arguments={}, actor="alice", **kw)


def descriptor(**fields):
    return dict(
        id={"id": "sys/packages/core/list"},
        type="Operation",
        authority="model",
        body=dict(
            memberName="list",
            packageAuthority="core",
            signature=dict(parameters=[], success={}),
            **fields,
        ),
    )


def discovery(**fields):
    row = descriptor(**fields)
    return {
        Intrinsic.ROOT: response(dict(version=pg.VERSION)),
        Intrinsic.CAPABILITIES: response(
            dict(basis={"call": {}}, scope={"revisionModel": "versioned"})
        ),
        Intrinsic.OPERATIONS: response([row]),
        "sys/packages/core/list": response(deepcopy(row)),
    }


class CandidateKeys(unittest.TestCase):
    owners = {"core": "core", "model": "model"}
    rows = [dict(id="sample", requires=[], steps=[call()])]

    def test_launcher_is_independent_of_historical_smoke_oracle(self):
        # A cold interpreter catches module imports hidden by other test suites.
        service = Path(__file__).resolve().parents[1] / "service"
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                """
import sys
import unittest

sys.path.insert(0, sys.argv[1])
sys.modules["witness.test_sequences"] = None
sys.modules["witness.sequence_peer"] = None
from witness.service_smoke import launch, populated, provider, run, verify_listener

check = unittest.TestCase()
check.assertTrue(callable(launch) and callable(verify_listener))
with check.assertRaises(ModuleNotFoundError):
    populated(0)
with check.assertRaises(ModuleNotFoundError):
    with provider("bdp", ""):
        check.fail("historical provider started without the oracle")
with check.assertRaises(ModuleNotFoundError):
    run("bdp", "")
""",
                str(service),
            ],
            check=True,
        )

    def test_only_explicit_safety_without_key_support(self):
        for safe in (None, False, True):
            for support in (None, False, True):
                fields = {}
                if safe is not None:
                    fields["safe"] = safe
                if support is not None:
                    fields["idempotency"] = support
                with self.subTest(fields=fields):
                    got = pg.verify_batch(self.rows, self.owners, discovery(**fields))
                    self.assertEqual(
                        got, {"core/list"} if safe and not support else set()
                    )
        for fields in (
            {"safe": 1},
            {"safe": None},
            {"idempotency": 0},
            {"idempotency": "false"},
        ):
            with self.assertRaises(ValueError):
                pg.verify_batch(self.rows, self.owners, discovery(**fields))

    def test_discovery_before_effects(self):
        rows = [
            dict(
                id="read-after-write",
                requires=[],
                steps=[
                    call("core/create"),
                    call(),
                ],
            )
        ]
        for change in ("missing", "duplicate", "ambiguous", "wrong-owner", "point"):
            with self.subTest(change=change):
                data = discovery(safe=True)
                ops = data[Intrinsic.OPERATIONS]["body"]
                create = descriptor(safe=True)
                create["id"]["id"] = "sys/packages/core/create"
                create["body"]["memberName"] = "create"
                ops.append(create)
                data[create["id"]["id"]] = response(create)
                if change == "missing":
                    ops.pop(0)
                elif change == "duplicate":
                    ops.append(ops[0])
                elif change == "ambiguous":
                    ops.append(dict(ops[0], id={"id": "other/list"}))
                elif change == "wrong-owner":
                    ops[0]["body"]["packageAuthority"] = "other"
                else:
                    data["sys/packages/core/list"]["body"]["body"]["safe"] = False
                # A GET-only peer. A Call would raise TypeError instead.
                with self.assertRaises(ValueError):
                    pg.verify_batch(rows, self.owners, {}, lambda path: data[path])

    def test_keys_including_parallel(self):
        case = dict(
            steps=[
                call(key="pair"),
                call(),
                call("core/create"),
                {"parallel": [call(key="pair"), call("core/update")]},
            ]
        )
        sent = []

        def peer(path, args, **kw):
            sent.append((path, kw.get("idempotencyKey")))
            return {"status": 501}

        pg.dispatch(peer, case, {"core/list"})
        self.assertEqual(len(sent), 5)
        self.assertIsNone(sent[1][1])
        self.assertTrue(sent[0][1] and sent[2][1])
        self.assertCountEqual(
            [k for op, k in sent if op.endswith("/list")], [sent[0][1]] * 2 + [None]
        )
        self.assertEqual(len({key for op, key in sent if key}), 3)
        sent.clear()
        pg.postgres.scenario(peer, case)
        self.assertEqual(len(sent), 5)
        self.assertTrue(all(key for _, key in sent))

    def test_replay_requires_matching_plan(self):
        lock = dict(pg.pin(self.rows), executionProfile=pg.PROFILE, suite="binding")
        evidence = dict(
            lock,
            providerSha256="a" * 64,
            observations={"sample": []},
            discovery=[discovery(safe=True)],
            keyPlan={"sample": [["core/list", False]]},
            skipped={},
        )
        with patch.object(pg, "report", return_value={}) as grade:
            pg.grade(self.rows, self.owners, lock, evidence)
            for field, value in (
                ("executionProfile", "legacy"),
                ("graphProfile", {}),
                ("discovery", []),
                ("discovery", [discovery(safe=True, idempotency=True)]),
                ("keyPlan", {"sample": [["core/list", 0]]}),
                ("keyPlan", {}),
                ("skipped", {"sample": ["unsupported"]}),
            ):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    pg.grade(
                        self.rows, self.owners, lock, dict(evidence, **{field: value})
                    )
            grade.assert_called_once()
