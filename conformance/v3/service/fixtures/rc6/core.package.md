---
package: core
version: 0.2.3
authority:
  scope: uri
  id: https://pkg.gastownhall.dev/core
  rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
imports:
  model:
    authority:
      scope: uri
      id: https://pkg.gastownhall.dev/model
      rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
    version: 0.2.3
beadTypes:
  rel:
    typeParameters:
      F: {}
      T: {}
    refines: model.Bead
    properties:
      source:
        type: ref
        arguments:
        - type: F
      target:
        type: ref
        arguments:
        - type: T
    additionalProperties:
      type: any
  Alias:
    refines: model.Bead
    properties:
      target:
        type: ref
        arguments:
        - type: any
  RelationshipType:
    refines: model.BeadType
    properties:
      source:
        type: model.TypeRef
        optional: true
      target:
        type: model.TypeRef
        optional: true
      referentialIntegrity:
        anyOf:
        - const: cascade
        - const: dangle
        optional: true
      unique:
        type: bool
        optional: true
      acyclic:
        type: bool
        optional: true
      symmetric:
        type: bool
        optional: true
      reflexive:
        type: bool
        optional: true
  Capabilities:
    refines: model.Bead
    properties:
      scope:
        type: ScopeCapabilities
      basis:
        type: BasisCapabilities
beadSchemas:
  AliasCaps:
    properties: {}
  ProjectedResource:
    $metadata:
      jsonschema:
        projected: true
    properties:
      id:
        type: model.ResourceId
      authority:
        type: model.Authority
        optional: true
      type:
        type: model.PathString
      body:
        type: any
        optional: true
      metadata:
        type: model.Metadata
        optional: true
      provenance:
        type: Provenance
        optional: true
      createdAt:
        type: Timestamp
        optional: true
      storageClass:
        type: StorageClass
        optional: true
      retired:
        type: bool
        optional: true
  JsonPointer:
    type: string
  selector:
    properties:
      include:
        type: array
        items:
          type: JsonPointer
        optional: true
      omit:
        type: array
        items:
          type: JsonPointer
        optional: true
      expand:
        type: array
        items:
          type: model.LocalName
        optional: true
  FieldPath:
    type: array
    items:
      type: string
  listCondition:
    arms:
      compare:
        properties:
          field:
            type: FieldPath
          op:
            anyOf:
            - const: eq
            - const: ne
            - const: lt
            - const: le
            - const: gt
            - const: ge
            - const: in
          value:
            type: any
      matches:
        properties:
          field:
            type: FieldPath
          pattern:
            type: string
          using:
            anyOf:
            - const: substring
            - const: glob
            - const: regex
      has:
        properties:
          field:
            type: FieldPath
      missing:
        properties:
          field:
            type: FieldPath
      contains:
        properties:
          field:
            type: FieldPath
          value:
            type: any
      contains-any:
        properties:
          field:
            type: FieldPath
          values:
            type: array
            items:
              type: any
      excludes:
        properties:
          field:
            type: FieldPath
          value:
            type: any
      is-type:
        properties:
          type:
            type: model.TypeRef
          match:
            anyOf:
            - const: exact
            - const: is-a
            optional: true
            default: is-a
      not:
        properties:
          condition:
            type: listCondition
  Filter:
    type: array
    items:
      type: listCondition
  SortKey:
    properties:
      field:
        type: FieldPath
      direction:
        anyOf:
        - const: asc
        - const: desc
        optional: true
  ConditionKind:
    anyOf:
    - const: compare
    - const: matches
    - const: has
    - const: missing
    - const: contains
    - const: contains-any
    - const: excludes
    - const: is-type
    - const: not
  ListLimits:
    properties:
      conditions:
        type: array
        items:
          type: ConditionKind
        optional: true
        $metadata:
          jsonschema:
            uniqueItems: true
        uniqueItems: true
      sort:
        type: bool
        optional: true
      selector:
        type: bool
        optional: true
      maxLimit:
        type: model.integer
        optional: true
        $metadata:
          jsonschema:
            minimum: 0
        minimum: 0
  UpdateLimits:
    properties:
      ifRevision:
        type: bool
        optional: true
      precondition:
        type: bool
        optional: true
  DeleteLimits:
    properties:
      ifRevision:
        type: bool
        optional: true
      precondition:
        type: bool
        optional: true
  RequestedId:
    properties:
      kind:
        anyOf:
        - const: exact
        - const: prefix
      value:
        type: string
  Edit:
    $metadata:
      jsonschema:
        open: true
    typeParameters:
      T: {}
    arms:
      replace:
        properties:
          value:
            type: T
      merge:
        properties:
          value:
            properties: {}
            additionalProperties:
              type: any
      jsonpatch:
        properties:
          operations:
            type: JsonPatch
  DeleteResult:
    properties:
      affected:
        type: array
        items:
          type: ref
          arguments:
          - type: any
      cascadeRequired:
        type: bool
      dryRun:
        type: bool
  AbsoluteHttpUrl:
    $metadata:
      jsonschema:
        format: uri
    format: uri
    type: string
  ref:
    typeParameters:
      T: {}
    type: model.ResourceRef
  rep:
    typeParameters:
      T: {}
    properties:
      id:
        type: model.ResourceId
      authority:
        type: model.Authority
        optional: true
      type:
        type: model.PathString
      body:
        type: T
      metadata:
        type: model.Metadata
        optional: true
      provenance:
        type: Provenance
        optional: true
      createdAt:
        type: Timestamp
        optional: true
      storageClass:
        type: StorageClass
        optional: true
      retired:
        type: bool
        optional: true
  Resource:
    type: rep
    arguments:
    - type: any
  RevisionModel:
    anyOf:
    - const: versioned
    - const: unversioned
  IdModel:
    anyOf:
    - const: permanent
    - const: reusable
  pinned:
    typeParameters:
      T: {}
    refines: ref
    arguments:
    - type: T
    properties:
      rev:
        type: model.Rev
  unpinned:
    typeParameters:
      T: {}
    refines: ref
    arguments:
    - type: T
    properties:
      rev:
        type: 'null'
        optional: true
  StorageClass:
    anyOf:
    - const: durable
    - const: ephemeral
    - const: intrinsic
  Timestamp:
    $metadata:
      jsonschema:
        format: date-time
    format: date-time
    type: string
  Provenance:
    properties:
      principals:
        type: array
        items:
          type: Principal
      inception:
        anyOf:
        - const: create
        - const: import
        - const: revive
        - const: unknown
      committedAt:
        type: Timestamp
      previousRevision:
        type: model.Rev
        optional: true
      message:
        type: string
        optional: true
      metadata:
        type: model.Metadata
        optional: true
  Principal:
    properties:
      id:
        type: model.AbsoluteUri
      displayName:
        type: string
        optional: true
      roles:
        type: array
        items:
          type: string
        optional: true
      basis:
        type: IdentityBasis
      authority:
        type: model.AbsoluteUri
        optional: true
  IdentityBasis:
    $metadata:
      jsonschema:
        open: true
    anyOf:
    - const: writer-supplied
    - const: channel-authenticated
    - const: unknown
  Problem:
    properties:
      type:
        type: model.AbsoluteUri
      title:
        type: string
      status:
        type: model.integer
      code:
        type: ProblemCode
      retry:
        anyOf:
        - const: never
        - const: after-state-change
        - const: after-delay
      detail:
        type: string
        optional: true
      instance:
        type: model.AbsoluteUri
        optional: true
    additionalProperties:
      type: any
  ProblemCode:
    anyOf:
    - const: malformed-request
    - const: invalid-parameter
    - const: unauthenticated
    - const: forbidden
    - const: resource-not-found
    - const: resource-erased
    - const: revision-mismatch
    - const: precondition-failed
    - const: identity-taken
    - const: referential-integrity
    - const: validation-failed
    - const: cursor-expired
    - const: request-too-large
    - const: unsupported-media-type
    - const: limit-exceeded
    - const: rate-limited
    - const: capability-not-supported
    - const: temporarily-unavailable
    - const: not-acceptable
  ServiceDescriptor:
    properties:
      version:
        type: model.SemVer
      about:
        type: model.Markdown
        optional: true
      revision:
        type: model.Rev
        optional: true
      supportedVersions:
        type: array
        items:
          type: SupportedVersion
        optional: true
      scope:
        type: model.BdpScope
        optional: true
      base:
        type: AbsoluteHttpUrl
        optional: true
      links:
        type: ServiceLinks
  SupportedVersion:
    properties:
      version:
        type: model.SemVer
      spec:
        type: AbsoluteHttpUrl
  ServiceLinks:
    properties:
      serviceMeta:
        type: AbsoluteHttpUrl
      serviceDoc:
        type: AbsoluteHttpUrl
        optional: true
      changes:
        type: AbsoluteHttpUrl
        optional: true
  Cursor:
    type: string
  Ordinal:
    type: model.integer
  ChangeEvent:
    anyOf:
    - type: Created
    - type: Updated
    - type: Deleted
    - type: CallEnter
    - type: CallLeave
  ChangeEnvelope:
    properties:
      ordinal:
        type: Ordinal
      at:
        type: Timestamp
      transaction:
        type: Transaction
      cause:
        type: Cause
        optional: true
      causedBy:
        type: Cause
        optional: true
      callId:
        type: CallId
        optional: true
      calledBy:
        type: CallId
        optional: true
  ResourceChange:
    refines: ChangeEnvelope
    properties:
      subject:
        type: model.ResourceId
      subjectType:
        type: model.PathString
        optional: true
      subjectAuthority:
        type: model.Authority
        optional: true
  Created:
    refines: ResourceChange
    properties:
      representation:
        type: Resource
  Updated:
    refines: ResourceChange
    properties:
      content:
        type: ChangeContent
  Deleted:
    refines: ResourceChange
    properties:
      provenance:
        type: Provenance
  ChangeContent:
    arms:
      full:
        properties:
          representation:
            type: Resource
      patch:
        properties:
          patch:
            type: JsonPatch
          provenance:
            type: Provenance
  JsonPatchOp:
    properties:
      op:
        anyOf:
        - const: add
        - const: remove
        - const: replace
        - const: move
        - const: copy
        - const: test
      path:
        type: string
      value:
        type: any
        optional: true
      from:
        type: string
        optional: true
  JsonPatch:
    type: array
    items:
      type: JsonPatchOp
  Request:
    properties:
      arguments:
        properties: {}
        additionalProperties:
          type: any
      causedBy:
        type: Cause
        optional: true
      calledBy:
        type: CallId
        optional: true
      provenance:
        type: CallerProvenance
        optional: true
      idempotencyKey:
        type: IdempotencyKey
        optional: true
      metadata:
        type: model.Metadata
        optional: true
  CallerProvenance:
    properties:
      principals:
        type: array
        items:
          type: CallerPrincipal
        optional: true
      message:
        type: string
        optional: true
      metadata:
        type: model.Metadata
        optional: true
  CallerPrincipal:
    properties:
      id:
        type: model.AbsoluteUri
      displayName:
        type: string
        optional: true
      roles:
        type: array
        items:
          type: string
        optional: true
  Result:
    typeParameters:
      T: {}
      E: {}
    arms:
      success:
        properties:
          value:
            type: T
      failure:
        properties:
          error:
            type: E
  Outcome:
    $metadata:
      jsonschema:
        open: true
    typeParameters:
      T: {}
      E: {}
    anyOf:
    - type: Result
      arguments:
      - type: T
      - type: E
    - properties:
        kind:
          const: fault
        problem:
          type: Problem
    - properties:
        kind:
          const: canceled
        reason:
          type: string
          optional: true
  Reply:
    properties:
      outcome:
        type: Outcome
        arguments:
        - type: any
        - type: any
      cause:
        type: Cause
      callId:
        type: CallId
      transaction:
        type: Transaction
        optional: true
      metadata:
        type: model.Metadata
        optional: true
  Cause:
    type: string
  CallId:
    type: string
  Transaction:
    type: string
  IdempotencyKey:
    $metadata:
      jsonschema:
        pattern: ^[A-Za-z0-9_-]{1,256}$
    pattern: ^[A-Za-z0-9_-]{1,256}$
    type: string
  CallEnter:
    refines: ChangeEnvelope
    properties:
      operation:
        type: ref
        arguments:
        - type: model.Operation
  CallLeave:
    refines: ChangeEnvelope
    properties:
      outcome:
        type: Outcome
        arguments:
        - type: any
        - type: any
  ExportBegin:
    properties:
      kind:
        const: export-begin
      scope:
        type: AbsoluteHttpUrl
      cursor:
        type: Cursor
      changeOrdinal:
        type: Ordinal
        optional: true
  ExportRecord:
    anyOf:
    - type: ExportBegin
    - type: Resource
    - type: ExportEnd
  ExportEnd:
    properties:
      kind:
        const: export-end
      count:
        type: model.integer
  ImportPolicy:
    anyOf:
    - const: fail
    - const: skip
    - const: replace
  ImportConflict:
    properties:
      ordinal:
        type: Ordinal
      id:
        type: ref
        arguments:
        - type: any
        optional: true
      revision:
        type: model.Rev
        optional: true
      reason:
        type: string
  ImportReport:
    properties:
      imported:
        type: model.integer
      skipped:
        type: model.integer
      conflicts:
        type: array
        items:
          type: ImportConflict
  ScopeCapabilities:
    properties:
      storageClasses:
        type: array
        items:
          type: StorageClass
      revisionModel:
        type: RevisionModel
      idModel:
        type: IdModel
      aliases:
        type: AliasCaps
        optional: true
  ReadLimits:
    properties:
      maxLimit:
        type: model.integer
        optional: true
  BasisCapabilities:
    properties:
      show:
        properties: {}
      list:
        type: ReadLimits
      revisions:
        type: ReadLimits
        optional: true
      changes:
        properties:
          sse:
            type: bool
        optional: true
      types:
        properties: {}
        optional: true
      operations:
        properties: {}
        optional: true
      export:
        properties:
          history:
            type: bool
        optional: true
      import:
        properties:
          history:
            type: bool
        optional: true
      call:
        properties: {}
        optional: true
operations:
  show:
    parameters:
      target:
        type: ref
        arguments:
        - type: any
      select:
        type: selector
        optional: true
    success:
      type: ProjectedResource
    responseFormat:
    - json
    safe: true
    idempotent: true
  list:
    parameters:
      where:
        type: Filter
        optional: true
      sort:
        type: array
        items:
          type: SortKey
        optional: true
      limit:
        type: model.integer
        optional: true
      select:
        type: selector
        optional: true
    success:
      type: array
      items:
        type: ProjectedResource
    responseFormat:
    - json
    safe: true
    idempotent: true
    limits:
      type: ListLimits
  create:
    parameters:
      type:
        type: model.PathString
      authority:
        anyOf:
        - type: model.Authority
        - type: 'null'
        optional: true
      body:
        type: any
        optional: true
      metadata:
        type: model.Metadata
        optional: true
      requestedId:
        type: RequestedId
        optional: true
    success:
      type: rep
      arguments:
      - type: any
    responseFormat:
    - json
  update:
    parameters:
      target:
        type: unpinned
        arguments:
        - type: any
      type:
        anyOf:
        - type: model.PathString
        - type: 'null'
        optional: true
      authority:
        anyOf:
        - type: model.Authority
        - type: 'null'
        optional: true
      body:
        type: Edit
        arguments:
        - type: any
        optional: true
      metadata:
        type: Edit
        arguments:
        - type: model.Metadata
        optional: true
      ifRevision:
        type: model.Rev
        optional: true
      precondition:
        type: Filter
        optional: true
      upsert:
        type: bool
        optional: true
    success:
      type: rep
      arguments:
      - type: any
    responseFormat:
    - json
    limits:
      type: UpdateLimits
  delete:
    parameters:
      target:
        type: unpinned
        arguments:
        - type: any
      ifRevision:
        type: model.Rev
        optional: true
      precondition:
        type: Filter
        optional: true
      cascade:
        type: bool
        optional: true
      dryRun:
        type: bool
        optional: true
    success:
      type: DeleteResult
    responseFormat:
    - json
    limits:
      type: DeleteLimits
---

# Core

[show](#show) · [list](#list) · [create](#create) · [update](#update) · [delete](#delete) · [Wire formats](#core-wire-formats)

Core defines application data behavior. It imports the
[type vocabulary](model.package.md) and supplies the exact
[wire formats](#core-wire-formats) for [Protocol](protocol.lumen.md).

## Graph and names

Relationships connect resources. Aliases provide alternate names within a scope.

### rel

A relationship connects its source to its target. Each endpoint refers to a resource.

```lumen
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `source` | `ref<F>` ([ref](#ref)) | Required |
| `target` | `ref<T>` ([ref](#ref)) | Required |

### RelationshipType

A relationship type declares the permitted endpoints and the constraints on edges of that type.

```lumen
type RelationshipType is BeadType {
  source?:               TypeRef
  target?:               TypeRef
  referentialIntegrity?: "cascade" | "dangle"
  unique?:               bool
  acyclic?:              bool
  symmetric?:            bool
  reflexive?:            bool
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `source` | [`TypeRef`](model.package.md#typeref) | Optional |
| `target` | [`TypeRef`](model.package.md#typeref) | Optional |
| `referentialIntegrity` | `"cascade" \| "dangle"` | Optional |
| `unique` | `bool` | Optional |
| `acyclic` | `bool` | Optional |
| `symmetric` | `bool` | Optional |
| `reflexive` | `bool` | Optional |

#### Requirements

##### [relationship-identity] Use structural endpoints

The service MUST enforce endpoint types and relationship constraints on every write path. A unique edge is keyed by the declaring type, source and target. A subtype inheriting that declaration shares its key. Without uniqueness, distinct edges can have the same endpoints.

##### [relationship-lifetime] Apply deletion policy to edges

Deleting an endpoint MUST apply the relationship type’s cascade or dangle policy to incident edges. Neither arbitrary references nor the spelling of an ID create a cascade.

##### [relationship-constraints] Enforce graph constraints

An acyclic type MUST reject cycles, including self-edges. A symmetric type relates both directions. Enforce uniqueness at the declaring type as specified in [structural endpoints](#graph-and-names). Graph validation and the mutation must agree at commit.

### Alias

An alias gives another resource a local name.

```lumen
type Alias is Bead {
  target: ref<any>
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `target` | `ref<any>` ([ref](#ref)) | Required |

#### Requirements

##### [alias-single-hop] Resolve an alias once

An alias MUST identify a non-alias target in the same scope. Read the stored alias at its own ID. An overlay lookup returns the target’s identity and respects any pin. A dangling alias does not create its target.

### AliasCaps

The presence of this record advertises alias support.

```lumen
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
for the value returned.

## show

Read a resource at its current or pinned revision. Supply a [selector](#selector) to retrieve a projection.

```lumen
---bdp.path: core/show
readonly operation show(target: ref<any>, select?: selector) -> ProjectedResource
```

**Parameters**

| Name | Type | Presence |
| --- | --- | --- |
| `target` | `ref<any>` ([ref](#ref)) | Required |
| `select` | [`selector`](#selector) | Optional |

**Returns**

| Type |
| --- |
| [`ProjectedResource`](#projectedresource) |

### selector

Choose which locations to include or omit and which references to expand.

```lumen
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `include` | `[JsonPointer]` ([JsonPointer](#jsonpointer)) | Optional |
| `omit` | `[JsonPointer]` ([JsonPointer](#jsonpointer)) | Optional |
| `expand` | `[LocalName]` ([LocalName](model.package.md#localname)) | Optional |

### JsonPointer

A JSON Pointer identifies a location within the representation.

```lumen
type JsonPointer is string
```

### ProjectedResource

The result retains the resource identity and type. A projection can omit the body or individual fields.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `id` | [`ResourceId`](model.package.md#resourceid) | Required |
| `authority` | [`Authority`](model.package.md#authority) | Optional |
| `type` | [`PathString`](model.package.md#pathstring) | Required |
| `body` | `any` | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |
| `provenance` | [`Provenance`](#provenance) | Optional |
| `createdAt` | [`Timestamp`](#timestamp) | Optional |
| `storageClass` | [`StorageClass`](#storageclass) | Optional |
| `retired` | `bool` | Optional |

### Requirements

#### [core-show-get] Read one resource by GET

Core’s `show` is the signature of [Protocol Show](protocol.lumen.md#s4-2).
Identify it by Core authority and member name, even under a different
installation path. An unrelated operation named `show` keeps its own binding.
Clients MUST use GET for Core Show with every combination of arguments.
The service MUST refuse an attempted Call of Core Show before dispatch.

Resolve the target scope at the client. Use `target.id` as the resource
path and, when pinned, send `target.rev` as `revision`. For example,
`{"id":"issues/42","rev":"r7"}` reads `GET /issues/42?revision=r7`.
When supplied, encode `select` once as a UTF-8 JSON query value on that
same GET. The response is the resource itself, whole by default.
[Conditional reads](protocol.lumen.md#s3-7) apply to the selected
representation. A 304 reuses the matching cached result.

Apply `include` first and subtract `omit`. Preserve `id` and `type`,
ignore absent pointers and compact arrays in order. Expand only authorized
local references. Reject unsupported selections with 400. A projected
result may be incomplete and cannot establish the full replacement state.

A client offering multi-ID show issues one GET per input against the
appropriate service. Preserve input order, duplicate positions, pins
and each individual miss, including the distinction between 404 and 410.
The reads share no snapshot guarantee.

## list

Call the installed Core list operation to filter or order resources. Use the same [selector](#selector) as [show](#show) to project the results.
[Protocol List](protocol.lumen.md#s4-3) remains the flat ID walk.

```lumen
---extern.bdp.limits: ListLimits
---bdp.path: core/list
readonly operation list(where?: Filter, sort?: [SortKey],
                      limit?: integer, select?: selector) -> [ProjectedResource]
```

**Parameters**

| Name | Type | Presence |
| --- | --- | --- |
| `where` | [`Filter`](#filter) | Optional |
| `sort` | `[SortKey]` ([SortKey](#sortkey)) | Optional |
| `limit` | [`integer`](model.package.md#integer) | Optional |
| `select` | [`selector`](#selector) | Optional |

**Returns**

| Type |
| --- |
| `[ProjectedResource]` ([ProjectedResource](#projectedresource)) |

### Filter

All conditions in the array must match. The same predicate language applies to write guards.

```lumen
type Filter is [ listCondition ]
```

### listCondition

A single predicate tests a field, checks the type or negates a condition.

```lumen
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

**Alternatives**

| Kind | Payload |
| --- | --- |
| `compare` | `{ field: FieldPath, op: "eq" \| "ne" \| "lt" \| "le" \| "gt" \| "ge" \| "in", value: any }` ([FieldPath](#fieldpath)) |
| `matches` | `{ field: FieldPath, pattern: string, using: "substring" \| "glob" \| "regex" }` ([FieldPath](#fieldpath)) |
| `has` | `{ field: FieldPath }` ([FieldPath](#fieldpath)) |
| `missing` | `{ field: FieldPath }` ([FieldPath](#fieldpath)) |
| `contains` | `{ field: FieldPath, value: any }` ([FieldPath](#fieldpath)) |
| `contains-any` | `{ field: FieldPath, values: [any] }` ([FieldPath](#fieldpath)) |
| `excludes` | `{ field: FieldPath, value: any }` ([FieldPath](#fieldpath)) |
| `is-type` | `{ type: TypeRef, match?: "exact" \| "is-a" }` ([TypeRef](model.package.md#typeref)) |
| `not` | `{ condition: listCondition }` ([listCondition](#listcondition)) |

### FieldPath

Each segment names a field, starting at the resource envelope.

```lumen
type FieldPath is [ string ]
```

### SortKey

A sort key selects a field and an optional direction.

```lumen
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `field` | [`FieldPath`](#fieldpath) | Required |
| `direction` | `"asc" \| "desc"` | Optional |

### ListLimits

The installed operation can restrict predicates, sorting, projection and result size.

```lumen
type ListLimits {
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  sort?: bool,
  selector?: bool,
  ---jsonschema: { minimum: 0 }
  maxLimit?: integer
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `conditions` | `[ConditionKind]` ([ConditionKind](#conditionkind)) | Optional |
| `sort` | `bool` | Optional |
| `selector` | `bool` | Optional |
| `maxLimit` | [`integer`](model.package.md#integer) | Optional |

### ConditionKind

These names identify the wire forms of conditions in the installed limits.

```lumen
type ConditionKind is "compare" | "matches" | "has" | "missing" | "contains" | "contains-any" | "excludes" | "is-type" | "not"
```

**Alternatives**

| Value |
| --- |
| `"compare"` |
| `"matches"` |
| `"has"` |
| `"missing"` |
| `"contains"` |
| `"contains-any"` |
| `"excludes"` |
| `"is-type"` |
| `"not"` |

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
matches. Return one array, including `[]` for no matches.

#### [core-list-limits] Enforce the installed restrictions

Use the installed operation’s `ListLimits` under the Package rules.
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

## Writes

The following rules apply to [create](#create), [update](#update) and [delete](#delete).

### Requirements

#### [write-scope] Address one resource in the local scope

Each Core write addresses one resource through [Call](protocol.lumen.md#s5-2).
Create allocates in the addressed scope. Show, update and delete operate
only on targets in that scope. For example, an update can store a foreign
reference in `body` but cannot use it as `target`.

#### [write-atomic] Commit the complete operation together

The service MUST authorize the operation, check the current state and guards,
resolve the implementation and validate its effects in one atomic transaction.
Reflect these writes as atomic. A refusal leaves no partial effects.
A successful create or update returns
the resulting representation, including service-managed fields. Apply the
[revision rules](protocol.lumen.md#s2-1) to each affected resource.

Update and delete take an unpinned target. Reject a supplied revision pin.
Both guards apply to the current live target before editing or retiring it.
Compare `ifRevision` by equality and require every `precondition` clause
to match. Fail a mismatch with `revision-mismatch` or `precondition-failed`,
respectively. Reject a revision guard on an unversioned scope. Neither
guard can succeed without a live target. After request validation and
authorization, report `resource-not-found` for an absent target and
`resource-erased` for a retired one before comparing guards, except for
unguarded upsert. On a live target check revision before precondition.
The guards apply only to the requested target.

#### [write-guard-limits] Advertise each guard independently

Update and delete each declare their own [operation limits](model.package.md#operation-limits).
In a verified limits contract, false disables the corresponding guard.
An omitted restriction permits it. An unversioned installation MUST
publish `ifRevision: false`. A service unable to check a condition at
commit MUST disable that guard for the entire installed operation,
including every type-specific handler. The other guard remains independent.

Refuse a well-formed unsupported guard before dispatch with a bare 501
`capability-not-supported` Problem under the [Protocol guard rule](protocol.lumen.md#s5-2).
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
| Live update with type omitted or unchanged | Retain the current authority including any pin unless explicitly supplied. |
| Live update with a different name | Resolve an omitted authority against the new name. |
| Explicit authority | Use that authority with the supplied or retained name. |
| Explicit null authority | Clear qualification. The resulting type is informal. |
| Explicit null type | Clear the name. Validation fails because a live representation requires a name. |

Each scope binds a root prefix to at most one installed Package at a time.
For automatic resolution the service MUST look up the first segment in
that map. Under a bound prefix, use the entire remaining path as the exact
key in the Package's members, then read the descriptor at its local ID.
Reject a missing member or a member other than a BeadType. Record the
descriptor body's `memberName` and `packageAuthority` as the resolved
pair. Prefix reservation applies only to automatic lookup. Outside reserved namespaces resolve recognized
registry types such as IANA `image/png`. Leave other names informal.
Reject ambiguous resolution. A supplied authority cannot silently fall
back to another authority.

Compare an update name literally with the stored `type` before lookup.
If `issue/bug` resolved to member `bug` under authority A, resubmitting
`bug` preserves A. Resubmitting `issue/bug` requests resolution again.
If the prefix now binds B, authorize the transition to B before dispatch.
To keep A across binding changes, omit the name or use the stored pair.

Store the resolved pair with the revision. Reads MUST preserve it even if a
binding changes. Installing a package over informal resources leaves them
informal. Adoption requires an explicit mutation. A resource whose defining
package is removed remains readable and deletable through generic Core.
Never substitute a same-named type for a missing authority or definition
pin. Preserve the incident-edge policy needed to delete orphans. Refuse
deletion if that policy cannot be enforced. Refuse ordinary edits under
the missing definition. Permit an authorized
change to an available type. A known external registry and an informal
type do not require installed package code.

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

```lumen
---bdp.path: core/create
operation create(type: PathString, authority?: Authority | null,
                 body?: any, metadata?: Metadata, requestedId?: RequestedId)
  -> rep<any>
```

**Parameters**

| Name | Type | Presence |
| --- | --- | --- |
| `type` | [`PathString`](model.package.md#pathstring) | Required |
| `authority` | `Authority \| null` ([Authority](model.package.md#authority)) | Optional |
| `body` | `any` | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |
| `requestedId` | [`RequestedId`](#requestedid) | Optional |

**Returns**

| Type |
| --- |
| `rep<any>` ([rep](#rep)) |

### RequestedId

Ask the service for an exact ID or an ID with a particular prefix.

```lumen
type RequestedId {
  kind: "exact" | "prefix",
  value: string
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `kind` | `"exact" \| "prefix"` | Required |
| `value` | `string` | Required |

### Requirements

#### [write-create] Allocate the ID and validate the initial state

Omit `requestedId` to delegate allocation. An exact request requires
that ID. A prefix constrains service allocation. The spelling of these
two forms is provisional. Create MUST fail on an occupied or retired
permanent ID. Use upsert for revival. Apply creation defaults and validate
the result, including when the caller omits the body.

## update

Update one live resource or request an upsert. The editable values are the type reference, body and metadata. See the [shared write rules](#writes) for revision and [filter](#filter) guards. Assign
the name and authority independently as described in [type resolution](#type-resolution-and-dispatch). Each supplied edit selects
one transformation of its own value. Omitted edits preserve existing values.

```lumen
---extern.bdp.limits: UpdateLimits
---bdp.path: core/update
operation update(target: unpinned<any>, type?: PathString | null,
                 authority?: Authority | null, body?: Edit<any>,
                 metadata?: Edit<Metadata>, ifRevision?: Rev,
                 precondition?: Filter, upsert?: bool)
  -> rep<any>
```

**Parameters**

| Name | Type | Presence |
| --- | --- | --- |
| `target` | `unpinned<any>` ([unpinned](#unpinned)) | Required |
| `type` | `PathString \| null` ([PathString](model.package.md#pathstring)) | Optional |
| `authority` | `Authority \| null` ([Authority](model.package.md#authority)) | Optional |
| `body` | `Edit<any>` ([Edit](#edit)) | Optional |
| `metadata` | `Edit<Metadata>` ([Edit](#edit), [Metadata](model.package.md#metadata)) | Optional |
| `ifRevision` | [`Rev`](model.package.md#rev) | Optional |
| `precondition` | [`Filter`](#filter) | Optional |
| `upsert` | `bool` | Optional |

**Returns**

| Type |
| --- |
| `rep<any>` ([rep](#rep)) |

### Edit

Choose one transformation for a body or metadata value. Each edit applies to its own input.

```lumen
---jsonschema: { open: true }
type Edit<T> is union {
  replace   { value: T }
  merge     { value: { ...: any } }
  jsonpatch { operations: JsonPatch }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `replace` | `{ value: T }` |
| `merge` | `{ value: { ...: any } }` |
| `jsonpatch` | `{ operations: JsonPatch }` ([JsonPatch](#jsonpatch)) |

### UpdateLimits

The installation describes support for revision and predicate guards independently.

```lumen
type UpdateLimits {
  ifRevision?: bool,
  precondition?: bool
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `ifRevision` | `bool` | Optional |
| `precondition` | `bool` | Optional |

### Requirements

#### [write-type-change] Validate the resulting state and preserve relationships

Compute the proposed state once. A change from task to bug preserves
unmodified properties and metadata. Validate the entire result against
the destination definition. Authorize the transition from the old state
as well as the resulting state. Local policy can restrict transitions.
A type change produces one successor revision on a versioned store.

The type parameter of `ref<T>` expresses intent. It creates no automatic
constraint on the referent. Do not infer an enforced schema constraint
(`Ref.to`) from that notation alone. An explicit schema target or relationship
declaration can require enforcement. Preserve incident relationships on update.
Reject an edit that violates enforced reference or endpoint constraints.
Update never cascades.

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
state. No prior properties, metadata or type are implicitly restored.

## delete

Retire one target and handle dependent relationships. Use a dry run to inspect the affected resources before deciding whether to proceed. The [shared write rules](#writes) define revision and [filter](#filter) guards.

```lumen
---extern.bdp.limits: DeleteLimits
---bdp.path: core/delete
operation delete(target: unpinned<any>, ifRevision?: Rev,
                 precondition?: Filter, cascade?: bool, dryRun?: bool)
  -> DeleteResult
```

**Parameters**

| Name | Type | Presence |
| --- | --- | --- |
| `target` | `unpinned<any>` ([unpinned](#unpinned)) | Required |
| `ifRevision` | [`Rev`](model.package.md#rev) | Optional |
| `precondition` | [`Filter`](#filter) | Optional |
| `cascade` | `bool` | Optional |
| `dryRun` | `bool` | Optional |

**Returns**

| Type |
| --- |
| [`DeleteResult`](#deleteresult) |

### DeleteLimits

The installation describes which guards can protect a deletion.

```lumen
type DeleteLimits {
  ifRevision?: bool,
  precondition?: bool
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `ifRevision` | `bool` | Optional |
| `precondition` | `bool` | Optional |

### DeleteResult

The result lists the affected resources and records whether the request was a preview and whether a cascade requires consent.

```lumen
type DeleteResult {
  affected: [ref<any>]
  cascadeRequired: bool
  dryRun: bool
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `affected` | `[ref<any>]` ([ref](#ref)) | Required |
| `cascadeRequired` | `bool` | Required |
| `dryRun` | `bool` | Required |

### Requirements

#### [write-delete] Apply graph policy once per resource

Both flags default to false. Start with the live target. At either endpoint
of a relationship, apply its declared `referentialIntegrity` policy,
inherited from its parent and defaulting to `dangle` at the root.
With `cascade`, add the relationship itself to the set of dependents.
With `dangle`, leave it in place. Never traverse to the opposite endpoint
merely because it is connected. Relationships can themselves be endpoints.
Repeat until no new dependent remains, deduplicating by scope and ID.
Neither ID prefixes nor ordinary references imply dependency.

Include each resource to be retired once in `affected`,
including the root and retiring relationships. Preview references are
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
   explicitly adopt the type and verify dispatch. Remove the package.
   Refuse ordinary update and allow explicit retyping or deletion.
3. Merge a nested object and patch metadata in one call. A failing patch
   leaves both unchanged. Retype with an incompatible incident edge and
   verify neither the edge nor the endpoint changes.
4. Revive a tombstone by merge. Check fresh state, retained history and
   create dispatch. Repeat on separate tombstones with a guard or JSON
   Patch and require refusal.
5. In a scope permitting cycles, use cascade edges E(A,F), F(A,E) and
   G(E,F). Preview A and expect exactly A, E, F and G, each visited once,
   with no new revisions. Hide G and require refusal without disclosure
   for all flag pairs. Restore access and change a guard before execution.
   Verify atomic refusal.
6. Rebind a prefix from A to B. Test both name spellings above, then
   replace a registered implementation with an incompatible signature.
   Verify no write runs under the wrong authority or signature.
7. Give two scopes the same local ID. Store a reference to the second
   scope as a property in the first. Use that reference as the target
   of update and delete and require refusal, no outbound call and no
   change in either scope. Reject a top-level `scope` even when null.

# Core wire formats

These declarations complete the [Protocol](protocol.lumen.md) contract.
Use the shared values of the [type system](model.package.md).
The five data operations are declared in [Core](#core).

## Scopes and identifiers

### AbsoluteHttpUrl

An absolute HTTP or HTTPS URL locates a service or a resource.

```lumen
---jsonschema: { format: "uri" }
type AbsoluteHttpUrl is string
```

## References and representations

### ref

A reference identifies a resource. The type argument expresses the caller’s intended use.

```lumen
type ref<T> is ResourceRef
```

### rep

A representation combines a resource identity and its body with the service’s account of that state.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `id` | [`ResourceId`](model.package.md#resourceid) | Required |
| `authority` | [`Authority`](model.package.md#authority) | Optional |
| `type` | [`PathString`](model.package.md#pathstring) | Required |
| `body` | `T` | Required |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |
| `provenance` | [`Provenance`](#provenance) | Optional |
| `createdAt` | [`Timestamp`](#timestamp) | Optional |
| `storageClass` | [`StorageClass`](#storageclass) | Optional |
| `retired` | `bool` | Optional |

### Resource

This is the representation used when the body type is unknown.

```lumen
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

```lumen
type RevisionModel is "versioned" | "unversioned"
```

**Alternatives**

| Value |
| --- |
| `"versioned"` |
| `"unversioned"` |

### IdModel

The identity model tells clients whether retired IDs can be reused.

```lumen
type IdModel is "permanent" | "reusable"
```

**Alternatives**

| Value |
| --- |
| `"permanent"` |
| `"reusable"` |

## Pinned and unpinned references

### pinned

A pinned reference selects one revision of the resource.

```lumen
type pinned<T>   is ref<T> { rev: Rev }
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `rev` | [`Rev`](model.package.md#rev) | Required |

### unpinned

An unpinned reference addresses the resource without selecting a revision.

```lumen
type unpinned<T> is ref<T> { rev?: null }
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `rev` | `null` | Optional |

## Storage classes and resource lifetime

### StorageClass

The storage class describes how the scope retains the resource.

```lumen
type StorageClass is union {
  "durable"
  "ephemeral"
  "intrinsic"
}
```

**Alternatives**

| Value |
| --- |
| `"durable"` |
| `"ephemeral"` |
| `"intrinsic"` |

## Metadata and provenance

### Timestamp

A timestamp identifies an instant using the date-time format.

```lumen
---jsonschema: { format: "date-time" }
type Timestamp is string
```

### Provenance

Provenance records the principals, origin and time of a committed state.

```lumen
type Provenance {
  principals:        [ Principal ],
  inception:         "create" | "import" | "revive" | "unknown",
  committedAt:       Timestamp,
  previousRevision?: Rev,
  message?:          string,
  metadata?:         Metadata
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `principals` | `[Principal]` ([Principal](#principal)) | Required |
| `inception` | `"create" \| "import" \| "revive" \| "unknown"` | Required |
| `committedAt` | [`Timestamp`](#timestamp) | Required |
| `previousRevision` | [`Rev`](model.package.md#rev) | Optional |
| `message` | `string` | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |

### Principal

A principal identifies a participant and the basis for that attribution.

```lumen
type Principal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ],
  basis:        IdentityBasis,
  authority?:   AbsoluteUri
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `id` | [`AbsoluteUri`](model.package.md#absoluteuri) | Required |
| `displayName` | `string` | Optional |
| `roles` | `[string]` | Optional |
| `basis` | [`IdentityBasis`](#identitybasis) | Required |
| `authority` | [`AbsoluteUri`](model.package.md#absoluteuri) | Optional |

### IdentityBasis

This value distinguishes caller assertions from identities authenticated by the channel.

```lumen
---jsonschema: { open: true }
type IdentityBasis is union {
  "writer-supplied"
  "channel-authenticated"
  "unknown"
}
```

**Alternatives**

| Value |
| --- |
| `"writer-supplied"` |
| `"channel-authenticated"` |
| `"unknown"` |

## Status codes and problems

### Problem

A problem describes a fault, its HTTP status and when a retry might be useful.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `type` | [`AbsoluteUri`](model.package.md#absoluteuri) | Required |
| `title` | `string` | Required |
| `status` | [`integer`](model.package.md#integer) | Required |
| `code` | [`ProblemCode`](#problemcode) | Required |
| `retry` | `"never" \| "after-state-change" \| "after-delay"` | Required |
| `detail` | `string` | Optional |
| `instance` | [`AbsoluteUri`](model.package.md#absoluteuri) | Optional |

### ProblemCode

This code lets clients recognize a fault without parsing its human-readable detail.

```lumen
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable" | "not-acceptable"
```

**Alternatives**

| Value |
| --- |
| `"malformed-request"` |
| `"invalid-parameter"` |
| `"unauthenticated"` |
| `"forbidden"` |
| `"resource-not-found"` |
| `"resource-erased"` |
| `"revision-mismatch"` |
| `"precondition-failed"` |
| `"identity-taken"` |
| `"referential-integrity"` |
| `"validation-failed"` |
| `"cursor-expired"` |
| `"request-too-large"` |
| `"unsupported-media-type"` |
| `"limit-exceeded"` |
| `"rate-limited"` |
| `"capability-not-supported"` |
| `"temporarily-unavailable"` |
| `"not-acceptable"` |

## Discovery · `GET /`

### ServiceDescriptor

The scope root identifies the protocol version and links to discovery resources.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `version` | [`SemVer`](model.package.md#semver) | Required |
| `about` | [`Markdown`](model.package.md#markdown) | Optional |
| `revision` | [`Rev`](model.package.md#rev) | Optional |
| `supportedVersions` | `[SupportedVersion]` ([SupportedVersion](#supportedversion)) | Optional |
| `scope` | [`BdpScope`](model.package.md#bdpscope) | Optional |
| `base` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Optional |
| `links` | [`ServiceLinks`](#servicelinks) | Required |

### SupportedVersion

A version advertisement pairs a protocol version with its specification.

```lumen
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `version` | [`SemVer`](model.package.md#semver) | Required |
| `spec` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Required |

### ServiceLinks

The service metadata link locates capabilities. Other links can identify documentation and the change log.

```lumen
type ServiceLinks {
  serviceMeta: AbsoluteHttpUrl,
  serviceDoc?:  AbsoluteHttpUrl,
  changes?:     AbsoluteHttpUrl
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `serviceMeta` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Required |
| `serviceDoc` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Optional |
| `changes` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Optional |

## Revision history · `GET /{id}/-/revisions`

### Cursor

A cursor carries the position from which a traversal can continue.

```lumen
type Cursor is string
```

## Changes · `GET /-/changes`

### Ordinal

An ordinal orders events within one change log.

```lumen
type Ordinal is integer
```

### ChangeEvent

Each event describes a resource change or an invocation boundary.

```lumen
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

**Alternatives**

| Value |
| --- |
| [`Created`](#created) |
| [`Updated`](#updated) |
| [`Deleted`](#deleted) |
| [`CallEnter`](#callenter) |
| [`CallLeave`](#callleave) |

### ChangeEnvelope

All events carry an ordinal, time and transaction identity. Correlation fields connect an event to the work that caused it.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `ordinal` | [`Ordinal`](#ordinal) | Required |
| `at` | [`Timestamp`](#timestamp) | Required |
| `transaction` | [`Transaction`](#transaction) | Required |
| `cause` | [`Cause`](#cause) | Optional |
| `causedBy` | [`Cause`](#cause) | Optional |
| `callId` | [`CallId`](#callid) | Optional |
| `calledBy` | [`CallId`](#callid) | Optional |

### ResourceChange

A resource event identifies the affected resource and can include its type and authority.

```lumen
type ResourceChange is ChangeEnvelope {
  subject:           ResourceId,
  subjectType?:      PathString,
  subjectAuthority?: Authority
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `subject` | [`ResourceId`](model.package.md#resourceid) | Required |
| `subjectType` | [`PathString`](model.package.md#pathstring) | Optional |
| `subjectAuthority` | [`Authority`](model.package.md#authority) | Optional |

### Created

Creation records the initial representation.

```lumen
type Created is ResourceChange {
  representation: Resource
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `representation` | [`Resource`](#resource) | Required |

### Updated

An update records the changed state as a representation or a patch.

```lumen
type Updated is ResourceChange {
  content: ChangeContent
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `content` | [`ChangeContent`](#changecontent) | Required |

### Deleted

Deletion records the provenance of the retirement.

```lumen
type Deleted is ResourceChange {
  provenance: Provenance
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `provenance` | [`Provenance`](#provenance) | Required |

### ChangeContent

A full change carries a representation. A delta carries a JSON Patch and provenance.

```lumen
type ChangeContent is union {
  full  { representation: Resource }
  patch { patch: JsonPatch, provenance: Provenance }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `full` | `{ representation: Resource }` ([Resource](#resource)) |
| `patch` | `{ patch: JsonPatch, provenance: Provenance }` ([JsonPatch](#jsonpatch), [Provenance](#provenance)) |

### JsonPatchOp

One patch step identifies its operation, destination and any required source or value.

```lumen
type JsonPatchOp {
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  path:   string,
  value?: any,
  from?:  string
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `op` | `"add" \| "remove" \| "replace" \| "move" \| "copy" \| "test"` | Required |
| `path` | `string` | Required |
| `value` | `any` | Optional |
| `from` | `string` | Optional |

### JsonPatch

A JSON Patch applies its steps in array order.

```lumen
type JsonPatch is [ JsonPatchOp ]
```

## Arguments and request context

### Request

A Call request separates named operation arguments from caller context and retry information.

```lumen
type Request {
  arguments:      { ...: any },
  causedBy?:      Cause,
  calledBy?:      CallId,
  provenance?:    CallerProvenance,
  idempotencyKey?: IdempotencyKey,
  metadata?:      Metadata
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `arguments` | `{ ...: any }` | Required |
| `causedBy` | [`Cause`](#cause) | Optional |
| `calledBy` | [`CallId`](#callid) | Optional |
| `provenance` | [`CallerProvenance`](#callerprovenance) | Optional |
| `idempotencyKey` | [`IdempotencyKey`](#idempotencykey) | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |

#### Requirements

##### [wire-arguments] Use named arguments

Bind arguments by name as defined in [Protocol §5.3](protocol.lumen.md#s5-3).

### CallerProvenance

A caller can supply attribution, a message and metadata with an invocation.

```lumen
type CallerProvenance {
  principals?: [ CallerPrincipal ],
  message?:    string,
  metadata?:   Metadata
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `principals` | `[CallerPrincipal]` ([CallerPrincipal](#callerprincipal)) | Optional |
| `message` | `string` | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |

### CallerPrincipal

This is the caller’s account of a participant in the operation.

```lumen
type CallerPrincipal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ]
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `id` | [`AbsoluteUri`](model.package.md#absoluteuri) | Required |
| `displayName` | `string` | Optional |
| `roles` | `[string]` | Optional |

## Results, outcomes and replies

### Result

An operation can return a success value or a declared domain failure.

```lumen
type Result<T, E> is union {
  success { value: T }
  failure { error: E }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `success` | `{ value: T }` |
| `failure` | `{ error: E }` |

### Outcome

The final outcome includes domain results, protocol faults and cancellation.

```lumen
---jsonschema: { open: true }
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

**Alternatives**

| Value |
| --- |
| `Result<T, E>` ([Result](#result)) |
| `{ kind: "fault", problem: Problem }` ([Problem](#problem)) |
| `{ kind: "canceled", reason?: string }` |

### Reply

A reply identifies the invocation and its cause alongside the final outcome.

```lumen
type Reply {
  outcome:      Outcome<any, any>,
  cause:        Cause,
  callId:       CallId,
  transaction?: Transaction,
  metadata?:    Metadata
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `outcome` | `Outcome<any, any>` ([Outcome](#outcome)) | Required |
| `cause` | [`Cause`](#cause) | Required |
| `callId` | [`CallId`](#callid) | Required |
| `transaction` | [`Transaction`](#transaction) | Optional |
| `metadata` | [`Metadata`](model.package.md#metadata) | Optional |

#### Requirements

##### [wire-outcome] Report a final outcome

Apply the [result and streaming rules](protocol.lumen.md#s5-4) when reporting the final outcome.

## Correlation and causality

### Cause

A cause identifies the work that initiated a chain of operations.

```lumen
type Cause       is string
```

### CallId

A call ID correlates a single invocation with its reply and events.

```lumen
type CallId      is string
```

### Transaction

A transaction token groups effects that committed together.

```lumen
type Transaction is string
```

## Idempotency and retries

### IdempotencyKey

A caller uses the same opaque key when retrying one logical invocation.

```lumen
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,256}$" }
type IdempotencyKey is string
```

#### Requirements

##### [wire-key] Protect accepted keys

Apply the [retry requirements](protocol.lumen.md#s5-8) to every accepted key.

## Invocation and the change log

### CallEnter

The opening event identifies the operation that began execution.

```lumen
type CallEnter is ChangeEnvelope {
  operation: ref<Operation>
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `operation` | `ref<Operation>` ([ref](#ref), [Operation](model.package.md#operation)) | Required |

### CallLeave

The closing event records the outcome when execution settles.

```lumen
type CallLeave is ChangeEnvelope {
  outcome: Outcome<any, any>
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `outcome` | `Outcome<any, any>` ([Outcome](#outcome)) | Required |

## The backup format

### ExportBegin

The first record identifies the source scope and snapshot position.

```lumen
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  changeOrdinal?: Ordinal
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `kind` | `"export-begin"` | Required |
| `scope` | [`AbsoluteHttpUrl`](#absolutehttpurl) | Required |
| `cursor` | [`Cursor`](#cursor) | Required |
| `changeOrdinal` | [`Ordinal`](#ordinal) | Optional |

### ExportRecord

A backup contains a beginning record, resource records and an end record.

```lumen
type ExportRecord is ExportBegin | Resource | ExportEnd
```

**Alternatives**

| Value |
| --- |
| [`ExportBegin`](#exportbegin) |
| [`Resource`](#resource) |
| [`ExportEnd`](#exportend) |

### ExportEnd

The final record reports the number of resource records in the backup.

```lumen
type ExportEnd {
  kind:  "export-end",
  count: integer
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `kind` | `"export-end"` | Required |
| `count` | [`integer`](model.package.md#integer) | Required |

## Import · `POST /-/import`

### ImportPolicy

The policy selects how import handles a conflict.

```lumen
type ImportPolicy is "fail" | "skip" | "replace"
```

**Alternatives**

| Value |
| --- |
| `"fail"` |
| `"skip"` |
| `"replace"` |

### ImportConflict

A conflict identifies the input record and explains why it could not be applied.

```lumen
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `ordinal` | [`Ordinal`](#ordinal) | Required |
| `id` | `ref<any>` ([ref](#ref)) | Optional |
| `revision` | [`Rev`](model.package.md#rev) | Optional |
| `reason` | `string` | Required |

### ImportReport

The report summarizes imported and skipped records and describes conflicts.

```lumen
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ]
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `imported` | [`integer`](model.package.md#integer) | Required |
| `skipped` | [`integer`](model.package.md#integer) | Required |
| `conflicts` | `[ImportConflict]` ([ImportConflict](#importconflict)) | Required |

## Service capabilities

### Capabilities

The capabilities resource combines scope properties with the supported Protocol intrinsics.

```lumen
type Capabilities is Bead {
  scope: ScopeCapabilities,
  basis: BasisCapabilities
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `scope` | [`ScopeCapabilities`](#scopecapabilities) | Required |
| `basis` | [`BasisCapabilities`](#basiscapabilities) | Required |

#### Requirements

##### [wire-capabilities] Report the offered intrinsics

Apply the [capabilities requirements](protocol.lumen.md#s7-1) to the live capabilities resource.

## Scope capabilities

### ScopeCapabilities

Scope properties describe storage, revision and identity behavior and optional alias support.

```lumen
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  aliases?:       AliasCaps
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `storageClasses` | `[StorageClass]` ([StorageClass](#storageclass)) | Required |
| `revisionModel` | [`RevisionModel`](#revisionmodel) | Required |
| `idModel` | [`IdModel`](#idmodel) | Required |
| `aliases` | [`AliasCaps`](#aliascaps) | Optional |

## Intrinsic capabilities

### ReadLimits

An advertised limit bounds a read window.

```lumen
type ReadLimits { maxLimit?: integer }
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `maxLimit` | [`integer`](model.package.md#integer) | Optional |

### BasisCapabilities

Each entry describes an intrinsic offered by this service.

```lumen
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

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `show` | `{}` | Required |
| `list` | [`ReadLimits`](#readlimits) | Required |
| `revisions` | [`ReadLimits`](#readlimits) | Optional |
| `changes` | `{ sse: bool }` | Optional |
| `types` | `{}` | Optional |
| `operations` | `{}` | Optional |
| `export` | `{ history: bool }` | Optional |
| `import` | `{ history: bool }` | Optional |
| `call` | `{}` | Optional |
