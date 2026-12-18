---
package: stdlib
version: 0.2.3
authority:
  scope: uri
  id: https://pkg.gastownhall.dev/stdlib
  rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
imports:
  model:
    authority:
      scope: uri
      id: https://pkg.gastownhall.dev/model
      rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
    version: 0.2.3
  core:
    authority:
      scope: uri
      id: https://pkg.gastownhall.dev/core
      rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
    version: 0.2.3
$metadata:
  extern.cli:
    mount: /
beadSchemas:
  text:
    $metadata:
      description: Free text — a nominal string.
    type: string
  QueryExpr:
    $metadata:
      description: A Boolean or traversal predicate built from Core [[core.lumen#Filter]] conditions.
    arms:
      all:
        properties:
          of:
            type: array
            items:
              type: QueryExpr
        $metadata:
          description: Conjunction — every sub-expression must hold (an empty `of` is vacuously true).
      any:
        properties:
          of:
            type: array
            items:
              type: QueryExpr
        $metadata:
          description: Disjunction — at least one sub-expression must hold.
      not:
        properties:
          expr:
            type: QueryExpr
        $metadata:
          description: Negation.
      cond:
        properties:
          condition:
            type: core.listCondition
        $metadata:
          description: A leaf — one base field condition ([[core.lumen#listCondition]]).
      via:
        properties:
          edge:
            type: model.PathString
          direction:
            anyOf:
            - const: out
            - const: in
            optional: true
            default: out
          where:
            type: QueryExpr
            optional: true
        $metadata:
          description: Traverse a relationship and match on the far end.
  SearchMode:
    $metadata:
      description: How a search matches — `lexical` (substring / full-text, the floor for any `search`
        service).
    anyOf:
    - const: lexical
      $metadata:
        description: Substring or full-text. This is the floor for any `search` service.
    - const: semantic
      $metadata:
        description: Embedding similarity.
    - const: hybrid
      $metadata:
        description: Both, fused.
  SearchHit:
    $metadata:
      description: One ranked search result — the matched resource.
    properties:
      resource:
        type: core.ref
        arguments:
        - type: core.Resource
        $metadata:
          description: The matched resource.
      score:
        type: number
        $metadata:
          description: 'Its relevance: higher is better. The scale is set by the service and is comparable
            only within one response.'
      snippet:
        type: string
        optional: true
        $metadata:
          description: An optional highlighted excerpt.
  GraphNode:
    $metadata:
      description: One resource reached by a traversal, with the fewest hops from any root at which it
        was found.
    properties:
      resource:
        type: core.ref
        arguments:
        - type: core.Resource
        $metadata:
          description: The resource.
      depth:
        type: model.integer
        $metadata:
          description: The fewest hops from any root at which it was found.
  GraphEdge:
    $metadata:
      description: One relationship traversed — the edge resource itself and its endpoints.
    properties:
      edge:
        type: core.ref
        arguments:
        - type: core.rel
          arguments:
          - type: any
          - type: any
        $metadata:
          description: The edge resource.
      type:
        type: model.PathString
        $metadata:
          description: Its type path.
      source:
        type: core.ref
        arguments:
        - type: core.Resource
        $metadata:
          description: Its source endpoint.
      target:
        type: core.ref
        arguments:
        - type: core.Resource
        $metadata:
          description: Its target endpoint.
  Subgraph:
    $metadata:
      description: The result of a `graph` traversal — the reachable nodes and the edges among them.
    properties:
      nodes:
        type: array
        items:
          type: GraphNode
      edges:
        type: array
        items:
          type: GraphEdge
  DeleteOutcome:
    $metadata:
      description: The outcome for one legacy deletion target.
    properties:
      ref:
        type: core.ref
        arguments:
        - type: any
        $metadata:
          description: The target this outcome is for.
      status:
        anyOf:
        - const: deleted
        - const: would-delete
        - const: skipped
        - const: not-found
        - const: blocked
        $metadata:
          description: '`deleted` (tombstone minted), `would-delete` (a `dryRun` projection of a real
            retirement).'
      rev:
        type: model.Rev
        optional: true
        $metadata:
          description: The tombstone revision — minted now on `deleted`.
      retired:
        type: array
        items:
          type: core.ref
          arguments:
          - type: any
        optional: true
        $metadata:
          description: Every id retired for this target — the target itself plus, under `cascade`.
      reason:
        type: string
        optional: true
        $metadata:
          description: Why, when `blocked`, `skipped`, or `not-found` (e.g. `referential-integrity` for
            a restricted cascade).
beadTypes:
  Annotation:
    $metadata:
      description: Annotation — a rev-neutral resource that points AT a target resource and carries its
        own payload.
    refines: model.Bead
    properties:
      target:
        type: core.ref
        arguments:
        - type: core.Resource
        $metadata:
          description: The annotated resource, as a soft reference.
    abstract: true
  Comment:
    $metadata:
      description: Comment — free-text commentary on a target resource.
    refines: Annotation
    properties:
      body:
        type: text
        $metadata:
          description: The comment text.
      author:
        type: text
        access: computed
        $metadata:
          description: 'Computed: the creating actor, projected from the Comment''s provenance. It is
            not a write input.'
      inReplyTo:
        type: core.ref
        arguments:
        - type: Comment
        optional: true
        $metadata:
          description: 'Optional: a soft reference to the parent comment.'
  Label:
    $metadata:
      description: Label — a named tag on a target resource.
    refines: Annotation
    properties:
      name:
        type: text
        $metadata:
          description: The tag. Together with `target`, it is the natural key, which 0.2.3 enforces with
            a package-layer upsert guard (§1.2).
  KvEntry:
    $metadata:
      description: A general-purpose scoped key-value entry.
    refines: model.Bead
    properties:
      value:
        type: string
        $metadata:
          description: The entry's value, opaque text. The key is the resource `id`.
operations:
  query:
    parameters:
      where:
        type: QueryExpr
        $metadata:
          description: The predicate.
      sort:
        type: array
        items:
          type: core.SortKey
        optional: true
        $metadata:
          description: The sort keys, primary first, as core's `SortKey`.
      select:
        type: core.selector
        optional: true
        $metadata:
          description: Projects each resource.
      limit:
        type: model.integer
        optional: true
        $metadata:
          description: Maximum number of matches to deliver.
    success:
      type: array
      items:
        type: core.ProjectedResource
    responseFormat:
    - json
    - jsonl
    safe: true
    idempotent: true
    about: Query current resources in order, with optional projection.
    $metadata:
      extern.cli:
        name: query
    returns:
      $metadata:
        description: Matching resources in order.
  search:
    parameters:
      text:
        type: string
        $metadata:
          description: What to search for (positional).
          extern.cli:
            positional: 0
      where:
        type: QueryExpr
        optional: true
        $metadata:
          description: Pre-filters the corpus, with the same predicate language as `query`.
          extern.cli:
            flag: where
      mode:
        type: SearchMode
        optional: true
        default: lexical
        $metadata:
          description: Lexical (the default), semantic or hybrid.
          extern.cli:
            flag: mode
      select:
        type: core.selector
        optional: true
        $metadata:
          description: Expands each hit's resource inline.
          extern.cli:
            flag: select
      limit:
        type: model.integer
        optional: true
        $metadata:
          description: The most hits to return (`-n`).
          extern.cli:
            short: n
    success:
      type: array
      items:
        type: SearchHit
    responseFormat:
    - json
    safe: true
    idempotent: true
    about: Rank matching resource bodies in the addressed store, best first.
    $metadata:
      extern.cli:
        name: search
    returns:
      $metadata:
        description: Up to `limit` hits, best first.
  graph:
    parameters:
      roots:
        type: array
        items:
          type: core.ref
          arguments:
          - type: core.Resource
        $metadata:
          description: Where to start (positional).
          extern.cli:
            positional: 0
      edgeTypes:
        type: array
        items:
          type: model.PathString
        optional: true
        $metadata:
          description: Which `rel<>` types to follow, by type-path prefix. Absent means all.
          extern.cli:
            flag: edge-types
      direction:
        anyOf:
        - const: out
        - const: in
        - const: both
        optional: true
        default: out
        $metadata:
          description: '`out` follows source to target (the default), `in` follows target to source, and
            `both` follows either.'
          extern.cli:
            flag: direction
      depth:
        type: model.integer
        optional: true
        default: 1.0
        $metadata:
          description: The most hops to take (`-d`). The default is 1.
          extern.cli:
            flag: depth
            short: d
      select:
        type: core.selector
        optional: true
        $metadata:
          description: Expands each node's resource inline.
          extern.cli:
            flag: select
    success:
      type: Subgraph
    responseFormat:
    - json
    safe: true
    idempotent: true
    about: Traverse relationships from one or more roots into a `Subgraph`.
    $metadata:
      extern.cli:
        name: graph
    returns:
      $metadata:
        description: The `Subgraph` reached.
  count:
    parameters:
      where:
        type: QueryExpr
        optional: true
        $metadata:
          description: The predicate (`--where`).
          extern.cli:
            flag: where
    success:
      type: model.integer
    responseFormat:
    - json
    safe: true
    idempotent: true
    about: Count current resources matching the optional predicate.
    $metadata:
      extern.cli:
        name: count
    returns:
      $metadata:
        description: The count.
---

# Stdlib

[query](#query) · [search](#search) · [graph](#graph) · [count](#count)

Stdlib adds predicate queries, ranked search, graph traversal and counting to the [Core](core.package.md) data operations. The package also contains annotation and compatibility types.

The [annotation model](#annotations) describes comments and labels on a resource. The [compatibility types](#resource-and-compatibility-types) support existing clients.

## Shared types

### text

Free text: a nominal refinement of `string`.

```lumen
---: Free text — a nominal string.
type text is string
```

## Annotations

Comments and labels each have one target. The annotation holds the payload
and a reference to its target. An indexed reverse lookup lets a reader find
annotations without storing their IDs on the target.

### Annotation

An annotation is an abstract resource with its own payload. Create a [Comment](#comment) or [Label](#label) to annotate a target.

```lumen
---: |
  Annotation — a rev-neutral resource that points AT a target resource and carries its own payload.
abstract type Annotation is Bead {
  ---: The annotated resource, as a soft reference.
  target: ref<resource>,
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `target` | `ref<Resource>` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | The annotated resource, as a soft reference. |

#### Requirements

##### [annotation-rev-neutral] Annotations never touch their target's revision

Writing, editing or removing an Annotation NEVER advances its `target`'s revision, emits NO change event on the target, and NEVER enters the target's content hash. This holds because the write does not touch the target: the Annotation is a separate resource, and the target does not name it.

##### [annotation-own-revision] An annotation has its own history

The Annotation has its own identity, revision history and provenance. Its own revision advances normally, and its own write does emit a change event on the Annotation.

##### [annotation-soft-target] The target is a soft reference

`target` is a soft reference ([[core.lumen#rel]]): a plain `ref<resource>` body property, not the structural `source`/`target` of a `rel<>`. It tolerates a retired target and resolves to the target's tombstone. An Annotation never cascades or restricts its target's retirement.

##### [annotation-computed-projection] A target sees its annotations by reverse lookup

An Annotation is not a field on its target. A target's view of its annotations is a computed projection (see `issue`'s `labels` and `comments`), computed by walking `target` in reverse.

### Comment

Free-text commentary on a target resource.

```lumen
---: Comment — free-text commentary on a target resource.
type Comment is Annotation {
  ---: The comment text.
  body:            text,

  ---: |
    Computed: the creating actor, projected from the Comment's provenance. It is not a write input.
  computed author: text,

  ---: |
    Optional: a soft reference to the parent comment.
  inReplyTo?:      ref<Comment>,
}
```

**Fields**

| Name | Type | Presence | Access | Description |
| --- | --- | --- | --- | --- |
| `body` | [`text`](#text) | Required | — | The comment text. |
| `author` | [`text`](#text) | Required | computed | Computed: the creating actor, projected from the Comment's provenance. It is not a write input. |
| `inReplyTo` | `ref<Comment>` ([ref](core.package.md#ref), [Comment](#comment)) | Optional | — | Optional: a soft reference to the parent comment. |

- `inReplyTo` — Optional: a soft reference to the parent comment. It carries thread structure only, and a reply shares its parent's target.

A target may carry many Comments. Threading is an overlay on the flat list: because a reply keeps pointing at the same target as its parent, a target's comments are still one reverse lookup on `target`.

#### Requirements

##### [comment-author-computed] The author comes from provenance

`author` is a computed projection of the creating actor, taken from the Comment's own provenance. It is server-attributed and read-only, and it is not a client write input: there is no `author` parameter on the create. The service records the authenticated actor and surfaces it here, mirroring `issue`'s computed `createdBy`.

##### [comment-no-natural-key] Comments have no natural key

Two Comments on the same target are distinct resources, each with its own id and history.

##### [comment-edit-revision] An edit is a new revision of the Comment

A Comment keeps its own revision stream, so an edit is observable as a new revision of the Comment (the "edited" affordance), while remaining rev-neutral to its target (principle 1).

##### [comment-reply-shares-target] A reply shares its parent's target

A reply keeps `target` pointing at the same target as its parent; a reply's parent MUST share that target. This MUST is a service-enforced input-defense invariant on the write path. Creating or annotating a `Comment` whose `inReplyTo` names a parent with a different `target` faults `invalid-parameter` (400). `addComment` exposes no `inReplyTo`, so it cannot violate this; the guard covers the generic create path.

##### [comment-reply-dangles] A reply survives its parent

`inReplyTo` dangles like any soft ref: a reply survives its parent's retirement.

##### [comment-order] Comments order by birth time, then id

Comments under one target order by the (`createdAt`, `id`) keyset. `createdAt` is birth time ([[core.lumen#rep]]), populated by the service, so it is always present and the keyset is total. It is fixed across edits, so editing a comment never reshuffles posting order; it is not the revision's commit time. `id` breaks ties between comments created at the same instant.

There is NO predecessor or linked-list pointer, and `inReplyTo` carries thread structure only, never order. A flat timeline is the reverse lookup ordered by (`createdAt`, `id`), with `inReplyTo` ignored. A threaded view builds the tree from `inReplyTo` and orders each group of siblings by the same keyset.

### Label

A label names a tag on one resource. Its natural key is the pair of `target` and `name`.

```lumen
---: Label — a named tag on a target resource.
type Label is Annotation {
  ---: |
    The tag. Together with `target`, it is the natural key, which 0.2.3 enforces with a
    package-layer upsert guard (§1.2).
  name: text,
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `name` | [`text`](#text) | Required | The tag. Together with `target`, it is the natural key, which 0.2.3 enforces with a package-layer upsert guard (§1.2). |

**Why the key is not `unique`.** The key is a natural-key constraint on a **resource**, not `unique` on a rel. `unique rel<F, T>` keys on a rel's natural key (the type that declares `unique`, `source`, `target`) and excludes ordinary body fields ([[core.lumen#rel]]). Label is not a rel, and `name` is a value, not a resource endpoint, so a rel's `unique` cannot express this key. The resource itself has to carry the key, over one ref property (`target`) and one value property (`name`).

**The 0.2.4 plan.** Core will gain a resource natural-key modifier, the resource analogue of rel `unique`. It derives the id deterministically from a declared key tuple, which may mix ref and value properties (for example `unique(target, name)`). That makes the key a core invariant and restores the replica guarantee. The key tuple is written explicitly here so the 0.2.4 switch is mechanical: the 0.2.3 package-layer guard simply retires once core carries the key.

#### Requirements

##### [label-key-upsert] Adding an existing label upserts

Core has no resource-level natural-key primitive (`unique` is defined for `rel<>` only, deriving the id from the type that declares it, `source` and `target`). So for 0.2.3 the at-most-one-per-(`target`, `name`) rule is enforced at the package and operation layer, not by a core-derived id. Adding a label with an existing (`target`, `name`) UPSERTS onto the existing Label rather than minting a second, and a service MUST NOT surface two Labels with the same (`target`, `name`) on one target.

##### [label-replica-gap] No same-key replica guarantee in 0.2.3

Because the id is not derived from the key, 0.2.3 does NOT get the guarantee that rel `unique` gives `Dependency`, that the same key always resolves to one id. Concurrent adds of the same key on separate replicas may briefly produce two ids, which a later reconcile collapses.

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

For `query`, `count` and `search`, the request URL selects the store.
Under [Protocol Call](protocol.lumen.md#s5-2), reject any top-level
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

**Bounds in discovery.** A service's limits ride in discovery as this package's capability metadata: the `SearchMode`s it supports, whether it offers `via` traversal, and `maxGraphDepth`.

A read returns its result or reports a `Problem` for malformed input or an unsupported capability. The four reads declare no domain error.

The following codes identify package faults.

| Code | When |
|---|---|
| `query-capability-unsupported` | A predicate the operation does not support, including an unavailable `via` traversal. |
| `search-mode-unsupported` | A `SearchMode` the service does not offer. |
| `match-mode-unsupported` | A `matches.using` the service does not offer, such as `regex`. |
| `graph-depth-exceeded` | A depth past `maxGraphDepth`. |

## query

Return matching resources as a finite sequence. Choose JSON for a single array or JSON Lines for incremental delivery.

```lumen
---: Query current resources in order, with optional projection.
---extern.bdp.produces: [json, jsonl]
---extern.cli.name: "query"
---bdp.path: stdlib/query
readonly operation query(
    ---: The predicate.
    where: QueryExpr,

    ---: The sort keys, primary first, as core's `SortKey`.
    sort?: [ SortKey ],

    ---: Projects each resource.
    select?: selector,

    ---: Maximum number of matches to deliver.
    limit?: integer
  )
  ---: Matching resources in order.
  -> [ProjectedResource]
```

**Parameters**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `where` | [`QueryExpr`](#queryexpr) | Required | The predicate. |
| `sort` | `[SortKey]` ([SortKey](core.package.md#sortkey)) | Optional | The sort keys, primary first, as core's `SortKey`. |
| `select` | [`selector`](core.package.md#selector) | Optional | Projects each resource. |
| `limit` | [`integer`](model.package.md#integer) | Optional | Maximum number of matches to deliver. |

**Returns**

| Type | Description |
| --- | --- |
| `[ProjectedResource]` ([ProjectedResource](core.package.md#projectedresource)) | Matching resources in order. |

### QueryExpr

Combine field conditions with Boolean operators or traverse an edge to test a related resource. A flat Core filter becomes an `all` of `cond` expressions.

```lumen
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
  ---: Traverse a relationship and match on the far end.
  via  { edge: PathString, direction: "out" | "in" = "out", where?: QueryExpr }
}
```

**Alternatives**

| Kind | Payload | Description |
| --- | --- | --- |
| `all` | `{ of: [QueryExpr] }` ([QueryExpr](#queryexpr)) | Conjunction — every sub-expression must hold (an empty `of` is vacuously true). |
| `any` | `{ of: [QueryExpr] }` ([QueryExpr](#queryexpr)) | Disjunction — at least one sub-expression must hold. |
| `not` | `{ expr: QueryExpr }` ([QueryExpr](#queryexpr)) | Negation. |
| `cond` | `{ condition: listCondition }` ([listCondition](core.package.md#listcondition)) | A leaf — one base field condition ([[core.lumen#listCondition]]). |
| `via` | `{ edge: PathString, direction?: "out" \| "in", where?: QueryExpr }` ([PathString](model.package.md#pathstring), [QueryExpr](#queryexpr)) | Traverse a relationship and match on the far end. |

#### Requirements

##### [queryexpr-wire-encoding] How a `QueryExpr` is encoded

A `QueryExpr` is internally tagged with a `kind` discriminator, the convention of [[core.lumen#Outcome]] and [[core.lumen#listCondition]]: `{"kind":"all","of":[…]}`, `{"kind":"any","of":[…]}`, `{"kind":"not","expr":…}`, `{"kind":"cond","condition":<listCondition>}`, `{"kind":"via","edge":…,"direction":"out"|"in","where"?:…}`. `cond.condition` carries a core `listCondition` verbatim, in the same kind-tagged, root-addressed `FieldPath` array encoding. So a flat `where: Filter` [c₁, c₂] is exactly `{"kind":"all","of":[{"kind":"cond","condition":c₁},{"kind":"cond","condition":c₂}]}`.

##### [queryexpr-conditions] Evaluate conditions on the selected resource

Evaluate each `cond` against the resource selected at that point in the expression.
The operation receiving the predicate determines which conditions it supports.
Neither Protocol List nor Core `list` supplies limits for Stdlib reads.
An unsupported condition faults `query-capability-unsupported`. An unsupported
`matches.using` mode faults `match-mode-unsupported`.

A condition on a member a resource lacks does not match that resource ([[core.lumen#listCondition]]), and that holds for `ne` too. So `ne` never matches a resource without the member. To ask "is not", counting resources that lack the member, write `not` over `eq`.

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

#### [query-order] Apply the requested sort keys

Apply [[core.lumen#SortKey]] entries in order, primary key first. An omitted
`direction` means `asc`. In ascending order, missing fields and structured
values precede all scalars. Order scalars as `null` < `false` < `true` <
numbers < strings. Compare numbers numerically and strings by Unicode code
point. Reverse the order for `desc`.

#### [query-delivery] Check the terminal reply

For example, if the installed ID is `sys/packages/stdlib/query`, send one request to `POST /sys/packages/stdlib/query/-/call`. For JSON Lines, consume the values and
check the terminal reply as specified in [Protocol Call](protocol.lumen.md#s5-2).

## search

Search the addressed store for `text` and return the best matches first.
`where` filters the corpus before ranking. It accepts the same predicates
as [query](#query). Choose lexical, semantic or hybrid search with `mode` and
expand each hit inline with `select`. The native command is `bd search`.

```lumen
---: Rank matching resource bodies in the addressed store, best first.
---extern.cli.name: "search"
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

    ---: Expands each hit's resource inline.
    ---extern.cli.flag: select
    select?: selector,

    ---: The most hits to return (`-n`).
    ---extern.cli.short: n
    limit?:  integer
  )
  ---: Up to `limit` hits, best first.
  -> [ SearchHit ]
```

**Parameters**

| Name | Type | Presence | Default | Description |
| --- | --- | --- | --- | --- |
| `text` | `string` | Required | — | What to search for (positional). |
| `where` | [`QueryExpr`](#queryexpr) | Optional | — | Pre-filters the corpus, with the same predicate language as `query`. |
| `mode` | [`SearchMode`](#searchmode) | Optional | `"lexical"` | Lexical (the default), semantic or hybrid. |
| `select` | [`selector`](core.package.md#selector) | Optional | — | Expands each hit's resource inline. |
| `limit` | [`integer`](model.package.md#integer) | Optional | — | The most hits to return (`-n`). |

**Returns**

| Type | Description |
| --- | --- |
| `[SearchHit]` ([SearchHit](#searchhit)) | Up to `limit` hits, best first. |

### SearchMode

How a search matches — `lexical` (substring / full-text, the floor for any `search` service), `semantic` (embedding similarity), or `hybrid` (both, fused).

```lumen
---: How a search matches — `lexical` (substring / full-text, the floor for any `search` service).
type SearchMode is
  ---: Substring or full-text. This is the floor for any `search` service.
  "lexical"
  ---: Embedding similarity.
  | "semantic"
  ---: Both, fused.
  | "hybrid"
```

**Alternatives**

| Value | Description |
| --- | --- |
| `"lexical"` | Substring or full-text. This is the floor for any `search` service. |
| `"semantic"` | Embedding similarity. |
| `"hybrid"` | Both, fused. |

### SearchHit

One ranked search result — the matched resource, its relevance score (higher = better; the scale is service-defined and comparable only WITHIN one response), and an optional highlighted snippet.

```lumen
---: One ranked search result — the matched resource.
type SearchHit {
  ---: The matched resource.
  resource: ref<resource>,

  ---: |
    Its relevance: higher is better. The scale is set by the service and is comparable only within
    one response.
  score:    number,

  ---: An optional highlighted excerpt.
  snippet?: string
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `resource` | `ref<Resource>` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | The matched resource. |
| `score` | `number` | Required | Its relevance: higher is better. The scale is set by the service and is comparable only within one response. |
| `snippet` | `string` | Optional | An optional highlighted excerpt. |

### Requirements

#### [search-not-paged] Search is bounded, not paged

`search` returns a ranked array bounded by `limit`.

#### [search-modes] Lexical is the floor

`search` reads or faults, with no domain error. `lexical` is the floor every `search` service offers. Requesting a `mode` the service does not advertise faults `search-mode-unsupported`.

#### [search-score-scope] Scores rank one response only

Scores order one response. They are not comparable across calls or services.

## graph

Traverse relationships from one or more roots into a `Subgraph`. `edgeTypes` restricts which `rel<>` types to follow (type-path prefix; absent = all); `direction` follows `source→target` (`out`), `target→source` (`in`), or `both`; `depth` caps the hops. The generic form of issue.lumen's `getDependencyTree`, over any `rel<>`.

```lumen
---: Traverse relationships from one or more roots into a `Subgraph`.
---extern.cli.name: "graph"
---bdp.path: stdlib/graph
readonly operation graph(
    ---: Where to start (positional).
    ---extern.cli.positional: 0
    roots:      [ ref<resource> ],

    ---: Which `rel<>` types to follow, by type-path prefix. Absent means all.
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
    select?:    selector
  )
  ---: The `Subgraph` reached.
  -> Subgraph
```

**Parameters**

| Name | Type | Presence | Default | Description |
| --- | --- | --- | --- | --- |
| `roots` | `[ref<Resource>]` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | — | Where to start (positional). |
| `edgeTypes` | `[PathString]` ([PathString](model.package.md#pathstring)) | Optional | — | Which `rel<>` types to follow, by type-path prefix. Absent means all. |
| `direction` | `"out" \| "in" \| "both"` | Optional | `"out"` | `out` follows source to target (the default), `in` follows target to source, and `both` follows either. |
| `depth` | [`integer`](model.package.md#integer) | Optional | `1.0` | The most hops to take (`-d`). The default is 1. |
| `select` | [`selector`](core.package.md#selector) | Optional | — | Expands each node's resource inline. |

**Returns**

| Type | Description |
| --- | --- |
| [`Subgraph`](#subgraph) | The `Subgraph` reached. |

### GraphNode

A node identifies a reached resource and its minimum distance from the roots.

```lumen
---: One resource reached by a traversal, with the fewest hops from any root at which it was found.
type GraphNode {
  ---: The resource.
  resource: ref<resource>,

  ---: The fewest hops from any root at which it was found.
  depth: integer
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `resource` | `ref<Resource>` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | The resource. |
| `depth` | [`integer`](model.package.md#integer) | Required | The fewest hops from any root at which it was found. |

### GraphEdge

The edge and both endpoints let clients draw the graph without rereading each relationship.

```lumen
---: One relationship traversed — the edge resource itself and its endpoints.
type GraphEdge {
  ---: The edge resource.
  edge:   ref<rel<any, any>>,

  ---: Its type path.
  type:   PathString,

  ---: Its source endpoint.
  source: ref<resource>,

  ---: Its target endpoint.
  target: ref<resource>
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `edge` | `ref<rel<any, any>>` ([ref](core.package.md#ref), [rel](core.package.md#rel)) | Required | The edge resource. |
| `type` | [`PathString`](model.package.md#pathstring) | Required | Its type path. |
| `source` | `ref<Resource>` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | Its source endpoint. |
| `target` | `ref<Resource>` ([ref](core.package.md#ref), [Resource](core.package.md#resource)) | Required | Its target endpoint. |

### Subgraph

The traversal returns the reachable nodes and the edges between them.

```lumen
---: The result of a `graph` traversal — the reachable nodes and the edges among them.
type Subgraph { nodes: [ GraphNode ], edges: [ GraphEdge ] }
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `nodes` | `[GraphNode]` ([GraphNode](#graphnode)) | Required |
| `edges` | `[GraphEdge]` ([GraphEdge](#graphedge)) | Required |

#### Requirements

##### [subgraph-membership] Include each node once and retain cycle edges

Include each node once at its lowest depth. Retain edges that close cycles. Return the bounded graph in one result.

### Requirements

#### [graph-depth-bound] Too deep faults rather than truncating

`depth` is bounded by the advertised `maxGraphDepth`. A request above it faults `graph-depth-exceeded` rather than silently truncating.

#### [graph-breadth-first] Traversal terminates on cycles

`graph` reads or faults, with no domain error. Traversal is breadth-first and visits each node once, so a cyclic graph terminates, and a cycle-closing edge is still emitted.

## count

Count current resources in the addressed store without transferring their
bodies. Use the [query predicate](#queryexpr) to restrict the count or omit `where` to count all current resources.

```lumen
---: Count current resources matching the optional predicate.
---extern.cli.name: "count"
---bdp.path: stdlib/count
readonly operation count(
    ---: The predicate (`--where`).
    ---extern.cli.flag: where
    where?: QueryExpr
  )
  ---: The count.
  -> integer
```

**Parameters**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `where` | [`QueryExpr`](#queryexpr) | Optional | The predicate (`--where`). |

**Returns**

| Type | Description |
| --- | --- |
| [`integer`](model.package.md#integer) | The count. |

### Requirements

#### [count-predicate] What `count` accepts

`count` reads or faults, with no domain error. Its `where` accepts a
`QueryExpr`. An implementation limited to flat filters MAY accept only
an `all` of `cond` expressions and fault `query-capability-unsupported`
on richer predicates.

## Resource and compatibility types

### KvEntry

A key-value entry stores a string under a dotted key within a scope. The native command is `bd kv`.

```lumen
---: A general-purpose scoped key-value entry.
type KvEntry is Bead {
  ---: The entry's value, opaque text. The key is the resource `id`.
  value: string,
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `value` | `string` | Required | The entry's value, opaque text. The key is the resource `id`. |

Use Core `show` to read an entry, `create` or `update` to set its value,
`list` to find entries and `delete` to clear one. These entries hold user
data. The `ops` package keeps operational settings in `config`.

#### Requirements

##### [kv-config-disjoint] `kv` and configuration never share keys

`kv` and `ops` configuration MUST NOT share keys.

##### [kv-reserved-namespaces] Reserved namespaces are refused

The `id` is the key, and `value` is opaque text. Reserved key namespaces (`memory.*`, `sync.*`, `config.*` and others) are refused.

##### [kv-ordinary-resource] A kv entry is an ordinary resource

A `KvEntry` is an ordinary resource, with its own revision and provenance. It is not ephemeral unless stored that way.

### DeleteOutcome

The legacy proposed package uses this result for one deletion target.
For multiple targets, clients resolve each remote and invoke Core
`delete` individually, preserving request order and per-target failures.

```lumen
---: The outcome for one legacy deletion target.
type DeleteOutcome {
  ---: The target this outcome is for.
  ref:      ref<any>,

  ---: |
    `deleted` (tombstone minted), `would-delete` (a `dryRun` projection of a real retirement).
  status:   "deleted" | "would-delete" | "skipped" | "not-found" | "blocked",

  ---: The tombstone revision — minted now on `deleted`.
  rev?:     Rev,

  ---: Every id retired for this target — the target itself plus, under `cascade`.
  retired?: [ ref<any> ],

  ---: |
    Why, when `blocked`, `skipped`, or `not-found` (e.g. `referential-integrity` for a restricted
    cascade).
  reason?:  string
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `ref` | `ref<any>` ([ref](core.package.md#ref)) | Required | The target this outcome is for. |
| `status` | `"deleted" \| "would-delete" \| "skipped" \| "not-found" \| "blocked"` | Required | `deleted` (tombstone minted), `would-delete` (a `dryRun` projection of a real retirement). |
| `rev` | [`Rev`](model.package.md#rev) | Optional | The tombstone revision — minted now on `deleted`. |
| `retired` | `[ref<any>]` ([ref](core.package.md#ref)) | Optional | Every id retired for this target — the target itself plus, under `cascade`. |
| `reason` | `string` | Optional | Why, when `blocked`, `skipped`, or `not-found` (e.g. `referential-integrity` for a restricted cascade). |
