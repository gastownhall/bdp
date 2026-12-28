"""Black-box controls for the RC8 CLI exit matrix. No product build required."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .rc8_exits import cases, exercise, output_ok, run


# This child only sees argv and the HTTP exchange, never the case or its oracle.
CLIENT = r"""
import http.client
import json
import sys
import urllib.parse

mode, flag, base, fmt, output, verb, member, option, arg = sys.argv[1:]
assert (flag, fmt, output, verb, member, option) == (
    "--scope", "--output-format", "json", "call", "actions/rename", "--arg")
authority = urllib.parse.urlsplit(base).netloc
headers = {"Content-Type": "application/json", "Accept": "application/json", "BDP-Version": "0.2.3-rc.8.1.2"}
def send(method, path, body=None):
    conn = http.client.HTTPConnection(authority, timeout=3)
    conn.request(method, path, body, headers)
    reply = conn.getresponse()
    assert reply.getheader("BDP-Version") == "0.2.3-rc.8.1.2"
    return reply.status, reply.getheader("Content-Type"), json.loads(reply.read())

assert send("GET", "/")[2]["version"] == "0.2.3-rc.8.1.2"
assert "call" in send("GET", "/-/capabilities")[2]["intrinsics"]
assert send("GET", "/-/operations")[2][0]["id"]["id"] == member
if "=" not in arg and mode != "dispatch-usage":
    print("Usage: call [flags] <path>", file=sys.stderr)
    sys.exit(1)
request = json.dumps({"arguments": dict([arg.split("=", 1)]) if "=" in arg else {},
                      "outputFormat": output})
for attempt in range(2):
    try:
        status, media, doc = send("POST", "/" + member + "/-/call", request)
        break
    except http.client.RemoteDisconnected:
        if mode == "repeat" and not attempt:
            continue
        print("settlement unknown", file=sys.stderr)
        sys.exit(5)
if media == "application/problem+json":
    assert doc["status"] == status
else:
    assert media == "application/json"
    doc = doc["outcome"]
    if doc["kind"] == "success":
        doc = doc["value"]
print(json.dumps(doc), file=sys.stderr if status >= 400 else sys.stdout)
sys.exit(1 if mode == "usage-exit" and status >= 400 else
         {200: 0, 501: 3, 502: 5}.get(status, 4))
"""


def client(mode="normal"):
    return [sys.executable, "-B", "-c", CLIENT, mode]


CASES = {case.name: case for case in cases()}


class ExitMatrix(unittest.TestCase):
    def test_subprocess_matrix(self):
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            result = run(client())
        rows = [json.loads(line) for line in capture.getvalue().splitlines()]
        self.assertEqual(result, 0, [r for r in rows if not all(r["checks"].values())])
        self.assertEqual([(r["case"], r["status"], r["exit"]) for r in rows], [
            ("success", 200, 0), ("usage", None, 1),
            ("bare-404", 404, 4), ("fault-404", 404, 4),
            ("bare-412", 412, 4), ("fault-412", 412, 4),
            ("bare-422", 422, 4), ("fault-422", 422, 4),
            ("bare-501", 501, 3), ("fault-501", 501, 3),
            ("upstream", 502, 5), ("failure", 409, 4), ("canceled", 200, 0), ("reason", 200, 0),
            ("interrupted", None, 5),
        ])

    def test_wrong_exit_does_not_hide_preserved_body(self):
        for name in ("fault-412", "bare-501"):
            row = exercise(client("usage-exit"), CASES[name])
            self.assertEqual(row["checks"], {"exit": False, "output": True, "requests": True})

    def test_count_attempts_separately_from_discovery(self):
        for mode, name, count in (("repeat", "interrupted", 2), ("dispatch-usage", "usage", 1)):
            row = exercise(client(mode), CASES[name])
            self.assertEqual(len(row["requests"]), count)
            self.assertFalse(row["checks"]["requests"])

    def test_no_credit_without_working_control(self):
        capture = io.StringIO()
        with contextlib.redirect_stdout(capture):
            self.assertEqual(run([sys.executable, "-c", "pass"]), 2)
        self.assertEqual(json.loads(capture.getvalue())["case"], "success")

    def test_output_channels_and_mutations(self):
        refusal = CASES["fault-412"]
        raw = json.dumps(refusal.body).encode()
        direct = json.dumps(refusal.body["outcome"]).encode()
        self.assertTrue(output_ok(refusal, raw, b""))
        self.assertTrue(output_ok(refusal, b"", direct))
        for stdout, stderr in [
            (raw, raw), (direct, b'{"kind":"success"}'), (raw + b" debug", b""),
            (raw[:15], raw[15:]), (raw.replace(b"cause-9", b"cause-8"), b""),
            (raw.replace(b"occurrence 27", b"occurrence 28"), b""),
            (raw.replace(b'"status":', b'"status": 400, "status":'), b""),
            (b"", json.dumps(CASES["bare-412"].body).encode()),
        ]:
            self.assertFalse(output_ok(refusal, stdout, stderr))
        self.assertFalse(output_ok(CASES["bare-412"], raw, b""))
        self.assertFalse(output_ok(CASES["failure"], b'"name reserved"', b""))
        self.assertFalse(output_ok(CASES["reason"], b'{"kind":"canceled"}', b""))
        self.assertFalse(output_ok(CASES["canceled"], b'"renamed-17"', b""))
        self.assertFalse(output_ok(CASES["interrupted"], b"", b'{"kind":"canceled"}'))
        self.assertFalse(output_ok(CASES["usage"], b"", b"bad flag\n" + raw))
        self.assertFalse(output_ok(CASES["usage"], b"usage: " + raw, b""))
        self.assertTrue(output_ok(CASES["usage"], b"", b"Usage: call [flags]"))


if __name__ == "__main__":
    unittest.main()
