"""Isolated Issue argument probes for Protocol [call-input]."""

from cases import Case
from grade import need


def binding_cases():
    for label, op, key, value in [
        ("count-limit", "ready-count", "limit", 1),
        ("count-offset", "ready-count", "offset", 0),
        ("count-assignee", "ready-count", "assignee", "alice"),
        ("next-limit", "claim-next", "limit", 1),
        ("next-offset", "claim-next", "offset", 0),
        ("next-brief", "claim-next", "brief", False),
        ("next-parent", "claim-next", "parent", {"id": "ordinary"}),
        ("next-labels", "claim-next", "labels", []),
        ("claim-missing", "claim", None, None),
        ("unclaim-missing", "unclaim", None, None),
        ("unclaim-nonstring", "unclaim", "ifAssignee", False),
        ("unclaim-force", "unclaim", "force", True),
    ]:
        c = Case("bind-" + label, "call-input", ["workflow"]).seed("a")
        args = {}
        if op == "unclaim":
            c.action("claim")
            if key:
                args["issue"] = c.ref("a")
        if key:
            args[key] = value
        c.get("a", save="before").call(
            op, args, expect={"bare": "invalid-parameter"}
        ).get("a", same="before")
        # Require success on this operation in the same fixture. A provider
        # refusing every invocation cannot earn a binding pass.
        if op == "ready-count":
            c.call(op, {}, 1).get("a", same="before")
        elif op == "claim-next":
            c.call(op, {}, c.rep("a", assignee="urn:demo:alice")).get(
                "a", assignee="urn:demo:alice"
            )
        elif op == "claim":
            c.action(op).get("a", assignee="urn:demo:alice")
        else:
            c.action(op).get("a", assignee={"$clear": True})
        yield c.export()
    op = "metadata/compare-and-set"
    for omitted in ["issue", "key", "value"]:
        c = Case("bind-cas-no-" + omitted, "call-input", ["workflow"]).seed("a")
        base = {"issue": c.ref("a"), "key": "lane"}
        c.call(op, {**base, "value": None}, c.rep("a"))
        c.get("a", save="before", expect={"value": {"metadata": {"lane": None}}})
        args = {**base, "expected": None, "value": "changed"}
        del args[omitted]
        c.call(op, args, expect={"bare": "invalid-parameter"})
        c.get("a", same="before")
        c.call(op, {**base, "expected": None, "value": "won"}, c.rep("a"))
        yield c.get("a", expect={"value": {"metadata": {"lane": "won"}}}).export()


def validate_fault(step, allowed, required):
    args = step["arguments"]
    faults = (set(args) - allowed) | (required - set(args))
    if step["op"] == "issue/unclaim" and "ifAssignee" in args:
        need("ifAssignee" in allowed, "review unclaim signature")
        if not isinstance(args["ifAssignee"], str):
            faults.add("ifAssignee")
    need(len(faults) == 1, "expected one argument fault")


def isolated(binary, rows):
    from postgres import databases, scenario

    observations = {}
    with databases(binary) as fresh:
        for case in rows:
            with fresh() as request:
                observations[case["id"]] = scenario(request, case)
    return {"observations": observations, "skipped": {}}
