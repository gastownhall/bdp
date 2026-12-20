"""Authored requests and observations for the owner-value Issue package."""

from copy import deepcopy

TASK = "issue/Task"
FUTURE = "2099-01-01T00:00:00Z"
PAST = "2000-01-01T00:00:00Z"
ABSENT = {"$absent": True}
PRESENT = {"$present": True}
EMPTY = {"$set": []}
KINDS = [
    "blocks",
    "conditional-blocks",
    "waits-for",
    "parent-child",
    "related",
    "discovered-from",
    "replies-to",
    "relates-to",
    "duplicates",
    "supersedes",
    "authored-by",
    "assigned-to",
    "approved-by",
    "attests",
    "tracks",
    "until",
    "caused-by",
    "validates",
    "delegated-from",
]


def unordered(*items):
    return {"$set": list(items)}


def failure(kind, **fields):
    return {"failure": {"kind": kind, **fields}}


def refuse(code=None):
    # No transport error, authorization failure or unknown operation is a domain refusal.
    return {"refuse": code}


def dep(target, kind="blocks", **fields):
    return dict(target=target, kind=kind, **fields)


class Case:
    def __init__(self, name, rule, requires=()):
        self.name = name
        self.rule = rule
        self.requires = list(requires)
        self.steps = []
        self.ids = {}

    def ref(self, name):
        return {"id": self.ids.setdefault(name, "demo-" + self.name + "-" + name)}

    def rep(self, name, **fields):
        return {"id": self.ref(name), "body": fields}

    def call(self, path, args, value=None, *, expect=None, actor="alice", **extra):
        self.steps.append(
            {
                "op": path
                if path.startswith(("core/", "stdlib/"))
                else "issue/" + path,
                "arguments": args,
                "actor": actor,
                "expect": expect if expect is not None else {"value": value},
                **extra,
            }
        )
        return self

    def get(self, name, *, save=None, same=None, revision=None, expect=None, **body):
        step = {
            "get": self.ref(name)["id"],
            "actor": "alice",
            "expect": expect or {"value": self.rep(name, **body)},
        }
        if save:
            step["save"] = save
        if same:
            step["same"] = same
        if revision:
            step["revision"] = revision
        self.steps.append(step)
        return self

    def create(self, name, kind=TASK, *, bad=False, **fields):
        body = {"title": "work " + name, "priority": 2, "status": "open", **fields}
        args = {
            "type": kind,
            "body": body,
            "requestedId": {"kind": "exact", "value": self.ref(name)["id"]},
        }
        if bad:
            self.call("core/create", args, expect=refuse())
            return self.get(name, expect={"missing": 404})
        return self.call(
            "core/create", args, self.rep(name, dependencies=EMPTY, **body)
        )

    def seed(self, names="ab"):
        for name in names:
            self.create(name)
        return self

    def update(self, name, delta, *, expect=None, fields=None, **guards):
        return self.call(
            "core/update",
            {
                "target": self.ref(name),
                "body": {"kind": "merge", "value": delta},
                **guards,
            },
            self.rep(name, **(fields if fields is not None else delta)),
            expect=expect,
        )

    def edge(self, a="a", b="b", kind=None, *, expect=None, remove=False, **fields):
        args = {"source": self.ref(a), "target": self.ref(b), **fields}
        if kind:
            args["type"] = kind
        return self.call(
            "dep/remove" if remove else "dep/add", args, self.rep(a), expect=expect
        )

    def owner(self, a, *edges, **fields):
        return self.get(a, dependencies=unordered(*edges), **fields)

    def entry(self, a, b, kind="blocks", **fields):
        return {"source": self.ref(a), "dependency": dep(self.ref(b), kind, **fields)}

    def action(self, op, name="a", *, expect=None, actor="alice", body=None, **fields):
        return self.call(
            op,
            {"issue": self.ref(name), **fields},
            self.rep(name, **(body or {})),
            expect=expect,
            actor=actor,
        )

    def export(self):
        return {
            "id": self.name,
            "rule": self.rule,
            "requires": self.requires,
            "steps": deepcopy(self.steps),
        }


def graph():
    for kind in KINDS:
        c = Case("kind-" + kind, "issue-dependency-write").seed()
        c.edge(kind=kind)
        if kind == "parent-child":
            c.owner("a", parent=c.ref("b"))
        else:
            c.owner("a", dep(c.ref("b"), kind))
        symmetric = kind == "relates-to"
        c.owner("b", *([dep(c.ref("a"), kind)] if symmetric else []))
        for a, b in (("a", "b"), ("b", "a")):
            found = a == "a" or symmetric
            args = {"source": c.ref(a), "type": kind}
            c.call(
                "dep/edges", args, unordered(c.entry(a, b, kind)) if found else EMPTY
            )
            c.call("dep/count", args, int(found))
            c.call("dep/list", args, unordered(c.rep(b)) if found else EMPTY)
        c.edge(remove=True).owner("a").owner("b")
        c.call("dep/count", {"source": c.ref("a")}, 0)
        if symmetric:
            c.call("dep/count", {"source": c.ref("b")}, 0)
        yield c

    c = Case("default-kind", "issue-dependency-write").seed()
    c.edge().owner("a", dep(c.ref("b")))
    yield c
    for label, edit in [
        ("repeat", {}),
        ("metadata", {"metadata": {"weight": 0}}),
        ("thread", {"threadId": "new"}),
    ]:
        c = Case("edge-" + label, "issue-dependency-write").seed()
        initial = {"threadId": "first", "metadata": {"weight": 1}}
        c.edge(**initial).get("a", save="owned").edge(**edit)
        c.owner("a", dep(c.ref("b"), **(initial | edit)))
        if not edit:
            c.get("a", same="owned")
        yield c
    for label, kind, expect in [
        (
            "retype",
            "related",
            failure("already-exists", existingType="blocks", requestedType="related"),
        ),
        ("unknown", "not-a-kind", refuse()),
    ]:
        c = Case(label, "issue-dependency-write").seed().edge().get("a", save="old")
        c.edge(kind=kind, expect=expect).get("a", same="old")
        yield c
    for name in ("self", "foreign", "pinned", "missing", "absent", "gate"):
        c = Case("reject-" + name, "issue-dependency-owner").seed().get("a", save="old")
        target = c.ref("b").copy()
        if name == "self":
            target = c.ref("a")
        if name == "foreign":
            target["scope"] = "https://foreign.invalid/"
        if name == "pinned":
            target["rev"] = "r1"
        if name == "missing":
            target = c.ref("ghost")
        args = {"source": c.ref("a"), "target": target}
        if name == "gate":
            args.update(type="waits-for", metadata={"gate": "invalid"})
        expected = {
            "self": failure("self-link"),
            "absent": refuse("resource-not-found"),
            "missing": refuse("resource-not-found"),
        }.get(name, refuse())
        c.call("dep/remove" if name == "absent" else "dep/add", args, expect=expected)
        yield c.get("a", same="old")
    for field, value in (("threadId", "x"), ("metadata", {"x": 1})):
        c = (
            Case("parent-" + field.lower(), "issue-parent-slot")
            .seed()
            .get("a", save="before")
        )
        yield c.edge(kind="parent-child", expect=refuse(), **{field: value}).get(
            "a", same="before"
        )
    c = Case("second-parent", "issue-parent-slot").seed("abc").edge(kind="parent-child")
    yield (
        c.get("a", save="before")
        .edge("a", "c", "parent-child", expect=failure("existing-parent"))
        .get("a", same="before")
    )
    c = Case("parent-edit", "issue-parent-slot").seed("abc")
    c.update("a", {"parent": c.ref("b")}).call(
        "dep/edges",
        {"source": c.ref("a")},
        unordered(c.entry("a", "b", "parent-child")),
    )
    c.update("a", {"parent": c.ref("c")}).owner("a", parent=c.ref("c"))
    c.call("dep/list", {"source": c.ref("a")}, unordered(c.rep("c")))
    c.call(
        "core/update",
        {
            "target": c.ref("a"),
            "body": {
                "kind": "jsonpatch",
                "operations": [{"op": "remove", "path": "/parent"}],
            },
        },
        c.rep("a", parent=ABSENT),
    )
    yield c.call("dep/count", {"source": c.ref("a")}, 0)
    for when in ("create", "update"):
        c = Case("owned-" + when, "issue-dependency-owner").seed("b")
        data = [dep(c.ref("b"))]
        if when == "create":
            c.create("a", bad=True, dependencies=data)
        else:
            c.create("a").get("a", save="before").update(
                "a", {"dependencies": data}, expect=refuse()
            ).get("a", same="before")
        yield c
    c = Case("race-opposite", "issue-scheduling-cycle").seed()
    c.steps.append(
        {
            "parallel": [
                {
                    "op": "issue/dep/add",
                    "arguments": {"source": c.ref(a), "target": c.ref(b)},
                }
                for a, b in ("ab", "ba")
            ],
            "expect": {"race": "one-edge"},
        }
    )
    yield c.get("a").get("b")
    for i, arcs in enumerate(
        [
            ("blocks", "blocks"),
            ("conditional-blocks", "blocks"),
            ("parent-child", "blocks"),
            ("blocks", "conditional-blocks", "parent-child"),
            ("conditional-blocks", "parent-child", "blocks"),
        ]
    ):
        c = Case(f"cycle-{i}", "issue-scheduling-cycle").seed("abc"[: len(arcs)])
        pairs = list(
            zip("abc"[: len(arcs)], "bc"[: len(arcs) - 1] + "a", arcs, strict=True)
        )
        for a, b, k in pairs[:-1]:
            c.edge(a, b, k)
        a, b, k = pairs[-1]
        c.get(a, save="old").edge(
            a,
            b,
            k,
            expect=failure(
                "would-cycle",
                source=c.ref(a),
                blocker=c.ref(b),
                blockerIsAncestor={"$bool": True},
            ),
        ).get(a, same="old")
        yield c.call("dep/cycles", {}, [])
    c = Case("cycle-reparent", "issue-scheduling-cycle").seed("abc")
    c.update("a", {"parent": c.ref("c")}).edge("b", "a", "conditional-blocks").get(
        "a", save="old"
    )
    yield c.update("a", {"parent": c.ref("b")}, expect=refuse()).get("a", same="old")
    for kind in ("related", "waits-for", "tracks"):
        c = (
            Case("soft-" + kind, "issue-scheduling-cycle")
            .seed()
            .edge()
            .edge("b", "a", kind)
        )
        yield c.call("dep/cycles", {}, [])
    for depth in (0, 1, 2, None, -1):
        c = Case(
            "tree-" + str(depth).lower().replace("-", "negative"),
            "issue-dependency-reads",
        ).seed("abcd")
        for a, b in ("ab", "ac", "bd", "cd"):
            c.edge(a, b)
        args = {"root": c.ref("a")}
        if depth is not None:
            args["maxDepth"] = depth
        layers = [[c.rep("a")], [c.rep("b"), c.rep("c")], [c.rep("d")]]
        c.call(
            "dep/tree",
            args,
            {"$layers": layers[: depth + 1] if depth is not None else layers},
            expect=refuse() if depth == -1 else None,
        )
        yield c
    c = (
        Case("edge-filter", "issue-dependency-reads")
        .seed("abc")
        .edge()
        .edge("a", "c", "related")
    )
    for kind, names in [
        (None, "bc"),
        ("blocks", "b"),
        ("related", "c"),
        ("tracks", ""),
    ]:
        args = {"source": c.ref("a")}
        if kind:
            args["type"] = kind
        c.call("dep/list", args, unordered(*(c.rep(b) for b in names))).call(
            "dep/count", args, len(names)
        )
    yield c.edge(remove=True).owner("a", dep(c.ref("c"), "related"))
    c = Case("empty-tree", "issue-dependency-reads").seed("a")
    yield c.call("dep/tree", {"root": c.ref("a")}, [c.rep("a")])


def model():
    for label, fields in {
        "max-title": {"title": "x" * 255},
        "max-owner": {"owner": "a" * 255},
        "max-assignee": {"assignee": "a" * 255},
        "estimate-zero": {"estimatedMinutes": 0},
        "minimum": {"priority": 0},
        "maximum": {"priority": 4},
        "notes": {"notes": "fresh"},
        "description": {"description": "example"},
        "ref": {"externalRef": "ext-7"},
        "start": {"startedAt": PAST},
        "due": {"dueAt": FUTURE},
        "deferred": {"deferUntil": FUTURE},
        "pinned": {"pinned": True},
    }.items():
        yield Case("field-" + label, "Issue").create("a", **fields).get("a", **fields)
    for kind in [
        "Bug",
        "Feature",
        "Task",
        "Chore",
        "Decision",
        "Spike",
        "Story",
        "Epic",
        "Milestone",
        "Message",
        "Molecule",
        "Gate",
        "Event",
    ]:
        c = Case("type-" + kind.lower(), "Issue")
        c.create("a", "issue/" + kind)
        yield c.get(
            "a",
            expect={
                "value": {
                    **c.rep("a", title="work a", dependencies=EMPTY),
                    "type": kind,
                }
            },
        )
    for name, fields in {
        "boundary": {
            "title": "x" * 255,
            "priority": 4,
            "estimatedMinutes": 0,
            "assignee": "a" * 255,
        },
        "priority-zero": {"priority": 0, "pinned": False},
        "external": {
            "externalRef": "ref-37",
            "sourceSystem": "tracker",
            "specId": "sample",
        },
        "fields": {
            "notes": "α",
            "design": "before",
            "description": "# Body",
            "acceptanceCriteria": "green",
            "owner": "sam",
            "estimatedMinutes": 5,
        },
        "assignee": {"assignee": "alice"},
        "timing": {"deferUntil": FUTURE, "dueAt": FUTURE},
        "progress": {"status": "in_progress"},
    }.items():
        yield Case("create-" + name, "Issue").create("a", **fields).get("a", **fields)
    for name, fields in {
        "title-empty": {"title": ""},
        "title-size": {"title": "x" * 256},
        "title-null": {"title": None},
        "negative": {"priority": -1},
        "priority-high": {"priority": 5},
        "priority-bool": {"priority": True},
        "status-empty": {"status": ""},
        "estimate": {"estimatedMinutes": -1},
        "owner-size": {"owner": "x" * 256},
        "assignee-size": {"assignee": "x" * 256},
        "bad-actor": {"assignee": {"id": "actor"}},
        "lease-readonly": {"leaseExpiresAt": FUTURE},
        "computed": {"ready": True},
        "creator": {"createdBy": "bob"},
        "computed-blockers": {"blockedByCount": 0},
    }.items():
        yield Case("invalid-" + name, "Issue").create("a", bad=True, **fields)
    c = Case("merge-fields", "Issue").create("a", description="keep", priority=0)
    yield c.update("a", {"notes": "new", "assignee": "bob"}).get(
        "a", description="keep", priority=0, notes="new", assignee="bob"
    )
    for k, v in (
        ("ready", False),
        ("updatedAt", PAST),
        ("heartbeatAt", PAST),
        ("dependents", []),
        ("priority", 5),
        ("title", ""),
    ):
        c = Case("atomic-" + k.lower(), "Issue").seed("a").get("a", save="old")
        yield c.update(
            "a", {"description": "must roll back", k: v}, expect=refuse()
        ).get("a", same="old")
    c = Case("show-missing", "Issue")
    yield c.get("unknown", expect={"missing": 404})
    for label, field, op, v in [
        ("priority", "priority", "ge", 3),
        ("status", "status", "eq", "open"),
        ("assignee", "assignee", "eq", "alice"),
        ("title", "title", "eq", "needle"),
        ("external", "externalRef", "eq", "tracker"),
    ]:
        c = (
            Case("list-" + label, "Issue")
            .create("a", **{field: v})
            .create("b", status="in_progress")
        )
        yield c.call(
            "core/list",
            {
                "where": [
                    {
                        "kind": "compare",
                        "field": ["id", "id"],
                        "op": "in",
                        "value": [c.ref(n)["id"] for n in "ab"],
                    },
                    {"kind": "compare", "field": ["body", field], "op": op, "value": v},
                ]
            },
            unordered(c.rep("a")),
        )
    c = Case("duplicate-id", "Issue").seed("a").get("a", save="old")
    c.call(
        "core/create",
        {
            "type": TASK,
            "requestedId": {"kind": "exact", "value": c.ref("a")["id"]},
            "body": {"title": "changed", "priority": 1, "status": "open"},
        },
        expect=refuse(),
    )
    yield c.get("a", same="old")
    for key in ("title", "status", "priority"):
        c = Case(
            "missing-" + key, "Issue", ["no-service-defaults"] if key != "title" else []
        )
        body = {"title": "example", "status": "open", "priority": 2}
        del body[key]
        c.call(
            "core/create",
            {
                "type": TASK,
                "requestedId": {"kind": "exact", "value": c.ref("a")["id"]},
                "body": body,
            },
            expect=refuse(),
        )
        yield c.get("a", expect={"missing": 404})
    for kind in ("blocks", "parent-child"):
        c = (
            Case("retire-" + kind, "issue-retirement", ["retirement"])
            .seed()
            .edge(kind=kind)
        )
        args = {"target": c.ref("b"), "dryRun": False, "cascade": False}
        c.get("a", save="old").get("b", save="target")
        c.call("core/delete", args, expect=refuse("referential-integrity")).get(
            "a", same="old"
        ).get("b", same="target")
        yield (
            c.edge(remove=True)
            .call("core/delete", args, {})
            .get("a")
            .get("b", expect={"missing": 410})
        )
    c = (
        Case("guarded-update", "Issue", ["versioned"])
        .seed("a")
        .get("a", save="original")
    )
    c.update("a", {"priority": 0}, ifRevision={"$rev": "original"}).get(
        "a", save="edited", priority=0
    )
    c.update(
        "a",
        {"priority": 4},
        ifRevision={"$rev": "original"},
        expect=refuse("revision-mismatch"),
    )
    yield c.get("a", same="edited")
    c = Case("guarded-edge", "issue-dependency-write", ["versioned"])
    c.seed("abc").get("a", save="original").get("b", save="target").edge().get(
        "a", save="new"
    ).get(
        "b",
        expect={
            "value": {
                "id": {**c.ref("b"), "rev": {"$rev": "target"}},
                "body": {"dependencies": EMPTY},
            }
        },
    )
    c.get("a", revision="original", dependencies=EMPTY)
    c.call(
        "dep/add",
        {"source": {**c.ref("a"), "rev": {"$rev": "original"}}, "target": c.ref("c")},
        expect=refuse(),
    )
    yield c.get("a", same="new")


def workflow():
    def work(name, rule="issue-blocked-by"):
        return Case(name, rule, ["workflow"])

    def ready(c, names, **where):
        c.call("ready", where, unordered(*(c.rep(x) for x in names)))
        if set(where) <= {"type", "excludeType"}:
            c.call("ready-count", where, len(names))
        return c

    for kind in ("blocks", "conditional-blocks", "related", "relates-to", "tracks"):
        c = work("blocked-" + kind).seed().edge(kind=kind)
        hard = kind in ("blocks", "conditional-blocks")
        owners = unordered(c.ref("a"))
        c.get(
            "a",
            blockedBy=unordered(c.ref("b")) if hard else EMPTY,
            blockedByCount=int(hard),
            isBlocked=hard,
            ready=not hard,
        )
        c.get("b", dependents=owners, blocks=owners if hard else EMPTY)
        c.call(
            "blocking-annotations",
            {"issue": c.ref("a")},
            unordered(c.entry("a", "b", kind)) if hard else EMPTY,
        )
        c.call("blocked", {}, unordered(c.rep("a")) if hard else EMPTY)
        yield ready(c, "b" if hard else "ab")
    c = work("inherited").seed("abc").edge("b", "c").edge("a", "b", "parent-child")
    c.get("a", blockedByCount=0, blockedBy=EMPTY, isBlocked=True, ready=False)
    c.get("b", children=unordered(c.ref("a")))
    c.call("blocked", {}, unordered(c.rep("a"), c.rep("b")))
    yield c.action("close").get("a", closedAt={"$time": True})
    c = work("unblock").seed().edge().get("a", save="before")
    c.action("close", "b").get("a", ready=True, blockedByCount=0, isBlocked=False)
    ready(c, "a").action("reopen", "b", reason="retry").get(
        "a", ready=False, isBlocked=True
    )
    yield ready(c, "b")
    for gate in ("default", "all-children", "any-children"):
        for closed in (0, 1, 2):
            c = work("wait-" + gate + str(closed)).seed("abcd")
            for x in "cd":
                c.edge(x, "b", "parent-child")
            for x in "cd"[:closed]:
                c.action("close", x)
            c.edge(
                kind="waits-for",
                **({} if gate == "default" else {"metadata": {"gate": gate}}),
            )
            blocked = closed < (1 if gate == "any-children" else 2)
            yield c.get("a", isBlocked=blocked, blockedByCount=int(blocked))
    for also in (True, False):
        c = (
            work("empty-gate-" + str(also).lower())
            .seed()
            .edge(kind="waits-for", metadata={"also_blocks": also})
        )
        yield c.get("a", isBlocked=also).action("close", "b").get("a", isBlocked=False)
    for name in (
        "empty",
        "type",
        "exclude",
        "assignee",
        "limit",
        "deferred",
        "parent",
        "past",
    ):
        c = work("ready-" + name, "issue-ready-view")
        if name == "empty":
            yield ready(c, "").call("claim-next", {}, expect=failure("none-ready"))
            continue
        c.create("a", assignee="alice").create("b", "issue/Bug")
        if name == "type":
            ready(c, "b", type="issue/Bug")
        if name == "exclude":
            ready(c, "a", excludeType="issue/Bug")
        if name == "assignee":
            ready(c, "a", assignee="alice")
        if name == "limit":
            ready(c, "b", type="issue/Bug", limit=1)
        if name in ("deferred", "past"):
            c.action("defer", "a", until=FUTURE if name == "deferred" else PAST)
            ready(c, "b" if name == "deferred" else "ab")
        if name == "parent":
            c.edge("a", "b", "parent-child").action("defer", "b")
            ready(c, "")
        yield c
    c = work("claim-next", "issue-ready-view").seed().edge()
    yield (
        ready(c, "b")
        .call("claim-next", {}, c.rep("b", assignee="urn:demo:alice"))
        .get("b", assignee="urn:demo:alice")
    )
    for name, setup, err in [
        (
            "direct",
            "blocks",
            None,
        ),
        ("children", "parent-child", failure("not-closable", openChildren=1)),
        ("owner", None, failure("not-assignee")),
    ]:
        c = work("close-" + name).seed()
        if setup == "blocks":
            err = failure("direct-blockers", blockers=unordered(c.ref("b")))
            c.edge()
        elif setup:
            c.edge("b", "a", setup)
        else:
            c.action("claim", actor="bob")
        c.get("a", save="old").action("close", expect=err).get("a", same="old")
        yield c.action("close", force=True, closeReason="override").get(
            "a", closedAt={"$time": True}, closeReason="override"
        )
    c = work("close-reopen").seed("a")
    c.action("reopen", expect=failure("not-closed")).action("close", closeReason="done")
    c.get("a", save="closed", closedAt={"$time": True}, closeReason="done")
    c.action("close", expect=failure("already-closed")).get("a", same="closed")
    yield c.action("reopen").get("a", closedAt={"$clear": True})
    c = work("epic-rollup").create("a", "issue/Epic")
    c.create("b", parent=c.ref("a"))
    yield (
        c.get("a", totalChildren=1, closedChildren=0, closeable=False)
        .action("close", "b")
        .get("a", closedChildren=1, closeable=True)
    )


def actions():
    def work(name, op, requires=()):
        return Case(name, op, ["workflow", *requires])

    for op in ("unclaim", "heartbeat"):
        for claimed in (True, False):
            c = work(op + ("-other" if claimed else "-free"), op).seed("a")
            if claimed:
                c.action("claim", actor="bob")
            c.get("a", save="old")
            yield c.action(
                op, expect=failure("not-owner" if claimed else "not-claimed")
            ).get("a", same="old")
    c = work("actor", "claim").seed("a")
    c.action("claim", body={"assignee": "urn:demo:alice"}).get(
        "a", save="claimed", assignee="urn:demo:alice", startedAt={"$time": True}
    )
    c.action("claim", actor="bob", expect=failure("already-claimed")).get(
        "a", same="claimed"
    )
    c.action("unclaim", ifAssignee="urn:demo:alice").get(
        "a", assignee={"$clear": True}, leaseExpiresAt=ABSENT
    )
    yield c.action("claim", actor="bob").get("a", assignee="urn:demo:bob")
    c = work("claim-closed", "claim").seed("a").action("close").get("a", save="closed")
    yield c.action("claim", expect=failure("closed")).get("a", same="closed")
    c = work("lease-renew", "heartbeat", ["clock"]).seed("a").action("claim")
    c.get("a", save="initial", leaseExpiresAt={"$time": True})
    c.call("heartbeat", {"issue": c.ref("a")}, c.rep("a"), clock="advance-within-lease")
    yield c.get(
        "a",
        assignee="urn:demo:alice",
        heartbeatAt={"$time": True},
        leaseExpiresAt={"$later": "initial"},
    )
    for op in ("heartbeat", "reclaim"):
        c = work(op + "-expired", op, ["clock"]).seed("a").action("claim")
        if op == "heartbeat":
            c.call(
                op,
                {"issue": c.ref("a")},
                expect=failure("lease-expired"),
                clock="expire-lease",
            )
        else:
            c.call(op, {}, unordered(c.rep("a")), clock="expire-lease").get(
                "a", leaseExpiresAt=ABSENT
            )
        yield c
    c = work("reclaim-empty", "reclaim").seed("a").get("a", save="old")
    yield c.call("reclaim", {}, []).get("a", same="old")
    for label, original, wrong in [
        ("null", None, ""),
        ("false", False, 0),
        ("zero", 0, False),
        ("empty", "", None),
        ("array", [1, 2], [2, 1]),
        ("object", {"x": "v"}, {"x": "z"}),
    ]:
        op = "metadata/compare-and-set"
        c = work("cas-" + label, op).seed("a")
        args = {"issue": c.ref("a"), "key": "lane"}
        c.call(op, {**args, "value": original}, c.rep("a")).get(
            "a", save="old", expect={"value": {"metadata": {"lane": original}}}
        )
        for wrong_args in ({}, {"expected": wrong}):
            c.call(
                op,
                {**args, **wrong_args, "value": "lost"},
                expect=failure("expectation-mismatch"),
            ).get("a", same="old")
        c.call(op, {**args, "expected": original, "value": "won"}, c.rep("a"))
        yield c.get("a", expect={"value": {"metadata": {"lane": "won"}}})
    for op in ("context", "stats"):
        c = work(op, op).seed().get("a", save="before")
        yield c.call(
            op,
            {"assignee": "alice"} if op == "context" else {},
            {"id": {"id": PRESENT}, "body": PRESENT},
        ).get("a", same="before")
    c = work("comment", "comment", ["annotation"]).seed("a")
    yield c.call(
        "comment",
        {"issue": c.ref("a"), "body": "First comment"},
        {"id": {"id": PRESENT}, "body": PRESENT},
    ).get("a", comments=[{"id": PRESENT}])
    c = work("sweep-preview", "sweepIssues").seed("a").get("a", save="before")
    yield c.call(
        "sweepIssues",
        {"dryRun": True},
        {"imported": {"$count": True}, "skipped": {"$count": True}, "conflicts": []},
    ).get("a", same="before")
    for label, kind, error in [
        ("ordinary", TASK, "not-a-molecule"),
        ("empty", "issue/Molecule", "no-next-step"),
    ]:
        c = (
            work("advance-" + label, "advance")
            .create("a", kind)
            .get("a", save="before")
        )
        yield c.action("advance", expect=failure(error)).get("a", same="before")


def product():
    for field, old, new in [("assignee", "alice", "bob"), ("priority", 2, 0)]:
        c = Case("guard-" + field, "Issue").create("a", **{field: old})
        guard = [
            {"kind": "compare", "field": ["body", field], "op": "eq", "value": old}
        ]
        c.update("a", {field: new}, precondition=guard).get(
            "a", save="changed", **{field: new}
        )
        c.update(
            "a",
            {"description": "lost"},
            precondition=guard,
            expect=refuse("precondition-failed"),
        )
        yield c.get("a", same="changed")
    c = Case("guard-status", "Issue").seed("a")

    def status(v):
        return [
            {"kind": "compare", "field": ["body", "status"], "op": "eq", "value": v}
        ]

    c.update("a", {"description": "keep"}, precondition=status("open")).get(
        "a", description="keep", save="before"
    )
    yield c.update(
        "a",
        {"description": "lost"},
        precondition=status("in_progress"),
        expect=refuse("precondition-failed"),
    ).get("a", same="before")
    yield (
        Case("edit-status", "Issue")
        .seed("a")
        .update("a", {"status": "in_progress"})
        .get("a", status="in_progress")
    )
    for label, where, extra in [
        (
            "range",
            [
                {"kind": "compare", "field": ["body", "priority"], "op": op, "value": v}
                for op, v in [("ge", 1), ("lt", 3)]
            ],
            {},
        ),
        (
            "substring",
            [
                {
                    "kind": "matches",
                    "field": ["body", "title"],
                    "pattern": "eed",
                    "using": "substring",
                }
            ],
            {},
        ),
        (
            "combined",
            [
                {"kind": "compare", "field": ["body", k], "op": "eq", "value": v}
                for k, v in [("assignee", "alice"), ("status", "open")]
            ],
            {},
        ),
        (
            "limit",
            [],
            {"limit": 1, "sort": [{"field": ["body", "priority"], "direction": "asc"}]},
        ),
        (
            "id",
            [
                {
                    "kind": "compare",
                    "field": ["body", "priority"],
                    "op": "eq",
                    "value": 1,
                }
            ],
            {},
        ),
    ]:
        c = (
            Case("list-" + label, "Issue")
            .create("a", title="needle", priority=1, assignee="alice")
            .create("b", priority=3, assignee="alice", status="in_progress")
            .create("c", priority=4, assignee="bob")
        )
        ids = [c.ref(n)["id"] for n in "abc"]
        if label == "id":
            where = [
                {"kind": "compare", "field": ["id", "id"], "op": "eq", "value": ids[0]}
            ]
        yield c.call(
            "core/list",
            {
                "where": [
                    {
                        "kind": "compare",
                        "field": ["id", "id"],
                        "op": "in",
                        "value": ids,
                    },
                    *where,
                ],
                **extra,
            },
            [c.rep("a")],
        )
    c = Case("metadata-edit", "Issue").seed("a")
    c.call(
        "core/update",
        {
            "target": c.ref("a"),
            "metadata": {"kind": "merge", "value": {"flag": False, "level": 0}},
        },
        c.rep("a"),
    )
    c.get(
        "a",
        expect={"value": {"id": c.ref("a"), "metadata": {"flag": False, "level": 0}}},
    )
    c.call(
        "core/update",
        {
            "target": c.ref("a"),
            "metadata": {
                "kind": "jsonpatch",
                "operations": [{"op": "remove", "path": "/flag"}],
            },
        },
        c.rep("a"),
    )
    yield c.get(
        "a",
        expect={"value": {"id": c.ref("a"), "metadata": {"flag": ABSENT, "level": 0}}},
    )
    c = Case("clear-assignee", "Issue").create("a", assignee="alice")
    c.call(
        "core/update",
        {
            "target": c.ref("a"),
            "body": {
                "kind": "jsonpatch",
                "operations": [{"op": "remove", "path": "/assignee"}],
            },
        },
        c.rep("a", assignee={"$clear": True}),
    )
    yield c.get("a", assignee={"$clear": True}, title="work a")
    c = (
        Case("ready-combined", "issue-ready-view", ["workflow"])
        .create("a", "issue/Bug", assignee="alice")
        .create("b", assignee="bob")
        .create("c", assignee="alice")
    )
    yield c.call(
        "ready",
        {"assignee": "alice", "excludeType": "issue/Bug", "limit": 1},
        [c.rep("c")],
    )
    c = Case("cas-siblings", "metadata/compare-and-set", ["workflow"]).seed("a")
    for key, value in [("first", 0), ("second", False)]:
        c.call(
            "metadata/compare-and-set",
            {"issue": c.ref("a"), "key": key, "value": value},
            c.rep("a"),
        )
    yield c.get(
        "a",
        expect={"value": {"id": c.ref("a"), "metadata": {"first": 0, "second": False}}},
    )


def filters():
    for label in (
        "all",
        "multi-id",
        "missing-assignee",
        "updated-after",
        "parent",
        "metadata",
        "type",
    ):
        c = Case("filter-" + label, "Issue")
        c.create("a", "issue/Epic", assignee="alice")
        c.create("b", parent=c.ref("a")).create("c", assignee="bob")
        where = [
            {
                "kind": "compare",
                "field": ["id", "id"],
                "op": "in",
                "value": [c.ref(n)["id"] for n in "abc"],
            }
        ]
        args = {}
        hits = "abc"
        if label == "all":
            args["limit"] = 0
        elif label == "multi-id":
            where[0]["value"] = [c.ref(n)["id"] for n in "ac"]
            hits = "ac"
        elif label == "missing-assignee":
            where.append({"kind": "missing", "field": ["body", "assignee"]})
            hits = "b"
        elif label == "updated-after":
            where.append(
                {
                    "kind": "compare",
                    "field": ["body", "updatedAt"],
                    "op": "gt",
                    "value": PAST,
                }
            )
        elif label == "parent":
            where.append(
                {
                    "kind": "compare",
                    "field": ["body", "parent", "id"],
                    "op": "eq",
                    "value": c.ref("a")["id"],
                }
            )
            hits = "b"
        elif label == "metadata":
            c.call(
                "core/update",
                {
                    "target": c.ref("b"),
                    "metadata": {"kind": "merge", "value": {"routing.pool": "alpha"}},
                },
                c.rep("b"),
            )
            where.append(
                {
                    "kind": "compare",
                    "field": ["metadata", "routing.pool"],
                    "op": "eq",
                    "value": "alpha",
                }
            )
            hits = "b"
        else:
            where.append(
                {"kind": "compare", "field": ["type"], "op": "eq", "value": "Epic"}
            )
            hits = "a"
        yield c.call(
            "core/list", {"where": where, **args}, unordered(*(c.rep(n) for n in hits))
        )
    c = (
        Case("blocked-type-limit", "issue-blocked-by", ["workflow"])
        .create("a", "issue/Bug")
        .seed("bc")
    )
    c.edge("a", "c").edge("b", "c")
    yield c.call("blocked", {"type": "issue/Task", "limit": 1}, [c.rep("b")])
    c = Case("ready-default", "issue-ready-view", ["workflow"]).seed()
    c.call("ready", {}, unordered(c.rep("a"), c.rep("b")))
    yield c.call("ready-count", {}, 2)
    c = Case("combined-assignment", "Issue").create("a", assignee="alice")
    c.get("a", save="before")
    for owner, status in (("bob", "open"), ("alice", "in_progress"), ("alice", "open")):
        ok = owner == "alice" and status == "open"
        guard = [
            {"kind": "compare", "field": ["body", k], "op": "eq", "value": v}
            for k, v in (("assignee", owner), ("status", status))
        ]
        c.update(
            "a",
            {"assignee": "bob"},
            precondition=guard,
            expect=None if ok else refuse("precondition-failed"),
        )
        if ok:
            c.get("a", assignee="bob")
        else:
            c.get("a", same="before")
    yield c
    c = (
        Case("guarded-delete", "issue-retirement", ["versioned", "retirement"])
        .seed("a")
        .get("a", save="original")
    )
    c.update("a", {"priority": 0}).get("a", save="edited", priority=0)
    args = {"target": c.ref("a"), "cascade": False, "dryRun": False}
    c.call(
        "core/delete",
        {**args, "ifRevision": {"$rev": "original"}},
        expect=refuse("revision-mismatch"),
    ).get("a", same="edited")
    yield c.call("core/delete", {**args, "ifRevision": {"$rev": "edited"}}, {}).get(
        "a", expect={"missing": 410}
    )
    c = (
        Case("guarded-entry", "issue-dependency-reads", ["versioned"])
        .seed()
        .edge()
        .get("a", save="owner")
    )
    entry = {**c.entry("a", "b"), "source": {**c.ref("a"), "rev": {"$rev": "owner"}}}
    c.call("dep/edges", {"source": c.ref("a")}, [entry])
    yield c.edge().get("a", same="owner")


def specialized():
    for label, kind, fields in [
        ("sender", "Message", {"sender": "worker"}),
        (
            "timer",
            "Gate",
            {"awaitType": "timer", "awaitId": "alarm", "waiters": ["alice"]},
        ),
        ("event", "Event", {"eventKind": "sample", "actor": "worker", "payload": "{}"}),
        (
            "molecule",
            "Molecule",
            {"molType": "patrol", "workType": "mutex", "isTemplate": False},
        ),
    ]:
        c = (
            Case("special-" + label, "Issue")
            .create("a", "issue/" + kind, **fields)
            .get("a", **fields)
        )
        if kind == "Gate":
            c.update("a", {"awaitId": "replacement", "waiters": ["alice", "bob"]}).get(
                "a", awaitId="replacement", waiters=["alice", "bob"]
            )
        yield c
    c = Case("preserve-sibling", "issue-dependency-write").seed("abc")
    c.edge().edge("a", "c", "tracks").edge(remove=True)
    yield c.owner("a", dep(c.ref("c"), "tracks")).call(
        "dep/count", {"source": c.ref("a")}, 1
    )
    c = (
        Case("remove-symmetric", "issue-dependency-write")
        .seed()
        .edge(kind="relates-to")
    )
    yield c.edge("b", "a", remove=True).owner("a").owner("b")
    c = (
        Case("mixed-types", "issue-dependency-write")
        .create("a", "issue/Bug")
        .create("b", "issue/Feature")
    )
    yield (
        c.edge()
        .owner("a", dep(c.ref("b")))
        .call("dep/list", {"source": c.ref("a")}, [c.rep("b")])
    )
    c = Case("remove-unblocks", "issue-blocked-by", ["workflow"]).seed("abc")
    c.edge().edge("c", "a", "parent-child").get("c", isBlocked=True)
    yield (
        c.edge(remove=True)
        .get("a", isBlocked=False, ready=True)
        .get("c", isBlocked=False, ready=True)
    )


def corpus():
    from harvest import expansion, unsupported_revision

    for group in (
        graph,
        model,
        workflow,
        actions,
        product,
        filters,
        specialized,
        expansion,
        unsupported_revision,
    ):
        for c in group():
            yield c.export()
