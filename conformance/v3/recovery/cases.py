"""Normalized fixture vocabulary. No provider code or live transport."""

PIN = "9bf3bc49c159561e89c7ea5a03fc8453a441cdaf"
SOURCES = {
    "protocol.lumen.md": "9c0ad5f6761a27d82bcae70a886a4b4ee8101e325d09d41c486c3746fcb339a7",
    "packages/core/wire.lumen.md": "5426cd85fe54646a12c71ffbd641b1565c73bdb246c240d2a798d6778e17d946",
}
RESTORE = [
    "export-snapshot",
    "export-end-required",
    "import-faithful",
    "import-record-identity",
    "import-progress",
]
REPLICA = ["export-change-position", "changes-transaction-end", "§6.4"]


# These are normalized observations, not HTTP resource representations.
def state(name, rev, transaction, body, previous=None):
    return {
        "id": name,
        "rev": rev,
        "transaction": transaction,
        "body": body,
        "previousRevision": previous,
        "retired": body is None,
        "inception": "create",
        "committedAt": "time-" + transaction,
        "principals": ["writer"],
        "stored": "stamp-" + rev,
    }


PINNED = {"id": "A", "rev": "a1"}
HISTORY = [
    state("A", "a1", "T1", {"value": "old"}),
    state("H", "h1", "T2", {"target": PINNED}),
    state("A", "a2", "T3", {"value": "new"}, "a1"),
    state("D", "d1", "T3", {"value": "live"}),
    state("D", "d2", "T4", None, "d1"),
]
NEWER = state("A", "a3", "T5", {"value": "destination"}, "a2")
A = {"transaction": "T", "epoch": "e1", "ordinal": 45, "subject": "A", "lastInTransaction": False}
B = {"transaction": "T", "epoch": "e1", "ordinal": 49, "subject": "B", "lastInTransaction": True}


def cases():
    for name, action in {
        "restore": "restore into an empty compatible store",
        "repeat": "restore twice with identical history",
        "extend": "restore over the identical first two records",
        "no-rewind": "replay after a destination edit",
        "conflict": "replace with altered A@a2 after restoring the original",
        "unsupported": "submit history to an ordinary import-only store",
    }.items():
        fixture = {"history": HISTORY, "externalPin": PINNED, "action": action}
        if name == "no-rewind":
            fixture["edit"] = NEWER
        if name == "conflict":
            fixture["replace"] = {"ordinal": 3, "body": {"value": "changed"}}
        yield "981." + name, {"rules": RESTORE, "fixture": fixture}
    for name, schedule in {
        "split": ["page-end", "quiet", B, "quiet"],
        "restart": ["disconnect", "restart", "resume", B, "quiet"],
        "lost-prefix": ["disconnect", "lose-prefix", "resume", B, "quiet"],
        "expired": ["disconnect", "cursor-expired"],
        "missing-marker": [{k: v for k, v in B.items() if k != "lastInTransaction"}],
        "reset": [dict(B, epoch="e2")],
        "interleaved": [dict(B, transaction="other")],
        "view-change": ["view-changed", B],
        "no-markers": [],
        "no-atomic-destination": [],
    }.items():
        fixture = {
            "epoch": "e1",
            "cut": 42,
            "markers": name != "no-markers",
            "atomicDestination": name != "no-atomic-destination",
            "delivery": [A, *schedule] if schedule else [],
        }
        yield "982." + name, {"rules": REPLICA, "fixture": fixture}
