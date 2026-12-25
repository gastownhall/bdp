import contextlib
import io
import unittest

from advisory import render


class Notices(unittest.TestCase):
    def test_push_fix_inherit_and_unavailable(self):
        clean = ({}, set())
        key = ("set1", "specs/src/protocol.lumen.md")
        stale = ({key: ("a", "b")}, None)
        changed = ({key: ("c", "b")}, None)
        unknown = (None, None)
        bad = ({}, {"1329-combined-update-guard-null"})
        for base, head, phrase, warning in (
            (clean, stale, "New or changed", True),
            (stale, changed, "New or changed", True),
            (stale, stale, "Inherited", False),
            (stale, clean, "56 revision cases", False),
            (clean, bad, "New mismatch", True),
            (bad, bad, "Inherited", False),
            (unknown, bad, "Unattributed", True),
            (unknown, stale, "Unattributed", True),
            (clean, unknown, "incomplete", True),
        ):
            log, summary = io.StringIO(), io.StringIO()
            with self.subTest(phrase=phrase), contextlib.redirect_stdout(log):
                render(base, head, summary)
                self.assertIn(phrase, summary.getvalue())
                self.assertEqual("::warning " in log.getvalue(), warning)
                if head == stale:
                    self.assertIn("file=" + key[1], log.getvalue())


if __name__ == "__main__":
    unittest.main()
