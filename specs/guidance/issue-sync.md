# Issue sync contract for review

Proposed module `issue.sync` in the Issue package. This is a design draft.
It adds no Protocol verb and changes no published schema. The target is one
BDP adapter for the Beads tracker engine. The service translates its own
native issue fields, workflow states and links. A client keeps local issue
IDs and pairing records private.

## Four operations

| Member | Named inputs | Success |
| --- | --- | --- |
| `fetchIssue` | `target` | One normalized issue |
| `fetchIssues` | None for the first version | Sequence of visible normalized issues |
| `createIssue` | `fields`, optional `dependencies` to existing issues | Created issue with its native reference |
| `updateIssue` | `target`, optional `fields`, optional `addDependencies` and `removeDependencies`, optional `ifRevision` | Updated issue with its native reference |

Resolve installed members and use ordinary Call. A target is a local,
unpinned reference to the native issue in the addressed service. A read
or write result carries a native `ResourceRef` in `ref`, the normalized
`fields`, and any observed `dependencies`. Optional `url` and `identifier`
are human display aids. A browser URL need not be a BDP URL.
The adapter qualifies a local ref with the service base when storing it
outside that scope. Match on scope and ID. Keep a returned revision as
evidence of the observed state. Advance a sync baseline only after confirming
the matching local write. Recheck scope identity before reusing a binding.

## Fields

| Field | Normalized value | First version |
| --- | --- | --- |
| `title` | Nonempty string | Required on reads and create |
| `description` | Text or null | Required on reads, nullable on write |
| `status` | `open` or `closed` | Required on reads, defaults to open on create |
| `priority` | Integer 0–4, highest first | Optional |
| `issueType` | Logical work kind as a string | Optional |
| `assignee` | Provider-local user identifier or null | Optional |
| `labels` | Set of strings carried as an array | Optional |

A work kind such as bug is independent of the native resource type.
Providers preserve finer workflow state on unrelated edits. Do not infer
that identical usernames in different systems identify the same person.
Declare field support separately for fetch, create and update through
operation limits, including allowed status transitions and link kinds.
A provider can restrict create to open. An omitted optional field conveys
no observation. Never default it into a change at the other end.

Updates require at least one edit. Omission preserves the field. Null clears
a nullable field. A supplied label set replaces the managed labels, with
an empty array clearing them. Preserve native-only labels and properties.
Reject unsupported requested edits before writing. Report partial or
uncertain effects explicitly and require readback before advancing the
baseline. A success reports observed state, including provider defaults.

## Dependencies

Each entry has a kind, a direction relative to this issue (incoming or
outgoing) and a peer resource reference. For A depending on B, A reports
outgoing Blocks to B. For C parenting A, A reports incoming ParentChild
from C. A Beads store reverses that parent edge at its storage boundary.
Related and Duplicates need independent support. Never silently downgrade
a kind. Use the same orientation as the Issue package for each kind.

Resolve both native identities through the pair table before writing an
edge. For two new issues, create the nodes first and then update the links.
An unknown peer remains unresolved. Never guess by title. Deduplicate by
kind and ordered endpoints. For a symmetric kind, compare unordered pairs.
Reject adding and removing the same edge in one request. Only an explicit
removal authorizes unlink. An empty or partial observation cannot do so.

## Completion and retries

A successful sequence ends with the Protocol terminal Reply. A failed or
truncated walk cannot establish a complete inventory. Even a complete live
walk can miss concurrent inserts. Rescan and directly check known targets.
Absence alone never authorizes issue deletion. This profile makes no
timestamp cursor or snapshot guarantee.

Use the Call idempotency key for writes. An unsupported guard must refuse
before effects. A stale guard must leave the target unchanged. Never retry
unguarded after either failure. Require explicit single-writer selection
for unguarded sync. Replay an uncertain request only with the original
key and arguments after verifying the same caller and durable journal.
Otherwise leave it pending.

## Evidence and open decisions

The [paired experiment](sync-endpoints.md) used Core and Stdlib operations
underneath the adapter. It demonstrated three scalar fields and two link
kinds on GitHub. It did not implement these four package operations.
Test the same sequence against each implementation, including different
IDs, close and reopen, explicit unlink, restart, and a repeat with zero
writes. Also test omitted optional fields, unsupported writes and lost replies.

Decide whether explicit unlink needs a portable removal log for unattended
sync, how a client verifies journal continuity and whether the first
version needs incremental fetch. No automatic delete propagation is assumed.
