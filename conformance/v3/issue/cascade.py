"""Opt-in guarded retirement of one Task and two Annotation Labels."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from threading import Barrier

from beads import Intrinsic, handle_termination
from computed_guards import run_profile
from grade import check, grade, need
from graph_profile import read, resolve
from label_lifecycle import authorities
from release_guard import same
from run import report

MEMBERS = {
    "core/create": "create",
    "annotation/label/add": "addLabels",
    "core/delete": "delete",
}
TASK = "demo-cascade"
CREATE = {
    "type": "issue/Task",
    "requestedId": {"kind": "exact", "value": TASK},
    "body": {"title": "Original", "priority": 2, "status": "open"},
}


def cases():
    yield {
        "id": "guarded-label-cascade",
        "rule": "write-delete",
        "requires": ["annotation-retirement", "write-preview", "write-atomic"],
        "profiles": {
            "permanent": {
                "guard": "ifRevision",
                "missing": 410,
                "pins": "creation order",
            },
            "reusable": {"guard": "precondition", "missing": 404, "pins": "none"},
        },
        "steps": [
            {"op": "core/create", "arguments": CREATE},
            {
                "op": "annotation/label/add",
                "arguments": {"refs": [{"id": TASK}], "labels": ["seed"]},
            },
            {
                "op": "core/delete",
                "dryRun": True,
                "cascade": False,
                "expect": [TASK, "seed"],
            },
            {
                "op": "core/delete",
                "dryRun": False,
                "cascade": False,
                "expect": "referential-integrity",
            },
            {
                "op": "annotation/label/add",
                "arguments": {"refs": [{"id": TASK}], "labels": ["late"]},
            },
            {
                "op": "core/delete",
                "dryRun": False,
                "cascade": True,
                "contenders": 2,
                "expect": [TASK, "seed", "late"],
            },
            {"op": "core/create", "arguments": CREATE, "expect": "scope-dependent"},
        ],
    }


def preflight(capabilities, inventory, point):
    scope = read(capabilities, "capabilities")["body"]["scope"]
    profile = (scope["idModel"], scope["revisionModel"])
    need(
        profile in (("permanent", "versioned"), ("reusable", "unversioned")),
        "unsupported ID profile",
    )
    versioned = profile[0] == "permanent"
    paths = resolve(inventory, point, MEMBERS)
    missing = sorted(MEMBERS.keys() - paths.keys())
    guard = "ifRevision" if versioned else "precondition"
    required = {
        "core/create": set(CREATE),
        "annotation/label/add": {"refs", "labels"},
        "core/delete": {"target", "cascade", "dryRun", guard},
    }
    descriptors = {r["id"]["id"]: r["body"] for r in inventory["body"]}
    for op, path in paths.items():
        body = descriptors[path]
        names = [p["name"] for p in body["signature"]["parameters"]]
        need(
            len(set(names)) == len(names) and required[op] <= set(names),
            f"invalid signature for {op}",
        )
        if op == "core/delete":
            need(body.get("limitsFor") == "0.2.3", "unverified delete limits")
            limits = body.get("limits")
            need(limits is None or isinstance(limits, dict), "invalid delete limits")
            enabled = True if limits is None else limits.get(guard, True)
            need(type(enabled) is bool, "invalid guard limit")
            if not enabled:
                missing.append("delete " + guard + " disabled")
    return versioned, paths, missing


def affected(value, expected, dry, pinned):
    need(
        value["dryRun"] is dry and value["cascadeRequired"] is True,
        "wrong consent or preview",
    )
    refs = value["affected"]
    need(isinstance(refs, list) and len(refs) == len(expected), "wrong affected count")
    need({r["id"] for r in refs} == set(expected), "wrong affected IDs")
    for ref in refs:
        need(ref.get("scope") is None, "foreign affected ID")
        rev = ref.get("rev")
        if pinned:
            need(isinstance(rev, str) and rev, "missing tombstone pin")
        else:
            need(rev is None, "unexpected affected pin")
    return refs


def compete(request, pair):
    ready = Barrier(2)

    def attempt(item):
        path, args, options = item
        ready.wait(timeout=5)
        return request(path, args, **options)

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(attempt, pair))


def exercise(case, versioned, paths, exchange):
    """Generate the same exchanges from the recorded prefix during replay."""
    create, first, preview, deny, late, commit, recreate = case["steps"]
    profile = case["profiles"]["permanent" if versioned else "reusable"]
    ref = {"id": TASK}
    owners = authorities()
    task_type = dict(type="Task", authority=owners["issue"])
    label_type = dict(type="Label", authority=owners["annotation"])

    def call(step, key, args=None):
        options = {"idempotencyKey": "cascade-" + key} if versioned else {}
        return [paths[step["op"]], step["arguments"] if args is None else args, options]

    def success(step, response):
        grade({"op": step["op"], "expect": {"value": {"$present": True}}}, response, {})
        return response["body"]["outcome"]["value"]

    def current(key):
        return read(exchange([key, None, {}]), key)

    def add(step):
        (name,) = step["arguments"]["labels"]
        (label,) = success(step, exchange(call(step, name)))
        check(label, {**label_type, "body": {"name": name, "target": ref}})
        key = label["id"]["id"]
        need(
            isinstance(key, str) and key and key not in ids,
            "missing or repeated Label ID",
        )
        need(label["id"].get("scope") is None, "foreign Label")
        rev = label["id"].get("rev")
        if versioned:
            need(isinstance(rev, str) and rev, "missing Label revision")
        else:
            need(rev is None, "unexpected Label revision")
        need(not set(key.split("/")) & {"", ".", ".."}, "invalid Label path")
        need(same(current(key), label), "Label receipt differs from GET")
        ids.append(key)
        return label

    def deletion(step):
        return dict(target=ref, cascade=step["cascade"], dryRun=step["dryRun"], **guard)

    seed = success(create, exchange(call(create, "create")))
    check(
        seed,
        {
            **task_type,
            "id": ref,
            "body": {**CREATE["body"], "labels": [], "comments": []},
        },
    )
    need(same(seed, current(TASK)), "create receipt differs from GET")
    if versioned:
        rev = seed["id"]["rev"]
        need(isinstance(rev, str) and rev, "no initial revision")
        guard = {profile["guard"]: rev}
    else:
        guard = {
            profile["guard"]: [
                {
                    "kind": "compare",
                    "field": ["body", "title"],
                    "op": "eq",
                    "value": CREATE["body"]["title"],
                }
            ]
        }
    ids = [TASK]
    need(seed["id"].get("scope") is None, "foreign Task")
    if not versioned:
        need(seed["id"].get("rev") is None, "unexpected owner revision")
    mark = add(first)
    owner = current(TASK)
    check(owner, {"body": {"labels": [{"id": ids[1]}]}})
    expected = deepcopy(seed)
    expected["body"]["labels"] = owner["body"]["labels"]
    need(same(owner, expected), "label changed owner beyond its projection")
    for step, key in ((preview, "preview"), (deny, "deny")):
        response = exchange(call(step, key, deletion(step)))
        unchanged = [current(i) for i in ids]
        need(same(unchanged, [owner, mark]), f"{key} changed state")
        if step is preview:
            affected(success(step, response), ids, True, False)
        else:
            grade(
                {"op": step["op"], "expect": {"refuse": step["expect"]}}, response, {}
            )

    added = add(late)
    updated = current(TASK)
    labels = updated["body"]["labels"]
    need(
        len(labels) == 2 and {i["id"] for i in labels} == set(ids[1:]),
        "wrong owner projection",
    )
    expected["body"]["labels"] = labels
    need(same(updated, expected), "second label changed owner beyond its projection")
    pair = [call(commit, str(i), deletion(commit)) for i in range(commit["contenders"])]
    answers = exchange({"parallel": pair})
    need(len(answers) == 2, "incomplete race")
    need(sum(r["status"] == 200 for r in answers) == 1, "expected one delete winner")
    (winner,) = [r for r in answers if r["status"] == 200]
    (loser,) = [r for r in answers if r["status"] != 200]
    status = profile["missing"]
    code = "resource-erased" if versioned else "resource-not-found"
    need(loser["status"] == status, "incorrect loser status")
    grade({"op": commit["op"], "expect": {"refuse": code}}, loser, {})
    refs = affected(success(commit, winner), ids, False, versioned)

    def absent(key):
        reply = exchange([key, None, {}])
        grade({"get": key, "expect": {"missing": status}}, reply, {})
        need(reply["body"]["code"] == code, "wrong missing code")

    for key in ids:
        absent(key)
    if versioned:
        by_id = {item["id"]: item for item in refs}
        for key, live in zip(ids, (seed, mark, added), strict=True):
            item = by_id[key]
            need(item["rev"] != live["id"]["rev"], "reused a live revision")
            tomb = read(exchange([key, None, {"revision": item["rev"]}]), key)
            identity = task_type if key == TASK else label_type
            check(tomb, {**identity, "id": item, "retired": True, "body": None})
    result = exchange(call(recreate, "recreate"))
    if versioned:
        grade(
            {"op": recreate["op"], "expect": {"refuse": "identity-taken"}}, result, {}
        )
        for key in ids:
            absent(key)
    else:
        fresh = success(recreate, result)
        check(
            fresh,
            {
                **task_type,
                "id": ref,
                "body": {**CREATE["body"], "labels": [], "comments": []},
            },
        )
        need(fresh["id"].get("rev") is None, "unexpected recreated pin")
        need(same(fresh, current(TASK)), "recreate differs from GET")
        for key in ids[1:]:
            absent(key)


def trial(case, versioned, paths, records, request=None):
    pos = 0

    def exchange(sent):
        nonlocal pos
        if request is not None:
            if isinstance(sent, dict):
                reply = compete(request, sent["parallel"])
            else:
                path, args, options = sent
                reply = request(path, args, **options)
            records.append([sent, reply])
        need(pos < len(records), "short trace")
        original, reply = records[pos]
        need(same(original, sent), "request drift")
        pos += 1
        return reply

    try:
        exercise(case, versioned, paths, exchange)
        need(pos == len(records), "extra exchanges")
    except (KeyError, TypeError, ValueError, IndexError, AttributeError) as error:
        return [f"exchange {pos}: {error}"]
    return []


def execute(request, rows):
    (case,) = rows
    caps = request("sys/capabilities")
    inventory = request(Intrinsic.OPERATIONS)
    points = {}

    def point(path):
        points[path] = request(path)
        return points[path]

    versioned, paths, missing = preflight(caps, inventory, point)
    observations, skipped = {}, {}
    if missing:
        skipped[case["id"]] = missing
    else:
        records = observations[case["id"]] = []
        trial(case, versioned, paths, records, request)
    return dict(
        capabilities=caps,
        inventory=inventory,
        points=points,
        observations=observations,
        skipped=skipped,
    )


def cascade_report(rows, data):
    (case,) = rows
    points = data["points"]
    versioned, paths, missing = preflight(
        data["capabilities"], data["inventory"], points.get
    )
    need(set(points) == set(paths.values()), "point inventory drift")
    need(
        data["skipped"] == ({case["id"]: missing} if missing else {}), "selection drift"
    )
    return report(
        rows, data, evaluator=lambda c, records: trial(c, versioned, paths, records)
    )


if __name__ == "__main__":
    handle_termination()
    raise SystemExit(run_profile(__doc__, cases, execute, cascade_report))
