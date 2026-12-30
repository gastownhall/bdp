"""Small executable data-only transfer fixture, independent of product storage."""
from copy import deepcopy
import hashlib
import json
import unittest

if __package__:
    from .data_only import DATA, ROLES
else:
    from data_only import DATA, ROLES


SOURCE = "https://source.example/"
DEST = "https://destination.example/"
A, B = "urn:test:A", "urn:test:B"


def installations():
    return {
        A: ("A\n", {"base": B}, {"Audit", "Note"}),
        B: ("B\n", {}, {"Base"}),
    }


def closure(authorities, trusted):
    result = {}
    pending = set(authorities)
    while pending:
        key = pending.pop()
        if key in result:
            continue
        if key not in trusted:
            raise ValueError("unverified")
        document, aliases, _ = trusted[key]
        result[key] = dict(authority=key, definitionAuthority=key + ":definition",
                           version="1.0.0", imports=dict(aliases),
                           documentSha256=hashlib.sha256(document.encode()).hexdigest())
        pending.update(aliases.values())
    return result


def fixture(empty=False):
    rows = []
    for name, role in ROLES.items():
        if role == "data" and not empty:
            rev, authority, member, body = DATA[name]
            rows.append(dict(id=dict(id=name, rev=rev), type=member,
                             authority="urn:test:" + authority, body=deepcopy(body)))
    required = closure((r["authority"] for r in rows if "authority" in r), installations())
    return [dict(kind="data-export-begin", scope=SOURCE, cursor="snapshot-1",
                 requirements=list(required.values())),
            *rows, dict(kind="export-end", count=len(rows))]


def encode(records):
    return b"".join(json.dumps(r).encode() + b"\n" for r in records)


def require(condition):
    if not condition:
        raise ValueError("unsafe transfer")


def check_limits(limits, packages, records, size):
    for key, total in dict(maxPackages=packages, maxRecords=records, maxBytes=size).items():
        if key in limits:
            require(type(limits[key]) is int and limits[key] > 0 and total <= limits[key])


def preflight(segments, trusted, writes, *, preview=False, skip=(), atomic=True,
              offered=True, clean=True, limits=None, admit=False, existing=(),
              fail_at=None, receipts=None):
    """Model this fixture's independent audit and mutually dependent Notes."""
    require(offered)
    limits = limits or {}
    raw = bytearray()
    for part, final in segments:
        check_limits(limits, 0, 0, len(raw) + len(part))
        raw.extend(part)
        if not final and receipts is not None:
            progress = dict(receivedThrough=len(raw.splitlines()) - 1)
            if not atomic and not preview:
                progress["acceptedThrough"] = 0
            receipts.append(progress)
    require(clean)
    opening, *rows, end = map(json.loads, raw.splitlines())
    require(opening["kind"] == "data-export-begin" and "history" not in opening)
    require(end.get("kind") == "export-end" and type(end["count"]) is int
            and end["count"] == len(rows))
    manifest = opening.get("requirements")
    require(isinstance(manifest, list))
    check_limits(limits, len(manifest), len(rows), len(raw))
    expected = closure((r["authority"] for r in rows if "authority" in r), trusted)
    require(len(manifest) == len(expected) and
            {item["authority"]: item for item in manifest} == expected)
    ids = {r["id"]["id"] for r in rows}
    require(len(ids) == len(rows))
    dependencies = {}
    for row in rows:
        require(ROLES.get(row["id"]["id"]) == "data" and not row.get("retired"))
        require(row.get("current", True) is True and row["id"].get("scope") is None)
        if "authority" not in row:
            require(admit or row["id"]["id"] in existing)
            continue
        require(row["authority"] == A and row["type"] in trusted[A][2])
        if row["type"] == "Note":
            ref = row["body"]["required"]
            # This fixture's only proven foreign scope is outside both stores.
            if ref.get("scope") in ("uri", "https://foreign.example/"):
                continue
            require(ref.get("scope") is None and "rev" not in ref)
            dependencies[row["id"]["id"]] = ref["id"]
            require(ref["id"] in ids - set(skip) and
                    any(r["id"]["id"] == ref["id"] and r.get("authority") == A
                        and r["type"] == "Note" for r in rows))
    # Inject an application failure only after validating the last record.
    # Resolve complete groups only. Never expose a row whose target is pending.
    resolved = 0
    seen, needed = set(), set()
    for position, row in enumerate(rows, 1):
        if position == fail_at:
            break
        name = row["id"]["id"]
        seen.add(name)
        if name in dependencies:
            needed.add(dependencies[name])
        if needed <= seen and (not atomic or position == len(rows)):
            resolved = position
    prefix = rows[:resolved]
    applied = [r for r in prefix if r["id"]["id"] not in skip]
    if not preview:
        writes.extend(applied)
    report = dict(imported=len(applied), created=len(applied), updated=0, unchanged=0,
                  skipped=len(prefix) - len(applied), conflicts=[])
    if not preview and not atomic:
        report["acceptedThrough"] = len(prefix)
    return report


class FileControls(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.trusted = installations()

    def run_file(self, records, **options):
        def parts():
            yield encode(records[:2]), False
            self.assertEqual(self.writes, [])
            yield encode(records[2:]), True
        return preflight(parts(), self.trusted, self.writes, **options)

    def refuse(self, records, **options):
        with self.assertRaises(ValueError):
            self.run_file(records, **options)
        self.assertEqual(self.writes, [])

    def test_whole_file_bounds(self):
        records = fixture()
        limits = dict(maxPackages=2, maxRecords=3, maxBytes=len(encode(records)))
        self.run_file(records, limits=limits, preview=True)
        for key, value in limits.items():
            self.refuse(records, limits={key: value - 1}, atomic=False)
            self.run_file(records, limits={key: value + 1}, preview=True)
        check_limits({}, 300, 120000, 80000000)

    def test_ad_hoc_namesake(self):
        records = fixture()
        row = records[1]
        del row["authority"]
        row["type"] = "Note"
        row["body"] = {"required": {"id": "outside", "rev": "old"}}
        self.assertIn("Note", self.trusted[A][2])
        for preview in (True, False):
            self.refuse(records, preview=preview, atomic=False)
        self.run_file(records, preview=True, existing={"sys/audit"})
        self.run_file(records, admit=True)
        self.assertEqual(self.writes[0], row)
        self.assertNotIn("authority", self.writes[0])
        self.writes.clear()
        empty = fixture(True)
        empty[-1]["count"] = 1
        self.trusted.clear()
        preflight([(encode([empty[0], row, empty[1]]), True)], {}, self.writes, admit=True)
        self.assertEqual(self.writes, [row])

    def test_preflight_before_application(self):
        for atomic in (False, True):
            for preview in (False, True):
                receipts = []
                opts = dict(atomic=atomic, preview=preview, receipts=receipts)
                records = fixture()
                records[-2]["authority"] = "urn:missing"
                self.refuse(records, **opts)
                expected = {"receivedThrough": 1}
                if not atomic and not preview:
                    expected["acceptedThrough"] = 0
                self.assertEqual(receipts, [expected])
                self.refuse(fixture(), clean=False, **opts)
                records = fixture()
                records[-2]["body"]["required"]["id"] = "absent"
                self.refuse(records, **opts)

    def test_post_preflight_progress(self):
        records = fixture()
        for atomic in (False, True):
            for preview in (False, True):
                self.writes.clear()
                report = self.run_file(records, atomic=atomic, preview=preview, fail_at=3)
                n = 0 if atomic else 1
                self.assertEqual(self.writes, [] if preview else records[1:1+n])
                expected = dict(imported=n, created=n, updated=0, unchanged=0,
                                skipped=0, conflicts=[])
                if not atomic and not preview:
                    expected["acceptedThrough"] = 1
                self.assertEqual(report, expected)
        # Move x before the audit. A failure at y now blocks the entire prefix.
        records[1], records[2] = records[2], records[1]
        self.assertEqual(self.run_file(records, atomic=False, fail_at=3)["acceptedThrough"], 0)
        self.assertEqual(self.writes, [])
        self.assertEqual(self.run_file(records, atomic=False)["acceptedThrough"], 3)
        self.assertEqual(self.writes, records[1:-1])

    def test_current_and_empty(self):
        preflight([(encode(fixture(True)), True)], {}, self.writes)
        records = fixture()
        records[0]["metadata"] = {"requirements": []}
        records[0]["requirements"].reverse()
        records[1]["body"]["opaque"] = {"id": "outside", "rev": "old"}
        self.run_file(records, preview=True)
        self.assertEqual(self.writes, [])
        self.run_file(records)
        self.assertEqual(self.writes, records[1:-1])
        self.assertEqual([r["id"]["id"] for r in self.writes], ["sys/audit", "x", "y"])

    def test_foreign_and_null_scope(self):
        records = fixture()
        records[2]["body"]["required"]["scope"] = None
        records[3]["body"]["required"] = {"scope": "https://foreign.example/",
                                         "id": "other", "rev": "original"}
        self.run_file(records)
        self.assertEqual(self.writes, records[1:-1])

    def test_proof_drift(self):
        records = fixture()
        self.run_file(records, preview=True)
        del self.trusted[B]
        self.refuse(records)
        self.trusted[B] = ("B\r\n", {}, {"Base"})
        self.refuse(records, preview=True)
        self.trusted = installations()
        self.trusted[A][1]["other"] = B
        self.refuse(records)

    def test_manifest(self):
        for mutate in (
            lambda o: o.update(metadata={"requirements": o.pop("requirements")}),
            lambda o: o.update(history=True),
            lambda o: o.update(kind="export-begin"),
            lambda o: o["requirements"].pop(),
            lambda o: o["requirements"].append(o["requirements"][0]),
            lambda o: o["requirements"][0].update(version="1.0.1"),
            lambda o: o["requirements"][0].update(definitionAuthority=B),
        ):
            records = fixture()
            mutate(records[0])
            self.refuse(records)

    def test_late_failure(self):
        for options in (dict(offered=False), dict(clean=False),
                        dict(skip={"x"})):
            self.refuse(fixture(), **options)
        for change in (dict(id="mounted/b"), dict(id="absent"), dict(rev="x2"),
                       dict(scope=SOURCE), dict(scope=DEST), dict(scope="https://alias.example/")):
            records = fixture()
            records[-2]["body"]["required"].update(change)
            self.refuse(records)
            self.refuse(records, preview=True)
        for change in (dict(type="PackageDefinition"), dict(id={"id": "pkg"}),
                       dict(authority=B), dict(current=False), dict(retired=True), dict(id={"id": "x"})):
            records = fixture()
            records[-2].update(change)
            self.refuse(records)
        records = fixture()
        self.refuse(records[:-1])
        records[-1]["count"] = len(ROLES)
        self.refuse(records)
        self.refuse(fixture()[:-1] + [dict(kind="export-end", count=True)])


if __name__ == "__main__":
    unittest.main()
