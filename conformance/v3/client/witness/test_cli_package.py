"""Negative controls for the client wire witness."""

import json
import unittest
from types import SimpleNamespace

from .cli_package import Contracts, fixture, observe


class Projection(unittest.TestCase):
    def test_inventory(self):
        c = Contracts()
        _, _, members = fixture(c)
        self.assertEqual(set(members), {"/sys/packages/" + p for p in c.types})
        self.assertEqual(len(members), 90)
        for path, member in members.items():
            self.assertEqual(member["id"]["id"], path[1:])
            self.assertEqual(member["body"]["memberName"], path.split("/", 4)[4])

    def trial(
        self,
        args,
        *,
        count=1,
        route="/op",
        mode="call",
        exit_code=4,
        expected=None,
        defaults=None,
        output="fixture refusal",
    ):
        wire = json.dumps(dict(arguments=args, idempotencyKey="test"))

        def fake(argv):
            return (
                SimpleNamespace(returncode=exit_code, stdout=output, stderr=""),
                [["POST", route, wire]] * count,
            )

        return observe(
            fake, ["package", "op"], "/op", mode, expected or {}, defaults or {}
        )["errors"]

    def test_refusal_after_valid_request(self):
        self.assertEqual(self.trial({"scope": None}, expected={"scope": None}), [])

    def test_argument_identity(self):
        for args in ({}, {"scope": False}):
            self.assertIn(
                "wrong required arguments", self.trial(args, expected={"scope": None})
            )
        self.assertIn(
            "wrong required arguments", self.trial({"n": False}, expected={"n": 0})
        )
        self.assertIn("omitted CLI defaults", self.trial({}, defaults={"dryRun": True}))

    def test_dispatch(self):
        self.assertIn("wrong dispatch", self.trial({}, count=2))
        self.assertIn("wrong dispatch", self.trial({}, route="/wrong"))
        self.assertIn("no dispatch", self.trial({}, count=0))
        self.assertIn("unexpected dispatch", self.trial({}, mode="missing"))

    def test_exit_and_rendering(self):
        self.assertIn("lost refusal", self.trial({}, exit_code=0))
        self.assertIn("lost success value", self.trial({}, mode="success", exit_code=0))
        self.assertEqual(
            self.trial({}, mode="success", exit_code=0, output="v3-wire-marker"), []
        )
