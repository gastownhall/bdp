"""RC6 package observations. All POST targets and arguments originate locally."""

import http.client

from . import JSON, Failure, Incomplete, decode, exchange, require

CAP = "sys/capabilities"
CONDITION = {"kind": "compare", "field": ["id", "id"], "op": "eq", "value": CAP}
PREDICATE = {"kind": "cond", "condition": CONDITION}
READS = {
    "core/list": {"where": [CONDITION], "limit": 1},
    "stdlib/query": {"where": PREDICATE, "limit": 1},
    "stdlib/count": {"where": PREDICATE},
    "stdlib/search": {"text": "bdp", "limit": 1},
    "stdlib/graph": {"roots": [{"id": CAP}], "depth": 1},
}


def binding(check, key, entry):
    if check.inventory is None:
        check.record("untested", key, "no validated JSON operation inventory")
        return
    matches = [
        row
        for row in check.inventory
        if row["body"].get("packageAuthority") == entry["packageAuthority"]
        and row["body"]["memberName"] == entry["memberName"]
    ]
    if len(matches) != 1:
        check.record(
            "untested",
            key,
            "need one visible operation matching the pinned authority and name",
        )
        return
    row = matches[0]
    body = row["body"]
    args = check.defs[entry["arguments"].split("/")[-1]]
    expected = [(name, name in args.get("required", [])) for name in args["properties"]]
    actual = [
        (p["name"], p.get("required", False))
        for p in body["signature"].get("parameters", [])
    ]
    require(
        actual == expected,
        "/body/signature/parameters: check names, order and required flags",
    )
    require("success" in body["signature"], "/body/signature/success missing")
    require(
        "json" in body.get("responseFormat", ["json"]),
        "/body/responseFormat missing json",
    )
    if body.get("limits") is not None and "limits" in entry:
        check.validate(entry["limits"].split("/")[-1], body["limits"], "/body/limits")
    check.record(
        "pass",
        key + " declaration",
        "pinned member, ordered parameter names and required flags, JSON format",
    )
    return row


def verify(key, value):
    if key in ("core/list", "stdlib/query"):
        require(
            [item["id"]["id"] for item in value] == [CAP],
            "expected only sys/capabilities for exact ID predicate",
        )
    elif key == "stdlib/count":
        require(value == 1, "expected count 1 for sys/capabilities")
    elif key == "stdlib/search":
        require(len(value) <= 1, "search exceeded limit 1")
    elif key == "stdlib/graph":
        require(
            any(n["resource"]["id"] == CAP and n["depth"] == 0 for n in value["nodes"]),
            "expected sys/capabilities root at depth 0",
        )


def call(check, key, row):
    path = "sys/packages/" + key
    if not check.discovered or check.cap_resource is None:
        check.record("untested", key, "requires valid discovery and capabilities")
        return
    if "call" not in check.basis:
        check.record("unsupported", key, "Call absent from basis")
        return
    if row["id"]["id"] != path or row["id"].get("scope") is not None:
        check.record(
            "untested", key, "checker only posts to the conventional local installation"
        )
        return
    if row["body"].get("safe") is not True:
        check.record("untested", key, "no explicit safe declaration, skipped POST")
        return
    limits = row["body"].get("limits") or {}
    if key == "core/list" and (
        "compare" not in limits.get("conditions", ["compare"])
        or limits.get("maxLimit") == 0
    ):
        check.record(
            "unsupported", key, "declared limits exclude the bounded comparison"
        )
        return
    entry = check.index[key]
    request = {"arguments": READS[key]}
    check.validate("core.Request", request)
    check.validate(entry["arguments"].split("/")[-1], request["arguments"])
    status, headers, data = exchange(check.root, path + "/-/call", JSON, request)
    doc = decode(data)
    if status in (401, 403):
        check.validate("core.Problem", doc)
        code = "unauthenticated" if status == 401 else "forbidden"
        require(
            headers.get_content_type() == "application/problem+json"
            and doc["status"] == status
            and doc["code"] == code
            and doc["type"] == "tag:bdp.dev,2026:problem/" + code,
            "invalid access Problem",
        )
        check.record("untested", key, f"HTTP {status}, anonymous access denied")
        return
    require(
        status == 200 and headers.get_content_type() == JSON,
        f"HTTP {status}, expected 200 JSON Reply",
    )
    check.validate("core.Reply", doc)
    outcome = doc["outcome"]
    require(
        outcome["kind"] == "success",
        f"/outcome/kind: expected success, got {outcome['kind']}",
    )
    value = outcome["value"]
    check.validate(entry["success"].split("/")[-1], value, "/outcome/value")
    verify(key, value)
    check.record("pass", key + " Call", "Reply, typed success and read assertion")


def sample(check, read_calls):
    if check.cap_resource is not None:
        try:
            check.validate("core.show.success", check.cap_resource)
            check.record("pass", "core/show GET", "sys/capabilities success shape")
        except Failure as error:
            check.record("fail", "core/show GET", str(error))
    else:
        check.record(
            "untested", "core/show GET", "missing valid capabilities observation"
        )
    for key, entry in check.index.items():
        case = key + " declaration"
        try:
            row = binding(check, key, entry)
            if row and key in ("core/create", "core/update", "core/delete"):
                check.record(
                    "untested", key + " Call", "writes require a disposable store"
                )
            if row and key in READS:
                case = key + " Call"
                if read_calls:
                    call(check, key, row)
                else:
                    check.record("untested", case, "opt in with --read-calls")
        except Failure as error:
            check.record("fail", case, str(error))
        except (
            Incomplete,
            OSError,
            http.client.HTTPException,
            RecursionError,
        ) as error:
            check.record(
                "incomplete",
                case,
                str(error) if isinstance(error, Incomplete) else type(error).__name__,
            )
            return
