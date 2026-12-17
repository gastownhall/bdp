"""Negative controls for the client wire witness."""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

# The repository shadow runner executes each Python test file directly.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .cli_package import Contracts, client, fixture, observe


class Projection(unittest.TestCase):
    def test_bad_request_shapes(self):
        for raw in ("null", "[]", '{"arguments":null}', "{"):

            def invoke(argv):
                return SimpleNamespace(
                    returncode=4, stdout="", stderr="fixture refusal"
                ), [["POST", "/op", raw]]

            self.assertIn(
                "invalid Request", observe(invoke, [], "/op", "call", {}, {})["errors"]
            )

    def test_failed_invocation_cannot_feed_the_next_case(self):
        # Force a decode failure after the peer has already logged a real POST.
        script = """
import os,sys,urllib.request
url=os.environ['BDP_SCOPE']+'/sys/packages/stdlib/show/-/call'
try:
    urllib.request.urlopen(url,b'{"arguments":{},"idempotencyKey":"example"}')
except urllib.error.HTTPError as exc:
    assert exc.code == 400
    exc.read()
sys.stdout.buffer.write(bytes([255]))
"""
        with client("bdp", sys.executable, fixture(Contracts())) as (invoke, _):
            target = "/sys/packages/stdlib/show/-/call"
            first = observe(invoke, ["-c", script], target, "call", {}, {})
            self.assertIn("UnicodeDecodeError", first["errors"])
            second = observe(
                invoke,
                ["-c", "raise SystemExit('fixture refusal')"],
                target,
                "call",
                {},
                {},
            )
            self.assertIn("no dispatch", second["errors"])

    def test_malformed_body_is_one_event(self):
        script = """
import os,urllib.request
url=os.environ['BDP_SCOPE']+'/sys/packages/stdlib/show/-/call'
for raw in (b'null',b'{"arguments":{},"idempotencyKey":"example"}'):
    try:
        urllib.request.urlopen(url,raw)
    except urllib.error.HTTPError as exc:
        assert exc.code == 400
        exc.read()
"""
        with client("bdp", sys.executable, fixture(Contracts())) as (invoke, _):
            proc, events = invoke(["-c", script])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(
                [json.loads(event[2]) for event in events],
                [None, dict(arguments={}, idempotencyKey="example")],
            )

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


if __name__ == "__main__":
    unittest.main()
