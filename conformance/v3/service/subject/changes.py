"""`## pull` -- the changefeed and channel descriptors. Reads no spec artifact.

THE DISAMBIGUATION THAT MAKES THIS OP INTERESTING: `pull` rides the ACTION FENCE at
`GET /{channel}/-/pull`, so a BARE `GET /{channel}` is a `get` that reads the channel's
DESCRIPTOR (`rep<Channel>`). One path, two operations, told apart only by the fence --
and a subject that served the stream at the bare path would look perfectly reasonable.

A CHANNEL IS A RESOURCE, so its absence and retirement resolve exactly as `get`'s do:
absent faults `404 resource-not-found`, retired faults `410 resource-erased`. Not a
bespoke channel error for either -- the resource rules already cover them.

THE STATUSES ARE NOT GUESSABLE AND I DID NOT GUESS THEM (D.8):

    405  channel-not-pullable   pull on a sink-only channel
    410  resource-erased        pull of a RETIRED channel
    410  cursor-expired         pull below the retention floor
    404  resource-not-found     pull of an ABSENT channel

`cursor-expired` being 410 rather than 400 is the one I would have got wrong: a cursor
below the retention floor reads like a bad parameter and is in fact a GONE condition --
the events it names no longer exist. Reading D.8 is what settled it, the same habit that
settled `?select=` on export and that I lacked when I sent `?filter=` to a peer.
"""
import copy
import datetime
import itertools
import threading

# `direction` and the two schemas are MUTUALLY CONSTRAINING:
#   source ⟺ pullSchema set & pushSchema null
#   sink   ⟺ pushSchema set & pullSchema null
#   duplex ⟺ both set
# So the descriptors below are not free-form: a source carrying a pushSchema would be
# self-contradictory, and the witness checks the implication in both directions.
_SCHEMA = {"type": "object"}

DESCRIPTORS = {
    # The changefeed itself: a source, never trimmed.
    "sys/changes": {"direction": "source", "pullSchema": _SCHEMA,
                    "retention": {"kind": "Forever"},
                    "cardinality": "broadcast"},
    "demo/source": {"direction": "source", "pullSchema": _SCHEMA,
                    "retention": {"kind": "Window", "by": "count", "amount": 100},
                    "cardinality": "single"},
    "demo/sink": {"direction": "sink", "pushSchema": _SCHEMA,
                  "retention": {"kind": "Forever"},
                  "cardinality": "single"},
    "demo/duplex": {"direction": "duplex", "pushSchema": _SCHEMA,
                    "pullSchema": _SCHEMA,
                    "retention": {"kind": "Forever"},
                    "cardinality": "single"},
    # A retention floor of zero, so EVERY cursor is below it -- the only way to make
    # `cursor-expired` reachable without waiting for a trim.
    "demo/trimmed": {"direction": "source", "pullSchema": _SCHEMA,
                     "retention": {"kind": "Window", "by": "count", "amount": 0},
                     "cardinality": "single"},
}

PULLABLE = ("source", "duplex")

# A channel that EXISTS but has been retired, so `410 resource-erased` is reachable.
RETIRED = ("demo/retired",)


class ChannelFault(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


class Feed:
    """The changefeed. ONE COMMIT PRODUCES EXACTLY ONE EVENT PER RESOURCE CHANGED,
    however many times the request touched it -- and a FAILED request or a NO-CHANGE
    request produces NO resource event.

    That last clause is why `put`'s no-op path returns a `changed` flag: a full-state
    write that changes nothing keeps the revision, records no provenance AND emits no
    event, so a caller cannot tell it from a read. The flag was built for the revision
    rule and turns out to carry the event rule too.

    A Channel bead's REVISION DOES NOT CHANGE WHEN EVENTS ARRIVE -- the bead is not the
    stream. Appended events ride the channel's own stream and never the changefeed, so
    this log is deliberately NOT written through the resource store.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._events = {}
        self._ordinals = itertools.count(1)
        self._transactions = itertools.count(1)

    def append(self, channel, payload):
        with self._lock:
            ordinal = next(self._ordinals)
            self._events.setdefault(channel, []).append(
                dict(payload, ordinal=ordinal))
            return ordinal

    def commit(self, changes):
        """Record ONE commit: one `ChangeEvent` per resource changed, all sharing one
        `Transaction`, which is returned so the write's reply can carry it as
        `BDP-Transaction` (D.6: "present only where the request made exactly one
        commit"). A commit that changed nothing returns None and emits nothing.

        `changes` is a list of `(arm, ident, rev, payload)`: `arm` is the wire `kind` --
        the ARM NAME KEBAB-CASED (`core.lumen#Filter`'s encoding line names
        `ChangeEvent` under that convention), so `created` / `updated` / `deleted`,
        never `retired`. `payload` is the arm's own member: `representation` (Created),
        `content` (Updated), `provenance` (Deleted).

        Built from `core.lumen#ChangeEnvelope` + `#ResourceChange` PROSE. The rc4
        catalog does NOT lower the `...` spread into the arms, so it would accept an
        event missing `ordinal`/`at`/`transaction`/`subject`: the prose is the stricter
        source here, and the one this was written from.

        Until 2026-12-10 this emitted `{kind, resource: {id, rev}, ordinal}` with the
        third kind `retired` -- valid under no arm -- and the witness only COUNTED
        events, so the pair agreed. See `finding-changefeed-events-are-not-change-events.md`.
        """
        seen, rows = set(), []
        for arm, ident, rev, payload in changes:
            # Touching the same resource twice in one commit still yields one event.
            if ident in seen:
                continue
            seen.add(ident)
            rows.append((arm, ident, rev, payload))
        if not rows:
            return None
        with self._lock:
            transaction = "tx-%d" % next(self._transactions)
        at = (datetime.datetime.now(datetime.timezone.utc)
              .strftime("%Y-%m-%dT%H:%M:%SZ"))
        for arm, ident, rev, payload in rows:
            subject = {"id": ident}
            # `unversioned` => "`rev` is absent everywhere" (`core.lumen#RevisionModel`),
            # so a None rev is OMITTED, never sent as null.
            if rev is not None:
                subject["rev"] = rev
            event = {"kind": arm, "at": at, "transaction": transaction,
                     "subject": subject}
            event.update(copy.deepcopy(payload))
            self.append("sys/changes", event)
        return transaction

    def events(self, channel):
        with self._lock:
            return list(self._events.get(channel, ()))


def descriptor(name):
    return DESCRIPTORS.get(name)


def representation(name, base):
    """`rep<Channel>` -- the channel's DESCRIPTOR, read by a bare `get`."""
    body = dict(DESCRIPTORS[name])
    return {"id": {"id": name}, "type": "core/channel", "body": body,
            "storageClass": "durable"}


def check_pullable(name):
    """Every refusal `pull` owes, in the order the resource rules impose: existence
    first, then retirement, then direction. A sink-only channel that does not exist must
    fault 404, not 405 -- the resource rules come first."""
    if name in RETIRED:
        raise ChannelFault(410, "resource-erased",
                           "channel `%s` is retired; a channel is a resource, so its "
                           "retirement resolves as `get`'s does" % name)
    desc = DESCRIPTORS.get(name)
    if desc is None:
        raise ChannelFault(404, "resource-not-found",
                           "no channel `%s`; a channel is a resource, so its absence "
                           "resolves as `get`'s does" % name)
    if desc["direction"] not in PULLABLE:
        raise ChannelFault(405, "channel-not-pullable",
                           "channel `%s` is `%s`: `pull` is valid on a `source` or "
                           "`duplex` channel" % (name, desc["direction"]))
    return desc


def check_cursor(name, after):
    """Below the retention floor a cursor faults `cursor-expired` -- 410, NOT 400. The
    events it names are GONE, which is a different thing from a malformed request."""
    if after is None:
        return
    retention = DESCRIPTORS[name]["retention"]
    if retention.get("kind") == "Window" and retention.get("amount") == 0:
        raise ChannelFault(410, "cursor-expired",
                           "channel `%s` retains nothing, so every cursor is below the "
                           "floor; resync by list-bootstrap and follow from head" % name)
