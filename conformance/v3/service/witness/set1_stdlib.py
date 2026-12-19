"""Inventory candidates by relative name. Never infer identity from the name alone."""

from .frozen import ROOT, canonical, digest
from .service_cases import decode, require

TARGETS = ("query", "count", "search", "graph")


BUILD_KEYS = {"core/" + k for k in ("show", "list", "create", "update", "delete")} | {
    "stdlib/" + k
    for k in (
        *TARGETS,
        "stale",
        "duplicates",
        "similar",
        "lint",
        "deleteMany",
        "reflect",
    )
}


FOUR_KEYS = {"core/" + k for k in ("show", "list", "create", "update", "delete")} | {
    "stdlib/" + k for k in TARGETS
}


def check_rc6_inventory(operations, *, four=False):
    """Check the published operation index before any RC6 execution."""
    require(all("stdlib/" + name in operations for name in TARGETS), "missing RC6 read")
    for key, descriptor in operations.items():
        package, sep, name = key.partition("/")
        require(sep and name == descriptor.get("memberName"), "relative name mismatch")
        require(
            package != "stdlib-proposed"
            and not name.startswith(("relationship/", "alias/")),
            "deferred operation",
        )
        if key == "stdlib/graph":
            require(
                descriptor["memberPointer"] == "/body/members/graph"
                and descriptor["declaration"] == "stdlib.yaml#/operations/graph",
                "root graph binding",
            )

    require(
        set(operations) == (FOUR_KEYS if four else BUILD_KEYS),
        "RC6 build inventory drift",
    )


def scope_variants(arguments):
    """Materialize one independent fixture per variant before dispatch."""
    require(
        isinstance(arguments, dict) and "scope" not in arguments, "unexpected scope"
    )
    return {
        "omitted": dict(arguments),
        "null": {**arguments, "scope": None},
        "foreign": {**arguments, "scope": "https://foreign.invalid"},
    }


def binding_refused(status, body):
    return (
        status == 400
        and isinstance(body, dict)
        and body.get("code") == "invalid-parameter"
        and "outcome" not in body
        and "callId" not in body
    )


def inventory(members):
    data = (ROOT / "fixtures/set1/stdlib-plan.json").read_bytes()
    plan = decode(data)
    require(set(plan["targets"]) == set(TARGETS), "Stdlib target drift")
    pending = []
    for name in TARGETS:
        cases = list(plan["targets"][name])
        require(cases, "missing coverage plan")
        matches = [r for r in members if r.get("body", {}).get("memberName") == name]
        pending.append(
            {
                "name": name,
                "cases": cases,
                "scopeVariants": list(scope_variants({})),
                "status": "unadvertised"
                if not matches
                else "ambiguous"
                if len(matches) > 1
                else "needs authority verification",
            }
        )
    return {
        "profile": plan["profile"],
        "advertised": [r["id"]["id"] for r in members],
        "plan": digest(data),
        "pending": pending,
    }


def query_cases(query):
    """Frozen scoped signature only, separate from the pending scope removal."""
    rows = []
    for word, limit, want in [
        ("trial", 2, ["rowa", "rowb"]),
        ("trial", 1, ["rowa"]),
        ("absent", 1, []),
    ]:
        args = {
            "scope": None,
            "where": {
                "kind": "cond",
                "condition": {
                    "kind": "compare",
                    "field": ["body", "suite"],
                    "op": "eq",
                    "value": word,
                },
            },
            "sort": [{"field": ["body", "title"]}],
            "limit": limit,
        }
        status, reply = query(args)
        outcome = reply.get("outcome", {})
        ids = [v["id"]["id"] for v in outcome.get("value", [])]
        rows.append(
            {
                "args": args,
                "status": status,
                "ids": ids,
                "expected": want,
                "passed": status == 200
                and outcome.get("kind") == "success"
                and isinstance(outcome.get("value"), list)
                and ids == want,
            }
        )
    return rows


def probe_scope(name, fixture):
    """The caller supplies a fresh disposable fixture and pinned positive oracle."""
    require(name in TARGETS, "unknown Stdlib target")
    results = []
    for variant in scope_variants({}):
        with fixture(name, variant) as (arguments, call, snapshot, accepts):
            args = scope_variants(arguments)[variant]
            before = canonical(snapshot())
            status, body = call(args)
            after = canonical(snapshot())
            passed = (
                accepts(status, body, before, after)
                if variant == "omitted"
                else binding_refused(status, body) and before == after
            )
            results.append({"case": f"{name}/scope/{variant}", "passed": bool(passed)})
    return results
