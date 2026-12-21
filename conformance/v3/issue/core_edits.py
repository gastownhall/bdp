"""Singular Core controls derived from Beads lifecycle and batch contracts."""

from cases import ABSENT, Case, refuse


def merge(**values):
    return {"kind": "merge", "value": values}


def predicate(value):
    return [
        {"kind": "compare", "field": ["body", "priority"], "op": "eq", "value": value}
    ]


def expected(c, metadata, title="work a"):
    return {"value": {**c.rep("a", title=title), "metadata": metadata}}


def metadata_cases():
    for kind in ("merge", "replace", "jsonpatch"):
        c = Case("meta-" + kind, "write-edit").seed("a")
        initial = {
            "empty": "",
            "null": None,
            "group": {"keep": False},
            "items": [1, 2],
            "zero": 0,
        }
        c.call(
            "core/update",
            {"target": c.ref("a"), "metadata": merge(**initial)},
            expect=expected(c, initial),
        )
        c.get("a", expect=expected(c, initial))
        if kind == "jsonpatch":
            edit = {
                "kind": kind,
                "operations": [
                    {"op": "test", "path": "/null", "value": None},
                    {"op": "remove", "path": "/null"},
                    {"op": "replace", "path": "/empty", "value": None},
                    {"op": "add", "path": "/items/-", "value": 3},
                ],
            }
            result = dict(initial, null=ABSENT, empty=None, items=[1, 2, 3])
        else:
            values = {"empty": None, "null": "", "group": {"new": True}, "items": []}
            edit = {"kind": kind, "value": values}
            result = dict(
                values,
                group={"new": True, "keep": ABSENT},
                zero=0 if kind == "merge" else ABSENT,
            )
        args = {"target": c.ref("a"), "metadata": edit, "body": merge(title="edited")}
        c.call("core/update", args, expect=expected(c, result, "edited"))
        yield c.get("a", expect=expected(c, result, "edited")).export()

    for side in ("body", "metadata"):
        c = Case("rollback-" + side, "write-atomic").seed("a")
        c.call(
            "core/update",
            {"target": c.ref("a"), "metadata": merge(flag=False)},
            expect=expected(c, {"flag": False}),
        )
        c.get("a", save="before", expect=expected(c, {"flag": False}))
        args = {
            "target": c.ref("a"),
            "body": merge(title="won"),
            "metadata": merge(flag=True),
        }
        op = {
            "op": "replace",
            "path": "/title" if side == "body" else "/flag",
            "value": "won" if side == "body" else True,
        }
        broken = {
            "kind": "jsonpatch",
            "operations": [op, {"op": "remove", "path": "/absent"}],
        }
        c.call("core/update", {**args, side: broken}, expect=refuse()).get(
            "a", same="before"
        )
        repaired = {"kind": "jsonpatch", "operations": [op]}
        c.call(
            "core/update",
            {**args, side: repaired},
            expect=expected(c, {"flag": True}, "won"),
        )
        yield c.get("a", expect=expected(c, {"flag": True}, "won")).export()


def guard_cases():
    c = Case("condition-noop", "write-atomic").seed("a").get("a", save="before")
    c.update(
        "a",
        {"priority": 2},
        precondition=predicate(0),
        expect=refuse("precondition-failed"),
    )
    c.get("a", same="before")
    c.update("a", {"priority": 0}, precondition=predicate(2))
    yield c.get("a", priority=0).export()
    for op in ("update", "preview", "delete"):
        c = Case("missing-before-" + op, "write-atomic").seed(["aa"])
        c.get("a", expect={"missing": 404}).get("aa", save="before")
        path = "core/update" if op == "update" else "core/delete"
        args = {"precondition": predicate(0)}
        if op == "update":
            args["body"] = merge(title="changed")
        else:
            args.update(dryRun=op == "preview", cascade=False)
        c.call(
            path, {"target": c.ref("a"), **args}, expect=refuse("resource-not-found")
        )
        c.get("a", expect={"missing": 404}).get("aa", same="before")
        c.call(
            path, {"target": c.ref("aa"), **args}, expect=refuse("precondition-failed")
        )
        yield c.get("aa", same="before").export()
    for mode in ("noop", "both", "current"):
        c = (
            Case("revision-" + mode, "write-atomic", ["versioned"])
            .seed("a")
            .get("a", save="original")
        )
        c.update("a", {"priority": 0}, ifRevision={"$rev": "original"}).get(
            "a", save="edited", priority=0
        )
        args = {"ifRevision": {"$rev": "edited" if mode == "current" else "original"}}
        if mode != "noop":
            args["precondition"] = predicate(2)
        failure = "precondition-failed" if mode == "current" else "revision-mismatch"
        c.update("a", {"priority": 0}, **args, expect=refuse(failure)).get(
            "a", same="edited"
        )
        c.update("a", {"priority": 0}, ifRevision={"$rev": "edited"})
        yield c.get("a", same="edited").export()


def core_edits():
    yield from metadata_cases()
    yield from guard_cases()


def check_inventory(rows, source):
    """Check exact operation addresses and argument names against pinned Core."""
    import re

    from grade import need

    counts = {}
    clean = "\n".join(
        line
        for line in source.splitlines()
        if not line.lstrip().startswith("---extern")
    )
    for verb in ("create", "update", "delete"):
        path = "core/" + verb
        match = re.search(
            rf"^---bdp\.path: {path}\noperation {verb}\(([^)]*)\)", clean, re.MULTILINE
        )
        need(match is not None, "review Core signature " + path)
        params = re.findall(r"(\w+)(\??):", match[1])
        allowed = {k for k, _ in params}
        required = {k for k, opt in params if not opt}
        calls = [s for c in rows for s in c["steps"] if s.get("op") == path]
        need(calls, "missing " + path)
        for call in calls:
            need(required <= call["arguments"].keys() <= allowed, "invalid " + path)
        counts[path] = len(calls)
    need(
        len(rows) == 12
        and all("get" in s or s.get("op") in counts for c in rows for s in c["steps"]),
        "incomplete Core edit inventory",
    )
    return counts
