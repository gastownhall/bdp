"""Match package values independently of transport. Objects are partial by default."""

import json
from datetime import datetime


def need(ok, message):
    if not ok:
        raise ValueError(message)


def check(actual, expected, path=""):
    if isinstance(expected, dict):
        if "$count" in expected:
            need(type(actual) is int and actual >= 0, path + " expected count")
        elif "$present" in expected:
            need(actual is not None, path + " missing value")
        elif "$time" in expected:
            need(
                isinstance(actual, str)
                and datetime.fromisoformat(actual).tzinfo is not None,
                path + " timestamp",
            )
        elif "$bool" in expected:
            need(type(actual) is bool, path + " boolean")
        elif "$set" in expected:
            want = expected["$set"]
            need(
                isinstance(actual, list) and len(actual) == len(want),
                path + " wrong cardinality",
            )
            remaining = list(actual)
            for item in want:
                for i, candidate in enumerate(remaining):
                    try:
                        check(candidate, item, path)
                    except ValueError:
                        continue
                    remaining.pop(i)
                    break
                else:
                    raise ValueError(path + " missing set member " + json.dumps(item))
        elif "$layers" in expected:
            need(isinstance(actual, list), path + " expected array")
            i = 0
            for layer in expected["$layers"]:
                check(actual[i : i + len(layer)], {"$set": layer}, path + f"/level@{i}")
                i += len(layer)
            need(i == len(actual), path + " unexpected tree entries")
        else:
            need(isinstance(actual, dict), path + " expected object")
            if isinstance(expected.get("id"), str) and expected["id"].startswith(
                "demo-"
            ):
                need(actual.get("scope") is None, path + " expected local ID")
                if path.endswith(("/target", "/parent")):
                    need(
                        actual.get("rev") is None, path + " unexpected destination pin"
                    )
            for k, v in expected.items():
                p = path + "/" + k
                if v == {"$clear": True}:
                    need(actual.get(k) is None, p + " not cleared")
                elif v == {"$absent": True}:
                    need(k not in actual, p + " present")
                else:
                    need(k in actual, p + " missing")
                    check(actual[k], v, p)
    elif isinstance(expected, list):
        need(
            isinstance(actual, list) and len(actual) == len(expected),
            path + " wrong array length",
        )
        for i, item in enumerate(expected):
            check(actual[i], item, path + f"/{i}")
    else:
        need(
            type(actual) is type(expected) and actual == expected,
            f"{path} expected {expected!r}, got {actual!r}",
        )


def resolve(value, saved):
    if isinstance(value, list):
        return [resolve(v, saved) for v in value]
    if isinstance(value, dict):
        if "$rev" in value:
            rev = saved[value["$rev"]]["id"]["rev"]
            need(isinstance(rev, str) and rev, "missing revision")
            return rev
        return {k: resolve(v, saved) for k, v in value.items()}
    return value


# Core wire ProblemCode, checked against the pinned declaration in test_issue.
PROBLEM_CODES = {
    "malformed-request",
    "invalid-parameter",
    "unauthenticated",
    "forbidden",
    "resource-not-found",
    "resource-erased",
    "revision-mismatch",
    "precondition-failed",
    "identity-taken",
    "referential-integrity",
    "validation-failed",
    "cursor-expired",
    "request-too-large",
    "unsupported-media-type",
    "limit-exceeded",
    "rate-limited",
    "capability-not-supported",
    "temporarily-unavailable",
    "not-acceptable",
    "committed-result-unavailable",
    "upstream-failure",
}


def check_problem(problem, status):
    # Protocol §3.6 and Core wire Problem. Extensions are open.
    need(isinstance(problem, dict), "expected Problem object")
    code = problem.get("code")
    need(isinstance(code, str) and code in PROBLEM_CODES, "invalid Problem code")
    need(
        problem.get("type") == "tag:bdp.dev,2026:problem/" + code,
        "invalid Problem type",
    )
    need(isinstance(problem.get("title"), str), "invalid Problem title")
    need(
        problem.get("status") == status,
        "Problem status differs from HTTP status",
    )
    need(
        problem.get("retry") in ("never", "after-state-change", "after-delay"),
        "invalid Problem retry",
    )


def grade(step, response, saved):
    status, doc = response["status"], response["body"]
    media = response["media"]
    want = resolve(step["expect"], saved)
    resolve(step.get("arguments"), saved)
    need(type(status) is int, "invalid HTTP status")
    if "op" in step and isinstance(doc, dict) and "outcome" in doc:
        need(
            all(isinstance(doc.get(k), str) and doc[k] for k in ("callId", "cause")),
            "missing Reply identity",
        )
    if "bare" in want:
        need(
            status == want.get("status", 400)
            and media == "application/problem+json"
            and doc.get("code") == want["bare"]
            and "outcome" not in doc
            and "callId" not in doc,
            "expected pre-dispatch refusal",
        )
        check_problem(doc, status)
        return
    if "missing" in want:
        need(
            status == want["missing"]
            and media == "application/problem+json"
            and "outcome" not in doc,
            "expected missing GET",
        )
        check_problem(doc, status)
        return
    if "refuse" in want:
        need(
            status in (400, 404, 409, 410, 412, 422), f"expected refusal, got {status}"
        )
        problem = doc
        if "outcome" in doc:
            need(
                media == "application/json" and doc["outcome"]["kind"] == "fault",
                "expected fault",
            )
            problem = doc["outcome"]["problem"]
        else:
            need(media == "application/problem+json", "expected bare Problem")
        check_problem(problem, status)
        if want["refuse"] == "invalid-parameter":
            need(status == 400, "expected HTTP 400")
            if "outcome" not in doc:
                need(
                    "callId" not in doc and "cause" not in doc,
                    "mixed Problem and Reply",
                )
        if want["refuse"] == "resource-not-found":
            need(status == 404, "expected HTTP 404")
        if want["refuse"] in ("revision-mismatch", "precondition-failed"):
            need(status == 412 and "outcome" in doc, "expected HTTP 412 Reply fault")
        if want["refuse"]:
            check(problem["code"], want["refuse"], "/code")
        else:
            need(status not in (404, 410), "unexpected missing resource")
        return
    need(
        media == "application/json",
        f"HTTP {status} {media}: {doc.get('code') if isinstance(doc, dict) else ''}",
    )
    if "get" in step:
        need(status == 200, f"GET {status}")
        value = doc
    else:
        need(
            isinstance(doc.get("callId"), str) and isinstance(doc.get("cause"), str),
            "missing Reply identity",
        )
        outcome = doc["outcome"]
        if "failure" in want:
            need(
                status == 409 and outcome["kind"] == "failure",
                f"expected domain failure, got {status} {outcome['kind']}",
            )
            check(outcome["error"], want["failure"], "/error")
            return
        need(
            status == 200 and outcome["kind"] == "success",
            f"expected success, got {status} {outcome['kind']}",
        )
        value = outcome["value"]
    if "remember" in step or "replay" in step:
        identity = json.dumps(
            {
                k: doc[k]
                for k in ("callId", "cause", "transaction", "metadata", "outcome")
                if k in doc
            },
            sort_keys=True,
        )
        if "remember" in step:
            saved[step["remember"]] = identity
        else:
            need(saved[step["replay"]] == identity, "replayed result differs")
    expected = want["value"]
    if isinstance(expected, dict) and "body" in expected:
        # These workflow fixtures use full reads and the default done status.
        if (
            step.get("op") in {"core/create", "core/update", "issue/close"}
            or "get" in step
        ):
            body = value.get("body") if isinstance(value, dict) else None
            if isinstance(body, dict) and body.get("status") == "closed":
                check(body.get("closedAt"), {"$time": True}, "/body/closedAt")
        until = (
            expected["body"].get("leaseExpiresAt")
            if isinstance(expected["body"], dict)
            else None
        )
        if isinstance(until, dict) and "$later" in until:
            before = saved[until["$later"]]["body"]["leaseExpiresAt"]
            need(
                datetime.fromisoformat(value["body"]["leaseExpiresAt"])
                > datetime.fromisoformat(before),
                "lease did not advance",
            )
            expected = {
                **expected,
                "body": {**expected["body"], "leaseExpiresAt": {"$time": True}},
            }
    check(value, expected, "/value")
    if step.get("op") == "stdlib/graph":
        # The Issue fixtures check occurrence pointers above. GraphEdge.type
        # names the declared path, independent of the concrete dependency kind.
        paths = {"/parent": "parent", "/dependencies/0/target": "dependencies/target"}
        for i, edge in enumerate(value["edges"]):
            pointer = edge["pointer"]
            need(pointer in paths, f"unreviewed Issue graph pointer {pointer}")
            check(edge, {"type": paths[pointer]}, f"/value/edges/{i}")
        if not {"select", "rootSelect", "neighborSelect"}.intersection(
            step["arguments"]
        ):
            for i, node in enumerate(value["nodes"]):
                check(node, {"representation": {"$absent": True}}, f"/value/nodes/{i}")
    if step.get("compareClosedAt"):
        need("closeResult" in saved, "missing successful closing write")
        need(
            datetime.fromisoformat(value["body"]["closedAt"])
            == datetime.fromisoformat(saved["closeResult"]["body"]["closedAt"]),
            "closing timestamp differs",
        )
    if "revision" in step:
        check(value["id"]["rev"], saved[step["revision"]]["id"]["rev"], "/id/rev")
    if step.get("save") in ("new", "edited") and "original" in saved:
        need(value["id"]["rev"] != saved["original"]["id"]["rev"], "revision unchanged")
    if "same" in step:
        need(
            json.dumps(value, sort_keys=True)
            == json.dumps(saved[step["same"]], sort_keys=True),
            "state changed",
        )
    if "save" in step:
        saved[step["save"]] = value


def single_winner(step, replies, following, saved):
    race = step["expect"]["race"]
    need(race in ("claim", "revision"), "unknown race")
    conflict = 409 if race == "claim" else 412
    need(
        len(replies) == 2 and sorted(r["status"] for r in replies) == [200, conflict],
        "expected one success and one refusal",
    )
    winner = next(i for i, r in enumerate(replies) if r["status"] == 200)
    won, lost = step["parallel"][winner], step["parallel"][1 - winner]
    args = won["arguments"]
    if race == "revision":
        fields = {"title": "work a", "priority": 2, **args["body"]["value"]}
        target = args["target"]
        refusal = {"refuse": "revision-mismatch"}
    else:
        fields = {
            "assignee": "urn:demo:" + won["actor"],
            "leaseExpiresAt": {"$time": True},
        }
        target = args["issue"]
        refusal = {"failure": {"kind": "already-claimed"}}
    expected = {"value": {"id": target, "body": fields}}
    grade({**won, "expect": expected}, replies[winner], saved)
    grade({**lost, "expect": refusal}, replies[1 - winner], saved)
    grade({"get": target["id"], "expect": expected}, following, saved)
    if race == "revision":
        rev = replies[winner]["body"]["outcome"]["value"]["id"]["rev"]
        need(
            isinstance(rev, str) and rev and following["body"]["id"]["rev"] == rev,
            "winner revision mismatch",
        )


def check_claim_holder(steps, i, response):
    """Check the fixture principal at claim time and on an immediate live read."""
    step = steps[i]
    if "get" in step and i and "revision" not in step:
        claim = steps[i - 1]
    else:
        claim = step
    if claim.get("op") not in ("issue/claim", "issue/claim-next"):
        return
    if "value" not in claim["expect"]:
        return
    if "get" in step:
        # claim-next has no target argument. Use the fixture's expected winner.
        target = (
            claim["expect"]["value"]["id"]
            if claim["op"] == "issue/claim-next"
            else claim["arguments"]["issue"]
        )
        if step["get"] != target["id"]:
            return
        value = response["body"]
    else:
        value = response["body"]["outcome"]["value"]
    check(value, {"body": {"assignee": "urn:demo:" + claim["actor"]}}, "/value")


def check_release_receipt(steps, i, response):
    """Apply the fixture's explicit clearing expectations to the returned Issue."""
    step = steps[i]
    if step.get("op") not in (
        "issue/unclaim",
        "issue/defer",
        "issue/close",
        "issue/reopen",
    ):
        return
    if "value" not in step["expect"] or i + 1 == len(steps):
        return
    read = steps[i + 1]
    if (
        read.get("get") != step["arguments"]["issue"]["id"]
        or "revision" in read
        or read["actor"] != step["actor"]
    ):
        return
    expected = read["expect"].get("value", {}).get("body", {})
    fields = (
        "assignee",
        "leaseExpiresAt",
        "heartbeatAt",
        "leaseGrantedNode",
        "closedAt",
    )
    clears = {
        key: rule
        for key, rule in expected.items()
        if key in fields and rule in ({"$clear": True}, {"$absent": True})
    }
    if clears:
        check(response["body"]["outcome"]["value"], {"body": clears}, "/value")


def evaluate(case, responses):
    errors = []
    saved = {}
    if len(case["steps"]) != len(responses):
        errors.append(
            f"wrong step count: received {len(responses)} of {len(case['steps'])}"
        )
    for i, (step, res) in enumerate(zip(case["steps"], responses, strict=False)):
        label = step.get("op", "GET")
        try:
            if "parallel" in step:
                if step["expect"]["race"] != "one-edge":
                    single_winner(step, res, responses[i + 1], saved)
                    continue
                label = "one-edge race"
                need(
                    len(res) == 2 and sorted(x["status"] for x in res) == [200, 409],
                    "race must produce one winner and one refusal",
                )
                for j, (attempt, out) in enumerate(
                    zip(step["parallel"], res, strict=True)
                ):
                    label = f"{attempt['op']} attempt {j + 1}"
                    args = attempt["arguments"]
                    deps = {
                        "$set": [{"kind": "blocks", "target": args["target"]}]
                        if out["status"] == 200
                        else []
                    }
                    expect = (
                        {
                            "value": {
                                "id": args["source"],
                                "body": {"dependencies": deps},
                            }
                        }
                        if out["status"] == 200
                        else {
                            "failure": {
                                "kind": "would-cycle",
                                "source": args["source"],
                                "blocker": args["target"],
                                "blockerIsAncestor": {"$bool": True},
                            }
                        }
                    )
                    grade({**attempt, "expect": expect}, out, saved)
                    check(
                        responses[i + 1 + j]["body"],
                        {"id": args["source"], "body": {"dependencies": deps}},
                    )
            else:
                grade(step, res, saved)
                check_claim_holder(case["steps"], i, res)
                check_release_receipt(case["steps"], i, res)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
            errors.append(f"{i + 1} {label}: {exc}")
    return errors


def loads(data):
    def unique(pairs):
        need(len(dict(pairs)) == len(pairs), "duplicate JSON key")
        return dict(pairs)

    value = json.loads(data, object_pairs_hook=unique)
    json.dumps(value, allow_nan=False)
    return value
