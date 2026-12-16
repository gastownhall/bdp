---
package: core
version: 0.2.3
imports:
  package: "^0.2"
files:
  - wire.lumen.md
---

# Core

**Working draft** · [Protocol](../../protocol.lumen.md) · [Wire formats](wire.lumen.md) · [Five verbs](#the-five-verbs)

Core defines application data behavior. It imports the
[type vocabulary](../package/package.lumen.md) and supplies the exact
[wire formats](wire.lumen.md) for [Protocol](../../protocol.lumen.md).

```lumen!
using package
```

## Graph and names

Relationships constrain endpoints. Aliases and alias support are features of the data model.

```lumen!
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

```lumen!
type Alias is Bead {
  target: ref<any>
}
```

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

```lumen!
type AliasCaps {}
```

### Requirements

#### [relationship-identity] Use structural endpoints

The service MUST enforce endpoint types and relationship constraints on every write path. A unique edge is keyed by the declaring type, source and target. A subtype inheriting that declaration shares its key. Without uniqueness, distinct edges can have the same endpoints.

#### [relationship-lifetime] Apply deletion policy to edges

Deleting an endpoint MUST apply the relationship type’s cascade or dangle policy to incident edges. Neither arbitrary references nor the spelling of an ID create a cascade.

#### [relationship-constraints] Enforce graph constraints

An acyclic type MUST reject cycles, including self-edges. A symmetric type relates both directions. Enforce uniqueness at the declaring type as specified in [structural endpoints](#graph-and-names). Graph validation and the mutation must agree at commit.

#### [alias-single-hop] Resolve an alias once

An alias MUST identify a non-alias target in the same scope. Read the stored alias at its own ID. An overlay lookup returns the target’s identity and respects any pin. A dangling alias does not create its target.

## Computed properties

A read-only property can be stored. A computed property derives its value at
read time. Both appear in representations. Exclude computed values from
stored revision identity. A change in a computed value alone creates no
history entry or resource change event. The response validator accounts
for the value returned.

## Selection

Use flat predicates for guards and simple lists. Recursive expressions stay in the optional library.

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

```lumen!
type JsonPointer is string
```

```lumen!
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

```lumen!
type FieldPath is [ string ]
```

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

```lumen!
type Filter is [ listCondition ]
```

```lumen!
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

## Write inputs

An update accepts field edits, full replacement or JSON Patch. An upsert requires complete state.

```lumen!
type EditableState {
  type: PathString,
  authority?: Authority,
  body: any,
  metadata?: Metadata
}

type RequestedId {
  kind: "exact" | "prefix",
  value: string
}

type Edit is union {
  replace { state: EditableState }
  patch { operations: JsonPatch }
}

```

## Results

Plural writes return one outcome per input in request order. Preserve successful siblings on a per-target fault.

```lumen!
type ShowHit {
  ref: ref<any>
  resource: ProjectedResource
}

type MissingRef {
  ref: ref<any>
  retired?: bool
}

type ShowResult {
  found: [ ShowHit ],

  missing: [ MissingRef ]
}
```

```lumen!
type UpdateOutcome {
  ref: ref<any>,

  status: "updated" | "not-found" | "blocked" | "failed",

  rev?: Rev,

  resource?: rep<any>,

  reason?: string,

  problem?: Problem
}
```

```lumen!
type DeleteOutcome {
  ref:      ref<any>,

  status:   "deleted" | "would-delete" | "skipped" | "not-found" | "blocked" | "failed",

  rev?:     Rev,

  retired?: [ ref<any> ],

  reason?:  string,
  problem?: Problem
}
```

## The five verbs

Call the installed operation once. Resolve effective owners inside the service. The proposed list accepts a flat Filter. Recursive query remains a library operation.

```lumen!
operation show(scope: Scope, refs?: [ref<any>], current?: bool,
                      asOf?: Rev, select?: selector) -> ShowResult

operation list(scope: Scope, where?: Filter, sort?: [SortKey],
                      limit?: integer, select?: selector) -> [ProjectedResource]
```

```lumen!
operation create(scope: Scope, type: PathString, authority?: Authority,
                      body?: any, requestedId?: RequestedId, metadata?: Metadata)
  -> rep<any>

operation update(refs: [unpinned<any>], set?: any, unset?: [FieldPath],
                      edit?: Edit, ifRevision?: Rev, precondition?: Filter,
                      upsert?: bool) -> [UpdateOutcome]

operation delete(refs: [unpinned<any>], ifRevision?: Rev,
                      precondition?: Filter, cascade?: bool, dryRun?: bool)
  -> [DeleteOutcome]
```

## Dispatch and guards

- Resolve create by explicit type or the scope default. Refuse an omitted
  type without a default. For update and delete the current target type
  selects the owner. Use the nearest inherited registration unless
  overridden. The generic operation handles unregistered types. Typed
  options may select a registered operation directly. Changing type also
  requires admission by the destination owner.
- One ref and many use the same operation and result shape. Group by
  effective owner inside the service. Preserve one outcome per input in
  input order. Commit atomically per target, including side effects.
  Validate ownership and guards in that transaction. A per-target refusal
  lets other targets proceed.
- `ifRevision` is single-target only. Reject a stale guard as `blocked`.
  Never silently discard a pin. The proposed update narrows staged `ref`
  inputs to `unpinned`. A client translating a single pin must preserve
  it as the guard and reject conflicts.
- `edit` is the proposed alternative to field edits. Choose either a
  complete replacement or JSON Patch, exclusive of set/unset and typed
  edits. Default `upsert` to false. Permit creation only with an explicit
  complete replacement at one missing ID without a guard. No revival.
- CLI delete sends `dryRun: true` unless forced. A negated flag hint maps
  `--force` to `dryRun: false` only. Reject contradictory flags. Keep
  guards and cascade consent independent. Preview under restrict
  returns the authorized graph closure including the target, with no new
  revision. Execution rechecks the plan and requires cascade consent for
  dependent deletion. Do not infer dependencies from ID prefixes.

## Overlapping deletions

Process roots as if in input order, even across owners. A successful
deletion claims its target and each newly retired dependent once. A
blocked or failed target claims nothing. For a per-target fault return
`failed` with `problem`, as proposed in the staged package.

Suppose A and B both cascade to C. For input [A, C, B] with cascade
enabled and no other dependencies, use these outcomes.

| Input | Status | Reason | Newly retired |
|---|---|---|---|
| A | deleted | | A, C |
| C | skipped | earlier-cascade | |
| B | deleted | | B |

The service knows C existed. Reserve `not-found` for a missing target.
A repeated explicit root already deleted directly gets `skipped` with
`earlier-target`. Neither skip creates a second effect or repeats the
retired list. Never retarget a replacement at a reused ID within the call.

With cascade enabled, preview simulates that ordering and substitutes
`would-delete` for `deleted` without minting revisions. Under restrict,
report each blocked root's would-be closure independently. A blocked
root cannot cause a later input to be skipped.

## Decisions before publication

1. Can a read-only implementation omit the Core writers? Decide which
   reflected operation registrations and defaults clients can rely on.
2. Confirm the public plural contract and whether to expose `edit` on
   it. Reconcile the draft's typed create failures with the staged bare
   success signature.
3. Confirm the overlap rules, multi-target pin handling and retry retention.
   A content guard cannot detect identical reincarnation.

## Acceptance witnesses

Lose a create reply, edit the new resource, then retry unchanged at the
same address. Reauthorize and recover the original pinned result on a
versioned store. Race two edits from one revision and require one winner
and one blocked outcome. Exercise mixed owners, inherited overrides,
preview with dependents, and a changed guard between preview and force.
