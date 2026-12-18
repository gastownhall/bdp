"""Frozen public HTTP, local disposable scope only. No storage or client imports."""

from urllib.parse import urlencode
from uuid import uuid4

from .frozen import canonical
from .service_cases import decode, require
from .set1_protocol import exchange
from .set1_stdlib import FOUR_KEYS

FOREIGN = "https://remote.invalid/store"
URI = {"scope": "uri", "id": "https://example.invalid/b"}
CALLER = {
    "principals": [{"id": "urn:test:caller", "roles": ["author", "reviewer"]}],
    "message": "seed",
    "metadata": {"source": "assertion"},
}


def exercise(port):
    trace, checks, notes = {}, {}, {}

    def read(case, path, request=None):
        require(case not in trace, case)
        status, _, data = exchange(
            port, path, None if request is None else canonical(request), base="/"
        )
        body = decode(data)
        trace[case] = [status, body]
        return body

    root = read("root", "")
    notes["revision"] = root["revision"]
    caps = read("caps", "sys/capabilities")["body"]
    notes["basis"] = sorted(caps["basis"])
    paths = {}
    for item in read("ops", "-/operations"):
        member = item["body"]
        paths[
            member["packageAuthority"]["id"].split("/")[-1] + "/" + member["memberName"]
        ] = item["id"]["id"]
    require(set(paths) == FOUR_KEYS and len(trace["ops"][1]) == 9, "nine operations")
    notes["paths"] = paths
    del trace["ops"], trace["root"], trace["caps"]

    def call(case, op, args, provenance=None):
        req = {"arguments": args, "idempotencyKey": uuid4().hex}
        if provenance is not None:
            req["provenance"] = provenance
        body = read(case, paths[op] + "/-/call", req)
        outcome = body.get("outcome", {})
        if outcome.get("kind") == "success":
            trace[case][1] = outcome["value"]
            return outcome["value"]
        return None

    def create(key, body, kind="note", provenance=None, **extra):
        args = dict(
            type=kind, requestedId={"kind": "exact", "value": key}, body=body, **extra
        )
        rep = call(key, "core/create", args, provenance)
        got = read(key + ".get", key)
        if rep is not None:
            checks[key + ".stored"] = rep["body"] == got.get("body") == body
        else:
            checks[key + ".no-effect"] = trace[key + ".get"][0] == 404
        return rep

    def edit(key, case, value, provenance=None, **extra):
        return call(
            case,
            "core/update",
            dict(target={"id": key}, body={"kind": "merge", "value": value}, **extra),
            provenance,
        )

    def graph(key, case):
        return call(
            case,
            "stdlib/graph",
            {"roots": [{"id": key}], "depth": 3, "direction": "out"},
        )

    def retire(key):
        return call(
            key + ".delete",
            "core/delete",
            {"target": {"id": key}, "cascade": False, "dryRun": False},
        )

    for key, value in [
        ("far", {"scope": FOREIGN, "id": "far"}),
        ("data", {"id": "data", "caption": "plain"}),
    ]:
        create(key, {"link": value})
    create("c", {"title": "old"})
    create("b", {"link": {"id": "c"}})

    def edge(key, source, target):
        create(key, {"source": {"id": source}, "target": target}, "rel/link")

    edge("decoy", "b", {"id": "c"})
    for key, ref in [
        ("foreign", {"scope": FOREIGN, "id": "b", "rev": "r3"}),
        ("uri", URI),
    ]:
        if create(key, {"link": ref}):
            edge(key + "-edge", key, ref)
            graph(key, key + ".graph")
            retire(key)
            for target in ["b", "c"]:
                checks[key + ".kept." + target] = (
                    read(key + ".after." + target, target) == trace[target + ".get"][1]
                )
    c0 = trace["c.get"][1]["id"]
    create("pin", {"link": c0})
    edge("pin-edge", "pin", c0)
    edit("c", "change", {"title": "new"})
    read("current", "c")
    read("old", "c?" + urlencode({"revision": c0["rev"]}))
    graph("pin", "pin.graph")
    create("holder", {"link": {"id": "b"}})
    edge("holder-edge", "holder", {"id": "b"})
    graph("holder", "before.graph")
    retire("b")
    for key in ["holder", "holder-edge", "b", "c"]:
        read(key + ".after", key)
        read(key + ".history", key + "/-/revisions")
    graph("holder", "after.graph")
    for key in ["alpha", "beta"]:
        create(
            key,
            {"title": key},
            "sample",
            authority={
                "scope": "uri",
                "id": "https://example.invalid/" + key,
                "rev": "r3",
            },
        )
    create("base", {}, "shape")
    create("prefix", {}, "shape/extra")
    create(
        "author", {"title": "record"}, provenance=CALLER, metadata={"record": "public"}
    )
    edit("author", "revise", {"title": "edited"}, {**CALLER, "message": "edit"})
    read("author.after", "author")
    read("author.history", "author/-/revisions")

    def matrix(label, typ, match, expected, guard=None):
        cond = {"kind": "is-type", "match": match, "type": typ}
        predicate = {"kind": "cond", "condition": cond}
        for op, where in [
            ("core/list", [cond]),
            ("stdlib/query", predicate),
            ("stdlib/count", predicate),
        ]:
            key = label + "." + op.split("/")[-1]
            value = call(key, op, {"where": where})
            if value is None:
                checks[key] = False
                notes[key] = "refused"
                continue
            observed = (
                sorted(x["id"]["id"] for x in value)
                if isinstance(value, list)
                else value
            )
            trace[key][1] = observed
            verdict = observed == (
                len(expected) if op == "stdlib/count" else sorted(expected)
            )
            checks[key] = verdict
        if guard:
            key = label + ".guard"
            before = read(key + ".before", guard)
            changed = edit(guard, key, {"marker": label}, precondition=[cond])
            after = read(key + ".after", guard)
            status, reply = trace[key]
            if status == 501 and reply.get("code") == "capability-not-supported":
                notes[key] = "unsupported"
                checks[key + ".unchanged"] = before == after
            elif guard in expected:
                checks[key] = changed == after and after["body"].get("marker") == label
            else:
                problem = reply.get("outcome", {}).get("problem", {})
                checks[key] = (
                    status == 412
                    and problem.get("code") == "precondition-failed"
                    and before == after
                )

            preview = label + ".preview"
            result = call(
                preview,
                "core/delete",
                {
                    "target": {"id": guard},
                    "dryRun": True,
                    "cascade": False,
                    "precondition": [cond],
                },
            )
            status, doc = trace[preview]
            unchanged = read(preview + ".after", guard) == after
            if status == 501 and doc.get("code") == "capability-not-supported":
                notes[preview] = "unsupported"
                checks[preview + ".unchanged"] = unchanged
            elif guard in expected:
                checks[preview] = (
                    unchanged and status == 200 and result["dryRun"] is True
                )
            else:
                checks[preview] = (
                    unchanged
                    and status == 412
                    and doc.get("outcome", {}).get("problem", {}).get("code")
                    == "precondition-failed"
                )

    for key in ["one", "two"]:
        authority = {"scope": "https://" + key + ".example/", "id": "types"}
        create(key, {"title": key}, "example/Leaf", authority=authority)
    for key in ["one", "two"]:
        authority = {"scope": "https://" + key + ".example/", "id": "types"}
        checks[key + ".identity"] = all(
            trace[x][1].get("authority") == authority for x in [key, key + ".get"]
        )
        typ = {"type": "example/Leaf", "authority": authority}
        matrix(key, typ, "exact", [key], "one")
    matrix("exact", {"type": "shape"}, "exact", ["base"], "base")
    matrix("isa", {"type": "shape"}, "is-a", ["base"], "prefix")
    types = read("types", "-/types")
    model = {
        "scope": "uri",
        "id": "https://pkg.gastownhall.dev/model",
        "rev": "3cba332cfb16603cc965bd49fcd5eb4846c8948c",
    }
    notes["refines"] = {
        t["body"]["memberName"]: t["body"].get("refines") for t in types
    }
    notes["typeIDs"] = [t["id"]["id"] for t in types]
    del trace["types"]
    matrix(
        "operation",
        {"type": "Operation", "authority": model},
        "is-a",
        list(paths.values()),
    )
    chain = next(
        t["body"].get("supertypes", [])
        for t in types
        if t["body"]["memberName"] == "Operation"
    )
    notes["chain"] = chain
    parent = notes["refines"]["Operation"]
    checks["model.parent"] = (
        bool(chain)
        and chain[0] == parent
        and parent["authority"] == model
        and parent["type"].split("/")[-1] == "PackageMember"
    )
    matrix(
        "parent",
        chain[0] if chain else parent,
        "is-a",
        list(paths.values()) + notes["typeIDs"],
    )

    def pinned(label, key, original):
        pin = original["id"]["rev"]
        result = read(label, key + "?" + urlencode({"revision": pin}))
        checks[label + ".stable"] = trace[label][0] == 200 and result == original

    def problem(label):
        value = trace[label][1]
        return value.get("outcome", {}).get("problem", value)

    def history(key, reps):
        label = key + ".history"
        status, rows = trace[label]
        if "revisions" not in notes["basis"]:
            checks[label + ".unsupported"] = (
                status == 501
                and rows.get("code") == "capability-not-supported"
                and "outcome" not in rows
            )
            return
        checks[label + ".order"] = status == 200 and rows == reps

    for key in ["far", "data"]:
        constraint = problem(key).get("constraint") if trace[key][0] != 200 else None
        notes[key + ".constraint"] = constraint
        checks[key + ".no-spurious-cycle"] = constraint != "cycle"

    # Use a fresh disposable target to isolate commit from the earlier update.
    create("victim", {}, "shape/extra")
    cond = {"kind": "is-type", "match": "is-a", "type": {"type": "shape"}}
    call(
        "victim.delete",
        "core/delete",
        {
            "target": {"id": "victim"},
            "precondition": [cond],
            "dryRun": False,
            "cascade": False,
        },
    )
    observed = read("victim.after", "victim")
    checks["isa.delete"] = (
        trace["victim.delete"][0] == 412
        and problem("victim.delete").get("code") == "precondition-failed"
        and observed == trace["victim.get"][1]
    )

    for key in ["foreign", "uri"]:
        subgraph = trace[key + ".graph"][1]
        refs = [n["resource"] for n in subgraph["nodes"]] + [
            e[k] for e in subgraph["edges"] for k in ("source", "target")
        ]
        checks[key + ".no-local-expansion"] = not any(
            not r.get("scope") and r["id"] in ("b", "c") for r in refs
        )
        checks[key + ".retired-alone"] = [
            r["id"] for r in trace[key + ".delete"][1]["affected"]
        ] == [key]
    checks["pin.stable"] = (
        trace["old"] == trace["c.get"] and trace["current"][1]["id"] != c0
    )
    checks["pin.endpoint"] = any(
        e["target"] == c0 for e in trace["pin.graph"][1]["edges"]
    )
    notes["pin.node-at-endpoint"] = any(
        n["resource"] == c0 for n in trace["pin.graph"][1]["nodes"]
    )
    checks["holder.live"] = (
        trace["holder.after"] == trace["holder.get"]
        and trace["holder-edge.after"] == trace["holder-edge.get"]
    )
    checks["b.retired-alone"] = (
        trace["b.after"][0] == 410
        and trace["c.after"] == trace["current"]
        and [x["id"] for x in trace["b.delete"][1]["affected"]] == ["b"]
    )
    pinned("b.prior", "b", trace["b.get"][1])
    tomb = trace["b.delete"][1]["affected"][0]
    dead = read("b.tombstone", "b?" + urlencode({"revision": tomb["rev"]}))
    checks["b.tombstone"] = dead.get("retired") is True and dead.get("id") == tomb
    for key in ["holder", "holder-edge"]:
        history(key, [trace[key + ".get"][1]])
    history("b", [trace["b.get"][1], dead])
    history("c", [trace["c.get"][1], trace["current"][1]])

    for key in ["alpha", "beta"]:
        wanted = {"scope": "uri", "id": "https://example.invalid/" + key, "rev": "r3"}
        if trace[key][0] == 200:
            checks[key + ".pin"] = all(
                trace[x][1].get("authority") == wanted for x in (key, key + ".get")
            )
        else:
            checks[key + ".explicit"] = trace[key][0] in (400, 501) and problem(
                key
            ).get("code") in ("invalid-parameter", "capability-not-supported")
    checks["guard.kept-authority"] = (
        trace["one.guard.after"][1].get("authority") == trace["one.get"][1]["authority"]
    )
    first = trace["author.get"][1]
    second = trace["author.after"][1]
    pinned("author.prior", "author", first)
    history("author", [first, second])
    checks["resource.metadata"] = (
        first.get("metadata") == second.get("metadata") == {"record": "public"}
    )
    checks["author.readback"] = (
        first == trace["author"][1] and second == trace["revise"][1]
    )
    p0, p1 = [x.get("provenance", {}) for x in (first, second)]
    if p0 and p1:
        checks["inception"] = p0["inception"] == p1["inception"]
    if "previousRevision" in p1:
        checks["previous"] = p1["previousRevision"] == first["id"]["rev"]
    for key, p, message in [("create", p0, "seed"), ("update", p1, "edit")]:
        matching = [
            a
            for a in p.get("principals", [])
            if a["id"] == CALLER["principals"][0]["id"]
        ]
        notes[key + ".retention"] = {
            "principals": len(matching),
            "roles": [a.get("roles") for a in matching],
            "message": p.get("message") == message,
            "metadata": p.get("metadata") == CALLER["metadata"],
        }
        if matching:
            checks[key + ".basis"] = all(
                a["basis"] == "writer-supplied" for a in matching
            )
    for name, forged in [
        (
            "basis",
            {
                "principals": [
                    {"id": "urn:test:caller", "basis": "channel-authenticated"}
                ]
            },
        ),
        ("previous", {"previousRevision": "invented"}),
    ]:
        label = "forged." + name
        result = edit("author", label, {"forge": name}, forged)
        checks[label] = (
            result is None
            and 400 <= trace[label][0] < 500
            and read(label + ".after", "author") == second
        )
    return {"checks": checks, "notes": notes, "trace": trace}
