"""Exercise the public Issue sync profile against isolated synthetic stores."""

import sqlite3
import sys
from contextlib import closing, contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from adapter import Adapter, Conflict
from provider import SCOPE, Provider, Refused, encode, load

STAMP = "2026-01-01T00:00:00Z"
NEXT = "2026-01-01T00:00:01Z"
OLDER = "2025-12-31T23:59:57Z"
BLOCK = {"kind": "Blocks", "direction": "outgoing", "peer": {"id": "43"}}
PARENT = ("ParentChild", "local/42", "local/41")
BLOCKED = ("Blocks", "local/42", "local/43")
ADD = {"target": {"id": "42"}, "addDependencies": [BLOCK]}
REMOVE = {"target": {"id": "42"}, "removeDependencies": [BLOCK]}


def write(key, fields):
    return {
        "arguments": {"target": {"id": "42"}, "fields": fields},
        "idempotencyKey": key,
    }


@contextmanager
def rejected(error=Refused, status=None):
    try:
        yield
    except error as exc:
        if status is not None:
            assert exc.args == (status,), exc
    else:
        raise AssertionError("expected refusal")


def altered(catalog, name, setting):
    other = deepcopy(catalog)
    for op in other["operations"]:
        if op["body"]["memberName"] == "sync/" + name:
            if setting is None:
                del op["body"]["idempotency"]
            else:
                op["body"]["idempotency"] = setting
    return other


class Pair:
    def __init__(self, root, captures, secondary=False):
        self.root = root
        self.catalog = load("discovery")
        self.scope = SCOPE
        if secondary:
            self.scope = SCOPE + "-copy"
            self.catalog["descriptor"]["scope"] = self.scope
            for n, op in enumerate(self.catalog["operations"]):
                op["id"]["id"] = f"actions/{n}"
        self.captures = captures
        self.reopen()
        if secondary:
            with self.native:
                self.native.execute("DELETE FROM native")

    def close(self):
        self.local.close()
        self.native.close()

    def reopen(self):
        if hasattr(self, "native"):
            self.close()
        self.local = sqlite3.connect(self.root / "local.db")
        self.native = sqlite3.connect(self.root / "native.db")
        self.provider = Provider(self.native, self.catalog, self.captures)
        self.a = self.connect()

    def connect(
        self,
        binding="primary",
        catalog=None,
        generation="writer-journal-1",
        writer=True,
        transport=None,
    ):
        return Adapter(
            self.local,
            transport or self.provider.call,
            catalog or self.catalog,
            binding,
            self.scope,
            generation,
            single_writer=writer,
        )

    def attempts(self):
        with closing(
            sqlite3.connect((self.root / "native.db").as_uri() + "?mode=ro", uri=True)
        ) as reader:
            return [
                r[0] for r in reader.execute("SELECT key FROM attempts ORDER BY rowid")
            ]

    def edges(self):
        return set(
            self.local.execute(
                "SELECT kind,source,target FROM edges WHERE binding='primary'"
            )
        )

    def native_edit(self, ident="42", stamp=STAMP, **changes):
        row = self.provider.row(ident)
        row["fields"].update(changes)
        row["updatedAt"] = stamp
        with self.native:
            self.provider.save(row)

    def local_edit(self, **changes):
        fields = self.a.saved("42")[1]
        fields.update(changes)
        with self.local:
            self.local.execute(
                "UPDATE local SET fields=? WHERE binding='primary' AND id='42'",
                (encode(fields),),
            )

    def disabled(self, name, request, pending=False):
        for flag in (False, None):
            client = self.connect(catalog=altered(self.catalog, name, flag))
            before = self.local.total_changes, len(self.provider.routes_called)
            with rejected(status=501):
                if pending:
                    client.recover()
                else:
                    client.write(name, request)
            assert before == (
                self.local.total_changes,
                len(self.provider.routes_called),
            )

    def idle(self):
        before = self.local.total_changes, self.attempts()
        self.a.pull()
        self.a.pull(full=True)
        assert before == (self.local.total_changes, self.attempts())


def smoke(pair):
    for wrong in ("scope", "authority", "duplicate"):
        catalog = load("discovery")
        if wrong == "scope":
            catalog["descriptor"]["scope"] = "urn:example:other"
        elif wrong == "duplicate":
            catalog["operations"].append(catalog["operations"][0])
        else:
            catalog["operations"][0]["body"]["packageAuthority"] = "urn:example:other"
        with rejected():
            pair.connect(catalog=catalog)
    pair.a.pull()
    pair.a.point("41")
    pair.native_edit(description=None)
    for name in ("updateIssue", "createIssue"):
        req = load(name)["request"]
        pair.disabled(name, req)
        with rejected(status=501):
            pair.connect(writer=False).write(name, req)
        if name == "updateIssue":
            pair.a.write(name, req)
        else:
            with rejected(ConnectionError):
                pair.a.write(name, req, lose=True)
            previous = pair.captures[-1]
            pair.reopen()
            pair.disabled(name, req, pending=True)
            with rejected():
                pair.connect(generation="replacement").recover()
            pair.provider.denied = True
            with rejected(status=403):
                pair.a.recover()
            pair.provider.denied = False
            pair.a.recover()
            assert pair.captures[-1] == previous
    assert len(pair.attempts()) == 2
    assert not pair.a.pending()
    assert pair.a.pull() == 4
    pair.idle()


def inventory(pair):
    a = pair.a
    assert a.pull() == 3 and pair.provider.lookups == 12
    assert a.checkpoint("default") == STAMP
    assert a.pull() == 3
    assert pair.captures[-1]["request"]["arguments"] == {
        "since": "2025-12-31T23:59:59Z"
    }
    assert len(a.read("fetchIssues", {"since": STAMP})) == 3
    assert a.read("fetchIssues", {"since": NEXT}) == []
    for invalid in [None, "not-a-time", "2026-02-29T00:00:00Z"]:
        with rejected(status=400):
            a.read("fetchIssues", {"since": invalid})
    pair.native_edit(title="Same second")
    a.pull()
    assert a.saved("42")[1]["title"] == "Same second"
    stale = pair.provider.row("42")
    a.write(
        "updateIssue",
        write("edit", {"title": "Confirmed", "blocked": True, "description": None}),
    )
    pair.provider.lag["42"] = stale
    before = pair.local.total_changes
    a.pull()
    assert pair.captures[-1]["name"] == "fetchIssue"
    assert before == pair.local.total_changes
    assert (
        a.saved("42")[1]["blocked"] is True and a.saved("42")[1]["description"] is None
    )
    pair.provider.lag.clear()
    pair.native_edit("41", stamp=NEXT, title="First")
    pair.native_edit(stamp=NEXT, title="Newer")
    for failure in (("page", 3), ("43", "children")):
        pair.provider.fail = failure
        with rejected(status=503):
            a.pull()
        assert pair.local.total_changes == before
    pair.provider.fail = None
    with rejected(InterruptedError):
        a.pull(interrupt=True, view="other")
    assert a.checkpoint("other") is None and a.checkpoint("default") == STAMP
    assert (
        a.saved("41")[1]["title"] == "Parent"
        and a.saved("42")[1]["title"] == "Confirmed"
    )
    a.pull()
    assert a.checkpoint("default") == NEXT
    pair.provider.hidden.add("41")
    a.pull(view="limited")
    assert a.saved("41") and pair.captures[-1]["request"]["arguments"] == {}
    pair.provider.hidden.clear()
    pair.native_edit("41", OLDER, title="Late")
    a.pull()
    assert a.saved("41")[1]["title"] == "First"
    a.pull(full=True)
    assert a.saved("41")[1]["title"] == "Late" and a.checkpoint("default") == NEXT
    # Simulate a newly visible insert with an old timestamp. Absence never
    # deletes a binding, and only repair can reach this record after NEXT.
    late = pair.provider.row("43")
    late.update(ref={"id": "46"}, identifier="4046", updatedAt=OLDER)
    late["url"] = late["url"].replace("/43", "/46")
    with pair.native:
        pair.provider.save(late)
    a.pull()
    assert a.saved("46") is None
    a.pull(full=True)
    assert a.saved("46") and a.checkpoint("default") == NEXT
    pair.reopen()
    pair.idle()


def fields(pair):
    pair.a.pull()
    original = pair.provider.row("42")
    missing = deepcopy(original)
    del missing["fields"]["description"]
    with pair.native:
        pair.provider.save(missing)
    before = pair.local.total_changes
    with rejected(status=503):
        pair.a.pull()
    assert (
        pair.local.total_changes == before
        and pair.a.saved("42")[1]["description"] == "Text"
    )
    with pair.native:
        pair.provider.save(original)
    pair.native_edit(description=None)
    pair.a.pull()
    assert pair.a.saved("42")[1]["description"] is None
    pair.local_edit(blocked=True, title="Local")
    pair.native_edit(title="Remote")

    def omit(address, request):
        reply = pair.provider.call(address, request)
        del reply["outcome"]["value"]["fields"]["blocked"]
        return reply

    client = pair.connect(transport=omit)
    before = pair.local.total_changes
    for policy, clock, comparable in (
        (None, NEXT, True),
        ("newer", None, True),
        ("newer", STAMP, True),
        ("newer", NEXT, False),
    ):
        with rejected(Conflict):
            client.resolve("42", "conflict", policy, clock, comparable)
    assert before == pair.local.total_changes and not pair.attempts()
    client.resolve("42", "remote", "remote")
    baseline, values = client.saved("42")
    assert values["blocked"] is True and baseline["fields"]["blocked"] is False
    assert values["title"] == "Remote" and values["labels"] == ["preserved"]
    pair.local_edit(title="Preferred")
    pair.native_edit(title="Different")
    pair.a.resolve("42", "local", "local")
    assert pair.provider.row("42")["fields"]["title"] == "Preferred"
    pair.local_edit(title="Older")
    pair.native_edit(title="Latest")
    pair.a.resolve("42", "prefer-new", "newer", OLDER, True)
    assert pair.a.saved("42")[1]["title"] == "Latest"
    pair.local_edit(title="Latest local")
    pair.native_edit(title="Earlier remote")
    pair.a.resolve("42", "prefer-local", "newer", NEXT, True)
    assert pair.attempts() == ["local", "prefer-local"]
    pair.idle()


def uncertain(pair):
    pair.a.pull()
    pair.provider.fail = "refuse"
    with rejected(status=400):
        pair.a.write("updateIssue", write("original", {"title": "Invalid"}))
    assert not pair.a.pending() and not pair.attempts()
    pair.provider.fail = None
    alternate = pair.connect(binding="alternate")
    alternate.pull()
    primary = pair.a.saved("42")
    with rejected(ConnectionError):
        alternate.write("updateIssue", write("lost", {"title": "Alternate"}), lose=True)
    saved = pair.captures[-1]
    pair.reopen()
    alternate = pair.connect(binding="alternate")
    pending = alternate.pending()
    pair.provider.fail = "refuse"
    with rejected(status=400):
        alternate.recover()
    assert pending == alternate.pending()
    pair.provider.fail = None
    alternate.recover()
    assert pair.captures[-1] == saved and pair.a.saved("42") == primary
    assert alternate.saved("42")[1]["title"] == "Alternate" and pair.attempts() == [
        "lost"
    ]
    pair.provider.fail = "upstream-loss"
    with rejected(status=503):
        alternate.write("updateIssue", write("unknown", {"title": "Applied"}))
    pending = alternate.pending()
    pair.reopen()
    alternate = pair.connect(binding="alternate")
    with rejected(status=503):
        alternate.recover()
    assert alternate.pending() == pending and pair.attempts() == ["lost", "unknown"]
    assert pair.provider.row("42")["fields"]["title"] == "Applied"
    assert alternate.saved("42")[1]["title"] == "Alternate"
    assert pair.a.saved("42") == primary


def links(pair):
    pair.a.pull()
    assert pair.edges() == {PARENT}
    add = {"arguments": ADD, "idempotencyKey": "add"}
    remove = {"arguments": REMOVE, "idempotencyKey": "remove"}
    for request in (add, remove):
        pair.disabled("updateIssue", request)
    peer = pair.provider.row("43")
    with pair.native:
        pair.provider.save(dict(peer, identifier="5000"))
    with rejected():
        pair.a.write("updateIssue", add)
    assert not pair.a.pending() and not pair.attempts()
    with pair.native:
        pair.provider.save(peer)
    for request in (add, remove):
        with rejected(ConnectionError):
            pair.a.write("updateIssue", request, lose=True)
        original = pair.captures[-1]
        pair.reopen()
        pair.disabled("updateIssue", request, pending=True)
        with pair.local:
            pair.local.execute("UPDATE local SET slot='replacement' WHERE id='43'")
        before = len(pair.provider.routes_called)
        with rejected():
            pair.a.recover()
        assert len(pair.provider.routes_called) == before
        with pair.local:
            pair.local.execute("UPDATE local SET slot='local/43' WHERE id='43'")
        pair.a.recover()
        assert pair.captures[-1] == original
        present = request == add
        assert pair.edges() == ({BLOCKED, PARENT} if present else {PARENT})
        a, b = pair.provider.row("42"), pair.provider.row("43")
        assert (BLOCK in a["dependencies"]) == present
        reverse = dict(BLOCK, direction="incoming", peer={"id": "42"})
        assert (reverse in b["dependencies"]) == present
        assert a["fields"]["blocked"] is False
        if present:
            pair.a.write("updateIssue", write("manual", {"blocked": True}))
            assert pair.edges() == {PARENT, BLOCKED}
            pair.a.write("updateIssue", write("clear", {"blocked": False}))
            assert pair.edges() == {PARENT, BLOCKED}
    assert pair.attempts() == ["add", "manual", "clear", "remove"]
    with rejected(InterruptedError):
        pair.a.write("updateIssue", dict(add, idempotencyKey="again"), interrupt=True)
    assert pair.a.pending()[1] and pair.edges() == {PARENT}
    with pair.local:
        pair.local.execute("UPDATE local SET slot='replacement' WHERE id='43'")
    with rejected():
        pair.a.recover()
    assert pair.edges() == {PARENT} and pair.a.pending()[1]
    with pair.local:
        pair.local.execute("UPDATE local SET slot='local/43' WHERE id='43'")
    pair.reopen()
    before = len(pair.captures)
    pair.a.recover()
    assert pair.edges() == {PARENT, BLOCKED}
    assert all(item["name"] == "fetchIssue" for item in pair.captures[before:])
    pair.a.pull(full=True)
    # A missing remote edge cannot by itself authorize a local unlink.
    for ident in ("42", "43"):
        doc = pair.provider.row(ident)
        doc["dependencies"] = [e for e in doc["dependencies"] if e["kind"] != "Blocks"]
        with pair.native:
            pair.provider.save(doc)
    pair.a.pull(full=True)
    assert pair.edges() == {PARENT, BLOCKED}
    pair.idle()


def guard(pair):
    pair.a.pull()
    route = pair.a.routes["updateIssue"][0]
    for args in (
        dict(ADD, ifRevision="r1"),
        dict(ADD, fields={"blocked": True}),
        dict(ADD, addDependencies=[BLOCK, dict(BLOCK, peer={"id": "41"})]),
        {"target": {"id": "42"}, "fields": {"priority": 1}},
    ):
        req = {"arguments": args, "idempotencyKey": "refused"}
        before = pair.local.total_changes, len(pair.provider.routes_called)
        with rejected(status=501):
            pair.a.write("updateIssue", req)
        assert before == (pair.local.total_changes, len(pair.provider.routes_called))
        with rejected(status=501):
            pair.provider.call(route, req)
    assert not pair.attempts()
    pair.a.write("updateIssue", write("closed", {"status": "closed"}))
    with rejected(status=400):
        pair.provider.call(route, write("closed", {"status": "open"}))
    assert pair.provider.row("42")["fields"]["status"] == "closed"
    pair.a.write("updateIssue", write("reopen", {"status": "open"}))
    assert pair.attempts() == ["closed", "reopen"]
    pair.idle()


def paired(first, second):
    """Use confirmed receipts for correspondence between two distinct inventories."""
    first.a.pull()
    mapping = {}
    for ident in ("41", "42", "43"):
        fields = deepcopy(first.a.saved(ident)[1])
        fields["status"] = "open"
        reply = second.a.write(
            "createIssue",
            {"arguments": {"fields": fields}, "idempotencyKey": "copy-" + ident},
        )
        mapping[ident] = reply["outcome"]["value"]["ref"]["id"]
    assert set(mapping).isdisjoint(mapping.values())
    assert second.a.pull() == 3
    a = mapping["42"]
    b = mapping["43"]
    c = mapping["41"]

    def edit(pair, ident, key, **fields):
        request = write(key, fields)
        request["arguments"]["target"]["id"] = ident
        return pair.a.write("updateIssue", request)["outcome"]["value"]["fields"]

    edited = edit(
        second, a, "close", title="Changed", description=None, status="closed"
    )
    edit(first, "42", "accept", **edited)
    reopened = edit(first, "42", "open", status="open")
    edit(second, a, "return", **reopened)
    assert second.a.point(a)["fields"] == first.a.point("42")["fields"] == reopened
    assert reopened["title"] == "Changed" and reopened["description"] is None

    def link(pair, source, peer, kind, add, key):
        op = "addDependencies" if add else "removeDependencies"
        edge = {"kind": kind, "direction": "outgoing", "peer": {"id": peer}}
        pair.a.write(
            "updateIssue",
            {
                "arguments": {"target": {"id": source}, op: [edge]},
                "idempotencyKey": key,
            },
        )

    link(second, c, a, "ParentChild", True, "parent")
    for p, source, peer in ((first, "42", "43"), (second, a, b)):
        link(p, source, peer, "Blocks", True, "add")
        link(p, source, peer, "Blocks", False, "unlink")
        p.a.pull(full=True)
        p.reopen()
        p.idle()
    assert first.edges() == {PARENT}
    assert second.edges() == {("ParentChild", "local/" + a, "local/" + c)}
    assert second.a.point(a)["dependencies"] == [
        {"kind": "ParentChild", "peer": {"id": c}, "direction": "incoming"}
    ]


def main(out):
    out.mkdir()
    captures = []
    (out / "discovery.json").write_text(encode(load("discovery")))
    for check in (smoke, inventory, fields, uncertain, links, guard):
        with TemporaryDirectory() as tmp, closing(Pair(Path(tmp), captures)) as pair:
            check(pair)
            print(check.__name__, "passed", len(pair.attempts()), "native attempts")
        if check == smoke:
            for name in ("fetchIssue", "fetchIssues", "createIssue", "updateIssue"):
                sample = load(name)
                hit = next(
                    c
                    for c in captures
                    if c["name"] == name and c["request"] == sample["request"]
                )
                assert hit["reply"]["outcome"] == sample["reply"]["outcome"]
                (out / (name + ".json")).write_text(
                    encode({"request": hit["request"], "reply": hit["reply"]})
                )
    with TemporaryDirectory() as tmp:
        west_captures = []
        east = Path(tmp) / "east"
        west = Path(tmp) / "west"
        east.mkdir()
        west.mkdir()
        with (
            closing(Pair(east, captures)) as first,
            closing(Pair(west, west_captures, True)) as second,
        ):
            paired(first, second)
            other = out / "second"
            other.mkdir()
            (other / "discovery.json").write_text(encode(second.catalog))
            for name in ("fetchIssue", "fetchIssues", "createIssue", "updateIssue"):
                hit = next(c for c in west_captures if c["name"] == name)
                (other / (name + ".json")).write_text(
                    encode({"request": hit["request"], "reply": hit["reply"]})
                )
            (other / "all.json").write_text(encode(west_captures))
            print("Second scope successful exchanges", len(west_captures))
    (out / "all.json").write_text(encode(captures))
    print("Fresh successful exchanges", len(captures))


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so checks execute")
    main(Path(sys.argv[1]))
