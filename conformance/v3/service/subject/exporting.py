"""`## export` -- the bulk jsonl BACKUP STREAM. Reads no spec artifact.

`export` is the one read that is NOT windowed: `ExportBegin`, one resource line each,
`ExportEnd`. So `format` other than `jsonl` faults 400 -- including `page`, which is the
DEFAULT everywhere else. A primitive whose only legal transport is the one every other
read refuses is a good place for a subject to be accidentally conformant, so it is
asserted rather than assumed.

THE TWO-CARRIER TRAP, which is the interesting part of this op. `export` honours only
`after`, `limit` and `format` OF THE REQUEST; `request.filter`, `request.select` and
`request.from` are REJECTED 400 -- filtering and projection are the OP'S OWN `where` and
`select`. The same concept exists in two carriers and only one is legal.

On the wire that resolves more precisely than the prose alone suggests, and the
distinction is only visible in the op's declared params (`where`, `select`, `revisions`,
`after`, `limit`, `format`):

    ?where=    LEGAL   -- the op's projection; MARKS THE RESULT `partial`
    ?select=   LEGAL   -- the op's projection, same spelling as the rejected REQUEST
                          member but a different parameter; marks `partial`
    ?filter=   400     -- a ReadRequest member with no op counterpart
    ?from=     400     -- changefeed-only, rejected by every snapshot read

I would have had `?select=` backwards from the prose sentence alone. Reading the params
is what settled it -- the same habit whose absence made me send `?filter=` to a foreign
implementation and `?format=` as a query parameter.
"""
from . import envelope

# Of `ReadRequest`, export honours exactly these three.
HONOURED_REQUEST = ("after", "limit", "format")
# And REJECTS these, 400 -- they are the op's own `where`/`select` instead, or
# changefeed-only.
REJECTED_REQUEST = ("filter", "from")

# `export` is jsonl-only. `page` faults here even though it is the default elsewhere.
JSONL_ONLY = ("jsonl",)

CONTENT_TYPE = "application/jsonl"



class BadExport(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code, self.detail = code, detail


def storage_class(rep):
    """`Durable` unless the scope says otherwise. Absent means durable here: the scope
    advertises `storageClasses: ["durable"]`, so an omitted class is not ambiguous."""
    return rep.get("storageClass") or "durable"


def is_durable(rep):
    return storage_class(rep) == "durable"


def validate(where, select, revisions, fmt, rejected_present):
    """Every refusal `export` owes, in one place so none is reachable only by accident."""
    for name in rejected_present:
        raise BadExport(
            "invalid-parameter",
            "%s: `export` honours only %s of `request` — filtering and projection are "
            "the op's own `where`/`select`, and `from` is changefeed-only"
            % (name, "/".join(HONOURED_REQUEST)))
    if fmt is not None and fmt not in JSONL_ONLY:
        raise BadExport(
            "invalid-parameter",
            "format: `export` is a bulk jsonl backup stream, not a windowed read — "
            "`%s` faults here even though `page` is the default on every other read"
            % fmt)
    if revisions and (where is not None or select is not None):
        # A true backup is neither filtered nor projected.
        raise BadExport(
            "invalid-parameter",
            "a `--revisions` (history) export REFUSES `where`/`select`: a true backup "
            "is neither filtered nor projected, so every revision is carried whole")


def records(store, scope_url, cursor, where=None, select=None, revisions=False,
            after=None, limit=None, satisfies=None, project=None):
    """The export stream as a list of records.

    `partial` is PRESENT AND TRUE only for a projection, and OMITTED otherwise -- never
    `false`. An unlabelled stream must be byte-identical to one taken without the field,
    which a `partial: false` would break. Same shape as the final page omitting `cursor`
    rather than nulling it, and worth testing for the same reason: the absent-vs-false
    distinction is the one an implementation gets wrong while looking right.
    """
    projected = where is not None or select is not None

    begin = {"kind": "export-begin", "scope": scope_url, "cursor": cursor}
    if projected:
        # A `--revisions` export never sets it, and validate() has already refused
        # that combination, so reaching here with `revisions` is impossible.
        begin["partial"] = True

    # Each row carries the KEY a cut resumes after. Current state has one line per id,
    # so the id is enough; a `--revisions` export has several lines per id, so the key
    # is (id, position in that id's history) -- resuming by id alone would drop every
    # later revision of the id the cut fell inside.
    if revisions:
        # Every revision in order, including the `previousRevision` chain.
        keyed = []
        for ident in sorted(store._revisions):
            for n, rep in enumerate(store.revisions(ident)):
                keyed.append(([ident, n], rep))
    else:
        keyed = [([i], store.head(i)) for i in sorted(store.live_ids())]
        keyed = [(k, r) for k, r in keyed if r is not None]

    # `Ephemeral` resources are NEVER included, whatever else was asked for.
    keyed = [(k, r) for k, r in keyed if is_durable(r)]

    if where is not None and satisfies is not None:
        keyed = [(k, r) for k, r in keyed if satisfies(r, where)]

    # THE WHOLE EXPORT, counted before the cut. The final chunk's `ExportEnd.count` is
    # "the WHOLE export (every Resource line across all chunks)" -- the figure a
    # reassembling reader validates against. I had `len(rows)` of the LAST CHUNK here,
    # so a resumed export closed with a count that matched only its own tail: a reader
    # reassembling the chunks, doing exactly what the spec tells it to, would have
    # refused a complete export as truncated.
    total = len(keyed)

    first = after is None
    if after is not None:
        keyed = [(k, r) for k, r in keyed if k > after]
    cut = False
    if limit is not None and len(keyed) > limit:
        keyed, cut = keyed[:limit], True

    rows = [r for _, r in keyed]
    if select is not None and project is not None:
        rows = [project(select, r) for r in rows]

    # `ExportBegin` OPENS THE FIRST CHUNK ONLY. It was emitted on every chunk, so a
    # reassembled stream carried one begin line per request -- and a reader cannot tell
    # that from several exports concatenated.
    out = ([begin] if first else []) + list(rows)
    if cut:
        # An intermediate resume chunk is a PREFIX BY DESIGN -- it is acked and
        # re-offered from, never refused for want of a terminator. So NO ExportEnd; the
        # resume point leaves in the `BDP-Cursor` response header instead.
        return out, (keyed[-1][0] if keyed else after)
    # A whole export MUST end with an ExportEnd whose `count` agrees with the resource
    # records it closes over -- that disagreement is what tells one file from two
    # exports concatenated, which stream position alone cannot.
    out.append({"kind": "export-end", "count": total})
    return out, None
