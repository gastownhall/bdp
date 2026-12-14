# BDP Basis

## Overview

A client can discover a scope, walk its resources, read history, follow changes
and make a backup using HTTP alone. None of these reads requires an installed
package or an operation invocation.

This is a working draft of a replacement for [BDP Core](core.lumen.md).
That specification remains in effect. The release that adopts this design is
undecided.

## Revisions and State

A resource ID names a resource across changes. A revision identifies a
particular state of that resource. A reader uses the ID to read current state
and the pair of ID and revision to read a particular state.

A revision token is opaque. An ordinal orders entries in a sequence. A client
can compare positions in a change log without interpreting revision tokens.

> **Open** — Can every retained revision use the ordinal of the change that
> produced it? History may outlive the change log. A recursive history read
> needs a stable position across resource IDs, including commits that changed
> several resources.

## Resources and Beads

Paths below are relative to the scope root. An ID can span several path
segments. For example, `projects/acme` and `projects/acme/issues/42` can
both name beads. A bead can have children.

The bare `-` segment separates a target from an intrinsic. With no target
before the separator the intrinsic applies to the scope. For example,
`GET /-/list` lists the root and `GET /projects/acme/-/list` lists the
children of `projects/acme`.

The `/sys/` namespace holds system beads. The list, revision history and
change log are HTTP resources with their own read contracts. A client can
read any of them directly without first resolving a descriptor bead.

## Read Intrinsics

A sequence is an ordered succession of values. It can be unbounded. The
client requests a representation with `Accept` and the service identifies
the selected representation with `Content-Type`.

| Representation | Media type | Encoding |
|---|---|---|
| JSON | `application/json` | One array containing the values in order |
| JSON Lines | `application/jsonl` | One JSON value per line |
| Server-sent events | `text/event-stream` | One JSON value in the data of each event |

The proposed read surface is small enough to describe directly in HTTP.

| GET target | Query parameters | Representations under consideration |
|---|---|---|
| `/` | — | JSON |
| `/{id}` | `revision` | JSON |
| `/-/list` | `recursive`, `after`, `limit` | JSON, JSON Lines |
| `/-/revisions` | `recursive`, `after`, `limit` | JSON, JSON Lines |
| `/-/changes` | `recursive`, `after`, `limit` | JSON Lines, server-sent events |
| `/-/export` | `history` | JSON Lines |

For list, revisions and changes, `limit` bounds the number of values returned.
`after` excludes the supplied position. To continue, repeat the same selection
with the position of the last value received. The position comes from the
sequence itself. The caller needs no separate paging operation.

Filtering by type, general predicates, sorting and projection belong in
higher-level operations such as a standard library query.

### GET /

Discover the scope and its capabilities. This is the starting point for a
client that knows only the scope URL. To read the top-level resources, use
`GET /-/list`.

> **Open** — How does discovery advertise the available reads, their
> representations and any service limits?

### GET /{id}

Read one resource. With no `revision` parameter the service returns its
current representation. On a versioned scope, `GET /a/b?revision=r7` reads
the state identified by `r7` at `a/b`. The token belongs to that resource.
Use `GET /a/b/-/revisions` to walk its history.

### GET /-/list

List the immediate children of the root. `GET /{id}/-/list` does the same
under an ID. `recursive` defaults to `false`. When true, it includes
descendants at every depth. Both forms exclude the target itself.

Given the beads `a`, `a/b`, `a/b/c` and `a/d`, with no others in the scope:

| Request | IDs returned |
|---|---|
| `GET /-/list` | `a` |
| `GET /a/-/list` | `a/b`, `a/d` |
| `GET /a/-/list?recursive=true` | `a/b`, `a/b/c`, `a/d` |
| `GET /a/b/-/list` | `a/b/c` |
| `GET /a/b/c/-/list` | None |

The proposed order is lexicographic by full ID. `after` takes a full ID.
For example, a reader can traverse the descendants of `a` two at a time.

```http
GET /a/-/list?recursive=true&limit=2
Accept: application/json
```

The first response contains `a/b` and `a/b/c`. Continue after `a/b/c`.

```http
GET /a/-/list?recursive=true&after=a%2Fb%2Fc&limit=2
Accept: application/json
```

The second response contains `a/d`. No child of `a-old` is part of either
response. The target matches whole path segments.

> **Open** — If `a/b/c` exists but `a/b` does not, what should a flat list
> of `a` return? Can a client list `a/b` directly? Define the ID comparison
> used by both ordering and `after`.

### GET /-/revisions

Read retained revisions across the scope in commit order, oldest first,
including tombstones. `GET /{id}/-/revisions` reads the history of one ID.
Deletion leaves its history addressable. A revision obtained here can be
read individually with `GET /{id}?revision=…`.

The proposed `recursive=true` form includes the target and its descendants.
For example, `GET /a/-/revisions?recursive=true` includes revisions of `a`
itself as well as those of `a/b`. The root form covers the whole scope.
`after` takes a history position, never a lexicographic comparison of revision
tokens.

### GET /-/changes

Read the scope's change log in increasing ordinal order.
`GET /{id}/-/changes` restricts the log to one ID. As for revisions, the
proposed `recursive=true` form includes the target and its descendants.
A restricted log keeps the original ordinals, so gaps are normal.

```http
GET /projects/acme/-/changes?recursive=true&after=42
Accept: text/event-stream
```

This asks for changes to `projects/acme` and its descendants with ordinals
strictly greater than 42. It does not require an event at position 43.

> **Open** — Define the starting position when `after` is absent, how a
> reader distinguishes catching up from following, and how it recovers
> from a position older than the retained log.

> **Open** — A reader copying current state needs a position from which to
> replay concurrent changes. Define where it gets that position and how to
> replay changes already reflected in the copy without applying them twice.

### GET /-/export

Produce a complete backup of durable resources in JSON Lines. By default
the file carries current state. `history=true` includes retained revisions
and tombstones. The service supplies the opening record, the resource
records and a closing record with their count. An interrupted file without
its closing record is incomplete.

```http
GET /-/export?history=true
Accept: application/jsonl
```

The file is input to `POST /-/import`. Export has no `limit` or `after`.
A caller that needs a bounded traversal can use list or revisions.

> **Open** — How can an importer restore only current state from a history
> file in one pass? Grouping revisions by ID, oldest first, lets the
> importer keep the last revision of each group with one record of
> lookahead, provided the last revision is always current. Grouping loses
> global commit order.
>
> Alternatively, keep global commit order for replay and mark one export
> record per ID with `current=true`, including a tombstone when it is
> current. The marker belongs on the export record, outside `rep<T>`,
> because it describes the snapshot. Can the exporter identify the
> current revision at the export cut as it streams each record, or would
> it need an index or an extra pass? What must a restore preserve about
> transaction boundaries and references?

> **Open** — Should `GET /{id}/-/export` back up a subtree?

## Write Intrinsics

### POST /-/import

Send one backup as an `application/jsonl` request body. The closing record
marks a complete file. Re-importing an identical record is harmless.
Duplicate detection is intrinsic and does not require a flag.

| Parameter | Default | Effect |
|---|---|---|
| `dryRun` | `false` | Validate and report without writing |
| `conflict` | `fail` | Choose `fail`, `skip` or `replace` when incoming state conflicts with stored state |

Import preserves IDs. It does not relocate the contents of the file.

> **Open** — Can `conflict=replace` leave a resource with branching
> history? Suppose the destination advanced from `r1` to `r2` and the
> incoming revision `r3` also names `r1` as its predecessor. If import
> makes `r3` current, does `r2` remain readable by pinned references
> and appear in revision history? If history must stay linear, should
> import refuse this replacement?

> **Open** — Should `history=false` restore only the latest state from a
> history file? The last revision may be a tombstone. Define how a reader
> identifies that revision, what counts as a conflict and what remains
> committed after interruption or failure.

### POST /-/create

Create a resource in the scope.

### PUT /{id}

Create or replace the resource at the given ID.

### PATCH /{id}

Apply a partial update to an existing resource.

### DELETE /{id}

Delete the resource at the given ID.

## Operations

### POST /{opPath}/-/call

Invoke an operation at its path. The operation declares which successful
response formats it offers. The caller selects among them with `Accept`.
Sequence results use the same transfer conventions as the read intrinsics.

> **Todo** — Specify invocation after the intrinsic reads and writes.

#### Sequence results and response formats

> **Open** — Proposed design for operation signatures, reflection and
> delivery. The examples describe successful results only.

An operation returning `[T]` produces one value, an array. An operation
returning `seq<T>` produces zero or more values of type `T` in order.
The sequence may continue indefinitely. For example, a search can finish
after three matches while a subscription can keep yielding matches as
they arrive. Both can declare the same result type, `seq<Match>`.

The proposal adds `seq<T>` as an intrinsic type and
`Sequence { element: BeadSchema }` as a distinct arm of `BeadSchema`.
Reflection preserves the distinction even when both results look like
arrays in JSON. A package that offers explicit pages can define `Page<T>`
in the standard library.

An operation declares the formats it offers on the operation itself.
For example, a search returning `seq<Match>` might declare all three.

```lumen
---extern.bdp.formats: [json, jsonl, sse]
```

The declaration defaults to `[json]`. Only a `seq<T>` result can offer
`jsonl` or `sse`. The caller selects an offered format with `Accept`.
The response carries the corresponding `Content-Type`.

| Format | Media type | Delivery of two matches |
|---|---|---|
| `json` | `application/json` | One array containing both matches |
| `jsonl` | `application/jsonl` | Two lines, each a JSON match |
| `sse` | `text/event-stream` | Two events, each carrying a JSON match in its data |

An array completes only when the sequence ends. A subscription that
can run forever could declare `[jsonl, sse]` and omit `json`. In each
streaming format the unit of delivery is one `T`. For `seq<[Match]>`,
each line or event carries an entire array of matches.

Reflection exposes the offered formats alongside the result type. A CLI
can use a global delivery flag to set `Accept` independently of how it
renders the result. For example, it can receive JSON Lines and print
each match as a row in a table.

> **Open** — When a batch step returns a sequence, can a later step
> consume it incrementally? If the batch collects the values into an
> array, what bounds that collection?

> **Open** — Once the service has sent a successful status and some
> values, how does it signal failure? How can a caller distinguish
> normal completion from an interrupted response in each format?

## Datatypes

> **Todo** — Define the request and response schemas after the HTTP
> contracts are settled.
