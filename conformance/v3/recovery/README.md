# Offline recovery cases

This standalone draft covers [#981](https://github.com/gastownhall/bdp/issues/981)
and [#982](https://github.com/gastownhall/bdp/issues/982) against
[Protocol §§4.5 and 6](https://github.com/gastownhall/bdp/blob/9bf3bc49c159561e89c7ea5a03fc8453a441cdaf/specs/src/protocol.lumen.md#s6).
Use Python 3.11 or newer from this directory in the full source archive.

```sh
python3 -B run.py > cases.json
python3 -B run.py --controls
python3 -B run.py --grade observations.json
```

There is no network or provider adapter. The first command exports the pinned
fixtures with rule references. The second checks the grader with synthetic
evidence, including both restart strategies and 190 damaging mutations.
The third compares an offline observation bundle against every case.
Exit 1 indicates a mismatch and exit 2 an invalid bundle or source pin.
No command qualifies a live implementation. Keep the existing RC6 scores separate.

## Evidence format

Copy the exported `pin` and `corpus` into a JSON object with `observations`
keyed by all 15 case IDs. Each value is one normalized capture. See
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

## #982 · Nine delivery schedules

Use a stable caller view and complete export at cut 42. Verify that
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
