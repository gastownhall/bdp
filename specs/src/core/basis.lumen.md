# BDP Basis

A scope exposes resources at HTTP addresses. Start at its base URL,
list the current resources, and follow an ID to read one. These three
reads are the minimum implementation. Every other intrinsic is optional.

**Draft specification** · [Contents](#contents) · [Types](#sd) · [Requirements](#se)

Paths are relative to the scope base. The first format is the default.

| Method and path | Selection | Success value | Format |
|---|---|---|---|
| [`GET /`](#s4-1) | — | ServiceDescriptor | JSON |
| [`GET /{id}`](#s4-2) | `revision` | rep&lt;T&gt; | JSON |
| [`GET /-/list`](#s4-3) | `after`, `limit` | Array of current representations | JSON, JSONL |
| [`GET /{id}/-/revisions`](#s4-4) | `after`, `limit` | Array of retained representations | JSON, JSONL |
| [`GET /-/changes`](#s4-5) | `after`, `limit` | ChangeEvent records | JSONL, optional SSE |
| [`GET /-/types`](#s4-6) | — | Array of installed type representations | JSON, JSONL |
| [`GET /-/operations`](#s4-7) | — | Array of installed operation representations | JSON, JSONL |
| [`GET /-/export`](#s6-2) | `history` | Backup file | JSONL |
| [`POST /{opPath}/-/call`](#s5-2) | JSON Request | Reply, possibly preceded by items | Operation's ordered `produces` list |
| [`POST /-/import`](#s6-3) (provisional) | JSONL backup, `dryRun`, `conflict` | ImportReport | JSON |

An intrinsic is a protocol entry point with a fixed HTTP binding.
An operation is a resource with a signature, invoked through `call`.
A package can introduce operations without changing HTTP routing.

**How to read this specification.** Declarations in marked Lumen blocks
define the wire types and intrinsic signatures. A control in the URL
appears as a parameter. The HTTP contract determines its encoding.
A question mark means optional. Requirements have stable identifiers.
Examples illustrate the requirements. Blocks marked **Open** describe
unsettled choices and create no conformance obligations.

<a id="contents"></a>

## Contents

**[1  The resource model](#s1)**

- [1.1 Scopes and identifiers](#s1-1)
- [1.2 References and representations](#s1-2)
- [1.3 State and revisions](#s1-3)
- [1.4 Pinned and unpinned references](#s1-4)
- [1.5 Storage classes and resource lifetime](#s1-5)
- [1.6 Metadata and provenance](#s1-6)
- [1.7 Relationships](#s1-7)
- [1.8 Aliases](#s1-8)
- [1.9 Computed properties](#s1-9)

**[2  The type model](#s2)**

- [2.1 Types, names and authorities](#s2-1)
- [2.2 Beads and content](#s2-2)
- [2.3 Type declarations](#s2-3)
- [2.4 Relationship declarations](#s2-4)
- [2.5 Value schemas](#s2-5)
- [2.6 Packages and package members](#s2-6)
- [2.7 Operations and signatures](#s2-7)

**[3  The HTTP binding](#s3)**

- [3.1 URL space and the action fence](#s3-1)
- [3.2 Media types and content negotiation](#s3-2)
- [3.3 JSON and JSON Lines](#s3-3)
- [3.4 Server-sent events](#s3-4)
- [3.5 Request and response headers](#s3-5)
- [3.6 Status codes and problems](#s3-6)
- [3.7 Validators and caching](#s3-7)
- [3.8 Authentication and authorization](#s3-8)
- [3.9 Cross-origin access](#s3-9)

**[4  Read intrinsics](#s4)**

- [4.1 Discovery · `GET /`](#s4-1)
- [4.2 Show · `GET /{id}`](#s4-2)
- [4.3 List · `GET /-/list`](#s4-3)
- [4.4 Revision history · `GET /{id}/-/revisions`](#s4-4)
- [4.5 Changes · `GET /-/changes`](#s4-5)
- [4.6 Installed types · `GET /-/types`](#s4-6)
- [4.7 Installed operations · `GET /-/operations`](#s4-7)

**[5  Invocation](#s5)**

- [5.1 The invocation model](#s5-1)
- [5.2 Call · `POST /{opPath}/-/call`](#s5-2)
- [5.3 Arguments and request context](#s5-3)
- [5.4 Results, outcomes and replies](#s5-4)
- [5.5 Streaming results](#s5-5)
- [5.6 Correlation and causality](#s5-6)
- [5.7 Transactions and effects](#s5-7)
- [5.8 Idempotency and retries](#s5-8)
- [5.9 Invocation and the change log](#s5-9)

**[6  Backup and restore](#s6)**

- [6.1 The backup format](#s6-1)
- [6.2 Export · `GET /-/export`](#s6-2)
- [6.3 Import · `POST /-/import`](#s6-3)
- [6.4 Snapshot consistency and change replay](#s6-4)

**[7  Capabilities and conformance](#s7)**

- [7.1 Mandatory behavior](#s7-1)
- [7.2 Scope capabilities](#s7-2)
- [7.3 Intrinsic capabilities](#s7-3)
- [7.4 Package capabilities](#s7-4)
- [7.5 Conformance obligations](#s7-5)

**[A  Worked examples](#sa)**

**[B  Lumen attribute vocabulary](#sb)**

**[C  JSON Schema and OpenAPI lowering](#sc)**

**[D  Alphabetical type index](#sd)**

**[E  Requirement index](#se)**

## 1  The resource model <a id="s1"></a>

### 1.1  Scopes and identifiers <a id="s1-1"></a>

An absent or null scope means the current store. A BDP scope URL
qualifies a remote ID. With scope `"uri"` the ID is itself an absolute
URI. A reference is data. Reading a representation does not instruct
the service or the client to dereference its contents.

An ID can span segments. The existence of `projects/acme/issues/42`
implies neither a stored `projects/acme` nor an ownership relationship.
An identifier is unique within its scope. Use the pair of scope and ID when comparing identities across stores.

<a id="type-absoluteuri"></a>

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteUri is string
```

<a id="type-absolutehttpurl"></a>

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteHttpUrl is string
```

<a id="type-bdpscope"></a>

```lumen!
type BdpScope is AbsoluteUri
```

<a id="type-scope"></a>

```lumen!
---
about: The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.
---
type Scope is
    null
  | BdpScope
  | "uri"
```

<a id="type-resourceid"></a>

```lumen!
type ResourceId {
  scope?: Scope
  id:     string
  rev?:   Rev
}
```

##### Requirements

###### [scope-three-forms] Resolve an ID in its stated scope

A reader MUST interpret absent or null scope locally, a BDP URL relative to that store, and `"uri"` as an absolute URI in the ID. Never silently substitute the local store for another scope.

### 1.2  References and representations <a id="s1-2"></a>

A `ref<T>` carries a ResourceId. T constrains the body of the referenced
resource and adds no wire field. A `rep<T>` carries the resolved identity,
typed body and any supplied sidecars. For example, the reference
`{"id":"issues/42"}` and the representation below name the same resource.

```json
{
  "id": { "id": "issues/42", "rev": "r7" },
  "type": "issue/task",
  "body": { "title": "Check the export", "priority": 2 }
}
```

<a id="type-resourceref"></a>

```lumen!
type ResourceRef is ResourceId
```

<a id="type-ref"></a>

```lumen!
type ref<T> is ResourceRef
```

<a id="type-rep"></a>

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

<a id="type-resource"></a>

```lumen!
type Resource is rep<any>
```

##### Requirements

###### [rep-round-trip-fidelity] Preserve stored values

A service MUST preserve stored body and metadata values exactly, including integer magnitude. Refuse a value that cannot be preserved. A live representation has a non-null body.

### 1.3  State and revisions <a id="s1-3"></a>

On a versioned scope each committed state change creates a new revision
of that ID. A no-op leaves the revision unchanged. Compare revision
tokens for equality only. A revision identifies immutable stored state.
Computed values can vary independently and do not themselves mint
revisions. A response validator covers the actual selected representation.

<a id="type-rev"></a>

```lumen!
type Rev is string
```

<a id="type-revisionmodel"></a>

```lumen!
type RevisionModel is "versioned" | "unversioned"
```

<a id="type-idmodel"></a>

```lumen!
type IdModel is "permanent" | "reusable"
```

##### Requirements

###### [rev-opaque] Compare revisions for equality

A client MUST treat a revision as an opaque token scoped to its resource. Numeric order, lexical order and log position convey no revision ordering.

###### [rev-changes-with-state] Keep each stored revision immutable

Every committed change to stored state in a versioned scope MUST mint a new revision. A no-op preserves the existing token. A service MUST NOT assign different stored state to a previously issued pin.

### 1.4  Pinned and unpinned references <a id="s1-4"></a>

A pin contains a non-null `rev`. An unpinned reference resolves current
state at the time of the read. An unpinned reference and an expected
revision can be separate arguments to a write operation.

| Read | Result |
|---|---|
| `GET /issues/42` | Current live representation |
| `GET /issues/42?revision=r7` | The retained revision for this ID, even after a later update |
| `GET /issues/42/-/revisions` | The retained history if advertised |

<a id="type-pinned"></a>

```lumen!
type pinned<T>   is ref<T> { rev: Rev }
```

<a id="type-unpinned"></a>

```lumen!
type unpinned<T> is ref<T> { rev?: null }
```

##### Requirements

###### [pin-resolution] Honor a pin

A service MUST resolve a pin to the exact retained revision of the named ID or fail. It MUST NOT fall back to the current head. A versioned scope supports pinned reads independently of history enumeration.

### 1.5  Storage classes and resource lifetime <a id="s1-5"></a>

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

<a id="type-storageclass"></a>

```lumen!
type StorageClass is union {
  "durable"
  "ephemeral"
  "intrinsic"
}
```

##### Requirements

###### [rep-tombstone-untyped] Keep retirement addressable

Retiring a versioned resource MUST produce a pinnable tombstone with `retired: true` and a null body. Return it as an untyped Resource. A current read of a retired permanent ID fails with 410.

###### [storage-persistence] Separate persistence from versioning

A service MUST include durable state in a complete backup and exclude ephemeral and intrinsic state. An absent storage class on stored state means durable. Service-computed validators do not confer revision history.

### 1.6  Metadata and provenance <a id="s1-6"></a>

Revision provenance records principals, inception, commit time and,
when available, the previous revision, message and metadata. Inception
describes the start of the current period of existence. An ordinary
update preserves it. A caller can supply attestations, a message and
metadata in the request body. Only the service records authenticated
identity and commit facts.

Metadata is an open object. A principal’s roles describe participation in a change and confer no permission.

<a id="type-metadata"></a>

```lumen!
type Metadata { ...: any }
```

<a id="type-timestamp"></a>

```lumen!
---jsonschema: { format: "date-time" }
type Timestamp is string
```

<a id="type-provenance"></a>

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

<a id="type-principal"></a>

```lumen!
type Principal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ],
  basis:        IdentityBasis,
  authority?:   AbsoluteUri
}
```

<a id="type-identitybasis"></a>

```lumen!
---jsonschema: { open: true }
type IdentityBasis is union {
  "writer-supplied"
  "channel-authenticated"
  "unknown"
}
```

##### Requirements

###### [provenance-authority] Separate assertions from authenticated facts

Only the service may assign `committedAt`, `previousRevision` and authenticated principal evidence. A service MUST distinguish caller-supplied identity from authenticated identity. Preserve inception across ordinary updates.

### 1.7  Relationships <a id="s1-7"></a>

A relationship is a resource with its own ID, revision and typed
`source` and `target` references. Its type declares endpoint constraints
and any uniqueness or graph rules. Creating or deleting an edge does
not by itself revise either endpoint. The relationship type that declares
`unique` determines which refinements share the endpoint key.

Deletion policy follows structural edges. A declared cascade can remove
the dependent relationship. A dangling relationship can retain a
reference to a retired endpoint. An ordinary reference in a body or in
metadata creates no cascade. Sharing an ID prefix has no deletion effect.

<a id="type-rel"></a>

```lumen!
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

##### Requirements

###### [relationship-identity] Use structural endpoints

The service MUST enforce endpoint types and relationship constraints on every write path. A unique edge is keyed by the declaring type, source and target. A subtype inheriting that declaration shares its key. Without uniqueness, distinct edges can have the same endpoints.

###### [relationship-lifetime] Apply deletion policy to edges

Deleting an endpoint MUST apply the relationship type’s cascade or dangle policy to incident edges. Neither arbitrary references nor the spelling of an ID create a cascade.

### 1.8  Aliases <a id="s1-8"></a>

Where supported, an alias is a stored bead at `sys/aliases/{name}`
with one local target. It has its own history. Alias resolution is a
single hop. Listing returns the alias bead under its own ID and does
not synthesize another copy of its target.

<a id="type-alias"></a>

```lumen!
type Alias is Bead {
  target: ref<any>
}
```

##### Requirements

###### [alias-single-hop] Resolve an alias once

An alias MUST identify a non-alias target in the same scope. Read the stored alias at its own ID. An overlay lookup returns the target’s identity and respects any pin. A dangling alias does not create its target.

### 1.9  Computed properties <a id="s1-9"></a>

A read-only property can be stored. A computed property derives its
value at read time. Both appear in a representation and are identified
in the property schema in [§2.5](#s2-5).

A service MUST exclude computed values from stored revision identity.
Changing a computed value alone creates no history entry or change
event. Its response validator still accounts for the value returned.

## 2  The type model <a id="s2"></a>

### 2.1  Types, names and authorities <a id="s2-1"></a>

The pair of defining authority and type path identifies a type.
A path names a declaration within that authority. Resolve a relative
authority in the declaring context. An authority can itself be pinned.
A type path and a resource ID have different roles even when spelled alike.

<a id="type-localname"></a>

```lumen!
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

<a id="type-authority"></a>

```lumen!
type Authority is ResourceRef
```

<a id="type-typeref"></a>

```lumen!
type TypeRef {
  authority?: Authority
  type:       PathString
}
```

<a id="type-markdown"></a>

```lumen!
type Markdown is string
```

<a id="type-integer"></a>

```lumen!
---jsonschema: { type: "integer" }
type integer is number
```

##### Requirements

###### [type-identity] Use the authority and path together

A reader MUST NOT infer type equality from matching unqualified names in different authorities. A reference to a type retains its authority when the enclosing declaration moves.

### 2.2  Beads and content <a id="s2-2"></a>

A bead has a structured body governed by a declaration. Content uses a media type such as `text/plain` to describe its opaque body. The markers add no fields to the body.

<a id="type-bead"></a>

```lumen!
type Bead {}
```

<a id="type-content"></a>

```lumen!
type Content {}
```

### 2.3  Type declarations <a id="s2-3"></a>

A type declaration is itself a bead. The descriptor records its
immediate parent and exposes the transitive ancestry used for membership.
An abstract declaration can be refined but cannot be instantiated.

<a id="type-beadtype"></a>

```lumen!
type BeadType is PackageMember {
  refines?:    TypeRef
  abstract?:   bool
  bodySchema:  BeadSchema
  computed supertypes: [ TypeRef ]
}
```

##### Requirements

###### [type-ancestry] Report the declared ancestry

A service MUST resolve the parent at definition time, reject cycles and report the ancestor chain in `supertypes`. Membership follows these references, never a path-prefix test.

### 2.4  Relationship declarations <a id="s2-4"></a>

Source and target name the endpoint body types. An omitted constraint is inherited. Referential integrity defaults to `dangle` at the root.

<a id="type-relationshiptype"></a>

```lumen!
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

##### Requirements

###### [relationship-constraints] Enforce graph constraints

An acyclic type MUST reject cycles, including self-edges. A symmetric type relates both directions. Enforce uniqueness at the declaring type as specified in [§1.7](#s1-7). Graph validation and the mutation must agree at commit.

### 2.5  Value schemas <a id="s2-5"></a>

A schema is a value. A record describes named properties and whether
additional keys are permitted. An array preserves element order. A set
adds uniqueness, optionally by the named fields. A reference describes
a target type without embedding it. A union can be structural or tagged.
A JSON Schema source supplies inline text or an external document.
An optional fragment ID selects a JSON Pointer within that document.

<a id="type-beadschema"></a>

```lumen!
type BeadSchema is
    Scalar  { of: "string" | "number" | "integer" | "bool" | "bytes",
              constraints?: { minimum?: number, maximum?: number,
                              exclusiveMinimum?: number, exclusiveMaximum?: number,
                              multipleOf?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
  | Literal { value: any }
  | Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly",
                              about?: Markdown, metadata?: Metadata } ], open: bool }
  | DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
  | Union   { options: [ BeadSchema ] }
  | Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
  | Set     { element: BeadSchema, on?: [ LocalName ] }
  | Ref     { to?: TypeRef }
  | JsonType { jsonSchema: JsonSchemaSource, id?: string }
```

<a id="type-jsonschemasource"></a>

```lumen!
type JsonSchemaSource is
    Inline { text: string }
  | Url    { url: string }
```

##### Requirements

###### [bead-schema-wire-form] Preserve schema structure

A descriptor MUST carry the declared BeadSchema arm, including constraints, element schemas, property access and requiredness. A `Ref` with no target denotes `ref<any>`. The JSON Schema projection is a separate artifact.

### 2.6  Packages and package members <a id="s2-6"></a>

Installed members live at `sys/packages/{binding}/{memberName}`.
The service resolves the member's `packageAuthority` and `memberName`.
Together they give portable identity. The local binding supplies the
address. The descriptor envelope's authority identifies the type of
the descriptor itself. Multiple local bindings can expose the same
member at different addresses.

<a id="type-packagemember"></a>

```lumen!
type PackageMember is Bead {
  packageAuthority?: Authority
  memberName:        PathString
  about?:            Markdown
}
```

##### Requirements

###### [member-address] Preserve installed identity

An installed member MUST expose its effective package authority and member name. The binding is local to the installation. Changing it changes the address without renaming the member.

### 2.7  Operations and signatures <a id="s2-7"></a>

A signature describes named parameters, their schemas and requiredness,
the success schema, and any declared failure schema. Tool metadata stays
with the declaration it describes. Omitted effect markers mean unknown.
A pure operation is safe. A safe operation commits no writes.

For example, a client can inspect `GET /sys/packages/stdlib/query` and
call `POST /sys/packages/stdlib/query/-/call` under the default binding.
The descriptor's returned ID determines the actual path. A transient
operation also exposes its signature at its own ID while callable. It
does not appear in the installed collection. Reading a descriptor
grants no execution rights.

<a id="type-operation"></a>

```lumen!
type Operation is PackageMember {
  signature:       Signature
  ---jsonschema: { minItems: 1, uniqueItems: true }
  ---: Success encodings in preference order. Defaults to JSON.
  produces?:       [OutputFormat]
  pure?:           bool
  safe?:           bool
  idempotent?:     bool
  atomic?:         bool
}
```

<a id="type-signature"></a>

```lumen!
type Signature {
  parameters?: [ ParameterDeclaration ]
  success?:    BeadSchema
  failure?:    BeadSchema
  returns?:    { about?: Markdown, metadata?: Metadata }
  creates?:    bool
}
```

<a id="type-parameterdeclaration"></a>

```lumen!
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  required?: bool,
  about?:    Markdown,
  metadata?: Metadata
}
```

##### Requirements

###### [operation-is-resource] Expose each callable signature

Every callable, including a transient operation, MUST have a readable `rep<Operation>` at its own ID while callable. A client may invoke a known address directly.

###### [operation-effect-markers] Declare guarantees explicitly

An absent effect marker means unknown. Pure implies safe. Reject contradictory declarations. Parameter names MUST be distinct. An operation with a declared domain error reports it separately from its success schema.

## 3  The HTTP binding <a id="s3"></a>

The rules in this chapter apply to every intrinsic. A successful GET
returns 200 with the selected representation unless a conditional read
returns 304. Each route below adds its own parameters and failure cases.

### 3.1  URL space and the action fence <a id="s3-1"></a>

A bare `-` segment on the raw path separates a target from an intrinsic.
An empty left side addresses the scope. Match the fence before decoding
segments. Encode a literal hyphen-only ID segment as `%2D`. Preserve the
scope's path prefix when constructing a URL. A scope hosted at
`https://example.org/stores/a/` lists at `https://example.org/stores/a/-/list`.

The reserved `sys/` prefix holds system beads, including installed
descriptors. The `bdp/` prefix is reserved for protocol artifacts.
An intrinsic has no bead ID, writable body or independent revision history.

Reject unknown actions with 404. An unsupported method on a known target returns 405 with `Allow`. Decode a query parameter exactly once. Reject malformed or repeated scalar controls with 400.

<a id="type-pathstring"></a>

```lumen!
type PathString is string
```

##### Requirements

###### [url-action-fence] Distinguish IDs from actions

Match a raw hyphen segment before decoding. A percent-encoded hyphen MUST remain part of the target ID. Preserve the scope prefix.

### 3.2  Media types and content negotiation <a id="s3-2"></a>

| Format | Media type | Use |
|---|---|---|
| `json` | `application/json` | A single document |
| `jsonl` | `application/jsonl` | One JSON value per line |
| `sse` | `text/event-stream` | One JSON value in each dispatched event |
| Problem | `application/problem+json` | A refusal outside an invocation |

Use the most specific matching media range to determine each offer’s
quality. Exclude zero-quality offers. Choose the highest remaining
quality, breaking ties in offered order. Missing `Accept` admits every
offer. If none is acceptable return 406. A POST with missing or
unsupported request media fails with 415. Negotiate before dispatch.

### 3.3  JSON and JSON Lines <a id="s3-3"></a>

Encode JSON in UTF-8. Preserve exact scalar values. Use an object’s
`kind` member for a tagged union. Distinguish an omitted property from
an explicit null. A JSON collection is an array, empty as `[]`.

Each JSONL item occupies a single line and ends in LF. A reader can
deliver an item as soon as the LF arrives. A blank line is invalid.
An empty collection has zero lines. The only unterminated record is
the terminal invocation Reply in [§5.5](#s5-5). Use explicit HTTP
completion framing such as a content length, complete chunked transfer
or an end-of-stream signal. A connection close alone cannot establish
successful completion.

### 3.4  Server-sent events <a id="s3-4"></a>

Send UTF-8 event fields, ending each event with a blank line. Parse the
combined data fields of one event as one JSON value. Comment lines can
keep a connection alive without contributing a value. An incomplete
event is never an item. Change events have resumable IDs. Invocation
events use the terminal event name `reply` and have no implicit reconnect.

### 3.5  Request and response headers <a id="s3-5"></a>

| Header | Direction | Meaning |
|---|---|---|
| `Accept` | Request | Preferences for successful responses |
| `Content-Type` | Both | Actual body encoding |
| `Authorization` | Request | Credentials for this service |
| `If-None-Match`, `ETag` | Request, response | Conditional read and validator |
| `Last-Event-ID` | Request | Resume a change subscription |
| `Link` | Response | Next history window (`rel="next"`) |
| `Vary` | Response | Request headers affecting the representation |
| `Cache-Control` | Response | Reuse policy |
| `Retry-After` | Response | Suggested delay where retry is permitted |

Send `Vary: Accept` on negotiated responses. Include all other
representation-selecting request headers in `Vary`. Application metadata
and provenance belong in documents, with no application-specific size
limit imposed by the HTTP header section.

### 3.6  Status codes and problems <a id="s3-6"></a>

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

A dispatched domain failure uses 409 with a Reply as defined in [§5.4](#s5-4). An unavailable service can return 503. A status alone cannot establish whether invocation occurred.

<a id="type-problem"></a>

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

<a id="type-problemcode"></a>

```lumen!
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable" | "not-acceptable"
```

##### Requirements

###### [problem-response] Identify a refusal

A service MUST return a Problem for a failed intrinsic before dispatch. Its status MUST equal the HTTP status. Use the stable URI `tag:bdp.dev,2026:problem/<code>` for each Basis code. An intermediary error or invalid response cannot stand in for a Reply.

### 3.7  Validators and caching <a id="s3-7"></a>

Discovery, point reads and finite collections can use validators.
A current-state validator must change when the selected representation
changes. A pin fixes stored state, but caller visibility, computed
properties and representation format can still affect the response.
Do not serve one caller's private result to another. A client that
needs current state after a write revalidates the unpinned read. An
operation POST does not invalidate unrelated cached URLs automatically.
Use `no-store` for history pages with expiring cursors, changes and calls.

An ETag validates the selected response bytes or their semantic equivalent under HTTP validator rules. When the validator matches `If-None-Match` on an authorized GET, return 304 without a body. Evaluate access before exposing a validator.

### 3.8  Authentication and authorization <a id="s3-8"></a>

Authenticate the caller at the scope boundary. A request without
required credentials receives 401 and a challenge. Refuse unauthorized
access with 403 or conceal an inaccessible resource with 404. Check
permission again on each continuation. Do not disclose hidden resources
through counts, descriptors or event payloads. A scope cannot claim a
complete backup when it silently omits inaccessible durable resources.
A service invoking another service must use its own credentials.

### 3.9  Cross-origin access <a id="s3-9"></a>

For cross-origin clients, explicitly allow the request headers a supported
read needs and expose response headers a reader needs for continuation.
An origin policy cannot confer permission to read or invoke a resource.

For allowed browser origins, answer preflight for the supported methods and necessary headers. Expose `Link` and `ETag` when used. Include `Origin` in `Vary` when the allowed origin varies. Never pair credentialed access with a wildcard origin.

## 4  Read intrinsics <a id="s4"></a>

The three meanings of `after` are deliberately distinct. Each excludes
the supplied position. A supplied `limit` is a positive integer. For
list and history a service may clamp it to the advertised maximum.
Reject malformed controls with 400. Never silently restart a traversal.

| Read | Value of `after` | What stays fixed |
|---|---|---|
| List | Full local ID | ID ordering only |
| Revisions | Opaque cursor from the next link | History of one ID at the opening read |
| Changes | Decimal ordinal | Position in the scope log |

All reads use the shared [HTTP rules](#s3). The signature identifies the logical result. An array on a streaming route describes item order and type without requiring the service to buffer the body.

### 4.1  Discovery · `GET /` <a id="s4-1"></a>

`GET /` returns a small JSON document. A browser can follow
`links.serviceMeta` to the capabilities bead using ordinary `show`.
Both discovery reads are available anonymously. Authorization still
applies to resources, reflected declarations, change records and calls.

The descriptor’s `base` identifies the scope root. Its `about` field tells
callers what the scope is for. No query parameters are defined.

```lumen!
---
about: Discover a scope and its capabilities link.
bdp:
  kind: primitive
  primitive: discover
openapi:
  operationId: discover
  method: GET
  path: "/"
---
fn discover(scope: Scope) -> ServiceDescriptor
```

<a id="type-semver"></a>

```lumen!
type SemVer is string
```

<a id="type-servicedescriptor"></a>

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

<a id="type-supportedversion"></a>

```lumen!
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
}
```

<a id="type-servicelinks"></a>

```lumen!
type ServiceLinks {
  serviceMeta: AbsoluteHttpUrl,
  serviceDoc?:  AbsoluteHttpUrl,
  changes?:     AbsoluteHttpUrl
}
```

##### Requirements

###### [service-descriptor-root] Start from the scope URL

Every scope MUST serve the descriptor and the `links.serviceMeta` target
anonymously. The target MUST be the capabilities bead in that scope.
Where changes are offered, `links.changes` identifies the scope log.

A service SHOULD include `about`, a brief Markdown description of this
scope’s purpose. Clients MAY follow `links.serviceDoc` for more detail.

A service MAY advertise an OpenAPI description on `GET /` using an HTTP
`Link` header (RFC 8288) with the RFC 8631 `service-desc` relation, for
example `Link: <api.json>; rel="service-desc"; type="application/openapi+json"`.
The service chooses the URL. When offered, the description MUST agree
with the scope’s reflected declarations and their HTTP bindings.

#### Example

```json
{
  "version": "1.0.0-example",
  "about": "Issue tracking and project coordination for the Gas Town repository.",
  "base": "https://example.org/stores/a/",
  "links": {
    "serviceMeta": "https://example.org/stores/a/sys/capabilities",
    "changes": "https://example.org/stores/a/-/changes"
  }
}
```

### 4.2  Show · `GET /{id}` <a id="s4-2"></a>

Read one whole representation. An optional `revision` query parameter specifies an exact revision. A client can use the result’s `id` as a reference.

```lumen!
---
about: Read the current or pinned representation.
bdp:
  kind: primitive
  primitive: show
openapi:
  operationId: show
  method: GET
  path: "/{id}"
---
fn show(resource: ref<any>) -> Resource
```

##### Requirements

###### [show-resolution] Resolve the requested state

Use the path as the ID and `revision` as the optional pin. A versioned live resource MUST return its resolved revision. Return 404 for an unknown ID or unavailable revision, 410 for an unpinned retired permanent ID, and 400 for a revision request on an unversioned store.

#### Example

The representation in [§1.2](#s1-2) can be retrieved again with `GET /issues/42?revision=r7` while retained.

### 4.3  List · `GET /-/list` <a id="s4-3"></a>

Return whole current representations of visible resources in ascending
order of full ID, once per ID. Include system beads. Omit retired IDs.
There is one flat list. Filtering, projection, alternate sort orders and
graph navigation belong to package operations.

Compare the UTF-8 bytes of the stored ID in unsigned lexicographic order.
Use the same comparison for ordering and for the exclusive lower bound.
Decode the query value once. Do not compare percent-encoded spellings,
fold case, or order path segments separately. The bound need not exist.

```lumen!
---
about: Traverse visible current resources by full ID.
bdp:
  kind: primitive
  primitive: list
openapi:
  operationId: list
  method: GET
  path: "/-/list"
---
fn list(scope: Scope, after?: string, limit?: integer) -> [Resource]
```

##### Requirements

###### [list-live] Advance by full ID

Return only IDs strictly greater than `after`, in ascending unsigned UTF-8 byte order. The bound need not exist. The server MUST return at least one item if any eligible ID remains. Each request sees live state. No cross-request snapshot is promised.

###### [list-window] Bound the window

Return at most the supplied positive limit, clamped to the advertised maximum. If omitted choose a positive window size. Reject invalid limits with 400. Each item MUST be a whole representation.

#### Example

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

The JSON body is the array itself. JSONL sends one complete representation
per LF-terminated line. An empty result is `[]` in JSON and zero bytes in
JSONL. The last ID in the data supplies the next `after` value. Only
[revision history](#s4-4) needs a link to continue a fixed traversal.

### 4.4  Revision history · `GET /{id}/-/revisions` <a id="s4-4"></a>

Return retained resource states for this ID in commit order, oldest
first, including tombstones. A deleted ID still has history. Only
the resource suffix is defined. No global ordering of revisions is
needed for this read.

The response body is an array in JSON or a series of JSONL items. Neither format adds a continuation to the body.

```lumen!
---
about: Read one stable resource history.
bdp:
  kind: primitive
  primitive: revisions
openapi:
  operationId: revisions
  method: GET
  path: "/{id}/-/revisions"
---
fn revisions(resource: unpinned<any>, after?: Cursor, limit?: integer) -> [Resource]
```

<a id="type-cursor"></a>

```lumen!
type Cursor is string
```

##### Requirements

###### [revisions-continuation] Preserve the opening snapshot

Return revisions oldest first. When another window remains, the service
MUST send exactly one link with `rel="next"` in the HTTP `Link` header.
Omit that relation on the final window. The target MUST identify the
same resource’s revisions in the same scope, preserve any requested
`limit` and set `after` to an opaque cursor bound to the caller, scope,
resource and opening snapshot. Later writes MUST NOT change the traversal.

Follow the link to continue. A client MAY change the positive `limit`
without changing the cursor.

###### [revisions-refusal] Fail closed on a lost history position

Return 404 for an unknown resource, 400 for an invalid limit or a malformed or mismatched cursor, and 410 `cursor-expired` for an expired snapshot. A client must discard a failed walk before restarting.

#### Example

For a scope mounted at `/stores/a/`, a response to
`GET /stores/a/issues/42/-/revisions?limit=1` with more history
contains one representation and this header.

```text
Link: </stores/a/issues/42/-/revisions?after=h7&limit=1>; rel="next"
```

Continue with `GET /stores/a/issues/42/-/revisions?after=h7&limit=1`.
A complete response without a next link ends the walk.

### 4.5  Changes · `GET /-/changes` <a id="s4-5"></a>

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

```lumen!
---
about: Catch up or follow the scope change log.
bdp:
  kind: primitive
  primitive: changes
openapi:
  operationId: changes
  method: GET
  path: "/-/changes"
---
fn changes(scope: Scope, after?: Ordinal, limit?: integer) -> [ChangeEvent]
```

<a id="type-ordinal"></a>

```lumen!
type Ordinal is integer
```

<a id="type-changeevent"></a>

```lumen!
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

<a id="type-changeenvelope"></a>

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

<a id="type-resourcechange"></a>

```lumen!
type ResourceChange is ChangeEnvelope {
  subject:           ResourceId,
  subjectType?:      PathString,
  subjectAuthority?: Authority
}
```

<a id="type-created"></a>

```lumen!
type Created is ResourceChange {
  representation: Resource
}
```

<a id="type-updated"></a>

```lumen!
type Updated is ResourceChange {
  content: ChangeContent
}
```

<a id="type-deleted"></a>

```lumen!
type Deleted is ResourceChange {
  provenance: Provenance
}
```

<a id="type-changecontent"></a>

```lumen!
type ChangeContent is union {
  full  { representation: Resource }
  patch { patch: JsonPatch, provenance: Provenance }
}
```

<a id="type-jsonpatchop"></a>

```lumen!
type JsonPatchOp {
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  path:   string,
  value?: any,
  from?:  string
}
```

<a id="type-jsonpatch"></a>

```lumen!
type JsonPatch is [ JsonPatchOp ]
```

##### Requirements

###### [changes-position] Resume after an ordinal

Ordinals are positive integers. Gaps are legal. Zero denotes the
position before the first event. Without `after`, start at the earliest
retained event. With `after`, return only events strictly beyond it.
The difference matters after compaction. An explicit `after=0` asks
for the complete history of the log. If retention prevents the requested
continuation, refuse with 410 `cursor-expired` before delivery. An
expired reader needs a new baseline to recover without a gap.

###### [changes-delivery] Catch up or follow

JSONL captures the head when the read begins and ends at that position. SSE catches up and follows new commits. In either format stop when the supplied limit is reached. Reject a negative or noninteger position with 400.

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

###### [change-event-one-per-resource-commit] Publish committed changes

A resource event MUST be durable with its change. Publish exactly one event per changed resource per commit. Publish none for an uncommitted change. Expose post-images sufficient for replay. Apply a patch only to its matching predecessor.

#### Example

| Request | End of response |
|---|---|
| `GET /-/changes?after=42` | JSONL through the head observed when the read began |
| Same request with `Accept: text/event-stream` | Catch up and follow new commits until disconnected |
| Either with `limit=10` | Stop after at most ten delivered events. JSONL can finish earlier at its starting head. |

### 4.6  Installed types · `GET /-/types` <a id="s4-6"></a>

Read every visible installed type declaration, including relationship declarations. This read has no parameters. Each item is a whole descriptor at its existing ID.

```lumen!
---
about: Inspect installed types.
bdp:
  kind: primitive
  primitive: types
openapi:
  operationId: types
  method: GET
  path: "/-/types"
---
fn types(scope: Scope) -> [rep<BeadType>]
```

##### Requirements

###### [types-installed] Return each visible installation once

Include each visible installed type once per binding. Preserve its resolved package authority, member name and structural schema. Use the collection framing in [§3.3](#s3-3). Access to an individual descriptor MUST NOT depend on this read being offered.

#### Example

A browser visiting `GET /-/types` gets a JSON array. A scope with no visible type declarations returns `[]`. The same empty read with `Accept: application/jsonl` returns zero lines.

### 4.7  Installed operations · `GET /-/operations` <a id="s4-7"></a>

Read the visible installed operations. No query parameters are defined. A client needs neither a package listing nor invocation rights to inspect a visible descriptor.

```lumen!
---
about: Inspect installed operations.
bdp:
  kind: primitive
  primitive: operations
openapi:
  operationId: operations
  method: GET
  path: "/-/operations"
---
fn operations(scope: Scope) -> [rep<Operation>]
```

##### Requirements

###### [operations-installed] Distinguish installation from callability

Include each visible installed operation once per binding with its signature, effects and reply formats. Exclude transient operations. Refuse unavailable encodings with 406. The two discovery collections MUST be advertised independently.

#### Example

An item with `id.id` equal to `sys/packages/demo/matches` supplies the target used in [§5.5](#s5-5). The descriptor itself is readable at `GET /sys/packages/demo/matches`.

## 5  Invocation <a id="s5"></a>

### 5.1  The invocation model <a id="s5-1"></a>

One HTTP binding serves every operation. The target is the operation
bead's path in the scope. A client that knows the contract can invoke
it without first fetching the descriptor. The same rules apply to an
installed operation and to a callable created at runtime.

The service resolves the target, authenticates and authorizes the caller,
checks the request and negotiates delivery. Only then does it dispatch
the operation. Once dispatched, the operation settles once. A client can
lose contact before learning the outcome. Delivery of an item proves
neither commitment nor successful completion.

### 5.2  Call · `POST /{opPath}/-/call` <a id="s5-2"></a>

The path names an Operation. The body is a JSON Request. Its response is a Reply in JSON or a stream ending in a Reply. No query parameters are defined.

```lumen!
---
about: Invoke an operation at its resource path.
bdp:
  kind: primitive
  primitive: call
openapi:
  operationId: call
  method: POST
  path: "/{opPath}/-/call"
---
fn call(operation: ref<Operation>, request: Request) -> Reply
```

##### Requirements

###### [call-addressed-by-path] Use the operation address

The caller MUST use the operation’s actual path in the target scope. The service MUST support direct invocation without requiring a preceding descriptor read. Return 404 for an unknown target and 410 for a retired permanent target.

###### [call-success-always-200] Return successful results in the Reply

A successful call MUST return 200 even when it creates a resource. Return the created value inside the success outcome. Never send Location. Use the status mapping in [§5.4](#s5-4) for failures.

###### [call-credential-terminates] Authenticate upstream as the service

The service MUST NOT relay the caller’s credential. Use the service’s own identity upstream. Pass caller identity only through attested provenance.

###### [call-dispatch-rule] Distinguish refusal from execution

Before dispatch reject malformed arguments with 400, an unacceptable response format with 406 and an unsupported request encoding with 415. A pre-dispatch refusal MUST be a bare Problem with no Outcome. After dispatch communicate settlement in the Reply, including when execution faults.

#### Example

A client with the address and signature can send the [request in §5.5](#s5-5) in one round trip. A successful creation returns its value inside an HTTP 200 success Reply. The call itself does not redirect the caller or return a Location.

### 5.3  Arguments and request context <a id="s5-3"></a>

Send one `application/json` Request. Each supplied parameter is a property
of `arguments`. The signature lists parameter declarations in an array.
The caller sends only the names and values it binds.

For example, a parameter `tags` of type `[string]` takes one array value.
A caller can send `"arguments": {"tags": ["bug", "urgent"]}`. With no
arguments, send `"arguments": {}`. The idempotency key is required in
both cases. See the [complete request](#s5-5).

Provenance and metadata travel in the body. The credential terminates
at the service. The caller's assertions cannot supply authenticated
identity or service-set commit facts.

<a id="type-request"></a>

```lumen!
type Request {
  arguments:      { ...: any },
  causedBy?:      Cause,
  calledBy?:      CallId,
  provenance?:    CallerProvenance,
  idempotencyKey: IdempotencyKey,
  metadata?:      Metadata
}
```

<a id="type-callerprovenance"></a>

```lumen!
type CallerProvenance {
  principals?: [ CallerPrincipal ],
  message?:    string,
  metadata?:   Metadata
}
```

<a id="type-callerprincipal"></a>

```lumen!
type CallerPrincipal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ]
}
```

##### Requirements

###### [call-input] Bind one JSON request

The caller MUST supply an idempotency key and an `arguments` object.
Reject missing or non-object `arguments`, including the former array of
name/value pairs, with `400 malformed-request`. Detect duplicate argument
names after decoding JSON escapes and before a decoder can overwrite a
binding. Reject them with the same fault. Property order has no significance.
Bind names exactly against `Signature.parameters`. Reject unknown names,
missing required parameters and values outside their declared types with
`400 invalid-parameter`. An omitted optional parameter remains absent.
An explicit `null` supplies a value and is valid only if the type allows it.
Return all these faults before dispatch.

###### [caller-provenance-closed-input] Keep caller evidence distinct

Reject service-only facts in caller provenance. A service MUST NOT accept caller assertions as proof of authentication. A message and open metadata can travel with the request independently of the operation parameters.

### 5.4  Results, outcomes and replies <a id="s5-4"></a>

A Result expresses domain success or declared failure. An Outcome also
covers an execution fault or cancellation. A Reply combines that
outcome with correlation and optional transaction and metadata fields.

| Observation | Meaning |
|---|---|
| Bare Problem before dispatch | The operation never ran |
| JSON Reply with success | HTTP 200, including a call that created a resource |
| JSON Reply with failure | HTTP 409 with the declared error E |
| JSON Reply with fault | The enclosed Problem supplies the HTTP status |
| Stream starts with HTTP 200 | Items can be consumed provisionally |
| Terminal Reply | The final outcome is success, failure, fault or cancellation |
| Missing or invalid settlement after dispatch | Outcome unknown |

Read the envelope before interpreting the status. For example, an
unknown argument fails before dispatch. An operation that refuses a
claim because another caller already holds it has run. If the signature
declares that refusal, the client reads the error from `outcome.error`
on the `failure` arm. A service failure during execution instead carries
a Problem in `outcome.problem` on the `fault` arm. Once a stream starts,
only the terminal Reply can distinguish those outcomes.

> **Open** — [Call outcome review](https://github.com/gastownhall/bdp/issues/638#issuecomment-7721835198).
> Should JSON cancellation use 200 with `outcome.kind` set to `canceled`?
> Should a package ever select an HTTP success status of its own?
> For a forwarded request, decide which upstream conditions the operation
> can declare as domain errors and which diagnostics a fault may disclose.
> An upstream status alone cannot establish the domain meaning.

<a id="type-result"></a>

```lumen!
type Result<T, E> is union {
  success { value: T }
  failure { error: E }
}
```

<a id="type-outcome"></a>

```lumen!
---jsonschema: { open: true }
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

<a id="type-reply"></a>

```lumen!
type Reply {
  outcome:      Outcome<any, any>,
  cause:        Cause,
  callId:       CallId,
  transaction?: Transaction,
  metadata?:    Metadata
}
```

##### Requirements

###### [reply-outcome-from-signature] Validate the declared outcome

For JSON success validate `value` against the declared success type. For streamed success validate the items and the final null marker under [§5.5](#s5-5). Validate a declared failure against its own error schema in all formats.

###### [outcome-open-non-domain-arms] Handle unfamiliar outcomes

Readers MUST tolerate an unfamiliar non-domain outcome arm without treating it as success. A fault carries a Problem. A canceled outcome is a final cancellation, independent of whether the caller received every item.

### 5.5  Streaming results <a id="s5-5"></a>

An operation returning `[T]` or `Result<[T], E>` can offer streaming
delivery. Its reflected success schema remains `Array` with the schema
of T as its element. An array inside a record or on the failure arm
does not enable streaming. A nested array result `[[T]]` delivers one
whole inner array per item.

```lumen
---extern.bdp.produces: [json, jsonl, sse]
fn matches(prefix: string) -> [integer]
```

The request uses JSON regardless of the reply format. Reflect the
ordered list of success formats as `Operation.produces`. It is nonempty,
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

<a id="type-outputformat"></a>

```lumen!
type OutputFormat is "json" | "jsonl" | "sse"
```

##### Requirements

###### [call-sequence-signature] Reflect the element type and offered formats

Only a top-level array success permits JSONL or SSE. Reflect the array schema independently of the ordered reply formats.

###### [call-format-selection] Negotiate the successful response

Select from the declared formats under [§3.2](#s3-2). Reject an unacceptable selection before dispatch.

###### [call-stream-settlement] Only the final Reply settles a streamed invocation

Each item is exactly a T, even if T itself looks like a Reply. For
JSONL, emit each complete LF-terminated line as an item immediately.
Only the unterminated tail at a clean HTTP end can be the Reply. Use
explicit HTTP completion framing. A syntactically complete tail followed
by a missing final HTTP chunk cannot establish success. For SSE stop
on the dispatched `reply` event. No data may follow settlement.

A streamed success uses `value: null` because its array elements were
delivered separately. Validate each item against T and the terminal
marker separately. A successful empty stream still sends its Reply. A missing or malformed terminal Reply leaves the outcome unknown. A failure after any number of items still settles the invocation as failed.

#### Example

This request invokes the member installed under the binding `demo`.

```http
POST /sys/packages/demo/matches/-/call HTTP/1.1
Host: example.org
Content-Type: application/json
Accept: application/jsonl
Content-Length: 57

{"arguments":{"prefix":"ab"},"idempotencyKey":"search-7"}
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

An operation can declare a continuation argument and an explicit page result when its domain needs them. A caller cannot infer a continuation from the number of items received.

### 5.6  Correlation and causality <a id="s5-6"></a>

The service assigns a call ID for the invocation. A cause correlates
the work it initiates. Parent links describe causality. Transaction
identity describes effects committed together. Calling another
operation does not by itself make the two operations atomic.

<a id="type-cause"></a>
<a id="type-callid"></a>
<a id="type-transaction"></a>

```lumen!
type Cause       is string
type CallId      is string
type Transaction is string
```

##### Requirements

###### [call-correlation] Preserve call and cause identity

Every Reply MUST carry its own `callId` and the `cause` of the initiating work. Use `calledBy` and `causedBy` for parent links. A transaction token identifies a commit, never a continuation or an invocation key.

> **Open** — [Cause creation](https://github.com/gastownhall/bdp/issues/680).
> May a root call use its fresh `callId` as its `cause`? Specify when a
> detached invocation starts a new cause and how it records the parent.

### 5.7  Transactions and effects <a id="s5-7"></a>

An operation marked safe commits no change. An atomic operation commits
its effects together or leaves none. Other operations define their own
effect boundaries. A failed operation may have committed earlier work.
Only the service can attest which changes committed. Delivery of a
success status at the start of a stream makes no atomicity claim.

### 5.8  Idempotency and retries <a id="s5-8"></a>

<a id="type-idempotencykey"></a>

```lumen!
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,256}$" }
type IdempotencyKey is string
```

##### Requirements

###### [call-stream-retry] Protect effects across retries

Reusing the same key for the same invocation must protect against
duplicate effects. Basis does not require keeping the delivered items.
Result recovery belongs to the operation. A changed response preference
alone cannot authorize a second write.

#### Result recovery

> **Open** — [Replay responsibility](https://github.com/gastownhall/bdp/issues/681).
> The proposed rule makes the scope responsible across replicas. Bind
> a key to caller, scope, operation and logical arguments. Reordering
> object properties or changing `Accept` preserves that binding. Changing
> an array's order or replacing an omitted value with `null` can change it.
> Authorize each attempt before exposing a saved result.
>
> Consider a create whose reply was lost. If the service can recover
> the result, it should return the original pinned reference even after
> a later edit. Reusing the key for a different target should fail before
> dispatch. Decide the conflict status and code, which context changes
> matter, the retention guarantee, and how to report an in-flight call
> or an effect whose original result cannot be recovered.

### 5.9  Invocation and the change log <a id="s5-9"></a>

When changes are offered, an unsafe operation opens a `CallEnter` frame
and closes it with `CallLeave`. Unknown safety is treated as unsafe.
Safe calls produce neither frame. Keep committed resource events
independent of whether the client received the reply.

<a id="type-callenter"></a>

```lumen!
type CallEnter is ChangeEnvelope {
  operation: ref<Operation>
}
```

<a id="type-callleave"></a>

```lumen!
type CallLeave is ChangeEnvelope {
  outcome: Outcome<any, any>
}
```

##### Requirements

###### [change-event-call-frames-unsafe-only] Record unsafe execution

For an unsafe or unspecified operation, emit an opening frame on dispatch and a closing frame on settlement, correlated by call ID. Safe operations and pre-dispatch refusals MUST NOT create frames. Resource changes remain observable even if delivery fails.

#### Disconnected readers

> **Open** — Proposed frame rule. Close the frame when execution settles,
> even if the reader disconnected. Disconnection alone says nothing
> about cancellation. For a streamed success, retain the terminal
> outcome with its null marker and identify streamed delivery explicitly
> so a log reader can distinguish a genuine null result. Decide whether
> to suppress array payloads for JSON delivery too. The log should not
> become a result archive or expose results to unauthorized readers.

## 6  Backup and restore <a id="s6"></a>

### 6.1  The backup format <a id="s6-1"></a>

An export is an ordered JSON Lines file. The opening record identifies the source and snapshot. Each interior line is a whole Resource. The closing count makes truncation detectable.

<a id="type-exportbegin"></a>

```lumen!
type ExportBegin {
  kind: "export-begin",
  scope: AbsoluteHttpUrl,
  cursor: Cursor,
  changeOrdinal?: Ordinal
}
```

<a id="type-exportrecord"></a>

```lumen!
type ExportRecord is ExportBegin | Resource | ExportEnd
```

<a id="type-exportend"></a>

```lumen!
type ExportEnd {
  kind:  "export-end",
  count: integer
}
```

##### Requirements

###### [export-end-required] Verify a complete backup

The service emits one opening record, one line per resource state and
one closing record. The count excludes the two framing records. Reject
a missing or duplicate boundary, a count mismatch, a record after the
end or a truncated HTTP body. Completion requires both the closing record
and a clean transport end.

###### [export-change-position] Identify the same commit boundary

The export cursor identifies the snapshot. When the scope exposes
changes, it also supplies `changeOrdinal` at that same commit boundary.
It is the last assigned log position, zero only before the first event.
Omit it when changes are unavailable. A file record's ordinal is its
position within the backup and has no relation to a log ordinal. Capture the log position and snapshot together. Do not advance it while writing the file.

#### Example

For example, a new scope offering changes with no durable records
and no events can return this complete backup.

```jsonl
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","changeOrdinal":0}
{"kind":"export-end","count":0}
```

### 6.2  Export · `GET /-/export` <a id="s6-2"></a>

Capture one consistent snapshot of the scope's durable resources.
Return one `application/jsonl` backup. The default carries current state.
Where advertised, `history=true` carries retained revisions and tombstones
in replay order. A historical export reads the revision store even when
the change log has been compacted. List is unsuitable for this job
because successive windows see different states.

```lumen!
---
about: Back up durable state at one cut.
bdp:
  kind: primitive
  primitive: export
openapi:
  operationId: export
  method: GET
  path: "/-/export"
---
fn export(scope: Scope, history?: bool) -> [ExportRecord]
```

##### Requirements

###### [export-snapshot] Hold one cut for the entire file

The service MUST return one complete file at one commit boundary. Omit retired heads from the current-state export. Include retained tombstones with history. Reject an unsupported history request with 400 and an unacceptable encoding with 406. If the snapshot cannot be completed after delivery begins, terminate without a successful closing record.

#### Example

Use `GET /-/export?history=true` for retained history. A complete response has the framing shown in [§6.1](#s6-1).

### 6.3  Import · `POST /-/import` <a id="s6-3"></a>

> **Open** — Import is provisional. Decide whether backup ingestion
> needs its own intrinsic or can be expressed as a package operation.
> The following contract applies to services offering this binding.

Send one complete backup as `application/jsonl`. Preserve source IDs.
Do not follow arbitrary references or rewrite identifiers during import.
Apply the same authorization, type and integrity rules that govern the
destination. Report results in JSON. A client cannot infer completion
from the number of bytes uploaded.

| Parameter | Default | Meaning |
|---|---|---|
| `dryRun` | `false` | Validate and report what would happen without publishing any changes |
| `conflict` | `fail` | Stop on conflict, `skip` the conflicting record or request `replace` |

```lumen!
---
about: Validate or restore a backup file.
bdp:
  kind: primitive
  primitive: import
openapi:
  operationId: import
  method: POST
  path: "/-/import"
---
fn import(scope: Scope, records: [ExportRecord], dryRun?: bool, conflict?: ImportPolicy) -> ImportReport
```

<a id="type-importpolicy"></a>

```lumen!
type ImportPolicy is "fail" | "skip" | "replace"
```

<a id="type-importconflict"></a>

```lumen!
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

<a id="type-importreport"></a>

```lumen!
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ]
}
```

##### Requirements

###### [import-record-identity] Report each resource record by position

Count resource records starting at one. Report each conflict at its
file position, even if several revisions share an ID. In a dry run
the counts are predictions. Validation creates no revision, publishes
no change and reserves no ID. Concurrent writes can change the real
outcome. Reapplying an identical record is harmless. The same pinned
identity with different stored state is a conflict. Replacement can
never change what an existing pin means.

###### [import-file] Require valid framing

Receive `records` as one JSONL file. The other controls are query parameters. Refuse unsupported media with 415 and malformed framing with 400. A completed evaluation returns a JSON ImportReport with the conflict positions. Stop on the first conflict under `fail`. Under `skip`, continue without changing that record. Replacement still respects identity and integrity constraints.

#### Example

A dry run over the empty backup in [§6.1](#s6-1) uses
`POST /-/import?dryRun=true` and returns the following report.

```json
{"imported":0,"skipped":0,"conflicts":[]}
```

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

### 6.4  Snapshot consistency and change replay <a id="s6-4"></a>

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

## 7  Capabilities and conformance <a id="s7"></a>

### 7.1  Mandatory behavior <a id="s7-1"></a>

The `body` of `GET /sys/capabilities` separates scope-wide traits from
the intrinsics supported here. Discover package behavior from installed
members. The presence of an optional intrinsic means the service offers
it. Absence means unsupported. A supported intrinsic may still deny access.

The minimum is discovery, show and list. A read-only service needs no invocation engine. Every implementation must support the default response for each offered route and both collection encodings where specified. Authentication cannot convert the absence of a capability into a successful empty result.

<a id="type-capabilities"></a>

```lumen!
type Capabilities is Bead {
  scope: ScopeCapabilities,
  basis: BasisCapabilities
}
```

##### Requirements

###### [capabilities-served-as-rep] Expose the live capabilities document

Every scope MUST serve `GET /sys/capabilities` as a whole `rep<Capabilities>`. Its body identifies the scope traits and offered intrinsics. The discovery link MUST resolve to this same resource.

### 7.2  Scope capabilities <a id="s7-2"></a>

Persistence, revision policy, ID reuse and support for local aliases apply to the scope as a whole.

<a id="type-scopecapabilities"></a>

```lumen!
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  aliases?:       AliasCaps
}
```

<a id="type-aliascaps"></a>

```lumen!
type AliasCaps {}
```

##### Requirements

###### [scope-capabilities-versioned-requires-permanent] Keep versioned IDs permanent

A versioned scope MUST advertise permanent IDs. A reusable scope MUST be unversioned. List only supported stored classes in `storageClasses`. Every scope supports intrinsic beads.

### 7.3  Intrinsic capabilities <a id="s7-3"></a>

An empty capability record declares support without additional options. A limit record constrains a single response. An absent maximum does not advertise a bound.

<a id="type-readlimits"></a>
<a id="type-basiscapabilities"></a>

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

##### Requirements

###### [capabilities-presence-means-support] Make discovery reliable

Always include `show` and `list`. Offer each optional intrinsic exactly when its member is present. An absent optional intrinsic MUST yield 501 `capability-not-supported` when requested. A service advertising revisions must support versioned state. An advertised maximum must be positive.

#### Example

This body describes a versioned service with calls and live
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

### 7.4  Package capabilities <a id="s7-4"></a>

A scope advertising `call` supports invocation. Package availability
is established separately by the installed declarations. A package
defines its required members, behavioral guarantees and any optional
features. Bindings do not change those obligations. An operation’s
signature and effect markers apply equally to direct and generic entry
points. Where the installation cannot be enumerated, a client with a
known member address can inspect it directly.

A service claiming the Core package supplies its required operations
through this same protocol. The standard library and other packages
can be installed independently. No package adds HTTP verbs or routes
to Basis.

### 7.5  Conformance obligations <a id="s7-5"></a>

A service claim identifies a scope, protocol version and capabilities.
Test the mandatory reads first, then each advertised route, format and
limit. Exercise refusals for unadvertised features and unauthorized
requests. A client claim covers its actual encodings and recovery paths.
Package conformance is a separate claim.

A successful example does not establish full conformance. Verify
snapshot isolation with concurrent writes, stream settlement with
truncated responses, and refusal behavior with invalid inputs. Record
the requirement ID, the claim under test and the observed response.
An untested obligation remains untested.

For [Call input](#s5-3), send raw JSON containing both `"n"` and
`"\u006e"` in the same argument object. Verify a bare Problem and no
dispatch. Exercise an empty object, a missing required name, an unknown
name, a wrong type, an omitted optional value, a permitted null and an
array parameter. For [settlement](#s5-4), distinguish a declared refusal
from a fault even when their HTTP statuses coincide. Interrupt a stream
after all expected items but before the Reply. The client must report
the outcome as unknown.

## A  Worked examples <a id="sa"></a>

### Inspect an unfamiliar scope

1. Open `GET /` and follow `links.serviceMeta`.
2. Read `body.basis` to determine whether the installed-operation list is available.
3. Read `GET /-/list?limit=20` to browse current resources. Use the last full ID as the next bound.
4. If offered, read `GET /-/operations`. Follow the returned ID for a descriptor and inspect `body.signature` and `body.produces`.
5. Only invoke the operation when the scope offers `call` and the caller is authorized.

### An item can look exactly like a Reply

For a result whose elements are themselves replies, the first line is
an ordinary item. Its LF establishes that role. The second record ends
at the closing brace and settles the outer call.

```jsonl
{"callId":"inner","cause":"a1","outcome":{"kind":"success","value":null}}
{"callId":"outer","cause":"a1","outcome":{"kind":"failure","error":"source closed"}}
```

The reader has observed one item and a failed outer operation. If the
second line also ended with LF, the reader would instead have two items
and no settlement. If the transfer ended without its final HTTP chunk,
the apparent outer reply would likewise give no trustworthy outcome.

### A moving list and a fixed history

A reader stops a list at `b` and a separate reader starts history for
`d` at revision `r3`. A writer creates `a`, deletes `b` and updates
`d` to `r4`. Continuing the list after `b` can return `d` at `r4`
and misses `a`. The history reader’s original walk ends at `r3`.
A fresh history walk includes `r4`.

## B  Lumen attribute vocabulary <a id="sb"></a>

| Attribute | Meaning |
|---|---|
| `---:` or `about` | Description of a declaration or member |
| `bdp.kind`, `bdp.primitive` | Marks an intrinsic and gives its operation ID |
| `openapi.operationId`, `openapi.method`, `openapi.path` | HTTP route binding |
| `---jsonschema` | Structural constraints or an open union |
| `---extern.bdp.produces` | Ordered successful reply encodings on an operation |

A marked Lumen block contributes declarations. An unmarked example
does not install a member. A requirement has a stable bracketed ID
under its owning section. IDs survive editorial moves. Tool-specific
annotations on parameters, return clauses and members attach to their
respective metadata bags.

## C  JSON Schema and OpenAPI lowering <a id="sc"></a>

Use JSON Schema 2020-12 for values and OpenAPI 3.1 for HTTP. Emit
one named definition per declared type. A required property appears
in `required`. An optional property may be omitted. A record is closed
unless it declares an open tail. Include inherited properties before
closing a refined record. A tagged union selects by `kind` in lower
kebab case. An open union also permits unknown discriminators without
widening a known arm.

Project a reference to its identity schema. Preserve the pin constraint
and use the declared body schema when validating a typed representation.
The generic Request requires an `arguments` object. For a known operation,
lower each declared parameter to a property of that object, list required
names in `required` and reject additional properties. Check duplicate names
during decoding, before JSON Schema validation. A generic Reply uses the
target signature for final validation.
Reflection preserves the array element schema across all encodings.

Each intrinsic contributes one path and method. The scope comes from the
base URL. Bind an ID or operation path to its path variable. On show,
map the optional revision to the query. On call the Request is the JSON
body. On import the file is the JSONL body. Remaining parameters are
query controls. Represent the entire stream as the media response and
validate individual records using the declared item schema and framing
rules. Publish the advertised status codes and Problem or Reply bodies.
HTTP completion, authorization, history stability and idempotency need
behavioral checks in addition to schema validation.

## D  Alphabetical type index <a id="sd"></a>

**A**  [`AbsoluteHttpUrl`](#type-absolutehttpurl) · [`AbsoluteUri`](#type-absoluteuri) · [`Alias`](#type-alias) · [`AliasCaps`](#type-aliascaps) · [`Authority`](#type-authority)

**B**  [`BasisCapabilities`](#type-basiscapabilities) · [`BdpScope`](#type-bdpscope) · [`Bead`](#type-bead) · [`BeadSchema`](#type-beadschema) · [`BeadType`](#type-beadtype)

**C**  [`CallEnter`](#type-callenter) · [`CallerPrincipal`](#type-callerprincipal) · [`CallerProvenance`](#type-callerprovenance) · [`CallId`](#type-callid) · [`CallLeave`](#type-callleave) · [`Capabilities`](#type-capabilities) · [`Cause`](#type-cause) · [`ChangeContent`](#type-changecontent) · [`ChangeEnvelope`](#type-changeenvelope) · [`ChangeEvent`](#type-changeevent) · [`Content`](#type-content) · [`Created`](#type-created) · [`Cursor`](#type-cursor)

**D**  [`Deleted`](#type-deleted)

**E**  [`ExportBegin`](#type-exportbegin) · [`ExportEnd`](#type-exportend) · [`ExportRecord`](#type-exportrecord)

**I**  [`IdempotencyKey`](#type-idempotencykey) · [`IdentityBasis`](#type-identitybasis) · [`IdModel`](#type-idmodel) · [`ImportConflict`](#type-importconflict) · [`ImportPolicy`](#type-importpolicy) · [`ImportReport`](#type-importreport) · [`integer`](#type-integer)

**J**  [`JsonPatch`](#type-jsonpatch) · [`JsonPatchOp`](#type-jsonpatchop) · [`JsonSchemaSource`](#type-jsonschemasource)

**L**  [`LocalName`](#type-localname)

**M**  [`Markdown`](#type-markdown) · [`Metadata`](#type-metadata)

**O**  [`Operation`](#type-operation) · [`Ordinal`](#type-ordinal) · [`Outcome`](#type-outcome) · [`OutputFormat`](#type-outputformat)

**P**  [`PackageMember`](#type-packagemember) · [`ParameterDeclaration`](#type-parameterdeclaration) · [`PathString`](#type-pathstring) · [`pinned`](#type-pinned) · [`Principal`](#type-principal) · [`Problem`](#type-problem) · [`ProblemCode`](#type-problemcode) · [`Provenance`](#type-provenance)

**R**  [`ReadLimits`](#type-readlimits) · [`ref`](#type-ref) · [`rel`](#type-rel) · [`RelationshipType`](#type-relationshiptype) · [`rep`](#type-rep) · [`Reply`](#type-reply) · [`Request`](#type-request) · [`Resource`](#type-resource) · [`ResourceChange`](#type-resourcechange) · [`ResourceId`](#type-resourceid) · [`ResourceRef`](#type-resourceref) · [`Result`](#type-result) · [`Rev`](#type-rev) · [`RevisionModel`](#type-revisionmodel)

**S**  [`Scope`](#type-scope) · [`ScopeCapabilities`](#type-scopecapabilities) · [`SemVer`](#type-semver) · [`ServiceDescriptor`](#type-servicedescriptor) · [`ServiceLinks`](#type-servicelinks) · [`Signature`](#type-signature) · [`StorageClass`](#type-storageclass) · [`SupportedVersion`](#type-supportedversion)

**T**  [`Timestamp`](#type-timestamp) · [`Transaction`](#type-transaction) · [`TypeRef`](#type-typeref)

**U**  [`unpinned`](#type-unpinned) · [`Updated`](#type-updated)

## E  Requirement index <a id="se"></a>

| ID | Requirement | Section |
|---|---|---|
| `scope-three-forms` | Resolve an ID in its stated scope | [§1.1](#s1-1) |
| `rep-round-trip-fidelity` | Preserve stored values | [§1.2](#s1-2) |
| `rev-opaque` | Compare revisions for equality | [§1.3](#s1-3) |
| `rev-changes-with-state` | Keep each stored revision immutable | [§1.3](#s1-3) |
| `pin-resolution` | Honor a pin | [§1.4](#s1-4) |
| `rep-tombstone-untyped` | Keep retirement addressable | [§1.5](#s1-5) |
| `storage-persistence` | Separate persistence from versioning | [§1.5](#s1-5) |
| `provenance-authority` | Separate assertions from authenticated facts | [§1.6](#s1-6) |
| `relationship-identity` | Use structural endpoints | [§1.7](#s1-7) |
| `relationship-lifetime` | Apply deletion policy to edges | [§1.7](#s1-7) |
| `alias-single-hop` | Resolve an alias once | [§1.8](#s1-8) |
| `type-identity` | Use the authority and path together | [§2.1](#s2-1) |
| `type-ancestry` | Report the declared ancestry | [§2.3](#s2-3) |
| `relationship-constraints` | Enforce graph constraints | [§2.4](#s2-4) |
| `bead-schema-wire-form` | Preserve schema structure | [§2.5](#s2-5) |
| `member-address` | Preserve installed identity | [§2.6](#s2-6) |
| `operation-is-resource` | Expose each callable signature | [§2.7](#s2-7) |
| `operation-effect-markers` | Declare guarantees explicitly | [§2.7](#s2-7) |
| `url-action-fence` | Distinguish IDs from actions | [§3.1](#s3-1) |
| `problem-response` | Identify a refusal | [§3.6](#s3-6) |
| `service-descriptor-root` | Start from the scope URL | [§4.1](#s4-1) |
| `show-resolution` | Resolve the requested state | [§4.2](#s4-2) |
| `list-live` | Advance by full ID | [§4.3](#s4-3) |
| `list-window` | Bound the window | [§4.3](#s4-3) |
| `revisions-continuation` | Preserve the opening snapshot | [§4.4](#s4-4) |
| `revisions-refusal` | Fail closed on a lost history position | [§4.4](#s4-4) |
| `changes-position` | Resume after an ordinal | [§4.5](#s4-5) |
| `changes-delivery` | Catch up or follow | [§4.5](#s4-5) |
| `change-event-one-per-resource-commit` | Publish committed changes | [§4.5](#s4-5) |
| `types-installed` | Return each visible installation once | [§4.6](#s4-6) |
| `operations-installed` | Distinguish installation from callability | [§4.7](#s4-7) |
| `call-addressed-by-path` | Use the operation address | [§5.2](#s5-2) |
| `call-success-always-200` | Return successful results in the Reply | [§5.2](#s5-2) |
| `call-credential-terminates` | Authenticate upstream as the service | [§5.2](#s5-2) |
| `call-dispatch-rule` | Distinguish refusal from execution | [§5.2](#s5-2) |
| `call-input` | Bind one JSON request | [§5.3](#s5-3) |
| `caller-provenance-closed-input` | Keep caller evidence distinct | [§5.3](#s5-3) |
| `reply-outcome-from-signature` | Validate the declared outcome | [§5.4](#s5-4) |
| `outcome-open-non-domain-arms` | Handle unfamiliar outcomes | [§5.4](#s5-4) |
| `call-sequence-signature` | Reflect the element type and offered formats | [§5.5](#s5-5) |
| `call-format-selection` | Negotiate the successful response | [§5.5](#s5-5) |
| `call-stream-settlement` | Only the final Reply settles a streamed invocation | [§5.5](#s5-5) |
| `call-correlation` | Preserve call and cause identity | [§5.6](#s5-6) |
| `call-stream-retry` | Protect effects across retries | [§5.8](#s5-8) |
| `change-event-call-frames-unsafe-only` | Record unsafe execution | [§5.9](#s5-9) |
| `export-end-required` | Verify a complete backup | [§6.1](#s6-1) |
| `export-change-position` | Identify the same commit boundary | [§6.1](#s6-1) |
| `export-snapshot` | Hold one cut for the entire file | [§6.2](#s6-2) |
| `import-record-identity` | Report each resource record by position | [§6.3](#s6-3) |
| `import-file` | Require valid framing | [§6.3](#s6-3) |
| `capabilities-served-as-rep` | Expose the live capabilities document | [§7.1](#s7-1) |
| `scope-capabilities-versioned-requires-permanent` | Keep versioned IDs permanent | [§7.2](#s7-2) |
| `capabilities-presence-means-support` | Make discovery reliable | [§7.3](#s7-3) |
