"""Reference exercises for optional Call tracing and recovery of accepted keys."""

import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path

from controls import check
from corpus import BASE, MEDIA, TRACE, cross_format, dumps, target
from grade import decode, equal, grade, require, terminal
from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ADVISORY = "23abaa657961ef6d1b178b4fb49cdce93382e2ceef06ccd0d10df5fbf534774b"
WINDOW = 168 * 3600


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source():
    directory = ROOT / "specs/generated/set1"
    manifest = (directory / "manifest.json").read_bytes()
    pin = (HERE.parent / "set1.sha256").read_text().strip()
    equal(digest(manifest), pin, "manifest")
    locked = json.loads(manifest)
    for path in (
        "specs/src/protocol.lumen.md",
        "specs/src/packages/core/wire.lumen.md",
    ):
        equal(digest((ROOT / path).read_bytes()), locked["sources"][path], path)
    schema = (directory / "set1.schema.json").read_bytes()
    equal(digest(schema), locked["sha256"]["set1.schema.json"], "public schema")
    defs = json.loads(schema)["$defs"]
    return pin, {
        kind: Draft202012Validator(
            {"$defs": defs, "$ref": "#/$defs/core." + kind},
            format_checker=FormatChecker(),
        )
        for kind in ("Capabilities", "Problem", "Reply", "ChangeEvent")
    }


@contextmanager
def peer(folder, trace=False, owner="original"):
    # Terminating the child also destroys its open connections and all in-memory state.
    with subprocess.Popen(
        [
            sys.executable,
            "-B",
            str(HERE / "retention_peer.py"),
            str(folder),
            dumps(trace),
            owner,
        ],
        cwd=folder,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            yield int(child.stdout.readline())
        finally:
            child.terminate()
            child.wait(timeout=10)


def settings(folder, **flags):
    (folder / "settings").write_text(dumps({"clock": 0, **flags}))


def counts(folder):
    uri = (folder / "ledger.db").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        return reader.execute(
            "SELECT (SELECT count(*) FROM dispatch), count(*)-1 FROM revisions"
        ).fetchone()


def current(folder):
    with closing(
        sqlite3.connect((folder / "ledger.db").as_uri() + "?mode=ro", uri=True)
    ) as reader:
        return reader.execute(
            "SELECT value FROM revisions ORDER BY rev DESC LIMIT 1"
        ).fetchone()[0]


def exchange(port, req):
    with closing(HTTPConnection("127.0.0.1", port, timeout=8)) as http:
        http.request(
            req["method"], "/" + req["path"], req["body"], dict(req["headers"])
        )
        with http.getresponse() as response:
            return {
                "status": response.status,
                "media": response.headers.get_content_type(),
                "epochs": response.headers.get_all("BDP-Change-Epoch", []),
                "body": response.read().decode(),
                "complete": True,
            }


def call(key, value, mode="json"):
    return target(
        metadata=BASE, arguments={"limit": value}, accept=MEDIA[mode], key=key
    )


def observe(folder, port, req):
    dispatch, effects = counts(folder)
    obs = exchange(port, req)
    new, total = counts(folder)
    obs.update(dispatch=new - dispatch, effects=total - effects)
    if new > dispatch:
        with closing(
            sqlite3.connect((folder / "ledger.db").as_uri() + "?mode=ro", uri=True)
        ) as reader:
            args, metadata = reader.execute(
                "SELECT arguments,effective FROM dispatch ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            obs.update(arguments=decode(args), effective=decode(metadata))
    return obs


def refuse(obs, status, code, schemas, *, pending=False):
    problem = decode(obs["body"])
    schemas["Problem"].validate(problem)
    equal(problem["type"], "tag:bdp.dev,2026:problem/" + code, "Problem URI")
    if status == 503:
        expected = "after-delay" if code == "temporarily-unavailable" or pending else "never"
        equal(problem["retry"], expected, "recovery hint")
        require(
            not schemas["Problem"].is_valid(dict(problem, code="unknown-code")),
            "Problem code vocabulary is open",
        )
    equal(
        [obs["status"], obs["media"], problem["status"], problem["code"]],
        [status, "application/problem+json", status, code],
        "bare refusal",
    )
    require(
        not {"callId", "outcome", "metadata"}.intersection(problem),
        "disclosed saved Reply",
    )
    equal([obs["dispatch"], obs["effects"]], [0, 0], "dispatched on refusal")


def lost_tail(port, req):
    with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as http:
        http.request("POST", "/" + req["path"], req["body"], dict(req["headers"]))
        with http.getresponse() as response:
            equal(response.status, 200, "opening status")
            opening = decode(response.readline().decode())
            equal(decode(response.readline().decode()), 17, "first item")
            require(response.length > 0, "expected a partial stream")
            return opening


def feed(port, schemas):
    response = exchange(port, target(path="-/changes", accept=MEDIA["jsonl"]))
    equal([response["status"], response["media"]], [200, MEDIA["jsonl"]], "changes")
    equal(response["epochs"], ["fixture-1"], "epoch on every changes response")
    raw = response["body"]
    require(not raw or raw.endswith("\n"), "truncated changes")
    events = [decode(line) for line in raw.splitlines()]
    for event in events:
        schemas["ChangeEvent"].validate(event)
        equal(event["epoch"], response["epochs"][0], "event epoch")
    ordinals = [row["ordinal"] for row in events]
    equal(ordinals, sorted(set(ordinals)), "event order")
    return events


def tracing(folder, trace, schemas):
    with peer(folder, trace) as port:
        response = exchange(port, target(path="-/capabilities", accept=MEDIA["json"]))
        equal([response["status"], response["media"]], [200, MEDIA["json"]], "capabilities")
        caps = decode(response["body"])
        schemas["Capabilities"].validate(caps)
        scope = caps["scope"]
        equal(
            [scope["revisionModel"], scope["idModel"], scope["provenance"]],
            ["versioned", "permanent", True],
            "versioned scope capabilities",
        )
        advertised = caps["intrinsics"]["changes"]
        equal(
            advertised,
            {"sse": False} if trace is None else {"sse": False, "tracing": trace},
            "visibility",
        )
        previous = feed(port, schemas)
        equal(previous, [], "empty catch-up")
        for key, value in (
            ("no-change", 0),
            ("bad", "bad"),
            ("safe", 1),
            ("commit", 2),
            ("disconnect", 3),
            ("fault", 4),
        ):
            settings(folder, drop=key == "disconnect", fault=key == "fault")
            stream = key == "disconnect"
            req = call(key, value, "jsonl" if stream else "json")
            if key == "safe":
                req["path"] = "peek/-/call"
            old = counts(folder)
            if stream:
                opening = lost_tail(port, req)
                # A single-threaded peer processes this next request after settlement.
                feed_after_drop = feed(port, schemas)
                replay = observe(folder, port, call(key, value))
                equal(
                    [replay["dispatch"], replay["effects"]],
                    [0, 0],
                    "retry after disconnect",
                )
                reply = decode(replay["body"])
                equal(feed(port, schemas), feed_after_drop, "replay appended frames")
                equal(reply["callId"], opening["callId"], "lost tail identity")
                equal(reply["outcome"]["value"], [17, 23], "complete replay")
            else:
                obs = observe(folder, port, req)
                if key == "bad":
                    refuse(obs, 400, "invalid-parameter", schemas)
                    equal(feed(port, schemas), previous, "refusal appended frames")
                    continue
                equal(
                    obs["status"], 502 if key == "fault" else 200, "settlement status"
                )
                reply = decode(obs["body"])
            schemas["Reply"].validate(reply)
            equal(
                reply["outcome"]["kind"],
                "fault" if key == "fault" else "success",
                "settlement",
            )
            if key == "fault":
                equal(
                    reply["outcome"]["problem"]["code"],
                    "upstream-failure",
                    "late fault",
                )
            changed = key in ("commit", "disconnect", "fault")
            equal(
                counts(folder), (old[0] + 1, old[1] + int(changed)), "physical writes"
            )
            all_events = feed(port, schemas)
            equal(all_events[: len(previous)], previous, "feed prefix")
            events = all_events[len(previous) :]
            kinds = ["updated"] if changed else []
            if trace and key != "safe":
                kinds = ["call-enter", *kinds, "call-leave"]
            equal([event["kind"] for event in events], kinds, "exact feed for " + key)
            for event in events:
                equal(event["callId"], reply["callId"], "invocation")
                equal(event["cause"], reply["cause"], "cause")
                if event["kind"] in ("call-enter", "call-leave"):
                    equal(event["outputFormat"], "jsonl" if stream else "json", "format")
                if event["kind"] == "updated":
                    equal(event["transaction"], reply["transaction"], "commit")
                    equal(event["lastInTransaction"], True, "singleton")
                    equal(
                        event["content"]["representation"]["body"]["value"],
                        value,
                        "post-image",
                    )
                elif event["kind"] == "call-enter":
                    equal(event["operation"], {"id": "actions/42"}, "operation")
                else:
                    equal(event["streamed"], stream, "delivery")
                    equal(
                        event["outcome"],
                        {"kind": "success", "value": None}
                        if stream
                        else reply["outcome"],
                        "recorded settlement",
                    )
            previous = all_events
        equal(current(folder), 4, "fault after commit")
        equal(counts(folder), (5, 3), "trace effects")
        return [row["kind"] for row in previous]


def lose_result(folder):
    # A retention fault deletes only response bytes, leaving independent commit evidence.
    with closing(sqlite3.connect(folder / "ledger.db")) as db, db:
        db.execute("UPDATE keys SET reply=NULL")


def switch_formats(folder, row):
    settings(folder)
    first, retry = row["input"]["steps"]
    with peer(folder) as port:
        initial = observe(folder, port, first["request"])
    if retry["recovery"] == "unavailable":
        lose_result(folder)
    with peer(folder, owner="new") as port:
        later = observe(folder, port, retry["request"])
        equal(counts(folder), (1, 1), "replay totals")
    grade(row, [initial, later])
    return [initial, later]


def held(folder, schemas, crash):
    """Interrupt after durable acceptance, before any resource revision."""
    settings(folder, hold=True, pending=True)
    req = call("overlap", 8)
    with peer(folder) as other:
        with (
            peer(folder) as first,
            closing(HTTPConnection("127.0.0.1", first, timeout=10)) as client,
        ):
            client.request("POST", "/" + req["path"], req["body"], dict(req["headers"]))
            until = time.monotonic() + 5
            while counts(folder) == (0, 0) and time.monotonic() < until:
                time.sleep(0.01)
            equal(counts(folder), (1, 0), "reservation before effect")
            refuse(observe(folder, other, req), 503, "outcome-unknown", schemas, pending=True)
            if not crash:
                (folder / "continue").touch()
                with client.getresponse() as received:
                    equal(received.status, 200, "original after overlap")
                    original = decode(received.read())
        # The first process is now gone. Its unresolved claim may not be reused.
        settings(folder, pending=False)
        later = observe(folder, other, req)
        if crash:
            refuse(later, 503, "outcome-unknown", schemas)
            with peer(folder, owner="new") as restarted:
                refuse(observe(folder, restarted, req), 503, "outcome-unknown", schemas)
            equal(counts(folder), (1, 0), "crashed handler")
        else:
            equal(decode(later["body"]), original, "pair replay")
            equal(counts(folder), (1, 1), "paired dispatch")


def admission(folder, schemas):
    with peer(folder) as port:
        settings(folder, unsupported=True)
        refuse(
            observe(folder, port, call("unsupported", 5)),
            501,
            "capability-not-supported",
            schemas,
        )
        settings(folder, unavailable=True)
        req = call("delayed", 6)
        refuse(observe(folder, port, req), 503, "temporarily-unavailable", schemas)
        equal(counts(folder), (0, 0), "unexecuted requests")
        settings(folder)
        accepted = observe(folder, port, req)
        equal(accepted["status"], 200, "retry after non-execution")
        schemas["Reply"].validate(decode(accepted["body"]))
        equal(counts(folder), (1, 1), "one execution after backoff")


def unkeyed(folder, schemas):
    settings(folder, drop=True)
    with peer(folder) as port:
        req = call(None, 7, "jsonl")
        require("idempotencyKey" not in decode(req["body"]), "unexpected key")
        opened = lost_tail(port, req)
        # The interrupted caller gets no settlement. Observe the effect
        # independently, without resubmitting the write.
        events = feed(port, schemas)
        equal([e["kind"] for e in events], ["updated"], "unkeyed effects")
        equal(events[0]["callId"], opened["callId"], "unkeyed invocation")
        equal(counts(folder), (1, 1), "unkeyed dispatch")
        equal(current(folder), 7, "unkeyed commit after disconnect")
        with closing(sqlite3.connect(folder / "ledger.db")) as db:
            equal(db.execute("SELECT count(*) FROM keys").fetchone()[0], 0, "no receipt")


def automatic(path, now, margin=60):
    # The client clock starts before send. A late or uncertain caller must reconcile.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as client:
        first, request = client.execute(
            "SELECT first, request FROM attempts"
        ).fetchone()
    if now is None or now < first or now - first + margin >= WINDOW:
        return None
    return decode(request)


def durable(folder, schemas):
    path = folder / "client.db"
    req = call("save", 9, "jsonl")
    with closing(sqlite3.connect(path)) as client, client:
        client.execute("CREATE TABLE attempts (first INTEGER, request TEXT)")
        client.execute("INSERT INTO attempts VALUES (?,?)", (0, dumps(req)))
    settings(folder, clock=7, drop=True)
    with peer(folder, True) as port:
        opened = lost_tail(port, automatic(path, 0))
        events = feed(port, schemas)
        equal(
            [e["kind"] for e in events],
            ["call-enter", "updated", "call-leave"],
            "settled after EOF",
        )
        equal(events[1]["callId"], opened["callId"], "lost invocation")
        equal(current(folder), 9, "authoritative value")
    settings(folder, clock=30, deny=True)
    with peer(folder, True, "new") as replacement:
        refuse(
            observe(folder, replacement, automatic(path, 30)), 403, "forbidden", schemas
        )
        settings(folder, clock=31)
        # Fresh requests no longer bind under the replacement signature.
        refuse(
            observe(folder, replacement, call("fresh", 100)),
            400,
            "invalid-parameter",
            schemas,
        )
        for bad in (
            call("save", 10),
            dict(req, path="peek/-/call"),
            target(
                metadata={**BASE, "trace": False},
                arguments={"limit": 9},
                key="save",
                accept=MEDIA["json"],
            ),
        ):
            refuse(observe(folder, replacement, bad), 400, "invalid-parameter", schemas)
        replay = observe(folder, replacement, automatic(path, 31))
        equal(
            [replay["dispatch"], replay["effects"], replay["status"]],
            [0, 0, 200],
            "saved result",
        )
        result = terminal("jsonl", replay)
        schemas["Reply"].validate(result)
        equal(result["callId"], opened["callId"], "replayed identity")
        equal(result["cause"], opened["cause"], "replayed cause")
        equal(result["transaction"], events[1]["transaction"], "replayed transaction")
        equal(result["metadata"], TRACE, "replayed metadata")
        # Keep the same accepted key but independently remove the saved result.
        lose_result(folder)
        settings(folder, clock=WINDOW - 61)
        refuse(
            observe(folder, replacement, automatic(path, WINDOW - 61)),
            503,
            "committed-result-unavailable",
            schemas,
        )
        for now in (None, -1, WINDOW - 60, WINDOW, WINDOW + 1):
            require(automatic(path, now) is None, "automatic retry beyond safe window")
        # A delayed copy already in transit can still reach the service: test the
        # service horizon separately from the client's stricter cutoff.
        settings(folder, clock=7 + WINDOW - 1)
        refuse(
            observe(folder, replacement, req),
            503,
            "committed-result-unavailable",
            schemas,
        )
        equal(feed(replacement, schemas), events, "retry appended changes")
        equal(counts(folder), (1, 1), "lost result replay duplicated effect")
        equal(current(folder), 9, "reconcile against committed state")
    with closing(sqlite3.connect(folder / "ledger.db")) as db:
        (accepted,) = db.execute("SELECT accepted FROM keys").fetchone()
        equal(accepted, 7, "first acceptance")
    # Beyond the protection window the server can forget the binding. Advance
    # GC with an unrelated negative control, never by retrying the old request.
    settings(folder, clock=WINDOW + 8)
    with peer(folder, True, "new") as replacement:
        refuse(
            observe(folder, replacement, call("gc-control", 101)),
            400,
            "invalid-parameter",
            schemas,
        )
        with closing(sqlite3.connect(folder / "ledger.db")) as db:
            equal(
                db.execute("SELECT count(*) FROM keys").fetchone()[0],
                0,
                "expired receipt",
            )
        require(automatic(path, WINDOW + 8) is None, "replayed expired key")
        equal(counts(folder), (1, 1), "expiry effects")
        equal(current(folder), 9, "reconciled value after expiry")


def main():
    pin, schemas = source()
    rows = list(cross_format())
    equal(digest(dumps(rows).encode()), ADVISORY, "replay inventory")
    controls = check(rows)
    equal(controls, {"accepted": 12, "rejectedMutants": 156}, "replay controls")
    traces = {}
    for trace in (None, False, True):
        with tempfile.TemporaryDirectory() as temp:
            traces["omitted" if trace is None else dumps(trace)] = tracing(
                Path(temp), trace, schemas
            )
    captures = {}
    for row in rows:
        with tempfile.TemporaryDirectory() as temp:
            captures[row["id"]] = switch_formats(Path(temp), row)
    for crash in (False, True):
        with tempfile.TemporaryDirectory() as temp:
            held(Path(temp), schemas, crash)
    for exercise in (admission, unkeyed, durable):
        with tempfile.TemporaryDirectory() as temp:
            exercise(Path(temp), schemas)
    print(
        json.dumps(
            {
                "profile": "sqlite-reference",
                "set1": pin,
                "tracing": traces,
                "advisory": ADVISORY,
                "replays": len(captures),
                "controls": controls,
                "overlap": "pass",
                "pendingCrash": "pass",
                "admission": "pass",
                "unkeyedDisconnect": "pass",
                "lostTail": "pass",
                "clock": "injected",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
