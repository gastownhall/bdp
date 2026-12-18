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

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteHttpUrl is string
```

## References and representations

```lumen!
type ref<T> is ResourceRef
```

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

```lumen!
type Resource is rep<any>
```

A tombstone is an untyped `Resource`. Its envelope retains the last live
`type` and any `authority`, but its body is null. Check `retired` before
decoding the body. An earlier tombstone pin still reads that tombstone
after revival.

## State and revisions

```lumen!
type RevisionModel is "versioned" | "unversioned"
```

```lumen!
type IdModel is "permanent" | "reusable"
```

## Pinned and unpinned references

```lumen!
type pinned<T>   is ref<T> { rev: Rev }
```

```lumen!
type unpinned<T> is ref<T> { rev?: null }
```

## Storage classes and resource lifetime

```lumen!
type StorageClass is union {
  "durable"
  "ephemeral"
  "intrinsic"
}
```

## Metadata and provenance

```lumen!
---jsonschema: { format: "date-time" }
type Timestamp is string
```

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

```lumen!
type Principal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ],
  basis:        IdentityBasis,
  authority?:   AbsoluteUri
}
```

```lumen!
---jsonschema: { open: true }
type IdentityBasis is union {
  "writer-supplied"
  "channel-authenticated"
  "unknown"
}
```

## Status codes and problems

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

```lumen!
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable" | "not-acceptable"
```

## Discovery · `GET /`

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

```lumen!
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
}
```

```lumen!
type ServiceLinks {
  serviceMeta: AbsoluteHttpUrl,
  serviceDoc?:  AbsoluteHttpUrl,
  changes?:     AbsoluteHttpUrl
}
```

## Revision history · `GET /{id}/-/revisions`

```lumen!
type Cursor is string
```

## Changes · `GET /-/changes`

```lumen!
type Ordinal is integer
```

```lumen!
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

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

```lumen!
type ResourceChange is ChangeEnvelope {
  subject:           ResourceId,
  subjectType?:      PathString,
  subjectAuthority?: Authority
}
```

```lumen!
type Created is ResourceChange {
  representation: Resource
}
```

```lumen!
type Updated is ResourceChange {
  content: ChangeContent
}
```

```lumen!
type Deleted is ResourceChange {
  provenance: Provenance
}
```

```lumen!
type ChangeContent is union {
  full  { representation: Resource }
  patch { patch: JsonPatch, provenance: Provenance }
}
```

```lumen!
type JsonPatchOp {
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  path:   string,
  value?: any,
  from?:  string
}
```

```lumen!
type JsonPatch is [ JsonPatchOp ]
```

## Arguments and request context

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

```lumen!
type CallerProvenance {
  principals?: [ CallerPrincipal ],
  message?:    string,
  metadata?:   Metadata
}
```

```lumen!
type CallerPrincipal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ]
}
```

## Results, outcomes and replies

```lumen!
type Result<T, E> is union {
  success { value: T }
  failure { error: E }
}
```

```lumen!
---jsonschema: { open: true }
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

```lumen!
type Reply {
  outcome:      Outcome<any, any>,
  cause:        Cause,
  callId:       CallId,
  transaction?: Transaction,
  metadata?:    Metadata
}
```

## Correlation and causality

```lumen!
type Cause       is string
type CallId      is string
type Transaction is string
```

## Idempotency and retries

```lumen!
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,256}$" }
type IdempotencyKey is string
```

## Invocation and the change log

```lumen!
type CallEnter is ChangeEnvelope {
  operation: ref<Operation>
}
```

```lumen!
type CallLeave is ChangeEnvelope {
  outcome: Outcome<any, any>
}
```

## The backup format

```lumen!
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  changeOrdinal?: Ordinal
}
```

```lumen!
type ExportRecord is ExportBegin | Resource | ExportEnd
```

```lumen!
type ExportEnd {
  kind:  "export-end",
  count: integer
}
```

## Import · `POST /-/import`

```lumen!
type ImportPolicy is "fail" | "skip" | "replace"
```

```lumen!
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

```lumen!
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ]
}
```

## Service capabilities

```lumen!
type Capabilities is Bead {
  scope: ScopeCapabilities,
  basis: BasisCapabilities
}
```

## Scope capabilities

```lumen!
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  aliases?:       AliasCaps
}
```

## Intrinsic capabilities

```lumen!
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
