---
distribution: BDP
status: candidate
implementation: partial
---

# BDP Protocol

Start at the public scope URL. Every HTTP service offers root discovery,
capabilities, the two descriptor inventories, List and
individual resource reads. Other intrinsics are optional.

**Draft specification** · [Contents](#contents) · [Wire formats](packages/core/wire.lumen.md)

Paths are relative to the scope base. The first format is the default when
`Accept` is absent. For explicit preferences see [§3.2](#s3-2).

| Method and path | Selection | Success value | Format |
|---|---|---|---|
| [`GET /`](#s4-1) | — | Service overview or ServiceDescriptor | Markdown, JSON |
| [`GET /-/capabilities`](#s7-1) | — | Features and limits or Capabilities | Markdown, JSON |
| [`GET /{id}`](#s4-2) | `revision`, `select` | rep&lt;T&gt; or projection | [Depends on resource](#s4-2) |
| [`GET /-/pages/{token}`](#pages) | Supplied next link | Page | JSON, Markdown |
| [`GET /-/list`](#s4-3) | `includeSystem`, `orderById`, `afterId`, `limit`, predicates, `bdp-page-size` | Current representations | Markdown Page, JSON, JSONL, Page |
| [`GET /{id}/-/revisions`](#s4-4) | `after`, `limit` | Array of retained representations | JSON, JSONL |
| [`GET /-/changes`](#s4-5) | `epoch`, `after`, `limit` | ChangeEvent records | JSONL, optional SSE |
| [`GET /-/types`](#s4-6) | — | Index or installed type representations | Markdown, JSON, JSONL |
| [`GET /-/operations`](#s4-7) | — | Index or installed operation representations | Markdown, JSON, JSONL |
| [`GET /-/export`](#s6-2) | `history`, `dataOnly`, `limit`, `after` | Backup file or segment | JSONL |
| [`GET /{opPath}/-/call`](#s5-2) | Safe Call query | Outcome, presentation, page or item stream | By signature |
| [`POST /{opPath}/-/call`](#s5-2) | JSON or JSONL | Reply, presentation, page or item stream | JSON, Markdown, JSONL or SSE |
| [`POST /-/import`](#s6-3) | JSONL backup, `dryRun`, `conflict`, optional `segmented` | ImportReport or ImportProgress | JSON |
| [`POST /-/imports/{token}`](#segmented-import) | Next JSONL segment at supplied URL | ImportReport or ImportProgress | JSON |

See [pages](#pages) for bounded delivery and the optional `bdp-page-size` control.

An intrinsic is a protocol entry point with a fixed HTTP binding.
Call invokes a callable resource at its resource ID when the service
offers Call and the caller has permission.
The [Core wire formats](packages/core/wire.lumen.md) define the exact record shapes.

###### [protocol-requirements] Interpret normative language

Each requirement below has a stable ID. Within a requirement,
an unqualified instruction to an implementation has the force of MUST.
An unqualified prohibition has the force of MUST NOT. Conditions and
explicit qualifications still apply. SHOULD expresses a recommendation
and MAY grants permission. Examples, explanatory walkthroughs and
blocks marked **Open** impose no requirements, even when they give
instructions to the reader.

###### [protocol-dependencies] Implement the offered surface <a id="protocol-dependencies"></a>

Use the following definitions from the same release as this Protocol.
The table gives the entry points for each binding. Follow their referenced
types and constraints, including when a field occurs inside another record.
Both peers MUST apply the corresponding definitions. Reading a definition
does not require installing Core, guessing any local member ID or
implementing an unrelated operation.

| Binding | Required definitions and checks |
|---|---|
| Every service | [ServiceDescriptor](packages/core/wire.lumen.md#servicedescriptor), [SupportedVersion](packages/core/wire.lumen.md#supportedversion), [Authentication](packages/core/wire.lumen.md#authentication) and its offered methods, [Problem](packages/core/wire.lumen.md#problem) and ProblemCode. Use [Capabilities](packages/core/wire.lumen.md#capabilities), ScopeCapabilities, IntrinsicCapabilities and the [request and reply metadata declarations](packages/core/wire.lumen.md#service-metadata-describe-the-keys-understood-by-this-service), including defaults and required fields. |
| Show and List | [Resource](packages/core/wire.lumen.md#resource), [rep](packages/core/wire.lumen.md#rep), [ResourceId](packages/model/values.lumen.md#resourceid), [ref](packages/core/wire.lumen.md#ref), [Authority](packages/model/values.lumen.md#authority), [PathString](packages/model/values.lumen.md#pathstring), [revision](packages/core/wire.lumen.md#revisionmodel) and [storage](packages/core/wire.lumen.md#storageclass) rules, [selection](packages/core/core.lumen.md#show) for Show, [value equality](packages/model/values.lumen.md#value-equality-compare-values-in-their-declared-context) and [Page](packages/core/wire.lumen.md#page). |
| Types and Operations | Return both indexes, even when independently empty. Decode actual members through [graph type descriptors](packages/model/model.lumen.md#graphtype) and [operation descriptors](packages/model/model.lumen.md#operation), including authority, member name and signature. These indexes do not imply Call. |
| Call, when offered | [Signature](packages/model/model.lumen.md#signature) and [parameter declarations](packages/model/model.lumen.md#parameterdeclaration) determine safety, sensitivity, defaults and sequence versus array framing. Use [Request](packages/core/wire.lumen.md#request), [IdempotencyKey](packages/core/wire.lumen.md#idempotencykey), [Outcome](packages/core/wire.lumen.md#outcome), [Reply](packages/core/wire.lumen.md#reply), CallId, Cause and Transaction. |
| Historical reads and Changes, when offered | Retained resource identities, [Epoch](packages/core/wire.lumen.md#epoch), Ordinal, [ChangeEvent](packages/core/wire.lumen.md#changeevent), change content and applicable Call records. |
| Backup, per offered direction | [Cursor](packages/core/wire.lumen.md#cursor), Epoch, Ordinal, [ExportBegin](packages/core/wire.lumen.md#exportbegin), ExportRecord and ExportEnd, including for zero resources. For data-only add DataExportBegin and DataRequirement. For restore add ImportPolicy, ImportConflict and [ImportReport](packages/core/wire.lumen.md#importreport). Segmented restore also uses IdempotencyKey syntax and [ImportProgress](packages/core/wire.lumen.md#importprogress). |

A minimal service still implements discovery, Capabilities, Show, List
and both indexes. Optional rows apply only to supported bindings.

## Contents

- [1 The resource model](#s1)
  - [1.1 Scopes and identifiers](#s1-1)
  - [1.2 References and representations](#s1-2)
- [2 State and transactions](#s2)
  - [2.1 State and revisions](#s2-1)
  - [2.2 Pinned and unpinned references](#s2-2)
  - [2.3 Storage classes and resource lifetime](#s2-3)
  - [2.4 Metadata and provenance](#s2-4)
- [3 The HTTP binding](#s3)
  - [3.1 URL space and the action fence](#s3-1)
  - [3.2 Media types and content negotiation](#s3-2)
  - [3.3 JSON and JSON Lines](#s3-3)
  - [3.4 Server-sent events](#s3-4)
  - [3.5 Request and response headers](#s3-5)
  - [3.6 Status codes and problems](#s3-6)
  - [3.7 Validators and caching](#s3-7)
  - [3.8 Authentication and authorization](#s3-8)
  - [3.9 Cross-origin access](#s3-9)
- [4 Read intrinsics](#s4)
  - [4.1 Discovery · `GET /`](#s4-1)
  - [4.2 Show · `GET /{id}`](#s4-2)
  - [4.3 List · `GET /-/list`](#s4-3)
  - [4.4 Revision history · `GET /{id}/-/revisions`](#s4-4)
  - [4.5 Changes · `GET /-/changes`](#s4-5)
  - [4.6 Installed types · `GET /-/types`](#s4-6)
  - [4.7 Installed operations · `GET /-/operations`](#s4-7)
  - [4.8 Pages · `GET /-/pages/{token}`](#pages)
- [5 Invocation](#s5)
  - [5.1 The invocation model](#s5-1)
  - [5.2 Call · GET and POST at `/{opPath}/-/call`](#s5-2)
  - [5.3 Arguments and request context](#s5-3)
  - [5.4 Results, outcomes and replies](#s5-4)
  - [5.5 Streaming results](#s5-5)
  - [5.6 Correlation and causality](#s5-6)
  - [5.7 Transactions and effects](#s5-7)
  - [5.8 Idempotency and retries](#s5-8)
  - [5.9 Invocation and the change log](#s5-9)
- [6 Backup and restore](#s6)
  - [6.1 The backup format](#s6-1)
  - [6.2 Export · `GET /-/export`](#s6-2)
  - [6.3 Import · `POST /-/import`](#s6-3)
  - [6.4 Snapshot consistency and change replay](#s6-4)
  - [6.5 Incremental observations without a complete log](#s6-5)
- [7 Capabilities and conformance](#s7)
  - [7.1 Mandatory behavior](#s7-1)
  - [7.2 Scope capabilities](#s7-2)
  - [7.3 Intrinsic capabilities](#s7-3)
  - [7.4 Conformance obligations](#s7-4)

## 1  The resource model <a id="s1"></a>

### 1.1  Scopes and identifiers <a id="s1-1"></a>

An absent or null scope on a reference means the current store. A BDP scope URL
qualifies an ID in the named store. With scope `"uri"` the ID is itself an absolute
URI. A reference is data. Reading a representation does not instruct
the service or the client to dereference its contents.

###### [id-at-sign] Keep revision syntax outside resource IDs

A BDP resource ID MUST NOT contain `@` anywhere. Apply this rule to
assigned and requested IDs, installation and operation addresses, IDs
in references and imported IDs. It does not restrict revision tokens,
ordinary property values or external URIs in references with scope
`"uri"`.

An ID can span segments. Each decoded segment MUST satisfy Model
[NameSegment](packages/model/model.lumen.md#namesegment). The existence of `projects/acme/issues/42`
implies neither a stored `projects/acme` nor an ownership relationship.
An identifier is unique within its scope. Use the pair of scope and ID when comparing identities across stores.

##### Requirements

###### [scope-three-forms] Resolve an ID in its stated scope

A reader MUST interpret absent or null scope locally, a BDP URL relative to that store, and `"uri"` as an absolute URI in the ID. Never silently substitute the local store for another scope.

###### [id-no-hyphen-segment] Reserve the action fence

A resource ID within a BDP scope MUST NOT contain an empty segment
or a segment equal to `.`, `..` or `-`. This applies to assigned and requested IDs, installed addresses,
references and imported IDs. Reject such IDs before use. Migrate
existing IDs explicitly before exposure. Never silently rename them
or reinterpret them as actions.
Names such as `a-b` and `--` remain valid. This rule does not constrain
the path of an absolute URI with scope `"uri"`.

### 1.2  References and representations <a id="s1-2"></a>

A `ref<T>` carries a ResourceId. The parameter T describes the intended
body type and adds no wire field. It does not by itself require checking
the referenced resource or maintaining referential integrity. A `rep<T>` carries the resolved identity,
typed body and any supplied sidecars. For example, the reference
`{"id":"issues/42"}` and the representation below name the same resource.

```json
{
  "id": { "id": "issues/42", "rev": "r7" },
  "type": "issue/task",
  "body": { "title": "Check the export", "priority": 2 }
}
```

##### Requirements

###### [rep-round-trip-fidelity] Preserve stored values

A service MUST preserve stored body and metadata values exactly, including integer magnitude. Refuse a value that cannot be preserved. A live representation has a non-null body.

###### [ref-local-text] Bind a local reference in an HTTP query

Apply this syntax only where an HTTP binding accepts a local reference
as a query argument and the resolved parameter type declares a reference.
Where the binding supports arrays of references, apply it to each element.
Never infer a reference from a parameter name or an `@` in a value.
Leave ordinary strings unchanged. This rule creates no routes and does
not by itself authorize GET Call.

Use `id` for current state or `id@rev` for an exact pin. Decode the query
value exactly once under [§3.1](#s3-1), using [form decoding](#s5-2)
for GET Call, then split at the first `@`.
Bind the part before it, or the whole value if absent, as `id`. Omit
`scope`. Without a separator omit `rev`. Otherwise preserve the entire
suffix as the opaque `rev`, including any further `@`. Never decode
either part again or discard a pin.

Validate the ID under [§1.1](#s1-1) and enforce the declared reference
constraints. Reject invalid IDs, client-local `//remote/` prefixes and
missing required pins or disallowed pins before dispatch with 400
`invalid-parameter`.

For example, given two reference parameters and a string parameter,
`?source=issues/42@r7&target=issues%2F17&label=a%40b` binds the following
arguments.

```json
{
  "source": { "id": "issues/42", "rev": "r7" },
  "target": { "id": "issues/17" },
  "label": "a@b"
}
```

For a reference, `target=x%2F%252D%40r%40a` binds
`{"id":"x/%2D","rev":"r@a"}`. JSON requests continue to use structured
references. For [intrinsic Show](#s4-2), keep the ID in the path and
supply the pin separately as `revision`, as in `GET /issues/42?revision=r7`.
Both `GET /issues/42@r7` and `GET /issues/42%40r7` fail with 400
`invalid-parameter` under [§3.1](#s3-1).

## 2  State and transactions <a id="s2"></a>

A revision identifies one immutable state of one resource. A transaction
identifies one commit and can cover several resources. An invocation
can cause zero, one or several commits. See [transaction boundaries](#s5-7).

### 2.1  State and revisions <a id="s2-1"></a>

On a versioned scope each committed state change creates a new revision
of that ID. A no-op leaves the revision unchanged. Compare revision
tokens for equality only. A revision identifies immutable stored state.
Computed values can vary independently and do not themselves mint
revisions. A response validator covers the actual selected representation.

##### Requirements

###### [rev-opaque] Compare revisions for equality

A client MUST treat a revision as an opaque token scoped to its resource. Numeric order, lexical order and log position convey no revision ordering.

###### [rev-changes-with-state] Keep each stored revision immutable

Every committed change to stored state in a versioned scope MUST mint a new revision. A no-op preserves the existing token. A service MUST NOT assign different stored state to a previously issued pin.

### 2.2  Pinned and unpinned references <a id="s2-2"></a>

A pin contains a non-null `rev`. An unpinned reference resolves current
state at the time of the read. An unpinned reference and an expected
revision can be separate arguments to a write operation.

| Read | Result |
|---|---|
| `GET /issues/42` | Current live representation |
| `GET /issues/42?revision=r7` | The retained revision for this ID, even after a later update |
| `GET /issues/42/-/revisions` | The retained history if advertised |

##### Requirements

###### [pin-resolution] Honor a pin

A service MUST resolve a pin to the exact retained revision of the named ID or fail. It MUST NOT fall back to the current head. A versioned scope supports pinned reads independently of history enumeration.
There is no minimum retention period. For an authorized read, use 404
`resource-not-found` for both unknown and no longer retained pins. A
retained tombstone pin remains readable. Expiry of a continuation is
a different condition.

### 2.3  Storage classes and resource lifetime <a id="s2-3"></a>

A versioned scope has permanent IDs. Deletion creates a tombstone
with `retired: true` and `body: null`. An unpinned read of the retired ID
returns 410 `resource-retired` where disclosure permits. Retirement does
not imply loss of retained revisions or propagation of erasure.
A pin to the tombstone reads that untyped revision. A pin
to an earlier retained state continues to work. Revival, where permitted, continues the same identity. A different resource cannot
inherit the ID. An unknown ID or unavailable revision returns 404.

Unversioned scopes mint no stored revisions and offer no historical
reads. They can advertise reusable IDs. A service-computed resource such
as an installed operation descriptor can expose a validator without creating a
pinnable revision. Durable state participates in backup. Ephemeral state
has a bounded lifetime. Intrinsic resources describe service-computed state
and do not enter stored history or the durable change log.

##### Requirements

###### [rep-tombstone-untyped] Keep retirement addressable

Retiring a versioned resource MUST produce a pinnable tombstone with `retired: true` and a null body. Return it as an untyped Resource. A current read of a retired permanent ID fails with 410.

###### [storage-persistence] Separate persistence from versioning

A service MUST include durable state in a complete backup and exclude ephemeral and intrinsic state. An absent storage class on stored state means durable. Service-computed validators do not confer revision history.

### 2.4  Metadata and provenance <a id="s2-4"></a>

Stored-state provenance records principals, inception, commit time and,
when available, the previous revision, message and metadata. Inception
describes the start of the current period of existence. An ordinary
update preserves it. A caller can supply attestations, a message and
metadata in the request body. Only the service records authenticated
identity and commit facts.

Metadata is an open object. A principal’s roles describe participation in a change and confer no permission.

##### Requirements

###### [provenance-authority] Separate assertions from authenticated facts

When [`scope.provenance`](#s7-2) is true, the service MUST record
provenance for each committed stored state, including unversioned writes.
Return it on authorized whole representations. The top-level
`provenance.principals`, `committedAt`, `message` and `metadata` describe
the write that produced that state. An anonymous write with no participant
evidence has an empty principals array. Only the service may assign
commit time, previous revision and authenticated principal evidence.
Unversioned stores MUST NOT invent revisions or predecessor tokens.

On creation, also record those facts in `provenance.creation`. On ordinary
edits preserve that evidence and `inception` independently of the latest
write. On revival record fresh creation evidence for the new period, even
when the identity retains its original `createdAt`. Earlier revisions
retain their own provenance. Do not infer a creator from inception alone,
a later editor or an importing principal. Omit unavailable legacy evidence
rather than inventing attribution or timestamps.

When `scope.provenance` is false, omit unavailable provenance and any
values that depend on it. This does not authorize dropping stored domain
fields or bypassing the [restore rules](#s6-3).

## 3  The HTTP binding <a id="s3"></a>

The rules in this chapter apply to every intrinsic. A successful GET
returns 200 with the selected representation unless a conditional read
returns 304. Each route below adds its own parameters and failure cases.

### 3.1  URL space and the action fence <a id="s3-1"></a>

###### [http-target] Resolve the mounted request target

Reserve the case-sensitive `bdp-` query prefix for Protocol controls.
Reject unknown controls with 400 `invalid-parameter`. Intrinsic arguments
retain their own names. Neither `format` nor `pageSize` is a control.

A bare `-` segment on the raw path separates a target from an intrinsic.
An empty left side addresses the scope. Match the fence before decoding
segments. Preserve the scope prefix when constructing a URL.
A scope hosted at
`https://example.org/stores/a/` lists at `https://example.org/stores/a/-/list`.

The reserved `sys/` prefix holds system resources, including installed
descriptors and aliases. The `bdp/` prefix is available for ordinary
resource IDs. For example, `GET /bdp/notes` uses Show. Services MAY
continue to advertise existing artifact URLs through discovery.
An intrinsic has no resource ID, writable body or independent revision history.

Reject unknown actions with 404. An unsupported method on an existing endpoint returns 405 with an accurate, nonempty `Allow`. Decode a query parameter exactly once. Reject malformed or repeated scalar controls with 400.

On intrinsic reads split the raw query at `&` and each pair at its first
`=` before percent-decoding both components as UTF-8. A raw `+` is a
literal plus, as is `%2B`. Use `%20` for a space. Thus `revision=r+1`
and `revision=r%2B1` select the same token. Only GET Call uses the form
rule for plus. Check duplicates after decoding. Reject invalid escapes,
invalid UTF-8 and parameters outside a route's closed vocabulary with
400 `invalid-parameter`, including `debug=1`. Follow opaque continuations
as issued without interpreting private parameters as new client controls.

##### Requirements

###### [url-action-fence] Distinguish IDs from actions

A service MUST NOT treat an ID as a Protocol action or artifact solely
because it begins with `bdp/`. Preserve the scope prefix. Recognize
actions only at the raw fence, then decode each target segment once.
At the first trusted ingress, split the original path on literal slashes
before normalization. Reject empty target segments, decoded `.`, `..`
or `-` segments (including `%2D` or `%2d`) and any target segment
containing `@` or a slash after decoding (including `%40`, `%2F` and
`%2f`). Return 400
`invalid-parameter` before dispatch. Never rematch the decoded path.
Intermediaries MUST preserve this distinction or reject the request
before normalization.

For example, `GET /stores/a/%2D/list` cannot invoke List.
`POST /stores/a/op/%252D/-/call` addresses the literal ID `op/%2D` in
that mount. Percent signs in ID data do not introduce another escape.

### 3.2  Media types and content negotiation <a id="s3-2"></a>

| Format | Media type | Use |
|---|---|---|
| `json` | `application/json` | A single document |
| `markdown` | `text/markdown` | Discovery pages, projected resources and finite Call successes |
| `page` | `application/json;bdp=page` | One bounded [Page](#pages) document |
| `jsonl` | `application/jsonl` | One JSON value per line |
| `sse` | `text/event-stream` | One JSON value in each dispatched event |
| Problem | `application/problem+json` | A refusal outside an invocation |

For identical media ranges with the same matching parameters use the
highest supplied quality regardless of order. A more specific exclusion
still overrides a wildcard.

When `Accept` is present, use the most specific matching media range to determine each offer’s
quality. Exclude zero-quality offers. Choose the highest remaining
quality, breaking ties in offered order. On initial requests with
equal quality prefer an explicitly requested machine Page over the
unpaged offers and Markdown. This preference requires an explicit
`application/json;bdp=page` range at that quality. If no offered format is acceptable, return 406.
Treat Page and whole JSON as distinct offers. On an initial request,
only an explicit Page range selects machine paging by Accept. Plain
JSON and wildcards alone never opt in. Honor a more specific `q=0`
exclusion. Use the route default only when `Accept` is absent. For the root, Capabilities, Types, Operations, intrinsic List and intrinsic Show,
prefer Markdown on equal positive quality, then JSON, then JSONL where offered.
A browser navigation header that matches both through the same wildcard
therefore selects Markdown. Do not infer the format from User-Agent.
For other routes a missing `Accept` selects the first offer unless the
route defines a different default. A POST with missing or
unsupported request media fails with 415. Negotiate before dispatch.

##### Requirements

###### [browser-format] Choose a GET representation by URL

For GETs a single `bdp-format` query parameter selects the response in
place of `Accept`, including when a browser supplies its own preferences.
Use the exact lowercase names from the table above. A repeated or empty
parameter gives 400 `invalid-parameter`. An unknown or unavailable
format gives 406. This includes `bdp-format=jsonl` and `bdp-format=sse` on a
page. Reject `bdp-format` on POST with 400. Without the parameter apply
normal media negotiation. Error responses retain their usual encodings.
The common control applies even where a GET has no route parameters.

For the public root use [the descriptor projection](#discovery-overview).
For other discovery Markdown, put the complete authorized JSON value in
front matter using [JSON or YAML rules](#markdown-projection).
Keep the discovery structure inline. Preserve structure,
order of arrays, scalar types, false, null and empty values. Never
include hidden or unselected fields. The overview remains a discovery
document. Its links work under the public mount. Read structured data
from the front matter, never by scraping headings, summaries or links.
For index and capability illustrations showing only the rendered
section, the same front matter requirement applies.

###### [markdown-projection] Render the visible body <a id="markdown-projection"></a>

Apply the schema for the requested revision. Authorize and select
properties before rendering. Omit absent or hidden fields throughout,
including headings, labels and links. Selectors never grant access.
Do not fetch missing fields. Projection never changes the typed value.

For HTTP Markdown preserve the entire authorized, selected JSON value.
Use front matter between two lines consisting of `---`. The closing
delimiter ends in LF. Readers MUST accept JSON and both flow and
block YAML under the [Model YAML 1.2 Core profile](packages/model/distribution.lumen.md#package-yaml-preserve-json-values-in-yaml).
Writers MUST support at least one form and SHOULD support block YAML.
Writers MUST use line breaks for readability. Place each top-level
mapping entry on its own line and put the outer braces of a nonempty
JSON object on separate lines. Readers MUST also accept compact input.
Preserve structure, references, array order, empty containers, scalar
types, nulls and exact numbers. Quote ambiguous strings and keys.
Reject tags, anchors, aliases, non-string keys and duplicate decoded
keys at every depth. Refuse lossy numeric conversion. Plain `no` is
text. Write it as `"no"` for interoperability.

For the public root descriptor use [verbatim body extraction](#markdown-body-property)
on `about` when present. Without it return only front matter. For
other discovery responses, Pages and collections keep the JSON value inline,
including all nested strings and envelopes. For a successful Call project
its value. Use the declared result shape to distinguish a single resource
representation from a single ordinary record. Never guess from property
names. Keep other values inline.

**Single resource.** Apply the same mapping to installed and ad hoc
resources, including selected and pinned reads. Read a nested `$bdp` mapping
as envelope information and projection controls. Only `type` and `$bdp`
are reserved at the top level.

- Keep the selected resource type in `type`. Put every other selected
  envelope field except `body` under `$bdp` using its original name.
  Preserve `$bdp.id` as a complete ResourceId, including any scope and
  revision. Keep provenance and metadata structured when present.
- Lift direct properties of an object body into front matter. A top-level
  `metadata`, `id` or `provenance` is therefore body data. Put body keys
  named `type` or `$bdp` verbatim in `$bdp.fields`. Reject other entries in
  that escape mapping. For instance, a body containing `{"type":"bug"}`
  contributes `fields: {type: bug}` inside `$bdp`.
- For a non-object body use `$bdp.body` with the literal value, including
  null. For a body excluded by selection use `$bdp.bodyOmitted: true`.
  Without either, reconstruct an object, even when empty. Reject
  contradictory forms, including object properties alongside either
  control. A tombstone has no extraction or rendered summary.
- For an ad hoc resource keep all selected data inline. Never infer a title
  or body selector. Return only front matter without a heading or summary.

**Single ordinary record.** Keep its properties at the top level.
Apply the same two-key escape through `$bdp.fields` and the same
extraction rule. Omit an empty control mapping. A projection is a
read view and grants no authority to write fields or assert provenance.

###### [markdown-body-property] Extract one verbatim body <a id="markdown-body-property"></a>

For a single record or resource with a designated visible string body,
move that string out of the structured data. Put its original direct
property name in `$bdp.bodyProperty`. Treat it as one literal key,
using the same NameSegment rule as the declared selector. A tilde
is literal. Reject a slash and never URL-decode the key. Preserve
arbitrary dictionary keys in structured data. Keep the title inline. Write the string
verbatim immediately after the closing delimiter's LF. Preserve leading
and trailing whitespace, line endings and later delimiters. Add no
heading, link or trailing LF. Extract even an empty string. Omit the
marker for a missing, excluded or null property. Preserve selected nulls.

On read restore the entire remaining document text at that key in
the reconstructed record or object body. Reject non-string markers,
duplicate destinations (including escaped properties) and overwrites.
Without this marker all data is in front matter. Never infer data from
the rendered section.

**Extension point.** Reserve `$bdp.projection` for additional projections
which MAY be specified independently of a BDP version change. Baseline
writers MUST omit it. Each future projection must define a distinct
identifier in `$bdp.projection` and explicit selection. A service MUST retain the baseline
offer and MUST NOT select an extension without explicit opt-in.
Absent `Accept`, wildcards, ordinary `text/markdown` and
`bdp-format=markdown` alone never opt in. Readers MAY display an unknown
projection as text but MUST NOT decode or import it as a baseline value.
No additional projection is defined here.

For a record with presentation metadata and no extracted body,
unless it is a tombstone, render a useful summary using
the visible title and `show` fields. Escape inline punctuation and
collapse line breaks in headings. Presentation choices never discard
selected data from the structured value.

For an array or finite sequence, emit one Markdown bullet per item in
order, preserving duplicates. An empty collection yields no bullets.
Render a record's selected `list` fields in order, separated by ` · `.
Render its title as plain inline text, linked to the mounted resource
when the item has representation identity. Other fields use `name: value`.
A plain record has no implicit link. Use `{}` for an empty visible row.
Use the same compact list view recursively for nested inline records.
In the rendered section a scalar uses its JSON spelling
except that strings render as escaped text.

Render visible typed `ref<T>` values in generated prose as Markdown links,
including in nested collections. Leave verbatim bodies untouched. Use the
visible ID as label and the Protocol read address as destination, preserving
scope, mount and revision. Encode URL components and escape link labels.
Use a web URI directly only for safe HTTP(S) destinations. Render unsafe
destinations as literal text. The default renderer
MUST NOT dereference a link to discover a title. A service may supplement
the label only under the [Protocol presentation rule](#service-ref-title).

### 3.3  JSON and JSON Lines <a id="s3-3"></a>

Encode JSON in UTF-8. Preserve exact scalar values. Use an object’s
`kind` member for a tagged union. Distinguish an omitted property from
an explicit null. A JSON collection is an array, empty as `[]`.

Each JSONL item occupies a single line and ends in LF. A reader can
deliver an item as soon as the LF arrives. A blank line is invalid.
An empty collection has zero lines. The [terminal error](#s5-5) also ends in LF. Use explicit HTTP
completion framing such as a content length, complete chunked transfer
or an end-of-stream signal. A connection close alone cannot establish
successful completion.

### 3.4  Server-sent events <a id="s3-4"></a>

Send UTF-8 event fields, ending each event with a blank line. Parse the
combined data fields of one event as one JSON value. Comment lines can
keep a connection alive without contributing a value. An incomplete
event is never an item. Change events have resumable IDs. Invocation
events use ordinary messages and a terminal error event named `failure` and have no implicit reconnect.

### 3.5  Request and response headers <a id="s3-5"></a>

| Header | Direction | Meaning |
|---|---|---|
| `Accept` | Request | Preferences for successful responses |
| `BDP-Version` | Both | Exact requested or selected Protocol version |
| `Content-Type` | Both | Actual body encoding |
| `BDP-Meta-*` | Both | One declared scalar value per field |
| `BDP-Call-Id`, `BDP-Cause` | Response | Correlation for a [GET Call Outcome](#s5-4) |
| `BDP-Request-Metadata` | GET or raw Import request | One JSON object for undeclared request keys |
| `Authorization` | Request | Credentials for this service |
| `If-None-Match`, `ETag` | Request, response | Conditional read and validator |
| `Last-Event-ID` | Request | Resume a change subscription at an epoch and ordinal |
| `BDP-Change-Epoch` | Response | Epoch of a successful Changes read, including an empty one |
| `Link` | Response | Service root on resource reads (`rel="service"`), next history window (`rel="next"`) |
| `Vary` | Response | Request headers affecting the representation |
| `Cache-Control` | Response | Reuse policy |
| `Retry-After` | Response | Suggested delay where retry is permitted |
| `BDP-Import-Key` | Request | Retry identity of the initial segmented import POST |

Send `Vary: Accept` on negotiated responses. Include all other
representation-selecting request headers in `Vary`, even when the request
omits the field. Provenance travels in documents.

##### Requirements

###### [http-metadata-fields] Carry service metadata on reads and invocations

Use the [Core declarations](packages/core/wire.lumen.md#capabilities)
from the addressed service. On every GET, including discovery, send each
explicitly supplied declared value as `BDP-Meta-` followed by its declared
name. For example, `BDP-Meta-workspaceId: "engineering"` carries a string.
Map field names case-insensitively back to the exact declared key. Encode
each value as one ASCII JSON scalar, escaping non-ASCII characters in
strings with JSON Unicode escapes. Never join values with commas.

For a GET with undeclared request keys, send them together in exactly
one `BDP-Request-Metadata` field. Its value MUST be one ASCII JSON
object. Escape non-ASCII characters in keys and values using JSON
Unicode escapes. Preserve decoded key spelling, nested values and
explicit nulls. Omit the field when there are no undeclared keys.
Declarations are optional. With no request declarations all supplied
keys use this field.

For example, given only a `workspaceId` declaration, a mixed GET
can carry both fields.

```http
BDP-Meta-workspaceId: "engineering"
BDP-Request-Metadata: {"track":{"tags":["\u03c0",null]},"dry":false}
```

Reject a repeated field, malformed or non-object value, duplicate
object keys at any depth after JSON escape decoding, reserved names
or a top-level key exactly matching a request declaration. Reject
that key even if the scalar field is absent or the values agree.
Compare JSON names case-sensitively. Only HTTP field names use
case-insensitive matching. Core's reserved names still apply.
Use a bare 400 `invalid-parameter` before executing the read.
Combine the two sets of keys without overwriting either. Include
`BDP-Request-Metadata` in `Vary` whenever it can select a representation,
including on responses to GETs that omit it.

The origin MUST reject an unknown `BDP-Meta-*` field with 400
`invalid-parameter`. A generic cache can serve a hit before this check
because it need not interpret the prefix. Include every header that can
affect the selected response in `Vary`. Prevent shared reuse whenever
selection cannot be expressed safely.

Apply the same request defaults and checks on GET as on POST Call, with one
exception for bootstrap. On `GET /`, `GET /-/capabilities`,
`GET /-/types` and `GET /-/operations`, apply defaults and validate
supplied values, but waive missing required request metadata. The
exception applies whether the client is discovering flags or the user
requested the inventory directly. It does not bypass authorization or change visibility.
Individual descriptor GETs and Calls retain normal requiredness.
On successful GETs carrying a representation, return declared reply
values using the same encoding and enforce reply requiredness. This
does not change the representation body. Expose these response fields
and allow request fields for permitted browser origins under [§3.9](#s3-9).

During bootstrap validate the negotiated version and the selected
descriptor shape first. Its public version, scope, links and login offers
remain usable before metadata declarations are available. Hold any root
reply metadata untrusted. A protected Capabilities read can return a bare
401 challenge without successful reply fields. After trusted login check
the successful Capabilities response against its own declarations, then
check the pending root fields against those declarations for the same
mount and version. Check required fields, multiplicity and declared types
before using any values. On failure stop dependent processing. If the
declarations remain unavailable report metadata as unverified. Do not
forward pending fields or infer successful protected discovery.

On raw Import POSTs use the same request fields and validation as a
non-bootstrap GET. Send declared values in `BDP-Meta-*` and undeclared
keys together in `BDP-Request-Metadata`. Apply request defaults, types
and requiredness. A client unable to carry all supplied metadata MUST
refuse locally. The service MUST reject invalid metadata with a bare
400 `invalid-parameter` before accepting records, reserving a key,
consuming a position or returning a saved response. See [Import](#s6-3).

On POST Call, send the complete supplied metadata in the Request and
mirror explicitly supplied declared values in `BDP-Meta-*` fields.
Keep undeclared POST Call metadata in the Request only. Reject
`BDP-Request-Metadata` on a POST Call with a bare 400 `invalid-parameter`
before dispatch.
Services MUST accept body-only clients. A mirror MUST have a corresponding
body value and agree by decoded JSON type and value. Reject unknown,
malformed, duplicated or conflicting metadata fields with a bare
400 `invalid-parameter` before executing the read or dispatching the Call.
Reject duplicate JSON metadata keys after escape decoding. A client
MUST refuse a read if it cannot carry all supplied metadata.
Use the bootstrap reads above to discover
flags without forwarding user values. When a discovery read is itself
the user's target, send the explicitly supplied values on that read.
When a Call returns a Reply, keep reply metadata in that Reply,
including the terminal Reply when headers have already been sent.
On **every successful Page**, including the initial GET or POST Call and each
continuation GET, services MUST send declared reply values using the GET
response fields above. Clients MUST check requiredness, uniqueness and
the declared scalar type before accepting the page. This applies to JSON
and Markdown, including empty and final pages. Never add metadata to
`items` or the Page object. On a GET Call returning a whole Outcome, enforce the same declared
reply fields in headers even on failure, fault or cancellation. A terminal
stream Reply still carries its own metadata. A bare Problem has none.

Never transmit service values to an unrelated scope or reuse them for
another account. Metadata cannot replace credentials. Respect HTTP field
size limits and fail rather than truncate or silently drop a value.

###### [http-output-mode] Bind the standard preference to Accept

GET has no Request body. For POST Calls, `Request.outputFormat` optionally
selects a response format independent of transport. Mirror that choice
in HTTP `Accept`. An absent header or a lone `*/*` adds no constraint.
For any other mirror the requested offer must be acceptable at
positive quality. For Page require the explicit media parameter.
Reject contradicting choices with 400 `invalid-parameter` before dispatch.
When the field is absent, negotiate normally. Keep the preference out
of arguments, metadata and the logical idempotency comparison.
Reject reserved `outputMode` metadata and its header mirror with
400 `invalid-parameter`. An explicit CLI output mode requests exactly
one [media type](#s3-2). Negotiate before dispatch and return 406
if no offer is acceptable. A preference cannot add an offer.

### 3.6  Status codes and problems <a id="s3-6"></a>

Outside a dispatched call, faults use `application/problem+json`.
A Problem carries `type`, `title`, `status`, `code` and `retry`. Optional
`detail` and `instance` describe the occurrence. A client branches on
the stable code. The retry hint does not override invocation safety.

A service MUST use the status and retry hint for the Problem code
below. The sole alternative hint is `after-delay` for protected
pending recovery under [§5.8](#s5-8). On 405, list the supported methods in a nonempty `Allow` field.

| Problem.code | HTTP | retry | Condition |
|---|---:|---|---|
| malformed-request | 400 | never | Invalid framing or Request envelope, including malformed parent links |
| invalid-parameter | 400 | never | Invalid arguments, selection, field encoding or combination of controls |
| validation-failed | 400 | never | The proposed value violates its contract |
| unauthenticated | 401 | after-state-change | Required credentials absent or invalid. Include a challenge |
| forbidden | 403 | after-state-change | Access refused where disclosure is allowed |
| resource-not-found | 404 | after-state-change | Unknown or concealed resource, unavailable pin, unknown action or absent Call endpoint |
| method-not-allowed | 405 | never | Existing endpoint, wrong HTTP method. Include nonempty Allow |
| not-acceptable | 406 | never | No acceptable offered response format |
| unsupported-version | 406 | never | The requested BDP version is unavailable |
| identity-taken | 409 | after-state-change | Identity already occupied |
| referential-integrity | 409 | after-state-change | Retained relationships prevent the change |
| resource-retired | 410 | after-state-change | Permanent ID retired. Revival may be permitted |
| cursor-expired | 410 | never | The supplied continuation cannot be resumed. Reestablish a baseline |
| revision-mismatch | 412 | after-state-change | Observed revision no longer matches. Reread before deciding |
| precondition-failed | 412 | after-state-change | Another supplied guard failed |
| request-too-large | 413 | never | Submitted content exceeds the accepted size |
| unsupported-media-type | 415 | never | Missing or unsupported request content type |
| limit-exceeded | 422 | never | A valid operation exceeds a work or result bound. Narrow the work |
| rate-limited | 429 | after-delay | Temporary quota exhausted |
| capability-not-supported | 501 | never | Recognized optional route or independently advertised facility unavailable |
| upstream-failure | 502 | never | Upstream failure without a safe more specific mapping |
| temporarily-unavailable | 503 | after-delay | No execution began for the logical request. Absence of effects is established |
| outcome-unknown | 503 | never | Commitment is uncertain. Only protected pending recovery can permit after-delay |
| committed-result-unavailable | 503 | never | At least one effect committed but its complete result cannot be recovered |

An individual code selects one status. Several codes can share a status. No client can infer a code, dispatch or commit solely from a status. A proxy-generated 503 without a valid BDP response is not evidence that work did not run.

A retry hint concerns the unchanged request. `never` means do not automatically resubmit. `after-state-change` requires new evidence or changed conditions. `after-delay` requires waiting and honoring any Retry-After. These hints never grant permission to relax a guard, rotate an idempotency key or repeat an uncertain write. For a non-idempotent Call a client SHOULD supply an idempotency key when supported and persist it before the first attempt. Without one, loss of settlement can require application-specific reconciliation, and reissuing can duplicate effects. Never drop a refused key automatically. Use the original key and logical input for a protected retry within the accepted window.

A dispatched domain failure uses 409 with an Outcome as defined in [§5.4](#s5-4). For the three Call recovery cases that use 503, see [§5.8](#s5-8). A status alone cannot establish whether invocation occurred.

##### Requirements

###### [problem-response] Identify a refusal

A service MUST return a Problem for a failed intrinsic before dispatch. Its status MUST equal the HTTP status. Use the stable URI `tag:bdp.dev,2026:problem/<code>` for each protocol code. An intermediary error or invalid response cannot stand in for a Reply.
A dispatched fault carries the mapped Problem in its Outcome. Once a
stream has started the HTTP status stays 200. Carry the mapped Problem
status in the terminal fault. A declared failure preserves the original
typed `error` and has no Protocol Problem code.

Where HEAD is supported, include it in `Allow` and apply GET access,
negotiation and conditional checks. Send no body, even for failures.
Do not consume a continuation, dispatch a Call or start a subscription
to answer HEAD. If answering HEAD would require Call dispatch, omit support for HEAD
there and return 405. A status without a body cannot establish a Problem code.

### 3.7  Validators and caching <a id="s3-7"></a>

Discovery, point reads and finite collections can use validators.
A current-state validator must change when the selected representation
changes. A pin fixes stored state, but caller visibility, computed
properties and representation format can still affect the response.
Do not serve one caller's private result to another. A client that
needs current state after a write revalidates the unpinned read. An
operation POST does not invalidate unrelated cached URLs automatically.

##### Requirements

###### [http-reuse] Reuse only authorized successes

Send `Cache-Control: no-store` for POST, refusals and unsuccessful
outcomes, including HTTP 200 cancellation. Also use `no-store` for
Changes, expiring history windows, all Pages and streams whose final
success cannot be known when sending headers. Only successful
GET representations qualify for reuse. A safe declaration grants no
sharing rights. Never derive reuse policy from idempotence, keyed retry
support or a journaled result. HTTP reuse cannot replace a retry record.

Service policy determines validators, freshness and sharing. Permit
shared reuse only if the entire representation and every returned header
(including metadata and correlation) may be disclosed to that audience.
Vary on all selecting headers, including version, preferences and relevant
metadata even when absent. When isolation cannot be assured, send `no-store`. Bound
public reuse, including stale serving, by the permitted disclosure
window. If access must be revocable immediately, require revalidation
on every reuse or guarantee invalidation before the change takes effect.
Require revalidation or set bounded freshness on rebindable URLs.
Account for changes without writes. For scheduled publication require
revalidation by the next visibility transition and prohibit stale reuse
across it. A client can request revalidation with `Cache-Control: no-cache`.

For protected or personalized discovery a service MUST prohibit shared
caching. Send `Cache-Control: private, no-cache` to permit private storage
with revalidation on every reuse, or `Cache-Control: private, no-store`
to prohibit storage. For other protected reads use the same choices
unless the service explicitly permits private reuse for a bounded
freshness lifetime. Stricter route requirements still apply.

A cache MUST isolate protected observations by mount, account and
representation selection. Never reuse a prior observation across a
change of authorization context. A pin fixes stored state only. An ETag
grants no storage permission. Before evaluating a conditional request,
recheck access and select the current representation. If access is
denied, return the applicable refusal without a protected validator,
even when the supplied validator matches.

Validate the method, binding, arguments, metadata and negotiated offer
before applying HTTP preconditions. A validator must cover the selected
authorized representation, including the effective operation binding,
defaults and relevant dependencies. Scope validators to the authorized
audience and compatible response fields. Equal bodies alone cannot
justify reuse across principals, visibility or metadata changes. Do not
validate a stored observation whose correlation or metadata can no
longer be returned. A matching `If-None-Match` on a
GET that would return a successful representation yields a bodyless 304
with the applicable validator, variation and cache policy. Never substitute
304 for denial, a refusal or unsuccessful settlement. Establish current
success before validating, re-evaluating if necessary. A status of 200
alone is insufficient. For open or provisional streams whose success
is unknown until completion, offer no validators and
refuse conditional reads (`If-None-Match`, including `*`) with 400
`invalid-parameter` before dispatch. A connection opening successfully
cannot establish a completed observation.

A fresh cache hit reuses the original correlation and reply metadata
without invoking the operation or issuing a receipt. The origin may
execute to validate. On 304 omit `BDP-Call-Id`, `BDP-Cause` and reply
metadata fields, even after re-evaluation. Reused IDs identify the
original observation. Never infer a new parent link from a hit. Use the stored body and
its matching headers together. Without a matching stored observation a
304 supplies no result. A fresh whole JSON GET Call settlement carries
its own correlation, even for equal values.

###### [validator-observation] Revalidate one observation

On an unversioned scope a client MAY revalidate a whole point read
with its ETag. Keep the same URL, authorization context and representation
selection. A 304 reuses that observation. Without a validator, read again
and compare the synchronized values. A validator change alone does not
prove that a writable field changed. Neither an ETag nor a timestamp
is a revision pin or an atomic write guard.

### 3.8  Authentication and authorization <a id="s3-8"></a>

Authenticate the caller at the scope boundary. A request without
required credentials receives 401 and a challenge. Refuse unauthorized
access with 403 or conceal an inaccessible resource with 404. Check
permission again on each continuation.

A service MAY parse the route, select the scope and look up a target
internally to determine the applicable policy before authentication.
Enforce authentication and disclosure policy before revealing protected
target existence, retirement, allowed methods, operation-specific
diagnostics or a saved result. Under the same protected policy, missing
or invalid required credentials MUST yield the same challenge for
existing, absent and retired targets. This includes information in
headers and redirects. Target-independent framing errors and public
cross-origin preflight may be handled earlier. Authorize before dispatch.

Do not disclose hidden resources
through counts, descriptors or event payloads. For [Export](#s6-2), require
permission to back up the entire durable scope in the requested mode.
A caller allowed to read only published posts can list those posts
but MUST be refused an export when drafts are hidden from that caller.
This applies equally to anonymous and authenticated callers.

For otherwise equivalent requests, a difference in concealed state MUST
NOT change the caller's observable result except for the following
limited disclosures. Apply the same limits to status, headers, redirects,
response bodies, stream records and replay. Reauthorize before returning
a saved result. An access refusal under these rules MUST NOT change
resources, revisions or the resource change log.

- Changes positions may be sparse ([§4.5](#s4-5)). Never
  disclose hidden events or report a hidden count.
- Permission to request an exact ID allows the caller to learn whether
  it is available for allocation. A collision reveals nothing else.
- A restriction may prevent deletion. Report the same conflict whether
  the restricting relationship is visible or concealed. Never indicate
  that a blocker is hidden. A cascade that cannot be fully disclosed and
  performed requires a generic access refusal before any set information.

### 3.9  Cross-origin access <a id="s3-9"></a>

For cross-origin clients, explicitly allow the request headers a supported
read needs and expose response headers a reader needs for continuation.
An origin policy cannot confer permission to read or invoke a resource.

For allowed browser origins, answer preflight for the supported methods and necessary headers, including `BDP-Import-Key` for segmented import. Expose every response header specified by this protocol when present,
including on errors. In particular, expose `BDP-Call-Id`, `BDP-Cause`, `Link`, `ETag`, `Allow`,
`Cache-Control`, `Vary`, `Retry-After`, `WWW-Authenticate` and advertised metadata fields.
Allow `If-None-Match`, `Cache-Control`, `BDP-Request-Metadata` and declared request fields on preflight
for GETs from permitted origins. Permit `BDP-Version` and `Authorization` on preflight for supported authenticated reads and
Calls. The exposure rule requires no new header on the underlying response. Include `Origin` in `Vary` when the allowed origin varies. Never pair credentialed access with a wildcard origin.

## 4  Read intrinsics <a id="s4"></a>

For Revisions and Changes, `after` excludes the supplied position and
a supplied `limit` must be positive. History may clamp to its advertised
maximum. Reject malformed controls with 400. Never silently restart.

| Read | Value of `after` | What stays fixed |
|---|---|---|
| List | Unsupported. Follow Page `next` | Selected result and order |
| Revisions | Opaque cursor from the next link | History of one ID at the opening read |
| Changes | Decimal ordinal within an epoch | Position in one continuous scope log |

All reads use the shared [HTTP rules](#s3). An array on a streaming route describes item order and type without requiring the service to buffer the body.

### 4.1  Discovery · `GET /` <a id="s4-1"></a>

Start at the public scope URL. After selecting a supported contract,
resolve `-/capabilities` relative to the trusted base including its
trailing slash and complete mount path. Request JSON explicitly for
machine discovery. Never infer routes from human prose.
The root is public. Resources, inventories and capabilities may require
authentication. The optional `about` field describes the scope's purpose.
There are no route-specific query parameters.

##### Requirements

###### [discovery-media] Choose the discovery format

For each supported route, serve the following formats under [§3.2](#s3-2).
The last column gives the result for an explicit wildcard alone.

| GET | No `Accept` | `application/json` | `application/jsonl` | `*/*` |
|---|---|---|---|---|
| `/` | Markdown | Descriptor | 406 | Markdown |
| `/-/capabilities` | Markdown | Capabilities | 406 | Markdown |
| `/-/types` | Markdown | Array | Lines | Markdown |
| `/-/operations` | Markdown | Array | Lines | Markdown |
| `/-/list` | Markdown | Array | Lines | Markdown |

All four discovery reads MUST also accept explicit `text/markdown`.
Send `Vary: Accept` on negotiated responses, retaining other variation
fields. Keep validators specific to the selected format and caller view.
Use [§3.3](#s3-3) for JSON and JSONL. The discovery default does not
extend to revisions, changes, export or other collections.

Clients can request JSON explicitly or read the structured Markdown front matter.
For example, a CLI honoring `--output-format json` requests JSON. A supported
`--output-format jsonl` requests JSONL on either index. A client must not
silently replace an explicit format with the Markdown default.

###### [discovery-overview] Describe the service at its public root <a id="discovery-overview"></a>

For a given mount and representation, the root MUST present the same
public discovery data and links regardless of credentials or account.
This applies to JSON, Markdown front matter, rendered prose and HTTP
links. A public link may lead to a protected target. Begin personalized
discovery at those targets.

The optional `about` is semantically opaque Markdown. Apply
[verbatim body extraction](#markdown-body-property)
to this property alone. When present, move it out of front matter,
set `$bdp.bodyProperty` to `about` and write its exact value after
the closing delimiter LF. An empty string has the marker and zero
body bytes. When absent, omit the marker and end at the delimiter LF.
Never prepend a heading, append navigation or change whitespace.
A service providing `about` SHOULD include useful public links in the
value itself. Preserve the same string in JSON. A reader MUST NOT
interpret prose or links as protocol data.

###### [discovery-scope-identity] Separate identity from location

When present, `ServiceDescriptor.scope` identifies the logical scope by
a stable absolute URI. Compare it exactly. The service MUST preserve it
across base URL changes and MUST NOT reuse it for a different dataset.
Omit it if continuity cannot be guaranteed. Use the effective public discovery URL, including the
mount path and trailing slash, as the service base. Follow only trusted
redirects. A legacy descriptor's `base` cannot retarget a client. An identity URI need not be fetchable. This discovery value does
not change the allowed forms of a reference in [§1.1](#s1-1).

An automated client resuming synchronization MUST verify the intended
scope at a trusted endpoint before reusing its ID mappings. A changed
or missing identity requires explicit rebinding. Equal scope IDs alone
do not establish trust, an unchanged caller view or a shared change log.
Keep local references local. Invocation still uses the addressed URL.

###### [discovery-version] Identify the wire contract before use <a id="discovery-version"></a>

For RC8.1.3 the root `ServiceDescriptor.version` MUST be
`0.2.3-rc.8.1.3`. Each incompatible candidate MUST use a distinct SemVer
prerelease. This value identifies the Protocol contract independently
of declaration versions, operation limits and implementation builds.
The earlier `rc8-kernel` and `rc8-core` snapshots retain
`0.2.3-rc.8`. Never infer argument omission or List population rules
across these contracts.

Preserve the names, types and meanings of the discovery floor across
versions. Only `version` is required. `revision` is the optional opaque
revision of the specification implemented by this response. `scope`
is the optional stable identity defined above. `about` is optional
human-readable Markdown. When present, `supportedVersions` lists every
supported version exactly once, including the default and selected
versions, each with a `spec` URL identifying its published text.
Omission advertises only `version`.

A client MAY request its preferred exact version on the first root GET.
Before validating a version-specific closed schema, read `version` and
any advertised versions and specification links, ignoring unfamiliar
fields during this preliminary step only. Never infer compatibility
from the numeric prefix. A client choosing another supported version
MUST request it explicitly on a new root GET. Confirm the selected
version in both the response header and descriptor and validate the
selected contract before using protected routes or sending Calls.
An old peer ignoring the header has not confirmed selection. Validate
legacy responses only under an explicitly supported legacy profile.

On an initial request without `BDP-Version` the service selects its
default. A single `BDP-Version` requests exactly one full version.
Even a single-version service MUST implement this selection. A repeated,
empty or malformed selector returns 400 `invalid-parameter`. An unavailable
version returns a pre-dispatch 406 Problem with `code`
`unsupported-version` and `retry` set to `never`. Preserve the minimum
Problem fields `type`, `title`, `status`, `code` and `retry` across
versions. Never silently substitute a version or redispatch a mutation.

Identify the selected version in the `BDP-Version` response header
whenever a contract was selected. Include `BDP-Version` in `Vary`
alongside other selecting headers. Clients MUST carry their selected
version on subsequent requests. Bind opaque continuations to the
contract that issued them. A bare continuation URL retains that version
even after a default change. A conflicting selector returns 400
`invalid-parameter`. Keep expiry and reauthorization rules unchanged.
Products SHOULD overlap support during transitions. Every advertised
contract MUST be implemented in full.

###### [service-descriptor-root] Start from the scope URL

Every scope MUST serve `GET /` anonymously. Its capabilities
route is `GET /-/capabilities` under the same mount. A public
target returns 200. A protected target challenges missing credentials with 401 and `WWW-Authenticate`.
Recheck authorization for the selected account and apply the protected
discovery [cache rules](#s3-7).
The optional `metadata` object contains public namespaced hints only.
Ignore unknown entries. Never use these hints as credentials or as
authority to send credentials elsewhere.

Use `intrinsics.changes` on Capabilities to discover support for the
change log at `GET /-/changes` under that mount.

A service MAY advertise an OpenAPI description on `GET /` using an HTTP
`Link` header (RFC 8288) with the RFC 8631 `service-desc` relation, for
example `Link: <api.json>; rel="service-desc"; type="application/openapi+json"`.
The service chooses the URL. When offered, the description MUST agree
with the scope’s reflected declarations and their HTTP bindings.

###### [login-discovery] Discover login before protected reads <a id="login-discovery"></a>

A service that authenticates callers MUST advertise guided manual Bearer
provisioning, OAuth device login or both in `authentication.methods` on
the anonymous JSON root. Either method alone suffices. A scope serving
only anonymous callers may omit the field. Advertising login does not
require credentials for every read. Keep the
descriptor identical across accounts. Never publish tokens, client
secrets, account information or executable credential helpers.

A service offering interactive browser sign-in MUST advertise
`authentication.browserLogin` on the anonymous root and link to it
in the descriptor’s authored `about` so that it appears in the Markdown
overview without altering the verbatim projection. Use the same public link for all accounts.
After successful interactive login the service MUST return the browser
to the same scope and mount. The service manages the browser session.
Do not send API credentials to the link or replace the advertised
manual or device methods with this link. Protected API requests still
use the specified challenges and authorization checks.

###### [login-client-methods] Support both acquisition methods

A generic client MUST support both guided manual Bearer provisioning
and OAuth device login. It MAY provide either or both through locally
trusted extensions, including out-of-process helpers. Evaluate the
client with the extensions available in the configuration under test.
It MUST be able to complete login against a service offering only the
manual method and against one offering only the device method, given
the required trusted configuration and user participation. An extension
interface alone is insufficient. The same trust and credential handling
requirements apply regardless of where the method executes.

The client can choose either advertised method on a trusted mount before probing
protected resources. Skip unsupported methods. If a known method is
malformed, reject that advertisement. If no usable method remains,
report that login needs configuration. Never infer a different scheme,
treat a challenge as permission to forward credentials or downgrade an
authenticated request to anonymous on denial.

* `Bearer/manual` offers human provisioning. Show any instructions link
  for user review. If absent, direct the user to ask the service
  administrator for a token. Never supply a service credential to that link.
* `Bearer/oauth-device` identifies a public client for the
  [device grant](https://www.rfc-editor.org/rfc/rfc8628).
  Verify the configured issuer and its
  [authorization server metadata](https://www.rfc-editor.org/rfc/rfc8414)
  before initiating login. Discovery alone does not establish trust in
  the issuer, client registration or intended resource. Require a trusted
  configuration for all three or decline the method.

###### [login-device-binding] Verify registration and the intended service

Before initiating device login, a generic client MUST already be
registered with the issuer under the advertised public client ID.
BDP does not require dynamic registration. The client MUST verify a
trusted binding between that issuer, client ID and the intended HTTPS
service base including its full mount path. Decline device login if
registration or the binding is missing or mismatched. An origin alone
cannot authorize reuse across mounts.

Bind any credential selection to the trusted HTTPS service base including
the full mount path and selected account. Use the
[Bearer authorization header](https://www.rfc-editor.org/rfc/rfc6750#section-2.1)
only for the intended resource. Never place credentials in BDP metadata,
command flags or URLs. Never reuse a grant solely because two mounts share an origin.

#### Example

A request without `Accept` can return the following response. The
last link ends at its closing parenthesis with no trailing LF.

```http
HTTP/1.1 200 OK
Content-Type: text/markdown; charset=utf-8
BDP-Version: 0.2.3-rc.8.1.3
Vary: Origin, Accept, BDP-Version
```

```markdown
---
{
  "version": "0.2.3-rc.8.1.3",
  "scope": "urn:uuid:67c6ab74-805d-46fc-9bbe-1b94de927765",
  "$bdp": {
    "bodyProperty": "about"
  }
}
---
# Gas Town

Issue tracking and project coordination.

- [Capabilities](https://example.org/stores/a/-/capabilities)
- [Types](https://example.org/stores/a/-/types)
- [Operations](https://example.org/stores/a/-/operations)
```

The same request with `Accept: application/json` returns

```json
{
  "version": "0.2.3-rc.8.1.3",
  "scope": "urn:uuid:67c6ab74-805d-46fc-9bbe-1b94de927765",
  "about": "# Gas Town\n\nIssue tracking and project coordination.\n\n- [Capabilities](https://example.org/stores/a/-/capabilities)\n- [Types](https://example.org/stores/a/-/types)\n- [Operations](https://example.org/stores/a/-/operations)"
}
```

### 4.2  Show · `GET /{id}` <a id="s4-2"></a>

Read one resource. The optional `revision` query parameter specifies an
exact revision. For a resource envelope, send `Accept: application/json`.
JSON returns the whole representation unless the client sends `select`,
a percent-encoded JSON [selector](packages/core/core.lumen.md#show).
A client can use the JSON result’s `id` as a reference.
The scope URL and ID identify the resource. Headers and metadata
can affect authorization and presentation but MUST NOT select a
different scope or resource. Give distinct workspaces that can contain
namesakes distinct scope URLs.

##### Requirements

###### [show-media] Negotiate a projected representation

For a successful Show of a current or pinned resource covered by
[Markdown projection](#markdown-projection),
offer `text/markdown` and `application/json`. If the request omits `Accept`, the
service MUST return `text/markdown`. For a present `Accept`, apply
[§3.2](#s3-2). Thus `application/json` requests JSON, `*/*` alone selects
Markdown on a tie, and excluding both offers yields 406.

Show MUST support `include` and `omit`. Expansion is optional. Advertise
it with `intrinsics.show.expand: true` only when available. Absent or
false means unavailable. Reject a malformed selector with 400
`invalid-parameter` and valid unsupported expansion with 501
`capability-not-supported`. Never silently ignore a selector or retry a
refusal with a broader read. An installed operation's limits do not
advertise intrinsic support.

An empty `expand` array requests no expansion and needs no expansion
capability. Interpret controls only in defined projections. Escape a literal
`$bdp` in a projected record through `$bdp.fields`. Leave inline
nested data literal. Only the root's defined marker extracts `about`.
A future root field cannot implicitly select another projection. With `include: []`, a JSON result such as
`{"id":{"id":"notes/7"},"type":"Note"}`
has Markdown front matter equivalent to
`{"type":"Note","$bdp":{"id":{"id":"notes/7"},"bodyOmitted":true}}`
and no invented body. On a Markdown List a
bodyless row without display hints can still link [notes/7](https://example.org/notes/7)
using its ID. Both omitted Accept and `*/*` select Markdown on Show. Use
`?bdp-format=json` to request JSON explicitly in a browser.

Resolve the requested state and enforce visibility. Apply the
[Core selector](packages/core/core.lumen.md#show) before rendering.
Expand authorized local references inline one hop before inclusion
and omission. If an individual target is unavailable or unreadable,
leave its reference in place for selection. This does not relax the
refusal for unsupported expansion. Render the visible properties as
UTF-8 using the installed type’s presentation metadata when available. Without it, preserve the structured
front matter without inferring presentation selectors. A tombstone keeps
its selected retirement fields, including `$bdp.body: null` for a selected
null body, with neither a body marker nor a summary. Rendering
MUST NOT restore excluded properties. Send `Vary: Accept` and keep
validators specific to the selected representation ([§3.7](#s3-7)).

Coverage MUST include ad hoc resources without an installed type,
exact retirement revisions and individual installed descriptors covered
by the projection. Other resources retain their existing offers. [Discovery](#s4-1), Calls and Problem responses
have their own media rules.

For the same projected resource at `GET /issues/42?revision=r7` the following
requests illustrate the selection.

| `Accept` | Response |
|---|---|
| Header absent | 200 `text/markdown` |
| `application/json` | 200 `application/json` with revision `r7` |
| `*/*` | 200 `text/markdown` |
| `text/markdown, application/json;q=0.5` | 200 `text/markdown` |
| `*/*, text/markdown;q=0` | 200 `application/json` |
| `text/html` | 406 |

###### [show-service-link] Find the service from any resource URL

Every 200 response to `GET /{id}` MUST include an HTTP `Link` with
[relation `service`](https://www.iana.org/assignments/link-relations/).
This includes pinned reads, selected representations, installed descriptors
and the separate discovery response to `GET /-/capabilities`. The link MUST resolve against the effective
request URL to the public discovery URL for this resource, with its full
mount prefix and trailing slash. There MUST be exactly one distinct
service target. Other link relations may coexist.

For example, a response to `GET /stores/a/issues/42?revision=r7` includes

```http
Link: </stores/a/>; rel="service"
```

A JSON reader can qualify the returned local ID `issues/42` with the resolved
service URL. Preserve the request's pin when reconstructing the original
reference. A resolved revision on a current read does not pin that request.
The service link conveys location only. It grants no authority to forward
credentials or reuse synchronization state. See [discovery](#s4-1).

###### [show-resolution] Resolve the requested state

Use the path as the ID and `revision` as the optional pin. A stored live resource on a versioned scope MUST include its resolved revision in the JSON envelope. A computed descriptor without retained state MUST NOT invent a pin. The Markdown projection preserves the selected resource envelope in front matter under [§3.2](#markdown-projection). Return 404 for an unknown ID or unavailable revision, 410 for an unpinned retired permanent ID, and 400 for a revision request on an unversioned store.

#### Example

The representation in [§1.2](#s1-2) can be retrieved again with `GET /issues/42?revision=r7` and `Accept: application/json` while retained.

### 4.3  List · `GET /-/list` <a id="s4-3"></a>

List is the mandatory subset of [Core List](packages/core/core.lumen.md#list).
For other sort keys, richer filtering or projection use the installed
operation. Interpret Markdown here as a [Page](#pages).

##### Requirements

###### [list-live] Select current resources once

Every scope MUST implement List. Check enumeration permission even
when individual IDs are readable. Never report denial as an empty result.
Start with visible current non-retired resources. On both intrinsic
List and installed Core List, `includeSystem` defaults to false. Omission
and false exclude exactly those resources whose decoded scope-relative
ID starts with the case-sensitive prefix `sys/`. For example, `sysadmin/x`
and `notes/sys/x` are ordinary IDs. True includes readable system resources
alongside ordinary resources. It grants no access. Neither the resource
type nor the requested representation changes this choice.

Apply [predicates](#list-predicates) to whole authorized representations
in that population. Order all matches together, each once, before the
logical limit, page boundaries and any projection. Use an
implementation-defined deterministic total order by default. Resolve ties
deterministically even with explicit Core sort keys. This selection
applies only to List. Direct Show, discovery indexes, Export and Changes
retain their own scope.

For the same scope, caller, visibility and data, equivalent requests via
either binding MUST yield the same resources in the same order, independent
of format and page size. A client may lower Core List to intrinsic List
only when it preserves all semantics, permissions, effective limits and
requested response features. Honor an explicit route. Never drop an option
or switch routes on refusal.

On `GET /-/list` accept at most one `includeSystem` with decoded value
`true` or `false`. Reject any other spelling, empty value or repeated
control with 400 `invalid-parameter`. The only other query inputs are
`orderById`, `afterId`, `limit`, `type`, `body.FIELD`, `bdp-format` and `bdp-page-size`.

| Browser request | Markdown Page |
|---|---|
| `GET /blog/-/list` or `GET /blog/-/list?includeSystem=false` | Ordinary resources, empty on a system-only service |
| `GET /blog/-/list?includeSystem=true` | Ordinary and system resources in one walk |
| `GET /blog/-/list?type=PackageDefinition` | Ordinary matches only |
| `GET /blog/-/list?type=PackageDefinition&includeSystem=true` | Matching definitions in either namespace |

###### [list-window] Bound the logical result

Apply `limit` after ordering and before any Core projection. Omission or
zero requests all matches. A positive integer requests the first that many
or all if fewer match. Reject `after`, malformed or repeated limits,
negative values and positive requests above this binding's advertised
`maxResultSize` with 400 `invalid-parameter`, even on an empty collection.
This optional positive integer bounds the logical result. If all matches
are requested and exceed it, return 422 `limit-exceeded` before sending
any items or the first Page. Never silently truncate. Read
`intrinsics.list.maxResultSize` for this GET and the installed operation's
own limits for Core List. Neither implies the other. `pages.maxPageSize`
bounds delivery independently.

Every intrinsic List MUST accept `orderById=true` to order by ascending
decoded scope-relative ID string, as in [Core's ID windows](packages/core/core.lumen.md#list).
With this order, an optional `afterId` keeps only IDs strictly greater
than its decoded value before applying the limit. Validate a local ID
without looking it up. Reject a malformed ID, a repeated control, any
other value of `orderById` or `afterId` without this order with
400 `invalid-parameter`. No Core installation is required.

For example, request `GET /blog/-/list?orderById=true&limit=2&bdp-format=page`.
Follow only the supplied Page links to finish this stable window. If its
last ID was `notes/2`, start the next window with
`GET /blog/-/list?orderById=true&afterId=notes%2F2&limit=2&bdp-format=page`.
The boundary need never have existed and still works after deletion.
Repeat until an empty or short window. With unchanged data and permissions
this reaches every matching ID once. Each new window is independently
authorized and evaluated. Changes between windows can cause omissions.
There is no shared snapshot. See the Core example for reconciliation.

If the requested delivery exceeds work or retention
resources, return 422 `limit-exceeded`. Services may bound concurrent
walks and rate-limit new requests (429). A service cannot use a fixed
total count cap to make a tail permanently unreachable.

Return whole representations on this intrinsic. Plain JSON returns one
array, JSONL one representation per line. Empty results give `[]` or
zero lines. Without `bdp-format` or `Accept`, return a Markdown Page
with a positive service-selected size unless supplied. Prefer Markdown
on ties, including `*/*`, independent of user agent. A client wanting
whole JSON should ask for `application/json`.

For example, `GET /blog/-/list?type=Post&limit=8&bdp-page-size=3&bdp-format=page`
can deliver 3, 3 and 2 items. Follow only the returned `next` URLs.
This selects the first eight in default order. Newest first requires
an appropriate sort or a dedicated operation.

### 4.4  Revision history · `GET /{id}/-/revisions` <a id="s4-4"></a>

Return retained resource states for this ID in commit order, oldest
first, including tombstones. A deleted ID still has history. Only
the resource suffix is defined. No global ordering of revisions is
needed for this read.

The response body is an array in JSON or a series of JSONL items. Neither format adds a continuation to the body.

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

A `ChangeEvent` carries an epoch, ordinal and timestamp. Resource events in
one transaction share its commit time and transaction identity. A resource event identifies the
subject and, when versioned, its new revision. Creation carries the
post-image. An update carries the post-image or a declared delta.
Retirement carries the tombstone identity and provenance. A reader unable
to apply a delta can read the pinned state where available. Unsafe calls
can also produce the frame events described under invocation.

##### Requirements

###### [changes-epoch] Detect a replaced log

An epoch identifies one continuous history of a scope log. Use an
opaque token of 1 to 128 ASCII letters, digits, underscores or hyphens.
Compare tokens exactly. Never use their order to infer time or freshness.
Send the epoch in `BDP-Change-Epoch` on every successful Changes response,
even a catch-up with zero events. Each event MUST carry the same epoch.
A reader MUST reject a mismatch before applying the event.

Preserve the epoch across a restart, move or failover that preserves
continuity. Retention may keep it if every lost continuation is detected.
Before exposing a reset, rollback or other discontinuity that could lose
or reuse an issued position, allocate a fresh epoch. Never reuse an old
epoch. If continuity breaks during delivery, stop the stream. Do not
signal successful completion of an interrupted finite read or splice
events from the new log into an old response.

###### [changes-position] Resume after an ordinal

Ordinals are positive integers. Gaps are legal. Zero denotes the
position before the first event. Without `after`, start at the earliest
retained event. With `after`, return only events strictly beyond it.
The difference matters after compaction. An explicit `after=0` asks
for the complete history of the log. If retention prevents the requested
continuation, refuse with 410 `cursor-expired` before delivery. An
expired reader needs a new baseline to recover without a gap.

An ordinal is a position, never a count. Do not infer an event count
from a gap or emit placeholders for concealed events. Within a retained
epoch, resume strictly beyond the supplied position even when no visible
event occupies it. Apply current authorization on every resume, including
SSE reconnects. Loss of access to a resource prevents disclosure of its
events. Restoring access does not rewind the requested position.

Persist the epoch with each checkpoint, within the same source scope and
authorized view. A positive `after` requires `epoch`. Validate a supplied
epoch even for zero or omitted `after`. After access checks, refuse malformed
controls or a missing required epoch with 400 `invalid-parameter`. Check
epoch equality before comparing positions. A stale epoch gives 410
`cursor-expired` even if the new log now extends beyond the old position.
Neither condition permits an empty success. A replica unable to establish
continuity or still behind the requested position must catch up or return
503 `temporarily-unavailable`. A position beyond the confirmed authoritative
head gives 400 `invalid-parameter`. Refuse before sending events.

For example, a client saved position 5000 in epoch `e1`. A restore starts
a new log at epoch `e2`. Both at head 20 and later at head 5100, a read
with `epoch=e1&after=5000` fails with 410. Establish a fresh baseline.

###### [changes-delivery] Catch up or follow

JSONL captures the head when the read begins and ends at that position. SSE catches up and follows new commits. In either format stop when the supplied limit is reached. Reject a negative or noninteger position with 400.

SSE requires `changes.sse: true`. Send the event ID as `epoch:ordinal`
with a decimal ordinal and the event's JSON as data. On SSE reconnect a
valid `Last-Event-ID` replaces both original query components. Reject a
malformed ID with 400 `invalid-parameter`. Apply the checkpoint checks
even for an empty log. For example, `e1:57` on a stream opened at
`epoch=e1&after=42` resumes strictly beyond 57 with a fresh limit.
A delivery position alone cannot establish that an application committed
the corresponding transaction. After losing a pending prefix, reconnect
from the last durably applied boundary instead.

Each JSONL event ends in LF. Require explicit HTTP completion framing
for a finite catch-up. On interruption, resume after the last complete
event the consumer has applied. A timeout cannot establish that the reader
caught up. Neither format carries a terminal `Reply`. Send
`Cache-Control: no-store` and `Vary: Accept`.

###### [change-event-one-per-resource-commit] Publish committed changes

A resource event MUST be durable with its change. Publish exactly one event per changed resource per commit. Publish none for an uncommitted change. Expose post-images sufficient for replay. Apply a patch only to its matching predecessor.

When a write revives a retired permanent ID, publish a single
`created` resource event with the full fresh representation. Retain
the identity and any original `createdAt`. Do not inherit the retired
body, metadata or type. Where provenance is supported, record fresh
creation evidence with `inception: "revive"` for ordinary Update with
upsert. For current-state Import with `replace`, the more specific
[Import rule](#import-inception) takes precedence. Record
`inception: "import"` instead. In a versioned scope
`previousRevision` names the tombstone. An edit to a live resource
produces `updated` even when it uses upsert. A new allocation at a
reusable ID produces `created` with inception `create` when recorded.

###### [change-patch] Apply a delta to its exact predecessor

A patch in `updated.content` MUST name the immediate predecessor revision
in `base`. The subject includes the new revision. If present,
`provenance.previousRevision` MUST equal `base`. Send a full image on
an unversioned scope or when the predecessor cannot be named.

Interpret both JSON Pointer fields, `path` and `from`, against the whole
stored resource envelope at `base`, as modified by earlier steps. Only
`/type`, `/authority`, `/body`, `/metadata` and their stored descendants
are accessible. Check every step, including move and copy sources.
Forbid the whole-document pointer, identity, provenance and computed
fields even if a later step would undo the access. A title uses
`/body/title`, never `/title` or `/representation/body/title`.
This root applies only to change events. Update edits still address
their individual body or metadata documents.

Before applying, verify source scope, epoch, resource identity and exact
base revision. Stage the steps atomically, taking the new revision from
the subject and provenance from the event. The result must reproduce the
new stored state. On any mismatch apply nothing and do not advance the
checkpoint. Recover the exact subject pin or establish a new baseline.
Never substitute a newer current read.

For example, the following content edits two fields of revision `r4`.

```json
{"kind":"patch","base":"r4","patch":[{"op":"replace","path":"/body/title","value":"Ship it"},{"op":"remove","path":"/metadata/draft"}],"provenance":{"principals":[],"inception":"create","committedAt":"2026-12-23T22:00:00Z","previousRevision":"r4"}}
```

###### [changes-transaction-end] Identify the final visible resource event

For a fixed authorized view, publish a commit's visible resource events
contiguously. Mark exactly the last one `lastInTransaction: true`, even
for a singleton. Mark all earlier ones false. Expose no marker for an
invisible commit. Assign the markers before applying `after` or `limit`.
Resume must preserve them. A page break, ordinal gap, quiet connection
or invocation frame never signals completion. A finite catch-up cut
cannot split publication of a transaction, though a page may split delivery.

For example, after cut 42, transaction T can deliver A at ordinal 45
with false and B at 49 with true. A limit of one returns A. Resume
after 45 for B. A replica can publish both immediately on B even if
the source never commits again.

#### Example

| Request | End of response |
|---|---|
| `GET /-/changes?epoch=e1&after=42` | JSONL through the head observed when the read began |
| Same request with `Accept: text/event-stream` | Catch up and follow new commits until disconnected |
| Either with `limit=10` | Stop after at most ten delivered events. JSONL can finish earlier at its starting head. |

### 4.6  Installed types · `GET /-/types` <a id="s4-6"></a>

Read the visible installed type descriptions. The only route parameter is [bdp-page-size](#pages). The index links to each descriptor at its existing ID.

##### Requirements

###### [types-installed] Return each visible installation once

Include each visible installed [GraphType](packages/model/model.lumen.md#graphtype)
once per installed ID. Include BeadType and RelationshipType descriptors,
even for abstract declarations. Exclude ordinary Type projections. Return complete
representations in JSON and JSONL. Check access to each descriptor independently.

###### [discovery-index] Link each visible installed member

Apply the same visibility and installation rules to Markdown, JSON and
JSONL on both indexes. Filter before deriving any text, count or link.
In Markdown, give the index a heading and each visible installed ID one
linked title and a short description. Use visible member names and a
plain-text summary of `about` when available. Fall back to the installed
ID and a neutral description such as “Installed type” or “Installed
operation”. Escape inline text so content cannot add links or headings.

Each link MUST resolve to the member’s current GET under the public
mount. Encode its installed ID by segment ([§3.1](#s3-1)). Never
synthesize it from a binding and name or point to the invocation URL.
Two installations with the same name keep their separate links.

For an authorized Markdown read with no visible entries return 200 and
an explicit empty message. See [§7.1](#s7-1) for machine encodings.

#### Example

With no visible types, the default response reads

```markdown
# Types

No types are visible.
```

Explicit JSON returns `[]`. Explicit JSONL returns zero lines.

### 4.7  Installed operations · `GET /-/operations` <a id="s4-7"></a>

Read the visible installed operations. The only route parameter is [bdp-page-size](#pages). Reading a visible description grants no right to invoke it.

##### Requirements

###### [operations-installed] Distinguish installation from callability

Apply the [index rules](#s4-6). Include each visible installed operation
once per installed ID. Send whole representations in JSON and JSONL. For callable resources, that ID supplies the Call target. Exclude transient operations. Refuse unavailable encodings with 406. The two discovery collections are mandatory, independent of Call support.

#### Example

For an operation named `rename` installed at `actions/42`, the default
index under `https://example.org/stores/a/` could read

```markdown
# Operations

- [rename](https://example.org/stores/a/actions/42) — Rename a ticket.
```

An item with `id.id` equal to `demo/matches` supplies the target used in [§5.5](#s5-5). Read the whole descriptor with `GET /demo/matches` and `Accept: application/json`. Omitting `Accept` returns its Markdown projection.

### 4.8  Pages · `GET /-/pages/{token}` <a id="pages"></a>

Start in a browser with `GET /blog/-/list?type=Post&body.published=true&bdp-page-size=8`.
Follow **Next page**. No prior discovery, cursor construction or request body is needed.

##### Requirements

###### [page-transfer] Select a bounded transfer

List, Types and Operations MUST offer bounded delivery. The same
requirement applies to a safe Call with a finite `seq<T>` success.
A service MAY explicitly support pages for other
sequence or stream Calls, Revisions, Changes or Export. Never infer
that an open stream can be materialized or that a write can be
redispatched. A scalar, including an array value, has no Page offer.

Select machine pages with `Accept: application/json;bdp=page`, the
GET override `bdp-format=page` or the POST Call preference `outputFormat: "page"`
under [§3.5](#s3-5). The response Content-Type MUST include `bdp=page`.
Intrinsic List always delivers Markdown as a Page. On other paginable
reads outside Call, a GET with `bdp-page-size` and no preference defaults
to a Markdown page. An explicit Markdown selection with `bdp-page-size`
also requests a Markdown page. Without a page request use ordinary
framing. Plain JSON always means the whole result within logical
bounds. Do not reinterpret it as a Page.

A single positive decimal `bdp-page-size` optionally bounds one delivery.
On a Call put it on the GET or POST URL, outside arguments. With no size a
Page request uses a positive service default. Check input media first.
Reject a repeated or invalid size, a size on a scalar, or a size with
an unpaged format with 400 `invalid-parameter` before execution. Reject a size alone on a Call with the same 400.
Negotiate before checking size compatibility. Never use size to
filter offers. A size on Call requires an explicit Page or Markdown
choice. Return 406 for an unavailable offer. Vary on
Accept. A successful page is finite even for an open stream.

A wildcard alone does not explicitly request Markdown for a sized Call.
Require a matching positive `text/markdown` range or an explicit Markdown
preference when choosing that representation. When no requested offer
is available return 406 before checking the size. A shared ceiling alone
does not advertise any optional route or add a delivery format.

When [Capabilities.pages](#s7-3) is present, the service MUST clamp
each positive `bdp-page-size` to at most `maxPageSize`. A larger decimal is
valid even when it exceeds the implementation's integer range. Compare
before narrowing. The effective page size bounds one delivery only.
For example, a List with a logical limit of 250, `bdp-page-size=400` and a
ceiling of 100 can deliver 100, 100 and 50 matches in successive pages.

On a continuation offer the preceding page's media first. Allow Page
and Markdown only. Carry an explicit GET `bdp-format` unchanged in each
successor URL. Otherwise preserve the selected format as the default
for that branch's successor. Retrieving one position in two formats
must not change either branch's default, even when retried out of order.

The continuation already addresses a page. Here a positive
`application/json` range can select `application/json;bdp=page` unless
overridden by a more specific range. This does not make whole JSON
available or change initial Page opt-in. An explicit `bdp-format=json`
still requests an unavailable whole result.

For ordinary JSON on intrinsic List, Types, Operations and Revisions return a
bare array. For Page return the Page object directly, even for one
page, an empty result or a Call. Read later pages by GET alone. No
channel is created.

| Request under `https://example.org/blog/` | Successful representation |
|---|---|
| `GET /blog/?bdp-format=json` | Service descriptor |
| `GET /blog/-/types?bdp-format=json` | Array |
| `GET /blog/-/types?bdp-page-size=8&bdp-format=page` | Page object |
| `GET /blog/-/operations?bdp-page-size=8&bdp-format=markdown` | Markdown page |
| `GET /blog/-/list?type=Post&body.published=true&bdp-page-size=8&bdp-format=markdown` | Markdown page |

A [Page](packages/core/wire.lumen.md#page) has a required array `items` of zero to the effective page size in whole ordered
elements and an optional absolute URL `next`. Omit the link
on completion. Never use null. A short nonempty page can have a successor.
An empty page can have one except on intrinsic and installed Core List.
List MUST return at least one visible match on every nonfinal page,
scanning past empty windows as needed. An empty List page is final.
For other walks a service can bound work independently of output size. Advance the scan
on finite walks, including pages without matches. A quiet stream may
remain open. Only a successful page without a successor ends the walk.

For example, a paged query Call can return an empty intermediate page.

```json
{"items":[],"next":"https://example.org/blog/-/pages/abc123"}
```

The Markdown example below illustrates the same query Call, not List.
In Markdown serialize the entire page in front matter under [§3.2](#s3-2), including
the structured `items` array even when empty. Quote the absolute `next`
URL and repeat it as the final navigable link. Escape for each context. Omit
both on completion. Preserve existing discovery titles, descriptions
and member links. Render visible List entries as links to their Show
targets. Distinguish an empty intermediate page from an empty result.

```markdown
---
items: []
next: "https://example.org/blog/-/pages/abc123?bdp-format=markdown"
---

# Resources

No matches on this page.

[Next page](https://example.org/blog/-/pages/abc123?bdp-format=markdown)
```

An empty final page in JSON and Markdown follows. Neither offers a successor.

```json
{"items":[]}
```

```markdown
---
items: []
---

# Resources

End of results.
```

###### [page-resume] Read the next portion of the same result

For each `next` require a complete HTTP(S) URL without userinfo or fragment. Require
the same public origin and scope mount with the Protocol path
`/-/pages/{token}`, where the token is one opaque path segment. Follow
the supplied URL by GET. Do not append filters, replay a POST, derive
the next token or forward credentials across scopes. Authorize each
read and bind continuation to the caller and original result including
selection, projection, order, bounds and visibility. Never dispatch a
second invocation. Retrying a continuation with unchanged authorization
while valid MUST resume the same page without consuming a later one.
When `pages` is advertised, each continuation MUST remain usable under
unchanged authorization for at least `minLifetimeSeconds` from first
issuance of that URL. Repeating the URL need not restart its lifetime.
Each new successor has its own minimum. The service may retain a position
or use another strategy that satisfies these guarantees without
materializing the entire result. Expiry gives 410 `cursor-expired`. Do not restart
silently. A failed read never proves completion.

Validate a successor before following it. Check raw segments before URL
normalization and reject encoded separators such as `a%2Fb`, decoded
backslashes, empty or dot traversal segments and a different origin or
mount. Subject to disclosure return 404 for a well-shaped position never
issued. Distinguish an expired or lost issued position (410). A client
without issuance timestamps can conservatively count from the start of
the request that first elicited each link, never from receipt or a retry.

Apply filters before logical limits. Page size bounds each delivery
independently of a requested total or operation ceiling. For both List bindings
bind the effective `includeSystem` to every successor, including after
a POST. Follow the URL unchanged. Preserve membership, order, selected values and
pins across inserts, edits and retirements. A fresh initial read can see
new state. Reauthorize every continuation and retry. Refuse if the original
authorized result cannot be delivered unchanged. If stability cannot
be provided within resource bounds, refuse with 422 `limit-exceeded`
before sending the first page. For subsequent reads use the applicable
access refusal on lost permission and 410 `cursor-expired` for an
expired or irrecoverably lost result. Losing a result before the promised
minimum lifetime under unchanged authorization violates the guarantee.
Never substitute a fresh walk. Preserve Revisions and Export cuts, and Changes
ordinals and transaction markers. Carry entire export records as items
and reconstruct the original file in order. Do not combine outer page
links with route-specific next links. Never split an array-valued item.
A Call failure before a page is sent retains its ordinary unsuccessful
JSON settlement for the method. An interrupted page is incomplete.

A client can abandon a walk at any time. Do not require a client to
hold a transaction open. A continuation is a delivery mechanism and
does not acknowledge receipt or extend a write transaction.

###### [list-predicates] Narrow a bootstrap read <a id="list-predicates"></a>

On `/-/list`, accept equality on `type` and direct scalar `body.FIELD`
properties. Apply type lookup and compare visible values before paging.
Require every predicate to match the same resource. For example,
`?type=Post&body.published=true` excludes both unpublished posts and
published resources of other types. Missing values do not match.
Reject malformed, duplicate and unsupported predicates with 400
`invalid-parameter`. Never silently broaden the request.

Match `type` by exact resolved identity, without widening to descendants.
For a direct body property decode one complete JSON scalar, including
`null`. Otherwise use a bare string unless the first non-whitespace
character is a quote, `[`, `{`, a digit or a minus. Such inputs must
be valid JSON scalars. For example, quote `"01"`, `"[draft]"`,
`"true"` and `"1"` to match those strings. Arrays and objects are
invalid predicates. Compare JSON numbers by exact mathematical value,
without narrowing through binary floating point. Thus `1` matches `1.0`
but neither `true` nor `"1"`. Null never matches absence. Apply all
predicates before limiting or paging. Use Core sort or a query operation
for a date sort.

## 5  Invocation <a id="s5"></a>

### 5.1  The invocation model <a id="s5-1"></a>

Intrinsics retain their fixed HTTP bindings. Reflection alone does not
make them callable. Installed Core Show and List are callable operations.
Core Types, Operations, Revisions and Changes use only the fixed reads
in [§4](#s4). Core Export and Import retain their specialized backup
bindings. [Core Invoke](packages/core/core.lumen.md#invoke) describes
Call at the addressed target. It has no invocation endpoint of its own.
A Call targets the operation resource’s path
in the scope. A client that knows the contract can invoke
it without first fetching the descriptor. The same rules apply to an
installed operation and to a callable created at runtime.

The service resolves the target under the [scope authentication and
disclosure rules](#s3-8), authorizes the caller, checks the request
and negotiates delivery. Only then does it dispatch
the operation. Once dispatched, the operation settles once. A client can
lose contact before learning the outcome. Delivery of an item proves
neither commitment nor successful completion.

### 5.2  Call · GET and POST at `/{opPath}/-/call` <a id="s5-2"></a>

Use one operation address. POST carries a Request as JSON or as the
first line of a JSONL upload. GET carries arguments in the query. See [bdp-page-size](#pages) for paged results.

##### Requirements

###### [call-addressed-by-path] Use the operation address

The caller MUST use the operation’s actual path in the target scope. The service MUST support direct invocation without requiring a preceding descriptor read. Apply [disclosure checks](#s3-8) before revealing whether the endpoint exists.

With Call available, a visible live target without a Call binding has no
Call endpoint. Return 404 `resource-not-found` for both GET and POST at
its Call suffix, subject to the disclosure order below.
This includes the specialized Core members `types`, `operations`,
`revisions`, `changes`, `export`, `import` and `invoke`. Identify each by
verified Core authority and exact member name regardless of local address.
A namesake under a different authority keeps its own contract.

###### [call-target-only] Dispatch once at the addressed operation <a id="call-target-only"></a>

Apply [§3.8](#s3-8) before exposing availability, method support or a
saved result. Challenge missing required credentials with 401. On denial
return 403 or conceal with 404. Where disclosure permits, an absent Call
capability gives 501 under [§7.3](#s7-3). With Call available, distinguish
a retired permanent target (410 `resource-retired`) from an unknown target
or a live target without a Call binding (404 `resource-not-found`).
Only an existing Call endpoint can give 405 `method-not-allowed`.
List its actual supported methods in a nonempty `Allow`, for example
`Allow: POST` on a POST-only endpoint. Resolve these cases before checking
input media or arguments. Even with a valid inner target, GET and POST
at the Call suffix of Core Invoke itself return 404 when disclosed and live.
Do not retry these refusals or substitute another method, target or route.

For example, with Invoke installed at `tools/run`, a POST to
`/blog/actions/rename/-/call` addresses only `actions/rename`. Apply
its permission, signature, guarantees, negotiation and retry rules.
Never require a read, installation or separate grant for `tools/run`.
A POST to `/blog/tools/run/-/call` cannot forward that request.
Refuse it as above without dispatch, receipt reservation or Call frames.

For competing pre-dispatch errors apply the following order to checks
that can be made on the request. Resolve disclosure and target first,
then method, input media (415), malformed request shape including duplicate
POST argument names (400 `malformed-request`), metadata including duplicate
metadata names (400 `invalid-parameter`), preference mirror conflicts
(400), offer availability (406), size compatibility (400) and unsupported
facilities (501). Check [key syntax](packages/core/wire.lumen.md#idempotencykey)
with the envelope before checking support. A dotted key is malformed
even on a service without key protection.

| Competing POST defects after target disclosure | Bare response before dispatch |
|---|---|
| Duplicate argument and duplicate metadata key | 400 `malformed-request` |
| Page preference mirrored only by ordinary JSON on a scalar result | 400 `invalid-parameter` |
| Matching Page preference on a scalar result and invalid size | 406 `not-acceptable` |
| Invalid key syntax and unsupported key protection | 400 `malformed-request` |
| Well-formed key with unsupported protection alone | 501 `capability-not-supported` |

If current safety or sensitivity cannot be established, choose POST
before constructing a URL. Server revalidation cannot retract a URL
already disclosed. This is a choice before dispatch, never a retry.

###### [call-safe-get] Bind a safe invocation without a body

Exclude all [specialized Core bindings](#call-target-only) from both
Call methods at their own IDs, even when safe. Apply the disclosure
and method rules above.

For ordinary callable operations retain POST. Also support GET when
the resolved callable declares
`safe: true` and the invocation is query-expressible. Resolve and
authorize before disclosing method support. For false or absent safety,
or a signature requiring non-query input, reject GET before dispatch
with 405 `method-not-allowed` and an accurate `Allow`. Idempotence
alone never enables GET. Only GET and POST can dispatch Call. Dispatch
the same authorized operation revision whose safety and signature were
checked. If the binding changes, refuse or repeat validation, including
authorization, against the replacement before execution. Never retry a
refused GET as POST or through another binding.

For GET Call require no body. Use UTF-8 form decoding. Split the raw
query at `&` and each pair at its first `=`. In each name and value
replace raw `+` with space, then percent-decode once and decode as
UTF-8. Thus `+` and `%20` both yield space, `%2B` yields literal plus
and `%252B` yields the three characters `%2B`. Apply this before type
binding, including the split between ID and opaque revision. Never
decode again or apply form decoding to path segments.
Separate Protocol controls first. Choose one of two argument encodings
on this same route. For ordinary parameters bind exact declared names. Use literal
strings (including empty strings), lowercase `true` and `false`, JSON
number syntax for numeric types and [local references](#s1-2) for typed
references. After resolving aliases and decoding the argument, apply
the same validation assertions on GET and POST. A JSON Schema `format`
is an annotation on both routes. It MUST NOT by itself reject a value.
Enforce explicit constraints, including patterns, ranges and the
required scheme of an `AbsoluteUri`. Repeat a name for elements of a one-dimensional array
of these types, preserving order and duplicates even for a single element.
Apply the same omission, default and requiredness rules as POST.

For an otherwise valid safe Call, a string annotated only with
`format: uri` accepts `next/item` by either method, including through
a named alias. Dispatch with the same decoded string. An `AbsoluteUri`
argument rejects that relative value on either route with a bare
400 `invalid-parameter` before dispatch. This does not relax GET query
syntax, route eligibility or constraints defined by the argument type.

For example, given a reference `target`, a string `label` and a string
array `tag`, this GET Call query binds the following POST arguments.

`?target=x%2F%252D%40r+1%2B%40a%252B&label=x%40r+1%2B&tag=a+b&tag=a%2Bb&tag=a%20b`

```json
{
  "target": {"id": "x/%2D", "rev": "r 1+@a%2B"},
  "label": "x@r 1+",
  "tag": ["a b", "a+b", "a b"]
}
```

An input marked `metadata.sensitive: true` under
[Model](packages/model/model.lumen.md#parameterdeclaration) has no URL
encoding. If required without a default, GET is unavailable for the
operation (405). Otherwise GET may omit it and normal defaults apply.
Reject any supplied occurrence of such an input on an otherwise eligible
GET with 400 `invalid-parameter` before dispatch, even if empty or equal
to its default. Do not echo the value in diagnostics. Clients MUST choose
POST before constructing a URL for any supplied sensitive argument,
including other data known to be sensitive. Never probe with GET first.
Supply it in POST `arguments`. The operation retains its safety guarantee.

Alternatively supply exactly one `bdp-args` on GET Call. Reject this
control on every other binding with 400 `invalid-parameter` after
disclosure and method checks. Serialize the
object that would occupy POST `Request.arguments` as JSON and form-encode
its UTF-8 bytes as one value. Parse the decoded value once. Bind every
member as argument data, even a name like `arguments` or `bdp-format`
when declared. Never unwrap a Request or interpret members as controls.
The `bdp-` reservation applies to query names. Use this object or POST
for a declared name with that prefix. Ordinary query names such as
`format` and `pageSize` still bind only as declared arguments.

Never mix ordinary arguments with `bdp-args`, even an empty object.
Independent controls such as `bdp-format` and `bdp-page-size` remain
outside it and subject to their usual negotiation and compatibility
rules. For example a decoded object and its GET query are:

```json
{"label":"A + %2B & café","tag":[]}
```

`?bdp-args=%7B%22label%22%3A%22A+%2B+%252B+%26+caf%C3%A9%22%2C%22tag%22%3A%5B%5D%7D&bdp-format=json`

Apply POST argument validation, defaults, limits and authorization to
the same typed values. Preserve nested records, arrays including empty
arrays, reference objects, Unicode and numeric precision. Distinguish
explicit null from omission. A required record alone does not preclude
GET. Never parse ordinary strings as JSON.

After disclosure and method checks, return a bare 400 `invalid-parameter`
before dispatch for a GET body, malformed encoding or JSON, a non-object,
duplicate decoded JSON keys at any depth, repeated controls, mixed forms,
unknown or repeated scalar arguments, missing required arguments or
invalid supplied values. Check uniqueness after decoding escapes and form
names. Apply these shape checks before negotiation. Keep metadata in
[GET headers](#s3-5). Keep the sensitive input restrictions above for
both forms. A required sequence or stream input without a default also
precludes GET. Choose POST up front for any supplied sequence or stream
input, sensitive or oversized data, provenance, parent correlation or
retry keys. Never redispatch after refusal. On POST keep arguments in
the Request. Reject query arguments, `bdp-args` and `bdp-format` there.
Allow `bdp-page-size` under [§4.8](#pages).

For example, `GET /blog/posts/newest/-/call?count=8` with JSON Accept and
a POST to the same path with `{"arguments":{"count":8}}` select the same
logical result under the same conditions.

Suppose `posts/newest` is a dedicated safe operation returning the eight
most recently published visible posts for `count=8`, breaking equal dates
by a stable editorial sequence. Omit drafts. At 11:59:40 UTC the next
post is scheduled for noon. With no required request context and all
fields public, the whole JSON GET may send
`Cache-Control: public, max-age=20, must-revalidate`, `Vary: Accept, BDP-Version` and an ETag.
At noon the next read includes the scheduled post and drops the previous
eighth. Return the new success and validator even if no write occurred.
If the service cannot predict the transition, require revalidation.
The corresponding POST still returns a Reply with `no-store`.

###### [call-success-always-200] Return a successful invocation

A successful call delivering a result MUST return 200 even when it creates a resource. Return the created value inside the success outcome. Never send Location. Use the status mapping in [§5.4](#s5-4) for failures.

###### [call-local-scope] Execute in the addressed scope

In 0.2.3 the request URL selects the scope for the entire invocation.
Operations MUST NOT declare a top-level `scope` parameter. Reject an
`arguments.scope` member, even when null, as an unknown argument with
`400 invalid-parameter` before dispatch.

References to other scopes may occur in stored values and arguments.
An operation can store, return or compare such a reference locally.
It MUST NOT follow the reference into another scope, delegate a call
or substitute a local resource with the same ID. Reject a foreign
read or write target with `invalid-parameter`. To operate in another
scope the client addresses that scope directly.

###### [call-atomic-guard] Enforce a declared write condition at commit

A write that accepts a current-value guard MUST check it atomically
with the mutation, including on an unversioned scope. For Core update
and delete, `precondition` compares the addressed live representation.
On Core update, `ifAbsent` tests for the absence of a live resource.
A failed comparison during execution gives a 412 Reply fault with
`precondition-failed` and no mutation. A matching value does not prove
there was no intervening edit and reversal.

If the service cannot enforce a requested guard, it MUST refuse before
mutation with 501 `capability-not-supported`. Use the envelope determined
by [dispatch](#s5-2). An upstream read followed by an unconditional write
is insufficient when another writer can intervene. An adapter-local lock
alone does not exclude direct writes to the backing service. A client
MUST NOT silently drop a refused guard.

###### [call-credential-terminates] Keep credentials at the addressed service

The service MUST NOT relay the caller’s credential to another service.

###### [call-dispatch-rule] Distinguish refusal from execution

Before dispatch reject malformed arguments with 400, an unacceptable response format with 406 and an unsupported request encoding with 415. A pre-dispatch refusal MUST be a bare Problem with no Outcome. After dispatch communicate settlement in the method’s JSON encoding, except for Markdown, pages and item streams as specified in [§4.8](#pages) and [§5.5](#s5-5).

#### Example

A client with the address and input contract can send the [request in §5.5](#s5-5) in one round trip. A successful creation returns its value inside an HTTP 200 success Reply. The call itself does not redirect the caller or return a Location.

### 5.3  Arguments and request context <a id="s5-3"></a>

For POST with `application/json`, send one Request. Each supplied parameter is a property
of `arguments`. Encode `seq<T>` as a complete array at its declared name. A `stream<T>` input requires JSONL.
The caller sends only the names and values it binds.

For example, a parameter `tags` of type `[string]` takes one array value.
A caller can send `"arguments": {"tags": ["bug", "urgent"]}`. With no
arguments, send `"arguments": {}`. The optional `idempotencyKey` requests
[retry protection](#s5-8). See the [complete request](#s5-5).

On POST Call, provenance and metadata travel in the body. See [§3.5](#s3-5) for HTTP mirrors. The credential terminates
at the service. The caller's assertions cannot supply authenticated
identity or service-set commit facts.

##### Requirements

###### [call-input] Bind the Request

On POST the caller MUST supply an `arguments` object. Omit `idempotencyKey`
when retry protection is unnecessary. Each supplied `calledBy`,
`causedBy` or `idempotencyKey` MUST be a string. An explicit null or
any other non-string value in these envelope fields requires a bare
`400 malformed-request` before dispatch. Apply the same refusal to
missing or non-object `arguments`, including the former array of
name/value pairs. Detect duplicate argument
names after decoding JSON escapes and before a decoder can overwrite a
binding. Reject them with the same fault. Property order has no significance.
Bind names exactly against the declared parameters. For a new invocation,
apply declared [defaults](packages/model/model.lumen.md#parameterdeclaration)
to omitted names before checking requiredness. Reject unknown names,
missing required parameters and values outside their declared types with
a bare `400 invalid-parameter`. These checks apply inside `arguments`.
[Metadata rules](#s3-5) still govern explicit metadata.
An omitted optional parameter without a default remains absent.
An explicit `null` supplies a value and is valid only if the type allows it.
Return all these faults before dispatch.

###### [call-jsonl-input] Bind the remaining lines to one parameter

For `application/jsonl`, send the ordinary [Request](packages/core/wire.lumen.md#request)
on the first line, including any metadata and retry key. Omit exactly
the sequence argument from the supplied bindings. Reserve its declared
name before applying defaults and checking requiredness. Send
`"arguments": {}` when there are no other bindings. Each later line is
one unchanged item, even if its shape resembles a Request.

Reject a missing or malformed first line or a repeated sequence binding
with `400 malformed-request` before dispatch. Require LF on every line
and clean HTTP completion under [§3.3](#s3-3). A Request alone supplies
zero items. A blank line, malformed item or interrupted upload cannot
complete successfully. Refuse invalid items detected before dispatch
with 400. After dispatch report a fault if delivery is still possible.
The operation's atomicity governs any earlier effects. A successful
invocation must consume and validate the complete input. Streaming in
both directions does not require simultaneous upload and download.

For example, an ordinary streaming operation named `importRecords`
can consume a backup after its control line and return a JSON report.

```jsonl
{"arguments":{"dryRun":true,"conflict":"fail"}}
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","changeEpoch":"e1","changeOrdinal":0}
{"kind":"export-end","count":0}
```

The intrinsic [import route](#s6-3) takes the backup alone.

###### [caller-provenance-closed-input] Keep caller evidence distinct

Reject service-only facts in caller provenance. A service MUST NOT
accept caller assertions as proof of authentication. If the scope has
opted out, refuse supplied `Request.provenance` before effects. A service
unable to retain supplied evidence MUST refuse before effects.

For both keyed and unkeyed writes, preserve accepted caller principals,
message and metadata on each resulting committed state. Copy supplied
principal IDs, display names and roles with `basis: "writer-supplied"`.
Record authenticated participants separately with
`basis: "channel-authenticated"`, even for the same ID. Preserve the
message and metadata values independently of operation arguments,
`Request.metadata` and resource metadata. A replay of a settled write
does not create new provenance.

### 5.4  Results, outcomes and replies <a id="s5-4"></a>

A Result expresses domain success or declared failure. An Outcome also
covers an execution fault or cancellation. A Reply combines that
outcome with correlation and optional transaction and metadata fields.

For whole JSON on POST return a Reply. For whole JSON on GET Call
return its `Outcome<T,E>` directly as `application/json`, for example
`{"kind":"success","value":42}`. Apply the same status and arm rules
below, reading `kind`, `error` and `problem` directly on GET. This also
applies to unsuccessful JSON settlement before a presentation, Page or
stream begins. A bare Problem uses `application/problem+json` and carries
no invocation correlation. Preserve Page, Markdown and item framing,
including the full marked terminal Reply on a stream error.

For example, a successful whole JSON GET Call can return

```http
HTTP/1.1 200 OK
Content-Type: application/json
BDP-Call-Id: "c7"
BDP-Cause: "c7"
Cache-Control: private, no-cache
Vary: Accept, BDP-Version

{"kind":"success","value":42}
```

| Observation | Meaning |
|---|---|
| Bare Problem before dispatch | This attempt did not run. A retry refusal alone says nothing about the original attempt. |
| JSON Outcome with success | HTTP 200, including a call that created a resource |
| Markdown success | HTTP 200 with a projected, settled value |
| JSON Outcome with canceled | HTTP 200 with the `canceled` arm |
| JSON Outcome with failure | HTTP 409 with the declared error E |
| JSON Outcome with fault | The enclosed Problem supplies the HTTP status |
| Stream starts with HTTP 200 | Items can be consumed provisionally |
| Clean stream completion without error | Successful read |
| Terminal error | Failure, fault or cancellation |
| Missing or invalid settlement after dispatch | Outcome unknown |

For machine responses, read the settlement before interpreting the status. For example, an
unknown argument fails before dispatch. An operation that refuses a
claim because another caller already holds it has run. If the operation
declares that refusal, the client reads the error from `error`
on the `failure` arm. A service failure during execution instead carries
a Problem in `problem` on the `fault` arm. Once a stream starts,
check for a terminal error and verify transport completion.

Protocol determines HTTP status. Operations cannot override it. A settled
JSON cancellation MUST use HTTP 200 with a canceled Outcome, including
required reply metadata. Cancellation is a settled outcome. This
protocol defines no portable request to initiate it. A timeout,
disconnect or lost terminal record proves neither cancellation nor
rollback. For a missing settlement see [§5.8](#s5-8).

##### Requirements

###### [reply-outcome-from-signature] Validate the declared outcome

For a void JSON success send `{"kind":"success","value":null}`.
The member is present. The signature distinguishes void from a nullable
result. For either signature a POST can return
`{"callId":"c1","cause":"c1","outcome":{"kind":"success","value":null}}`.
In an item stream require the complete HTTP framing boundary as
well as complete items. A cut after the last item does not establish
completion. A clean ending has no additional success Reply. Do not infer
commit, missing correlation or missing reply metadata from the items.

The informational `creates` flag does not change the HTTP status.
For JSON success validate `value` against the declared success type. For streamed success validate the items and completion under [§5.5](#s5-5). Validate a declared failure against its own error schema in all formats.

###### [upstream-outcome] Map an upstream error by meaning <a id="upstream-outcome"></a>

After dispatch, a service calling another service MUST translate an
upstream domain error to `failure` only when it means a failure declared
by this operation. In that case return the matching error in the declared
shape. Neither a matching HTTP status nor a matching code alone suffices.
Otherwise return a `fault` Outcome. Use a specific protocol Problem when
its meaning fits. If none fits, use `upstream-failure` with status 502.
For a JSON fault this is also the HTTP status. In a stream already
opened with 200, report the fault in the terminal Reply. An upstream
error after dispatch is never a bare pre-dispatch refusal.

The Problem MAY include an `upstream` extension for diagnostics. Include
only information safe for this caller. Omit credentials, private data
and internal addresses. Never forward an unreviewed upstream payload.
Clients MUST NOT rely on the extension for classification or infer
retry safety from a 502.

For example, suppose a claim operation declares an `already-held` error.
An upstream 412 meaning another caller holds the claim becomes this
HTTP 409 Reply.

```json
{"callId":"c1","cause":"a1","outcome":{"kind":"failure","error":{"code":"already-held"}}}
```

An upstream 409 describing an unrelated, unmappable conflict becomes
this HTTP 502 Reply. The diagnostic status describes only the upstream
response.

```json
{"callId":"c2","cause":"a2","outcome":{"kind":"fault","problem":{"type":"tag:bdp.dev,2026:problem/upstream-failure","title":"Upstream failure","status":502,"code":"upstream-failure","retry":"never","upstream":{"status":409}}}}
```

An unknown argument detected before dispatch instead returns a bare
HTTP 400 Problem.

```json
{"type":"tag:bdp.dev,2026:problem/invalid-parameter","title":"Unknown argument","status":400,"code":"invalid-parameter","retry":"never"}
```

###### [outcome-open-non-domain-arms] Handle unfamiliar outcomes

Readers MUST tolerate an unfamiliar non-domain outcome arm without treating it as success. A fault carries a Problem. A canceled outcome is a final cancellation, independent of whether the caller received every item.

### 5.5  Streaming results <a id="s5-5"></a>

For a direct sequence success, JSON materializes a finite array in the
Outcome. Markdown projects the finite result. JSONL and SSE deliver items
directly. Where [paged delivery](#pages) applies, each bounded portion
can use Page or Markdown. This never adds whole JSON for a stream.

##### Call offers <a id="call-offers"></a>

Derive the ordered Call offers from the resolved slot in each direction.
For [paged delivery](#pages), derive eligibility
from the success slot and effects. Page and Markdown can each deliver
one bounded portion. Neither changes the signature or adds unpaged
JSON or Markdown to a stream. The following table and the generated
catalog's ordinary format lists cover unpaged delivery. Determine the offers
before execution, even for an empty or already completed stream.

| Slot | Request | Successful response |
|---|---|---|
| None, including `[T]` | JSON | JSON, Markdown |
| `seq<T>` | JSON, JSONL | JSON, Markdown, JSONL, SSE |
| `stream<T>` | JSONL | JSONL, SSE |

The request column applies to POST. GET Call has no input media.
All listed offers are required. Formats follow the signature even when
a client only wants a prefix. A bounded operation can expose a finite
sequence explicitly. Transport does not introduce a bound. Intrinsic
routes retain their own offers.

##### Requirements

###### [call-sequence-signature] Deliver the first item directly

Before streaming, return any known refusal or unsuccessful outcome as
ordinary JSON under [§5.4](#s5-4). On streamed success emit only values
of T in order. No opening record or success trailer is sent. Reserve
the exact top-level pair `"$bdp":"urn:bdp:stream:error"` in streamed
items, including for T = any. A producer MUST NOT emit a colliding item
as data. Fail delivery instead. Other values and nested occurrences
are data. Never scan a nested object for the marker.

###### [call-format-selection] Negotiate both directions before dispatch

When emitting invocation frames, record the resolved selection including
defaults in `CallEnter.outputFormat`. Record the actual outcome format
in `CallLeave.outputFormat`. A Markdown request settling as a declared
failure before delivery leaves with JSON. An error after a stream opens
retains its stream format. Settlement does not certify delivery.
Neither retries nor continuation reads synthesize invocation frames.

Apply the [offer table](#call-offers)
to the two directions independently. On POST check `Content-Type` first (415).
For both methods negotiate the response under [§3.2](#s3-2) (406). The default is
the first response offer. A stream therefore defaults to JSONL.

For Markdown, settle the invocation before sending HTTP 200. Render
only the successful value using [§3.2](#markdown-projection).
A direct finite
sequence renders as bullets. Send `Content-Type: text/markdown` and
vary on `Accept`. This presentation omits the Reply envelope, including
transaction identity. A client requiring these fields must negotiate a
machine representation. Failures, faults, cancellations and refusals keep
their JSON envelopes and statuses from [§5.4](#s5-4) in every format.

###### [service-ref-title] Supplement a visible reference in Markdown <a id="service-ref-title"></a>

When projecting a successful read or a settled Call success as Markdown,
the service MAY append an escaped title to a visible reference label.
Keep the ID and destination intact. Use only a title the caller may read
for that target, scope and revision under the applicable projection.
If the title is unavailable or visibility is uncertain, keep the default
label without revealing why. This permission changes only presentation.
It MUST NOT change the machine value, settlement or status, expose hidden
fields or trigger another client request.

###### [call-stream-settlement] Distinguish terminal errors from complete reads

For a late failure, fault or cancellation send exactly one unsuccessful
Reply with the additional top-level marker `"$bdp":"urn:bdp:stream:error"`.
Keep the original call ID, cause and applicable metadata. HTTP remains
200. In JSONL encode every record including this one as a single JSON
value followed by LF. In SSE send ordinary items as messages and the
same marked JSON as a `failure` event. Stop immediately after the error.

Validate the Reply after removing the marker. Reject a malformed marker
record, marked success, mismatched SSE event or any subsequent data.
A clean HTTP end after complete records without an error means a
successful read, including zero items. A reset, incomplete HTTP framing,
partial record or invalid stream never establishes success. Do not
automatically reconnect or retry an invocation.

> **Open** — Effectful streaming requires a decision on commit evidence,
> correlation and successful reply metadata. The playtest covers reads.

#### Example

For `matches` returning `seq<integer>`, successful JSONL contains two
LF-terminated lines. A late cancellation would append the third line
shown here. Omit it entirely for success.

```jsonl
17
23
{"$bdp":"urn:bdp:stream:error","callId":"c7","cause":"a1","outcome":{"kind":"canceled","reason":"Execution canceled"}}
```

The corresponding SSE response ends each event with a blank line.

```text
data: 17

data: 23

event: failure
data: {"$bdp":"urn:bdp:stream:error","callId":"c7","cause":"a1","outcome":{"kind":"canceled","reason":"Execution canceled"}}

```

### 5.6  Correlation and causality <a id="s5-6"></a>

The service assigns a call ID for the invocation. A cause correlates
the work it initiates. Parent links describe causality. Transaction
identity describes effects committed together. Calling another
operation does not by itself make the two operations atomic.

##### Requirements

###### [call-correlation] Preserve call and cause identity

For every whole GET Call Outcome, send exactly one `BDP-Call-Id` and
one `BDP-Cause` response field. Encode each as an ASCII JSON string
using the escaping rules of [§3.5](#s3-5). Require both fields and
declared reply metadata before accepting settlement. Missing, repeated
or invalid correlation leaves settlement unknown. Never synthesize an
invocation from a cache hit, continuation or intrinsic resource read.

Every Reply MUST carry its own `callId` and the `cause` of the initiating work. Use `calledBy` and `causedBy` on POST for parent links. A transaction token identifies a commit, never a continuation or an invocation key.

For a new root invocation the service MAY use its fresh call ID as the
cause. Synchronous nested work inherits the cause and records its
immediate caller. Detached work starting a new cause records the
initiating cause in `causedBy`. Never mint a new cause on keyed replay.

For new synchronous work accept `calledBy` only with trusted evidence
linking that immediate caller to its cause. For a nonlocal parent require a trusted mapping or authenticated
attestation of that linkage. A caller assertion alone is insufficient.
Never guess a cause from a caller ID. For detached work accept `causedBy` alone and start a fresh
cause. Reject both links together or a synchronous parent that cannot be established
with 400 `invalid-parameter` before dispatch. A protected replay retains
its recorded linkage.

### 5.7  Transactions and effects <a id="s5-7"></a>

A safe operation MUST request no state change or other external
effect, directly or through nested work. Invoke only safe operations
from safe execution. Refuse an unsafe or unknown nested target before
dispatch, including after rebinding. Incidental access logs, metrics and
retry bookkeeping are permitted. Sending a message, charging an account
or enqueuing a write at the caller's request is unsafe even without a
local commit. The same safety guarantee applies on POST.

An atomic operation commits
its effects together or leaves none. Other operations define their own
effect boundaries. A failed operation may have committed earlier work.
Only the service can attest which changes committed. Delivery of a
success status at the start of a stream makes no atomicity claim.

### 5.8  Idempotency and retries <a id="s5-8"></a>

##### Requirements

###### [call-stream-retry] Protect effects across retries

A caller MAY supply an opaque string `idempotencyKey` on any POST Call.
The operation descriptor advertises support through `idempotency`.
If the service cannot honor a supplied key, refuse before dispatch
with a bare 501 `capability-not-supported` Problem. Never ignore a key.
For non-idempotent work, callers SHOULD supply a supported key.
Without one, resubmission after a lost response can duplicate effects.
Never drop a refused key to repeat a request.

For every accepted key the service MUST prevent duplicate effects for
at least seven days (168 hours) from first acceptance, including across
overlapping attempts, restarts and replicas. The service may retain
protection longer. Bind the key to the authenticated caller within the
addressed scope. Before the first effect, durably associate it with the
operation binding, logical arguments and caller-supplied context. Compare
decoded caller inputs before defaulting. Object order, HTTP mirrors and
response preferences do not matter.
Compare the remaining metadata as an open object, treating an omitted
object as empty. Preserve the original effective arguments and metadata
for an accepted key. Never reapply changed defaults on a retry.
Array order, omission versus null and changed caller context matter
when comparing inputs. Refuse conflicting reuse before dispatch with a
bare 400 `invalid-parameter`.
Authenticate and look up the existing binding before validating a retry
against a replacement signature or routing to a new owner. Compare
using the saved contract even after removal or upgrade. Reauthorize
every attempt before exposing any saved result. A matching scope ID
alone cannot prove continuity of retry protection after a restore.

For a keyed upload, compare the entire ordered sequence as part of
the logical arguments. JSON arrays and JSONL with the same items
bind identically. Validate and stage the complete input before keyed
dispatch. If this cannot be guaranteed, refuse the key before dispatch.

###### [call-create-retry] Reconcile a lost reply

A lost connection, an incomplete stream or a generic intermediary 503
does not establish whether a Call ran. Without a protected key,
reconcile an uncertain write against authoritative state before acting.
Never resubmit it just to discover the outcome.

On a matching retry, if settlement is recoverable, return the original logical
result, call ID, cause, transaction and reply metadata. When switching
supported formats, encode that result under
[§5.5](#s5-5). Preserve every item in order, reconstruct the sequence
in JSON and preserve clean completion in a successful stream. Never
redispatch to recreate missing items. Project a renegotiated Markdown
success from the saved result under the original contract. Never present a prefix as complete.

The service MAY wait for an in-flight invocation to settle. A refusal
before dispatch of a retry establishes only that the retry did not run.
When temporarily unavailable or unable to recover a complete result,
including while execution is pending, refuse this attempt before
dispatch with a bare 503 Problem. Choose the code using
evidence about the original logical request.

| Code | Evidence | Caller action |
|---|---|---|
| `temporarily-unavailable` | The service knows the logical request did not execute. | Respect the retry hint and back off before retrying. |
| `outcome-unknown` | Execution is still pending or commitment remains uncertain. | Reconcile or recover with the same protected key and identical logical inputs. |
| `committed-result-unavailable` | At least one effect committed but the complete result is unavailable. | Reconcile committed state. Neither full success nor the outcome of later work follows. |

Use `committed-result-unavailable` even if later effects are uncertain.
Honor `retry: "never"` and any required delay or state change. No retry
hint or `Retry-After` value authorizes a fresh execution to recover a
possibly committed write.
For a pending result, `after-delay` permits another recovery attempt
only while the same key and inputs are protected.

Before the first attempt, a client relying on keyed recovery MUST
persist the key, logical request and first attempt time. Use the same key for retries and never
reuse it for another invocation. Stop automatic retries before the
seven-day window measured from the first attempt expires, allowing for
delivery delay. If elapsed time or continuity of protection is uncertain,
or the window has elapsed, stop recovery attempts and reconcile
against authoritative state. Do not send an expired key again. An opaque key
carries no expiry evidence once the service forgets it. Never substitute
a new key just because an earlier outcome is unknown.

### 5.9  Invocation and the change log <a id="s5-9"></a>

Resource changes are independent of invocation tracing. A service
offering changes MAY advertise `changes.tracing: true`. False or absence
means no invocation frames. Tracing cannot be offered without changes.

##### Requirements

###### [change-event-call-frames-unsafe-only] Record unsafe execution

With tracing enabled, emit one `CallEnter` on dispatch of an unsafe or
unspecified operation and one `CallLeave` on settlement, even with no
effects. Both MUST carry the same `callId` and `cause`. A safe invocation,
a refusal before dispatch and a replay issue no frames. Commits made
by the invocation occur between its frames and carry its call ID.
Frames never delimit transactions. Preserve the committed changes
regardless of tracing, caller disconnect or a later fault.

Disconnection alone does not cancel work. Close the frame when execution
settles. Mark streamed delivery with `streamed: true` and record its
terminal outcome without the items. For a finite document record the
settled outcome. Expose frames only to readers authorized to see their
contents. A frame is no substitute for a retry receipt.

## 6  Backup and restore <a id="s6"></a>

### 6.1  The backup format <a id="s6-1"></a>

An export is an ordered JSON Lines file. `history: true` on the opening
record denotes retained history. Omission or false denotes current state. The opening record identifies the source and snapshot. Each interior line is a whole Resource. The closing count makes truncation detectable.

For current state, export one whole representation for each included
logical ID. Keep the stored and computed properties together. Preserve
any relative order required by the resource types. Where practical,
place required dependencies before the records that refer to them.
This is a convenience for readers, never a topological ordering
requirement.

##### Requirements

###### [data-only-file] Identify a partial transfer before its first resource

Whole current and historical backups open with `export-begin` as before.
Only [DataExportBegin](packages/core/wire.lumen.md#dataexportbegin)
opens a data-only file. Its `kind` is `data-export-begin`. Require the
same scope, cursor and change position rules. Forbid `history` on this
opening and `requirements` on the whole opening. Never infer either
mode or any dependency from metadata. Use the same `export-end` and
count only emitted resources across all parts. Even with a verified
end, this file cannot establish a complete backup or replay baseline.

Require one entry in `requirements` per distinct installed authority
of the emitted types and their complete transitive resolved imports.
Array order has no meaning. Reject duplicates, omissions and extras.
Ad hoc rows add no requirement. For zero resources or only ad hoc
rows require `[]`. For each installation record:

- Copy `authority` and exact `version` from the verified installation.
- Copy `definitionAuthority` from its PackageDefinition. Set
  `documentSha256` to the 64 lowercase hexadecimal digits of SHA-256
  over the UTF-8 bytes of its assembled `document` string, without
  normalization, JSON quoting or line ending changes.
- Map every direct import alias in `imports` to the exact installed
  authority selected for that alias. Use `{}` for no imports.

Compare strings exactly under [Model installation rules](packages/model/model.lumen.md#package-resolution-preserve-both-publication-and-installed-meaning).
Different local installation IDs and mounts are immaterial. A digest
checks content agreement. It authenticates neither the file nor its author.
Require trusted local installation evidence independently on both sides.

Services MUST advertise any fixed whole-file limits for this mode in
`intrinsics.export.dataOnlyLimits` or `intrinsics.import.dataOnlyLimits`
for the respective direction. Each optional positive integer bounds an
inclusive total. Count distinct required installations in `maxPackages`,
emitted resources in `maxRecords` and decoded UTF-8 JSONL bytes including
framing and line endings in `maxBytes`, before Page wrapping. Count each
accepted segment once across retries. No default ceilings apply. Reject
excess with 422 `limit-exceeded` before effects. Per-request import limits
and their 413 retry rules still apply first. Repartitioning cannot cure
an excessive file total.

###### [export-end-required] Verify a complete backup

The service emits one opening record, one line per resource state and
one closing record. The count excludes the two framing records. Reject
a missing or duplicate boundary, a count mismatch, a record after the
end or a truncated HTTP body. Completion requires both the closing record
and a clean transport end.

###### [export-frame-metadata] Carry optional transfer annotations <a id="export-frame-metadata"></a>

For all modes, the opening record and `export-end`
MAY each carry a `metadata` JSON object. Its keys are open and its values
may be any JSON values, including null. Omit the field when unused.
An empty object is valid. A non-object bag is malformed framing.
The two bags are independent, even when a key occurs in both.

A relay forwarding the same backup MUST preserve both bags, including
unknown keys and nested values. JSON spelling and object order may change.
An importer MUST accept unfamiliar keys and ignore the contents for BDP
processing. The encoded bags count toward the import request byte
limit like all other bytes. Once admitted for transfer, removing both
bags MUST leave authorization, snapshot and
continuation selection, validation, conflict handling, counts and restored
state unchanged. Never copy these values into resource metadata or
provenance. A later export need not reproduce them.

For example, a sender can identify a transfer before reading the first
resource and report elapsed time only after reading the last one.

```jsonl
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","metadata":{"example.org":{"transferId":"t7"}}}
{"kind":"export-end","count":0,"metadata":{"example.org":{"elapsedMs":42}}}
```

###### [export-change-position] Identify the same commit boundary

The export cursor identifies the snapshot. When the scope exposes
changes, it MUST supply `changeEpoch` and `changeOrdinal` together at
that same commit boundary, outside the optional metadata. Reject a
partial pair. The ordinal belongs to that epoch.
It is the last assigned log position, zero only before the first event.
Omit both fields when changes are unavailable. A file record's ordinal is its
position within the backup and has no relation to a log ordinal. Capture the log position and snapshot together. Do not advance it while writing the file.

#### Example

For example, a new scope offering changes with no durable records
and no events can return this complete backup.

```jsonl
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","changeEpoch":"e1","changeOrdinal":0}
{"kind":"export-end","count":0}
```

### 6.2  Export · `GET /-/export` <a id="s6-2"></a>

Capture one consistent snapshot of the scope's durable resources.
Return an `application/jsonl` backup. The default carries current state.
Where advertised, `history=true` carries retained revisions and tombstones
in replay order. A historical export MUST include the original transaction on each
resource record. Keep each source commit contiguous in replay order.
On each ID mark the head at the cut with `current: true` and every
other revision false. Include the head even when it is a tombstone.
In a current-state export these two fields are optional. Intrinsic and
installed Core Show and List MUST omit `current` and `transaction` from
the resource envelope before selection, even for a whole or pinned read.
This rule does not remove same-named body properties or change the
Revisions or Changes contracts. Do not infer a head from an
omitted marker. A historical export reads the revision store even when
the change log has been compacted. List is unsuitable for this job
because it supplies no matching change position or history.

##### Requirements

###### [data-only-export] Select all current data at one cut

Only `dataOnly=true` selects this mode. Omission or false preserves
whole backup. Reject true together with `history=true` with 400
`invalid-parameter`. Require full current export permission including
omitted records and permission to disclose the requirements, even for
zero data. Repeat the snapshot authorization check on every delivery.
Bind mode, manifest and role evidence to the same cut as the records
through every Page, segment and retry. Verify eligibility and bounds
before sending the opening. The reader MUST check the opening kind
against the requested mode and verify completion under §6.1.

Determine each live durable record's role from verified type lineage
and installation and registry evidence at that cut. Exclude installation
definitions, installations and the bindings and descriptors derived
from them. Include every other data record, including system data.
Neither an ID prefix such as `sys/` nor a claim in a body proves role.
Require an explicit installed authority and relative member path for
each declared type. For verified ad hoc data omit `authority`, keep the
unqualified type and never infer a declaration from its name. Preserve the whole current representation including
ID, type identity, stored values, computed values and source evidence.
Refuse the entire transfer for unknown or mixed roles, unresolved
declared types, unverifiable dependencies or unsafe references
under §6.3 with 409 `referential-integrity`, subject to §3.8.

###### [export-snapshot] Hold one cut for the entire file

Without pagination the service MUST return one complete file at one
commit boundary. Whole backup covers the entire scope. Omit retired
heads from the current-state export. Include retained tombstones with
history. Reject unsupported history on export or import with 501
`capability-not-supported` and an
unacceptable encoding with 406.

Before sending any backup data, including the opening record, the service
MUST establish that the caller may export the complete durable snapshot
in the requested mode. Otherwise refuse under [§3.8](#s3-8). Never
substitute a visibility-filtered backup, even an empty one. Do not
disclose hidden IDs, counts or other details in the refusal.

Repeat this check for the original snapshot before sending each
segment or [Page](#pages), including retries. If permission is lost,
refuse that request without sending backup data. If the snapshot
cannot be completed after delivery begins, terminate without a successful
closing record. A partial file cannot satisfy [§6.1](#s6-1).

For example, assume the snapshot contains a published post and a draft.

| Readable current states | Readable retained history | Request | Result |
| --- | --- | --- | --- |
| published | none | current | refuse |
| none | none | current | refuse |
| both | none | current | complete |
| both | published | history | refuse |
| both | both | history | complete |

These examples assume both modes are supported and export is otherwise
permitted. A segment containing only the published post still requires
authorization for the full snapshot.

###### [export-continuation] Resume only within the original snapshot

When `intrinsics.export.continuation` is true, a positive integer `limit` requests
at most that many resource records per segment. Otherwise reject
pagination controls with 400 `invalid-parameter`. Only the first segment
contains the opening record. Each nonfinal segment MUST contain at least
one resource record and a `Link` with relation `next` and an opaque
`after` cursor. Only the final segment has the closing record and its
count covers the entire file. Never split a record. Concatenating the
segments in order produces exactly one valid file.

Repeat the original export controls in every successor, preserving
omission. Only `after` changes. For `?limit=1` return
`?limit=1&after=next-cut` with the actual cursor. Dropping `limit`
or adding `history=false` changes this request even if the effective
default would be the same.

Follow the supplied same-scope link without changing controls. Bind
continuations to the original cut, ordering, history and data-only selections and
caller view. Reauthorize each request. Reject mismatched controls with
400 and an expired cut with 410 `cursor-expired`. Never silently select
a new cut. Discard an interrupted segment and retry its original URL.
If the opening segment fails, start over. Never combine cuts. Reject a
missing continuation before the closing record or a next link on the
closing segment. Only a cleanly completed final segment can settle the file.

### 6.3  Import · `POST /-/import` <a id="s6-3"></a>

Send one complete backup as `application/jsonl` in one request by default.
Where advertised, send the same file in [segments](#segmented-import).
Use the [service request metadata fields](#s3-5) on the single request,
on every segment and on every retry. For example, with a declared
boolean `trace` and an undeclared nested value, send both fields.

```http
BDP-Meta-trace: true
BDP-Request-Metadata: {"run":{"tags":["night",null]}}
```

The body remains the original JSONL bytes. Never wrap the file in a
Call Request, insert a metadata line or copy request metadata into a
record, opener or trailer. Metadata already in the file is independent
of these fields. A single-file POST gains no new retry guarantee.

Preserve source IDs.
Do not follow arbitrary references or rewrite identifiers during import.
Apply the same authorization, type and integrity rules that govern the
destination. Report results in JSON. A client cannot infer completion
from the number of bytes uploaded.

| Parameter | Default | Meaning |
|---|---|---|
| `dryRun` | `false` | Validate and report what would happen without publishing any changes |
| `segmented` | `false` | Start a resumable import of one file |
| `conflict` | `fail` | Stop on conflict, `skip` the conflicting record or request `replace` |

##### Requirements

###### [data-only-preflight] Verify the entire transfer before writing

Detect the mode solely from the opening, without an import switch.
Reject unknown or contradictory openings, missing required fields,
invalid framing, tombstones, `current: false` and malformed or duplicate
manifest entries with 400 `invalid-parameter`. Never fall back to whole restore.

For data-only stage bytes privately through the verified end and clean
final transport completion, including for segmented uploads. Bind the
opening and mode to upload state. A 202 acknowledges receipt only.
Report `acceptedThrough: 0` on non-atomic commit receipts and omit it
for atomic uploads and previews. No prefix can commit during receipt.
Apply the same checks to preview and independently to each new commit,
even after successful preview and under `skip` or `replace`:

1. Verify every record, including conflicts. With absent `authority`
   preserve the ad hoc identity even under an installed namesake.
   Never run shorthand lookup or convert between namespaces. Apply
   [Core admission](packages/core/core.lumen.md#ad-hoc-write-preserve-ad-hoc-identity-across-edits)
   and reserved-name and authorization checks. Refuse new ad hoc
   admission or revival without `scope.adHoc: true` with 501
   `capability-not-supported` before writes. Disabled admission alone
   does not forbid edits to existing live ad hoc data. Never interpret
   opaque ad hoc JSON through a namesake schema.
   For declared types require the exact installed authority and member
   path. Derive the full closure from trusted destination installations.
   Compare every §6.1 entry and effective type binding. Reject missing, extra, ambiguous, divergent or untrusted
   requirements. Never fetch, install, activate or create aliases.
   Apply the export role exclusions to incoming and occupied identities,
   including retired identities. Never overwrite installation state.
2. Validate authorization, restore constraints and conflicts. For a
   possible commit check integrity against the prospective snapshot
   after conflict handling, including retained values on skip. For
   `fail` still check file safety and dependencies throughout before
   reporting the first ordinary conflict. Preserve ordinary current-state
   counts and conflict positions. Do not delete omitted records.
3. On export and import inspect references identified by the effective
   contract, including inherited and nested values. Never guess from
   JSON shape. Require record IDs without explicit scope. Preserve source
   revision evidence. For references with absent or null scope require
   an unpinned target in this file, live
   and type-compatible at the source and in any publishable result.
   Accept forward and mutual references. Refuse a target skipped for
   conflict, even if a namesake exists. This bounded mode excludes
   dangling local references, references to omitted bindings and all
   local pins. A new destination revision cannot prove pin identity.
   Refuse explicit scope URLs naming the source on export or import,
   and those naming the destination on import. Include aliases in
   these checks and refuse uncertain locality. Preserve proven foreign and `uri`
   references unchanged without following them. Never rewrite a reference.

Refuse unsafe data or dependency failures with 409
`referential-integrity` subject to §3.8. Do not treat them as skippable
conflicts. Complete preflight before even tentative resource writes.
Preview and preflight failure leave all state untouched apart from
transfer receipts and staging. After successful preflight apply ordinary
[import progress](#import-progress) rules. Guard the verified dependencies,
authorization and reference assumptions through each publication. Stop
on drift before publishing affected work. Atomic failure publishes nothing.
Non-atomic failure may retain only a durably resolved, independently
valid prefix. Publish mutually dependent rows together as needed.
Report actual counts and conflict positions for that prefix, including
`acceptedThrough` on a partial commit report. On a Problem after progress
include that report as `partialReport`. Never advance through staged work.
Protected receipt replay retains its original result.

###### [import-record-identity] Report each resource record by position

Count resource records starting at one. Report each conflict at its
file position, even if several revisions share an ID. In a dry run
the counts are predictions. Validation creates no revision, publishes
no change and reserves no ID. Concurrent writes can change the real
outcome. Reapplying an identical record is harmless. The same pinned
identity with different stored state is a conflict. Replacement can
never change what an existing pin means.

Compare normalized JSON recursively by value. Object member order does
not matter. Array order does. Compare numbers exactly as in
[list predicates](#list-predicates), even inside records. Never conflate
a missing field with null, a boolean with a number or a string with either.

For each valid current-state record, compare the state that would be
stored under the destination's restore rules with the current state at
that ID. Use the same comparison for preview, commit and replay. Resolve
the effective schema and normalize the input before comparing. For
example, an inverse computed at the source may differ even when all
stored values match. Apply the following policy to that comparison.

| Destination at this ID | `fail` (default) | `skip` | `replace` |
|---|---|---|---|
| Missing | Create | Create | Create |
| Live, identical stored state | Unchanged | Unchanged | Unchanged |
| Live, different stored state | Stop on conflict | Skip this record | Request an update |
| Retired | Stop on conflict | Skip this record | Request revival |

A skipped record leaves the destination intact. An unchanged record
creates no revision or event. A difference or retirement is a conflict
even under `replace`. Replacement MUST respect destination authorization,
identity, type and integrity rules. Refuse a disallowed update or revival.
Revival continues the permanent identity and preserves the tombstone and
earlier pins. Never treat retirement as absence or rewrite a retained
revision. History imports follow the separate faithful restore rules.

###### [import-file] Require valid framing

Receive `records` as one logical JSONL file. Initial import options are query parameters. Refuse unsupported media with 415 and malformed framing with 400. A completed evaluation returns a JSON ImportReport with the conflict positions. Stop on the first conflict under `fail` after any required data-only preflight. Under `skip`, skip the entire conflicting source commit for history or the conflicting record for current state. Replacement still respects identity and integrity constraints.

A current-state file MUST NOT repeat a logical ID, even with identical
content or different source revisions. Reject a second occurrence with
400 `invalid-parameter` and identify both one-based resource positions in Problem `detail`.
This is invalid input under every conflict policy, including in preview.
Never skip or replace a duplicate. A preview or atomic import publishes
nothing on this error. A non-atomic import stops on detection and may
retain only an already committed valid prefix under the progress rules
below. This restriction is per file. It permits replay of the entire
file and does not apply to multiple revisions in a history file.

###### [import-segments] Transfer one backup over several requests <a id="segmented-import"></a>

An importer MUST advertise any fixed per-request resource record and
byte ceilings in `intrinsics.import.maxRecords` and `maxBytes`. These
positive bounds apply to a single-file request and to each segment.
Count resource records only. Count UTF-8 JSONL bytes after content
decoding, including framing and line endings. Reject an oversized request
with 413 `request-too-large` before accepting any part of it. Preserve
earlier progress. A 413 consumes neither the first key nor a continuation
position. The sender may repartition that unaccepted input at whole
line boundaries and send a smaller segment at the same position.
Never split a line to fit a bound.

Only the presence of `intrinsics.import.segmented` offers segmented
upload. Otherwise reject `segmented=true` with 501
`capability-not-supported` before effects. Keep the single-file route.
Start with `POST /-/import?segmented=true` and exactly one fresh
`BDP-Import-Key` header using the [IdempotencyKey](packages/core/wire.lumen.md#idempotencykey)
syntax only. The recovery interval below applies instead of the Call
retry window. The key identifies the first request for retry only.
Reject a missing,
malformed or repeated key, or its use outside that first request or
its retries, with 400 `invalid-parameter`.

Send consecutive whole lines of the original file as `application/jsonl`.
Only the first segment contains the opener. Only the last contains the
trailer. A single segment may contain both, even for an empty backup.
Each nonfinal segment contains at least one resource record. The final
segment may consist of the trailer alone. A sender MAY relay export
segments unchanged or regroup whole lines within the destination limits.
If even the smallest legal first request exceeds an advertised bound,
return 413 `request-too-large` without consuming a key or position.
This includes an opener that fits alone but cannot fit with the first
resource, or with the trailer for an empty backup. Do not send an
opener alone. If no supported transfer fits, report the limit.

Concatenation MUST yield exactly one file, including both metadata bags.
Keep one set of record positions and one closing count across all parts.

For segmented import, the service MUST receive the complete HTTP request
body and verify clean transport completion before publishing any effects
from that request. It may stage complete lines privately as they arrive.
If receipt is interrupted, publish nothing from that attempt, consume
neither its key nor its position and preserve earlier accepted progress,
including any committed prefix. Retry at the same position with the
complete segment. This applies even if the last byte received ended a
valid JSONL line.

A clean transport end establishes receipt only. Malformed input in a
fully received request follows the framing and partial failure rules
below. After receipt a non-atomic importer may publish valid prefixes.
Neither a segment nor the entire file needs to commit as one unit
unless the applicable atomicity rules require it.

After accepting a clean nonfinal request that can continue, return 202 and a JSON
[ImportProgress](packages/core/wire.lumen.md#importprogress). Its
`receivedThrough` is the last consecutive resource position retained
for recovery. For a non-atomic commit include `acceptedThrough`, using
the progress rule below. It cannot exceed `receivedThrough`. Omit it
for a preview or atomic upload. Acknowledgement alone proves neither
publication nor completion.

```json
{"receivedThrough":100,"acceptedThrough":99,"next":"https://example.org/blog/-/imports/t2"}
```

POST the next part to that exact absolute URL under the same origin
and scope mount at `/-/imports/{token}`. The token is a single opaque
segment. Reject userinfo, fragments and a changed origin or mount before
sending data. Never append options, follow a redirect or use a Page GET.
Bind the transfer to the initiating account and scope, selected version,
source snapshot, effective request context and original options. Check
authorization anew before each acceptance, publication and replay.
Client-supplied credentials terminate at the addressed service. Send
`Cache-Control: no-store` on all import responses.

Apply the existing conflict, history, preview, atomicity and partial
failure rules to the concatenation. A segment boundary never closes a
source transaction or permits publishing an invalid prefix. Carry pending
references and unfinished transactions across requests. Never require
an open database transaction between requests. Only a verified trailer
and clean transport end can complete the backup. Return one final 200
ImportReport for the whole evaluation. A failed evaluation may stop early
under the existing rules. An evaluated fail conflict ends the transfer
with its 200 report. Whole backup may do so before the final segment.
For data-only defer conflict settlement until whole-file preflight
succeeds, even if the first record conflicts. Return no successor.
Replay the terminal receipt if the response is lost. Never count such
a stop as complete delivery.
Without the trailer an abandoned transfer remains incomplete even if
every resource has been published.

###### [import-segment-retry] Recover the same step without repeating effects

Before sending, retain the first key or supplied URL, exact decoded body
bytes, request options and explicitly supplied service request metadata.
Bind that metadata at first acceptance for the entire segmented transfer.
Every subsequent position and retry MUST supply the same keys and
decoded values. Compare before applying defaults, so omission differs
from an explicit default. Use [JSON value equality](#list-predicates)
recursively, preserving types, null and array order. Object order and
equivalent JSON escapes do not matter. A mismatch is a bare 400
`invalid-parameter`. Keep the position, receipts and effects unchanged.
The body still requires exact byte equality on retry.

After a lost acknowledgement retry that same
POST, including for the first and final segments. Each issued URL addresses
a single position. Serialize contenders for each position. Bind the first
key within the destination scope, caller and version. Persist accepted
progress and its retry evidence consistently with any effects. Within
the advertised recovery interval an identical retry MUST return the
original status, progress and same next URL, final report or terminal
failure without advancing or republishing anything. A conflicting reuse
of a bound position or key returns 400 `invalid-parameter` without
changing the saved response. A truncated request never consumes a
position. Reject attempts to change options. Acknowledging a later
position never resets the transfer to an earlier one.

A malformed first LF-terminated record without any durable prefix is a
400 `malformed-request` refusal, without accepting the segment.
Once an earlier prefix is durable, a framing failure with a partial
report is terminal. Bind and replay it. Without durable progress a
framing or validation refusal before acceptance permits correction
at the same position with the original options. After acceptance bind
terminal outcomes as well as successes, including a failure with a
partial report. Retry cannot refresh protection. Persist the evidence
across restart of the same scope, including the bound input, progress,
effects and saved replies. Volatile state alone cannot support this
promise across restart. Destruction of a temporary scope ends that
scope, not a retryable transfer into a different scope.

Advertise a positive `segmented.minLifetimeSeconds`. Protect the first
key from initial acceptance, each next URL from first issuance and
each saved response from settlement for at least that interval.
Keep the key or URL usable for replay until its saved response loses
protection, even if the original admission deadline has passed.
For example, with a 60-second guarantee, a URL issued at second 0
and settled at 59 MUST replay the final report at second 61.
Keep unsettled attempts protected. Clients measure conservatively from the
start of the corresponding POST. A retry does not extend a deadline.
Refuse expired continuations with 410 `cursor-expired`. Never replace an
expired or uncertain transfer automatically. After losing recovery
protection, reconcile published state before starting over with a new
key. Discard abandoned staging without rolling back valid published
prefixes. A server unable to prove the result of accepted work MUST
report uncertainty under [§3.6](#s3-6), never silently execute it again.

For an issued successor measure the client lower bound from the start of
the request that first elicited it. For a receipt use the start of its
original POST. Delayed delivery can consume either interval.

###### [import-current-counts] Count current-state outcomes <a id="import-current-counts"></a>

For a current-state file the service MUST include `created`, `updated`
and `unchanged` in every ImportReport, including zero counts. Classify
each successfully applied resource record once against destination
state immediately before that record. Compare the stored state that
would result after the current-state restore rules below. A difference
only in computed values cannot turn an unchanged replay into an edit.

- `created` counts new resources.
- `updated` counts existing resources whose stored state changes.
- `unchanged` counts identical replays that require no change.

Exclude skipped conflicts, unresolved records and rolled-back work.
For a partial result count only outcomes in the committed prefix.
For `dryRun`, predict the same three counts under the selected conflict
policy without publishing writes or reporting `acceptedThrough`.
For current state require `imported = created + updated + unchanged`,
including predictions and partial reports. Count skipped conflicts
separately. For a history file omit all three fields.

Under `replace`, a completed evaluation MUST report the position of
each conflicting record in `conflicts` in both preview and commit.
Count each successful update or revival once in `updated` and never
in `skipped`. A preview counts predicted successes the same way.
For example, if only the third of five records differs or is retired,
a successful replacement reports conflict ordinal 3, one update and
four unchanged records. A fresh import against the resulting state
reports five unchanged records and no conflicts. Replaying a protected
segment receipt returns the original report without reevaluating it.

For an evaluated `fail` conflict return HTTP 200 with the report, even
when nothing can commit. For example, A is new, B differs and C is new.
Only B exists initially. An atomic attempt and its preview leave B alone
and report `{"imported":0,"created":0,"updated":0,"unchanged":0,"skipped":0,"conflicts":[{"ordinal":2,"id":{"id":"B"},"reason":"different"}]}`.
A non-atomic commit publishing A before B leaves A and the original B
and reports `{"imported":1,"created":1,"updated":0,"unchanged":0,"skipped":0,"conflicts":[{"ordinal":2,"id":{"id":"B"},"reason":"different"}],"acceptedThrough":1}`.
Its preview predicts the same counts without `acceptedThrough` and
changes nothing. Neither attempts C. Do not count staged work or predict
rolled-back creations.

###### [import-history-counts] Count logical identities and revisions <a id="import-history-counts"></a>

For a history file the service MUST include both counts in every
ImportReport, including zero counts. Omit both for current-state files.

- `identities` counts distinct resource IDs in the accepted history.
- `revisions` counts distinct (ID, revision) pairs in that history,
  including tombstones. A revival under the same ID adds a revision
  without adding an identity.

Count each accepted pin once per file, including identical overlap with
the destination. The counts describe the history covered by this import,
so an identical replay can report the same coverage with no new writes.
Exclude skipped source transactions, unresolved records and rolled-back
work. For partial results count only the committed prefix. For `dryRun`
predict the same counts under the selected conflict policy. These totals
do not replace conflict positions or the file position in `acceptedThrough`.

###### [import-inception] Separate ordinary writes from faithful restore <a id="import-inception"></a>

For current state, resolve the destination type before interpreting
properties. Disregard supplied computed values only where the effective
schema, including inherited declarations, identifies them as computed.
Recompute from destination state. Never infer this treatment by name.
Validate unknown properties under the applicable schema. Do not
silently discard them.

Preserve authorized stored read-only values subject to explicit restore
rules of the type. Refuse unauthorized attribution. Never assign the
importer as a substitute author. Source attribution grants no authority
at the destination. Apply the same rules in preview, commit and replay. Ordinary write restrictions still apply
outside restore.

Mint a destination revision where versioned for each actual
change with `inception: "import"` and destination commit facts. Retain
source provenance separately from the authenticated importing principal.
When creation evidence is available from the source, preserve it across
current-state restore independently of the destination write. When
unavailable, do not manufacture it from the last source writer, import
request or importing principal. Source evidence grants no authentication
at the destination. Never present a source token as the destination
revision by assignment.

Even when local provenance is disabled, preserve supplied authorized
source evidence independently or refuse the unsupported restore with
501 `capability-not-supported` before accepting the affected work.
Never silently drop evidence.

###### [import-faithful] Preserve the meaning of every restored pin

A history file requires `import.history: true` and authorization for
faithful restore. Refuse unsupported history before applying records
with 501 `capability-not-supported`. Never downgrade it to ordinary
import. Restore the exact IDs, revision tokens, original predecessor
links, transaction grouping, timestamps, inception, provenance,
read-only stored values and tombstones. Preserve references verbatim,
including foreign and pinned values. Do not dereference them by default.
Recompute derived values. The source history MUST mark exactly one
head per ID. Reject missing commit identity or ambiguous heads.

Accept identical overlap and compatible extension. Refuse a divergent
successor or replacement of an existing pin, even with `replace`.
Do not rewind a newer destination head on replay. An incompatible store
must decline faithful restore. A restored scope need not share the
source's change log, credentials or idempotency journal.

###### [import-progress] Recover at complete source commits <a id="import-progress"></a>

For history, always validate and apply a source transaction as a unit.
Stage through its final member before publishing anything in that
transaction. A new transaction token or a verified closing record
delimits the group. Never split it on a conflict or transport break.

For current state, keep each resource record as the unit of conflict
handling and reporting. Apply the conflict policy before checking
integrity against the prospective destination. A skipped record
contributes no change. Check required references against what will
actually exist, including retained destination values. Support forward
references and legal mutual references in arbitrary file order. Do not
impose a liveness check on ordinary references that may dangle.

With `import.atomic: true` validate the entire file before publishing
all or none. For current state check the resulting snapshot, even if
an intermediate record alone would violate integrity. A non-atomic
import may instead leave a committed prefix. Each published prefix
MUST independently satisfy integrity. Stage consecutive records together
as needed and publish them as one change to visibility. Preserve file
positions and required relative ordering. No particular staging
algorithm or in-memory file buffer is required. Never treat an
interrupted upload as a boundary or report it as a success.

If framing fails after durable progress in a non-atomic import and a
response can still be sent, return a 400 `malformed-request` Problem as
`application/problem+json`. It MUST carry an ImportReport in
`partialReport` for exactly the resolved prefix. Include the one-based
`offendingRecord` for a known bad resource record. Exclude the opener
and trailer from numbering. A missing trailer or incorrect final count
fails the import even when every resource has committed. Do not count
staged or rolled-back work. Atomic imports and previews publish nothing
on framing failure.

For example, start empty with four current records in order A, B, C, D.
Only B requires a live C. A non-atomic importer may advance
`acceptedThrough` from 1 to 3 to 4 by publishing B and C together.
It MUST NOT expose the prefix ending at B. If C cannot be resolved,
neither B nor later rows may become visible across that gap.

In a non-atomic partial report include `acceptedThrough`, the number of
leading resource records durably resolved, including explicit skips.
Zero means none. Never advance through a partially applied transaction.
Omit this field for previews. The caller may resubmit the same complete
file. Compare stored state before applying each unit, ignore identical
replays and never mint a revision for unchanged content. If a receipt
is lost, reconcile current state before attempting replacement. A count
alone cannot establish that the entire backup was applied.

#### Example

A dry run over the empty backup in [§6.1](#s6-1) uses
`POST /-/import?dryRun=true` and returns the following report.

```json
{"imported":0,"skipped":0,"conflicts":[],"created":0,"updated":0,"unchanged":0}
```

For example, preview three current-state records against a destination
with one missing ID, one different live value and one identical live
value. With `conflict=replace` and permission to update, predict
`created: 1`, `updated: 1`, `unchanged: 1`, `imported: 3` and `skipped: 0`.
With `conflict=skip`, predict `created: 1`, `updated: 0`, `unchanged: 1`,
`imported: 2` and `skipped: 1`.
A completed replay of two unchanged records gives `imported: 2` and
`unchanged: 2` with no new writes.

A partial history restore that accepts two revisions of the same ID
before stopping at the next transaction returns this report.

```json
{"imported":2,"skipped":0,"conflicts":[],"identities":1,"revisions":2,"acceptedThrough":2}
```

### 6.4  Snapshot consistency and change replay <a id="s6-4"></a>

1. Request a complete export. Suppose the opening record contains
   `changeEpoch: "e1"` and `changeOrdinal: 42`.
2. Stage the records, verify the closing count and complete the baseline.
   Commits during transfer cannot move the cut.
3. Read `GET /-/changes?epoch=e1&after=42`. The first available change might be
   45. Use SSE to stay connected or JSONL for a finite catch-up.
4. To replicate atomically, require a source implementing
   [transaction markers](#s4-5) and a destination able to commit a group
   atomically. Start at a known boundary. Buffer a transaction until its
   final visible event. Publish the group and its checkpoint together.
   After interruption discard volatile partial work and resume from
   the last published boundary, or durably retain the pending prefix
   with its own receive position. Never publish that prefix alone.
5. On expiry, missing markers, a changed transaction before completion,
   loss of a pending prefix or broken view continuity, stop and recover
   from the last proven boundary or establish a new baseline. Without
   those guarantees decline atomic replication.

This procedure assumes the same source scope and visibility throughout.
An export alone cannot promise that the log will retain the cut until
the transfer finishes.

### 6.5  Incremental observations without a complete log <a id="s6-5"></a>

A client can synchronize selected current values without revision history.
For a durable feed, use [the snapshot procedure](#s6-4) when available.
Bind `after` to the same epoch, source scope and visibility. Stop and establish a
new baseline on expiry, loss of continuity or a change of endpoint that
cannot prove continuity. An ordinal is local to its epoch even when scope IDs match.
Durably apply an event or record its pending work before advancing.
A transaction token groups events but does not prove receipt of the
complete transaction. This procedure alone promises no atomic replay.

With only [List](#s4-3) and [Show](#s4-2), start fresh List reads to discover new IDs. Revalidate previously paired resources
individually. Compare the fields owned by the mapping against the last
confirmed observations at both ends. If both changed incompatibly,
preserve both observations for resolution. For reusable IDs, require
independent evidence of identity continuity before updating a pairing.

An omission, 404, access failure or incomplete walk MUST NOT by itself
cause a corresponding deletion. A disclosed 410 `resource-retired` establishes
retirement of that permanent ID. Propagating it requires separate policy. A scan may
miss intermediate edits. Never advance a change-log checkpoint from a
list position, local clock or largest observed modification time.

## 7  Capabilities and conformance <a id="s7"></a>

### 7.1  Mandatory behavior <a id="s7-1"></a>

The document returned by `GET /-/capabilities` separates scope-wide traits from
the intrinsics supported here. The presence of an optional intrinsic means the service offers
it. Absence means unsupported. A supported intrinsic may still deny access.

Every HTTP scope MUST support all four discovery GETs in [§4.1](#s4-1),
Show and List. Each authorized inventory read returns 200, even when
empty. In that case return `[]` for JSON, zero lines for JSONL and the
empty index for Markdown. Either inventory can be empty independently. A read-only service needs no invocation engine. Every implementation must support the default response for each offered route and both collection encodings where specified. Authentication cannot convert the absence of a capability into a successful empty result.

##### Requirements

###### [capabilities-document] Expose the live capabilities document

Every scope MUST serve `GET /-/capabilities`. The discovery link
MUST resolve to this mounted endpoint. JSON returns the Core
`Capabilities` record directly, with no resource envelope. This is a
discovery document. It has no resource ID, revision, Show selection or
entry in resource lists, type inventories or exports. Services MUST NOT
install a `sys/capabilities` resource for this purpose. HTTP validators
remain available. Preserve the complete authorized record in Markdown
front matter under the rules of [§3.2](#s3-2).

###### [capabilities-markdown] Show supported features and limits

Render a readable Markdown summary of the visible scope traits, offered
intrinsics and their declared limits. Preserve explicit values, including
false. An absent maximum supplies no bound to print. Do not infer limits
for individual Calls. For example, the [document below](#s7-3) advertises a List result maximum of 500
and a revisions maximum of 100, with a separate page ceiling of 100.

```markdown
# Capabilities

Durable storage, versioned revisions, permanent IDs, provenance supported.

- Show
- List (up to 500 matches per result)
- Revisions (limit up to 100)
- Changes (SSE supported)
- Types
- Operations
- Call
- Pages (up to 100 items, links valid for at least 300 seconds)
```

### 7.2  Scope capabilities <a id="s7-2"></a>

Persistence, revision policy, ID reuse and provenance support apply to
the scope as a whole.

##### Requirements

###### [scope-capabilities-versioned-requires-permanent] Keep versioned IDs permanent

A versioned scope MUST advertise permanent IDs. A reusable scope MUST be unversioned. List only supported stored classes in `storageClasses`. Every scope supports intrinsic resources.

Every scope MUST declare the boolean `scope.provenance`. A versioned
scope MUST set it to true. An unversioned scope MUST explicitly declare
true for [stored-state provenance](#s2-4) or false to opt out. Recording
provenance does not require offering revision history.

Advertise admission of new ad hoc resources with `scope.adHoc: true`.
False or omission disables admission. This service capability applies
equally to [Core writes](packages/core/core.lumen.md#ad-hoc-write-preserve-ad-hoc-identity-across-edits)
and Markdown authoring. It grants no permission and says nothing about
the presence or visibility of existing ad hoc resources.

### 7.3  Intrinsic capabilities <a id="s7-3"></a>

Advertise `intrinsics.export.dataOnly` and `intrinsics.import.dataOnly`
independently. Only true offers that direction. Import atomicity is independent.
Clients MUST require a valid offer before
sending a data-only request or file. A service receiving an unsupported
selection or data-only opening MUST refuse with 501
`capability-not-supported` before effects. Never rely on a legacy peer
to recognize an added query parameter.

An empty capability record declares support without additional options. Read limits constrain a single response. Data-only limits cover a logical file. An absent maximum does not advertise a bound.

##### Requirements

###### [capabilities-presence-means-support] Make discovery reliable

Declare the offered routes in `intrinsics`. Its optional sibling `pages`
applies uniformly to all [paged transfers](#pages), including Calls.
Omission of this policy does not disable a required offer.
Supply both positive integer fields when advertising this policy. Omission
advertises neither a ceiling nor a minimum lifetime. It does not disable paging.

Always include `show`, `list`, `types` and `operations`. Offer each optional intrinsic exactly when its key is present in `intrinsics`. Installation alone cannot enable it. An absent optional intrinsic MUST yield 501 `capability-not-supported` when requested. A service advertising revisions must support versioned state. An advertised maximum must be positive.

#### Example

This document describes a versioned service with calls and live
changes. It offers no backup transfer capability.

```json
{
  "scope": {
    "storageClasses": ["durable"],
    "revisionModel": "versioned",
    "idModel": "permanent",
    "provenance": true
  },
  "pages": { "maxPageSize": 100, "minLifetimeSeconds": 300 },
  "intrinsics": {
    "show": {},
    "list": { "maxResultSize": 500 },
    "revisions": { "maxLimit": 100 },
    "changes": { "sse": true },
    "types": {},
    "operations": {},
    "call": {}
  }
}
```

### 7.4  Conformance obligations <a id="s7-4"></a>

A service claim identifies a scope, protocol version and capabilities.
Test the mandatory reads first, then each advertised route, format and
limit. Exercise refusals for unadvertised features and unauthorized
requests. A client claim covers its actual encodings and recovery paths.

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
after all expected items but before transport completion. The client must report
the outcome as unknown.
