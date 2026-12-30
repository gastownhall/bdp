"""Exercise the two V3 Call handlers in memory, without starting a server."""
from email.message import Message
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from subject import app, operations, sequences


def post(mode, fields):
    sequence = mode != "echo"
    handler = sequences.SequenceHandler if sequence else app.Handler
    h = object.__new__(handler)
    h.server = SimpleNamespace(named=mode == "named")
    h.path = "/demo/sequence/-/call" if sequence else "/demo/echo/-/call"
    request = {"arguments": [] if mode == "pairs" else {}, **fields}
    if sequence:
        request["idempotencyKey"] = "control"
    raw = json.dumps(request).encode()
    h.rfile = BytesIO(raw)
    h.headers = Message()
    h.headers["Content-Type"] = "application/json"
    h.headers["Accept"] = "application/json"
    h.headers["Content-Length"] = str(len(raw))
    h._send = Mock()
    op = operations.INTRINSIC["demo/echo"]
    run = Mock(wraps=op["run"])
    with patch.dict(op, run=run), patch.object(operations, "reply", wraps=operations.reply) as replies:
        h.do_POST()
    h._send.assert_called_once()
    args, options = h._send.call_args
    media = args[2] if len(args) > 2 else options.get("content_type", "application/json")
    return args[0], args[1], media, run.call_count, replies.call_count


ID = "urn:example:fixture:observer"


def principal(**fields):
    return {"principals": [{"id": ID, **fields}]}


BAD = {
    "basis": principal(basis="channel-authenticated"),
    "service-time": {"committedAt": "2025-01-01T00:00:00Z"},
    "message": {"message": False},
    "metadata": {"metadata": []},
    "name": principal(displayName=False),
    "principal-id": principal(id=False),
    "principals": {"principals": {}},
    "roles": principal(roles=[1]),
    "null": None,
    "non-object": [],
    "unknown": {"extra": True},
    "empty-name": {"principals": [{"displayName": ""}]},
    "roles-only": {"principals": [{"roles": ["author"]}]},
    "bad-id-with-name": principal(id="relative", displayName="Observer"),
    "claimed-channel": {"principals": [{"displayName": "Observer", "basis": "channel-authenticated"}]},
    "empty-principal": {"principals": [{}]},
    "null-principal": {"principals": [None]},
    "unknown-principal": principal(extra=True),
    "relative": principal(id="relative"),
    "invalid-uri": principal(id="urn:bad value"),
    "null-role": principal(roles=["one", None]),
    "scalar-roles": principal(roles="author"),
    "later": {"principals": [{"id": ID}, {"id": ID, "displayName": 0}]},
    **{key + "-null": {key: None} for key in ("message", "metadata", "principals")},
    **{key + "-null": principal(**{key: None}) for key in ("id", "displayName", "roles")},
}
GOOD = [{"principals": [{"displayName": "Observer"}]},
        {"principals": [{"displayName": "Observer", "roles": ["author"]}, {"id": ID}]},
        {}, {"principals": []}, principal(), principal(displayName="Observer"), principal(roles=["reviewer"]),
        {"message": "fixture note"}, {"metadata": {"example.org": {"n": 0}}},
        principal(roles=[]), {"message": "", "metadata": {}},
        {**principal(displayName="Observer", roles=["reviewer"]), "message": "fixture note",
         "metadata": {"example.org": {"n": 0, "values": [None, False]}}}]


class CallerEvidence(unittest.TestCase):
    def test_refused_before_dispatch(self):
        for mode in ("echo", "named", "pairs"):
            for label, value in BAD.items():
                with self.subTest(mode=mode, case=label):
                    status, body, media, runs, replies = post(mode, {"provenance": value})
                    self.assertEqual((status, media, runs, replies), (400, "application/problem+json", 0, 0))
                    self.assertEqual((body["status"], body["retry"]), (400, "never"))
                    self.assertIn(body["code"], {"invalid-parameter", "malformed-request"})
                    self.assertFalse({"outcome", "callId", "cause"} & body.keys())

    def test_omission_and_valid_evidence(self):
        for mode in ("echo", "named", "pairs"):
            for fields in [{}, *({"provenance": value} for value in GOOD)]:
                with self.subTest(mode=mode, fields=fields):
                    status, body, media, runs, replies = post(mode, fields)
                    self.assertEqual((status, media, runs), (200, "application/json", int(mode == "echo")))
                    self.assertEqual(body["outcome"]["kind"], "success")
                    self.assertGreaterEqual(replies, 1)


if __name__ == "__main__":
    unittest.main()
