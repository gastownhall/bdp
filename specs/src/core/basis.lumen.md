# BDP Basis

Basis defines what a resource is, how to read it over HTTP, and how to
invoke an operation. A client with only a scope URL can discover the
service, list current resources and inspect any resource it can read.
A service can implement those three reads without an invocation engine.

This is a design draft. [Core](core.lumen.md) remains the published
contract. The examples and Lumen shapes below describe the proposed
split and do not enter the release generators.

| Layer | Responsibility |
|---|---|
| Basis | Scope, identity, state, revisions, HTTP, reflection and invocation |
| Core package | The standard operations every full implementation supplies |
| Standard library | Optional operations such as rich queries, graph traversal and batch processing |
| Other packages | Domain types, operations and policy |

A Basis-only reader can serve the mandatory reads. A service claiming the
Core package also offers `call` and supplies that package's required members.
Core uses the same installation, description and invocation rules as any
other package. The ability to call an operation says nothing about which
packages are installed or which writes a caller may perform.

Review the [HTTP surface](#http-surface), [state model](#resources-and-state),
[collection reads](#reading-collections), [changes and backup](#changes-and-backup),
[invocation](#invocation), [shared HTTP rules](#shared-http-rules) and
[package boundary](#package-boundary-and-migration).

## HTTP surface

Paths are relative to the scope base. The first three rows are required.
Each other row is independently advertised. The first format in each row
is the default for a missing `Accept` or `*/*`.

| Method and path | Selection | Success value | Format |
|---|---|---|---|
| `GET /` | — | ServiceDescriptor | JSON |
| `GET /{id}` | `revision` | rep&lt;T&gt; | JSON |
| `GET /-/list` | `after`, `limit` | Array of current representations | JSON, JSONL |
| `GET /{id}/-/revisions` | `after`, `limit` | Page of retained representations | JSON |
| `GET /-/changes` | `after`, `limit` | ChangeEvent records | JSONL, optional SSE |
| `GET /-/types` | — | Array of installed type representations | JSON, JSONL |
| `GET /-/operations` | — | Array of installed operation representations | JSON, JSONL |
| `GET /-/export` | `history` | Backup file | JSONL |
| `POST /{opPath}/-/call` | JSON Request | Reply, possibly preceded by items | Operation's ordered `produces` list |
| `POST /-/import` (provisional) | JSONL backup, `dryRun`, `conflict` | ImportReport | JSON |

A bare `-` segment on the raw path separates a target from an intrinsic.
An empty left side addresses the scope. Match the fence before decoding
segments. Encode a literal hyphen-only ID segment as `%2D`. Preserve the
scope's path prefix when constructing a URL. A scope hosted at
`https://example.org/stores/a/` lists at `https://example.org/stores/a/-/list`.

An ID can span segments. The existence of `projects/acme/issues/42`
implies neither a stored `projects/acme` nor an ownership relationship.
The reserved `sys/` prefix holds system beads, including installed
descriptors. The `bdp/` prefix is reserved for protocol artifacts.
An intrinsic has no bead ID, writable body or independent revision history.

### Start at the scope

`GET /` returns a small JSON document. A browser can follow
`links.serviceMeta` to the capabilities bead using ordinary `show`.
Both discovery reads are available anonymously. Authorization still
applies to resources, reflected declarations, change records and calls.

```json
{
  "version": "0.2.3",
  "base": "https://example.org/stores/a/",
  "links": {
    "serviceMeta": "https://example.org/stores/a/sys/capabilities",
    "changes": "https://example.org/stores/a/-/changes"
  }
}
```

The version above illustrates the existing descriptor shape. The adoption
release is undecided. A descriptor can also carry the scope identity,
spec revision, supported versions, and links to documentation and OpenAPI.

### Capabilities

The `body` of `GET /sys/capabilities` separates scope-wide traits from
the intrinsics supported here. Discover package behavior from installed
members. The presence of an optional intrinsic means the service offers
it. Absence means unsupported. A supported intrinsic may still deny access.

This proposed body describes a versioned service with calls and live
changes. It offers no backup transfer capability.

```json
{
  "scope": {
    "storageClasses": ["durable"],
    "revisionModel": "versioned",
    "idModel": "permanent"
  },
  "basis": {
    "show": {},
    "list": { "maxLimit": 500 },
    "revisions": { "maxLimit": 100 },
    "changes": { "sse": true },
    "types": {},
    "operations": {},
    "call": {}
  }
}
```

```lumen
type ReadLimits { maxLimit?: integer }
type BasisCapabilities {
  show: {},
  list: ReadLimits,
  revisions?: ReadLimits,
  changes?: { sse: bool },
  types?: {},
  operations?: {},
  export?: { history: bool },
  import?: { history: bool },
  call?: {}
}
```

The draft names this member `basis` to distinguish it from the Core
package. The transitional Core contract uses `core`. A server declaring
the older contract keeps its existing spelling. A future package catalog
can describe versions and package-wide guarantees separately. Neither
bootstrap nor descriptor discovery depends on a package bead.

## Resources and state

### References and representations

Keep the existing `ref<T>` and `rep<T>` wire shapes. T describes the body.
On the wire a reference contains the resource identity, and a representation
adds its type, body and any supplied sidecars. In the excerpts below
`?` marks an optional member. The shared named types retain their existing
[Core definitions](core.lumen.md).

```lumen
type Scope is null | BdpScope | "uri"
type ResourceId { scope?: Scope, id: string, rev?: Rev }
type ResourceRef is ResourceId
type ref<T> is ResourceRef
type rep<T> {
  id: ResourceId,
  authority?: Authority,
  type: PathString,
  body: T,
  metadata?: Metadata,
  provenance?: Provenance,
  createdAt?: Timestamp,
  storageClass?: StorageClass,
  retired?: bool
}
type Resource is rep<any>
```

An absent or null scope means the current store. A BDP scope URL
qualifies a remote ID. With scope `"uri"` the ID is itself an absolute
URI. A reference is data. Reading a representation does not instruct
the service or the client to dereference its contents.

For example, an unpinned reference `{"id":"issues/42"}` resolves to the
current state. Here is one possible response to `GET /issues/42`.

```json
{
  "id": { "id": "issues/42", "rev": "r7" },
  "type": "issue/task",
  "body": { "title": "Check the export", "priority": 2 }
}
```

The pair of defining authority and type path identifies the type.
A bead has a structured body. A content resource uses a media type.
An operation may accept writable properties and compute a new state.
Its arguments need not equal the resulting representation. The service
sets identity, revision, read-only fields and recorded provenance.
Preserve stored JSON values exactly, including integer magnitude.

### Revisions and lifetime

On a versioned scope each committed state change creates a new revision
of that ID. A no-op leaves the revision unchanged. Compare revision
tokens for equality only. A revision identifies immutable stored state.
Computed values can vary independently and do not themselves mint
revisions. A response validator covers the actual selected representation.

| Read | Result |
|---|---|
| `GET /issues/42` | Current live representation |
| `GET /issues/42?revision=r7` | The retained revision for this ID, even after a later update |
| `GET /issues/42/-/revisions` | The retained history if advertised |

A versioned scope has permanent IDs. Deletion creates a tombstone
with `retired: true` and `body: null`. An unpinned read of the retired ID
returns 410. A pin to the tombstone reads that untyped revision. A pin
to an earlier retained state continues to work. Revival, where a package
permits it, continues the same identity. A different resource cannot
inherit the ID. An unknown ID or unavailable revision returns 404.

Unversioned scopes mint no stored revisions and offer no historical
reads. They can advertise reusable IDs. A service-computed resource such
as the capabilities bead can expose a validator without creating a
pinnable revision. Durable state participates in backup. Ephemeral state
has a bounded lifetime. Intrinsic beads describe service-computed state
and do not enter stored history or the durable change log.

Revision provenance records principals, inception, commit time and,
when available, the previous revision, message and metadata. Inception
describes the start of the current period of existence. An ordinary
update preserves it. A caller can supply attestations, a message and
metadata in the request body. Only the service records authenticated
identity and commit facts.

### Relationships and names

A relationship is a resource with its own ID, revision and typed
`source` and `target` references. Its type declares endpoint constraints
and any uniqueness or graph rules. Creating or deleting an edge does
not by itself revise either endpoint. The relationship type that declares
`unique` determines which refinements share the endpoint key.

Deletion policy follows structural edges. A declared cascade can remove
the dependent relationship. A dangling relationship can retain a
reference to a retired endpoint. An ordinary reference in a body or in
metadata creates no cascade. Sharing an ID prefix has no deletion effect.

Where supported, an alias is a stored bead at `sys/aliases/{name}`
with one local target. It has its own history. Alias resolution is a
single hop. Listing returns the alias bead under its own ID and does
not synthesize another copy of its target.

## Reading collections

The three meanings of `after` are deliberately distinct. Each excludes
the supplied position. A supplied `limit` is a positive integer. For
list and history a service may clamp it to the advertised maximum.
Reject malformed controls with 400. Never silently restart a traversal.

| Read | Value of `after` | What stays fixed |
|---|---|---|
| List | Full local ID | ID ordering only |
| Revisions | Opaque cursor supplied by the service | History of one ID at the opening read |
| Changes | Decimal ordinal | Position in the scope log |

### GET /-/list

Return whole current representations of visible resources in ascending
order of full ID, once per ID. Include system beads. Omit retired IDs.
There is one flat list. Filtering, projection, alternate sort orders and
graph navigation belong to package operations.

Compare the UTF-8 bytes of the stored ID in unsigned lexicographic order.
Use the same comparison for ordering and for the exclusive lower bound.
Decode the query value once. Do not compare percent-encoded spellings,
fold case, or order path segments separately. The bound need not exist.

For a scope whose visible IDs are `a`, `a/b/c`, `a/d` and
`sys/capabilities`, a reader can proceed as follows.

| Request | IDs in the returned representations |
|---|---|
| `GET /-/list?limit=2` | `a`, `a/b/c` |
| `GET /-/list?limit=2&after=a%2Fb%2Fc` | `a/d`, `sys/capabilities` |
| `GET /-/list?limit=2&after=sys%2Fcapabilities` | Empty |

When `limit` is absent the service chooses a positive window size. Return
at least one item whenever a visible ID remains beyond the bound.
Read each window against live state. Continue with the last returned
`id.id` until an empty response. A short window alone need not signal
completion. Deleting the boundary ID does not invalidate it. A new ID
below the boundary is missed. A later ID can appear with its newest
state. Forward traversal never returns the same ID twice. It supplies
neither a snapshot nor a safe starting position for replication.

JSON returns an array, empty as `[]`. JSONL returns one complete
representation per LF-terminated line, empty as zero lines. Neither
encoding adds a page envelope or terminal invocation reply.

### GET /{id}/-/revisions

Return retained resource states for this ID in commit order, oldest
first, including tombstones. A deleted ID still has history. Only
the resource suffix is defined. No global ordering of revisions is
needed for this read.

```lumen
type Cursor is string
type Page<T> { items: [T], cursor?: Cursor }
```

The JSON result is a `Page<Resource>`. JSON is the only history format
in this draft so a non-final page can always carry its cursor. Capture the history at the first
request. Return a cursor exactly when more states remain. Repeat the
same URL with `after` set to that opaque cursor. A different positive
limit is allowed. Keep the caller, target and snapshot fixed. A wrong
target or malformed cursor faults 400. If the snapshot expires, return
410 with `cursor-expired`. Discard the failed walk before starting a new
one. Never compare a cursor with a revision token.

### GET /-/types and GET /-/operations

These two optional reads let a browser inspect installed declarations
without invoking code. Each returns all visible installed descriptors
of its kind as a JSON array or JSONL, using the same item framing as
list. Include each installation once. An empty result is a successful
read. A client can inspect a known descriptor by ID even if the scope
offers neither collection.

| Read | Item | Information carried in the body |
|---|---|---|
| `GET /-/types` | `rep<BeadType>` | Member identity, body schema, parent and supertypes. Relationship types also describe endpoints and constraints. |
| `GET /-/operations` | `rep<Operation>` | Member identity, signature, effects and response formats |

Installed members live at `sys/packages/{binding}/{memberName}`.
The service resolves the member's `packageAuthority` and `memberName`.
Together they give portable identity. The local binding supplies the
address. The descriptor envelope's authority identifies the type of
the descriptor itself. Multiple local bindings can expose the same
member at different addresses.

For example, a client can inspect `GET /sys/packages/stdlib/query` and
call `POST /sys/packages/stdlib/query/-/call` under the default binding.
The descriptor's returned ID determines the actual path. A transient
operation also exposes its signature at its own ID while callable. It
does not appear in the installed collection. Reading a descriptor
grants no execution rights.

## Changes and backup

### GET /-/changes

Read the scope log in increasing ordinal order. This is a scope read
only. Every committed resource change has one durable event per affected
resource per commit, including changes applied by replication. Multiple
edits to the same resource in one commit yield one event. A failed
attempt that committed nothing and a no-op produce no resource events.
Any changes already committed remain visible even if a later step fails.

A `ChangeEvent` carries an ordinal, commit time and transaction. Events
in one transaction share its identity. A resource event identifies the
subject and, when versioned, its new revision. Creation carries the
post-image. An update carries the post-image or a declared delta.
Retirement carries the tombstone identity and provenance. A reader unable
to apply a delta can read the pinned state where available. Unsafe calls
can also produce the frame events described under invocation.

Ordinals are positive integers. Gaps are legal. Zero denotes the
position before the first event. Without `after`, start at the earliest
retained event. With `after`, return only events strictly beyond it.
The difference matters after compaction. An explicit `after=0` asks
for the complete history of the log. If retention prevents the requested
continuation, refuse with 410 `cursor-expired` before delivery. An
expired reader needs a new baseline to recover without a gap.

| Request | End of response |
|---|---|
| `GET /-/changes?after=42` | JSONL through the head observed when the read began |
| Same request with `Accept: text/event-stream` | Catch up and follow new commits until disconnected |
| Either with `limit=10` | Stop after at most ten delivered events. JSONL can finish earlier at its starting head. |

SSE requires `changes.sse: true`. Send the decimal ordinal as the event
ID and the event's JSON as data. On reconnect a valid `Last-Event-ID`
replaces the original `after`. For example, after event 57 on a stream
opened at 42, resume strictly beyond 57. Validate the position even if
the log is empty. A resumed request has a new limit.

Each JSONL event ends in LF. Require explicit HTTP completion framing
for a finite catch-up. On interruption, resume after the last complete
event the consumer has applied. A timeout cannot establish that the reader
caught up. Neither format carries a terminal `Reply`. Send
`Cache-Control: no-store` and `Vary: Accept`.

### GET /-/export

Capture one consistent snapshot of the scope's durable resources.
Return one `application/jsonl` backup. The default carries current state.
Where advertised, `history=true` carries retained revisions and tombstones
in replay order. A historical export reads the revision store even when
the change log has been compacted. List is unsuitable for this job
because successive windows see different states.

```lumen
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  changeOrdinal?: Ordinal
}
type ExportEnd { kind: "export-end", count: integer }
type ExportRecord is ExportBegin | Resource | ExportEnd
```

For example, a new scope offering changes with no durable records
and no events can return this complete backup.

```jsonl
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","changeOrdinal":0}
{"kind":"export-end","count":0}
```

The service emits one opening record, one line per resource state and
one closing record. The count excludes the two framing records. Reject
a missing or duplicate boundary, a count mismatch, a record after the
end or a truncated HTTP body. Completion requires both the closing record
and a clean transport end.

The export cursor identifies the snapshot. When the scope exposes
changes, it also supplies `changeOrdinal` at that same commit boundary.
It is the last assigned log position, zero only before the first event.
Omit it when changes are unavailable. A file record's ordinal is its
position within the backup and has no relation to a log ordinal.

#### Copy current state and follow

1. Request a complete export. Suppose the opening record contains
   `changeOrdinal: 42`.
2. Stage the records, verify the closing count and complete the baseline.
   Commits during transfer cannot move the cut.
3. Read `GET /-/changes?after=42`. The first available change might be
   45. Use SSE to stay connected or JSONL for a finite catch-up.
4. Persist progress with the effects of applying each event. If a reader
   cannot do that atomically, it must tolerate redelivery. A 410 requires
   a fresh baseline or another proven source of the missing events.

This procedure assumes the same source scope and visibility throughout.
An export alone cannot promise that the log will retain the cut until
the transfer finishes.

The Basis draft uses a single file per request. The transitional Core
wire also supports chunked backup with `BDP-Cursor`, `after` and `limit`
and spells the history switch `revisions`. Those export cursors remain
separate from change ordinals.

### POST /-/import

> **Open** — Keep this provisional transfer intrinsic until the package
> alternative can consume a backup incrementally. Moving it to an
> operation requires settling the input contract first.

Send one complete backup as `application/jsonl`. Preserve source IDs.
Do not follow arbitrary references or rewrite identifiers during import.
Apply the same authorization, type and integrity rules that govern the
destination. Report results in JSON. A client cannot infer completion
from the number of bytes uploaded.

| Parameter | Default | Meaning |
|---|---|---|
| `dryRun` | `false` | Validate and report what would happen without publishing any changes |
| `conflict` | `fail` | Stop on conflict, `skip` the conflicting record or request `replace` |

```lumen
type ImportConflict {
  ordinal: Ordinal,
  id?: ref<any>,
  revision?: Rev,
  reason: string
}
type ImportReport {
  imported: integer,
  skipped: integer,
  conflicts: [ImportConflict]
}
```

Count resource records starting at one. Report each conflict at its
file position, even if several revisions share an ID. In a dry run
the counts are predictions. Validation creates no revision, publishes
no change and reserves no ID. Concurrent writes can change the real
outcome. Reapplying an identical record is harmless. The same pinned
identity with different stored state is a conflict. Replacement can
never change what an existing pin means.

#### Restore decisions still open

> **Open** — The following choices affect backup compatibility and are
> independent of array delivery on calls.

- **Inception.** Does a current-state import mint a destination revision
  with `inception: "import"` and retain source provenance separately?
  What must faithful history restore preserve about revision tokens,
  original inception, timestamps, previous revisions and transactions?
- **Forks.** The destination has `r1 → r2`. The file supplies
  `r1 → r3`. Can replacement retain both branches and designate one
  current head, or must a linear store refuse it? A pin to `r2` must
  never start resolving to `r3`.
- **Latest state from history.** Can the exporter tell which revision
  is current at the cut while writing each record? A marker on the file
  record would let a reader discard earlier revisions in one pass,
  including when the last state is a tombstone. Grouping records by ID
  permits one-record lookahead but can lose cross-ID commit order.
  Decide whether to support this conversion before changing the file shape.
- **Failure boundary.** Decide whether a malformed tail, conflict or
  interruption leaves committed prefixes, how a caller reconciles them,
  and whether a resume contract is needed. A partial file cannot count
  as a successful restore.

## Invocation

### POST /{opPath}/-/call

One HTTP binding serves every operation. The target is the operation
bead's path in the scope. A client that knows the contract can invoke
it without first fetching the descriptor. The same rules apply to an
installed operation and to a callable created at runtime.

```lumen
type OutputFormat is "json" | "jsonl" | "sse"
type Operation is PackageMember {
  signature: Signature,
  produces?: [OutputFormat],
  pure?: bool,
  safe?: bool,
  idempotent?: bool,
  atomic?: bool
}
type Request {
  arguments: [{ name: string, value: any }],
  causedBy?: Cause,
  calledBy?: CallId,
  provenance?: CallerProvenance,
  idempotencyKey: IdempotencyKey,
  metadata?: Metadata
}
type Reply {
  outcome: Outcome<any, any>,
  cause: Cause,
  callId: CallId,
  transaction?: Transaction,
  metadata?: Metadata
}
```

A signature describes named parameters, their schemas and requiredness,
the success schema, and any declared failure schema. Tool metadata stays
with the declaration it describes. Omitted effect markers mean unknown.
A pure operation is safe. A safe operation commits no writes.

Send a single `application/json` Request. Bind each argument by name
once. Validate required arguments, defaults and values against the
signature before dispatch. Use an empty array for no arguments.
Provenance and metadata travel in the body. The credential terminates
at the service. The caller's assertions cannot supply authenticated
identity or service-set commit facts.

The service assigns a call ID for the invocation. A cause correlates
the work it initiates. Parent links describe causality. Transaction
identity describes effects committed together. Calling another
operation does not by itself make the two operations atomic.

### Choose the response format

An operation returning `[T]` or `Result<[T], E>` can offer streaming
delivery. Its reflected success schema remains `Array` with the schema
of T as its element. An array inside a record or on the failure arm
does not enable streaming. A nested array result `[[T]]` delivers one
whole inner array per item.

```lumen
---extern.bdp.produces: [json, jsonl, sse]
fn matches(prefix: string) -> [integer]
```

Reflect the ordered list as `Operation.produces`. It is nonempty,
contains no duplicates and defaults to `[json]`. Only advertise JSON
for results that can finish. The client supplies `Accept`. Choose the
most preferred acceptable format, breaking ties in declaration order.
Reject an unacceptable selection with 406 before dispatch. A package
can choose its offered formats but cannot change their framing.

| Format | Content-Type | Success |
|---|---|---|
| `json` | `application/json` | One Reply containing the actual result, including the entire array |
| `jsonl` | `application/jsonl` | LF-terminated items and a final unterminated Reply |
| `sse` | `text/event-stream` | Ordinary message events and a final event named `reply` |

This request invokes the member installed under the binding `demo`.

```http
POST /sys/packages/demo/matches/-/call HTTP/1.1
Host: example.org
Content-Type: application/json
Accept: application/jsonl
Content-Length: 74

{"arguments":[{"name":"prefix","value":"ab"}],"idempotencyKey":"search-7"}
```

The JSONL response body below ends at the last closing brace. The
newline used to close the Markdown fence is outside the body.

```jsonl
17
23
{"callId":"c7","cause":"a1","outcome":{"kind":"success","value":null}}
```

The same delivery in SSE ends with a blank line after the reply event.

```text
data: 17

data: 23

event: reply
data: {"callId":"c7","cause":"a1","outcome":{"kind":"success","value":null}}

```

Each item is exactly a T, even if T itself looks like a Reply. For
JSONL, emit each complete LF-terminated line as an item immediately.
Only the unterminated tail at a clean HTTP end can be the Reply. Use
explicit HTTP completion framing. A syntactically complete tail followed
by a missing final HTTP chunk cannot establish success. For SSE stop
on the dispatched `reply` event. No data may follow settlement.

A streamed success uses `value: null` because its array elements were
delivered separately. Validate each item against T and the terminal
marker separately. A successful empty stream still sends its Reply.
This binding adds no new sequence type, streamed input or generic
continuation mechanism. An operation can declare a page result and
a continuation parameter when its domain needs them.

### Dispatch, failure and retry

| Observation | Meaning |
|---|---|
| Bare Problem before dispatch | The operation never ran |
| JSON Reply with success | HTTP 200, including a call that created a resource |
| JSON Reply with failure | HTTP 409 with the declared error E |
| JSON Reply with fault | The enclosed Problem supplies the HTTP status |
| Stream starts with HTTP 200 | Items can be consumed provisionally |
| Terminal Reply | The final outcome is success, failure, fault or cancellation |
| Missing or invalid settlement after dispatch | Outcome unknown |

Before streaming, return an unsuccessful outcome in the ordinary JSON
Reply. After streaming starts, the terminal Reply carries any late
failure, fault or cancellation. The status cannot change. An item count,
including zero, never establishes success. Do not automatically retry
on disconnect or on status alone. A 401 inside a dispatched fault differs
from a bare pre-dispatch authentication refusal.

Reusing the same key for the same invocation must protect against
duplicate effects. Basis does not require keeping the delivered items.
Result recovery belongs to the operation. A changed response preference
alone cannot authorize a second write.

> **Open** — Proposed retry rule. Scope keys by caller, scope and
> operation. Bind a key to the logical arguments independent of the
> requested encoding. Refuse incompatible reuse before dispatch. If
> the effect is known but the original result cannot be recovered,
> signal that explicitly. Never synthesize an empty success. Settle
> the retention window, in-flight response and exact recovery signal.

### Unsafe calls in the log

When changes are offered, an unsafe operation opens a `CallEnter` frame
and closes it with `CallLeave`. Unknown safety is treated as unsafe.
Safe calls produce neither frame. Keep committed resource events
independent of whether the client received the reply.

> **Open** — Proposed frame rule. Close the frame when execution settles,
> even if the reader disconnected. Disconnection alone says nothing
> about cancellation. For a streamed success, retain the terminal
> outcome with its null marker and identify streamed delivery explicitly
> so a log reader can distinguish a genuine null result. Decide whether
> to suppress array payloads for JSON delivery too. The log should not
> become a result archive or expose results to unauthorized readers.

## Shared HTTP rules

Use the actual media type in `Content-Type`. Honor media ranges and
quality exclusions. Name representation-selecting headers in `Vary`,
including `Accept` on negotiated responses and `Origin` when applicable.
For cross-origin clients, explicitly allow the request headers a supported
read needs and expose response headers a reader needs for continuation.
An origin policy cannot confer permission to read or invoke a resource.

Discovery, point reads and finite collections can use validators.
A current-state validator must change when the selected representation
changes. A pin fixes stored state, but caller visibility, computed
properties and representation format can still affect the response.
Do not serve one caller's private result to another. A client that
needs current state after a write revalidates the unpinned read. An
operation POST does not invalidate unrelated cached URLs automatically.
Use `no-store` for history pages with expiring cursors, changes and calls.

Outside a dispatched call, faults use `application/problem+json`.
A Problem carries `type`, `title`, `status`, `code` and `retry`. Optional
`detail` and `instance` describe the occurrence. A client branches on
the stable code. The retry hint does not override invocation safety.

| Status | Condition |
|---|---|
| 400 | Invalid parameter, malformed request or mismatched continuation |
| 401 or 403 | Authentication required or access denied |
| 404 | Unknown target or unknown intrinsic |
| 406 | No acceptable response format |
| 410 | Retired resource or expired continuation, distinguished by code |
| 415 | Unsupported request media type |
| 501 | Recognized capability absent from this scope |

## Package boundary and migration

A package operation has one address per installation. A CLI
command uses the operation name, with package qualification where needed.
CLI presentation, local files and process lifetime controls do not add
transport parameters. All HTTP semantics above belong to Basis.

| Concern | Destination |
|---|---|
| Create, update, delete | Required Core operations using ordinary call requests and replies |
| Optimistic concurrency | An unpinned target and optional `ifRevision` in the operation arguments |
| Upsert | An explicit policy of the owning write operation |
| Rich selection, sorting, projection and traversal | Library operations |
| Bulk backup and replay | Scope export and changes, with import placement still open |

A generic write must honor the target type's registered behavior and
integrity rules. A typed entry point cannot bypass those rules. The
package defines how it validates a new type, proposes an ID, handles
conflicts, reports per-item effects and supports dry runs. A dry run
performs no write. Its result cannot guarantee that a later invocation
will see the same state.

The transition keeps the existing write primitives and `enumerate`
available while package replacements land. The final Basis surface has
no dedicated create, put, patch, delete or enumerate route. Browser
bootstrap and reflection can ship independently. Streamed inputs and
a distinct sequence type are separate future design work.
