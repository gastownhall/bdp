"""Optional live adapter. Start a private Beads and Dolt pair, never use an existing URL."""

import http.client
import json
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from enum import StrEnum
from pathlib import Path
from threading import Barrier
from urllib.parse import quote, urlencode

from grade import loads, need


def handle_termination():
    """Unwind disposable contexts on CI termination as on Ctrl-C."""

    def stop(signum, frame):
        signal.signal(signum, signal.SIG_IGN)
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop)


class Intrinsic(StrEnum):
    """Only explicit intrinsic reads use a raw fence. Keep trace strings stable."""

    ROOT = ""
    CAPABILITIES = "-/capabilities"
    OPERATIONS = "-/operations"
    TYPES = "-/types"


def connect_http(port, *, mount="/"):
    def request(path, args=None, *, revision=None, media_headers=None, call_query=None, **context):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            if isinstance(path, Intrinsic):
                need(args is None and revision is None, "expected an inventory GET")
                route = "/" + path.value
            else:
                # quote() always leaves hyphens alone, even with safe="".
                route = "/" + "/".join(
                    "%2D" if segment == "-" else quote(segment, safe="")
                    for segment in path.split("/")
                )
            if revision is not None:
                need(
                    args is None and isinstance(revision, str) and revision,
                    "invalid revision GET",
                )
                route += "?revision=" + quote(revision, safe="")
            if args is not None:
                route += "/-/call"
            if call_query is not None:
                need(args is not None, "expected Call for query controls")
                route += "?" + urlencode([tuple(pair) for pair in call_query])
            conn.request(
                "GET" if args is None else "POST",
                mount + route[1:],
                None
                if args is None
                else json.dumps({"arguments": args, **context}).encode(),
                {"Accept": "application/json", "Content-Type": "application/json"}
                if media_headers is None
                else media_headers,
            )
            r = conn.getresponse()
            return {
                "status": r.status,
                "media": r.headers.get_content_type(),
                "body": loads(r.read()),
            }
        finally:
            conn.close()

    request.root = f"http://127.0.0.1:{port}{mount}"
    return request


def concurrent_calls(request, attempts, context=None):
    """Synchronize the two starts and preserve order for owner readbacks."""
    need(len(attempts) == 2, "expected two competing requests")
    barrier = Barrier(2)

    def attempt(step):
        extra = context(step) if context else {}
        barrier.wait(timeout=5)
        return request("sys/packages/" + step["op"], step["arguments"], **extra)

    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(attempt, attempts))


def execute(port, rows, *, context=None):
    request = connect_http(port)
    ops = request(Intrinsic.OPERATIONS)
    need(ops["status"] == 200, "operation discovery failed")
    installed = {op["id"]["id"] for op in ops["body"]}
    report = {"operations": sorted(installed), "observations": {}, "skipped": {}}
    # The installed signature is observable even without a generic write fixture.
    update = "sys/packages/core/update"
    if update in installed and any("upsert" in c["requires"] for c in rows):
        report["updateDescriptor"] = request(update)
    unversioned = False
    retirement = any(c["requires"] == ["reusable-retirement"] for c in rows)
    if retirement or any(c["requires"] == ["unversioned"] for c in rows):
        cap = request("sys/capabilities")
        if retirement:
            from retirement import require_scope

            require_scope(cap)
        need(cap["status"] == 200, "capabilities discovery failed")
        unversioned = cap["body"]["body"]["scope"]["revisionModel"] == "unversioned"
        report["capabilities"] = cap
    for c in rows:
        missing = sorted(
            {
                "sys/packages/" + s["op"]
                for step in c["steps"]
                for s in step.get("parallel", [step])
                if "op" in s
            }
            - installed
        )
        required = (
            [] if unversioned and c["requires"] == ["unversioned"] else c["requires"]
        )
        if retirement and required == ["reusable-retirement"]:
            required = []
        if missing or required:
            report["skipped"][c["id"]] = missing + required
            continue
        answers = []
        for s in c["steps"]:
            if "parallel" in s:
                answers.append(concurrent_calls(request, s["parallel"], context))
            elif "get" in s:
                answers.append(request(s["get"]))
            else:
                extra = context(s) if context else {}
                answers.append(
                    request("sys/packages/" + s["op"], s["arguments"], **extra)
                )
        report["observations"][c["id"]] = answers
    return report


def live(binary, rows, *, context=None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.five import disposable

    with disposable(str(binary.resolve()), issue_snapshot=True) as (_, _, env, port):
        return {
            **execute(port, rows, context=context),
            "snapshotSha256": env.get("BD_EXPERIMENTAL_GENERIC_SHA256"),
        }


# Only these workflow cases need neither a clock, multiple principals nor a
# privileged action. Use one provisioned workspace per case. Never filter
# the response to make a shared inventory look empty.
QUEUE_OPS = {
    "issue/ready",
    "issue/ready-count",
    "issue/blocked",
    "issue/blocking-annotations",
}
QUEUE_SETUP = {"core/create", "issue/dep/add"}


def queue_case(case):
    ops = {s.get("op") for s in case["steps"] if "get" not in s}
    return (
        case["requires"] == ["workflow"]
        and bool(ops & QUEUE_OPS)
        and ops <= QUEUE_OPS | QUEUE_SETUP
        and all(s.get("actor") == "alice" and "clock" not in s for s in case["steps"])
    )


def queues(binary, rows):
    """Capture isolated anonymous queue reads without granting workflow credit elsewhere."""
    result = {"observations": {}, "skipped": {}}
    for case in rows:
        name = case["id"]
        if not queue_case(case):
            result["skipped"][name] = ["outside isolated queue profile"]
            continue
        # The fixture supplies workflow support only for these read paths.
        current = live(binary, [dict(case, requires=[])])
        for key in ("operations", "snapshotSha256"):
            need(
                result.setdefault(key, current[key]) == current[key],
                "queue installation changed",
            )
        result["observations"].update(current["observations"])
        result["skipped"].update(current["skipped"])
    need("operations" in result, "no queue fixtures selected")
    return result


def metadata_case(case):
    operation = "issue/metadata/compare-and-set"
    ops = {s.get("op") for s in case["steps"] if "get" not in s}
    return (
        case["requires"] == ["workflow"]
        and ops == {"core/create", operation}
        and all(s.get("actor") == "alice" and "clock" not in s for s in case["steps"])
    )


def metadata(binary, rows):
    """Use one fresh store for independent, exact-ID metadata fixtures."""
    selected = [dict(c, requires=[]) for c in rows if metadata_case(c)]
    need(selected, "no metadata fixtures selected")
    result = live(binary, selected)
    for c in rows:
        if not metadata_case(c):
            result["skipped"][c["id"]] = ["outside metadata profile"]
    return result


# Only exact-ID operations can share a fresh workspace. Global selectors,
# binding probes and any new operations get their own empty inventory.
LOCAL_WORKFLOW = QUEUE_SETUP | {
    "core/update",
    "issue/dep/remove",
    "issue/claim",
    "issue/unclaim",
    "issue/heartbeat",
    "issue/defer",
    "issue/close",
    "issue/reopen",
    "issue/blocking-annotations",
}


def workflow_groups(rows):
    shared, isolated, skipped = [], [], {}
    needs_control = any(c["id"] == "closed-owner" for c in rows)
    for c in rows:
        name = c["id"]
        needs = set(c["requires"])
        control = needs_control and name == "closed-free" and not needs
        if not control and (
            "workflow" not in needs
            or needs - {"workflow", "two-actors", "empty"}
            or queue_case(c)
            or metadata_case(c)
        ):
            skipped[name] = ["outside asserted workflow profile"]
            continue
        calls = [s for step in c["steps"] for s in step.get("parallel", [step])]
        # bind-unclaim-force deliberately sends an undeclared argument.
        if any(
            s.get("arguments", {}).get("force") and name != "bind-unclaim-force"
            for s in calls
        ):
            skipped[name] = ["requires authorized force"]
            continue
        for s in calls:
            need(
                set(s)
                <= {
                    "op",
                    "arguments",
                    "actor",
                    "get",
                    "expect",
                    "save",
                    "same",
                    "compareClosedAt",
                },
                f"unsupported workflow step in {name}",
            )
        selected = dict(c, requires=[])
        if (
            "empty" in needs
            or c["rule"] == "call-input"
            or any(s["op"] not in LOCAL_WORKFLOW for s in calls if "op" in s)
        ):
            isolated.append([selected])
        else:
            shared.append(selected)
    return ([shared] if shared else []) + isolated, skipped


def asserted_actor(step):
    return {"provenance": {"principals": [{"id": "urn:demo:" + step["actor"]}]}}


def workflows(binary, rows):
    groups, skipped = workflow_groups(rows)
    need(groups, "no workflow fixtures selected")
    result = {"observations": {}, "skipped": skipped}
    for group in groups:
        current = live(binary, group, context=asserted_actor)
        for key in ("operations", "snapshotSha256"):
            need(
                result.setdefault(key, current[key]) == current[key],
                "workflow installation changed",
            )
        result["observations"].update(current["observations"])
        result["skipped"].update(current["skipped"])
    return result
