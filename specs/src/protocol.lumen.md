---
distribution: BDP
status: candidate
implementation: partial
---

# BDP Protocol

Start at the public scope URL. Every HTTP service offers root discovery,
capabilities, the two descriptor inventories, the flat ID walk and
individual resource reads. Other intrinsics are optional.

**Draft specification** · [Contents](#contents) · [Wire formats](packages/core/wire.lumen.md)

Paths are relative to the scope base. The first format is the default when
`Accept` is absent. For explicit preferences see [§3.2](#s3-2).

| Method and path | Selection | Success value | Format |
|---|---|---|---|
| [`GET /`](#s4-1) | — | Service overview or ServiceDescriptor | Markdown, JSON |
| [`GET /-/capabilities`](#s7-1) | — | Features and limits or Capabilities | Markdown, JSON |
| [`GET /{id}`](#s4-2) | `revision` | rep&lt;T&gt; or projection | [Depends on resource](#s4-2) |
| [`GET /-/pages/{token}`](#pages) | Supplied next link | Page | JSON, Markdown |
| [`GET /-/list`](#s4-3) | `after`, `limit`, predicates, `pageSize` | Array of current representations | JSON, JSONL |
| [`GET /{id}/-/revisions`](#s4-4) | `after`, `limit` | Array of retained representations | JSON, JSONL |
| [`GET /-/changes`](#s4-5) | `after`, `limit` | ChangeEvent records | JSONL, optional SSE |
| [`GET /-/types`](#s4-6) | — | Index or installed type representations | Markdown, JSON, JSONL |
| [`GET /-/operations`](#s4-7) | — | Index or installed operation representations | Markdown, JSON, JSONL |
| [`GET /-/export`](#s6-2) | `history`, `limit`, `after` | Backup file or segment | JSONL |
| [`POST /{opPath}/-/call`](#s5-2) | JSON or JSONL | Reply, presentation, page or item stream | JSON, Markdown, JSONL or SSE |
| [`POST /-/import`](#s6-3) | JSONL backup, `dryRun`, `conflict` | ImportReport | JSON |

See [pages](#pages) for the pageSize override to the table.

An intrinsic is a protocol entry point with a fixed HTTP binding.
Call invokes a callable resource at its resource ID when the service
offers Call and the caller has permission.
The [Core wire formats](packages/core/wire.lumen.md) define the exact
record shapes. Each requirement below has a stable ID. Within a requirement,
an unqualified instruction to an implementation has the force of MUST.
An unqualified prohibition has the force of MUST NOT. Conditions and
explicit qualifications still apply. SHOULD expresses a recommendation
and MAY grants permission. Examples, explanatory walkthroughs and
blocks marked **Open** impose no requirements, even when they give
instructions to the reader.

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
  - [5.2 Call · `POST /{opPath}/-/call`](#s5-2)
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

An ID can span segments. The existence of `projects/acme/issues/42`
implies neither a stored `projects/acme` nor an ownership relationship.
An identifier is unique within its scope. Use the pair of scope and ID when comparing identities across stores.

##### Requirements

###### [scope-three-forms] Resolve an ID in its stated scope

A reader MUST interpret absent or null scope locally, a BDP URL relative to that store, and `"uri"` as an absolute URI in the ID. Never silently substitute the local store for another scope.

###### [id-no-hyphen-segment] Reserve the action fence

A resource ID within a BDP scope MUST NOT contain a segment equal to
`-`. This applies to assigned and requested IDs, installed addresses,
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

### 2.3  Storage classes and resource lifetime <a id="s2-3"></a>

A versioned scope has permanent IDs. Deletion creates a tombstone
with `retired: true` and `body: null`. An unpinned read of the retired ID
returns 410. A pin to the tombstone reads that untyped revision. A pin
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

Reject unknown actions with 404. An unsupported method on a known target returns 405 with `Allow`. Decode a query parameter exactly once. Reject malformed or repeated scalar controls with 400.

##### Requirements

###### [url-action-fence] Distinguish IDs from actions

A service MUST NOT treat an ID as a Protocol action or artifact solely
because it begins with `bdp/`. Preserve the scope prefix. Recognize
actions only at the raw fence, then decode each target segment once.
Reject a segment decoding to `-` (including `%2D` or `%2d`) with 400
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
| `jsonl` | `application/jsonl` | One JSON value per line |
| `sse` | `text/event-stream` | One JSON value in each dispatched event |
| Problem | `application/problem+json` | A refusal outside an invocation |

When `Accept` is present, use the most specific matching media range to determine each offer’s
quality. Exclude zero-quality offers. Choose the highest remaining
quality, breaking ties in offered order. If no offered format is acceptable, return 406.
Use the route default only when `Accept` is absent. For discovery and
projected Show responses the explicit tie order is JSON, JSONL when
offered, then Markdown. Thus `Accept: */*` selects JSON on those reads.
For other routes a missing `Accept` selects the first offer unless the
route defines a different default. A POST with missing or
unsupported request media fails with 415. Negotiate before dispatch.

##### Requirements

###### [browser-format] Choose a GET representation by URL

For GETs a single `format` query parameter selects the response in
place of `Accept`, including when a browser supplies its own preferences.
Use the exact lowercase names from the table above. A repeated or empty
parameter gives 400 `invalid-parameter`. An unknown or unavailable
format gives 406. This includes `format=jsonl` and `format=sse` on a
page. Reject `format` on POST with 400. Without the parameter apply
normal media negotiation. Error responses retain their usual encodings.
The common control applies even where a GET has no route parameters.

For discovery Markdown, put the complete authorized JSON value in
front matter using [Model's JSON or block YAML rules](packages/model/model.lumen.md#markdown-projection).
Keep the discovery structure inline. Preserve structure,
order of arrays, scalar types, false, null and empty values. Never
include hidden or unselected fields. The overview remains a discovery
document. Its links work under the public mount. Read structured data
from the front matter, never by scraping headings, summaries or links.
For index and capability illustrations showing only the rendered
section, the same front matter requirement applies.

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
| `Content-Type` | Both | Actual body encoding |
| `BDP-Meta-*` | Both | One declared scalar value per field |
| `BDP-Request-Metadata` | GET request | One JSON object for undeclared request keys |
| `Authorization` | Request | Credentials for this service |
| `If-None-Match`, `ETag` | Request, response | Conditional read and validator |
| `Last-Event-ID` | Request | Resume a change subscription |
| `Link` | Response | Service root on resource reads (`rel="service"`), next history window (`rel="next"`) |
| `Vary` | Response | Request headers affecting the representation |
| `Cache-Control` | Response | Reuse policy |
| `Retry-After` | Response | Suggested delay where retry is permitted |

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

Apply the same request defaults and checks on GET as on Call, with one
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

On HTTP Call, send the complete supplied metadata in the Request and
mirror explicitly supplied declared values in `BDP-Meta-*` fields.
Keep undeclared Call metadata in the Request only. Reject
`BDP-Request-Metadata` on a Call with a bare 400 `invalid-parameter`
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
On **every successful Page**, including the initial Call POST and each
continuation GET, services MUST send declared reply values using the GET
response fields above. Clients MUST check requiredness, uniqueness and
the declared scalar type before accepting the page. This applies to JSON
and Markdown, including empty and final pages. Never add metadata to
`items` or the Page object. An unsuccessful Call retains its ordinary
Reply obligations. A bare Problem has none.

Never transmit service values to an unrelated scope or reuse them for
another account. Metadata cannot replace credentials. Respect HTTP field
size limits and fail rather than truncate or silently drop a value.

###### [http-output-mode] Bind the standard preference to Accept

Use `Accept` alone for the response preference on GET and Call.
Reject reserved `outputMode` metadata and its header mirror with
400 `invalid-parameter`. An explicit CLI output mode requests exactly
one [media type](#s3-2). Negotiate before dispatch and return 406
if no offer is acceptable. A preference cannot add an offer.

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
| 502 | Upstream fault with no more specific mapping (`upstream-failure`) |

A dispatched domain failure uses 409 with a Reply as defined in [§5.4](#s5-4). For the three Call recovery cases that use 503, see [§5.8](#s5-8). A status alone cannot establish whether invocation occurred.

##### Requirements

###### [problem-response] Identify a refusal

A service MUST return a Problem for a failed intrinsic before dispatch. Its status MUST equal the HTTP status. Use the stable URI `tag:bdp.dev,2026:problem/<code>` for each protocol code. An intermediary error or invalid response cannot stand in for a Reply.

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
permission again on each continuation. Do not disclose hidden resources
through counts, descriptors or event payloads. For [Export](#s6-2), require
permission to back up the entire durable scope in the requested mode.
A caller allowed to read only published posts can list those posts
but MUST be refused an export when drafts are hidden from that caller.
This applies equally to anonymous and authenticated callers.

### 3.9  Cross-origin access <a id="s3-9"></a>

For cross-origin clients, explicitly allow the request headers a supported
read needs and expose response headers a reader needs for continuation.
An origin policy cannot confer permission to read or invoke a resource.

For allowed browser origins, answer preflight for the supported methods and necessary headers. Expose every response header specified by this protocol when present,
including on errors. In particular, expose `Link`, `ETag`, `Allow`,
`Retry-After`, `WWW-Authenticate` and advertised metadata fields.
Allow `BDP-Request-Metadata` and declared request fields on preflight
for GETs from permitted origins. Permit `Authorization` on preflight for supported authenticated reads and
Calls. The exposure rule requires no new header on the underlying response. Include `Origin` in `Vary` when the allowed origin varies. Never pair credentialed access with a wildcard origin.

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

All reads use the shared [HTTP rules](#s3). An array on a streaming route describes item order and type without requiring the service to buffer the body.

### 4.1  Discovery · `GET /` <a id="s4-1"></a>

Start at the public scope URL. Follow the capabilities link to learn
which reads the service supports. A client requesting JSON follows
`links.serviceMeta` with an explicit JSON request.
The root is public. Resources, inventories and capabilities may require
authentication. The optional `about` field describes the scope's purpose.
There are no route-specific query parameters.

##### Requirements

###### [discovery-media] Choose the discovery format

For each supported route, serve the following formats under [§3.2](#s3-2).
The last column gives the result for an explicit wildcard alone.

| GET | No `Accept` | `application/json` | `application/jsonl` | `*/*` |
|---|---|---|---|---|
| `/` | Markdown | Descriptor | 406 | Descriptor |
| `/-/capabilities` | Markdown | Capabilities | 406 | Capabilities |
| `/-/types` | Markdown | Array | Lines | Array |
| `/-/operations` | Markdown | Array | Lines | Array |
| `/-/list` | Array | Array | Lines | Array |

All four discovery reads MUST also accept explicit `text/markdown`.
Send `Vary: Accept` on negotiated responses, retaining other variation
fields. Keep validators specific to the selected format and caller view.
Use [§3.3](#s3-3) for JSON and JSONL. The discovery default does not
extend to List, revisions, changes, export or other collections.

Clients can request JSON explicitly or read the structured Markdown front matter.
For example, a CLI honoring `--output-mode json` requests JSON. A supported
`--output-mode jsonl` requests JSONL on either index. A client must not
silently replace an explicit format with the Markdown default.

###### [discovery-overview] Describe the service at its public root

Render a Markdown heading, the protocol version and the visible `about`
description when supplied. Link to `links.serviceMeta` and to each offered
index the caller can discover. Resolve links against the public scope root
including its full mount path ([§3.1](#s3-1)). Omit links the caller may not see.
An empty visible inventory is still an offered index.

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

###### [discovery-version] Identify the wire contract before use

For RC8 the root `ServiceDescriptor.version` MUST be
`0.2.3-rc.8`. Each incompatible candidate MUST use a distinct SemVer
prerelease. This value identifies the Protocol contract independently
of declaration versions, operation limits and implementation builds.
Read this string before applying a version-specific closed schema.
Clients and checkers MUST select a supported contract by exact version
or report an unsupported version before following protected links or
sending Calls. Never infer compatibility from the numeric prefix.
Legacy `0.2.3` cannot establish candidate support. Validate legacy
responses against an explicitly supported legacy profile.

###### [service-descriptor-root] Start from the scope URL

Every scope MUST serve `GET /` anonymously. The `links.serviceMeta`
target MUST be the absolute URL for `GET /-/capabilities` at this mount. A public
target returns 200. A protected target challenges missing credentials with 401 and `WWW-Authenticate`.
Recheck authorization for the selected account. Keep protected and
personalized discovery responses private with `Cache-Control: private, no-store`.
The optional `metadata` object contains public namespaced hints only.
Ignore unknown entries. Never use these hints as credentials or as
authority to send credentials elsewhere.

Where changes are offered, `links.changes` identifies the scope log.

A service SHOULD include `about`, a brief Markdown description of this
scope’s purpose. Clients MAY follow `links.serviceDoc` for more detail.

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

###### [login-client-methods] Support both acquisition methods

A generic client MUST support both methods. It can choose either
advertised method on a trusted mount before probing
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

A request without `Accept` could return these
headers and this body. The service also varies by browser origin.

```http
HTTP/1.1 200 OK
Content-Type: text/markdown; charset=utf-8
Vary: Origin, Accept
```

```markdown
---
{
  "version": "0.2.3-rc.8",
  "scope": "urn:uuid:67c6ab74-805d-46fc-9bbe-1b94de927765",
  "about": "Issue tracking and project coordination for the Gas Town repository.",
  "links": {
    "serviceMeta": "https://example.org/stores/a/-/capabilities",
    "changes": "https://example.org/stores/a/-/changes"
  }
}
---

# Service overview

BDP 0.2.3-rc.8

Issue tracking and project coordination for the Gas Town repository.

- [Capabilities](https://example.org/stores/a/-/capabilities)
- [Types](https://example.org/stores/a/-/types)
- [Operations](https://example.org/stores/a/-/operations)
```

The same request with `Accept: application/json` returns

```json
{
  "version": "0.2.3-rc.8",
  "scope": "urn:uuid:67c6ab74-805d-46fc-9bbe-1b94de927765",
  "about": "Issue tracking and project coordination for the Gas Town repository.",
  "links": {
    "serviceMeta": "https://example.org/stores/a/-/capabilities",
    "changes": "https://example.org/stores/a/-/changes"
  }
}
```

### 4.2  Show · `GET /{id}` <a id="s4-2"></a>

Read one resource. The optional `revision` query parameter specifies an
exact revision. For a resource envelope, send `Accept: application/json`.
JSON returns the whole representation unless the client sends `select`,
a percent-encoded JSON [selector](packages/core/core.lumen.md#show).
A client can use the JSON result’s `id` as a reference.

##### Requirements

###### [show-media] Negotiate a projected representation

For a successful Show of a current or pinned resource covered by
[Model Markdown Projection](packages/model/model.lumen.md#markdown-projection),
offer `application/json`
and `text/markdown`, in that order. If the request omits `Accept`, the
service MUST return `text/markdown`. For a present `Accept`, apply
[§3.2](#s3-2). Thus `application/json` requests JSON, `*/*` alone selects
JSON on a tie, and excluding both offers yields 406.

Resolve the requested state, enforce visibility and apply any supported
`select` before rendering. Render the visible properties as UTF-8 using the installed type’s
presentation metadata when available. Without it, preserve the structured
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
| `*/*` | 200 `application/json` |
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

Use the path as the ID and `revision` as the optional pin. A versioned live resource MUST include its resolved revision in the JSON envelope. The Markdown projection preserves the selected resource envelope in front matter under [Model projection](packages/model/model.lumen.md#markdown-projection). Return 404 for an unknown ID or unavailable revision, 410 for an unpinned retired permanent ID, and 400 for a revision request on an unversioned store.

#### Example

The representation in [§1.2](#s1-2) can be retrieved again with `GET /issues/42?revision=r7` and `Accept: application/json` while retained.

### 4.3  List · `GET /-/list` <a id="s4-3"></a>

Return whole current representations of visible resources in ascending
order of full ID, once per ID. Include system resources. Omit retired IDs.
There is one flat list. Beyond [simple predicates](#pages), filtering, projection, alternate sort orders and
graph navigation require a separate operation.

Compare the UTF-8 bytes of the stored ID in unsigned lexicographic order.
Use the same comparison for ordering and for the exclusive lower bound.
Decode the query value once. Do not compare percent-encoded spellings,
fold case, or order path segments separately. The bound need not exist.

##### Requirements

###### [list-live] Advance by full ID

Every HTTP scope MUST implement List. A service MAY require permission
to enumerate even when the caller can read individual IDs. Enforce
[authorization](#s3-8) before returning results. Apply caller visibility
before predicates and limits. Recheck it on every continuation.

An authorized walk with no eligible resources succeeds with an empty
result. A service MUST NOT report denial or lack of List support as a
successful empty walk. A gateway limited to lookup by ID cannot claim
scope conformance.

Return only IDs strictly greater than `after`, in ascending unsigned UTF-8 byte order. The bound need not exist. The server MUST return at least one item if any eligible ID remains. Each request sees live state. No cross-request snapshot is promised.

###### [list-window] Bound the window

Return at most the supplied positive limit, clamped to the advertised maximum. If omitted choose a positive window size. Reject invalid limits with 400. Each item MUST be a whole representation.

#### Example

For a scope whose visible IDs are `a`, `a/b/c`, `a/d` and
`sys/aliases/z`, a reader can proceed as follows.

| Request | IDs in the returned representations |
|---|---|
| `GET /-/list?limit=2` | `a`, `a/b/c` |
| `GET /-/list?limit=2&after=a%2Fb%2Fc` | `a/d`, `sys/aliases/z` |
| `GET /-/list?limit=2&after=sys%2Faliases%2Fz` | Empty |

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

A `ChangeEvent` carries an ordinal and timestamp. Resource events in
one transaction share its commit time and transaction identity. A resource event identifies the
subject and, when versioned, its new revision. Creation carries the
post-image. An update carries the post-image or a declared delta.
Retirement carries the tombstone identity and provenance. A reader unable
to apply a delta can read the pinned state where available. Unsafe calls
can also produce the frame events described under invocation.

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

When a write revives a retired permanent ID, publish a single
`created` resource event with the full fresh representation. Retain
the identity and any original `createdAt`. Do not inherit the retired
body, metadata or type. Where provenance is supported, record fresh
creation evidence with `inception: "revive"`. In a versioned scope
`previousRevision` names the tombstone. An edit to a live resource
produces `updated` even when it uses upsert. A new allocation at a
reusable ID produces `created` with inception `create` when recorded.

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
| `GET /-/changes?after=42` | JSONL through the head observed when the read began |
| Same request with `Accept: text/event-stream` | Catch up and follow new commits until disconnected |
| Either with `limit=10` | Stop after at most ten delivered events. JSONL can finish earlier at its starting head. |

### 4.6  Installed types · `GET /-/types` <a id="s4-6"></a>

Read the visible installed type descriptions. The only route parameter is [pageSize](#pages). The index links to each descriptor at its existing ID.

##### Requirements

###### [types-installed] Return each visible installation once

Include each visible installed type once per installed ID. Return complete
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

Read the visible installed operations. The only route parameter is [pageSize](#pages). Reading a visible description grants no right to invoke it.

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

Start in a browser with `GET /blog/-/list?type=Post&body.published=true&pageSize=8`.
Follow **Next page**. No prior discovery, cursor construction or request body is needed.

##### Requirements

###### [page-transfer] Select a bounded transfer

A single positive decimal `pageSize` requests pages on List, Types,
Operations, Revisions, Changes, Export and Calls returning a sequence or
stream. For a Call append it to the POST URL, outside the arguments.
Reject invalid sizes, duplicates and use on other result types with
400 `invalid-parameter` before execution. Without this control use the ordinary route framing. Page rules override the ordinary response framing,
window and offer tables only for this transfer. Keep input media checks
first. Offer JSON and Markdown, vary on Accept and reject incompatible
offers with 406 before dispatch. A page is finite even for an open stream.

When [Capabilities.pages](#s7-3) is present, the service MUST clamp
each positive `pageSize` to at most `maxPageSize`. A larger decimal is
valid even when it exceeds the implementation's integer range. Compare
before narrowing. The effective page size bounds one delivery only.
For example, a List with a logical limit of 250, `pageSize=400` and a
ceiling of 100 can deliver 100, 100 and 50 matches in successive pages.

Offer Markdown first on initial page GETs and JSON first on Calls.
On a continuation offer the previous page's media first. An explicit
`format` or negotiated preference can select the other offer. Carry
an explicit `format` unchanged in the next URL. A bare continuation
without a preference therefore preserves JSON after a JSON Call.

Without `pageSize`, JSON on List, Types, Operations and Revisions
remains a bare array. With it, return the Page object directly, even
for one page, an empty result or a Call. A paged Call uses its normal
request body. Read later pages by GET alone. No channel is created.

| Request under `https://example.org/blog/` | Successful representation |
|---|---|
| `GET /blog/?format=json` | Service descriptor |
| `GET /blog/-/types?format=json` | Array |
| `GET /blog/-/types?pageSize=8&format=json` | Page object |
| `GET /blog/-/operations?pageSize=8&format=markdown` | Markdown page |
| `GET /blog/-/list?type=Post&body.published=true&pageSize=8&format=markdown` | Markdown page |

A [Page](packages/core/wire.lumen.md#page) has a required array `items` of zero to the effective page size in whole ordered
elements and an optional absolute URL `next`. Omit the link
on completion. Never use null. A short or empty page can have a successor.
A service can bound work independently of output size. Advance the scan
on finite walks, including pages without matches. A quiet stream may
remain open. Only a successful page without a successor ends the walk.

```json
{"items":[],"next":"https://example.org/blog/-/pages/abc123"}
```

In Markdown serialize the entire page in front matter under [§3.2](#s3-2), including
the structured `items` array even when empty. Quote the absolute `next`
URL and repeat it as the final navigable link. Escape for each context. Omit
both on completion. Preserve existing discovery titles, descriptions
and member links. Render visible List entries as links to their Show
targets. Distinguish an empty intermediate page from an empty result.

```markdown
---
items: []
next: "https://example.org/blog/-/pages/abc123?format=markdown"
---

# Resources

No matches on this page.

[Next page](https://example.org/blog/-/pages/abc123?format=markdown)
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

Apply filters before logical limits. Page size bounds each delivery
independently of a requested total or operation ceiling. Preserve List
ID order and live semantics, Revisions and Export cuts, and Changes
ordinals and transaction markers. Carry entire export records as items
and reconstruct the original file in order. Do not combine outer page
links with route-specific next links. Never split an array-valued item.
A Call failure before a page is sent retains its ordinary unsuccessful
Reply. An interrupted page is incomplete.

> **Open** — Validate finite snapshot guarantees, stream
> abandonment, transfer of transaction receipts, and interactions with
> existing intrinsic window parameters before adoption.

###### [list-predicates] Narrow a bootstrap read

On `/-/list`, accept equality on `type` and direct scalar `body.FIELD`
properties. Apply type lookup and compare visible values before paging.
Require every predicate to match the same resource. For example,
`?type=Post&body.published=true` excludes both unpublished posts and
published resources of other types. Missing values do not match.
Reject malformed, duplicate and unsupported predicates with 400
`invalid-parameter`. Never silently broaden the request.

> **Open** — Exercise scalar quoting, exact versus inherited type
> selection and envelope field names separately. List retains full-ID
> ordering. Use a query operation for a date sort.

## 5  Invocation <a id="s5"></a>

### 5.1  The invocation model <a id="s5-1"></a>

A reflected intrinsic retains its fixed HTTP binding and MUST NOT be
dispatched through Call. A Call targets the operation resource’s path
in the scope. A client that knows the contract can invoke
it without first fetching the descriptor. The same rules apply to an
installed operation and to a callable created at runtime.

The service resolves the target, authenticates and authorizes the caller,
checks the request and negotiates delivery. Only then does it dispatch
the operation. Once dispatched, the operation settles once. A client can
lose contact before learning the outcome. Delivery of an item proves
neither commitment nor successful completion.

### 5.2  Call · `POST /{opPath}/-/call` <a id="s5-2"></a>

The path identifies the callable resource. Send a Request as JSON or as the first line of a JSONL upload. Receive a JSON Reply, a Markdown success or an item stream. See [pageSize](#pages) for paged results.

##### Requirements

###### [call-addressed-by-path] Use the operation address

The caller MUST use the operation’s actual path in the target scope. The service MUST support direct invocation without requiring a preceding descriptor read. Return 404 for an unknown target and 410 for a retired permanent target.

###### [call-success-always-200] Return successful results in the Reply

A successful call MUST return 200 even when it creates a resource. Return the created value inside the success outcome. Never send Location. Use the status mapping in [§5.4](#s5-4) for failures.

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

Before dispatch reject malformed arguments with 400, an unacceptable response format with 406 and an unsupported request encoding with 415. A pre-dispatch refusal MUST be a bare Problem with no Outcome. After dispatch communicate settlement in the Reply, except for Markdown, pages and item streams as specified in [§4.8](#pages) and [§5.5](#s5-5).

#### Example

A client with the address and input contract can send the [request in §5.5](#s5-5) in one round trip. A successful creation returns its value inside an HTTP 200 success Reply. The call itself does not redirect the caller or return a Location.

### 5.3  Arguments and request context <a id="s5-3"></a>

For `application/json`, send one Request. Each supplied parameter is a property
of `arguments`. Encode `seq<T>` as a complete array at its declared name. A `stream<T>` input requires JSONL.
The caller sends only the names and values it binds.

For example, a parameter `tags` of type `[string]` takes one array value.
A caller can send `"arguments": {"tags": ["bug", "urgent"]}`. With no
arguments, send `"arguments": {}`. The optional `idempotencyKey` requests
[retry protection](#s5-8). See the [complete request](#s5-5).

Provenance and metadata travel in the body. See [§3.5](#s3-5) for HTTP mirrors. The credential terminates
at the service. The caller's assertions cannot supply authenticated
identity or service-set commit facts.

##### Requirements

###### [call-input] Bind the Request

The caller MUST supply an `arguments` object. Omit `idempotencyKey`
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

For example, the [import operation](packages/core/wire.lumen.md#request)
can consume a backup after its control line and return a JSON report.

```jsonl
{"arguments":{"dryRun":true,"conflict":"fail"}}
{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a","changeOrdinal":0}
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

| Observation | Meaning |
|---|---|
| Bare Problem before dispatch | This attempt did not run. A retry refusal alone says nothing about the original attempt. |
| JSON Reply with success | HTTP 200, including a call that created a resource |
| Markdown success | HTTP 200 with a projected, settled value |
| JSON Reply with canceled | HTTP 200 with `outcome.kind` equal to `canceled` |
| JSON Reply with failure | HTTP 409 with the declared error E |
| JSON Reply with fault | The enclosed Problem supplies the HTTP status |
| Stream starts with HTTP 200 | Items can be consumed provisionally |
| Clean stream completion without error | Successful read |
| Terminal error | Failure, fault or cancellation |
| Missing or invalid settlement after dispatch | Outcome unknown |

For machine replies, read the envelope before interpreting the status. For example, an
unknown argument fails before dispatch. An operation that refuses a
claim because another caller already holds it has run. If the operation
declares that refusal, the client reads the error from `outcome.error`
on the `failure` arm. A service failure during execution instead carries
a Problem in `outcome.problem` on the `fault` arm. Once a stream starts,
check for a terminal error and verify transport completion.

Protocol determines HTTP status. Operations cannot override it. A settled
JSON cancellation MUST use HTTP 200 with a canceled Reply, including
required reply metadata. Cancellation is a settled outcome. This
protocol defines no portable request to initiate it. A timeout,
disconnect or lost terminal record proves neither cancellation nor
rollback. For a missing settlement see [§5.8](#s5-8).

##### Requirements

###### [reply-outcome-from-signature] Validate the declared outcome

For JSON success validate `value` against the declared success type. For streamed success validate the items and completion under [§5.5](#s5-5). Validate a declared failure against its own error schema in all formats.

###### [upstream-outcome] Map an upstream error by meaning <a id="upstream-outcome"></a>

After dispatch, a service calling another service MUST translate an
upstream domain error to `failure` only when it means a failure declared
by this operation. In that case return the matching error in the declared
shape. Neither a matching HTTP status nor a matching code alone suffices.
Otherwise return a `fault` Reply. Use a specific protocol Problem when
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
Reply. Markdown projects the finite result. JSONL and SSE deliver items
directly. [Pages](#pages) offer bounded JSON or Markdown for either
sequence form.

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

Apply the [signature table](packages/model/model.lumen.md#signature-transfer-negotiate-each-direction-independently)
to the two directions independently. Check `Content-Type` first (415),
then negotiate `Accept` under [§3.2](#s3-2) (406). The default is
the first response offer. A stream therefore defaults to JSONL.

For Markdown, settle the invocation before sending HTTP 200. Render
only the successful value using [Model projection](packages/model/model.lumen.md#markdown-projection).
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

Every Reply MUST carry its own `callId` and the `cause` of the initiating work. Use `calledBy` and `causedBy` for parent links. A transaction token identifies a commit, never a continuation or an invocation key.

For a new root invocation the service MAY use its fresh call ID as the
cause. Synchronous nested work inherits the cause and records its
immediate caller. Detached work starting a new cause records the
initiating cause in `causedBy`. Never mint a new cause on keyed replay.

### 5.7  Transactions and effects <a id="s5-7"></a>

An operation marked safe commits no change. An atomic operation commits
its effects together or leaves none. Other operations define their own
effect boundaries. A failed operation may have committed earlier work.
Only the service can attest which changes committed. Delivery of a
success status at the start of a stream makes no atomicity claim.

### 5.8  Idempotency and retries <a id="s5-8"></a>

##### Requirements

###### [call-stream-retry] Protect effects across retries

A caller MAY supply an opaque string `idempotencyKey` on any Call.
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

###### [export-end-required] Verify a complete backup

The service emits one opening record, one line per resource state and
one closing record. The count excludes the two framing records. Reject
a missing or duplicate boundary, a count mismatch, a record after the
end or a truncated HTTP body. Completion requires both the closing record
and a clean transport end.

###### [export-frame-metadata] Carry optional transfer annotations <a id="export-frame-metadata"></a>

For both current and historical backups, `export-begin` and `export-end`
MAY each carry a `metadata` JSON object. Its keys are open and its values
may be any JSON values, including null. Omit the field when unused.
An empty object is valid. A non-object bag is malformed framing.
The two bags are independent, even when a key occurs in both.

A relay forwarding the same backup MUST preserve both bags, including
unknown keys and nested values. JSON spelling and object order may change.
An importer MUST accept unfamiliar keys and ignore the contents for BDP
processing. Removing both bags MUST leave authorization, snapshot and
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
Return an `application/jsonl` backup. The default carries current state.
Where advertised, `history=true` carries retained revisions and tombstones
in replay order. A historical export MUST include the original transaction on each
resource record. Keep each source commit contiguous in replay order.
On each ID mark the head at the cut with `current: true` and every
other revision false. Include the head even when it is a tombstone.
These fields are optional outside history. Do not infer a head from an
omitted marker. A historical export reads the revision store even when
the change log has been compacted. List is unsuitable for this job
because successive windows see different states.

##### Requirements

###### [export-snapshot] Hold one cut for the entire file

Without pagination the service MUST return one complete file at one
commit boundary. Export always covers the entire scope. Omit retired
heads from the current-state export. Include retained tombstones with
history. Reject an unsupported history request with 400 and an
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

Follow the supplied same-scope link without changing controls. Bind
continuations to the original cut, ordering, history selection and
caller view. Reauthorize each request. Reject mismatched controls with
400 and an expired cut with 410 `cursor-expired`. Never silently select
a new cut. Discard an interrupted segment and retry its original URL.
If the opening segment fails, start over. Never combine cuts. Reject a
missing continuation before the closing record or a next link on the
closing segment. Only a cleanly completed final segment can settle the file.

### 6.3  Import · `POST /-/import` <a id="s6-3"></a>

Send one complete backup as `application/jsonl`. Preserve source IDs.
Do not follow arbitrary references or rewrite identifiers during import.
Apply the same authorization, type and integrity rules that govern the
destination. Report results in JSON. A client cannot infer completion
from the number of bytes uploaded.

| Parameter | Default | Meaning |
|---|---|---|
| `dryRun` | `false` | Validate and report what would happen without publishing any changes |
| `conflict` | `fail` | Stop on conflict, `skip` the conflicting record or request `replace` |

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

Receive `records` as one JSONL file. The other controls are query parameters. Refuse unsupported media with 415 and malformed framing with 400. A completed evaluation returns a JSON ImportReport with the conflict positions. Stop on the first conflict under `fail`. Under `skip`, skip the entire conflicting source commit for history or the conflicting record for current state. Replacement still respects identity and integrity constraints.

A current-state file MUST NOT repeat a logical ID, even with identical
content or different source revisions. Reject a second occurrence with
400 `invalid-parameter` and identify both one-based resource positions.
This is invalid input under every conflict policy, including in preview.
Never skip or replace a duplicate. A preview or atomic import publishes
nothing on this error. A non-atomic import stops on detection and may
retain only an already committed valid prefix under the progress rules
below. This restriction is per file. It permits replay of the entire
file and does not apply to multiple revisions in a history file.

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

###### [import-inception] Separate ordinary writes from faithful restore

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

###### [import-progress] Recover at complete source commits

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

For example, a current-state preview with one new resource, one changed
resource and one identical replay predicts `created: 1`, `updated: 1` and
`unchanged: 1`. A fourth record skipped because of a conflict contributes
to none of those three counts. This gives `imported: 3` and `skipped: 1`.
A completed replay of two unchanged records gives `imported: 2` and
`unchanged: 2` with no new writes.

A partial history restore that accepts two revisions of the same ID
before stopping at the next transaction returns this report.

```json
{"imported":2,"skipped":0,"conflicts":[],"identities":1,"revisions":2,"acceptedThrough":2}
```

### 6.4  Snapshot consistency and change replay <a id="s6-4"></a>

1. Request a complete export. Suppose the opening record contains
   `changeOrdinal: 42`.
2. Stage the records, verify the closing count and complete the baseline.
   Commits during transfer cannot move the cut.
3. Read `GET /-/changes?after=42`. The first available change might be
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
Bind `after` to the same source log and visibility. Stop and establish a
new baseline on expiry, loss of continuity or a change of endpoint that
cannot prove continuity. An ordinal is local even when scope IDs match.
Durably apply an event or record its pending work before advancing.
A transaction token groups events but does not prove receipt of the
complete transaction. This procedure alone promises no atomic replay.

With only [List](#s4-3) and [Show](#s4-2), repeat live walks from the
beginning to discover new IDs. Revalidate previously paired resources
individually. Compare the fields owned by the mapping against the last
confirmed observations at both ends. If both changed incompatibly,
preserve both observations for resolution. For reusable IDs, require
independent evidence of identity continuity before updating a pairing.

An omission, 404, access failure or incomplete walk MUST NOT by itself
cause a corresponding deletion. A 410 for a permanent ID establishes
retirement there. Propagating it requires separate policy. A scan may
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
for individual Calls. For example, the [document below](#s7-3) advertises a List maximum of 500
and a revisions maximum of 100, with a separate page ceiling of 100.

```markdown
# Capabilities

Durable storage, versioned revisions, permanent IDs, provenance supported.

- Show
- List (limit up to 500)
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

### 7.3  Intrinsic capabilities <a id="s7-3"></a>

An empty capability record declares support without additional options. A limit record constrains a single response. An absent maximum does not advertise a bound.

##### Requirements

###### [capabilities-presence-means-support] Make discovery reliable

Declare the offered routes in `intrinsics`. Its optional sibling `pages`
applies uniformly to all [paged transfers](#pages), including Calls.
Supply both positive integer fields when advertising this policy. Omission
advertises neither a ceiling nor a minimum lifetime. It does not disable paging.

Always include `show`, `list`, `types` and `operations`. Offer each optional intrinsic exactly when its member is present. An absent optional intrinsic MUST yield 501 `capability-not-supported` when requested. A service advertising revisions must support versioned state. An advertised maximum must be positive.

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
    "list": { "maxLimit": 500 },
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
