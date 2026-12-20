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
    ---: Stop after this many records, or use zero for no cap.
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

The service MUST reject negative positions and limits. Zero starts at the
first retained record. For a positive checkpoint, emit only records strictly
after it, in ascending contiguous sequence order, once each per invocation.
A non-following stream MUST end when caught up, including when the checkpoint
is ahead. Follow MUST continue from that position without replaying records.
A positive limit ends either mode after that many records.

#### [journal-tail-loss] Report unavailable history

The service MUST refuse a disabled journal and report a pruned positive
checkpoint range or an interior gap before emitting anything beyond the
gap. It MUST NOT report successful completion on data loss. Apply the
[Core Call](../core/core.lumen.md) streaming and failure rules, including
when delivery has already begun. Refuse unauthorized access rather than
silently skipping protected records.
