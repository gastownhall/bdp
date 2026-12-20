"""Portable translations of dependency editor, lifecycle and guarded patch contracts."""

from cases import ABSENT, FUTURE, KINDS, Case, dep, failure, refuse, unordered

CLEAR = {"$clear": True}
RELEASED = {"heartbeatAt": CLEAR, "leaseExpiresAt": CLEAR, "leaseGrantedNode": CLEAR}


def relationships():
    # RunDependencyEditorRetypeRefusalLeavesTheOriginalEdge with a second
    # occupied slot. Exact family lookup must not erase the other occurrence.
    for kind in KINDS:
        other = "blocks" if kind == "related" else "related"
        c = Case("pair-" + kind, "issue-dependency-family").seed("abc")
        c.edge(kind=kind).edge("a", "c", other)
        for name in "abc":
            c.get(name, save=name)
        c.edge(
            kind=other,
            expect=failure("already-exists", existingType=kind, requestedType=other),
        )
        for name in "abc":
            c.get(name, same=name)
        args = {"source": c.ref("a"), "type": kind}
        entry = c.entry("a", "b", kind, source=ABSENT)
        c.call("dep/edges", args, [entry]).call("dep/list", args, [c.rep("b")]).call(
            "dep/count", args, 1
        )
        c.edge(remove=True).owner("a", dep(c.ref("c"), other), parent=CLEAR).owner("b")
        yield c.call("dep/edges", {"source": c.ref("a")}, [c.entry("a", "c", other)])

    c = Case("mixed-lookup", "issue-dependency-lookup").seed("abc")
    c.edge().edge("b", "c", "parent-child")
    for name in "abc":
        c.get(name, save=name)
    c.edge("c", "a", "conditional-blocks", expect=failure("would-cycle"))
    for name in "abc":
        c.get(name, same=name)
    c.edge("c", "a", "related").edge("b", "c", remove=True).owner("b", parent=CLEAR)
    yield c.edge(remove=True).owner("a").owner("c", dep(c.ref("a"), "related"))

    for tag in ("dependency", "scheduling-dependency"):
        c = Case("abstract-" + tag, "issue-dependency-family").seed()
        c.get("a", save="a").get("b", save="b")
        yield c.edge(kind=tag, expect=refuse()).get("a", same="a").get("b", same="b")

    for mode in ("all", "parent", "reverse"):
        c = Case("graph-" + mode, "issue-parent-slot", ["graph"]).seed("abc")
        c.edge("a", "b", "parent-child").edge("a", "c", "blocks")
        for name in "abc":
            c.get(name, save=name)
        rev = mode == "reverse"
        start = "b" if rev else "a"
        args = {
            "roots": [c.ref(start)],
            "direction": "in" if rev else "out",
            "depth": 1,
        }
        if mode != "all":
            args["edgeTypes"] = ["parent"]
        nodes = [
            {"resource": c.ref(start), "depth": 0},
            {"resource": c.ref("a" if rev else "b"), "depth": 1},
        ]
        edges = [{"source": c.ref("a"), "target": c.ref("b"), "pointer": "/parent"}]
        if mode == "all":
            nodes.append({"resource": c.ref("c"), "depth": 1})
            edges.append(
                {
                    "source": c.ref("a"),
                    "target": c.ref("c"),
                    "pointer": "/dependencies/0/target",
                }
            )
        c.call(
            "stdlib/graph",
            args,
            {"nodes": unordered(*nodes), "edges": unordered(*edges)},
        )
        for name in "abc":
            c.get(name, same=name)
        yield c


def transitions():
    for reason in ("direct", "child", "claimed"):
        c = Case("core-close-" + reason, "issue-close-transition", ["workflow"]).seed()
        if reason == "claimed":
            c.action("claim", actor="bob")
        elif reason == "child":
            c.edge("b", "a", "parent-child")
        else:
            c.edge()
        c.get("a", save="a").get("b", save="b")
        c.update("a", {"status": "closed", "title": "must roll back"}, expect=refuse())
        yield c.get("a", same="a").get("b", same="b")
    for field, value in [("assignee", "alice"), ("deferUntil", FUTURE)]:
        c = Case(
            "claim-fence-" + field.lower(), "issue-claim-transitions", ["workflow"]
        ).seed("a")
        c.action("claim", actor="bob").get("a", save="a")
        yield c.update("a", {field: value, "priority": 0}, expect=refuse()).get(
            "a", same="a"
        )
    for op in ("close", "unclaim", "defer"):
        c = Case("lease-end-" + op, "issue-claim-transitions", ["workflow"]).seed("a")
        c.action("claim").action("heartbeat").get("a", heartbeatAt={"$time": True})
        c.action(op).get(
            "a",
            save="ended",
            **RELEASED,
            **({} if op == "close" else {"assignee": CLEAR}),
        )
        c.action("heartbeat", expect=failure("not-claimed")).get("a", same="ended")
        if op == "close":
            c.action("reopen").get(
                "a", assignee=CLEAR, closedAt=CLEAR, **RELEASED
            ).action("claim", actor="bob")
        yield c

    for kind in ("blocks", "parent-child", "related", "relates-to"):
        for cascade in (True, False):
            c = (
                Case(
                    "unlink-" + kind + ("-cascade" if cascade else ""),
                    "issue-retirement",
                    ["retirement"],
                )
                .seed()
                .edge(kind=kind)
            )
            args = {"target": c.ref("b"), "cascade": cascade}
            for preview in (True, False):
                c.get("a", save="a").get("b", save="b")
                c.call(
                    "core/delete",
                    dict(args, dryRun=preview),
                    expect=refuse("referential-integrity"),
                )
                c.get("a", same="a").get("b", same="b")
                c.edge(remove=True).get("b", save="free")
                if preview:
                    c.call(
                        "core/delete",
                        dict(args, dryRun=True),
                        {
                            "affected": [dict(c.ref("b"), rev=CLEAR)],
                            "dryRun": True,
                            "cascadeRequired": False,
                        },
                    )
                    c.get("b", same="free").edge(kind=kind)
            yield (
                c.call(
                    "core/delete",
                    dict(args, dryRun=False),
                    {
                        "affected": [c.ref("b")],
                        "dryRun": False,
                        "cascadeRequired": False,
                    },
                )
                .get("a")
                .get("b", expect={"missing": 410})
            )


def core():
    def seed(label, rule="write-edit", *features):
        c = Case("core-" + label, rule, ["generic", *features])
        body = {"group": {"old": 1}, "items": [1, 2], "keep": False, "a/b": {"~": 0}}
        return c.call(
            "core/create",
            {
                "type": "note",
                "body": body,
                "requestedId": {"kind": "exact", "value": c.ref("a")["id"]},
            },
            c.rep("a", **body),
        ).get("a", save="original", **body)

    c = seed("shallow")
    delta = {"group": {"new": 2}, "items": [], "empty": None}
    yield c.update("a", delta).get(
        "a", group={"new": 2, "old": ABSENT}, items=[], keep=False, empty=None
    )
    c = seed("replace")
    yield c.call(
        "core/update",
        {"target": c.ref("a"), "body": {"kind": "replace", "value": {"only": 0}}},
        c.rep("a", only=0),
    ).get("a", only=0, keep=ABSENT, items=ABSENT, group=ABSENT)
    for operation in ("remove", "test", "replace", "copy", "move", "add", "ok"):
        c = seed("patch-" + operation)
        edits = [
            {"op": "test", "path": "/a~1b/~0", "value": 0},
            {"op": "add", "path": "/items/-", "value": 3},
            {"op": "copy", "from": "/items/0", "path": "/first"},
            {"op": "move", "from": "/items/1", "path": "/second"},
        ]
        if operation != "ok":
            edits.append(
                {
                    "remove": {"op": "remove", "path": "/missing"},
                    "test": {"op": "test", "path": "/keep", "value": 0},
                    "replace": {"op": "replace", "path": "/missing", "value": 0},
                    "copy": {"op": "copy", "from": "/missing", "path": "/keep"},
                    "move": {"op": "move", "from": "/missing", "path": "/keep"},
                    "add": {"op": "add", "path": "/items/99", "value": 1},
                }[operation]
            )
        args = {
            "target": c.ref("a"),
            "body": {"kind": "jsonpatch", "operations": edits},
        }
        if operation == "ok":
            yield c.call("core/update", args, c.rep("a")).get(
                "a", items=[1, 3], first=1, second=2
            )
        else:
            yield c.call("core/update", args, expect=refuse()).get("a", same="original")
    for mode in ("update", "preview", "delete"):
        c = seed("stale-" + mode, "write-atomic", "versioned")
        c.update("a", {"one": 1}, ifRevision={"$rev": "original"}).get(
            "a", save="edited", one=1
        )
        args = {"target": c.ref("a"), "ifRevision": {"$rev": "original"}}
        if mode == "update":
            c.update(
                "a",
                {"two": 2},
                ifRevision=args["ifRevision"],
                expect=refuse("revision-mismatch"),
            )
        else:
            c.call(
                "core/delete",
                dict(args, dryRun=mode == "preview"),
                expect=refuse("revision-mismatch"),
            )
        yield c.get("a", same="edited")

    c = seed("metadata-rollback", "write-atomic")
    c.call(
        "core/update",
        {"target": c.ref("a"), "metadata": {"kind": "merge", "value": {"x": 1}}},
        c.rep("a"),
    )
    c.get("a", save="prior", keep=False)
    c.call(
        "core/update",
        {
            "target": c.ref("a"),
            "body": {"kind": "merge", "value": {"keep": True}},
            "metadata": {
                "kind": "jsonpatch",
                "operations": [
                    {"op": "remove", "path": "/x"},
                    {"op": "remove", "path": "/unknown"},
                ],
            },
        },
        expect=refuse(),
    )
    yield c.get("a", same="prior")

    c = seed("retry", "call-create-retry", "keyed")
    first = {"target": c.ref("a"), "body": {"kind": "merge", "value": {"stamp": 1}}}
    c.call("core/update", first, c.rep("a", stamp=1), key="write", remember="first")
    c.update("a", {"stamp": 2}).get("a", save="intervening", stamp=2)
    c.call("core/update", first, c.rep("a", stamp=1), key="write", replay="first").get(
        "a", same="intervening"
    )
    c.call(
        "core/update",
        dict(first, body={"kind": "merge", "value": {"stamp": 3}}),
        key="write",
        expect={"bare": "invalid-parameter"},
    )
    yield c.get("a", same="intervening")

    for conflict in ("plain", "guard", "live", "fresh"):
        c = seed("absent-" + conflict, "write-upsert", "upsert")
        name = "b" if conflict == "fresh" else "a"
        args = {
            "target": c.ref(name),
            "type": "note",
            "body": {"kind": "replace", "value": {"n": 0}},
            "upsert": conflict != "plain",
            "ifAbsent": True,
        }
        if conflict == "guard":
            args["precondition"] = []
        if conflict == "fresh":
            c.call("core/update", args, c.rep("b", n=0)).get("b", save="fresh", n=0)
            yield c.call("core/update", args, expect=refuse("precondition-failed")).get(
                "b", same="fresh"
            )
        else:
            yield c.call(
                "core/update",
                args,
                expect=refuse("precondition-failed")
                if conflict == "live"
                else {"bare": "invalid-parameter"},
            ).get("a", same="original")

    c = Case("core-sort", "core-list-selection", ["generic"])
    for name, rank, order in (("a", 1, 0), ("b", 2, 1), ("c", 2, 0), ("d", 3, 0)):
        body = {
            "rank": rank,
            "order": order,
            "group": "excluded" if name == "d" else c.name,
        }
        c.call(
            "core/create",
            {
                "type": "note",
                "requestedId": {"kind": "exact", "value": c.ref(name)["id"]},
                "body": body,
            },
            c.rep(name, **body),
        )
    where = [
        {"kind": "compare", "field": ["body", "group"], "op": "eq", "value": c.name}
    ]
    args = {
        "where": where,
        "sort": [
            {"field": ["body", "rank"], "direction": "desc"},
            {"field": ["body", "order"]},
        ],
    }
    for limit, names in [(0, "cba"), (2, "cb")]:
        c.call("core/list", dict(args, limit=limit), [c.rep(x) for x in names])
    c.get("d", save="outside").update(
        "d", {"order": 2}, precondition=where, expect=refuse("precondition-failed")
    )
    yield c.get("d", same="outside")


def clean_ready():
    c = Case("ready-assigned-only", "issue-ready-view", ["workflow", "empty"])
    c.create("a", assignee="someone").get("a", save="assigned", ready=True)
    c.call("ready", {}, [c.rep("a")]).call("ready-count", {}, 1)
    c.call("claim-next", {}, expect=failure("none-ready")).get("a", same="assigned")
    c.create("b").call("ready-count", {}, 2)
    yield (
        c.call("claim-next", {}, c.rep("b"))
        .get("b", assignee={"$present": True})
        .get("a", same="assigned")
    )


def expansion():
    for group in (
        clean_ready,
        relationships,
        transitions,
        core,
        traversal,
        competing_writes,
        scalar_edits,
        close_guards,
        title_boundaries,
        repeat_edges,
    ):
        yield from group()


def traversal():
    # The new predecessor forces a walk across both paths to the shared
    # leaf. Only the return edge is a cycle. Use single-edge operations.
    for kind in ("blocks", "parent-child", "conditional-blocks"):
        c = Case("diamond-" + kind, "issue-scheduling-cycle").seed("abcde")
        c.edge("a", "b").edge("a", "c").edge("b", "d", kind).edge("c", "d", kind)
        c.edge("e", "a")
        for name in "abcde":
            c.get(name, save=name)
        c.edge(
            "d",
            "a",
            "blocks",
            expect=failure(
                "would-cycle",
                source=c.ref("d"),
                blocker=c.ref("a"),
                blockerIsAncestor={"$bool": True},
            ),
        )
        c.call("dep/count", {"source": c.ref("a")}, 2)
        c.call(
            "dep/tree",
            {"root": c.ref("e")},
            {
                "$layers": [
                    [c.rep("e")],
                    [c.rep("a")],
                    [c.rep("b"), c.rep("c")],
                    [c.rep("d")],
                ]
            },
        )
        c.call("dep/cycles", {}, [])
        for name in "abcde":
            c.get(name, same=name)
        yield c

    for kind in ("related", "tracks", "waits-for", "relates-to"):
        c = Case("tree-loop-" + kind, "issue-dependency-reads").seed("abcd")
        c.edge().edge("b", "c").edge("c", "a", kind).edge("c", "d")
        if kind != "relates-to":
            c.edge("a", "c", "related")
        for name in "abcd":
            c.get(name, save=name)
        for depth in (1, 2, None):
            args = {"root": c.ref("a")}
            if depth is not None:
                args["maxDepth"] = depth
            layers = [[c.rep("a")], [c.rep("b"), c.rep("c")], [c.rep("d")]]
            c.call(
                "dep/tree", args, {"$layers": layers[: depth + 1] if depth else layers}
            )
        c.call("dep/cycles", {}, []).call("dep/cycles", {}, [])
        for name in "abcd":
            c.get(name, same=name)
        yield c

    c = Case("counter-direction", "issue-dependency-reads").seed("abcd")
    c.edge("a", "b", "tracks").edge("a", "c", "parent-child").edge("d", "a")
    for name in "abcd":
        c.get(name, save=name)
    for name, neighbors in (("a", "bc"), ("b", ""), ("c", ""), ("d", "a")):
        args = {"source": c.ref(name)}
        c.call("dep/count", args, len(neighbors)).call(
            "dep/list", args, unordered(*(c.rep(x) for x in neighbors))
        )
    for name in "abcd":
        c.get(name, same=name)
    yield c

    for kind in ("blocks", "conditional-blocks"):
        c = Case("annotate-" + kind, "issue-blocked-by", ["workflow"]).seed("abcd")
        c.edge("a", "b", kind).edge("a", "c", "related").edge("d", "a", "parent-child")
        for closed in (False, True):
            if closed:
                c.action("close", "b")
            c.get(
                "a", save="owner", isBlocked=not closed, blockedByCount=int(not closed)
            )
            c.get("d", save="child", isBlocked=not closed, blockedByCount=0)
            c.call(
                "blocking-annotations",
                {"issue": c.ref("a")},
                [] if closed else [c.entry("a", "b", kind)],
            )
            c.call("blocking-annotations", {"issue": c.ref("d")}, [])
            c.get("a", same="owner").get("d", same="child")
        yield c


def competing_writes():
    # Pin both updates to the same public GET. Race both overlapping and
    # disjoint mutations. Losing a guard must leave even unrelated fields intact.
    for mode, other in (("same", {"title": "second"}), ("disjoint", {"priority": 0})):
        c = Case("race-" + mode, "write-atomic", ["versioned"]).seed("a")
        c.get("a", save="original", title="work a", priority=2)
        c.steps.append(
            {
                "parallel": [
                    {
                        "op": "core/update",
                        "actor": "alice",
                        "arguments": {
                            "target": c.ref("a"),
                            "body": {"kind": "merge", "value": patch},
                            "ifRevision": {"$rev": "original"},
                        },
                    }
                    for patch in ({"title": "first"}, other)
                ],
                "expect": {"race": "revision"},
            }
        )
        yield c.get("a", save="edited").get("a", same="edited")

    # These fixtures require two distinguishable principals. No claim of
    # authentication follows from the provider accepting caller provenance.
    c = Case("race-claim", "issue-claim-transitions", ["workflow", "two-actors"]).seed(
        "a"
    )
    c.steps.append(
        {
            "parallel": [
                {
                    "op": "issue/claim",
                    "actor": actor,
                    "arguments": {"issue": c.ref("a")},
                }
                for actor in ("alice", "bob")
            ],
            "expect": {"race": "claim"},
        }
    )
    yield c.get("a", save="winner").get("a", same="winner")

    for op in ("heartbeat", "unclaim", "claim"):
        c = Case(
            "former-" + op, "issue-claim-transitions", ["workflow", "two-actors"]
        ).seed("a")
        c.action("claim").action("unclaim").get("a", assignee=CLEAR, **RELEASED)
        c.action("claim", actor="bob").get(
            "a", save="newClaim", assignee={"$present": True}
        )
        code = "already-claimed" if op == "claim" else "not-owner"
        yield c.action(op, expect=failure(code)).get("a", same="newClaim")

    for label, guard in (("current", "edited"), ("stale", "original")):
        c = Case(
            "claim-revision-" + label, "write-atomic", ["versioned", "workflow"]
        ).seed("a")
        c.get("a", save="original").action("claim").get(
            "a", save="edited", assignee={"$present": True}
        )
        c.update(
            "a",
            {"title": "accepted"},
            ifRevision={"$rev": guard},
            expect=refuse("revision-mismatch") if label == "stale" else None,
        )
        yield (
            c.get("a", same="edited")
            if label == "stale"
            else c.get("a", title="accepted", assignee={"$present": True})
        )


# The OSS lifecycle tests exercise many fields in one request. Preserve
# independent controls so one unsupported field cannot hide another.
SCALARS = {
    "priority": {"priority": 0},
    "unpinned": {"pinned": False},
    "pinned": {"pinned": True},
    "owner": {"owner": "alice"},
    "estimate": {"estimatedMinutes": 1},
    "zero": {"estimatedMinutes": 0},
    "notes": {"notes": "OK"},
    "source": {"sourceSystem": "tracker"},
    "design": {"design": "sample"},
    "criteria": {"acceptanceCriteria": "ok"},
    "spec": {"specId": "id1"},
    "external": {"externalRef": "test"},
    "due": {"dueAt": FUTURE},
    "status": {"status": "in_progress"},
    "description": {"description": "sample"},
    "title": {"title": "x" * 255},
    "unicode-title": {"title": "λ" * 255},
    "owner-limit": {"owner": "λ" * 255},
    "assignee-limit": {"assignee": "λ" * 255},
}


def scalar_edits():
    # Existing field-* scenarios already supply these create controls.
    existing = {
        "priority",
        "pinned",
        "zero",
        "notes",
        "external",
        "due",
        "status",
        "description",
        "title",
    }
    for label, patch in SCALARS.items():
        if label not in existing:
            yield (
                Case("scalar-create-" + label, "Issue")
                .create("a", **patch)
                .get("a", **patch)
            )
        c = Case("scalar-edit-" + label, "write-edit").seed("a")
        after = {"title": "work a", "priority": 2, "status": "open", **patch}
        yield c.update("a", patch, fields=after).get("a", **after)
    for label, invalid in {
        "title": {"title": "λ" * 256},
        "owner": {"owner": "λ" * 256},
        "assignee": {"assignee": "λ" * 256},
        "estimate": {"estimatedMinutes": -1},
        "priority": {"priority": 5},
        "status": {"status": ""},
    }.items():
        c = (
            Case("invalid-edit-" + label, "write-atomic")
            .seed("a")
            .get("a", save="original")
        )
        sibling = {"priority": 0} if label == "title" else {"title": "must roll back"}
        yield c.update("a", {**sibling, **invalid}, expect=refuse()).get(
            "a", same="original"
        )


def close_guards():
    # Supplied timestamps cannot bypass any guard. An ordinary successful
    # closure in this exact form is the control for each negative case.
    from cases import PAST

    c = Case("closed-create", "issue-close-transition")
    c.create("a", status="closed", closedAt=PAST)
    # The handler may issue its own timestamp. Require a valid value and
    # consistency between the write result and the independently read state.
    c.steps[-1]["expect"]["value"]["body"]["closedAt"] = {"$time": True}
    c.steps[-1]["save"] = "closeResult"
    c.get("a", status="closed", closedAt={"$time": True})
    c.steps[-1]["compareClosedAt"] = True
    yield c
    for guard in ("free", "blocks", "child", "owner"):
        needs = ["workflow"] if guard == "owner" else []
        c = Case("closed-" + guard, "issue-close-transition", needs).seed()
        if guard == "blocks":
            c.edge()
        elif guard == "child":
            c.edge("b", "a", "parent-child")
        elif guard == "owner":
            c.action("claim", actor="bob")
        c.get("a", save="before").get("b", save="peer")
        fields = {"status": "closed", "title": "override"}
        c.update(
            "a",
            {**fields, "closedAt": PAST},
            fields=fields,
            expect=refuse() if guard != "free" else None,
        )
        if guard == "free":
            c.steps[-1]["save"] = "closeResult"
            c.get("a", **fields, closedAt={"$time": True})
            c.steps[-1]["compareClosedAt"] = True
        else:
            c.get("a", same="before")
        yield c.get("b", same="peer")


def title_boundaries():
    # Character length is independent of the wire byte count. The older
    # fixtures already cover ASCII and the positive two-byte boundary.
    for width, ch in ((2, "λ"), (3, "語"), (4, "🙂")):
        for op in ("create", "edit"):
            for size in (255, 256):
                if width == 2 and size == 255:
                    continue
                label = f"title-{width}-{op}"
                c = Case(("invalid-" if size == 256 else "") + label, "Issue")
                title = ch * size
                if op == "create":
                    c.create("a", title=title, bad=size == 256)
                else:
                    c.seed("a").get("a", save="before")
                    c.update(
                        "a", {"title": title}, expect=refuse() if size == 256 else None
                    )
                    if size == 256:
                        c.get("a", same="before")
                if size == 255:
                    c.get("a", title=title)
                yield c


def unsupported_revision():
    for mode in ("update", "preview", "delete"):
        c = Case("unsupported-revision-" + mode, "write-guard-limits", ["unversioned"])
        c.seed("a").get("a", save="prior")
        # A syntactically valid token only. No such revision is claimed.
        args = {"target": c.ref("a"), "ifRevision": "r-test"}
        if mode == "update":
            args["body"] = {"kind": "merge", "value": {"title": "must-not-change"}}
        else:
            args["dryRun"] = mode == "preview"
        op = "core/update" if mode == "update" else "core/delete"
        yield c.call(
            op, args, expect={"bare": "capability-not-supported", "status": 501}
        ).get("a", same="prior")


def repeat_edges():
    # The portable contract diverges from the native idempotent removal.
    # Check both endpoints, including the symmetric edge and compact parent.
    for kind in KINDS:
        case = Case("repeat-" + kind, "issue-dependency-write").seed()
        parent = kind == "parent-child"
        payload = (
            {}
            if parent
            else {"threadId": "thread", "metadata": {"weight": 0, "active": False}}
        )
        case.edge(kind=kind, **payload)
        fields = (
            {"parent": case.ref("b"), "dependencies": unordered()}
            if parent
            else {"dependencies": unordered(dep(case.ref("b"), kind, **payload))}
        )
        case.get("a", save="source", **fields).get("b", save="target")
        repeat = (
            {} if parent else dict(payload, metadata={"active": False, "weight": 0})
        )
        case.edge(kind=kind, **repeat)
        case.get("a", same="source").get("b", same="target")
        case.call("dep/count", {"source": case.ref("a")}, 1)
        case.edge(remove=True).owner("a", parent=CLEAR).owner("b")
        case.get("a", save="removed").get("b", save="other")
        case.edge(remove=True, expect=refuse("resource-not-found"))
        yield case.get("a", same="removed").get("b", same="other")
