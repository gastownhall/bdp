# stdlib — the standard library package

The `stdlib` package holds the shared types and cross-cutting operations that sit above core. It has three parts:

- **§1, the annotation model** — `Annotation`, and its two concrete kinds, `Comment` and `Label`.
- **§2, the standard operations** — `query`, `search`, `graph`, `batch`, `count` and `showResources`, which extend core's primitive floor (`show` and `list`).
- **§3, surface-coverage operations** — the generic data and analysis commands of the native `bd serve` surface that are not core or `issue`: `kv`, `stale`, duplicate detection, `lint`, `deleteResources` and `reflect`, and the CLI-shaped operations `updateResources`, `listResources` and `showHistory`.

## How to read this file

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. Everything outside those fences is prose and is not extracted. Inside the fences, every attribute is a `---` line of YAML (donnabox/lumen#47): `---: text` is a description (Markdown), and `---key: value` (no space after `---`) carries keyed metadata such as CLI hints. When it extracts the fences, `scripts/lumen-md-extract.py` lowers them to the one-line `/// key: value` form the generators read. That lowered form is also committed, generated, at `specs/generated/packages/stdlib.lumen`, for anyone who generates from it.

Each declaration follows one layout: a heading naming it; a sentence or two of prose introducing it; its fence, which opens with the declaration's own short `---:` description and in which each field, parameter, union option and return clause carries its own `---:` description; then free-form prose. What a conforming service must do is stated separately, in the **requirements** that follow. A requirement is a prose section introduced by a ` ```yaml ` block carrying its `id`, `type: requirement`, and `applies-to` (the declarations it governs). Each one names a single testable constraint.

## §1 background: where the annotation model comes from

The annotation model is what the `issue` package's computed `labels` and `comments` projections resolve against. An **Annotation** is a resource that points at a target resource and carries its own payload. `Label` and `Comment` are the two annotations `issue` uses today, each generalised from a single target type to any resource.

This refines the as-needed record that landed with #403 (commit `07b65251`):

- The open question there is now **resolved**: annotations are resources that **softly** reference their target, not `rel<>` edges (§1.0).
- Rev-neutrality is stated as a requirement (principle 1 below).
- `Comment` gains a computed `author` (projected from provenance, not a write input) and threading through `inReplyTo`, where a reply shares its parent's target.
- `Label`'s (`target`, `name`) key is **ruled** (§1.2). In 0.2.3 it is enforced at the package layer, as an upsert guard with no core change. A core natural-key primitive is deferred to 0.2.4, where it restores the replica guarantee.

## §1 design principles

1. **Annotations are rev-neutral towards their target.** Creating, editing or deleting an annotation never advances its target's revision, emits no change event on the target, and never enters the target's content hash. The annotation has its own identity, revision history and provenance, and its own revision advances normally. This is not a special rule. It follows from the target being untouched, under core's revision rule that "the revision changes exactly when the resource's state changes" ([[core.lumen#Rev]]). An annotation is a separate resource, and the target does not name it.
2. **Point at the target, don't own it, and point softly.** An annotation names its target with a `target: ref<resource>` property. That reference is **soft**, not structural. It tolerates a retired target and resolves to its tombstone, and the target never cascades its retirement to the annotation. Contrast a `rel<>`'s structural `source` and `target`, which a scope cascades or restricts ([[core.lumen#rel]]). The target's view of its annotations (`issue`'s `labels` and `comments`) is a computed projection.
3. **Projection is a reverse lookup, and revision-transparent.** A target's `labels` and `comments` are computed by walking the `target` reference in reverse. Computing one never advances the target's revision, emits no event, and never enters its content hash.

## Shared types

### `text`

Free text: a nominal refinement of `string`.

```lumen!
---: Free text — a nominal string.
type text is string
```

## §1. The annotation model

### §1.0 Resolved: an annotation is a resource, not an edge

The #403 record left open whether an annotation should be a `rel<resource, …>` edge (like `issue`'s `Dependency`) or a resource with a `target` property. It is a resource with a `target` property, for three reasons, each grounded in core:

1. **There is no second endpoint.** A `rel<F, T>` is defined by its structural `source` and `target` pair: "nothing distinguishes a relationship but its structural `source`/`target` pair" ([[core.lumen#rel]]). An annotation has exactly one resource reference (its target) plus a value payload (`body`, `author`, `name`). A comment's `author` is a native string, not a ref. Modelling an annotation as a rel would mean inventing a spurious endpoint.
2. **Core already classifies this case.** A reference that only points at a resource ("a note, an annotation") is a **soft** reference, as opposed to an edge's structural endpoints ([[core.lumen#rel]] uses exactly this example). A soft reference tolerates a retired target and resolves to its tombstone, while a structural endpoint never outlives its resource. Annotations want the soft behaviour: a comment on a deleted issue should survive and resolve to the issue's tombstone, not be retired with it, and not pin the issue open.
3. **The payload is the point.** A rel's fields describe the relationship (`Dependency`'s `createdBy` and `threadId`), and a relationship without its endpoints is nothing. An annotation's `body` or `name` is its reason to exist; the target is just what it is attached to. That is a resource with a soft ref, not an edge.

**A rule of thumb for future packages:** two resources genuinely related call for a `rel<>` (an edge: structural, keyed on the pair). One resource annotated by a free-standing payload calls for an Annotation (a resource: a soft ref, keyed on its target and its own fields).

The `issue` package keeps `labels` and `comments` as computed projections over this model (principle 3). It does not fold them into `Issue`.

**Storage, informatively.** Implementations typically back annotations with an indexed side-store keyed on `target`, so the reverse-lookup projections resolve as a fast scan rather than a full walk. The spec mandates no storage; this is the expected specialisation, not a requirement.

### `Annotation`

A resource that points at a target resource and carries its own payload. It is abstract: only the concrete annotations below are instantiated.

Annotation — a rev-neutral resource that points AT a target resource and carries its own payload. `abstract` — only the concrete annotations below are instantiated.

```lumen!
---: |
  Annotation — a rev-neutral resource that points AT a target resource and carries its own payload.
abstract type Annotation is Bead {
  ---: The annotated resource, as a soft reference.
  target: ref<resource>,
}
```

```yaml
id: req.annotation-rev-neutral
type: requirement
applies-to: ["#Annotation"]
```

### Annotations never touch their target's revision

Writing, editing or removing an Annotation NEVER advances its `target`'s revision, emits NO change event on the target, and NEVER enters the target's content hash. This holds because the write does not touch the target: the Annotation is a separate resource, and the target does not name it.

```yaml
id: req.annotation-own-revision
type: requirement
applies-to: ["#Annotation"]
```

### An annotation has its own history

The Annotation has its own identity, revision history and provenance. Its own revision advances normally, and its own write does emit a change event on the Annotation.

```yaml
id: req.annotation-soft-target
type: requirement
applies-to: ["#Annotation"]
```

### The target is a soft reference

`target` is a soft reference ([[core.lumen#rel]]): a plain `ref<resource>` body property, not the structural `source`/`target` of a `rel<>`. It tolerates a retired target and resolves to the target's tombstone. An Annotation never cascades or restricts its target's retirement.

```yaml
id: req.annotation-computed-projection
type: requirement
applies-to: ["#Annotation"]
```

### A target sees its annotations by reverse lookup

An Annotation is not a field on its target. A target's view of its annotations is a computed projection (see `issue`'s `labels` and `comments`), computed by walking `target` in reverse.

### `Comment`

Free-text commentary on a target resource.

```lumen!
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

- `inReplyTo` — Optional: a soft reference to the parent comment. It carries thread structure only, and a reply shares its parent's target.

A target may carry many Comments. Threading is an overlay on the flat list: because a reply keeps pointing at the same target as its parent, a target's comments are still one reverse lookup on `target`.

```yaml
id: req.comment-author-computed
type: requirement
applies-to: ["#Comment"]
```

### The author comes from provenance

`author` is a computed projection of the creating actor, taken from the Comment's own provenance. It is server-attributed and read-only, and it is not a client write input: there is no `author` parameter on the create. The service records the authenticated actor and surfaces it here, mirroring `issue`'s computed `createdBy`.

```yaml
id: req.comment-no-natural-key
type: requirement
applies-to: ["#Comment"]
```

### Comments have no natural key

Two Comments on the same target are distinct resources, each with its own id and history.

```yaml
id: req.comment-edit-revision
type: requirement
applies-to: ["#Comment"]
```

### An edit is a new revision of the Comment

A Comment keeps its own revision stream, so an edit is observable as a new revision of the Comment (the "edited" affordance), while remaining rev-neutral to its target (principle 1).

```yaml
id: req.comment-reply-shares-target
type: requirement
applies-to: ["#Comment"]
```

### A reply shares its parent's target

A reply keeps `target` pointing at the same target as its parent; a reply's parent MUST share that target. This MUST is a service-enforced input-defense invariant on the write path. Creating or annotating a `Comment` whose `inReplyTo` names a parent with a different `target` faults `invalid-parameter` (400). `addComment` exposes no `inReplyTo`, so it cannot violate this; the guard covers the generic create path.

```yaml
id: req.comment-reply-dangles
type: requirement
applies-to: ["#Comment"]
```

### A reply survives its parent

`inReplyTo` dangles like any soft ref: a reply survives its parent's retirement.

```yaml
id: req.comment-order
type: requirement
applies-to: ["#Comment"]
```

### Comments order by birth time, then id

Comments under one target order by the (`createdAt`, `id`) keyset. `createdAt` is birth time ([[core.lumen#rep]]), populated by the service, so it is always present and the keyset is total. It is fixed across edits, so editing a comment never reshuffles posting order; it is not the revision's commit time. `id` breaks ties between comments created at the same instant.

There is NO predecessor or linked-list pointer, and `inReplyTo` carries thread structure only, never order. A flat timeline is the reverse lookup ordered by (`createdAt`, `id`), with `inReplyTo` ignored. A threaded view builds the tree from `inReplyTo` and orders each group of siblings by the same keyset.

### `Label`

A named tag on a target resource. Its natural key is (`target`, `name`): there is at most one Label of a given `name` on a given target, and adding one with the same key again is an upsert onto the same id.

Label — a named tag on a target resource. Its natural key is (`target`, `name`): at most one Label of a given `name` on a given target, and a same-key re-add is an upsert onto the one id.

```lumen!
---: Label — a named tag on a target resource.
type Label is Annotation {
  ---: |
    The tag. Together with `target`, it is the natural key, which 0.2.3 enforces with a
    package-layer upsert guard (§1.2).
  name: text,
}
```

**Why the key is not `unique`.** The key is a natural-key constraint on a **resource**, not `unique` on a rel. `unique rel<F, T>` keys on a rel's natural key (concrete `type`, `source`, `target`) and excludes ordinary body fields ([[core.lumen#rel]]). Label is not a rel, and `name` is a value, not a resource endpoint, so a rel's `unique` cannot express this key. The resource itself has to carry the key, over one ref property (`target`) and one value property (`name`).

**The 0.2.4 plan.** Core will gain a resource natural-key modifier, the resource analogue of rel `unique`. It derives the id deterministically from a declared key tuple, which may mix ref and value properties (for example `unique(target, name)`). That makes the key a core invariant and restores the replica guarantee. The key tuple is written explicitly here so the 0.2.4 switch is mechanical: the 0.2.3 package-layer guard simply retires once core carries the key.

```yaml
id: req.label-key-upsert
type: requirement
applies-to: ["#Label"]
```

### Adding an existing label upserts

Core has no resource-level natural-key primitive (`unique` is defined for `rel<>` only, deriving the id from `source` and `target`). So for 0.2.3 the at-most-one-per-(`target`, `name`) rule is enforced at the package and operation layer, not by a core-derived id. Adding a label with an existing (`target`, `name`) UPSERTS onto the existing Label rather than minting a second, and a service MUST NOT surface two Labels with the same (`target`, `name`) on one target.

```yaml
id: req.label-replica-gap
type: requirement
applies-to: ["#Label"]
```

### No same-key replica guarantee in 0.2.3

Because the id is not derived from the key, 0.2.3 does NOT get the guarantee that rel `unique` gives `Dependency`, that the same key always resolves to one id. Concurrent adds of the same key on separate replicas may briefly produce two ids, which a later reconcile collapses.

## §2. The standard operations

These are the cross-cutting capabilities that sit **above** core's primitive floor. Core's floor is `show` plus `list(where: Filter)`: a flat conjunction, "the low bar every service supports" ([[core.lumen#list]]). The operations here are optional extras a service **may** advertise on top:

| Op | What it adds |
|---|---|
| `query` | The full boolean and traversal filter core defers to "the stdlib": `list`'s flat `Filter` made rich (nested and/or/not plus edge traversal). |
| `search` | Ranked text search (lexical, semantic or hybrid) over bodies. |
| `graph` | Traversal of `rel<>` edges from roots into a subgraph: the generic form of `issue`'s `getDependencyTree`, over any relationship. |
| `batch` | Many invocations in one request, atomic or best-effort. |
| `count` | The aggregate reduction (a number, no bodies) that `issue` §2.A's `count` verb lowers to. |
| `showResources` | A point-read of one resource or many that reports which ids were missing (§2.6). |

`exists` needs no op of its own: it is `count … > 0`. `showResources` has its own op, because a `batch` of `show`s loses which ids were absent, and native `bd show <id>...` wants one snapshot partitioned by misses.

**How they are reached.** Each is an intrinsic operation (native, no stored implementation), addressed by its well-known path under this package (`stdlib/query`, …) and invoked through core `call` ([[core.lumen#call]]). A service lists the ops it offers in discovery, and one it does not advertise is simply absent. A floor service offers none of them, and `show` and `list` still work.

**CLI.** The package mounts its commands at the top of the `bd` tree (`cli.mount: "/"`), and each op has a simple `cli.name`. So the catalog renders `bd query`, `bd search`, `bd graph`, `bd batch` and `bd count` directly ([[core.lumen#discovery]]).

**Bounds in discovery.** A service's limits ride in discovery as this package's capability metadata: the `SearchMode`s it supports, whether it offers `via` traversal, `maxGraphDepth`, and `maxBatch`.

**Error model** (as `issue` §2.0). A safe query (`fn`) reads or faults with a `Problem` (malformed input, an unsupported capability) and declares no domain error. `batch` (`command`) carries each item's own `Outcome` and needs no top-level error. `Scope`, `Filter`, `listCondition`, `selector`, `ReadRequest`, `Outcome`, `rep`, `source`, `PathString` and `FieldPath` are core types.

**Package fault codes** (a `Problem`'s `code`):

| Code | When |
|---|---|
| `query-capability-unsupported` | A `via` traversal the service does not offer. |
| `search-mode-unsupported` | A `SearchMode` the service does not offer. |
| `match-mode-unsupported` | A `matches.using` the service does not offer, such as `regex`. |
| `graph-depth-exceeded` | A depth past `maxGraphDepth`. |
| `limit-exceeded` | A batch past `maxBatch`. This is core's existing 422 static-bound code, not a new `batch-*` code. |
| `nested-batch-unsupported` | A batch item whose op is `stdlib/batch`. |
| `atomic-unsupported` | An atomic batch before the atomic lowering lands. |
| `capability-not-supported` | A `deleteResources` with `cascade: true` against a scope that does not advertise `cascade` ([[core.lumen#DeleteCaps]]). |

`referential-integrity` is not a package code. It is a core `delete` fault ([[core.lumen#ProblemCode]]), surfaced here per target as a `blocked` `DeleteOutcome` carrying that `reason`.

### §2.1 `query`

`query` is `list`'s rich sibling.

#### `QueryExpr`

The full query predicate: a tree of boolean combinators over `list`'s leaf conditions, plus edge traversal.

The full query predicate — the rich form of list's flat [[core.lumen#Filter]]. A tree of boolean combinators over the same leaf conditions, plus edge traversal. `cond` reuses the base `listCondition` verbatim, so every `where: Filter` is a degenerate `all` of `cond`s — floor and capability speak ONE condition language.

```lumen!
---: The full query predicate — the rich form of list's flat [[core.lumen#Filter]].
type QueryExpr = union {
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

- `via` — Traverse a relationship and match on the far end — holds when a neighbor reached over `edge` (a `rel<>` type-path) in `direction` satisfies `where`. The generic "has a neighbor such that" test.

It is the rich form of `list`'s flat [[core.lumen#Filter]]. Because `cond` reuses core's `listCondition` verbatim, every `where: Filter` is a degenerate `all` of `cond`s, so the floor and the capability speak one condition language.

The scope's `ListCaps.conditions` ([[core.lumen#ListCaps]]) bound the leaves: a `cond` whose condition the scope does not advertise for `list` faults as the same condition does in `list`'s `where`.

A condition on a member a resource lacks does not match that resource ([[core.lumen#listCondition]]), and that holds for `ne` too. So `ne` never matches a resource without the member. To ask "is not", counting resources that lack the member, write `not` over `eq`.

```yaml
id: req.queryexpr-wire-encoding
type: requirement
applies-to: ["#QueryExpr"]
```

#### How a `QueryExpr` is encoded

A `QueryExpr` is internally tagged with a `kind` discriminator, the convention of [[core.lumen#Outcome]] and [[core.lumen#listCondition]]: `{"kind":"all","of":[…]}`, `{"kind":"any","of":[…]}`, `{"kind":"not","expr":…}`, `{"kind":"cond","condition":<listCondition>}`, `{"kind":"via","edge":…,"direction":"out"|"in","where"?:…}`. `cond.condition` carries a core `listCondition` verbatim, in the same kind-tagged, root-addressed `FieldPath` array encoding. So a flat `where: Filter` [c₁, c₂] is exactly `{"kind":"all","of":[{"kind":"cond","condition":c₁},{"kind":"cond","condition":c₂}]}`.

#### `Sort`

One sort key over a result set. `sort` parameters take an ordered list, where the first key is primary.

```lumen!
---: One sort key over the result set; `sort` is an ordered list (the first key is primary).
type Sort = {
  ---: The field to sort on.
  field: FieldPath,

  ---: |
    `asc` (the default) or `desc`.
  order: "asc" | "desc" = "asc"
}
```

#### `query`

The current resources in `scope` that match a `QueryExpr`, ordered by `sort` and projected by `select`: the first of them in the reply, and a channel for the rest. `bd query`.

The full query — list's rich sibling. The current resources in `scope` matching a boolean/traversal `QueryExpr`, ordered by `sort`, projected by `select`. The capability form of `list(where: Filter)`; a flat `Filter` is the degenerate case. The reply carries the first matching resources, and a channel that carries the rest when more remain, read with core `pull` ([[core.lumen#pull]]). The query travels once, in the call. (`stdlib/query`; `cli.name: "query"` → `bd query`.)

```lumen!
---: The full query — list's rich sibling: the first matches in the reply, and a channel for the rest.
---bdp.path: stdlib/query
fn query(
    ---: Where to look.
    scope: Scope,

    ---: The predicate.
    where: QueryExpr,

    ---: The sort keys, primary first.
    sort?: [ Sort ],

    ---: Projects each resource.
    select?: selector,

    ---: The most resources to return in the reply itself; at least `1`.
    limit?: integer
  )
  ---: The first matching resources, and a channel for the rest when more remain.
  -> QueryResult
```

It is the capability form of `list(where: Filter)`, of which a flat `Filter` is the degenerate case.

```http
POST /sys/packages/stdlib/query/-/call  →  the first resources, and a channel if more remain
GET  /{channel}/-/pull?limit=50         →  the next page
GET  /{channel}/-/pull?after=…          →  the page after that
```

A result that fits in the reply takes one request and makes no channel. Each later page is a plain `GET` that carries only a position and a size; the query is never sent again.

The messages in full. The operation is called at its path from the root, as any installed package member is ([[core.lumen#call]]): `/sys/packages/stdlib/query` where the package is installed under the binding `stdlib`. The reply is `call`'s usual outcome, and its value is a [[#QueryResult]]. The channel's id, read as a path from the root, is the `pull` address.

```http
POST /sys/packages/stdlib/query/-/call
{ "arguments": [
    { "name": "where", "value": { …a QueryExpr… } },
    { "name": "sort",  "value": [ { "field": ["updatedAt"], "order": "desc" } ] },
    { "name": "limit", "value": 50 } ] }

200
{ "outcome": { "kind": "success", "value": {
    "initial": [ { …a resource… }, { …a resource… } ],
    "channel": { "id": "…the channel's id…" } } }, … }

GET /…the channel's id…/-/pull?limit=50

200
{ "items": [ { …a resource… }, { …a resource… } ], "cursor": "…" }
```

#### `QueryResult`

The result of [[#query]]: the first matching resources, and a channel that carries the rest.

```lumen!
---: The result of `query` — the first matching resources, and a channel for the rest.
type QueryResult = {
  ---: The first matching resources, in order; each a representation projected under `select`.
  initial:  [ Resource ],

  ---: Carries the resources after `initial`, read with `pull`; absent when `initial` is all of them.
  channel?: ref<Channel>
}
```

```yaml
id: req.query-malformed
type: requirement
applies-to: ["#query"]
```

#### A malformed predicate faults

`query` reads or faults: a malformed predicate faults `malformed-query`. There is no domain error.

```yaml
id: req.query-combinators
type: requirement
applies-to: ["#query", "#QueryExpr"]
```

#### Every combinator is accepted; `via` may be gated

A service advertising `query` MUST accept every boolean combinator (`all`, `any`, `not`, `cond`). `via` traversal MAY be separately capability-gated, and faults `query-capability-unsupported` when the service does not offer it.

```yaml
id: req.query-checked-on-call
type: requirement
applies-to: ["#query"]
```

#### Arguments are checked on the call

A malformed or unsupported argument faults on the **call**, and no channel is made. It never faults later, on a `pull`. A `scope` left out is `null`: the store being addressed.

```yaml
id: req.query-safe
type: requirement
applies-to: ["#query"]
```

#### The call is a read and may be retried

The operation reads; the only thing it may make is its own channel. A client MAY send the call again after a lost reply. Each call makes its own channel, and a channel that is never read is the service's to retire.

```yaml
id: req.query-result
type: requirement
applies-to: ["#query", "#QueryResult"]
```

#### The reply carries the first resources, and a channel only when more remain

`initial` holds the first matching resources, in order, at most `limit`. The scope's `ListCaps.maxLimit` ([[core.lumen#ListCaps]]) bounds `limit`, and a call without `limit` gets the page size the core `list` primitive would give. `limit` is at least `1`; a `limit` below `1` faults `invalid-parameter` (`400`) on the call. A caller that wants a position in the whole result counts the resources in `initial`.

`channel` is present exactly when resources remain after `initial`. An absent `channel` means `initial` is the whole result, and the service makes no channel. A service SHOULD do no work for the channel until it is first read, since a caller that wanted only the first resources never reads it.

```yaml
id: req.query-channel
type: requirement
applies-to: ["#query", "#QueryResult"]
```

#### The channel carries the rest, and ends

`channel` refers to a finite `source` channel that the service creates for the call, as Core allows an operation to return one ([[core.lumen#pull]]). It carries one event for each resource after `initial`, in the same order, so its first event is the resource that follows the last one in `initial`. Each event is the resource's representation itself, projected under `select`, with nothing wrapped around it, so the `items` of a `Page` of this channel are what `initial` holds. The `Page` does not carry `head`. A `pull` with neither `after` nor `from` starts at the channel's first event. `ListCaps.maxLimit` bounds `limit` on a `pull` of this channel too.

The channel ends after its last event, as Core states for a finite channel ([[core.lumen#pull]]). The channel's id is the service's to choose and is opaque to the caller. A cursor of this channel means nothing without the channel's id: a client that hands a cursor to its user to resume with hands over both.

```yaml
id: req.query-fixed
type: requirement
applies-to: ["#query"]
```

#### A delivered position is fixed

Once a position has been delivered it is fixed: a later read of that position delivers the same resource, at the same place in the order. The resources in `initial` are delivered, so the channel never repeats one of them. Positions not yet delivered are not fixed. So a service has a choice. It MAY settle the whole result at the call (the matching resources and their order) and project each page as it is read. Or it MAY work the result out as the caller reads, keeping only what it has delivered.

A later read of a delivered position MAY carry the representation first delivered or the resource's current one. Whether a resource written while the read is in progress appears is not specified, as it is not for the core `list` primitive.

```yaml
id: req.query-transient
type: requirement
applies-to: ["#query"]
```

#### The channel is transient

The channel is `Ephemeral` ([[core.lumen#StorageClass]]), so it is never exported. An ended channel stays readable until the service retires it; the service MAY retire it once it has ended, or when it has gone unread for a time the service chooses. A `pull` of a retired channel faults `resource-erased` (`410`), and the caller invokes the operation again.

The caller that made the channel can read it. Whether any other caller can is the service's choice; a read it refuses faults `forbidden` (`403`).

### §2.2 `search`

Ranked text search.

#### `SearchMode`

How a search matches:

How a search matches — `lexical` (substring / full-text, the floor for any `search` service), `semantic` (embedding similarity), or `hybrid` (both, fused).

```lumen!
---: How a search matches — `lexical` (substring / full-text, the floor for any `search` service).
type SearchMode =
  ---: Substring or full-text. This is the floor for any `search` service.
  "lexical"
  ---: Embedding similarity.
  | "semantic"
  ---: Both, fused.
  | "hybrid"
```

#### `SearchHit`

One ranked search result.

One ranked search result — the matched resource, its relevance score (higher = better; the scale is service-defined and comparable only WITHIN one response), and an optional highlighted snippet.

```lumen!
---: One ranked search result — the matched resource.
type SearchHit = {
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

#### `search`

Ranked text search over resource bodies in `scope`: the matches for `text`, best first. `bd search`.

Ranked text search over resource bodies in `scope` — the matches for `text`, best first. `where` pre-filters the corpus (the same predicate as `query`); `mode` picks lexical / semantic / hybrid; `select` expands each hit's resource inline. (`stdlib/search`; `cli.name: "search"` → `bd search`.)

```lumen!
---: Ranked text search over resource bodies in `scope` — the matches for `text`, best first.
---cli.name: "search"
---bdp.path: stdlib/search
fn search(
    scope:   Scope,

    ---: What to search for (positional).
    ---cli.positional: 0
    text:    string,

    ---: Pre-filters the corpus, with the same predicate language as `query`.
    ---cli.flag: --where
    where?:  QueryExpr,

    ---: Lexical (the default), semantic or hybrid.
    ---cli.flag: --mode
    mode?:   SearchMode = "lexical",

    ---: Expands each hit's resource inline.
    ---cli.flag: --select
    select?: selector,

    ---: The most hits to return (`-n`).
    ---cli.alias: -n
    limit?:  integer
  )
  ---: Up to `limit` hits, best first.
  -> [ SearchHit ]
```

```yaml
id: req.search-modes
type: requirement
applies-to: ["#search", "#SearchMode"]
```

#### Lexical is the floor

`search` reads or faults, with no domain error. `lexical` is the floor every `search` service offers. Requesting a `mode` the service does not advertise faults `search-mode-unsupported`.

```yaml
id: req.search-score-scope
type: requirement
applies-to: ["#search", "#SearchHit"]
```

#### Scores rank one response only

Scores order one response. They are not comparable across calls or services.

```yaml
id: req.search-not-paged
type: requirement
applies-to: ["#search"]
```

#### Search is bounded, not paged

`search` returns a ranked `[SearchHit]` bounded by `limit`. It is NOT a `feed<Resource>` sequence and does NOT use the `Page` cursor envelope, because a caller wants the top matches, not a resumable full stream. `graph`'s `Subgraph` is likewise a bounded structure, not a `Page`. The unified `Page` read envelope ([[core.lumen#Page]]) covers only the ordered, resumable reads (`list`, `query`, `pull`, `revisions`, `export`). Cursoring `search` is a possible future extension, not v0.

### §2.3 `graph`

Relationship traversal.

#### `GraphNode`

One resource reached by a traversal.

```lumen!
---: One resource reached by a traversal, with the fewest hops from any root at which it was found.
type GraphNode = {
  ---: The resource.
  resource: ref<resource>,

  ---: The fewest hops from any root at which it was found.
  depth: integer
}
```

#### `GraphEdge`

One relationship traversed: the edge resource itself and its endpoints, denormalised so a client can draw the graph without re-reading each edge.

One relationship traversed — the edge resource itself and its endpoints, denormalized so a client renders the graph without re-reading each edge.

```lumen!
---: One relationship traversed — the edge resource itself and its endpoints.
type GraphEdge = {
  ---: The edge resource.
  edge:   ref<resource>,

  ---: Its type path.
  type:   PathString,

  ---: Its source endpoint.
  source: ref<resource>,

  ---: Its target endpoint.
  target: ref<resource>
}
```

#### `Subgraph`

The result of a `graph` traversal: the reachable nodes and the edges among them.

The result of a `graph` traversal — the reachable nodes and the edges among them. A node appears ONCE (lowest depth); an edge that closes a cycle is still reported, so the shape is the actual graph, not a spanning tree.

```lumen!
---: The result of a `graph` traversal — the reachable nodes and the edges among them.
type Subgraph = { nodes: [ GraphNode ], edges: [ GraphEdge ] }
```

A node appears once, at its lowest depth. An edge that closes a cycle is still reported, so the shape is the actual graph, not a spanning tree. Like `search`, it is a bounded structure, not a `Page`.

#### `graph`

Traverses relationships from one or more roots into a `Subgraph`: the generic form of `issue`'s `getDependencyTree`, over any `rel<>`.

Traverse relationships from one or more roots into a `Subgraph`. `edgeTypes` restricts which `rel<>` types to follow (type-path prefix; absent = all); `direction` follows `source→target` (`out`), `target→source` (`in`), or `both`; `depth` caps the hops. The generic form of issue.lumen's `getDependencyTree`, over any `rel<>`. (`stdlib/graph`; `cli.name: "graph"` → `bd graph`.)

```lumen!
---: Traverse relationships from one or more roots into a `Subgraph`.
---cli.name: "graph"
---bdp.path: stdlib/graph
fn graph(
    ---: Where to start (positional).
    ---cli.positional: 0
    roots:      [ ref<resource> ],

    ---: Which `rel<>` types to follow, by type-path prefix. Absent means all.
    ---cli.flag: --edge-types
    edgeTypes?: [ PathString ],

    ---: |
      `out` follows source to target (the default), `in` follows target to source, and `both`
      follows either.
    ---cli.flag: --direction
    direction?: "out" | "in" | "both" = "out",

    ---: The most hops to take (`-d`). The default is 1.
    ---cli.alias: -d
    ---cli.flag: --depth
    depth?:     integer = 1,

    ---: Expands each node's resource inline.
    ---cli.flag: --select
    select?:    selector
  )
  ---: The `Subgraph` reached.
  -> Subgraph
```

`bd graph`.

```yaml
id: req.graph-breadth-first
type: requirement
applies-to: ["#graph", "#Subgraph"]
```

#### Traversal terminates on cycles

`graph` reads or faults, with no domain error. Traversal is breadth-first and visits each node once, so a cyclic graph terminates, and a cycle-closing edge is still emitted.

```yaml
id: req.graph-depth-bound
type: requirement
applies-to: ["#graph"]
```

#### Too deep faults rather than truncating

`depth` is bounded by the advertised `maxGraphDepth`. A request above it faults `graph-depth-exceeded` rather than silently truncating.

### §2.4 `batch`

Many invocations in one request.

#### `BatchItem`

One invocation inside a `batch`.

One invocation inside a `batch` — the op to run (a primitive name like `create`/`patch`/`delete`, or an operation path like `issue/claim`) and its `arguments` (the same name/value shape as [[core.lumen#Request]]), which carry EVERY input including the subject/target resource as a named value. `id` is a caller label echoed on the matching result.

```lumen!
---: One invocation inside a `batch` — the op to run and its `arguments`.
type BatchItem = {
  ---: A caller label, echoed on the matching result.
  id:        string,

  ---: |
    The op to run: a primitive name like `create`, `patch` or `delete`, or an operation path like
    `issue/claim`.
  op:        PathString,

  ---: Its inputs, in the same name/value shape as [[core.lumen#Request]].
  arguments: [ { name: string, value: any } ]
}
```

- `arguments` — Its inputs, in the same name/value shape as [[core.lumen#Request]]. They carry every input, including the subject or target resource as a named value.

```yaml
id: req.batchitem-no-target-field
type: requirement
applies-to: ["#BatchItem"]
```

#### The target is an ordinary argument

There is NO separate `target` field. A resource-targeted op names its subject as an ordinary argument (`{"name":"issue","value":{"id":"a"}}`), exactly as `call`'s `Request.arguments` does, so the generic router needs no per-op knowledge of which argument is the target. The CLI MAY map a positional target onto the right named argument using the op's `cli` hints.

#### `BatchResult`

The fate of one `BatchItem`, matched by `id`: the item's own `Outcome` (success, failure, fault or canceled).

```lumen!
---: |
  The fate of one `BatchItem`, correlated by `id` — the item's own `Outcome` (success / failure /
  fault / canceled).
type BatchResult = {
  ---: The item's caller label.
  id: string,

  ---: How the item settled.
  outcome: Outcome<any, any>
}
```

#### `batch`

Runs many invocations in one request, applying the items in array order. `bd batch`.

Run many invocations in one request. `atomic: false` (default) runs the items independently and best-effort — each result stands alone and partial success is normal. `atomic: true` runs them in one transaction — all commit or none. Items apply in array order. (`stdlib/batch`; `cli.name: "batch"` → `bd batch`.)

```lumen!
---: Run many invocations in one request.
---bdp.path: stdlib/batch
command batch(
    ---: The invocations.
    items: [ BatchItem ],

    ---: |
      `false` (the default) runs the items independently and best-effort.
    atomic?: bool = false
  )
  ---: One `BatchResult` per item, in item order, each carrying that item's own `Outcome`.
  -> [ BatchResult ]
```

- `atomic` — `false` (the default) runs the items independently and best-effort: each result stands alone, and partial success is normal. `true` runs them in one transaction: all commit or none.

```yaml
id: req.batch-transport-status
type: requirement
applies-to: ["#batch", "#BatchResult"]
```

#### The HTTP status describes the transport

The call returns `200` with one `BatchResult` per item, keyed by `id`. The HTTP status reports the batch transport, never an item's fate; read each item's `outcome`.

```yaml
id: req.batch-atomic-rollback
type: requirement
applies-to: ["#batch"]
```

#### An atomic batch commits all or nothing

In an atomic batch, if any item settles as other than `success`, NOTHING commits. Every result reports either the triggering `failure` or `fault`, or, for the siblings rolled back, `canceled { reason: "rolled-back" }`. So "did the batch commit?" is exactly "is every outcome a success?".

```yaml
id: req.batch-whole-request-fault
type: requirement
applies-to: ["#batch"]
```

#### Whole-request faults are bare Problems

A whole-request fault (malformed, or past `maxBatch`) faults with a bare `Problem` and returns no results: past `maxBatch` is `limit-exceeded`, a nested `stdlib/batch` item is `nested-batch-unsupported`, and `atomic: true` before the atomic lowering lands is `atomic-unsupported`.

```yaml
id: req.batch-item-faults-wrapped
type: requirement
applies-to: ["#batch", "#BatchResult"]
```

#### Item faults are wrapped in an Outcome

A failing item's `outcome` is the `fault`, `failure` or `canceled` arm (`{"kind":"fault","problem":…}`), because `batch`, like `call`, reports each result as an `Outcome`. This differs from a direct `fn` or primitive call, which faults out-of-band as a bare `Problem` with no `Outcome` envelope.

```yaml
id: req.batch-single-scope
type: requirement
applies-to: ["#batch"]
```

#### One scope per batch

In v0.2, items target one scope; cross-scope batching is out of scope.

### §2.5 `count`

#### `count`

The number of current resources in `scope` that match `where`, computed by the service with no bodies returned.

The number of current resources in `scope` matching `where` — the aggregate reduction of `query`/`list`, computed service-side (no bodies returned). The op issue.lumen §2.A's `count` verb lowers to. (`stdlib/count`; `cli.name: "count"` → `bd count`.)

```lumen!
---: The number of current resources in `scope` matching `where`.
---cli.name: "count"
---bdp.path: stdlib/count
fn count(
    ---: Where to count.
    scope:  Scope,

    ---: The predicate (`--where`).
    ---cli.flag: --where
    where?: QueryExpr
  )
  ---: The count.
  -> integer
```

It is the aggregate reduction of `query` and `list`, and the op `issue` §2.A's `count` verb lowers to. `bd count`.

```yaml
id: req.count-predicate
type: requirement
applies-to: ["#count"]
```

#### What `count` accepts

`count` reads or faults, with no domain error. `where` is the full `QueryExpr`. A service offering only base `list` MAY accept a flat `Filter` (a degenerate `all` of `cond`s) and fault `query-capability-unsupported` on richer predicates.

### §2.6 `showResources`

The point-read of one resource or many that reports misses.

#### `showResources`

Resolves one or more refs within one scope against a single consistent snapshot, and returns them split into `found` and `missing`.

Miss-partitioned bulk point-read — resolve many refs within one scope against a single consistent snapshot, returned as `found` + `missing`. A plain batch of `show`s loses which ids were absent and the alias→target correlation; `showResources` returns the miss set explicitly and tags each hit with the ref the caller passed. Each ref resolves exactly as [[core.lumen#show]] (the alias overlay, a pinned `rev`), and `select` projects each hit. (`stdlib/showResources`; `cli.name: "show"` → `bd show <id>...`.)

```lumen!
---: |
  Miss-partitioned bulk point-read — resolve many refs within one scope against a single consistent
  snapshot.
---cli.name: "show"
---bdp.path: stdlib/showResources
fn showResources(
    ---: The resources to resolve, one or many.
    resources: [ ref<any> ],

    ---: Projects each hit.
    select?:   selector
  )
  ---: |
    A `ShowResourcesResult`: the hits, each tagged with the ref the caller passed, and the refs that did
    not resolve.
  -> ShowResourcesResult
```

A plain batch of `show`s loses which ids were absent, and loses which alias resolved to which target. `showResources` returns the misses explicitly and tags each hit with the ref the caller passed. Each ref resolves exactly as [[core.lumen#show]] does (the alias overlay, a pinned `rev`), and `select` projects each hit.

Its CLI name is `show`, so `bd show <id>...` with several ids lands here.

```yaml
id: req.showresources-partition
type: requirement
applies-to: ["#showResources", "#MissingRef"]
```

#### How a ref is partitioned

A ref is partitioned by how it resolves, as [[core.lumen#show]] resolves it:

- A ref that resolves is a `found` hit. That includes a pinned `rev` naming a tombstone revision, or a pinned earlier live revision.
- An unpinned ref whose target is retired is `missing` with `retired: true` (the 410 case).
- A ref that does not resolve (never existed, or a pinned `rev` that does not exist) is `missing` without `retired` (the 404 case).

On a `reusable` or `unversioned` scope, retired and never-existed collapse, so `retired` is unreachable there, exactly as core `show`'s 410 is.

```yaml
id: req.showresources-whole-request-fault
type: requirement
applies-to: ["#showResources"]
```

#### Only whole-request errors fault

`showResources` raises a `Problem` only for a whole-request error: malformed input, past `maxBatch` (`limit-exceeded`), or a ref naming a scope other than the call's (`showResources` is single-scope). An absent or retired ref is NEVER a whole-request fault.

```yaml
id: req.showresources-order-and-snapshot
type: requirement
applies-to: ["#showResources", "#ShowResourcesResult"]
```

#### Order, duplicates and one snapshot

`found` and `missing` preserve request order, and a duplicate ref resolves once and appears once. Every hit is read against one consistent snapshot. The read is not resumable, and it is bounded by `maxBatch`.

#### `ShowResourcesResult`

The result of [[#showResources]]: the hits, each tagged with the ref the caller passed, and the refs that did not resolve.

The result of [[stdlib.lumen#showResources]] — the hits (each tagged with the ref the caller passed) and the refs that did not resolve.

```lumen!
---: |
  The result of `showResources` — the hits, each tagged with the ref passed, and the refs that did not
  resolve.
type ShowResourcesResult = {
  ---: The resolved hits, in request order.
  found:   [ ShowResourcesHit ],

  ---: The refs that did not resolve — absent, or retired (unpinned).
  missing: [ MissingRef ]
}
```

#### `ShowResourcesHit`

One resolved hit in [[#showResources]]: the input ref (so an alias resolves back to its name) and the resolved representation.

One resolved hit in [[stdlib.lumen#showResources]] — the input ref (so an alias resolves back to its name) and the resolved representation.

```lumen!
---: One resolved hit in [[stdlib.lumen#showResources]].
type ShowResourcesHit = {
  ---: |
    The ref the caller passed (an alias name is preserved here, though `resource.id` is the
    canonical target).
  ref:      ref<any>,

  ---: The resolved representation, projected by `select`.
  resource: Resource
}
```

#### `MissingRef`

One ref that did not resolve in [[#showResources]].

```lumen!
---: One ref that did not resolve in [[stdlib.lumen#showResources]].
type MissingRef = {
  ---: The ref that did not resolve.
  ref:      ref<any>,

  ---: True when the target is retired (a tombstone, unpinned 410).
  retired?: bool
}
```

- `retired` — True when the target is retired (a tombstone, unpinned 410); absent when the target or pinned revision does not exist (404).

## §3. Surface-coverage operations

Named entry points for the generic, portable data and analysis commands that the native `bd serve` surface offers beyond core and `issue`. They were drafted from a handler-by-handler read.

Admin commands (`compact`, `gc`, `purge`, `config` and the rest) go to the `ops` package instead. Two native commands are deliberately left out:

- **`orphans`** cross-references open issues against git commit messages. That is a product VCS-integration feature, tied to the backend and git, and not portable.
- **`prime`** is an agent-memory feature.

Several of these ops **generalise** an issue-flavoured native command: the generic form is parameterised, and the type or package supplies the specifics. Each is flagged for the review's placement call.

>Review: `Duration` is used here and in the `ops` package but currently lives in `issue`. It should move to core, so the lower packages can use it without depending upward.

### `KvEntry`

A general-purpose, scoped key-value entry: arbitrary string data under a dotted key, outside the domain model (native `bd kv`).

A general-purpose scoped key-value entry — arbitrary string data under a dotted key, outside the domain model (native `bd kv`). Modelled as a RESOURCE: `show`/`put`/`list`/`delete` are the generic primitives, and the CLI sugars `kv get/set/list/clear` (cli.name-mounted) onto them — so no new ops are needed. Distinct from ops `config` (operational settings): kv is user DATA, and the two MUST NOT share keys.

```lumen!
---: A general-purpose scoped key-value entry.
type KvEntry is Bead {
  ---: The entry's value, opaque text. The key is the resource `id`.
  value: string,
}
```

It is modelled as a **resource**, so it needs no new ops. `show`, `put`, `list` and `delete` are the generic primitives, and the CLI maps `kv get`, `kv set`, `kv list` and `kv clear` onto them. It is distinct from the `ops` package's `config`, which holds operational settings: `kv` is user data.

```yaml
id: req.kv-config-disjoint
type: requirement
applies-to: ["#KvEntry"]
```

### `kv` and configuration never share keys

`kv` and `ops` configuration MUST NOT share keys.

```yaml
id: req.kv-reserved-namespaces
type: requirement
applies-to: ["#KvEntry"]
```

### Reserved namespaces are refused

The `id` is the key, and `value` is opaque text. Reserved key namespaces (`memory.*`, `sync.*`, `config.*` and others) are refused.

```yaml
id: req.kv-ordinary-resource
type: requirement
applies-to: ["#KvEntry"]
```

### A kv entry is an ordinary resource

A `KvEntry` is an ordinary resource, with its own revision and provenance. It is not ephemeral unless stored that way.

### §3.2 `stale`

#### `stale`

Resources not updated within `olderThan`: the "possibly abandoned" view (native `bd stale`).

Resources not updated within `olderThan` — the "possibly abandoned" view (native `bd stale`). A NAMED entry point over `query`: it composes the `updatedAt`-age predicate so callers need not hand-roll it. Generic over any resource carrying an `updatedAt`. (`stdlib/stale`; `cli.name: "stale"`.)

```lumen!
---: Resources not updated within `olderThan` — the "possibly abandoned" view (native `bd stale`).
---bdp.path: stdlib/stale
fn stale(
    ---: How long since the last update.
    olderThan: Duration,

    ---: Pre-filters the set.
    where?: QueryExpr,

    ---: Caps the result.
    limit?: integer
  )
  ---: The stale resources, at most `limit` of them.
  -> [ Resource ]
```

It is a named entry point over `query` that builds the `updatedAt`-age predicate, so callers need not write it by hand. It works over any resource that carries an `updatedAt`.

```yaml
id: req.stale-generic-predicate
type: requirement
applies-to: ["#stale"]
```

#### Only the age predicate lives here

`stale` reads or faults. The generic predicate is `updatedAt` age only. A package MAY refine it in its own `stale`-flavoured op; `issue`, for example, also excludes actively leased or claimed work and filters by status. Those refinements do not live here.

### §3.3 Duplicate detection

These ops **detect** only, and never merge. The resolve or merge action (re-parenting edges, closing sources) is domain-specific and stays in the owning package, such as `issue`. `stdlib` finds; the package fixes.

#### `duplicates`

Groups of resources whose content is exactly identical (native `bd duplicates`, the detection half).

Exact-content duplicate GROUPS — resources whose content (a declared `fields` set) is identical, grouped (native `bd duplicates`, detection half). `fields` names the `FieldPath` set that defines "content"; a type MAY declare a default content-key as metadata. (`stdlib/duplicates`; `cli.name: "duplicates"`.)

```lumen!
---: |
  Exact-content duplicate GROUPS — resources whose content (a declared `fields` set) is identical.
---bdp.path: stdlib/duplicates
fn duplicates(
    ---: The type to check.
    type: PathString,

    ---: |
      The `FieldPath` set that defines "content". A type may declare a default content key as
      metadata.
    fields?: [ FieldPath ],

    ---: Pre-filters the set.
    where?: QueryExpr
  )
  ---: The duplicate groups, each with at least two members.
  -> [ DuplicateGroup ]
```

```yaml
id: req.duplicates-grouping
type: requirement
applies-to: ["#duplicates", "#DuplicateGroup"]
```

#### What makes a duplicate group

`duplicates` is read-only. It groups resources that share an identical tuple over `fields`, and a group has at least two members. `fields` is required unless the scoped type declares a content key.

```yaml
id: req.duplicates-never-merge
type: requirement
applies-to: ["#duplicates", "#similar"]
```

#### Detection never merges

`duplicates` does not merge; merging is a package op.

#### `DuplicateGroup`

A set of resources sharing identical content.

```lumen!
---: A set of resources sharing identical content.
type DuplicateGroup = {
  ---: The duplicates.
  members: [ ref<resource> ],

  ---: Optionally, the shared content key.
  contentKey?: string
}
```

#### `similar`

Pairs of similar (not identical) resources, ranked: the fuzzy counterpart to `duplicates` (native `bd find-duplicates`). Like `search`, it is capability-gated.

Similar (not identical) resource PAIRS, ranked — the fuzzy counterpart to `duplicates` (native `bd find-duplicates`). `mode` picks the scorer, `threshold` the floor. Capability-gated like `search`. (`stdlib/similar`; `cli.name: "similar"`.)

```lumen!
---: |
  Similar (not identical) resource PAIRS, ranked — the fuzzy counterpart to `duplicates` (native `bd
  find-duplicates`).
---bdp.path: stdlib/similar
fn similar(
    ---: The type to check.
    type: PathString,

    ---: The scorer. `lexical` is the default.
    mode?: string = "lexical",

    ---: The lowest score to report.
    threshold?: number,

    ---: The fields to compare.
    fields?: [ FieldPath ],

    ---: Pre-filters the set.
    where?: QueryExpr,

    ---: Caps the result.
    limit?: integer
  )
  ---: The similar pairs, best first.
  -> [ SimilarPair ]
```

```yaml
id: req.similar-modes
type: requirement
applies-to: ["#similar"]
```

#### Lexical is the floor; unoffered modes fault

`similar` is read-only. `mode` must be one of the service's advertised `similarityModes`: `lexical` is the floor, and `semantic` is available where offered. An unoffered mode faults `similarity-mode-unsupported`.

```yaml
id: req.similar-score-scope
type: requirement
applies-to: ["#similar", "#SimilarPair"]
```

#### Scores rank one response only

Scores order one response only.

```yaml
id: req.similar-external-model
type: requirement
applies-to: ["#similar"]
```

#### A semantic mode may call out

A `semantic` mode MAY call an external model. A service that will not do that simply omits the mode.

#### `SimilarPair`

One scored pair of similar resources.

```lumen!
---: One scored pair of similar resources.
type SimilarPair = {
  ---: One resource of the pair.
  a: ref<resource>,

  ---: The other.
  b: ref<resource>,

  ---: How similar they are.
  score: number,

  ---: Optionally, why they were judged similar.
  reason?: string
}
```

### §3.4 `lint`

Validates resources against their type's declared requirements.

#### `lint`

Checks resources against their **type's** declared requirements and reports what is missing or ill-formed (native `bd lint`, which only reports). The requirements are type-declared metadata, such as an issue subtype's required template sections, and `lint` is the generic checker that reads them.

Validate resources against their TYPE's declared requirements and report what is missing/ill-formed — never auto-fixing (native `bd lint`, which only reports). The requirements are TYPE-declared metadata (e.g. an issue subtype's required template sections); `lint` is the generic checker that reads them. (`stdlib/lint`; `cli.name: "lint"`.)

```lumen!
---: |
  Validate resources against their TYPE's declared requirements and report what is
  missing/ill-formed.
---bdp.path: stdlib/lint
fn lint(
    ---: Scopes the set to check.
    where?: QueryExpr,

    ---: Caps the result.
    limit?: integer
  )
  ---: One `LintResult` per resource with findings.
  -> [ LintResult ]
```

```yaml
id: req.lint-read-only
type: requirement
applies-to: ["#lint"]
```

#### Lint reports and never fixes

`lint` is read-only: it reports and never mutates. A clean resource yields no findings.

```yaml
id: req.lint-rules-from-types
type: requirement
applies-to: ["#lint"]
```

#### Rules come from the types

The rule source is type-declared metadata: a package ships its rules on its types. `stdlib` supplies the engine, not the rules.

#### `LintResult`

One resource's lint findings.

```lumen!
---: |
  One resource's lint findings — the resource and its list of issues (missing sections, warnings).
type LintResult = {
  ---: The resource checked.
  resource: ref<resource>,

  ---: What is wrong, such as missing sections or warnings.
  findings: [ string ]
}
```

### §3.5 `deleteResources`

The multi-id delete, with cascade and dry run.

#### `deleteResources`

Retires many resources: the `stdlib` facade over core's [[core.lumen#delete]] primitive, with a per-batch `cascade` and `dryRun`.

Multi-id retire — the stdlib facade over the core [[core.lumen#delete]] primitive (the generic form of native `bd delete <id>...`, and of v0's issue-flavoured bulk delete). `delete` retires ONE resource; `deleteResources` adds the array request shape and a per-batch `cascade` / `dryRun`, settling each target as its own outcome. The cascade disposition and the guards are exactly `delete`'s ([[core.lumen#delete]]) — the facade adds ARITY, not new delete semantics; it rides as call ARGUMENTS (it is a callable, not an HTTP method), not conditional headers. (`stdlib/deleteResources`; `cli.name: "delete"` → `bd delete`.)

```lumen!
---: Multi-id retire — the stdlib facade over the core `delete` primitive.
---cli.name: "delete"
---bdp.path: stdlib/deleteResources
command deleteResources(
    ---: The targets, one or many.
    resources:     [ unpinned<any> ],

    ---: |
      Cascade intention, per target: `false`/absent restricts; `true` reaps dependents transitively.
    cascade?:      bool = false,

    ---: Compute the full outcome — every tombstone and cascade — without committing.
    dryRun?:       bool = false,

    ---: Revision guard; one target only (faults `400` when `len(resources) ≠ 1`).
    ifRevision?:   Rev,

    ---: |
      State guard. Retire a target only if it satisfies this Filter; else that target is `blocked`.
    precondition?: Filter
  )
  ---: One `DeleteOutcome` per requested target, in request order.
  -> [ DeleteOutcome ]
```

- `cascade` — Cascade intention, applied per target — `false`/absent RESTRICTS (a target with a `cascade`-typed dependent settles `blocked`), `true` REAPS them transitively (listed per target in `DeleteOutcome.retired`). Exactly `delete`'s `cascade` ([[core.lumen#delete]]).
- `ifRevision` — Revision guard; one target only (faults `400` when `len(resources) ≠ 1`). Retire only if the one target still matches this revision; else that target is `blocked`.

It is the generic form of native `bd delete <id>...`, and of v0's issue-flavoured bulk delete. `delete` retires one resource; `deleteResources` adds the array request and settles each target as its own outcome. Its CLI name is `delete`, so `bd delete` with several ids lands here.

The cascade behaviour and the guards are exactly `delete`'s ([[core.lumen#delete]]). The facade adds arity, not new delete semantics, and its options are call arguments (it is a callable, not an HTTP method), not conditional headers.

`resources` names the targets; the other parameters are described in the declaration.

```yaml
id: req.deleteresources-per-target-delete
type: requirement
applies-to: ["#deleteResources"]
```

#### Each target is retired as by `delete`

Each target is retired as by [[core.lumen#delete]]: a tombstone revision (`retired: true`, `body: null`), idempotent, with the same `cascade` semantics applied per target ([[core.lumen#rel]], [[core.lumen#delete]]).

```yaml
id: req.deleteresources-cascade
type: requirement
applies-to: ["#deleteResources", "#DeleteOutcome"]
```

#### Restrict by default; cascade reaps

With `cascade` false or absent, each target is RESTRICTED: a target with a `cascade`-typed structural dependent settles `blocked` (reason `referential-integrity`), and does NOT abort its siblings. `cascade: true` reaps those dependents transitively, listed per target in `retired`. A `dangle`-typed reference is unaffected. There is NO soft-reference disposition: a `ref<T>` body property always dangles in 0.2.3 ([[core.lumen#rel]]).

```yaml
id: req.deleteresources-guards
type: requirement
applies-to: ["#deleteResources"]
```

#### Guards apply to the requested resources only

The guards match the `delete` primitive, and apply to the explicitly requested `resources`, not to cascaded dependents. `precondition` filters each target. `ifRevision` is for one target only: supplied with `len(resources) ≠ 1`, it faults `400` (malformed). A target failing `precondition` or `ifRevision` settles `blocked`; that is not a whole-request fault.

```yaml
id: req.deleteresources-best-effort
type: requirement
applies-to: ["#deleteResources", "#DeleteOutcome"]
```

#### One outcome per target, best-effort

The call settles each ref as a `DeleteOutcome` (`200`, one per requested target, in request order). It is best-effort: a `blocked` or `not-found` target does not abort its siblings, so partial commit is normal; read each outcome's `status`. That is unlike its sibling [[#batch]], whose `atomic` form is all-or-nothing. `DeleteOutcome` is a deliberate per-ref lifecycle shape, not an `Outcome`.

```yaml
id: req.deleteresources-dry-run
type: requirement
applies-to: ["#deleteResources", "#DeleteOutcome"]
```

#### A dry run computes everything and commits nothing

`dryRun: true` computes the full outcome WITHOUT committing. A target that would be retired reports `would-delete`, with the set it would reap in `retired`. Others report `blocked`, `skipped` or `not-found`.

```yaml
id: req.deleteresources-not-found
type: requirement
applies-to: ["#deleteResources", "#DeleteOutcome"]
```

#### A never-existed target is `not-found`

A target that never existed settles `not-found`. On a `reusable` or `unversioned` scope it is indistinguishable from `skipped`, just as core `delete`'s 404 is unreachable there.

#### `DeleteOutcome`

The fate of one requested target in [[#deleteResources]].

```lumen!
---: The fate of one requested target in [[stdlib.lumen#deleteResources]].
type DeleteOutcome = {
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

- `status` — `deleted` (tombstone minted), `would-delete` (a `dryRun` projection of a real retirement), `skipped` (idempotent — already retired), `not-found` (never existed), or `blocked` (a guard refused it, or — under restrict — a `cascade`-typed dependent stands, reason `referential-integrity`).
- `rev` — The tombstone revision — minted now on `deleted`, or the existing one on `skipped` (matching `delete`'s idempotent return).
- `retired` — Every id retired for this target — the target itself plus, under `cascade`, its transitive `cascade`-typed structural dependents; in a `dryRun`, what WOULD be retired (unpinned refs, since no rev is minted).

#### One operation per command, for one resource or many

Every CLI command has exactly one BDP operation, and the command sends it. Where a core
primitive does the same work, the client uses the primitive ONLY when the scope does not offer
the operation; otherwise it refuses. Two things follow. A service applies its own policy by how
it implements the operation. And the CLI does not move when a primitive does.

`bd show` and `bd delete` send one operation whether they name one id or many: `showResources`
and `deleteResources` take a list, and the answer has one shape however many ids were named.
Without the operation, a client falls back to the core primitive for a single id
([[core.lumen#show]], [[core.lumen#delete]]) and refuses several ids; it does not fan out one
request per id. §3.7 to §3.9 add the operations for `bd update`, `bd list` and `bd history`.

### §3.6 `reflect`

The member-introspection surface. It is the one new op in this increment. Everything it reads (the `PackageMember` base, its three refinements, and `isType` as membership) landed in core. The Package **bead** (install, `dependsOn`, `lock`) stays deferred to 0.2.4 (`experimental/package.lumen`).

#### `reflect`

Enumerates the `PackageMember`s a scope hosts: its reflected type, operation and channel declarations (native `bd reflect`).

Enumerate the PackageMembers a scope hosts — its reflected type / operation / channel DECLARATIONS (native `bd reflect`). A NAMED entry point over `list` of [[core.lumen#PackageMember]]: `memberType` is an `isType` filter over the three refinements (absent ⇒ all three), and `authority` filters on each member's own `packageAuthority` ([[core.lumen#PackageMember]]) so it is BINDING-INDEPENDENT — it catches every binding of one authoritative body. Pure/safe, rides [[core.lumen#call]] — NO new wire. (`stdlib/reflect`; `cli.name: "reflect"`.)

```lumen!
---: Enumerate the PackageMembers a scope hosts.
---bdp.path: stdlib/reflect
fn reflect(
    ---: Filter to one authoritative body — a member's own `packageAuthority` (an Authority URL).
    authority?:  Authority,

    ---: Filter to one refinement — BeadType (`"type"`) / Operation / Channel. Absent ⇒ all three.
    memberType?: "type" | "operation" | "channel"
  )
  ---: Whole [[core.lumen#PackageMember]] beads.
  -> [ PackageMember ]
```

- `authority` — Filter to one authoritative body — a member's own `packageAuthority` (an Authority URL). Absent ⇒ every authority in scope. Binding-independent.

It is a named entry point over `list` of [[core.lumen#PackageMember]]. `memberType` is an `isType` filter over the three refinements, with absent meaning all three. `authority` filters on each member's own `packageAuthority` ([[core.lumen#PackageMember]]), so it does not depend on bindings: it catches every binding of one authoritative body. It is pure and safe, and rides [[core.lumen#call]] with no new wire. `bd reflect`.

```yaml
id: req.reflect-pure
type: requirement
applies-to: ["#reflect"]
```

#### Reflect only reads

`reflect` reads or faults, and is PURE: it reads member beads only, and writes nothing.

```yaml
id: req.reflect-filters
type: requirement
applies-to: ["#reflect"]
```

#### How the filters lower

`memberType` selects the refinement: `"type"` is BeadType, `"operation"` is Operation, and `"channel"` is Channel. It lowers to a core `isType { type: <that refinement>, match: "is-a" }` condition ([[core.lumen#listCondition]]); absent returns all PackageMembers. `authority`, when given, is matched against each member's `packageAuthority` (an [[core.lumen#Authority]] URL); absent returns every authority in scope.

```yaml
id: req.reflect-result
type: requirement
applies-to: ["#reflect"]
```

#### Results are whole member beads

The result carries whole [[core.lumen#PackageMember]] beads. The caller reads `memberName` and, depending on the refinement, `bodySchema`, `signature` or the channel schemas. A `select?` projection rides the generic `list` path and is not re-declared here.

```yaml
id: req.reflect-addressing
type: requirement
applies-to: ["#reflect"]
```

#### Where a member is addressed

A reflected member is addressed at `/sys/packages/<binding>/<name…>`. `<binding>` is a local, rebindable alias for an authoritative body; it is NOT identity, since a member's identity is its `memberName`. `<name…>` is the hierarchical `memberName`. Two bindings are RESERVED: `-` (the local, ad-hoc authority, for unbound in-scope declarations) and `content` (IANA media types, exact match).

**Deferred to 0.2.4** (`experimental/package.lumen`): the binding node carrying `{ authority, version }`, resolution from binding to authority, and the full Package bead (install, `dependsOn`, `lock`). Until then, `<binding>` resolves on the client, and this op's `authority` filter takes the authority URL directly. The `typeof` and `istype` reflect verbs are likewise parked for 0.2.4.

### §3.7 `updateResources`

`bd update` in one request, for one resource or many.

#### `updateResources`

Applies one JSON Patch to one or more resources, settling each target as its own outcome. `bd update`.

The `bd update` operation: one change applied to one or more resources, each settled as its own outcome. The change itself is exactly core [[core.lumen#patch]]'s, and the guards are `deleteResources`' ([[#deleteResources]]); the operation adds arity, not new update semantics. It is not atomic: native `bd update A B` updates each and reports each, and a caller that needs all or nothing uses [[#batch]] with `atomic: true`. (`stdlib/updateResources`; `cli.name: "update"` → `bd update`.)

```lumen!
---: Applies one JSON Patch to one or more resources, settling each target as its own outcome.
---cli.name: "update"
---bdp.path: stdlib/updateResources
command updateResources(
    ---: The targets, one or many.
    resources:     [ unpinned<any> ],

    ---: The change, as core `patch` takes it; the command's field flags lower to it.
    patch:         JsonPatch,

    ---: Compute every outcome without committing.
    dryRun?:       bool = false,

    ---: Revision guard; one target only (faults `400` when `len(resources) ≠ 1`).
    ifRevision?:   Rev,

    ---: State guard. Update a target only if it satisfies this Filter; else that target is `blocked`.
    precondition?: Filter
  )
  ---: One `UpdateOutcome` per requested target, in request order.
  -> [ UpdateOutcome ]
```

```yaml
id: req.updateresources-per-target-patch
type: requirement
applies-to: ["#updateResources", "#UpdateOutcome"]
```

#### Each target is patched as by `patch`

Each target is changed as by [[core.lumen#patch]]: the same JSON Patch, the same validation, and the same rule that a change leaving the state unchanged mints no new revision. A fault core `patch` would raise for one target (for example `validation-failed`) settles that target `failed`, carrying the `Problem`; it does not abort its siblings.

```yaml
id: req.updateresources-guards
type: requirement
applies-to: ["#updateResources"]
```

#### Guards apply to each requested target

`precondition` filters each target, and a target that fails it settles `blocked`. `ifRevision` is for one target only: supplied with `len(resources) ≠ 1`, it faults `400` (malformed). A target whose revision no longer matches settles `blocked`. Neither is a whole-request fault.

```yaml
id: req.updateresources-best-effort
type: requirement
applies-to: ["#updateResources", "#UpdateOutcome"]
```

#### One outcome per target, best-effort

The call settles each target as an `UpdateOutcome`, one per requested target, in request order. It is best-effort: partial commit is normal, so read each outcome's `status`. The call itself faults only for a whole-request error: malformed input, past `maxBatch` (`limit-exceeded`), or a target in a scope other than the call's.

```yaml
id: req.updateresources-dry-run
type: requirement
applies-to: ["#updateResources", "#UpdateOutcome"]
```

#### A dry run computes everything and commits nothing

`dryRun: true` computes every outcome WITHOUT committing. A target that would change reports `would-update`; the others report what they would settle as.

#### `UpdateOutcome`

The fate of one requested target in [[#updateResources]].

```lumen!
---: The fate of one requested target in [[stdlib.lumen#updateResources]].
type UpdateOutcome = {
  ---: The target this outcome is for.
  ref:      ref<any>,

  ---: What happened to the target.
  status:   "updated" | "would-update" | "not-found" | "blocked" | "failed",

  ---: The revision the target is at after the change, on `updated`.
  rev?:     Rev,

  ---: Why, when `blocked` (for example `precondition-failed`) or `not-found` (`retired` for a tombstone).
  reason?:  string,

  ---: The fault core `patch` raised for this target, when `failed`.
  problem?: Problem
}
```

- `status` — `updated` (the change is applied, or it left the state unchanged and minted no revision), `would-update` (a `dryRun` projection), `not-found` (the target never existed, or is retired, with `reason: "retired"`; the same spelling as [[#DeleteOutcome]]), `blocked` (a guard refused it), or `failed` (core `patch` would fault for this target).
- `rev` — On `updated`, the target's revision after the change: a new one, or the current one when the change left the state unchanged.

### §3.8 `listResources`

`bd list` in one request, answered with what it prints.

#### `listResources`

The current resources in `scope` that match `where`, up to `limit`, in one answer. `bd list`.

The `bd list` operation: one answer, with a flag saying whether `limit` cut it short. Native `bd list` prints one set and, when `--limit` cut it, a note; with no resume across commands, that is all the command needs. A caller that wants to read on uses [[#query]], which answers with a channel for the rest. (`stdlib/listResources`; `cli.name: "list"` → `bd list`.)

```lumen!
---: The current resources in `scope` that match `where`, up to `limit`, in one answer.
---cli.name: "list"
---bdp.path: stdlib/listResources
fn listResources(
    ---: Where to look.
    scope:   Scope,

    ---: The predicate; the command's filter flags lower to it as `bd query`'s do.
    where?:  QueryExpr,

    ---: The sort keys, primary first.
    sort?:   [ Sort ],

    ---: The most to return, at least `1`; above the scope's `maxLimit`, clamped to it.
    limit?:  integer = 50,

    ---: Projects each resource.
    select?: selector
  )
  ---: The resources, and whether `limit` cut the answer short.
  -> ListResourcesResult
```

```yaml
id: req.listresources-bounded
type: requirement
applies-to: ["#listResources", "#ListResourcesResult"]
```

#### One bounded answer

`items` holds the matching resources, in order, at most `limit` of them. `limit` is at least `1`; a `limit` below `1` faults `invalid-parameter` (`400`). A `limit` above the scope's `ListCaps.maxLimit` ([[core.lumen#ListCaps]]) is clamped to it, as every core read is; a scope that advertises no `maxLimit` has no ceiling. So a caller that wants as many as the scope allows sends its `maxLimit` when advertised, and otherwise any `limit` at least the number it is prepared to take. `truncated` is `true` exactly when more resources matched than `items` holds. The answer is not resumable and makes no channel.

```yaml
id: req.listresources-predicate
type: requirement
applies-to: ["#listResources"]
```

#### The predicate and order are `query`'s

`where` and `sort` mean what they mean on [[#query]]: a malformed predicate faults `malformed-query`, `via` traversal may fault `query-capability-unsupported`, and a `cond` the scope does not advertise faults as it does on `query`. With `where` absent, every current resource matches. A `scope` left out is the store being addressed.

#### `ListResourcesResult`

The answer of [[#listResources]].

```lumen!
---: The answer of [[stdlib.lumen#listResources]] — the resources, and whether `limit` cut them short.
type ListResourcesResult = {
  ---: The matching resources, in order; each a representation projected under `select`.
  items:     [ Resource ],

  ---: True when more resources matched than `items` holds.
  truncated: bool
}
```

### §3.9 `showHistory`

`bd history` and `bd versions` in one request.

#### `showHistory`

The kept revisions of one resource, newest first, in one answer. `bd history`.

The `bd history` operation, also used by `bd versions`: one resource's revisions, newest first, as native bd prints both commands. It answers on a scope that keeps no revisions too, saying so instead of faulting. A caller that wants to page through a long history uses core [[core.lumen#revisions]]. (`stdlib/showHistory`; `cli.name: "history"` → `bd history`.)

```lumen!
---: The kept revisions of one resource, newest first, in one answer.
---cli.name: "history"
---bdp.path: stdlib/showHistory
fn showHistory(
    ---: The resource.
    resource: ref<any>,

    ---: The most to return, newest kept, at least `1`; absent, as many as the scope allows.
    limit?:   integer,

    ---: Projects each revision.
    select?:  selector
  )
  ---: The revisions, whether the scope keeps them, and whether `limit` cut them short.
  -> ShowHistoryResult
```

```yaml
id: req.showhistory-newest-first
type: requirement
applies-to: ["#showHistory", "#ShowHistoryResult"]
```

#### Newest first, bounded

`revisions` holds the resource's kept revisions, newest first, at most `limit` of them; when `limit` cuts the list, the newest are kept. With `limit` absent, the answer holds as many as the scope's `ListCaps.maxLimit` ([[core.lumen#ListCaps]]) allows, or every kept revision when no `maxLimit` is advertised; a larger `limit` is clamped to `maxLimit`, and a `limit` below `1` faults `invalid-parameter` (`400`). `truncated` is `true` exactly when older kept revisions were left out. A retired resource's history includes its tombstone, newest.

```yaml
id: req.showhistory-recording
type: requirement
applies-to: ["#showHistory", "#ShowHistoryResult"]
```

#### A scope that keeps no revisions says so

On a scope whose `revisionModel` is `unversioned` ([[core.lumen#RevisionModel]]), `recording` is `false` and `revisions` is empty; it is not a fault. On a `versioned` scope `recording` is `true`. A resource that never existed faults `404` (`resource-not-found`), as core `revisions` does.

#### `ShowHistoryResult`

The answer of [[#showHistory]].

```lumen!
---: The answer of [[stdlib.lumen#showHistory]] — the revisions, newest first.
type ShowHistoryResult = {
  ---: The kept revisions, newest first; each a representation projected under `select`.
  revisions: [ Resource ],

  ---: False when the scope keeps no revisions (`revisionModel: unversioned`).
  recording: bool,

  ---: True when older kept revisions were left out.
  truncated: bool
}
```
