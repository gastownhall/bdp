"""Executable Issue examples on a disposable SQLite store, independent of provider tests."""
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest


KEY = "issue.reopenReason"
SOURCE = Path(__file__).resolve().parents[2] / "specs/src/packages/issue/rc7/operations.lumen.md"


def reopen(db, request, *, provenance=True, audit=False):
    args = request["arguments"]
    target = args["issue"]["id"]
    evidence = request.get("provenance", {})
    if not provenance and "provenance" in request:
        raise ValueError("caller provenance unsupported")
    if "reason" in args:
        reason = args["reason"]
        if provenance:
            metadata = evidence.get("metadata", {})
            if KEY in metadata and metadata[KEY] != reason:
                raise ValueError("conflicting reason")
            evidence = {**evidence, "metadata": {**metadata, KEY: reason}}
        elif not audit:
            raise ValueError("cannot retain reason")
    with db:
        change = db.execute("UPDATE issue SET state='open' WHERE id=? AND state='closed'", (target,))
        if change.rowcount != 1:
            raise ValueError("not closed")
        if provenance:
            db.execute("INSERT INTO history VALUES (?,?)", (target, json.dumps(evidence)))
        elif "reason" in args:
            db.execute("INSERT INTO audit VALUES (?,?)", (target, reason))


class ReopenReason(unittest.TestCase):
    def setUp(self):
        source = SOURCE.read_text().split("## reopenIssue\n")[1].split("## deferIssue\n")[0]
        self.assertIn("reason?: text", source)
        contract = source.split("[issue-reopen-reason]")[1]
        self.assertIn(f"`{KEY}`", contract)
        self.request, self.expected = map(json.loads, re.findall(r"```json\n(.*?)\n```", contract, re.S))
        self.target = self.request["arguments"]["issue"]["id"]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.db"
        self.connect()
        self.db.executescript("""
            CREATE TABLE issue(id TEXT PRIMARY KEY, state TEXT);
            CREATE TABLE history(id TEXT, evidence TEXT);
            CREATE TABLE audit(id TEXT, reason TEXT);
        """)
        with self.db:
            self.db.execute("INSERT INTO issue VALUES (?, 'closed')", (self.target,))

    def connect(self):
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def test_pinned_provenance(self):
        reopen(self.db, self.request)
        revision = self.db.execute("SELECT rowid FROM history").fetchone()[0]
        with self.db:
            self.db.execute("INSERT INTO history VALUES (?, '{}')", (self.target,))
        row = self.db.execute("SELECT evidence FROM history WHERE rowid=?", (revision,)).fetchone()
        self.assertEqual(json.loads(row[0]), self.expected)
        self.assertEqual(self.expected["metadata"][KEY], self.request["arguments"]["reason"])
        self.assertNotIn(KEY, self.request["provenance"]["metadata"])

    def test_conflicting_key(self):
        self.request["provenance"]["metadata"][KEY] = "different"
        with self.assertRaisesRegex(ValueError, "conflicting reason"):
            reopen(self.db, self.request)
        self.assert_unchanged()

    def assert_unchanged(self):
        self.assertEqual(self.db.execute("SELECT state FROM issue").fetchall(), [("closed",)])
        for table in ("history", "audit"):
            self.assertEqual(self.db.execute(f"SELECT * FROM {table}").fetchall(), [])

    def test_without_audit(self):
        self.request.pop("provenance")
        with self.assertRaisesRegex(ValueError, "cannot retain"):
            reopen(self.db, self.request, provenance=False)
        self.assert_unchanged()
        del self.request["arguments"]["reason"]
        reopen(self.db, self.request, provenance=False)
        self.assertEqual(self.db.execute("SELECT state FROM issue").fetchone(), ("open",))
        self.assertEqual(self.db.execute("SELECT * FROM audit").fetchall(), [])

    def test_durable_audit(self):
        with self.assertRaisesRegex(ValueError, "caller provenance unsupported"):
            reopen(self.db, self.request, provenance=False, audit=True)
        self.assert_unchanged()
        self.request.pop("provenance")
        reopen(self.db, self.request, provenance=False, audit=True)
        self.db.close()
        self.connect()
        self.assertEqual(self.db.execute("SELECT * FROM history").fetchall(), [])
        self.assertEqual(self.db.execute("SELECT id,reason FROM audit").fetchall(),
                         [(self.target, self.request["arguments"]["reason"])])


if __name__ == "__main__":
    unittest.main()
