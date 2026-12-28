"""Current Call refusals. The fixture exercises the adapter and earns no product credit."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .call_refusals import CASES, Failure, Incomplete, capture, grade, inputs, provider_trace, validate


def example(denial="forbid"):
    """A synthetic keyed append handler with out-of-band dispatch and effect counters."""
    entries, writes = [], {}

    def refuse(status, code):
        return {
            "status": status,
            "media": "application/problem+json",
            "headers": [["www-authenticate", "Bearer"]] if status == 401 else [],
            "body": {
                "type": "tag:bdp.dev,2026:problem/" + code,
                "code": code,
                "status": status,
                "title": "Refused",
                "retry": "never" if status == 400 else "after-state-change",
            },
        }

    def post(access, request):
        if access == "anonymous":
            return refuse(401, "unauthenticated")
        if access == "denied":
            if denial == "conceal":
                return refuse(404, "resource-not-found")
            return refuse(403, "forbidden")
        key, value = request["idempotencyKey"], request["arguments"]["value"]
        if key in writes:
            if writes[key] != value:
                return refuse(400, "invalid-parameter")
        else:
            entries.append(value)
            writes[key] = value
        return {
            "status": 200,
            "media": "application/json",
            "body": {
                "callId": "append-" + key,
                "cause": "append-" + key,
                "outcome": {"kind": "success", "value": value},
            },
        }

    return capture(denial, post, lambda: (len(entries), len(writes)))


class CallRefusals(unittest.TestCase):
    def test_binding(self):
        path = Path(__file__).resolve().parents[1] / "call-refusals.openapi.json"
        document = json.loads(path.read_text())
        self.assertEqual(document["info"]["version"], "0.2.3-rc.8.1.2")
        post = document["paths"]["/actions/append/-/call"]["post"]
        responses = post["responses"]
        self.assertEqual(set(responses), {"200", "400", "401", "403", "404"})
        schema = "../../../specs/generated/set1/set1.schema.json#/$defs/core."
        request = post["requestBody"]["content"]["application/json"]["schema"]
        self.assertEqual(request["$ref"], schema + "Request")
        self.assertTrue(responses["401"]["headers"]["WWW-Authenticate"]["required"])
        bound = {}
        for status, response in responses.items():
            for name in response["x-bdp-cases"]:
                self.assertNotIn(name, bound)
                bound[name] = int(status)
        self.assertEqual(bound, {k: v[0] for k, v in CASES.items()})
        for denial in ("forbid", "conceal"):
            observed = example(denial)
            self.assertEqual(len(grade(observed, denial)), 5)
            for step in inputs(denial)["steps"]:
                validate("core.Request", step["request"])
                row = observed["observations"][step["id"]]
                decl = responses[str(row["status"])]["content"][row["media"]]["schema"]
                if row["status"] == 200:
                    self.assertEqual(decl["$ref"], schema + "Reply")
                else:
                    self.assertEqual(decl["$ref"], schema + "Problem")
                    for field in ("status", "code", "retry"):
                        self.assertEqual(decl["properties"][field]["const"], row["body"][field])

    def test_retry_must_match_status(self):
        for denial in ("forbid", "conceal"):
            for name in ("challenge", denial, "mismatch"):
                with self.subTest(denial=denial, name=name):
                    observed = example(denial)
                    body = observed["observations"][name]["body"]
                    body["retry"] = "after-state-change" if name == "mismatch" else "never"
                    with self.assertRaisesRegex(Failure, "retry"):
                        grade(observed, denial)

    def test_current_request_and_legacy_boundary(self):
        from .discovery import validate as legacy
        request = {"arguments": {}, "outputFormat": "json"}
        validate("core.Request", request)
        with self.assertRaises(Failure):
            legacy("core.Request", request)
        for value in ("JSON", None, False):
            with self.assertRaises(Failure):
                validate("core.Request", {**request, "outputFormat": value})

    def test_distinct_denials(self):
        for denial, other in (("forbid", "conceal"), ("conceal", "forbid")):
            result = example(denial)
            with self.assertRaises(Failure):
                grade(result, other)
            result["observations"][denial] = example(other)["observations"][other]
            with self.assertRaises(Failure):
                grade(result, denial)
        for headers in ([], [["WWW-Authenticate", " "]], [["Other", "Bearer"]]):
            result = example()
            result["observations"]["challenge"]["headers"] = headers
            with self.assertRaisesRegex(Failure, "challenge"):
                grade(result, "forbid")

    def test_mutations(self):
        for name, (_, code) in CASES.items():
            denial = "conceal" if name == "conceal" else "forbid"
            source = example(denial)
            for key, value in (
                ("media", "text/plain"), ("status", 409),
                ("dispatch", True), ("dispatch", int(bool(code))),
                ("effects", int(bool(code))),
            ):
                with self.subTest(name=name, field=key, value=value):
                    result = deepcopy(source)
                    result["observations"][name][key] = value
                    with self.assertRaises(Failure):
                        grade(result, denial)
            if code:
                for changed in (
                    {"callId": "ran"}, {"outcome": {"kind": "fault"}},
                    {"status": 409}, {"code": "malformed-request"}, {"type": "urn:other"},
                    {"retry": "always"},
                ):
                    result = deepcopy(source)
                    result["observations"][name]["body"].update(changed)
                    with self.assertRaises(Failure):
                        grade(result, denial)

    def test_ordered_provider_traces(self):
        names = ["anonymous", "denied", "accepted", "conflict", "fresh"]
        observations = example()["observations"]
        rows = [
            {**observations[s["id"]], "name": name, "request": s["request"]}
            for name, s in zip(names, inputs("forbid")["steps"], strict=True)
        ]
        retry = [
            dict(rows[1], name="revoked"),
            dict(rows[2], name="restored", dispatch=0, effects=0),
        ]
        self.assertEqual(len(grade(provider_trace(rows, retry), "forbid")), 5)
        wrong_hint = deepcopy(retry)
        wrong_hint[0]["body"]["retry"] = "never"
        with self.assertRaisesRegex(Failure, "retry"):
            provider_trace(rows, wrong_hint)
        preferred = deepcopy(rows)
        for row in preferred:
            row["request"]["outputFormat"] = "json"
        self.assertEqual(len(grade(provider_trace(preferred), "forbid")), 5)
        with self.assertRaisesRegex(Failure, "challenge"):
            empty = [dict(rows[0], media=None, body=None), *rows[1:]]
            grade(provider_trace(empty, retry), "forbid")
        for index in (3, 4):
            damaged = deepcopy(rows)
            damaged[index]["request"] = rows[2]["request"]
            with self.assertRaises(Failure):
                provider_trace(damaged, retry)
        for mutation in ({"effects": 1}, {"body": {"other": True}}, {"request": {}}):
            with self.assertRaises(Failure):
                provider_trace(rows, [retry[0], dict(retry[1], **mutation)])

    def test_mismatch_needs_positive_controls(self):
        for name in ("accept", "control"):
            result = example()
            del result["observations"][name]
            with self.assertRaises(Incomplete):
                grade(result, "forbid")
            result = example()
            result["observations"][name] = result["observations"]["mismatch"]
            with self.assertRaises(Failure):
                grade(result, "forbid")
        a, b, c = [s["request"] for s in inputs("forbid")["steps"][-3:]]
        self.assertEqual(a["idempotencyKey"], b["idempotencyKey"])
        self.assertNotEqual(a["arguments"], b["arguments"])
        self.assertEqual(b["arguments"], c["arguments"])
        self.assertNotEqual(b["idempotencyKey"], c["idempotencyKey"])


if __name__ == "__main__":
    unittest.main()
