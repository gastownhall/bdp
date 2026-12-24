"""One-page-at-a-time consumer and an independent SQLite publication observer."""

import json
import sqlite3
from contextlib import closing, contextmanager

from run import check, encode


class Observer:
    """Inspect every change of committed state, including commits between samples."""

    def __init__(self, reader):
        self.reader = reader
        self.version = self.reader.execute("PRAGMA data_version").fetchone()[0]
        self.publications = []
        self.errors = []

    def read(self):
        values = dict(self.reader.execute("SELECT key, value FROM replica"))
        return dict(values, commits=len(self.publications))

    def poll(self, sql=None):
        # Called before each SQL statement on the sole writer and after each
        # delivery. Trace callbacks swallow exceptions, so keep them for check().
        try:
            version = self.reader.execute("PRAGMA data_version").fetchone()[0]
            if version != self.version:
                self.version = version
                self.publications.append(None)
                self.publications[-1] = self.read()
        except (sqlite3.Error, TypeError, ValueError, IndexError) as exc:
            self.errors.append(str(exc))

    def sample(self):
        self.poll()
        check(self.errors, [], "observer failures")
        return self.read()


@contextmanager
def watched(path, baseline):
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("CREATE TABLE replica (key PRIMARY KEY, value)")
        with writer:
            writer.executemany("INSERT INTO replica VALUES (?,?)", baseline.items())
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as reader:
            observer = Observer(reader)
            writer.set_trace_callback(observer.poll)
            yield writer, observer
            observer.sample()


class Receiver:
    def __init__(self, writer, markers, atomic):
        self.writer = writer
        self.pending = []
        (self.epoch,) = writer.execute(
            "SELECT value FROM replica WHERE key='epoch'"
        ).fetchone()
        self.decision = "receiving" if markers and atomic else "decline"

    def stop(self):
        self.pending.clear()
        self.decision = "resync"

    def receive(self, event):
        if self.decision != "receiving":
            return
        if event.get("epoch") != self.epoch:
            return self.stop()
        if "lastInTransaction" not in event or (
            self.pending and self.pending[0]["transaction"] != event["transaction"]
        ):
            return self.stop()
        self.pending.append(event)
        if not event["lastInTransaction"]:
            return
        with self.writer:
            for change in self.pending:
                row = change["content"]["representation"]
                self.writer.execute(
                    "UPDATE replica SET value=? WHERE key=?",
                    (row["body"]["value"], row["id"]["id"]),
                )
            self.writer.execute(
                "UPDATE replica SET value=? WHERE key='checkpoint'", (event["ordinal"],)
            )
        self.pending.clear()
        self.decision = "published"


def source_commit(db):
    db.execute("CREATE TABLE resources (id PRIMARY KEY, value)")
    db.execute("CREATE TABLE log (epoch TEXT, ordinal INTEGER PRIMARY KEY, event)")
    with db:
        db.executemany("INSERT INTO resources VALUES (?, 'old')", [("A",), ("B",)])
        db.execute("INSERT INTO log VALUES ('e1', 42, NULL)")
    with db:
        db.execute("BEGIN")
        snapshot = dict(db.execute("SELECT id, value FROM resources"))
        snapshot["epoch"], snapshot["checkpoint"] = db.execute(
            "SELECT epoch, ordinal FROM log ORDER BY ordinal DESC LIMIT 1"
        ).fetchone()
    # The post-images and their log records commit together after the cut.
    with db:
        for name, pos in (("A", 45), ("B", 49)):
            (value,) = db.execute(
                "UPDATE resources SET value='new' WHERE id=? RETURNING value", (name,)
            ).fetchone()
            ref = {"id": name, "rev": name + "2"}
            row = {"id": ref, "type": "Item", "body": {"value": value}}
            event = {
                "kind": "updated",
                "transaction": "T",
                "epoch": snapshot["epoch"],
                "ordinal": pos,
                "at": "2026-12-19T00:00:00Z",
                "subject": ref,
                "content": {"kind": "full", "representation": row},
                "lastInTransaction": name == "B",
            }
            db.execute(
                "INSERT INTO log VALUES (?,?,?)", (snapshot["epoch"], pos, encode(event))
            )
    return snapshot


def page(db, epoch, after):
    row = db.execute(
        "SELECT event FROM log WHERE epoch=? AND ordinal>? ORDER BY ordinal LIMIT 1",
        (epoch, after),
    ).fetchone()
    return json.loads(row[0])


def summarize(event):
    return {
        **{
            k: event[k]
            for k in ("transaction", "epoch", "ordinal", "lastInTransaction")
            if k in event
        },
        "subject": event["subject"]["id"],
    }


def replicate(directory, fixture, schemas):
    with (
        closing(sqlite3.connect(directory / "source.db")) as source,
        watched(directory / "dest.db", source_commit(source)) as (writer, observer),
    ):
        args = writer, fixture["markers"], fixture["atomicDestination"]
        receiver = Receiver(*args)
        obs = {
            "baseline": observer.sample(),
            "samples": [],
            "publications": observer.publications,
        }
        position = obs["baseline"]["checkpoint"]
        for step in fixture["delivery"]:
            if isinstance(step, dict):
                event = page(source, receiver.epoch, position)
                schemas["ChangeEvent"].validate(event)
                # Inject specified source defects only after validating the original.
                if "lastInTransaction" not in step:
                    del event["lastInTransaction"]
                if step["epoch"] != event["epoch"]:
                    event["epoch"] = step["epoch"]
                    schemas["ChangeEvent"].validate(event)
                if step["transaction"] == "other":
                    event["transaction"] = "other"
                position = event["ordinal"]
                step = summarize(event)
                receiver.receive(event)
            elif step == "disconnect":
                # Lose volatile staging and discard the old receiver.
                receiver = None
            elif step == "restart":
                receiver = Receiver(*args)
            elif step == "resume" and receiver.decision == "resync":
                # No safe prefix remains. A suffix may still arrive after refusal.
                pass
            elif step == "resume":
                (cut,) = writer.execute(
                    "SELECT value FROM replica WHERE key='checkpoint'"
                ).fetchone()
                obs["resumeEpoch"] = receiver.epoch
                obs["resumeAfter"] = cut
                obs["durablePrefix"] = list(receiver.pending)
                recovered = page(source, receiver.epoch, cut)
                schemas["ChangeEvent"].validate(recovered)
                obs["refetched"] = [summarize(recovered)]
                receiver.receive(recovered)
                position = recovered["ordinal"]
            elif step in ("cursor-expired", "lose-prefix", "view-changed"):
                # No safe refetch is available. A numeric gap alone is never evidence.
                if step == "lose-prefix":
                    with source:
                        source.execute("DELETE FROM log WHERE ordinal<=?", (position,))
                receiver = Receiver(*args)
                receiver.stop()
            elif step not in ("page-end", "quiet"):
                raise ValueError("unknown delivery step")
            obs["samples"].append({"event": step, "destination": observer.sample()})
        return dict(obs, final=observer.sample(), decision=receiver.decision)


def check_observer(path):
    # Two real, transient publications hidden from end-of-step sampling.
    with watched(path, {"A": "old", "B": "old", "checkpoint": 42}) as (
        writer,
        observer,
    ):
        for value in ("partial", "old"):
            with writer:
                writer.execute("UPDATE replica SET value=? WHERE key='A'", (value,))
        check(observer.sample()["A"], "old", "last sample")
        check(
            [state["A"] for state in observer.publications],
            ["partial", "old"],
            "commit trace",
        )
