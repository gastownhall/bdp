"""Optional live adapter. Start a private Beads and Dolt pair, never use an existing URL."""

import http.client
import json
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from urllib.parse import quote

from grade import loads, need


def handle_termination():
    """Unwind disposable contexts on CI termination as on Ctrl-C."""

    def stop(signum, frame):
        signal.signal(signum, signal.SIG_IGN)
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop)


def connect_http(port):
    def request(path, args=None, *, revision=None, **context):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        try:
            route = "/" + quote(path, safe="/")
            if revision is not None:
                need(
                    args is None and isinstance(revision, str) and revision,
                    "invalid revision GET",
                )
                route += "?revision=" + quote(revision, safe="")
            conn.request(
                "GET" if args is None else "POST",
                route + ("" if args is None else "/-/call"),
                None
                if args is None
                else json.dumps({"arguments": args, **context}).encode(),
                {"Accept": "application/json", "Content-Type": "application/json"},
            )
            r = conn.getresponse()
            return {
                "status": r.status,
                "media": r.headers.get_content_type(),
                "body": loads(r.read()),
            }
        finally:
            conn.close()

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


def execute(port, rows):
    request = connect_http(port)
    ops = request("-/operations")
    need(ops["status"] == 200, "operation discovery failed")
    installed = {op["id"]["id"] for op in ops["body"]}
    report = {"operations": sorted(installed), "observations": {}, "skipped": {}}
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
        if missing or c["requires"]:
            report["skipped"][c["id"]] = missing + c["requires"]
            continue
        answers = []
        for s in c["steps"]:
            if "parallel" in s:
                answers.append(concurrent_calls(request, s["parallel"]))
            elif "get" in s:
                answers.append(request(s["get"]))
            else:
                answers.append(request("sys/packages/" + s["op"], s["arguments"]))
        report["observations"][c["id"]] = answers
    return report


def live(binary, rows):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.five import disposable

    with disposable(str(binary.resolve()), issue_snapshot=True) as (_, _, env, port):
        return {
            **execute(port, rows),
            "snapshotSha256": env.get("BD_EXPERIMENTAL_GENERIC_SHA256"),
        }
