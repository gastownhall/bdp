---
distribution: BDP
status: candidate
implementation: partial
package: core
version: 0.2.3
imports:
  model: "^0.2"
files:
  - wire.lumen.md
---

# Core

[show](#show) · [list](#list) · [create](#create) · [update](#update) · [delete](#delete) · [export](#export) · [import](#import) · [Wire formats](wire.lumen.md)

Core defines application data behavior. It imports the
[type vocabulary](../model/model.lumen.md) and supplies the exact
[wire formats](wire.lumen.md) for [Protocol](../../protocol.lumen.md).

```lumen!
using model
```

## Sequence transfer

A Call can take one `seq<T>` or `stream<T>` parameter and return a
sequence as its entire success. The directions are independent. See the
[signature rules](../model/model.lumen.md#signature),
[import example](wire.lumen.md#request) and
[Call framing](../../protocol.lumen.md#s5-5).

```lumen
readonly operation matches(prefix: string)
    -> seq<integer>
```

A finite `seq<T>` supports a complete JSON or Markdown result. A
`stream<T>` may stay open. Use JSONL or SSE for continuous output. Both forms also
support [pages](../../protocol.lumen.md#pages). For example, the following Call has JSONL input
and JSONL or SSE output. Its arguments and results need no annotations.

```lumen
readonly operation follow(prefix: string, events: stream<string>)
    -> stream<string>
```

These rules apply to Call. Intrinsic GET collection formats and the
backup file keep their own framing. An ordinary `[T]` remains one value.

## Names

Aliases provide alternate names within a scope.

### Alias

An alias gives another resource a local name.

```lumen!
type Alias is Bead {
  target: ref<any>
}
```

#### Requirements

##### [alias-single-hop] Resolve an alias once

An alias MUST identify a non-alias target in the same scope. Read the stored alias at its own ID. An overlay lookup returns the target’s identity and respects any pin. A dangling alias does not create its target.

### AliasCaps

The presence of this record advertises alias support.

```lumen!
type AliasCaps {}
```

## Computed properties

Storage and computation affect how a property participates in revision history.

### Requirements

#### [core-computed-properties] Separate computed values from stored state

A read-only property can be stored. A computed property derives its value at
read time. Both appear in representations. Exclude computed values from
stored revision identity. A change in a computed value alone creates no
history entry or resource change event. The response validator accounts
for the value returned. Evaluate list, query, count and write predicates
against the same visible whole resource as a point read, including its
computed values, before selection or limiting. For a guard compute that
view inside the transaction that checks and applies the write.

For a pinned read, take stored properties from the requested revision.
Compute the visible properties of that revision at read time under the
caller's current permissions. For example, adding a visible comment can
change the comments returned for a pinned Issue without changing its
stored title or revision. Report the stored change on the Comment alone.
A pin does not select a historical snapshot of the surrounding store.

## show

Read a resource at its current or pinned revision. Supply a [selector](#selector) to retrieve a projection.

```lumen!
---bdp.path: core/show
readonly operation show(target: ref<any>,
                        ---extern.cli.flag: select
                        select?: selector) -> ProjectedResource
```

### selector

Choose which locations to include or omit and which references to expand.

```lumen!
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

### JsonPointer

A JSON Pointer identifies a location within the representation.

```lumen!
type JsonPointer is string
```

### ProjectedResource

The result retains the resource identity and type. A projection can omit the body or individual fields.

```lumen!
---jsonschema: { projected: true }
type ProjectedResource {
  id:            ResourceId,
  authority?:    Authority,
  type:          PathString,
  body?:         any,
  metadata?:     Metadata,
  provenance?:   Provenance,
  createdAt?:    Timestamp,
  storageClass?: StorageClass,
  retired?:      bool
}
```

### Requirements

#### [core-show-get] Read one resource by GET

Core’s `show` is the signature of [Protocol Show](../../protocol.lumen.md#s4-2).
Identify it by Core authority and member name, even under a different
installation path. An unrelated operation named `show` keeps its own binding.
Clients MUST use GET for Core Show with every combination of arguments.
To obtain the declared result, clients MUST send `Accept: application/json`.
An HTTP reader can instead request the [Markdown projection](../../protocol.lumen.md#s4-2)
directly from the same URL.
The service MUST refuse an attempted Call of Core Show before dispatch.

Resolve the target scope at the client. Use `target.id` as the resource
path and, when pinned, send `target.rev` as `revision`. For example,
`{"id":"issues/42","rev":"r7"}` reads `GET /issues/42?revision=r7`.
When supplied, encode `select` once as a UTF-8 JSON query value on that
same GET. Without `select`, the JSON response is the whole resource.
[Conditional reads](../../protocol.lumen.md#s3-7) apply to the selected
representation. A 304 reuses the matching cached result.

Apply `include` first and subtract `omit`. Preserve `id` and `type`,
ignore absent pointers and compact arrays in order. Expand only authorized
local references. Reject unsupported selections with 400. A projected
result may be incomplete and cannot establish the full replacement state.

A client offering multi-ID show issues one GET per input against the
appropriate service. Preserve input order, duplicate positions, pins
and each individual miss, including the distinction between 404 and 410.
The reads share no snapshot guarantee.

## Show lenses

A lens presents the same bead under a different declared read contract.
It is a separate readonly operation invoked by Call. It does not change
Core Show, introduce a projection parameter or affect type tests.

```lumen
---bdp.lens.name: legacyComment
---bdp.lens.from: legacy.IssueComment
---bdp.lens.to: annotation.Comment
---bdp.lens.operation: show
readonly operation showLegacyComment(target: ref<legacy.IssueComment>)
    -> rep<annotation.Comment>
```

### Requirements

#### [lens-declaration] Bind both ends

A Show declaration uses the four metadata keys above. Resolve both type
names under the defining package's recorded imports. Reflect the exact
`bdp.lens.from` and `bdp.lens.to` as fully qualified Model `TypeRef`
values on the installed operation's metadata. Preserve the `LocalName`
in `bdp.lens.name` and the literal `show` in `bdp.lens.operation`.
Require a safe operation with one required reference parameter and a
whole representation result agreeing with those endpoints. Reject
incomplete declarations, unresolved endpoints, incompatible signatures
or duplicate Show roles for one defining authority and lens name.

Several named lenses may have identical endpoints. Select an explicit
lens identity and invoke its visible installed operation ID. Never
choose by catalog order or compose a route implicitly. A lens supplies
no write, type adoption, query expansion or new storage identity.

#### [lens-show] Preserve the source identity

Authorize both invocation and source read. Require the exact source
authority and member even if the ordinary reference schema checks
only shape. Read the requested revision or fail, including for retired
heads with retained live pins. Refuse a tombstone as a typed source.
Use the current implementation and current permissions for all reads.
Resolve pinned dependencies exactly and floating references at read time.

Return the validated target representation with its declared type and
authority. Preserve the source scope, ID, revision when present and
applicable authorized envelope fields. Never invent authorship. A
missing required input or invalid output fails the operation. Produce
no write, new revision or resource change. Any validator must cover the
returned representation, including effects of visible related data.
Equal source pins need not yield equal representations over time.

A provider can implement a lens natively. The optional [Operation
convention](../operation/operation.lumen.md#published-implementations)
allows sharing a transformation with an independent materializer.

## list

Call the installed Core list operation to filter or order resources. Use the same [selector](#selector) as [show](#show) to project the results.
[Protocol List](../../protocol.lumen.md#s4-3) remains the flat ID walk.

```lumen!
---extern.bdp.limits: ListLimits
---bdp.path: core/list
readonly operation list(where?: Filter, sort?: [SortKey],
                      limit?: integer,
                        ---extern.cli.flag: select
                        select?: selector) -> seq<ProjectedResource>
```

### Filter

All conditions in the array must match. The same predicate language applies to write guards.

```lumen!
type Filter is [ listCondition ]
```

### listCondition

A single predicate tests a field, checks the type or negates a condition.

```lumen!
type listCondition is union {
  compare     { field: FieldPath, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value: any }
  matches     { field: FieldPath, pattern: string, using: "substring"|"glob"|"regex" }
  has         { field: FieldPath }
  missing     { field: FieldPath }
  contains    { field: FieldPath, value: any }
  containsAny { field: FieldPath, values: [ any ] }
  excludes    { field: FieldPath, value: any }
  isType      { type: TypeRef, match: "exact" | "is-a" = "is-a" }
  not         { condition: listCondition }
}
```

### FieldPath

Each segment names a field, starting at the resource envelope.

```lumen!
type FieldPath is [ string ]
```

### SortKey

A sort key selects a field and an optional direction.

```lumen!
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

### ListLimits

The installed operation can restrict predicates, sorting, projection and result size.

```lumen!
type ListLimits {
  ---jsonschema: { uniqueItems: true }
  filterFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  sortFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  sort?: bool,
  selector?: bool,
  ---jsonschema: { minimum: 0 }
  maxLimit?: integer
}
```

### ConditionKind

These names identify the wire forms of conditions in the installed limits.

```lumen!
type ConditionKind is "compare" | "matches" | "has" | "missing" | "contains" | "contains-any" | "excludes" | "is-type" | "not"
```

### Requirements

#### [core-list-selection] Select before limiting

Start with visible current resources in the addressed scope. Exclude
retired resources. Apply all `where` conditions to each whole resource.
An absent or empty filter matches every candidate. Field paths start at
the envelope, for example `["body","status"]`. The same conditions apply
to write guards. An absent field satisfies `missing` and fails other
field tests. Evaluate `not` by negating its nested condition.

Order all matches by the supplied keys, primary first, using ascending
order for an omitted direction. The service chooses the default order
and resolves ties. Take at most `limit` results and only then apply
`select` as for [Show](#show). Omitted or zero `limit` requests all
matches. Return a finite sequence. JSON materializes it as an array. An empty success has zero JSONL or SSE items. Page links resume delivery within the selected result only.

#### [core-list-field-cost] Advertise cheap fields per operation

On the installed operation, `filterFields` lists cheap predicate paths and
`sortFields` lists cheap explicit sort paths. Compare whole segment arrays
exactly, without prefix matching. Check every field condition, including
under `not`, and every explicit sort key. A fieldless test such as `isType`
needs no entry. These sets do not restrict projection or write guards.

For each use independently, omission promises support without a field
cost restriction. An empty set promises no cheap paths. Only when a
requested path falls outside a present set MAY the service refuse an
otherwise supported read on field cost grounds with `limit-exceeded`.
It MAY instead execute the full request. Never refuse an in-set path on
cost grounds. Apply argument and capability checks first. Listing a field
neither enables a disabled feature nor grants access.

#### [core-list-computed-order] Use the point-read view

Computed fields participate in filtering and ordering like stored fields,
subject to the same installed limits. Use the caller's visible point-read
values before projection and limiting, even for keys absent from the result.

#### [core-list-limits] Enforce the installed restrictions

Use the installed operation’s `ListLimits` under the Model rules.
The limits on Protocol List do not apply. When present, `conditions`
lists the allowed wire kinds, including those nested under `not`.
An empty array allows no conditions. False `sort` or `selector`
disables the corresponding argument. Reject unsupported arguments,
negative limits and positive requests above `maxLimit` with
`invalid-parameter`. Enforce these checks even on an empty collection.

`maxLimit` also bounds the result count. If all matches were requested
and the result would exceed that bound, fail with `limit-exceeded`.
Never silently drop a condition, change the requested order or truncate
a successful result to a service ceiling.

## export

Read a whole-scope backup as one finite sequence of [ExportRecord](wire.lumen.md#exportrecord) values.

```lumen!
---bdp.path: core/export
readonly operation export(history?: bool) -> seq<ExportRecord>
```

### Requirements

#### [core-export-binding] Preserve the backup file

Bind the installed Core member to [GET /-/export](../../protocol.lumen.md#s6-2).
Pass an explicit history choice as the `history` query parameter. Use
JSONL for file transfer or [pages](../../protocol.lumen.md#pages) for bounded delivery. If using continuation, keep the same snapshot and present
one logical file. Verify its closing record and clean end before reporting
success. Do not add a Call opening or terminal Reply.

## import

Apply a [backup](../../protocol.lumen.md#s6-1) to this scope and return an
[ImportReport](wire.lumen.md#importreport).

```lumen!
---bdp.path: core/import
operation import(records: seq<ExportRecord>, dryRun?: bool, conflict?: ImportPolicy) -> ImportReport
```

### Requirements

#### [core-import-binding] Preserve import controls

Bind the installed Core member to [POST /-/import](../../protocol.lumen.md#s6-3).
Send the original JSONL backup as the body and supplied `dryRun` and
`conflict` as query parameters. Return the JSON report directly. Never
retry an interrupted upload as a new import without reconciling accepted
records. Both backup bindings follow Protocol availability and refusal
rules. Neither uses Call framing or changes the binding of a same-named
operation from another package.

## Writes

The following rules apply to [create](#create), [update](#update) and [delete](#delete).

### Requirements

#### [write-scope] Address one resource in the local scope

Each Core write addresses one resource through [Call](../../protocol.lumen.md#s5-2).
Create allocates in the addressed scope. Show, update and delete operate
only on targets in that scope. For example, an update can store a foreign
reference in `body` but cannot use it as `target`.

#### [write-atomic] Commit the complete operation together

The service MUST authorize the operation, check the current state and guards,
resolve the implementation and validate its effects in one atomic transaction.
Reflect these writes as atomic. A refusal leaves no partial effects.
A successful create or update returns
the resulting representation, including service-managed fields. Apply the
[revision rules](../../protocol.lumen.md#s2-1) to each affected resource.

Update and delete take an unpinned target. Reject a supplied revision pin.
The revision and predicate guards require a live target.
Compare `ifRevision` by equality and require every `precondition` clause
to match. Fail a mismatch with `revision-mismatch` or `precondition-failed`,
respectively. Reject a revision guard on an unversioned scope. Neither
guard can succeed without a live target. After request validation and
authorization, report `resource-not-found` for an absent target and
`resource-erased` for a retired one before comparing guards, except for
upsert with neither guard. On a live target check revision before precondition.
The guards apply only to the requested target.

#### [write-guard-limits] Advertise each guard independently

Update and delete each declare their own [operation limits](../model/model.lumen.md#operation-limits).
In a verified limits contract, false disables the corresponding guard.
An omitted restriction permits it. An unversioned installation MUST
publish `ifRevision: false`. A service unable to check a condition at
commit MUST disable that guard for the entire installed operation,
including every type-specific handler. Other guards remain independent.

Refuse a well-formed unsupported guard before dispatch with a bare 501
`capability-not-supported` Problem under the [Protocol guard rule](../../protocol.lumen.md#s5-2).
A supported guard that fails during execution returns a 412 Reply fault.
Never retry without the guard.

## Type resolution and dispatch

A type name can be convenient locally while its definition has an identity
that survives installation elsewhere. For example, a client can submit
`issue/bug` without looking up the defining authority.

### Requirements

#### [write-type-resolution] Resolve names when writing

| Input | Effect |
|---|---|
| Create, including creation or revival by upsert | Require a type name. Resolve an omitted authority. |
| Live update with type omitted or unchanged | Retain the current authority unless explicitly supplied. |
| Live update with a different name | Resolve an omitted authority against the new name. |
| Explicit authority | Use that authority with the supplied or retained name. |
| Explicit null authority | Clear qualification. The resulting type is informal. |
| Explicit null type | Clear the name. Validation fails because a live representation requires a name. |

For automatic resolution, take one installation snapshot. Resolve an
exact installed address first. Otherwise look up the first segment as
a `PackageBinding.bindingName`. Under a bound prefix resolve the entire
remaining path as an exact relative member name and check its visible
descriptor at the [installed address](../model/model.lumen.md#installation).

Reject a missing member or a member other than a BeadType. Record the
descriptor body's `memberName` and `packageAuthority` as the resolved
pair. Prefix reservation applies only to automatic lookup. Outside reserved namespaces resolve recognized
registry types such as IANA `image/png`. For an unbound name apply Model shorthand lookup. Leave a name
informal only when no visible candidate exists and informal creation is
allowed. Reject ambiguous resolution. A supplied authority cannot silently fall
back to another authority.

Compare an update name literally with the stored `type` before lookup.
If `issue/bug` resolved to member `bug` under authority A, resubmitting
`bug` preserves A. Resubmitting `issue/bug` requests resolution again.
If the prefix now binds B, authorize the transition to B before dispatch.
To keep A across binding changes, omit the name or use the stored pair.

Store the resolved pair with the revision. Reads MUST preserve it even if a
binding changes. Installing a package over informal resources leaves them
informal. Adoption requires an explicit mutation. If legacy data arrives with its definition already missing, the
resource remains readable and deletable through generic Core. This
recovery rule does not authorize removing a required registration.
Never substitute a same-named type for a missing definition.
Refuse ordinary edits under
the missing definition. Permit an authorized
change to an available type. A known external registry and an informal
type do not require installed package code.

#### [binding-admission] Preserve existing instances

Registering, renaming or switching packages MUST NOT coerce a value,
change a stored type or create a new application revision. Show, List
and predicates use the stored pair and its applicable contract. A
different representation requires an explicit operation. A durable
type change requires a separately authorized write, including validation
of the complete resulting body. Never source omitted fields from a lens.

Refuse create, revival, an upsert that would create or revive, and
retyping into an inactive registration. Keep ordinary edits, live
upserts retaining the type, and deletion available subject to existing
guards and required handlers. Withdrawal of public Calls MUST NOT
bypass internal write dispatch. Validate and commit against a consistent
catalog. A concurrent switch cannot admit a write using a stale check.

A direct mutation of a registration, if offered, is subject to
[installation and retirement](../model/model.lumen.md#installation).
Apply these constraints to the entire result, including cascades,
batch operations and imports. Restore of retained state under an inactive
registration requires the validated restore path. It never enables new
application writes into that registration.

#### [write-dispatch] Choose behavior without changing the signature

A type can register `bdp.create`, `bdp.update` and `bdp.delete` independently.
Resolve each registration through package bindings. Reflect each effective
registration as an unpinned local Operation reference in the corresponding
`bdp.create`, `bdp.update` or `bdp.delete` metadata entry on the installed
type descriptor. Check at installation that parameter names, requiredness,
schemas, success and failure types and supported formats match Core.
Revalidate dependent registrations when replacing operations. Reject
incompatible registrations and never dispatch to an incompatible current
signature. Use the nearest
registration in the type's declared ancestry, falling back to generic Core
when no registration applies. The orphan deletion rule above takes
precedence over lookup. If the definition is present but its registered
operation is unavailable, fail closed. A registered operation MUST accept the
Core signature and return its result type. It implements the write and
its side effects. A refusal is final. Never retry through generic Core.
A direct call to a registered implementation must enforce the same selection
and guards. Reject a direct call to the wrong implementation. For direct
upsert without a live target, first require the named update implementation
to match the proposed type's update registration, then use the same
internal create path as Core. Internal dispatch requires no extra request.

| Action | Implementation selected by the service |
|---|---|
| Creation or revival | Resulting type's create |
| Live update, including retyping | Resulting type's update |
| Deletion, including a dependent | Current stored type's delete |

## create

Create a resource with the supplied type and initial values. The service returns the resulting representation, including assigned fields. See the [shared write rules](#writes).

```lumen!
---bdp.path: core/create
operation create(type: PathString, authority?: Authority | null,
                 body?: any, metadata?: Metadata, requestedId?: RequestedId)
  -> rep<any>
```

### RequestedId

Ask the service for an exact ID or an ID with a particular prefix.

```lumen!
type RequestedId {
  kind: "exact" | "prefix",
  value: string
}
```

### Requirements

#### [write-create] Allocate the ID and validate the initial state

Omit `requestedId` to delegate allocation. An exact request requires
that ID. A prefix constrains service allocation. Create MUST fail on an occupied or retired
permanent ID. Use upsert for revival. Apply creation defaults and validate
the result, including when the caller omits the body.

## update

Update one live resource or request an upsert. The editable values are the type reference, body and metadata. See the [shared write rules](#writes) for revision and [filter](#filter) guards. Assign
the name and authority independently as described in [type resolution](#type-resolution-and-dispatch). Each supplied edit selects
one transformation of its own value. Omitted edits preserve existing values.

```lumen!
---extern.bdp.limits: UpdateLimits
---bdp.path: core/update
operation update(target: unpinned<any>, type?: PathString | null,
                 authority?: Authority | null, body?: Edit<any>,
                 metadata?: Edit<Metadata>,
                 ---extern.cli.flag: if-revision
                 ifRevision?: Rev,
                 precondition?: Filter, upsert?: bool, ifAbsent?: bool)
  -> rep<any>
```

### Edit

Choose one transformation for a body or metadata value. Each edit applies to its own input.

```lumen!
---jsonschema: { open: true }
type Edit<T> is union {
  replace   { value: T }
  merge     { value: { ...: any } }
  jsonpatch { operations: JsonPatch }
}
```

### UpdateLimits

The installation describes support for revision and predicate guards independently.

```lumen!
type UpdateLimits {
  ifAbsent?: bool,
  ifRevision?: bool,
  precondition?: bool
}
```

### Requirements

#### [write-type-change] Validate the resulting state

Compute the proposed state once. A change from task to bug preserves
unmodified properties and metadata. Validate the entire result against
the destination definition. Authorize the transition from the old state
as well as the resulting state. Local policy can restrict transitions.
A type change produces one successor revision on a versioned store.

Outside [relationship endpoints](../model/model.lumen.md#relationship), the type parameter of `ref<T>` expresses intent. It creates no automatic
constraint on the referent. Do not infer an enforced schema constraint
(`Ref.to`) from that notation alone. An explicit schema target can require enforcement.
Reject an edit that violates an enforced constraint.

#### [write-edit] Apply independent edits

Apply edits to writable state. Reject caller assignments to managed fields
on create and revival too. Replacement omits the prior writable values.
Preserve stored read-only values on a live edit and recompute derived
values separately. Replacing a containing object must not remove a
protected member. Reject direct removal or overwrite of protected members.

- **Replace** supplies the entire value.
- **Merge** requires records. Replace each supplied top-level property
  wholesale, including arrays and nested objects. Preserve omitted
  properties. A null property stores null. An absent metadata record
  starts empty.
- **JSON Patch** applies the ordered [RFC 6902](https://www.rfc-editor.org/rfc/rfc6902)
  operations to an existing JSON value. Both `path` and `from` are relative
  to that value. Use remove to delete a property.

Reject an unsupported arm, an inapplicable edit or a write to a read-only
or computed property. Any failure MUST reject the entire update. Neither
edit can address the resource envelope. Validate the final metadata as a record.

For example, these arguments keep unrelated body properties, replace
the whole settings object and remove a metadata entry.

```json
{
  "target": {"id":"work/42"},
  "body": {"kind":"merge","value":{"settings":{"theme":"dark"}}},
  "metadata": {"kind":"jsonpatch","operations":[{"op":"remove","path":"/draft"}]}
}
```

#### [write-upsert] Distinguish a new state from a restored state

`ifAbsent` defaults to false. True requires `upsert: true` and excludes
`ifRevision` and `precondition`. Reject incompatible arguments before
dispatch with 400 `invalid-parameter`. When supported, check for a live
target after authorization in the same transaction as allocation or
revival. A live target fails with 412 `precondition-failed` before any
type-specific write. A missing ID or tombstone satisfies the guard.
Two concurrent attempts cannot both succeed without an intervening
retirement. Explicit false imposes no guard.

`upsert` defaults to false. A live target always follows normal update
semantics. Without upsert, fail on a missing or retired target. With
upsert, require an explicit type and apply creation semantics at the
requested identity. Materialize the fresh edits and supply the resolved
type, authority, body, metadata and exact ID to the selected create
implementation in the same scope and transaction. Only this internal revival
of a retired target may reuse a permanent ID. No public create argument
enables revival. Apply defaults and require a complete valid result.
Replace supplies a value and merge starts from an
empty record. Reject JSON Patch without a live target. Revival MUST
continue the same permanent identity and history with fresh editable
state. Preserve the original `createdAt` when recorded. The new revision
has its own commit time and `inception: "revive"`. No prior properties,
metadata or type are implicitly restored.

## delete

Retire one target and handle declared dependents. Use a dry run to inspect the affected resources before deciding whether to proceed. The [shared write rules](#writes) define revision and [filter](#filter) guards.

```lumen!
---extern.bdp.limits: DeleteLimits
---bdp.path: core/delete
operation delete(target: unpinned<any>,
                 ---extern.cli.flag: if-revision
                 ifRevision?: Rev,
                 precondition?: Filter, cascade?: bool, dryRun?: bool)
  -> DeleteResult
```

### DeleteLimits

The installation describes which guards can protect a deletion.

```lumen!
type DeleteLimits {
  ifRevision?: bool,
  precondition?: bool
}
```

### DeleteResult

The result lists the affected resources and records whether the request was a preview and whether a cascade requires consent.

```lumen!
type DeleteResult {
  affected: [ref<any>]
  cascadeRequired: bool
  dryRun: bool
}
```

### Requirements

#### [write-delete] Apply graph policy once per resource

Both flags default to false. Start with the live target. Only add dependents
when a package explicitly defines a deletion policy. Without one the
target alone is affected.
Repeat until no new dependent remains, deduplicating by scope and ID.
Neither ID prefixes nor ordinary references imply dependency.
Check [managed links](../model/model.lumen.md#relationship) against
the final affected set for both preview and commit. A restriction is
a refusal, never a request for cascade consent.

Include each resource to be retired once in `affected`,
including the root. Preview references are
unpinned. For committed deletes return tombstone pins on versioned
stores and unpinned references otherwise. Set `cascadeRequired` exactly
when the set contains a resource besides the root.
A cycle or shared dependent MUST NOT run a registered delete twice.
Any refusal aborts the entire operation. Before revealing a consent
requirement or committing, check permission to disclose every result
and to perform every deletion. Refuse without disclosing hidden IDs.
If traversal or the complete result exceeds service limits, fail with
`limit-exceeded` before commit.

#### [write-preview] Separate inspection from consent

| dryRun | cascade | When dependents require consent |
|---|---|---|
| false | false | Refuse with `referential-integrity`. |
| false | true | Delete the complete authorized set atomically. |
| true | false | Report the proposed set with `cascadeRequired: true`. |
| true | true | Validate and report the proposed cascade. |

Return the effective `dryRun` value. A preview follows the same authorization,
dispatch, guards and validation as execution except for cascade consent.
It MUST NOT commit effects or allocate revisions. Refuse a preview that
would disclose an unauthorized dependency. Execution recomputes the set
and rechecks all conditions. A preview confers no rights or reservation.

## Client integration notes

These examples apply to higher-level adapters that combine several single-resource writes.

- Submit one call with ordered unpinned targets. Reject pins and a shared
  `ifRevision` on multiple targets before any effects. Keep one result per
  input and preserve each successful update representation. A failed
  sibling does not undo a successful target.
- If a client combines property assignments and removals, translate both
  to one atomic edit. Reject overlapping paths. Escape JSON Pointer
  segments and handle absent removals according to the adapter contract.
- For a consented delete of [parent, child, parent] where parent cascades
  to child, simulate preview in input order across implementations. The
  later inputs are skipped for earlier cascade and earlier target,
  respectively. A blocked root claims nothing. Preserve its proposed
  affected set when consent is missing.
- The CLI sends `dryRun` explicitly, true for preview or in the absence of
  force. Force alone grants neither cascade nor an orphan policy.

## Acceptance cases

1. On a versioned service with replay support, lose a create reply, edit the
   resource and retry the same keyed call. After reauthorization recover
   the original pinned result. Race two changes from one revision. Only
   one state-changing write can win.
2. Install a package over an informal name. Read the old revision unchanged,
   explicitly adopt the type and verify dispatch. Deactivate the package.
   Permit a guarded title edit. Refuse removal while the value requires it,
   and refuse an otherwise valid upsert of a missing instance.
3. Merge a nested object and patch metadata in one call. A failing patch
   leaves both unchanged. Retype with an incompatible body and verify no change.
4. Revive a tombstone by merge. Check fresh state, retained history and
   create dispatch. Repeat on separate tombstones with a guard or JSON
   Patch and require refusal.
5. Store a reference from A to B. Preview deleting B with both cascade
   settings. Without a declared policy only B is affected.
6. Rebind a prefix from A to B. Test both name spellings above, then
   replace a registered implementation with an incompatible signature.
   Verify no write runs under the wrong authority or signature.
7. Give two scopes the same local ID. Store a reference to the second
   scope as a property in the first. Use that reference as the target
   of update and delete and require refusal, no outbound call and no
   change in either scope. Reject a top-level `scope` even when null.
