"""Isolated dependency parameter and exact-identity probes on disposable stores."""

from cases import KINDS, Case, dep, refuse
from grade import need


def mutations(verb):
    yield "extra", "unknown", True
    if verb in {"add", "remove", "list", "tree"}:
        yield "missing", "root" if verb == "tree" else "source", OMIT
    if verb in {"add", "remove"}:
        yield "no-target", "target", OMIT
        yield "bad-target", "target", False
    if verb in {"add", "edges", "count", "list"}:
        yield "unknown-type", "type", "block"
        yield "null-type", "type", None
    if verb == "tree":
        yield "depth", "maxDepth", False
    if verb != "cycles":
        yield "bad-anchor", "root" if verb == "tree" else "source", 0


OMIT = object()


def valid(c, verb):
    a, b = c.ref("a"), c.ref("b")
    args = {"source": a, "type": "blocks"}
    return {
        "cycles": ({}, []),
        "add": (dict(args, target=b), c.rep("a", dependencies=[dep(b)])),
        "remove": ({"source": a, "target": b}, c.rep("a", dependencies=[])),
        "edges": (args, [c.entry("a", "b")]),
        "count": (args, 1),
        "list": (args, [c.rep("b")]),
        "tree": ({"root": a, "maxDepth": 1}, [c.rep("a"), c.rep("b")]),
    }[verb]


def dependency_cases():
    # The global cycle read runs first. Other cases use disjoint exact IDs.
    for verb in ("cycles", "add", "remove", "edges", "count", "list", "tree"):
        for label, name, value in mutations(verb):
            c = Case(f"arg-{verb}-{label}", "call-input").seed()
            if verb != "add":
                c.edge()
            args, expected = valid(c, verb)
            bad = dict(args)
            if value is OMIT:
                del bad[name]
            else:
                bad[name] = value
            c.get("a", save="source").get("b", save="target")
            c.call("dep/" + verb, bad, expect={"bare": "invalid-parameter"})
            c.get("a", same="source").get("b", same="target")
            c.call("dep/" + verb, args, expected)
            if verb == "add":
                c.owner("a", dep(c.ref("b")))
            elif verb == "remove":
                c.owner("a")
            else:
                c.get("a", same="source").get("b", same="target")
            yield c.export()

    # A missing exact source is a well-formed reference, not a binding fault.
    c = Case("ghost-source", "issue-dependency-owner").seed(["aa", "b"])
    c.get("a", expect={"missing": 404}).get("aa", save="long").get("b", save="b")
    c.edge(expect=refuse("resource-not-found"))
    c.get("a", expect={"missing": 404}).get("aa", same="long").get("b", same="b")
    yield c.edge("aa", "b").owner("aa", dep(c.ref("b"))).export()

    # Both anchors exist. The longer one has two distinct hits and is seeded first.
    for verb in ("edges", "count", "list", "tree"):
        c = Case("exact-" + verb, "issue-dependency-reads")
        c.seed(["aa", "a", "b", "c", "d"]).edge("aa", "c").edge("aa", "d").edge()
        c.get("aa", save="long").get("a", save="short")
        args, expected = valid(c, verb)
        c.call("dep/" + verb, args, expected)
        yield c.get("aa", same="long").get("a", same="short").export()


def validate_fault(step, allowed, required):
    args = step["arguments"]
    faults = (args.keys() - allowed) | (required - args.keys())
    for field in ("root", "source", "target"):
        if field in args and not isinstance(args[field], dict):
            faults.add(field)
    if "type" in args and args["type"] not in KINDS:
        faults.add("type")
    if "maxDepth" in args and type(args["maxDepth"]) is not int:
        faults.add("maxDepth")
    need(len(faults) == 1, "expected one dependency input fault")


def postgres_live(binary, rows):
    from postgres import disposable, scenario

    with disposable(binary) as request:
        ops = request("-/operations")
        need(ops["status"] == 200, "operation discovery failed")
        installed = {op["id"]["id"] for op in ops["body"]}
        result = {"operations": sorted(installed), "observations": {}, "skipped": {}}
        for case in rows:
            missing = {
                "sys/packages/" + s["op"] for s in case["steps"] if "op" in s
            } - installed
            if missing:
                result["skipped"][case["id"]] = sorted(missing)
            else:
                result["observations"][case["id"]] = scenario(request, case)
        return result
