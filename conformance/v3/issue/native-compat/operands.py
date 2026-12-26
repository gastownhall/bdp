"""Compare normalized public-safe observations for #1267. No network access."""

import json
import sys


# Each pair starts on independent copies of the same fixture.
CASES = {
    "cycles": "dep cycles",
    "tracks": "dep cycles --include-tracks",
    "blocks": "dep demo-a --blocks demo-b",
    "add": "dep add demo-b demo-a",
    "remove": "dep rm demo-b demo-a",
    "relate": "dep relate demo-a demo-b",
    "unrelate": "dep unrelate demo-a demo-b",
    "close": "close demo-a demo-b --reason first --reason second",
    "guard": "close demo-a --if-revision stale",
    "partial": "close demo-a demo-b",
}
# Reference parsing is checked independently of native revision support.
REFS = {
    "pins": ("show demo-a@r1 demo-b demo-a@r1", [
        ["GET", "demo-a", "r1"], ["GET", "demo-b", None], ["GET", "demo-a", "r1"]
    ]),
    "suffix": ("show demo-a@r1@x", [["GET", "demo-a", "r1@x"]]),
    "pinned-write": ("delete demo-a@r1", []),
    "reserved": ("call actions/a@b", []),
}
A, B = "demo-a", "demo-b"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(left, right):
    # In Python, True == 1. Preserve the JSON type distinction.
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def check_pair(name, pair):
    native, projected = pair["native"], pair["projected"]
    argv = CASES[name].split() + ["--json"]
    require(native["argv"] == projected["argv"] == argv, "argv changed")
    require(exact(native["before"], projected["before"]), "different fixtures")
    for side in (native, projected):
        for snapshot in (side["before"], side["after"]):
            for issue in (A, B):
                row = snapshot[issue]
                require(type(row["ready"]) is bool and isinstance(row["edges"], list)
                        and isinstance(row["status"], str), "invalid endpoint")
        require(type(side["exit"]) is int and isinstance(side["commits"], list),
                "invalid exit or commits")
    if name not in ("partial", "tracks", "guard"):
        require(native["exit"] == 0, "native control failed")
    if name == "partial":
        # Native bd closes the eligible Issue and reports the blocked one.
        # Two clients agreeing on an incorrect exit do not establish parity.
        require(native["exit"] == 1, "partial close must retain native exit 1")
    before, after = native["before"], native["after"]
    if name == "guard":
        require(native["exit"] != 0 and exact(before, after) and native["commits"] == [],
                "stale guard must refuse without effects")
    elif name in ("cycles", "tracks"):
        require(exact(before, after) and native["commits"] == [], "read mutated state")
        require(before[A]["edges"] == [["tracks", B]] and before[B]["edges"] == [["blocks", A]]
                and native["cycles"] == ([] if name == "cycles" else [[A, B]]),
                "missing tracks discriminator")
    else:
        changed = sorted(i for i in (A, B) if not exact(before[i], after[i]))
        require(changed and sorted(i for group in native["commits"] for i in group) == changed,
                "missing commit evidence")
        if name in ("close", "partial"):
            require(native["commits"] == [changed], "split batch")
            require(changed == ([A] if name == "partial" else [A, B]), "wrong survivors")
            require(all(before[i]["status"] == "open" and after[i]["status"] == "closed"
                        for i in changed), "missing close")
        elif name in ("relate", "unrelate"):
            for src, dst in ((A, B), (B, A)):
                edge = [["relates-to", dst]]
                old, new = ([], edge) if name == "relate" else (edge, [])
                require(before[src]["edges"] == old and after[src]["edges"] == new
                        and before[src]["ready"] == after[src]["ready"], "reciprocal edge")
        else:
            free, blocked = (after, before) if name == "remove" else (before, after)
            require(free[B]["edges"] == [] and free[B]["ready"]
                    and blocked[B]["edges"] == [["blocks", A]] and not blocked[B]["ready"]
                    and free[A]["ready"] and blocked[A]["ready"]
                    and free[A]["edges"] == blocked[A]["edges"] == [], "blocks direction")
    requests = projected["requests"]
    if projected.get("unavailable") is True:
        require(projected["exit"] != 0 and requests == [] and projected["commits"] == []
                and exact(before, projected["after"]), "unsafe refusal")
        return "unavailable"
    require(isinstance(requests, list) and requests == [pair["expected_request"]] and isinstance(requests[0], dict)
            and requests[0].get("method") in ("GET", "POST") and isinstance(requests[0].get("id"), str) and requests[0]["id"]
            and isinstance(requests[0].get("arguments"), dict), "address or arguments")
    if name not in ("cycles", "tracks"):
        require(requests[0]["method"] == "POST", "unsafe write method")
    if name in ("cycles", "tracks"):
        require(projected["cycles"] == native["cycles"], "different cycles")
    for key in ("exit", "json", "after", "commits"):
        require(exact(native[key], projected[key]), f"different {key}")
    return "match"


def grade(rows):
    require(set(rows) == CASES.keys() | REFS.keys(), "incomplete case set")
    results = {name: check_pair(name, rows[name]) for name in CASES}
    require(exact(rows["cycles"]["native"]["before"], rows["tracks"]["native"]["before"]),
            "cycles fixture changed")
    for name, (command, requests) in REFS.items():
        row = rows[name]
        require(row["argv"] == command.split() and row["requests"] == requests,
                f"{name} reference conversion")
        require(type(row["exit"]) is int and row["exit"] == (0 if requests else 1)
                and row["commits"] == [] and exact(row["before"], row["after"]),
                f"{name} effects or exit")
        results[name] = "reference control"
    return results


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as stream:
        result = grade(json.load(stream))
    print(json.dumps(result, indent=2))
    sys.exit(int("unavailable" in result.values()))
