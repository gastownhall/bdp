import contextlib
import io
import unittest

from advisory import render
from coverage_gate import check, receipts
from pathlib import Path
import tempfile


class Notices(unittest.TestCase):
    def test_push_fix_inherit_and_unavailable(self):
        clean = ({}, set())
        key = ("set1", "specs/src/protocol.lumen.md")
        stale = ({key: ("a", "b")}, None)
        changed = ({key: ("c", "b")}, None)
        unknown = (None, None)
        bad = ({}, {"1329-combined-update-guard-null"})
        for base, head, phrase, blocked in (
            (clean, stale, "New or changed", True),
            (stale, changed, "New or changed", True),
            (stale, stale, "Inherited", False),
            (stale, clean, "56 revision cases", False),
            (clean, bad, "New mismatch", True),
            (bad, bad, "Inherited", False),
            (unknown, bad, "Unattributed", True),
            (unknown, stale, "Unattributed", True),
            (unknown, clean, "incomplete", True),
            (clean, unknown, "incomplete", True),
        ):
            log, summary = io.StringIO(), io.StringIO()
            with self.subTest(phrase=phrase), contextlib.redirect_stdout(log):
                self.assertEqual(render(base, head, summary), int(blocked))
                self.assertIn(phrase, summary.getvalue())
                self.assertEqual("::error " in log.getvalue(), blocked)
                if head == stale:
                    self.assertIn("file=" + key[1], log.getvalue())


class Coverage(unittest.TestCase):
    def test_changed_lines_require_real_controls(self):
        path = "specs/src/bdp-cli.lumen.md"
        hunks = {(path, 0, 0), (path, 12, 16)}
        passed = {"client:Help.test_visible", "client:Help.test_conflict"}
        pair = " | client:Help.test_visible | client:Help.test_conflict"
        full = f"Coverage: {path}:0-16" + pair
        self.assertEqual(check(hunks, full, passed), [])
        self.assertEqual(check(set(), "", passed), [])
        for bad in ("", full.replace("0-16", "12-16"), full.replace("0-16", "0-15"),
                    full.replace("0-16", "99"), full.replace("visible", "conflict"),
                    full.replace("conflict", "absent"), full.replace("cli", "other"),
                    full + "\nCoverage: incomplete", full + " trailing"):
            with self.subTest(bad=bad):
                self.assertTrue(check(hunks, bad, passed))
        self.assertTrue(check(set(), full, passed))

    def test_missing_receipts_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                list(receipts(Path(tmp)))
            (Path(tmp) / "passed-client.json").write_text("[]")
            with self.assertRaises(ValueError):
                list(receipts(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
