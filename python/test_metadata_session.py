#!/usr/bin/env python3
"""Exercise the V3 metadata session cases through the Python command projector."""

import contextlib
import io
import json
import sys
import threading
import unittest
from http.server import HTTPServer
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from bdp import Client
from bdp.cli import project

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "conformance/v3/metadata"))
try:
    from corpus import CALL, corpus
    from grade import grade
    from peer import Capture
finally:
    sys.path.pop(0)


@contextlib.contextmanager
def scope(fixture):
    with HTTPServer(("127.0.0.1", 0), Capture) as server:
        server.events = []
        server.fixture = fixture
        thread = threading.Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            yield server, Client(f"http://127.0.0.1:{server.server_port}/demo/")
        finally:
            server.shutdown()
            thread.join()


def invoke(server, client, argv):
    start = len(server.events)
    with contextlib.redirect_stdout(io.StringIO()):
        project(client, argv)
    events = server.events[start:]
    call, = [e for e in events if e["path"] == CALL and e["method"] == "POST"]
    body = json.loads(call["body"])
    if body["arguments"] != {}:
        raise AssertionError("service flags leaked into operation arguments")
    refreshed = any(e["path"] == "sys/capabilities" for e in events[:events.index(call)])
    return body["metadata"], refreshed


def observe(stimulus):
    with contextlib.ExitStack() as stack:
        server, client = stack.enter_context(scope(stimulus["fixture"]))
        first, _ = invoke(server, client, stimulus["first"])
        if stimulus["switch"] == "scope":
            server, client = stack.enter_context(scope(stimulus["secondFixture"]))
        elif stimulus["switch"] == "account":
            # Simulate a changed caller view on the same URL and client.
            # The peer does not authenticate or exchange credentials.
            server.fixture = stimulus["secondFixture"]
        else:
            raise ValueError("unknown context switch")
        second, refreshed = invoke(server, client, stimulus["second"])
        start = len(server.events)
        try:
            invoke(server, client, stimulus["oldFlag"])
        except ValueError as exc:
            if not str(exc).startswith("unknown option "):
                raise
            stale = "reject"
        else:
            stale = "accepted"
        return {
            "first": first,
            "second": second,
            "refreshed": refreshed,
            "oldFlag": stale,
            "oldTargets": sum(e["method"] == "POST" for e in server.events[start:]),
        }


class MetadataSession(unittest.TestCase):
    def test_switches(self):
        rows = [row for row in corpus() if row["input"]["lane"] == "session"]
        self.assertEqual({row["id"] for row in rows}, {"session.scope", "session.account"})
        for row in rows:
            with self.subTest(case=row["id"]):
                grade(row, observe(row["input"]))


if __name__ == "__main__":
    print(json.dumps(observe(json.load(sys.stdin))))
