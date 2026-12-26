"""Offline only. Destructive mutations target copies of the normalized observations."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .core_evidence import encode
from .delivery import (check_delivery, check_exit, check_observations, deletion,
                       delivery, operands)
from .rc8_exits import cases, output_ok


class Delivery(unittest.TestCase):
    def test_route_specific_status(self):
        for name, expected in (("blocked-close", 1), ("missing-update", 1),
                               ("partial-close", 1), ("guard-only-update", 13)):
            check_exit("native-oss", name, expected)
            self.assertRaises(ValueError, check_exit, "native-oss", name, 4)
        for case in cases():
            check_exit("bdp", case.name, case.exit)
            for bad in {1, 13, 4} - {case.exit}:
                self.assertRaises(ValueError, check_exit, "bdp", case.name, bad)
            if case.body:
                raw = encode(case.body).encode()
                for channels in [(raw, b""), (b"", raw)]:
                    self.assertTrue(output_ok(case, *channels))
                self.assertFalse(output_ok(case, raw, raw))

    def test_delivery(self):
        for mount in ("", "/v-bdp"):
            rows = delivery(mount)
            self.assertEqual(len(rows), 20)
            for key, row in rows.items():
                tty, placement, kind = key
                with self.subTest(mount=mount, key=key):
                    flag = "--output-mode" if kind == "usage" else "--output-format"
                    self.assertEqual(row["argv"][0 if placement == "before" else -2], flag)
                    self.assertIs(row["tty"], tty)
                    raw = {"read": b'{"id":{"id":"item"},"type":"note","body":"v"}',
                           "failure": b'{"kind":"failure","error":"name reserved"}',
                           "success": b'"renamed-17"', "usage": b""}
                    row.update(stdout=raw[kind.removeprefix("markdown-")], stderr=b"")
                    check_delivery(key, mount, row)

                    def reject(**changes):
                        self.assertRaises(ValueError, check_delivery, key, mount,
                                          {**row, **changes})

                    reject(requests=row["requests"] + [dict(method="GET", path="/fallback")])
                    reject(exit=13)
                    reject(delivery="terminal-layout")
                    reject(stdout=b'{"kind":"canceled"}')
                    if kind == "usage":
                        self.assertEqual((row["requests"], row["frames"], row["exit"]),
                                         ([], [], 1))
                        continue
                    request, = row["requests"]
                    self.assertEqual(request["method"], "GET" if kind == "read" else "POST")
                    reject(requests=[request, request])
                    reject(requests=[dict(request, accept="*/*")])
                    if kind == "read":
                        self.assertNotIn("body", request)
                        reject(requests=[dict(request, body={"outputFormat": "json"})])
                        continue
                    fmt = "markdown" if kind == "markdown-failure" else "json"
                    self.assertEqual(request["body"]["outputFormat"], fmt)
                    self.assertEqual(request["accept"], "text/markdown" if fmt == "markdown"
                                     else "application/json")
                    self.assertEqual(row["exit"], 4 if kind.endswith("failure") else 0)
                    self.assertEqual([f["outputFormat"] for f in row["frames"]], [fmt, "json"])
                    reject(requests=[dict(request, body={"arguments": {"ifRevision": "r7"}})])
                    reject(frames=row["frames"] * 2)
                    reject(frames=[])
                    enter, leave = row["frames"]
                    reject(frames=[enter, dict(leave, cause="other")])
                    reject(frames=[enter, dict(leave, outputFormat="markdown")])
                    reject(frames=[dict(enter, outputFormat="page"), leave])

    def test_core_without_position_hints(self):
        for mount in ("", "/v-bdp"):
            targets, deletes = operands(mount), deletion(mount)
            check_observations(mount, targets, deletes)
            self.assertEqual([r["status"] for r in targets["ordered"]["requests"]],
                             [200, 404, 200, 200])
            self.assertEqual([r["path"] for r in targets["ordered"]["requests"]],
                             [mount + path for path in ("/item?revision=r1", "/missing",
                                                        "/item?revision=r2", "/item?revision=r1")])
            for name, row in targets.items():
                bad = deepcopy(targets)
                if row["requests"]:
                    bad[name]["requests"].pop()
                else:
                    self.assertEqual(row["exit"], 1)
                    bad[name]["requests"].append({"method": "POST"})
                self.assertRaises(ValueError, check_observations, mount, bad, deletes)
            for name, row in deletes.items():
                request, = row["requests"]
                if name == "direct":
                    self.assertNotIn("dryRun", request["arguments"])
                elif name in ("true", "default", "dependent"):
                    self.assertIs(request["arguments"]["dryRun"], True)
                else:
                    self.assertIs(request["arguments"]["dryRun"], False)
                if name == "consent-missing":
                    self.assertEqual((request["status"], row["exit"]), (409, 4))
                commit = name in ("direct", "false")
                self.assertEqual(row["before"] != row["after"], commit)
                self.assertEqual(len(row["changes"]), int(commit))
                for field, value in [
                    ("allocated", ["extra"]), ("changes", [dict(kind="Updated")]),
                    ("requests", [request, request]), ("result", {}),
                    ("after", {"item": ["wrong", "live"]}),
                    ("requests", [dict(request, arguments=dict(request["arguments"],
                                                               cascade=True))]),
                ]:
                    bad = deepcopy(deletes)
                    bad[name][field] = value
                    self.assertRaises(ValueError, check_observations, mount, targets, bad)


if __name__ == "__main__":
    unittest.main()
