---
distribution: Beads
status: draft
implementation: none
---

# Beads analysis

## Read operations

These four operations only report findings. Use `duplicates` for groups
with exactly matching field values and `similar` for ranked pairs.

### Staleness

#### `stale`

Resources not updated within `days`: the "possibly abandoned" view (native `bd stale`).

```lumen!
---: Resources not updated within `days` — the "possibly abandoned" view (native `bd stale`).
---extern.cli.name: "stale"
fn stale(
    ---: How many whole days since the last write; at least 1.
    days: model.integer,

    ---: Pre-filters the set.
    where?: stdlib.QueryExpr,

    ---: Caps the result.
    limit?: model.integer
  )
  ---: The stale resources, at most `limit` of them.
  -> [ core.Resource ]
```

It is a named entry point over `query` that builds the staleness predicate, so callers need not write it by hand. Staleness is measured from the current revision's `provenance.committedAt` ([[core.lumen#Provenance]]): the last-write time, which the server sets on every resource. So `stale` works over any resource, not only those that carry a body timestamp. `days` is a plain integer because the native flag is `--days`, a plain integer; no duration string is parsed.

##### Requirements

###### [stale-generic-predicate] Only the age predicate lives here

`stale` reads or faults. The generic predicate is the age of `["provenance","committedAt"]` (the current revision's commit time) only, in whole `days`; `days` is at least 1. A package MAY refine it in its own `stale`-flavoured op; `issue`, for example, also excludes actively leased or claimed work and filters by status. Those refinements do not live here.

### Duplicate detection

These ops **detect** only, and never merge. The resolve or merge action (re-parenting edges, closing sources) is domain-specific and stays in the owning package, such as `issue`. Beads Common reports matches. The owning package handles resolution.

#### `duplicates`

Groups of resources whose content is exactly identical (native `bd duplicates`, the detection half).

```lumen!
---: |
  Exact-content duplicate GROUPS — resources whose content (a declared `fields` set) is identical.
---extern.cli.name: "duplicates"
fn duplicates(
    ---: The type to check.
    type: model.PathString,

    ---: |
      The `FieldPath` set that defines "content". A type may declare a default content key as
      metadata.
    fields?: [ core.FieldPath ],

    ---: Pre-filters the set.
    where?: stdlib.QueryExpr
  )
  ---: The duplicate groups, each with at least two members.
  -> [ DuplicateGroup ]
```

#### `DuplicateGroup`

A set of resources sharing identical content.

```lumen!
---: A set of resources sharing identical content.
type DuplicateGroup {
  ---: The duplicates.
  members: [ core.ref<core.Resource> ],

  ---: Optionally, the shared content key.
  contentKey?: string
}
```

#### `similar`

Pairs of similar (not identical) resources, ranked: the fuzzy counterpart to `duplicates` (native `bd find-duplicates`). Like `search`, it is capability-gated.

```lumen!
---: |
  Similar (not identical) resource PAIRS, ranked — the fuzzy counterpart to `duplicates` (native `bd
  find-duplicates`).
---extern.cli.name: "similar"
fn similar(
    ---: The type to check.
    type: model.PathString,

    ---: The scorer. `lexical` is the default.
    mode: string = "lexical",

    ---: The lowest score to report.
    threshold?: number,

    ---: The fields to compare.
    fields?: [ core.FieldPath ],

    ---: Pre-filters the set.
    where?: stdlib.QueryExpr,

    ---: Caps the result.
    limit?: model.integer
  )
  ---: The similar pairs, best first.
  -> [ SimilarPair ]
```

##### Requirements

###### [similar-modes] Lexical is the floor; unoffered modes fault

`similar` is read-only. `mode` must be one of the service's advertised `similarityModes`: `lexical` is the floor, and `semantic` is available where offered. An unoffered mode faults `similarity-mode-unsupported`.

###### [similar-external-model] A semantic mode may call out

A `semantic` mode MAY call an external model. A service that will not do that simply omits the mode.

#### `SimilarPair`

One scored pair of similar resources.

```lumen!
---: One scored pair of similar resources.
type SimilarPair {
  ---: One resource of the pair.
  a: core.ref<core.Resource>,

  ---: The other.
  b: core.ref<core.Resource>,

  ---: How similar they are.
  score: number,

  ---: Optionally, why they were judged similar.
  reason?: string
}
```

#### Requirements

##### [duplicates-grouping] What makes a duplicate group

`duplicates` is read-only. It groups resources that share an identical tuple over `fields`, and a group has at least two members. `fields` is required unless the scoped type declares a content key.

##### [duplicates-never-merge] Detection never merges

Only the owning package may merge resources.

##### [similar-score-scope] Scores rank one response only

Scores order one response only.

### Validation

Validates resources against their type's declared requirements.

#### `lint`

Checks resources against their **type's** declared requirements and reports what is missing or ill-formed (native `bd lint`, which only reports). The requirements are type-declared metadata, such as an issue subtype's required template sections, and `lint` is the generic checker that reads them.

```lumen!
---: |
  Validate resources against their TYPE's declared requirements and report what is
  missing/ill-formed.
---extern.cli.name: "lint"
fn lint(
    ---: Scopes the set to check.
    where?: stdlib.QueryExpr,

    ---: Caps the result.
    limit?: model.integer
  )
  ---: One `LintResult` per resource with findings.
  -> [ LintResult ]
```

##### Requirements

###### [lint-read-only] Lint reports and never fixes

`lint` is read-only: it reports and never mutates. A clean resource yields no findings.

###### [lint-rules-from-types] Rules come from the types

The rule source is type-declared metadata: a package ships its rules on its types. Beads Common evaluates those rules.

#### `LintResult`

One resource's lint findings.

```lumen!
---: |
  One resource's lint findings — the resource and its list of issues (missing sections, warnings).
type LintResult {
  ---: The resource checked.
  resource: core.ref<core.Resource>,

  ---: What is wrong, such as missing sections or warnings.
  findings: [ string ]
}
```
