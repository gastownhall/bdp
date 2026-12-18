---
distribution: BDP
status: candidate
implementation: partial
---

# Core wire formats

These declarations complete the [Protocol](../../protocol.lumen.md) contract.
Use the shared values of the [type system](../package/package.lumen.md).
The five data operations are declared in [Core](core.lumen.md).

```lumen!
using package
```

## Scopes and identifiers

### AbsoluteHttpUrl

An absolute HTTP or HTTPS URL locates a service or a resource.

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteHttpUrl is string
```

## References and representations

### ref

A reference identifies a resource. The type argument expresses the caller’s intended use.

```lumen!
type ref<T> is ResourceRef
```

### rep

A representation combines a resource identity and its body with the service’s account of that state.

```lumen!
type rep<T> {
  id:            ResourceId
  authority?:    Authority
  type:          PathString
  body:          T
  metadata?:     Metadata
  provenance?:   Provenance
  createdAt?:    Timestamp
  storageClass?: StorageClass
  retired?:      bool
}
```

### Resource

This is the representation used when the body type is unknown.

```lumen!
type Resource is rep<any>
```

#### Requirements

##### [wire-tombstone] Decode retired representations

A tombstone is an untyped `Resource`. Its envelope retains the last live
`type` and any `authority`, but its body is null. Check `retired` before
decoding the body. An earlier tombstone pin still reads that tombstone
after revival.

## State and revisions

### RevisionModel

The revision model tells readers whether the scope assigns revision tokens.

```lumen!
type RevisionModel is "versioned" | "unversioned"
```

### IdModel

The identity model tells clients whether retired IDs can be reused.

```lumen!
type IdModel is "permanent" | "reusable"
```

## Pinned and unpinned references

### pinned

A pinned reference selects one revision of the resource.

```lumen!
type pinned<T>   is ref<T> { rev: Rev }
```

### unpinned

An unpinned reference addresses the resource without selecting a revision.

```lumen!
type unpinned<T> is ref<T> { rev?: null }
```

## Storage classes and resource lifetime

### StorageClass

The storage class describes how the scope retains the resource.

```lumen!
type StorageClass is union {
  "durable"
  "ephemeral"
  "intrinsic"
}
```

## Metadata and provenance

### Timestamp

A timestamp identifies an instant using the date-time format.

```lumen!
---jsonschema: { format: "date-time" }
type Timestamp is string
```

### Provenance

Provenance records the principals, origin and time of a committed state.

```lumen!
type Provenance {
  principals:        [ Principal ],
  inception:         "create" | "import" | "revive" | "unknown",
  committedAt:       Timestamp,
  previousRevision?: Rev,
  message?:          string,
  metadata?:         Metadata
}
```

### Principal

A principal identifies a participant and the basis for that attribution.

```lumen!
type Principal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ],
  basis:        IdentityBasis,
  authority?:   AbsoluteUri
}
```

### IdentityBasis

This value distinguishes caller assertions from identities authenticated by the channel.

```lumen!
---jsonschema: { open: true }
type IdentityBasis is union {
  "writer-supplied"
  "channel-authenticated"
  "unknown"
}
```

## Status codes and problems

### Problem

A problem describes a fault, its HTTP status and when a retry might be useful.

```lumen!
type Problem {
  type:      AbsoluteUri,
  title:     string,
  status:    integer,
  code:      ProblemCode,
  retry:     "never" | "after-state-change" | "after-delay",
  detail?:   string,
  instance?: AbsoluteUri,
  ...: any
}
```

### ProblemCode

This code lets clients recognize a fault without parsing its human-readable detail.

```lumen!
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable" | "not-acceptable"
```

## Discovery · `GET /`

### ServiceDescriptor

The scope root identifies the protocol version and links to discovery resources.

```lumen!
type ServiceDescriptor {
  version:   SemVer,
  about?:    Markdown,
  revision?: Rev,
  supportedVersions?: [ SupportedVersion ],
  scope?: BdpScope,
  base?:  AbsoluteHttpUrl,
  links:  ServiceLinks
}
```

### SupportedVersion

A version advertisement pairs a protocol version with its specification.

```lumen!
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
}
```

### ServiceLinks

The service metadata link locates capabilities. Other links can identify documentation and the change log.

```lumen!
type ServiceLinks {
  serviceMeta: AbsoluteHttpUrl,
  serviceDoc?:  AbsoluteHttpUrl,
  changes?:     AbsoluteHttpUrl
}
```

## Revision history · `GET /{id}/-/revisions`

### Cursor

A cursor carries the position from which a traversal can continue.

```lumen!
type Cursor is string
```

## Changes · `GET /-/changes`

### Ordinal

An ordinal orders events within one change log.

```lumen!
type Ordinal is integer
```

### ChangeEvent

Each event describes a resource change or an invocation boundary.

```lumen!
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

### ChangeEnvelope

All events carry an ordinal, time and transaction identity. Correlation fields connect an event to the work that caused it.

```lumen!
type ChangeEnvelope {
  ordinal:      Ordinal,
  at:           Timestamp,
  transaction:  Transaction,
  cause?:       Cause,
  causedBy?:    Cause,
  callId?:      CallId,
  calledBy?:    CallId
}
```

### ResourceChange

A resource event identifies the affected resource and can include its type and authority.

```lumen!
type ResourceChange is ChangeEnvelope {
  subject:           ResourceId,
  subjectType?:      PathString,
  subjectAuthority?: Authority
}
```

### Created

Creation records the initial representation.

```lumen!
type Created is ResourceChange {
  representation: Resource
}
```

### Updated

An update records the changed state as a representation or a patch.

```lumen!
type Updated is ResourceChange {
  content: ChangeContent
}
```

### Deleted

Deletion records the provenance of the retirement.

```lumen!
type Deleted is ResourceChange {
  provenance: Provenance
}
```

### ChangeContent

A full change carries a representation. A delta carries a JSON Patch and provenance.

```lumen!
type ChangeContent is union {
  full  { representation: Resource }
  patch { patch: JsonPatch, provenance: Provenance }
}
```

### JsonPatchOp

One patch step identifies its operation, destination and any required source or value.

```lumen!
type JsonPatchOp {
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  path:   string,
  value?: any,
  from?:  string
}
```

### JsonPatch

A JSON Patch applies its steps in array order.

```lumen!
type JsonPatch is [ JsonPatchOp ]
```

## Arguments and request context

### Request

A Call request separates named operation arguments from caller context and retry information.

```lumen!
type Request {
  arguments:      { ...: any },
  causedBy?:      Cause,
  calledBy?:      CallId,
  provenance?:    CallerProvenance,
  idempotencyKey?: IdempotencyKey,
  metadata?:      Metadata
}
```

#### Requirements

##### [wire-arguments] Use named arguments

Bind arguments by name as defined in [Protocol §5.3](../../protocol.lumen.md#s5-3).

### CallerProvenance

A caller can supply attribution, a message and metadata with an invocation.

```lumen!
type CallerProvenance {
  principals?: [ CallerPrincipal ],
  message?:    string,
  metadata?:   Metadata
}
```

### CallerPrincipal

This is the caller’s account of a participant in the operation.

```lumen!
type CallerPrincipal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ]
}
```

## Results, outcomes and replies

### Result

An operation can return a success value or a declared domain failure.

```lumen!
type Result<T, E> is union {
  success { value: T }
  failure { error: E }
}
```

### Outcome

The final outcome includes domain results, protocol faults and cancellation.

```lumen!
---jsonschema: { open: true }
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

### Reply

A reply identifies the invocation and its cause alongside the final outcome.

```lumen!
type Reply {
  outcome:      Outcome<any, any>,
  cause:        Cause,
  callId:       CallId,
  transaction?: Transaction,
  metadata?:    Metadata
}
```

#### Requirements

##### [wire-outcome] Report a final outcome

Apply the [result and streaming rules](../../protocol.lumen.md#s5-4) when reporting the final outcome.

## Correlation and causality

### Cause

A cause identifies the work that initiated a chain of operations.

```lumen!
type Cause       is string
```

### CallId

A call ID correlates a single invocation with its reply and events.

```lumen!
type CallId      is string
```

### Transaction

A transaction token groups effects that committed together.

```lumen!
type Transaction is string
```

## Idempotency and retries

### IdempotencyKey

A caller uses the same opaque key when retrying one logical invocation.

```lumen!
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,256}$" }
type IdempotencyKey is string
```

#### Requirements

##### [wire-key] Protect accepted keys

Apply the [retry requirements](../../protocol.lumen.md#s5-8) to every accepted key.

## Invocation and the change log

### CallEnter

The opening event identifies the operation that began execution.

```lumen!
type CallEnter is ChangeEnvelope {
  operation: ref<Operation>
}
```

### CallLeave

The closing event records the outcome when execution settles.

```lumen!
type CallLeave is ChangeEnvelope {
  outcome: Outcome<any, any>
}
```

## The backup format

### ExportBegin

The first record identifies the source scope and snapshot position.

```lumen!
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  changeOrdinal?: Ordinal
}
```

### ExportRecord

A backup contains a beginning record, resource records and an end record.

```lumen!
type ExportRecord is ExportBegin | Resource | ExportEnd
```

### ExportEnd

The final record reports the number of resource records in the backup.

```lumen!
type ExportEnd {
  kind:  "export-end",
  count: integer
}
```

## Import · `POST /-/import`

### ImportPolicy

The policy selects how import handles a conflict.

```lumen!
type ImportPolicy is "fail" | "skip" | "replace"
```

### ImportConflict

A conflict identifies the input record and explains why it could not be applied.

```lumen!
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

### ImportReport

The report summarizes imported and skipped records and describes conflicts.

```lumen!
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ]
}
```

## Service capabilities

### Capabilities

The capabilities resource combines scope properties with the supported Protocol intrinsics.

```lumen!
type Capabilities is Bead {
  scope: ScopeCapabilities,
  basis: BasisCapabilities
}
```

#### Requirements

##### [wire-capabilities] Report the offered intrinsics

Apply the [capabilities requirements](../../protocol.lumen.md#s7-1) to the live capabilities resource.

## Scope capabilities

### ScopeCapabilities

Scope properties describe storage, revision and identity behavior and optional alias support.

```lumen!
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  aliases?:       AliasCaps
}
```

## Intrinsic capabilities

### ReadLimits

An advertised limit bounds a read window.

```lumen!
type ReadLimits { maxLimit?: integer }
```

### BasisCapabilities

Each entry describes an intrinsic offered by this service.

```lumen!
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
