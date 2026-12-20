"""Source checks and independent SQLite examples. No installed service required."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from check import AMBIENT, BASE, load_package, parse, resolve, surface


class Contracts(unittest.TestCase):
    def test_binding_and_commands(self):
        manifest = resolve(None, "annotation", None)
        bound = load_package(manifest, resolve=resolve, ambient=AMBIENT)
        self.assertFalse(bound.diagnostics, bound.diagnostics)
        ops = surface(parse(manifest))
        self.assertEqual({k: (v[0]["extern.cli.name"], v[2]) for k, v in ops.items()},
                         {"addLabels": ("label add", False), "removeLabels": ("label remove", False),
                          "listComments": ("comments", True)})
        issue = BASE / "issue/rc7"
        commands = surface(parse(issue / "operations.lumen.md"))
        self.assertTrue(ops.keys().isdisjoint(commands))
        names = [op[0]["extern.cli.name"] for op in [*ops.values(), *commands.values()]]
        self.assertEqual(len(names), len(set(names)))
        for name in ("Comment", "Label"):
            self.assertEqual(bound.root.exports[name].node.conformance[0].name.path, ["Annotation"])
        target = bound.root.exports["Annotation"].node.body.fields[0]
        self.assertEqual(target.metadata.extra["extern.bdp.relationship"], "AnnotationTarget")
        types = [i["Declaration"]["TypeDeclaration"] for i in parse(issue / "issue.lumen.md")["items"]
                 if "TypeDeclaration" in i.get("Declaration", {})]
        fields = next(t["body"]["fields"] for t in types if t["name"] == "Issue")
        computed = {f["name"] for f in fields if f["modifier"] == "computed"}
        self.assertTrue({"parentIssue", "blockedBy", "labels", "labelNames", "comments",
                         "dependencyCount", "dependentCount", "commentCount"} <= computed)
        self.assertNotIn("parent", computed)


class Examples(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "examples.db"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE issue(id TEXT PRIMARY KEY, visible INTEGER);
            INSERT INTO issue VALUES ('i',1), ('p',1), ('b',1), ('hidden',0);
            CREATE TABLE label(id TEXT PRIMARY KEY, target TEXT, name TEXT, rev TEXT, live INTEGER DEFAULT 1);
            CREATE UNIQUE INDEX active ON label(target,name) WHERE live=1;
            CREATE TABLE comment(id TEXT PRIMARY KEY, target TEXT, stamp TEXT, author TEXT,
                                 principal TEXT, visible INTEGER, live INTEGER DEFAULT 1);
            CREATE TABLE edge(src TEXT, dst TEXT, kind TEXT);
        """)
        for table in ("label", "comment"):
            self.db.execute(f"""CREATE TRIGGER check_{table} BEFORE INSERT ON {table}
                WHEN NOT EXISTS (SELECT 1 FROM issue WHERE visible AND id=new.target)
                BEGIN SELECT RAISE(ABORT,'target'); END""")
            self.db.execute(f"""CREATE TRIGGER retire_{table} AFTER DELETE ON issue
                BEGIN UPDATE {table} SET live=0 WHERE target=old.id; END""")

    def test_label_live_key(self):
        # Two independent transactions race a direct Core create.
        start = threading.Barrier(2)

        def create(id_):
            with closing(sqlite3.connect(self.path)) as db, db:
                start.wait(timeout=5)
                try:
                    db.execute("INSERT INTO label VALUES (?, 'i','red','r-x',1)", (id_,))
                except sqlite3.IntegrityError:
                    return False
                return True

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(create, ["a", "b"]), [True, False])
        self.db.execute("INSERT INTO label VALUES ('c','i','blue','r-z',1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE label SET name='red' WHERE id='c'")

    def test_label_key_upsert_remove_absent_new_application(self):
        def add(id_, rev):
            self.db.execute("""INSERT INTO label VALUES (?, 'i','red',?,1)
                ON CONFLICT(target,name) WHERE live=1 DO NOTHING""", (id_, rev))
            return self.db.execute("SELECT id,rev FROM label WHERE live").fetchone()

        self.assertEqual(add("a", "r-q"), ("a", "r-q"))
        before = self.db.total_changes
        self.assertEqual(add("b", "r-x"), ("a", "r-q"))
        self.assertEqual(self.db.total_changes, before)
        for expected in (1, 0):
            self.assertEqual(self.db.execute("UPDATE label SET live=0 WHERE live").rowcount, expected)
        self.assertEqual(add("c", "r-a"), ("c", "r-a"))
        self.assertEqual(self.db.execute("SELECT name FROM label WHERE id='a' AND rev='r-q'").fetchone(),
                         ("red",))

    def append(self, id_, target="i", author="caller", authorized=False, visible=True):
        if author != "caller" and not authorized:
            raise PermissionError
        self.db.execute("INSERT INTO comment VALUES (?,?,'same',?,'caller',?,1)",
                        (id_, target, author, visible))

    def test_comment_order_and_attribution(self):
        with self.assertRaises(PermissionError):
            self.append("bad", author="guest")
        for id_ in ("z", "b", "a"):
            self.append(id_, author="guest", authorized=True)
        for _ in range(3):
            self.assertEqual(self.db.execute("SELECT id,author,principal FROM comment ORDER BY rowid").fetchall(),
                             [(k, "guest", "caller") for k in ("z", "b", "a")])

    def test_annotation_live_target_and_retirement(self):
        for target in ("missing", "hidden"):
            with self.assertRaises(sqlite3.IntegrityError):
                self.append("x", target)
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.execute("INSERT INTO label VALUES ('x',?,'red','r-x',1)", (target,))
        self.append("a")
        self.db.execute("INSERT INTO label VALUES ('b','i','red','r-x',1)")
        self.db.commit()
        for rollback in (True, False):
            self.db.execute("DELETE FROM issue WHERE id='i'")
            if rollback:
                self.db.rollback()
            else:
                self.db.commit()
            for table in ("issue", "label", "comment"):
                where = "id='i'" if table == "issue" else "live"
                self.assertEqual(self.db.execute(f"SELECT count(*) FROM {table} WHERE {where}").fetchone(),
                                 (int(rollback),))

    def test_issue_list_computed(self):
        self.append("z")
        self.append("a", visible=False)
        self.db.executescript("""
            INSERT INTO edge VALUES ('i','p','parent'), ('i','b','blocks'),
                ('i','hidden','blocks'), ('p','i','related'), ('hidden','i','related');
            INSERT INTO label VALUES ('a','i','red','r-x',1), ('b','i','blue','r-y',0);
        """)
        # One request, with visibility applied before filtering, sorting and limiting.
        rows = self.db.execute("""
            WITH visible AS (SELECT id FROM issue WHERE visible),
            links AS (SELECT * FROM edge WHERE src IN visible AND dst IN visible),
            listing AS (SELECT id,
                (SELECT dst FROM links WHERE src=v.id AND kind='parent') AS parentIssue,
                (SELECT group_concat(dst) FROM links WHERE src=v.id AND kind='blocks') AS blockedBy,
                (SELECT group_concat(name) FROM label WHERE live AND target=v.id) AS labelNames,
                (SELECT count(*) FROM links WHERE src=v.id) AS dependencyCount,
                (SELECT count(*) FROM links WHERE dst=v.id) AS dependentCount,
                (SELECT count(*) FROM comment WHERE live AND visible AND target=v.id) AS commentCount
                FROM visible v)
            SELECT * FROM listing WHERE commentCount < 2 ORDER BY commentCount DESC LIMIT 1
        """).fetchall()
        self.assertEqual(rows, [("i", "p", "b", "red", 2, 1, 1)])


if __name__ == "__main__":
    unittest.main()
