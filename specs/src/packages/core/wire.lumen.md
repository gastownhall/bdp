---
distribution: BDP
status: candidate
implementation: partial
---

# Core wire formats

These declarations complete the [Protocol](../../protocol.lumen.md) contract.
Use the shared values of the [type system](../model/model.lumen.md).
The operations are declared in [Core](core.lumen.md).

```lumen!
using model
```

## Core union tags

A tagged Core arm MUST carry one string `kind` alongside its payload
fields. Use the exact wire spelling when the contract specifies one.
Otherwise take the arm label, insert a hyphen before every noninitial
ASCII uppercase letter, then lowercase ASCII letters. Match the result
case-sensitively. Do not accept the source spelling as an alias.
An arm included from another tagged union retains its original tag and
payload. For example, `Outcome` carries `success` directly from `Result`,
without an enclosing `result` tag.

This convention applies to Core tagged arms, including the named
[ChangeEvent](#changeevent) records below. It does not add a tag to
every union of records. Preserve literal values, explicitly specified
tags in other contracts and ordinary data such as property names.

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
  current?:      bool
  transaction?:  Transaction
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

##### [wire-backup-context] Keep snapshot facts out of stored state

On history export, `current` identifies the head at the cut, including
a retired head. `transaction` identifies the source commit. Both fields
are required on history export and optional on current-state export.
An absent marker never identifies a head. On Show and List omit both
envelope fields as specified in [Protocol §6](../../protocol.lumen.md#s6-1).
These are contextual fields. Neither changes stored revision identity
nor grants permission to set commit facts through ordinary writes.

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
It MUST omit `rev`. A present `rev`, including `rev: null`, is invalid.
The optional refinement below intersects with the inherited `Rev`
constraint. No value satisfies both constraints.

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
  creation?:         CreationEvidence,
  message?:          string,
  metadata?:         Metadata
}
```

### CreationEvidence

These service-recorded facts describe the start of the current period
of existence. They survive later writes. Omit unavailable legacy facts.
See [Protocol §2.4](../../protocol.lumen.md#s2-4).

```lumen!
type CreationEvidence {
  principals:  [ Principal ],
  committedAt?: Timestamp,
  message?:    string,
  metadata?:   Metadata
}
```

### Principal

A principal identifies a participant and the basis for that attribution. Require an ID or a nonempty display name. Only the service assigns the basis. Channel-authenticated principals MUST have an ID.

```lumen!
type Principal {
  id?:          AbsoluteUri,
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
  partialReport?: ImportReport,
  ---jsonschema: { minimum: 1 }
  offendingRecord?: integer,
  ...: any
}
```

For an upstream fault the optional `upstream` extension carries sanitized
diagnostics. The [Call mapping](../../protocol.lumen.md#upstream-outcome)
governs its use. Clients can interpret the Problem without the extension.

### ProblemCode

This code lets clients recognize a fault without parsing its human-readable detail.
For a disclosed retired permanent identity use `resource-retired` (410,
`after-state-change`). A retained pin remains readable. A lost continuation
uses `cursor-expired` (410, `never`). Neither code asserts version erasure.
For a 503 refusal, distinguish known non-execution, an uncertain outcome
and a known commit with a lost result under the [Call retry rules](../../protocol.lumen.md#s5-8).

```lumen!
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-retired" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable" | "not-acceptable" | "unsupported-version" | "committed-result-unavailable" | "upstream-failure" | "outcome-unknown" | "method-not-allowed"
```

## Discovery · `GET /`

### ServiceDescriptor

The stable discovery floor consists of `version` and the optional
`revision`, `supportedVersions`, `scope` and `about`. See
[version selection](../../protocol.lumen.md#discovery-version).
`scope` identifies the logical dataset. `revision` identifies the
specification revision. Neither selects a version. The root projects
`about` as its verbatim [Markdown body](../../protocol.lumen.md#discovery-overview).

```lumen!
type ServiceDescriptor {
  version:   SemVer,
  about?:    Markdown,
  revision?: Rev,
  supportedVersions?: [ SupportedVersion ],
  scope?: BdpScope,
  authentication?: Authentication,
  metadata?: Metadata
}
```

### Authentication

The public login options are listed in service preference order.
See [login discovery](../../protocol.lumen.md#login-discovery).

```lumen!
type Authentication {
  ---jsonschema: { minItems: 1, uniqueItems: true }
  methods: [ManualBearer | DeviceBearer],
  browserLogin?: LoginUrl
}
```

### ManualBearer

The optional instructions link describes how a human obtains a token.
Omission means to ask the service administrator.

```lumen!
type ManualBearer {
  scheme: "Bearer",
  flow: "manual",
  instructions?: LoginUrl
}
```

### DeviceBearer

The issuer identifies the authorization server. The public client ID
identifies a registered client. The optional OAuth scope is a string of
space-separated [tokens](https://www.rfc-editor.org/rfc/rfc6749#section-3.3) and is independent of the BDP scope.

```lumen!
type DeviceBearer {
  scheme: "Bearer",
  flow: "oauth-device",
  issuer: LoginUrl,
  ---jsonschema: { pattern: "[^ ]" }
  clientId: string,
  ---jsonschema: { pattern: "^[^ ]+( [^ ]+)*$" }
  scope?: string
}
```

### LoginUrl

An absolute HTTPS URL without user information, query or fragment.
Validate the parsed URL including its host and port before use.

```lumen!
---jsonschema: { format: "uri", pattern: "^https://[^/?#@ ]+(/[^?# ]*)?$" }
type LoginUrl is string
```

### SupportedVersion

A version advertisement pairs a protocol version with its specification.

```lumen!
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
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

An ordinal orders events within one epoch of a change log.

```lumen!
type Ordinal is integer
```

### Epoch

A log continuity token. See [Changes](../../protocol.lumen.md#s4-5).

```lumen!
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,128}$" }
type Epoch is string
```

### ChangeEvent

Each event describes a resource change or an invocation boundary.
The concrete record supplies the [tag](#core-union-tags), alongside
its inherited fields. `Created`, `Updated`, `Deleted`, `CallEnter` and
`CallLeave` require `created`, `updated`, `deleted`, `call-enter` and
`call-leave` respectively. A parent name is never the event tag.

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

All events carry a log epoch, ordinal and time. Only resource events require a transaction. Correlation fields connect an event to the work that caused it.

```lumen!
type ChangeEnvelope {
  epoch:        Epoch,
  ordinal:      Ordinal,
  at:           Timestamp,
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
  transaction:       Transaction,
  lastInTransaction: bool,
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

A full change carries a representation. A delta names the predecessor revision and carries a [stored-envelope patch](../../protocol.lumen.md#s4-5) and provenance.

```lumen!
type ChangeContent is union {
  full  { representation: Resource }
  patch { base: Rev, patch: JsonPatch, provenance: Provenance }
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

A POST Call request separates named operation arguments from caller context and retry information.

```lumen!
type Request {
  outputFormat?: TransferFormat,
  arguments:      { ...: any },
  causedBy?:      Cause,
  calledBy?:      CallId,
  provenance?:    CallerProvenance,
  idempotencyKey?: IdempotencyKey,
  metadata?:      RequestMetadata
}
```

#### Requirements

##### [wire-arguments] Use named arguments

Bind arguments by name as defined in [Protocol §5.3](../../protocol.lumen.md#s5-3).
For JSONL the first record is this Request. Omit just the sequence
binding from the supplied arguments. The remaining records supply it.

For example, an import operation could take the following signature.
This example illustrates Call framing. The intrinsic backup route
still accepts a raw backup file.

```lumen
operation importRecords(records: seq<ExportRecord>, dryRun?: bool,
                        conflict?: ImportPolicy) -> ImportReport
```

### RequestMetadata

An open invocation context carries service-defined values. See [Capabilities](#capabilities).

```lumen!
type RequestMetadata {
  ...: any
}
```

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

This is the caller’s account of a participant in the operation. Require an ID or a nonempty display name. Preserve a name-only assertion without manufacturing a URI.

```lumen!
type CallerPrincipal {
  id?:          AbsoluteUri,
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
For whole JSON [GET Call](../../protocol.lumen.md#s5-4), this is the
response body. Carry `BDP-Call-Id`, `BDP-Cause` and declared reply
metadata in HTTP fields, including on unsuccessful settlement.

```lumen!
---jsonschema: { open: true }
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

### Page

A [page](../../protocol.lumen.md#pages) is a bounded transfer of a
sequence or stream. Its optional next link is an absolute URL under the public mount.

```lumen!
type Page<T> {
  items: [T],
  next?: string
}
```

### Reply

A reply identifies the invocation and its cause alongside the final outcome.
Use it for whole JSON POST Call and for terminal stream errors on either method.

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

Apply the [retry requirements](../../protocol.lumen.md#s5-8) to every accepted
Call key. A [segmented import](../../protocol.lumen.md#segmented-import)
uses the same syntax with its own recovery window.

## Invocation and the change log

### CallEnter

The opening event identifies the operation that began execution.

```lumen!
type CallEnter is ChangeEnvelope {
  outputFormat: TransferFormat,
  operation: ref<Operation>
}
```

### CallLeave

The closing event records the outcome when execution settles.

```lumen!
type CallLeave is ChangeEnvelope {
  outputFormat: TransferFormat,
  streamed?: bool,
  outcome: Outcome<any, any>
}
```

## The backup format

### ExportBegin

The first record identifies the source scope and snapshot position.
Both boundary records can carry independent [transfer metadata](../../protocol.lumen.md#export-frame-metadata).

```lumen!
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  history?: bool,
  changeEpoch?: Epoch,
  changeOrdinal?: Ordinal,
  metadata?: Metadata
}
```

### DataOnlyLimits

Advertise fixed whole-file ceilings for the offered direction.
Omit each dimension without a fixed ceiling. Per-request limits are separate.

```lumen!
type DataOnlyLimits {
  ---jsonschema: { minimum: 1 }
  maxPackages?: integer,
  ---jsonschema: { minimum: 1 }
  maxRecords?: integer,
  ---jsonschema: { minimum: 1 }
  maxBytes?: integer
}
```

### DataRequirement

One verified installation in the resolved closure. Map each import alias
to its selected installed authority, including an empty map for a leaf.
See [Protocol §6.1](../../protocol.lumen.md#s6-1) for the digest input.

```lumen!
type DataRequirement {
  authority: Authority,
  definitionAuthority: Authority,
  version: SemVer,
  ---jsonschema: { pattern: "^[0-9a-f]{64}$" }
  documentSha256: string,
  imports: { ...: Authority }
}
```

### DataExportBegin

This alternative opening identifies a partial current transfer.
The array is required even when empty.

```lumen!
type DataExportBegin {
  kind: "data-export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  requirements: [DataRequirement],
  changeEpoch?: Epoch,
  changeOrdinal?: Ordinal,
  metadata?: Metadata
}
```

### ExportRecord

A backup contains a beginning record, resource records and an end record.

```lumen!
type ExportRecord is ExportBegin | DataExportBegin | Resource | ExportEnd
```

### ExportEnd

The final record reports the number of resource records in the backup.

```lumen!
type ExportEnd {
  kind:  "export-end",
  count: integer,
  metadata?: Metadata
}
```

## Import · `POST /-/import`

### ImportPolicy

The policy selects how import handles a conflict.

```lumen!
type ImportPolicy is "fail" | "skip" | "replace"
```

### ImportConflict

A conflict identifies an input record and explains the conflict, regardless
of how the policy resolves it. Its `ordinal` is the one-based position among
resource records in the file, excluding the opening and closing records.
For current state, a successful replacement or revival still appears in
`conflicts`. See [current-state counts](../../protocol.lumen.md#import-current-counts).

```lumen!
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

### ImportProgress

A 202 response identifies the next upload position for a
[segmented import](../../protocol.lumen.md#segmented-import).
Record positions count from the beginning of the file.

```lumen!
type ImportProgress {
  ---jsonschema: { minimum: 1 }
  receivedThrough: integer,
  ---jsonschema: { minimum: 0 }
  acceptedThrough?: integer,
  next: AbsoluteUri
}
```

### ImportReport

The report summarizes imported and skipped records and describes conflicts.
The [current-state tallies](../../protocol.lumen.md#import-current-counts)
are required together for current state and absent for history. The
[history tallies](../../protocol.lumen.md#import-history-counts) are
required together for history and absent for current state. The opening
record of the input file determines which report applies.

```lumen!
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ],
  ---jsonschema: { minimum: 0 }
  created?: integer,
  ---jsonschema: { minimum: 0 }
  updated?: integer,
  ---jsonschema: { minimum: 0 }
  unchanged?: integer,
  ---jsonschema: { minimum: 0 }
  identities?: integer,
  ---jsonschema: { minimum: 0 }
  revisions?: integer,
  ---jsonschema: { minimum: 0 }
  acceptedThrough?: Ordinal
}
```

## Service capabilities

### Capabilities

The capabilities document combines scope properties with the supported Protocol intrinsics.

```lumen!
type Capabilities {
  scope:            ScopeCapabilities,
  intrinsics:       IntrinsicCapabilities,
  pages?:           PageCapabilities,
  requestMetadata?: [ParameterDeclaration],
  replyMetadata?:   [ParameterDeclaration]
}
```

#### Requirements

##### [wire-capabilities] Report the offered intrinsics

Apply the [capabilities requirements](../../protocol.lumen.md#s7-1) to the live capabilities document.

##### [service-metadata] Describe the keys understood by this service

Each list uses Model’s [ParameterDeclaration](../model/model.lumen.md#parameterdeclaration).
Declarations are optional. An absent list is empty.
In either direction a declared metadata key is optional when `required`
is absent or false. Only `required: true` requires a value after applying
any permitted default. The default for operation inputs does not apply here.
Bind by exact name within each direction. Both
records remain open. Preserve unfamiliar keys and values, including
structured JSON, without treating them as arguments or credentials.
These declarations do not describe stored resource metadata, caller
provenance or an argument named `metadata`.

A declared name MUST match `[A-Za-z][A-Za-z0-9-]*` in full and be unique
ignoring ASCII case within its direction. Reserve `outputMode` and its
case variants for Core. Declare a scalar string, integer, number, boolean
or an enumeration of strings (a union of string literals). A declaration
may also admit null. Reject conflicting or invalid declarations before
publishing them. A metadata default must be a conforming scalar literal.

##### [service-metadata-binding] Apply the same policy to every Call

Apply request declarations to every operation in the scope. Operations
cannot opt out or override them. Start with the supplied `Request.metadata` on
POST Call, the decoded [HTTP metadata fields](../../protocol.lumen.md#s3-5)
on GET and raw Import POST, or an empty object when absent. Preserve
the supplied values separately for [segment retries](../../protocol.lumen.md#s6-3).
For a new Call or Import request the service applies
[parameter defaults](../model/model.lumen.md#parameterdeclaration) to
omitted keys, then checks requiredness and types. Reject a missing
required key or invalid supplied value before dispatch with a bare
400 `invalid-parameter` Problem. Never use metadata to establish
identity, authorization or authenticated provenance.

Check `Reply.metadata` against reply declarations on **every** Reply,
including domain failures, faults, cancellations and the terminal Reply
of a stream. Reply declarations cannot define defaults. Ignore their
input hints. A bare Problem has no Reply obligations. Preserve metadata
when exposing the full Reply without adding it to the operation result.
[Protocol §3.5](../../protocol.lumen.md#s3-5) binds these values on HTTP,
including for GETs and the initial successful paged Call. Each successful
Page carries declared reply values in HTTP headers. Validate those values
against the same declarations before accepting any items or following `next`.

##### [service-metadata-cli] Project provider flags at the selected scope

Read the capabilities of the selected scope and caller as JSON. A client
may cache that view under ordinary HTTP rules. Do not reuse declarations
or values across scopes or accounts. Rebuild the flag table on a switch.
The service remains authoritative.

Only a request declaration with `metadata["extern.cli"].flag` suggests
a long flag. Use a bare lowercase name matching `[a-z][a-z0-9-]*`.
Expose it wherever global flags are legal. Ignore short aliases. Use
`about` for help and show any advertised default. Built-in flags win
over operation flags, which win over service flags. Suppress an invalid
hint or every ambiguous service spelling. The underlying keys remain
available through `--request-metadata`, which accepts one JSON object.
It can also supply undeclared keys, including nested JSON, with or
without request declarations. Retain them on GET, Call and raw Import using
[Protocol §3.5](../../protocol.lumen.md#s3-5).

Parse values by the declared type. A bare boolean flag means true, and
`--trace=true` and `--trace=false` set explicit values. Preserve zero
and empty strings. Reject duplicate keys, including after JSON escape
decoding, repeated flags and conflicts between producers even when the
values agree. Check supplied values and missing required inputs without
defaults before sending, subject to the Protocol bootstrap exception.
Never fill in an omitted default on the client.

##### [service-actor-hint] Reserve caller attribution flags

The CLI reserves `--actor`, `--actor-id` and `--provenance` for caller
assertions. A service metadata hint cannot capture them. Use
`--request-metadata` for the underlying service key.

##### [service-output-mode] Use one standard format preference

The global `--output-format` on `bd` and `bdp` accepts a [TransferFormat](../model/values.lumen.md#transferformat).
Set the corresponding `Accept` header on the addressed BDP request.
On a POST Call mirror the explicit choice in `Request.outputFormat`. GET
has no Request body. Internal discovery still requests JSON.
Local-only commands send no request. Never put
the preference into metadata or change the input encoding to match it.
Reserve `outputMode` and reject it through the metadata escape hatch.
If an explicit choice is unavailable, report the conflict before sending
when known. Never silently substitute another representation. A client
that needs a Reply for further processing should request JSON over POST.

#### Example

A client reads `GET /-/capabilities` with `Accept: application/json`.
The following is the entire response document.

```json
{
  "scope": {"storageClasses":["durable"],"revisionModel":"versioned","idModel":"permanent","provenance":true},
  "intrinsics": {"show":{},"list":{},"types":{},"operations":{},"call":{}},
  "requestMetadata": [
    {"name":"workspaceId","type":{"kind":"scalar","of":"string"},"required":true,
     "about":"Provide context for this workspace.","metadata":{"extern.cli":{"flag":"workspace"}}},
    {"name":"trace","type":{"kind":"scalar","of":"bool"},"default":true,
     "metadata":{"extern.cli":{"flag":"trace"}}},
    {"name":"budget","type":{"kind":"scalar","of":"integer"},"required":true,"default":10,
     "metadata":{"extern.cli":{"flag":"budget"}}}
  ],
  "replyMetadata": [
    {"name":"traceId","type":{"kind":"scalar","of":"string"},"required":true}
  ]
}
```

For Core List installed at `actions/42`, run

```sh
bdp --output-format json list --include-system --limit 2 --workspace engineering --trace=false
```

```http
POST /actions/42/-/call HTTP/1.1
Host: example.org
Content-Type: application/json
Content-Length: 123
Accept: application/json
BDP-Meta-workspaceId: "engineering"
BDP-Meta-trace: false

{"arguments":{"limit":2,"includeSystem":true},"metadata":{"workspaceId":"engineering","trace":false},"outputFormat":"json"}
```

The service includes visible system resources, uses budget 10 and keeps tracing off. It can return this Reply
even if the list is empty.

```json
{"callId":"c1","cause":"c1","outcome":{"kind":"success","value":[]},"metadata":{"traceId":"t1"}}
```

For `bd show issues/42 --workspace engineering --output-format markdown`
the corresponding request has no body. The CLI asks for the presentation
directly. A client binding the typed Core Show result requests JSON.

```http
GET /issues/42 HTTP/1.1
Host: example.org
Accept: text/markdown
BDP-Meta-workspaceId: "engineering"
```

For the same POST with `?bdp-page-size=1`, change the preference to
`"outputFormat":"page"`, recompute the body length and send
`Accept: application/json;bdp=page`. For two matches the first successful response
contains one representation and a continuation. The required string travels in a
response header.

```http
HTTP/1.1 200 OK
Content-Type: application/json;bdp=page
Vary: Accept, BDP-Version, BDP-Meta-workspaceId, BDP-Meta-trace, BDP-Meta-budget, BDP-Request-Metadata
Cache-Control: no-store
BDP-Meta-traceId: "t1"

{"items":[{"id":{"id":"z","rev":"r1"},"type":"Post","body":{"title":"First"}}],"next":"https://example.org/-/pages/p2"}
```

The client follows that URL without repeating the Call.

```http
GET /-/pages/p2 HTTP/1.1
Host: example.org
Accept: text/markdown
BDP-Meta-workspaceId: "engineering"
BDP-Meta-trace: false
```

```http
HTTP/1.1 200 OK
Content-Type: text/markdown
Vary: Accept, BDP-Version, BDP-Meta-workspaceId, BDP-Meta-trace, BDP-Meta-budget, BDP-Request-Metadata
Cache-Control: no-store
BDP-Meta-traceId: "t2"

---
items: [{"id":{"id":"a","rev":"r2"},"type":"Post","body":{"title":"Second"}}]
---

[Second](https://example.org/a)
```

In either response, a missing field, `BDP-Meta-traceId: 7` or
`BDP-Meta-traceId: null` invalidates the page even though its body
is well formed.

## Scope capabilities

### ScopeCapabilities

Scope properties describe storage, revision and identity behavior and optional alias support and ad hoc admission.

```lumen!
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  provenance:     bool,
  adHoc?:         bool,
  aliases?:       AliasCaps
}
```

## Intrinsic capabilities

### ReadLimits

For Revisions, `maxLimit` bounds a history window.

```lumen!
type ReadLimits { maxLimit?: integer }
```

### IntrinsicListLimits

The optional positive [List](../../protocol.lumen.md#s4-3) result maximum
applies to explicit positive requests and to requests for all matches.
It is independent of installed Core List limits and delivery size.

```lumen!
type IntrinsicListLimits {
  ---jsonschema: { minimum: 1 }
  maxResultSize?: integer
}
```

### PageCapabilities

The optional service-wide [page policy](../../protocol.lumen.md#pages)
bounds each delivery and guarantees a minimum lifetime for each continuation.
When present, supply both values as positive integers.

```lumen!
type PageCapabilities {
  ---jsonschema: { minimum: 1 }
  maxPageSize: integer,
  ---jsonschema: { minimum: 1 }
  minLifetimeSeconds: integer
}
```

### IntrinsicCapabilities

Each entry describes an intrinsic offered by this service. Map `show`,
`list`, `types`, `operations`, `revisions`, `changes`, `export` and `import`
to the identically named Core member. Map `call` to [Invoke](core.lumen.md#invoke).
There is no `invoke` capability or `core/call` alias. Discovery and
capabilities bootstrap the service independently of Core. Page and import
continuations use only the supplied URLs.

```lumen!
type IntrinsicCapabilities {
  show: { expand?: bool },
  list: IntrinsicListLimits,
  revisions?: ReadLimits,
  changes?: { sse: bool, tracing?: bool },
  types: {},
  operations: {},
  export?: { history: bool, dataOnly?: bool, dataOnlyLimits?: DataOnlyLimits, continuation?: bool },
  import?: {
    history: bool,
    dataOnly?: bool,
    dataOnlyLimits?: DataOnlyLimits,
    atomic?: bool,
    ---jsonschema: { minimum: 1 }
    maxRecords?: integer,
    ---jsonschema: { minimum: 1 }
    maxBytes?: integer,
    segmented?: {
      ---jsonschema: { minimum: 1 }
      minLifetimeSeconds: integer
    }
  },
  call?: {}
}
```
