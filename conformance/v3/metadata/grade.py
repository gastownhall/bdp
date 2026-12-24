"""Grade wire captures, without loading client or service implementation code."""

import json

from corpus import CALL, MEDIA, PREFIX, TRACE, dumps


def require(cond, why):
    if not cond:
        raise ValueError(why)


def decode(text):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON key")
        return obj

    obj = json.loads(text, object_pairs_hook=unique)
    dumps(obj)
    return obj


def equal(actual, expected, label):
    # JSON boolean false and number 0 are distinct even though Python equates them.
    require(
        json.dumps(actual, sort_keys=True, allow_nan=False)
        == json.dumps(expected, sort_keys=True, allow_nan=False),
        label,
    )


def metadata(headers):
    result = {}
    for name, value in headers:
        name = name.lower()
        if not name.startswith(PREFIX.lower()):
            continue
        key = name[len(PREFIX) :]
        require(key not in result and value.isascii(), "duplicate or non-ASCII field")
        item = decode(value)
        require(not isinstance(item, (list, dict)), "non-scalar field")
        result[key] = item
    return result


def client(row, obs):
    want = row["expect"]
    events = obs["events"]
    declarations = row["input"]["fixture"]["requestMetadata"]
    declared = {p["name"] for p in declarations}
    targets = []
    for i, event in enumerate(events):
        # The last request is the user target. An earlier GET to that
        # same path is still internal discovery and must be metadata-free.
        if (
            want["action"] == "send"
            and i == len(events) - 1
            and event["path"] == want["path"]
        ):
            targets.append(event)
            continue
        if event["method"] == "GET" and event["path"] in (
            "",
            "sys/capabilities",
            "-/operations",
            "-/types",
        ):
            require(
                not metadata(event["headers"]) and not event["body"],
                "metadata leaked into bootstrap",
            )
            accepts = [v for k, v in event["headers"] if k.lower() == "accept"]
            require(accepts == [MEDIA["json"]], "discovery must request JSON")
        else:
            targets.append(event)
    if want["action"] == "reject":
        require(
            not targets and obs["exit"] > 0, "reject locally before the target request"
        )
        return
    require(obs["exit"] == 0, "unexpected client refusal")
    require(
        any(r["path"] == "sys/capabilities" for r in events),
        "fresh client missed capabilities",
    )
    if want["action"] == "help":
        require(
            not targets
            and all(x in obs["help"] for x in want["contains"])
            and not any(x in obs["help"] for x in want["absent"]),
            "help flags, about or defaults",
        )
        return
    require(len(targets) == 1, "expected one target")
    req = targets[0]
    m = want["metadata"]
    require(req["path"] == want["path"], "wrong operation ID")
    equal(
        metadata(req["headers"]),
        {k.lower(): v for k, v in m.items() if k in declared},
        "declared metadata headers",
    )
    if want["mode"] is not None:
        equal(
            [v for k, v in req["headers"] if k.lower() == "accept"],
            [MEDIA[want["mode"]]],
            "Accept",
        )
    if want["path"] != CALL:
        require(req["method"] == "GET" and not req["body"], "expected bodyless GET")
    else:
        require(req["method"] == "POST", "expected Call")
        equal(
            [
                v.split(";")[0].strip().lower()
                for k, v in req["headers"]
                if k.lower() == "content-type"
            ],
            [MEDIA["json"]],
            "request media",
        )
        doc = decode(req["body"])
        equal(doc["arguments"], want["arguments"], "operation arguments")
        equal(doc.get("metadata", {}), m, "Request.metadata")


def terminal(mode, obs):
    raw = obs["body"]
    if mode == "json":
        return decode(raw)
    require(obs["complete"] is True, "incomplete transport")
    if mode == "jsonl":
        *lines, tail = raw.split("\n")
        require(tail, "no unterminated Reply")
        require(lines, "missing opening")
        start = decode(lines[0])
        items = [decode(line) for line in lines[1:]]
        reply = decode(tail)
    else:
        text = raw.replace("\r\n", "\n").replace("\r", "\n")
        require(text.endswith("\n\n"), "incomplete event")
        items = []
        reply = None
        start = None
        for block in text.split("\n\n"):
            fields = [s.partition(":") for s in block.split("\n")]
            data = [v.removeprefix(" ") for k, _, v in fields if k == "data"]
            if not data:
                continue
            require(reply is None, "data after settlement")
            kind = next(
                (v.removeprefix(" ") for k, _, v in reversed(fields) if k == "event"),
                "message",
            )
            obj = decode("\n".join(data))
            if start is None:
                require(
                    kind == "start" and isinstance(obj, dict), "expected opening event"
                )
                start = obj
            elif kind == "reply":
                reply = obj
            else:
                require(kind == "message", "unexpected event name")
                items.append(obj)
        require(reply is not None, "missing reply event")
    equal(
        start,
        {
            "callId": reply["callId"],
            "cause": reply["cause"],
            "outcome": {"kind": "success", "value": None},
        },
        "sequence opening",
    )
    equal(items, [17, 23], "stream items")
    return reply


def service(row, obs):
    require(len(obs) == len(row["expect"]), "step count")
    original = None
    for i, (step, want, got) in enumerate(
        zip(row["input"]["steps"], row["expect"], obs)
    ):
        label = f"step {i + 1}"
        for key in ("status", "effects", "dispatch"):
            if want[key] is not None:
                equal(got[key], want[key], label + " " + key)
        kind = want["outcome"]
        if kind == "problem":
            doc = decode(got["body"])
            require(
                got["media"] == "application/problem+json"
                and doc.get("status") == got["status"]
                and isinstance(doc.get("code"), str)
                and doc.get("type") == "tag:bdp.dev,2026:problem/" + doc["code"]
                and "title" in doc
                and "retry" in doc
                and "outcome" not in doc
                and "callId" not in doc,
                "expected bare Problem",
            )
            code = {
                400: "invalid-parameter",
                403: "forbidden",
                501: "capability-not-supported",
                503: "committed-result-unavailable",
            }.get(got["status"])
            if code:
                equal(doc["code"], code, "Problem code")
                hint = "after-state-change" if code == "forbidden" else "never"
                equal(doc["retry"], hint, "Problem retry hint")
            continue
        mode = want["mode"]
        equal(got["media"], MEDIA[mode], "response media")
        if want["dispatch"]:
            equal(got["effective"], want["metadata"], "effective metadata")
            equal(got["arguments"], want["arguments"], "effective arguments")
        if kind == "read":
            equal(metadata(got["headers"]), {"traceid": "t1"}, "GET reply metadata")
            if row["input"]["fixture"].get("emptyReadOnly"):
                doc = decode(got["body"])
                if step["request"]["path"] == "sys/capabilities":
                    require(
                        isinstance(doc, dict) and isinstance(doc.get("body"), dict),
                        "missing capabilities",
                    )
                    basis = doc["body"].get("basis", {})
                    for key in ("show", "list", "types", "operations"):
                        require(
                            isinstance(basis.get(key), dict), "missing basis." + key
                        )
                else:
                    equal(doc, [], "empty inventory")
            require(got["representationUnchanged"] is True, "GET body changed")
            continue
        reply = terminal(mode, got)
        require(
            isinstance(reply.get("callId"), str)
            and isinstance(reply.get("cause"), str),
            "Reply correlation",
        )
        equal(reply["metadata"], TRACE, "Reply.metadata")
        # The document is authoritative even if a service adds response headers.
        outcome = reply["outcome"]
        equal(outcome["kind"], kind, "settlement")
        if kind == "success":
            equal(
                outcome["value"], [17, 23] if mode == "json" else None, "success value"
            )
        elif kind == "fault":
            equal(outcome["problem"]["status"], 400, "fault status")
        elif kind == "failure":
            equal(outcome["error"], "declined", "failure")
        if step.get("replay"):
            if step.get("recovery") == "full":
                # Both legs independently checked item order and the format-specific
                # success value above. Compare the rest of the original Reply exactly.
                expected = dict(
                    original, outcome=dict(original["outcome"], value=outcome["value"])
                )
                equal(reply, expected, "format switch changed original Reply")
            else:
                equal(reply, original, "replay changed original Reply")
        elif original is None:
            original = reply


def grade(row, obs):
    lane = row["input"]["lane"]
    if lane == "client":
        client(row, obs)
    elif lane == "service":
        service(row, obs)
    elif lane == "install":
        equal(obs["accepted"], row["expect"], "installation")
    else:
        equal(obs["first"], row["expect"]["first"], "initial context")
        equal(obs["second"], row["expect"]["second"], "cross-context leakage")
        require(
            obs["oldFlag"] == "reject"
            and obs["oldTargets"] == 0
            and obs["refreshed"] is True,
            "stale flags or capabilities",
        )
