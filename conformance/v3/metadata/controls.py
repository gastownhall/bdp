"""Construct and mutate synthetic observations to exercise the grader only."""

from copy import deepcopy

from corpus import CALL, MEDIA, PREFIX, TRACE, dumps, target
from grade import grade, require
from peer import frames, problem, reply


def example(row):
    lane = row["input"]["lane"]
    want = row["expect"]
    if lane == "install":
        return {"accepted": want}
    if lane == "session":
        return dict(want, oldTargets=0, refreshed=True)
    if lane == "client":
        events = [target("sys/capabilities", accept=MEDIA["json"])]
        if want["action"] == "send":
            m = want["metadata"]
            names = {p["name"] for p in row["input"]["fixture"]["requestMetadata"]}
            fields = [(PREFIX + k, dumps(v)) for k, v in m.items() if k in names]
            events.append(
                target(
                    want["path"],
                    m,
                    want["arguments"],
                    fields,
                    MEDIA[want["mode"] or "json"],
                )
            )
        return {
            "events": events,
            "exit": int(want["action"] == "reject"),
            "help": " ".join(want.get("contains", [])),
        }
    result = []
    for step in want:
        status = step["status"] or 200
        mode = step["mode"]
        kind = step["outcome"]
        obs = {
            "status": status,
            "dispatch": step["dispatch"],
            "effects": step["effects"],
            "effective": step.get("metadata"),
            "arguments": step.get("arguments"),
            "headers": [],
            "media": MEDIA[mode],
            "complete": True,
        }
        if kind == "problem":
            obs.update(media="application/problem+json", body=dumps(problem(status)))
        elif kind == "read":
            if row["input"]["fixture"].get("emptyReadOnly"):
                basis = {k: {} for k in ("show", "list", "types", "operations")}
                obs["body"] = dumps({"body": {"basis": basis}} if not result else [])
            obs.update(
                headers=[("bdp-meta-traceid", '"t1"')], representationUnchanged=True
            )
        else:
            obs.update(body=frames(mode, reply(kind, mode)))
        result.append(obs)
    return deepcopy(result)


def mutations(row, obs):
    lane = row["input"]["lane"]
    if lane == "install":
        yield {"accepted": not obs["accepted"]}
    elif lane == "session":
        yield dict(obs, refreshed=False)
        yield dict(obs, second=obs["first"])
    elif lane == "client":
        yield dict(obs, exit=int(not obs["exit"]))
        yield dict(obs, events=obs["events"] + [target(CALL)])
        if row["expect"]["action"] == "send":
            # cli-command-round-trips permits discovery but forbids
            # preparatory reads and extra hydration around a single target.
            for index in (-1, len(obs["events"])):
                extra = deepcopy(obs)
                extra["events"].insert(index, target("issues/42", accept=MEDIA["json"]))
                yield extra
            altered = deepcopy(obs)
            altered["events"][-1]["headers"].append(("BDP-Meta-outputMode", '"json"'))
            yield altered
            if row["id"].startswith("client.direct-"):
                leaked = deepcopy(obs)
                leaked["events"].insert(-1, deepcopy(leaked["events"][-1]))
                yield leaked
                stripped = deepcopy(obs)
                stripped["events"][-1]["headers"] = [("Accept", MEDIA["json"])]
                yield stripped
            if row["expect"]["mode"]:
                stripped = deepcopy(obs)
                last = stripped["events"][-1]
                last["headers"] = [(k, v) for k, v in last["headers"] if k != "Accept"]
                yield stripped
            if row["expect"]["path"] == CALL:
                altered = deepcopy(obs)
                last = altered["events"][-1]
                last["body"] = dumps(
                    {
                        "arguments": row["expect"]["arguments"],
                        "metadata": dict(row["expect"]["metadata"], outputMode="json"),
                    }
                )
                yield altered
                altered = deepcopy(obs)
                altered["events"][-1]["body"] = dumps({"arguments": {"limit": 99}})
                yield altered
    else:
        for i, step in enumerate(row["expect"]):
            if row["input"]["fixture"].get("emptyReadOnly"):
                for value in ("{}", "null", "[1]"):
                    bad = deepcopy(obs)
                    bad[i]["body"] = value
                    yield bad
            if step["outcome"] == "canceled":
                bad = deepcopy(obs)
                bad[i]["status"] = 409
                yield bad
            for field in ("effects", "dispatch"):
                bad = deepcopy(obs)
                bad[i][field] += 1
                yield bad
            bad = deepcopy(obs)
            item = bad[i]
            if step["outcome"] == "read":
                item["headers"] = []
            elif step["outcome"] == "problem":
                item["body"] = dumps({"outcome": {"kind": "fault"}})
            else:
                item["body"] = item["body"].replace(dumps(TRACE), "{}")
            yield bad
            if step["mode"] in ("jsonl", "sse"):
                bad = deepcopy(obs)
                bad[i]["body"] = bad[i]["body"].replace(
                    '"cause":"c"', '"cause":"different"', 1
                )
                yield bad
                bad = deepcopy(obs)
                bad[i]["complete"] = False
                yield bad
                bad = deepcopy(obs)
                bad[i]["body"] += "\n" if step["mode"] == "jsonl" else "data: 8\n\n"
                yield bad
            if row["id"] == "service.explicit":
                bad = deepcopy(obs)
                bad[i]["effective"]["trace"] = 0
                yield bad
            if row["id"].startswith("service.advisory-"):
                if step["status"] == 503:
                    bad = deepcopy(obs)
                    bad[i]["body"] = bad[i]["body"].replace(
                        "committed-result-unavailable", "other"
                    )
                    yield bad
                    bad = deepcopy(obs)
                    bad[i]["body"] = dumps(reply("success", "json"))
                    yield bad
                else:
                    bad = deepcopy(obs)
                    bad[i]["body"] = bad[i]["body"].replace("17", "23")
                    yield bad
                    if step["mode"] != "json":
                        bad = deepcopy(obs)
                        bad[i]["body"] = bad[i]["body"].replace(
                            '"value":null', '"value":[17,23]'
                        )
                        yield bad
                if i == 1 and step["status"] == 200:
                    bad = deepcopy(obs)
                    bad[i]["body"] = bad[i]["body"].replace(
                        '"callId":"c1"', '"callId":"c2"'
                    )
                    yield bad
                continue
            if row["input"]["steps"][i].get("replay"):
                bad = deepcopy(obs)
                bad[i]["body"] = bad[i]["body"].replace('"c1"', '"other"')
                yield bad


def check(rows):
    count = 0
    for row in rows:
        good = example(row)
        grade(row, good)
        for bad in mutations(row, good):
            try:
                grade(row, bad)
            except ValueError:
                count += 1
            else:
                require(False, "escaped mutation " + row["id"])
    return {"accepted": len(rows), "rejectedMutants": count}
