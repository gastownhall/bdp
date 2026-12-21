# Legacy events journal

## tailEvents

Use `events tail` to replay committed mutations in the addressed journal.
Save the last processed sequence number for reconnects. The historical
Proposed mapping to Stdlib is superseded here. Install only one binding.
Closing stdin with `--exit-on-stdin-eof` cancels a follow request locally.

```lumen!
---: Read legacy journal records in sequence order.
---extern.cli.name: "events tail"
---bdp.path: beads-common/events/tail
readonly operation tailEvents(
    ---: Resume strictly after this journal sequence number.
    since?: model.integer = 0,
    ---: Continue waiting for new records after catching up.
    follow?: bool = false,
    ---: Bound one read. Zero imposes no cap.
    limit?: model.integer = 0
)
    ---: Legacy events in journal order.
    -> stream<Event>
```

### Event

One legacy mutation. For example, a deletion and two dependency removals
can have three different sequence numbers in one commit.

```lumen!
---: A committed journal record with its original payload.
type Event {
    ---: Positive journal sequence number.
    seq: model.integer,
    ---: Original timestamp.
    ts: string,
    ---: Legacy operation name.
    op: string,
    ---: Affected issue identifier.
    issue_id: string,
    ---: Recorded issue image, possibly null.
    issue: { ...: any } | null,
    ---: Actor text as recorded.
    actor?: string,
    ---: Original dependency detail.
    dep?: { ...: any },
    ---: Original comment detail.
    comment?: { ...: any },
    ...: any
}
```

#### Requirements

##### [journal-record-fidelity] Preserve the original record

The service MUST preserve every member including extensions, omissions and
nulls. It MUST NOT infer a principal from actor text, use seq as a resource
revision or manufacture a Protocol transaction. This stream supplies no
commit grouping and cannot satisfy Protocol change-feed obligations.

### Requirements

#### [journal-tail-position] Resume in order

Reject a negative checkpoint. Start strictly after `since` in ascending
contiguous sequence order. Zero, including the default, requests sequence
one even if the journal has been pruned. Emit each record once per invocation.

Without `follow`, finish when caught up or after a positive `limit` records,
whichever comes first. A checkpoint at or ahead of the head yields no
records. With `follow`, wait for later records and apply a positive limit
per read. Reaching that limit MUST NOT end the stream. Zero means unlimited.
For compatibility the CLI treats a negative limit as unlimited.
A local interrupt or requested stdin EOF stops the follower cleanly.

#### [journal-tail-loss] Report unavailable history

Refuse a disabled journal on a remote read. A native local reader can still
export retained records with a warning that recording is disabled.

If the next expected sequence is missing at or below the head, report
truncation, including when no records remain. Report the requested
checkpoint, first retained sequence (head plus one if empty) and head.
Do not skip a gap or silently resume at the retained floor. A caller can
explicitly restart from one less than that floor. A checkpoint of zero
with retained sequences 7 and 8 therefore fails. A checkpoint of 6
returns both records.

Apply the [Core Call](../core/core.lumen.md) streaming and failure rules,
including when delivery has already begun. Never emit records beyond a gap
or report successful completion on data loss. The CLI reports
`events_journal_truncated` and exits 1, emitting the error as the last
line of a following JSON stream. Refuse unauthorized access rather than
silently skipping protected records.
