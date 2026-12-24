# Recovery cases

These tests cover [#981](https://github.com/gastownhall/bdp/issues/981)
and [#982](https://github.com/gastownhall/bdp/issues/982) against
[Protocol §§4.5 and 6](../../../specs/src/protocol.lumen.md#s6).
Run from this directory with Python 3.11 or newer and SQLite 3.35 or newer.

## Reproduce the SQLite reference exercise

```sh
python3 -m pip install -r ../service/requirements.txt
python3 -B run.py --controls
python3 -B exercise.py > observations.json
python3 -B run.py --grade observations.json
```

The exercise uses two fresh stores per case and never accepts a service URL.
It evaluates the procedures on a small reference implementation. No product
provider, deployment, authentication, or cross-host durability is certified.
The fixed profile permits one writer and one visibility context. The test
peer only handles the exercised requests.

- History uses separate loopback HTTP mounts. The driver retains a source
  pin before the holder is written. It transfers a complete JSONL export,
  checks every resource against the public schema, inspects committed rows
  directly, and compares independent GETs with the original content. The
  source assigns opaque fixture tokens literally and a stored metadata stamp.
  One destination refuses history. Other destinations accept compatible
  append-only history in chronological order. The extension case adds independent metadata
  to both boundary records, then checks the same restore expectations.
  Invalid bags must fail without writes in this atomic fixture. The driver closes both stores after each case.
- Replication uses a direct SQLite source log and a disposable receiver.
  The driver records the cut and snapshots the two resources together. One
  later transaction updates both and writes their full change records. The
  receiver reads one event per page and writes resources and checkpoint in
  a single transaction. Restart replaces the receiver and discards volatile
  state. It refetches from the published checkpoint. Faults in delivery,
  capability declarations and visibility are injected by the schedule.
  A quiet step performs no delivery. This is a synchronous simulation of
  interruption, without a process crash or a real SSE connection.
- A separate read-only connection uses SQLite `PRAGMA data_version` under
  WAL. The driver checks it before every SQL statement on the single writer
  and at every observation barrier, recording a snapshot after every change.
  A negative control publishes a partial state and undoes it in another
  commit between samples. The observer must report both commits.

## Offline grading

```sh
python3 -B run.py > cases.json
python3 -B run.py --controls
python3 -B run.py --grade observations.json
```

The grader uses the standard library. It exports case definitions, exercises
synthetic observations and 222 damaging mutations, or checks a complete
capture. Exit 1 means a mismatch and exit 2 an invalid bundle or source pin.
Current sources must match the public Set 1 manifest and its checked-in
digest. The report binds observations to that manifest. The original
[9bf3bc49](https://github.com/gastownhall/bdp/tree/9bf3bc49c159561e89c7ea5a03fc8453a441cdaf)
sources retain their original pin for historical offline replay.
Keep the existing RC6 scores separate.

## Evidence format

Copy the exported `pin` and `corpus` into a JSON object with `observations`
keyed by all 16 case IDs. Each value is one normalized capture. See
`controls.example` for exact field layouts. Never use these synthetic values
to fill gaps in measured evidence. Keep raw observations and the adapter,
source, consumer and destination build digests separately for review.

Use fresh disposable stores per case. Establish a single injective mapping
of actual opaque IDs, revision and transaction tokens, times, principals and
stored field values to the fixture symbols **before** restore. Apply the
same mapping to every observation on both sides. A new destination token
cannot be relabeled as an existing source token. For the no-rewind case
extend the mapping for the destination edit before replay. Compare
source-authoritative stored values, excluding recomputed derived fields.
No independent read, unavailable capability or missing publication log
means incomplete evidence. Never manufacture observations to obtain a score.

## #981 · Six history cases

1. Use a versioned source with retained history. Create A and save its
   original pin outside the backup. H holds a typed local reference to
   that pin. Update A and create D in the same commit. Retire D.
   Record `sourceReads` by direct pinned GET, including the tombstone.
2. Capture the complete history export with its opening flag, transaction
   tokens, per-revision head markers and closing count. Set `complete` only
   after validating both boundaries and transport completion. The fixture
   fixes A before D within T3 for the file-position check. If the exporter
   orders the two differently, supply a controlled import file in fixture
   order and record export ordering separately. Keep each commit intact.
3. Measure destination history before and after import independently of
   the report. Use the same ordered projection within each commit. Replay
   identical history, extend a compatible prefix, and try replay after a
   newer destination edit in separate runs. For the conflict, change only
   the third record's body under the original pin and request `replace`.
   Record conflict ordinals from the completed report, starting at one.
   A destination offering import but lacking history must refuse before
   applying anything with 501 and `capability-not-supported`.
4. Read the current A, current D status, pinned tombstone and holder H.
   Resolve the actual target read from H for `followed`. Separately
   request the externally saved pin for `externalRead`. Both must return
   A's original state. Do not substitute a report or the latest A.

## #982 · Ten delivery schedules

Use a stable caller view and complete export at epoch `e1`, cut 42.
Record the epoch in every observation of a checkpoint, on each delivered
event and as `resumeEpoch` on restart. The reset case replaces the epoch
on B with `e2` but preserves its ordinal and transaction ID. The receiver
must discard the pending prefix and publish nothing. Verify that
the source marks the last visible resource event and that the destination
can atomically publish both resources and the checkpoint. Without either
guarantee require a decline before delivery.

Drive the consumer with A at 45 and B at 49 in transaction T. The gap is
legal. Split the page after A. A quiet feed is a barrier with no new event.
Wait for processing to settle before each read. On restart either resume
from a durably retained A or resume after 42 and capture A again. In the
lost-prefix case remove A and offer only the suffix. Withhold any new
baseline and any safe refetch until the observation ends. This and the
expired cursor, missing marker, changed view and interleaved transaction
cases require stopping or starting resynchronization without publication.

Use an observer independent of the consumer to read A, B, the **published**
checkpoint and group commit count together at baseline, after every
schedule entry and at the end. The count excludes the baseline and private
staging writes. Also record every externally visible publication in order
using a destination commit observer. Samples alone can miss a transient
partial state. After B's final marker a valid group must publish once
without waiting for another transaction. A receive cursor is never evidence
of a published checkpoint.
