"""Isolated Issue queue controls. No ordering assumption for tied results."""

from cases import EMPTY, Case, refuse, unordered
from grade import need
from identities import ROOT, reviewed_index, source_gaps
from whole_reads import INDEX


def ready(c, names, **filters):
    c.call("ready", filters, unordered(*(c.rep(n, ready=True) for n in names)))
    if set(filters) <= {"type", "excludeType"}:
        c.call("ready-count", filters, len(names))


def blocked(c, names, **filters):
    c.call("blocked", filters, unordered(*(c.rep(n, isBlocked=True) for n in names)))


def types(c):
    # Different assignments distinguish type, assignee and their conjunction.
    c.create("a", assignee="amy").create("b", "issue/Bug", assignee="amy").create(
        "c", assignee="bob"
    )
    for name in "abc":
        c.get(name, ready=True, save=name)


def unchanged(c, names):
    for n in names:
        c.get(n, same=n)
    return c.export()


def queue_cases():
    # Fixed installation profile. Never take the vocabulary from the server.
    index, _ = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(source_gaps(index["sources"]).values()), "review changed sources")
    vocabulary = set(index["members"]["issue"]["BeadType"])
    need(
        {"Issue", "Bug", "Task"} <= vocabulary and "BugX" not in vocabulary,
        "review queue controls",
    )
    for label, name in [("short", "Bug"), ("mounted", "sys/packages/issue/Bug")]:
        c = Case("view-" + label, "type-lookup")
        types(c)
        ready(c, "abc")
        ready(c, "b", type=name)
        ready(c, "ac", excludeType=name)
        ready(c, "", type=name, excludeType=name)
        ready(c, "a", assignee="amy", excludeType=name, limit=1)
        ready(c, "b", type=name, limit=1)
        ready(c, "", assignee="bob", type=name)
        yield unchanged(c, "abc")

    c = Case("view-ancestry", "type-lookup")
    types(c)
    ready(c, "abc", type="Issue")
    ready(c, "", excludeType="Issue")
    ready(c, "ac", type="Issue", excludeType="Bug")
    yield unchanged(c, "abc")

    for state in ("empty", "populated"):
        c = Case("view-missing-" + state, "type-lookup")
        if state == "populated":
            types(c)
        for field in ("type", "excludeType"):
            for op in ("ready", "ready-count"):
                c.call(op, {field: "BugX"}, expect=refuse())
        c.call("blocked", {"type": "BugX"}, expect=refuse())
        ready(c, "b" if state == "populated" else "", type="Bug")
        ready(c, "ac" if state == "populated" else "", excludeType="Bug")
        blocked(c, "", type="Bug")
        yield unchanged(c, "abc" if state == "populated" else "")

    c = Case("view-inherited", "issue-blocked-by")
    c.create("aa", "issue/Bug").seed("ab")
    c.edge("aa", "b", "conditional-blocks").edge("a", "aa", "parent-child")
    c.get("a", save="a", blockedBy=EMPTY, blockedByCount=0, ready=False, isBlocked=True)
    c.get(
        "aa",
        save="aa",
        blockedBy=unordered(c.ref("b")),
        blockedByCount=1,
        ready=False,
        isBlocked=True,
    )
    c.get("b", save="b", blocks=unordered(c.ref("aa")), ready=True)
    ready(c, "b")
    blocked(c, ["a", "aa"])
    blocked(c, ["aa"], type="Bug", limit=1)
    blocked(c, "a", type="Task", limit=1)
    blocked(c, ["a", "aa"], type="Issue")
    direct = c.entry("aa", "b", "conditional-blocks")
    for n in ("a", "aa", "b"):
        c.call(
            "blocking-annotations", {"issue": c.ref(n)}, [direct] if n == "aa" else []
        )
    c.call("blocking-annotations", {}, [direct])
    yield unchanged(c, ["a", "aa", "b"])

    c = Case("view-unlink", "issue-blocked-by")
    c.seed("abc").edge("a", "b", "conditional-blocks").edge("c", "a", "parent-child")
    ready(c, "b")
    blocked(c, "ac")
    c.edge("a", "b", remove=True)
    ready(c, "abc")
    blocked(c, "")
    c.call("blocking-annotations", {}, [])
    for n in "abc":
        c.get(n, ready=True, isBlocked=False, blockedBy=EMPTY)
    yield c.export()
