"""Exercise actual transport framing, controls and missed destructive dispatch."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

if __name__ == "__main__" and not __package__:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from . import transfer, qualify
from .contract import FLOOR, VERSION
from .core_peer import Core
from .generated import generate, TYPES
from .loopback import serve


class Boundaries(unittest.TestCase):
    def test_type_matrix(self):
        for seed in [0, 812]:
            _, ops, cases = generate(seed, stress=True)
            for name in TYPES:
                bounds = [c for c in cases if c.name.startswith(name + ".boundary")]
                self.assertTrue(bounds)
                for c in bounds:
                    self.assertTrue(qualify.same(json.loads(c.argv[-1].split("=", 1)[1]), c.value))
            for token in ["--title", "--body-file", "--description", "-d", "--body", "--labels"]:
                self.assertEqual({c.exit for c in cases if token in c.argv}, {0, 1})

    def test_unsafe_repetition(self):
        checked = 0
        for c in qualify.core_cases(812, "stress"):
            if not c.name.startswith("modifier.") or not c.name.endswith(
                (
                    ".repeat-dry",
                    ".numeric",
                    ".repeat-cascade",
                    ".repeat-properties",
                    ".repeat-metadata",
                )
            ):
                continue
            checked += 1
            self.assertEqual((c.target, c.exit), ("", 1))
            obs = dict(requests=[], exit=1, stdout="", stderr="usage")
            self.assertFalse(qualify.grade(c, obs, "/", VERSION))
            obs["requests"] = [dict(method="POST", application=True, version=[VERSION])]
            self.assertIn("application count", qualify.grade(c, obs, "/", VERSION))

        self.assertEqual(checked, 10)

    def test_data_only_floor(self):
        with tempfile.TemporaryDirectory() as d, patch.object(
            qualify, "exercise", return_value=dict(exit=0, errors=[], case={"target": ""})
        ):
            key = "transfer.export.bare"
            rows = qualify.core_suite(None, 812, "/", "stress", FLOOR, Path(d), key)
            self.assertIn("8.1.1", rows[key]["blocked"])

    def test_framing(self):
        from io import BytesIO
        from http.client import HTTPMessage
        from .loopback import read_post

        headers = HTTPMessage()
        headers["Transfer-Encoding"] = "chunked"
        self.assertEqual(
            read_post(headers, BytesIO(b"2;ext=yes\r\nab\r\n0\r\nX-End: done\r\n\r\n"), 2), b"ab"
        )
        for raw in [
            b"2\r\na",
            b"2\r\nab\r\n",
            b"1\r\naXX0\r\n\r\n",
            b"3\r\nabc\r\n0\r\n\r\n",
            b"-1\r\n",
            b"0\r\n\r\n",
            b"1\r\na\r\n0\r\n",
            b"1\r\na\r\n0\r\ninvalid\r\n\r\n",
        ]:
            with self.assertRaises(ValueError):
                read_post(headers, BytesIO(raw), 2)
        headers["Content-Length"] = "1"
        with self.assertRaises(ValueError):
            read_post(headers, BytesIO(b"1\r\na\r\n0\r\n\r\n"))
        del headers["Transfer-Encoding"]
        with self.assertRaises(ValueError):
            read_post(headers, BytesIO(b""))

    def test_chunked(self):
        from http.client import HTTPConnection
        from urllib.parse import urlsplit, urlencode

        for mount in ["/", "/v-bdp/"]:
            peer = Core(mount, VERSION, 812)
            with serve(peer) as base:
                peer.origin = base
                for c in transfer.vectors():
                    if not c.name.endswith(("import.stdin", "import.failtrue")):
                        continue
                    peer.case = c
                    peer.prepare(c)
                    raw = transfer.data(base)
                    c.arguments = {"upload": raw}
                    for chunked in [False, True]:
                        client = HTTPConnection(urlsplit(base).netloc, timeout=3)
                        body = iter(raw.encode().splitlines(True)) if chunked else raw.encode()
                        client.request(
                            "POST",
                            mount + c.target + "?" + urlencode(c.query, doseq=True),
                            body=body,
                            headers={
                                "BDP-Version": VERSION,
                                "Accept": "application/json",
                                "Content-Type": "application/jsonl",
                            },
                            encode_chunked=chunked,
                        )
                        response = client.getresponse()
                        out = response.read().decode()
                        client.close()
                        self.assertEqual(response.status, 200)
                        event = peer.events[-1]
                        self.assertEqual(event["raw"], raw)
                        self.assertFalse(
                            qualify.grade(
                                c,
                                dict(requests=[event], exit=0, stdout=out, stderr=""),
                                mount,
                                VERSION,
                            )
                        )

    def test_transfer(self):
        for mount in ["/", "/v-bdp/"]:
            peer = Core(mount, VERSION, 812)
            with serve(peer) as base:
                peer.origin = base
                for c in transfer.vectors():
                    if c.name not in ("transfer.export.bare", "transfer.core.import.skiptrue"):
                        continue
                    peer.case = c
                    peer.prepare(c)
                    upload = c.method == "POST"
                    headers = {
                        "BDP-Version": VERSION,
                        "Accept": "application/json" if upload else "application/jsonl",
                    }
                    raw = None
                    query = "dataOnly=true"
                    if upload:
                        headers["Content-Type"] = "application/jsonl"
                        query = "conflict=skip&dryRun=true"
                        c.arguments = {"upload": transfer.data(base)}
                        raw = c.arguments["upload"].encode()
                    entry = Request(base + c.target + "?" + query, data=raw, headers=headers)
                    with urlopen(entry, timeout=3) as result:
                        out = result.read().decode()
                    event = peer.events[-1]
                    obs = dict(requests=[event], exit=0, stdout=out, stderr="")
                    self.assertFalse(qualify.grade(c, obs, mount, VERSION))
                    if upload:
                        event["raw"] = event["raw"].replace(": ", ":")
                        self.assertIn("request", qualify.grade(c, obs, mount, VERSION))
                    else:
                        obs["stdout"] = out.splitlines()[0] + "\n"
                        self.assertIn("JSON value", qualify.grade(c, obs, mount, VERSION))


if __name__ == "__main__":
    unittest.main()
