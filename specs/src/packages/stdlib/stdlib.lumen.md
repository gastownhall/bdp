---
distribution: BDP
status: draft
implementation: partial
extern.cli.mount: /
---

# Stdlib

[query](#query) · [search](#search) · [graph](#graph) · [count](#count) · [groupCount](#groupcount)

Stdlib adds predicate queries, ranked search, graph traversal and counting to the [Core](../core/core.lumen.md) data operations.

## Calling Stdlib

**CLI.** The package mounts at the root of `bd`. The `extern.cli.name` hint
places commands such as `bd query` and `bd graph` independently of
their installed operation IDs.

### Requirements

#### [stdlib-binding] Resolve the installed operation

Resolve the installed package binding, then look
up the complete member name in its members map. Call the returned operation
ID. A missing member is unavailable. Never construct an address from a
display name or skip a missing binding by guessing a default route.

#### [stdlib-addressed-scope] Use the addressed store

For all reads, the request URL selects the store.
Under [Protocol Call](../../protocol.lumen.md#s5-2), reject any top-level
`arguments.scope`, including `null`, before dispatch with a bare
`400 invalid-parameter` Problem. A scope inside a reference remains
part of that value.

For example, these argument objects address the same store when sent
to the corresponding operation URLs under the same service base.

| Operation | Arguments |
| --- | --- |
| `query` | `{"where":{"kind":"all","of":[]}}` |
| `count` | `{}` |
| `search` | `{"text":"migration"}` |

#### [stdlib-faults] Report unsupported requests

Resolve restrictions on each installed Operation independently under
[Model limits](../model/model.lumen.md#operation-limits). No read inherits
another operation's limits. Inspect every predicate branch, including
nested `via`, even when an earlier branch determines the answer.
These reads declare no domain error. Malformed Call envelopes follow Protocol.

After access checks, refuse malformed predicate values and violations of
advertised argument limits before dispatch with a bare 400 `invalid-parameter`
Problem. Keep the standard `type` and `code`. Use the following values
in the `stdlibReason` extension to distinguish these cases. Execution
faults after dispatch still use the Reply envelope.

| stdlibReason | When |
|---|---|
| `malformed-query` | A malformed predicate. |
| `query-capability-unsupported` | A predicate the operation does not support, including an unavailable `via` traversal. |
| `search-mode-unsupported` | A `SearchMode` the service does not offer. |
| `match-mode-unsupported` | A `matches.using` the service does not offer, such as `regex`. |
| `graph-depth-exceeded` | A depth past `maxGraphDepth`. |

#### [stdlib-field-cost] Apply field costs to the receiving operation

Apply [Core field costs](../core/core.lumen.md#core-list-field-cost-advertise-cheap-fields-per-operation)
independently to query, count, groupCount and search. Inspect every `where` leaf,
including nested conditions and related resources under `via`. Compare
each field path relative to its own envelope. Traversal paths, search text
and relevance ranking are outside these sets. Only query accepts sort keys.
Classify paths before dispatch. An unlisted path is valid input. If the
service declines execution on that basis, return a `limit-exceeded` execution fault,
distinct from unsupported syntax or capabilities.

Use the same visible whole representation as a point read for every
predicate and query sort key, including computed fields. Apply search
predicates before ranking and count each matching resource once.

## Read limits

Use a closed limits record for each operation. An omitted restriction
on a verified contract permits the full feature. Reject duplicate entries
and unknown values when installing a set of allowed options.

### QueryLimits

The `conditions` and `matchModes` lists name the permitted leaf conditions
and `matches.using` choices. An empty list permits none. `via: false`
disables traversal. False `sort` or `selector` disables the corresponding
argument. A positive `maxLimit` bounds an explicit positive limit. If the caller
omits it and the whole result would exceed that bound, report a
`limit-exceeded` execution fault. Never silently truncate.

```lumen!
type QueryLimits {
  ---jsonschema: { uniqueItems: true }
  filterFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  sortFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  ---jsonschema: { uniqueItems: true }
  matchModes?: [MatchMode],
  via?: bool,
  sort?: bool,
  selector?: bool,
  ---jsonschema: { minimum: 1 }
  maxLimit?: integer
}
```

### MatchMode

Use the same wire names as Core conditions.

```lumen!
type MatchMode is "substring" | "glob" | "regex"
```

### SearchLimits

Predicate, selector and result restrictions have the meanings above.
A supplied `modes` list must include `lexical`.

```lumen!
type SearchLimits {
  ---jsonschema: { uniqueItems: true }
  filterFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  ---jsonschema: { uniqueItems: true }
  matchModes?: [MatchMode],
  via?: bool,
  selector?: bool,
  ---jsonschema: { minimum: 1 }
  maxLimit?: integer,
  ---jsonschema: { uniqueItems: true }
  modes?: [SearchMode]
}
```

### GraphLimits

A positive `maxGraphDepth` bounds the requested depth. The selector
restriction applies to inline expansion. Advertise each applicable result
ceiling on the installed graph operation. Omission imposes no ceiling on
that dimension. Zero permits none.

```lumen!
type GraphLimits {
  ---jsonschema: { minimum: 1 }
  maxGraphDepth?: integer,
  ---jsonschema: { minimum: 0 }
  maxNodes?: integer,
  ---jsonschema: { minimum: 0 }
  maxEdges?: integer,
  selector?: bool
}
```

### CountLimits

Use the same predicate restrictions as query. With `flatOnly: true`,
allow an omitted predicate or one `all` of direct `cond` children,
including an empty conjunction. Reject a conflicting `via: true`.

```lumen!
type CountLimits {
  ---jsonschema: { uniqueItems: true }
  filterFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  ---jsonschema: { uniqueItems: true }
  matchModes?: [MatchMode],
  via?: bool,
  flatOnly?: bool
}
```

## query

Return matching resources as a finite sequence. Choose JSON for an array, Markdown for a list, or JSON Lines or SSE for incremental delivery.

```lumen!
---: Query current resources in order, with optional projection.
---extern.cli.name: "query"
---extern.bdp.limits: QueryLimits
---bdp.path: stdlib/query
readonly operation query(
    ---: The predicate.
    where: QueryExpr,

    ---: The sort keys, primary first, as core's `SortKey`.
    sort?: [ SortKey ],

    ---: Projects each resource.
    ---extern.cli.flag: select
    select?: selector,

    ---: Maximum number of matches to deliver.
    limit?: integer
  )
  ---: Matching resources in order.
  -> seq<ProjectedResource>
```

### QueryExpr

Combine field conditions with Boolean operators or traverse an edge to test a related resource. A flat Core filter becomes an `all` of `cond` expressions.

```lumen!
---: A Boolean or traversal predicate built from Core [[core.lumen#Filter]] conditions.
type QueryExpr is union {
  ---: Conjunction — every sub-expression must hold (an empty `of` is vacuously true).
  all  { of: [ QueryExpr ] }
  ---: Disjunction — at least one sub-expression must hold.
  any  { of: [ QueryExpr ] }
  ---: Negation.
  not  { expr: QueryExpr }
  ---: A leaf — one base field condition ([[core.lumen#listCondition]]).
  cond { condition: listCondition }
  ---: Follow a declared reference and test the other endpoint.
  via  { edge: PathString, direction: "out" | "in" = "out", where?: QueryExpr }
}
```

#### Requirements

##### [queryexpr-wire-encoding] How a `QueryExpr` is encoded

A `QueryExpr` is internally tagged with a `kind` discriminator, the convention of [[core.lumen#Outcome]] and [[core.lumen#listCondition]]: `{"kind":"all","of":[…]}`, `{"kind":"any","of":[…]}`, `{"kind":"not","expr":…}`, `{"kind":"cond","condition":<listCondition>}`, `{"kind":"via","edge":…,"direction":"out"|"in","where"?:…}`. `cond.condition` carries a core `listCondition` verbatim, in the same kind-tagged, root-addressed `FieldPath` array encoding. So a flat `where: Filter` [c₁, c₂] is exactly `{"kind":"all","of":[{"kind":"cond","condition":c₁},{"kind":"cond","condition":c₂}]}`.

##### [queryexpr-conditions] Evaluate conditions on the selected resource

Evaluate each `cond` against the resource selected at that point in the expression.
The operation receiving the predicate determines which conditions it supports.
Neither Protocol List nor Core `list` supplies limits for Stdlib reads.
An unsupported condition faults `query-capability-unsupported`. An unsupported
`matches.using` mode faults `match-mode-unsupported`.

For an absent field only the `missing` field test succeeds ([[core.lumen#listCondition]]). So `ne` never matches a resource without the member. To ask "is not", counting resources that lack the member, write `not` over `eq`.

### Requirements

#### [query-malformed] A malformed predicate faults

`query` reads or faults: a malformed predicate faults `malformed-query`. There is no domain error.

#### [query-checked-on-call] Arguments are checked on the call

A malformed or unsupported argument faults on the call.

#### [query-safe] The call is a read and may be retried

The query changes no resource. A repeated query can observe a later state.

#### [query-result] Deliver a finite sequence of matches

Every result satisfies `where` before projection. Apply ordering before
the limit and projection. A supplied limit must be positive. Deliver at
most that many matches. Omission requests the whole result. A service
that cannot deliver the result must report a fault rather than silently
truncate a successful sequence.

#### [query-combinators] Every combinator is accepted; `via` may be gated

A service advertising `query` MUST accept every boolean combinator (`all`, `any`, `not`, `cond`). `via` traversal MAY be separately capability-gated, and faults `query-capability-unsupported` when the service does not offer it.

#### [query-dynamic] Share predicates across reads and guards

Apply Core field tests and Model TypeTest unchanged inside `cond`, including
under negation and at a traversal endpoint. Use envelope paths such as
`["body","level"]` here. The equivalent Model LocalNode path is `["level"]`.
Query and count must agree on membership at the same snapshot. Dynamic
paths remain eligible for selection, ordering and grouping under each
operation's existing rules. Never infer edges from arbitrary JSON.

#### [query-order] Apply the requested sort keys

Apply [[core.lumen#SortKey]] entries using
[Model's explicit key order](../model/values.lumen.md#sort-key-order-compare-keys-in-sequence).
Use the same Unicode scalar comparison for timestamps in filters.
For chronological order, sort on a normalized key as in the
[publication example](../core/core.lumen.md#list).

#### [query-delivery] Verify completion

For example, if the installed ID is `sys/packages/stdlib/query`, send one request to `POST /sys/packages/stdlib/query/-/call`. For JSON Lines and SSE, consume items directly and check for a terminal error and clean completion under [Protocol streaming](../../protocol.lumen.md#s5-5).

## search

Search the addressed store for `text` and return the best matches first.
`where` filters the corpus before ranking. It accepts the same predicates
as [query](#query). Choose lexical, semantic or hybrid search with `mode` and
expand each hit inline with `select`. The native command is `bd search`.

```lumen!
---: Rank matching resource bodies in the addressed store, best first.
---extern.cli.name: "search"
---extern.bdp.limits: SearchLimits
---bdp.path: stdlib/search
readonly operation search(
    ---: What to search for (positional).
    ---extern.cli.positional: 0
    text:    string,

    ---: Pre-filters the corpus, with the same predicate language as `query`.
    ---extern.cli.flag: where
    where?:  QueryExpr,

    ---: Lexical (the default), semantic or hybrid.
    ---extern.cli.flag: mode
    mode:   SearchMode = "lexical",

    ---: Includes the selected representation beside each hit's reference.
    ---extern.cli.flag: select
    select?: selector,

    ---: The most hits to return (`-n`).
    ---extern.cli.short: n
    limit?:  integer
  )
  ---: Up to `limit` hits, best first.
  -> [ SearchHit ]
```

### SearchMode

How a search matches — `lexical` (substring / full-text, the floor for any `search` service), `semantic` (embedding similarity), or `hybrid` (both, fused).

```lumen!
---: How a search matches — `lexical` (substring / full-text, the floor for any `search` service).
type SearchMode is
  ---: Substring or full-text. This is the floor for any `search` service.
  "lexical"
  ---: Embedding similarity.
  | "semantic"
  ---: Both, fused.
  | "hybrid"
```

### SearchHit

One ranked search result — the matched resource, its relevance score (higher = better; the scale is service-defined and comparable only WITHIN one response), and an optional highlighted snippet.

```lumen!
---: One ranked search result — the matched resource.
type SearchHit {
  ---: The matched resource.
  resource: ref<resource>,

  ---: |
    Its relevance: higher is better. The scale is set by the service and is comparable only within
    one response.
  score:    number,

  ---: An optional highlighted excerpt.
  snippet?: string,

  ---: The selected representation of the matched resource.
  representation?: ProjectedResource
}
```

Keep `resource` a reference whether or not the request supplies `select`.
Without selection, omit `representation`. With selection, put the
[projected resource](../core/core.lumen.md#projectedresource) in
`representation`. Its `id` MUST equal `resource`, including any observed
revision. Retain identity and type even when no body fields remain.
Apply visibility before projection. Selection preserves the hit's score
and any snippet. Return an empty array when there are no matches.

### Requirements

#### [search-not-paged] Search is bounded, not paged

`search` returns a ranked array bounded by `limit`.
A service MUST NOT refuse an otherwise supported search because a
common term matches too many candidates. The limit bounds returned
hits, not the number of candidates examined. Advertised argument
limits and [predicate field costs](#stdlib-field-cost) still apply.

#### [search-modes] Lexical is the floor

`search` reads or faults, with no domain error. `lexical` is the floor every `search` service offers. Requesting a `mode` the service does not advertise faults `search-mode-unsupported`.

#### [search-score-scope] Scores rank one response only

Scores order one response. They are not comparable across calls or services.

## graph

Traverse declared references from the roots. Follow owner to target for `out`, the reverse for `in`, or both. Limit hops by `depth`. Both `via.edge` and `edgeTypes` select declared property paths. Refuse unsupported paths.

```lumen!
---: Follow declared references from one or more roots into a `Subgraph`.
---extern.cli.name: "graph"
---extern.bdp.limits: GraphLimits
---bdp.path: stdlib/graph
readonly operation graph(
    ---: Where to start (positional).
    ---extern.cli.positional: 0
    roots:      [ ref<resource> ],

    ---: Reference paths to follow. Absent means all.
    ---extern.cli.flag: edge-types
    edgeTypes?: [ PathString ],

    ---: |
      `out` follows source to target (the default), `in` follows target to source, and `both`
      follows either.
    ---extern.cli.flag: direction
    direction: "out" | "in" | "both" = "out",

    ---: The most hops to take (`-d`). The default is 1.
    ---extern.cli.short: d
    ---extern.cli.flag: depth
    depth:     integer = 1,

    ---: Expands each node's resource inline.
    ---extern.cli.flag: select
    select?:    selector,

    ---: Override select for roots.
    rootSelect?: selector,

    ---: Override select for all non-root nodes.
    neighborSelect?: selector
  )
  ---: The `Subgraph` reached.
  -> Subgraph
```

### GraphNode

A node identifies a reached resource and its minimum distance from the roots.

```lumen!
---: One resource reached by a traversal, with the fewest hops from any root at which it was found.
type GraphNode {
  ---: The resource.
  resource: ref<resource>,

  ---: The fewest hops from any root at which it was found.
  depth: integer,

  ---: The selected representation of this node.
  representation?: ProjectedResource
}
```

### GraphEdge

A reference occurrence belongs to its source. It has no independent resource ID.

```lumen!
type GraphEdge {
  ---: JSON Pointer into the source body at the read snapshot.
  pointer: string,

  ---: Declared reference path.
  type:   PathString,

  ---: Its source endpoint.
  source: ref<resource>,

  ---: Its target endpoint.
  target: ref<resource>
}
```

### Subgraph

The traversal returns the reachable nodes and the edges between them.

```lumen!
---: The result of a `graph` traversal — the reachable nodes and the edges among them.
type Subgraph { nodes: [ GraphNode ], edges: [ GraphEdge ] }
```

#### Requirements

##### [subgraph-membership] Include each node once and retain cycle edges

Include each node once at its lowest depth. Retain edges that close cycles. Return the bounded graph in one result.

### Requirements

#### [graph-visible-neighborhood] Traverse the caller's visible graph

Include each visible root at depth zero, even when isolated. Traverse only
visible reference occurrences between visible resources. Never reach another
node through a hidden resource. With `direction: "both"` and `depth: 1`,
follow incoming and outgoing references at every root. Preserve the original
source and target. Count each occurrence once by source and pointer, even
when visited in both directions. Distinct pointers remain distinct edges.

#### [graph-selection] Project each reached node

Use `rootSelect` for every root, even a root reached from another root.
Use `neighborSelect` for every other node at any positive depth. Each
omitted selector falls back independently to `select`. A supplied selector
replaces the fallback in full, including when supplied as `{}`.

Omit `representation` where no selector applies. Otherwise include it using
[Core show](../core/core.lumen.md#show) projection on that node's visible
representation at the traversal snapshot. Preserve identity. Projection
changes neither membership nor bounds. When `selector` is false, reject
any of the three selector arguments before dispatch.

#### [graph-result-bounds] Return the complete neighborhood or fault

Compare the distinct visible node and edge counts with the installed
`maxNodes` and `maxEdges` independently. Include roots, self-links and
cycle-closing edges in their respective counts. Equality fits. If either
count exceeds its ceiling, return a `limit-exceeded` execution fault in the
Reply with no graph, partial output or continuation. Never page a graph.

#### [graph-depth-bound] Check depth before traversal

`depth` is bounded by the advertised `maxGraphDepth`. After access checks,
refuse a request above that limit before dispatch with a bare 400
`invalid-parameter` Problem carrying `stdlibReason: "graph-depth-exceeded"`.
Do not truncate the depth or return a Reply fault, even on an empty graph.

#### [graph-breadth-first] Traversal terminates on cycles

`graph` reads or faults, with no domain error. Traversal is breadth-first and visits each node once, so a cyclic graph terminates, and a cycle-closing edge is still emitted.

## count

Count current resources in the addressed store without transferring their
bodies. Use the [query predicate](#queryexpr) to restrict the count or omit `where` to count all current resources.

```lumen!
---: Count current resources matching the optional predicate.
---extern.cli.name: "count"
---extern.bdp.limits: CountLimits
---bdp.path: stdlib/count
readonly operation count(
    ---: The predicate (`--where`).
    ---extern.cli.flag: where
    where?: QueryExpr
  )
  ---: The count.
  -> integer
```

### Requirements

#### [count-predicate] What `count` accepts

`count` reads or faults, with no domain error. Its `where` accepts a
`QueryExpr`. An implementation advertising `flatOnly: true` MUST accept only
an `all` of `cond` expressions and fault `query-capability-unsupported`
on richer predicates.

<!-- begin groupCount -->
## groupCount

Count matches by one [field path](../core/core.lumen.md#fieldpath).
Use [count](#count) for a scalar total. Resolve the complete member name
`groupCount` independently. An installation offering only `count` has no
grouping support.

For example, group Issues by `["body", "assignee"]`. A missing assignee
and an explicit null contribute to one bucket with `key: null`. An empty
string remains a string. A Beads CLI can combine those two buckets for
its “(unassigned)” display. Grouping by label is different because one
Issue can carry multiple labels.

```lumen!
---: Count visible matches for each distinct field value.
---extern.bdp.limits: CountLimits
---bdp.path: stdlib/groupCount
readonly operation groupCount(
    ---: The field to group by, starting at the envelope.
    ---jsonschema: { minItems: 1 }
    by: FieldPath,

    ---: Restrict matches before grouping.
    where?: QueryExpr
  )
  ---: One bucket per distinct key.
  -> [ CountGroup ]
```

### CountGroup

A bucket counts matches for one scalar value or the shared null key.

```lumen!
type CountGroup {
  ---: The visible scalar, or null for both missing and null.
  key: string | number | bool | null,

  ---: The number of matching resources in this bucket.
  ---jsonschema: { minimum: 1 }
  count: integer
}
```

### Requirements

#### [group-count-membership] Filter before grouping

Use this member's own [CountLimits](#countlimits) and the predicate rules
of [count](#count). An omitted predicate matches all current visible
resources in the addressed store. Evaluate both predicate and nonempty
`by` path against the same visible point-read view, including computed
fields. Reject an empty path with `invalid-parameter` before dispatch.
Use a single scalar grouping path. Arrays and objects are unsupported
as keys. Never stringify them or fan out a collection into buckets.
Count each matching resource exactly once, regardless of how many related
resources satisfy a traversal.

#### [group-count-result] Return complete counts

Return each distinct scalar value as `key` with its positive count.
Group missing paths and explicit nulls together under the required
`key: null`. Preserve false, zero and empty strings as distinct keys.
Compare numbers numerically and strings by exact code points. Distinct
JSON kinds never compare equal. Return each bucket once in unspecified
order. No matches yield `[]`. The sum of bucket counts equals the scalar count for the same predicate and visible
snapshot. Return the whole array or fault. Never truncate, page or
substitute scalar count.
<!-- end groupCount -->
