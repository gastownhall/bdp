---
distribution: BDP
status: draft
implementation: partial
---

# Shared values

These declarations enter the root namespace through the manifest.
Installed descriptions use authorities, identities and metadata. They
also name reply formats and versions. These values can be defined before
any operations for managing resources are available.

## Scopes and identifiers

### AbsoluteUri

A URI with a scheme.

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteUri is string
```

### BdpScope

An absolute URI identifying a BDP scope.

```lumen!
type BdpScope is AbsoluteUri
```

### Scope

The context that determines how to interpret an ID.

```lumen!
---
about: The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.
---
type Scope is
    null
  | BdpScope
  | "uri"
```

### ResourceId

A resource identifier with optional scope and revision.

```lumen!
type ResourceId {
  scope?: Scope
  id:     string
  rev?:   Rev
}
```

## References and representations

### ResourceRef

A reference expressed as a ResourceId.

```lumen!
type ResourceRef is ResourceId
```

## Value equality

### Requirements

#### [value-equality] Compare values in their declared context

Use these rules for [schema values](model.lumen.md#schema-values-check-the-declared-value),
including literals and defaults, stored state comparisons, guards and
predicates. Validate both inputs before comparing values. Missing is
absence, distinct from null. For absent expression operands follow
[expression presence](expressions.lumen.md#expression-presence-preserve-missing-values).

**JSON.** Require the same JSON kind. Compare numbers by exact mathematical
value. Refuse unsupported precision before evaluation rather than rounding.
Compare strings by Unicode scalar sequence without normalization. Compare
objects by identical key sets and recursively equal corresponding values.
Compare arrays by length and corresponding elements in order. Use these
rules for dynamic JSON even if a value resembles a reference or set.

**Declared sets.** Compare by membership regardless of order, applying
the element schema recursively. Reject duplicate elements or, with `on`,
duplicate tuples of the declared key properties. For equal keys compare
the entire associated elements when deciding equality. A permutation alone
MUST NOT advance the stored revision or emit a resource change.

**Declared references.** Compare resolved scope, canonical ID and revision
presence and value. Omitted scope, permitted null and the exact local scope
denote the same scope. Do not guess URL aliases. Compare revisions as opaque
values. A floating reference differs from a pin even at the current head.

**Managed links.** For [relationship uniqueness](model.lumen.md#relationship-policy-validate-each-declaring-family-atomically)
compare the ordered local endpoint identities within the resolved declaring
family. Reject unsupported pins before comparison. Neither revision nor
payload distinguishes pairs. A payload edit can still change stored state.

### Examples

Each row gives the context, two inputs and the expected result. Here
`rows` is a set keyed by `k`, and the local scope is `https://local.example`.
The `pair` rows compare two occurrences in one family for uniqueness alone.
Run `python3 docs/design/basis/equality.py` to check the examples.

```json
[
  ["json", 1, 1.0, true],
  ["json", -0, 0, true],
  ["json", true, 1, false],
  ["json", 9007199254740993, 9007199254740992, false],
  ["json", "é", "e\u0301", false],
  ["json", {"a":1,"b":2}, {"b":2,"a":1.0}, true],
  ["json", {}, {"x":null}, false],
  ["json", [1,2], [2,1], false],
  ["set", [1,2], [2,1], true],
  ["set", [1,1.0], [], "invalid"],
  ["rows", [{"k":1,"x":0}], [{"k":1,"x":1}], false],
  ["rows", [], [{"k":1,"x":0},{"k":1.0,"x":1}], "invalid"],
  ["json", {"id":"A"}, {"id":"A","scope":null}, false],
  ["ref", {"id":"A"}, {"id":"A","scope":null}, true],
  ["ref", {"id":"A"}, {"id":"A","scope":"https://local.example"}, true],
  ["ref", {"id":"A"}, {"id":"A","scope":"https://remote.example"}, false],
  ["ref", {"id":"A"}, {"id":"A","rev":"r1"}, false],
  ["pair", {"from":"A","to":"B","weight":1}, {"from":"A","to":"B","weight":2}, true],
  ["pair", {"from":"A","to":"B"}, {"from":"B","to":"A"}, false]
]
```

## Explicit sort keys

### Requirements

#### [sort-key-order] Compare keys in sequence

Use this order for explicit keys on [Core List](../core/core.lumen.md#list)
and [Stdlib Query](../stdlib/stdlib.lumen.md#query). Compare keys in
request order, starting with the first. An omitted direction means
`asc`. In ascending order an absent value, an array and an object all
tie for the first position. Next come null, false, true, numbers by
exact mathematical value, then strings by Unicode scalar sequence.
A proper prefix sorts before the longer string. Use literal strings for
timestamps as well. Reverse the comparison of that key for `desc`.

On a tie continue to the next key. The service MUST resolve remaining
ties deterministically and choose a deterministic order when no keys
are supplied. Keep this order across delivery pages. No particular
tie-breaker or resource ID order is required. Tying on a sort key does
not establish equality or permit comparing unlike kinds in predicates.

## State and revisions

### Rev

An opaque revision string.

```lumen!
type Rev is string
```

## Tool annotations

### Metadata

An open record of annotations with JSON values.

```lumen!
type Metadata { ...: any }
```

## Authorities and numbers

### Authority

An absolute URI identifying one immutable package definition. See [type identity](model.lumen.md#type-descriptions).

```lumen!
type Authority is AbsoluteUri
```

### integer

A number with no fractional part.

```lumen!
---jsonschema: { type: "integer" }
type integer is number
```

## Paths

### PathString

A string representing a path.

```lumen!
type PathString is string
```

## Versions

### SemVer

A semantic version string.

```lumen!
type SemVer is string
```

## Time spans

Use a duration for a gate timeout or a purge age. A client MAY accept
a spelling such as `--days 30`. Send only ISO 8601 text on the wire.

### Duration

An ISO 8601 duration with uppercase designators, such as `PT15M`.

```lumen!
---: A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.
---jsonschema: { format: "duration" }
type Duration is string
```

### Requirements

#### [duration-iso8601] A `Duration` is ISO 8601 with uppercase designators

A `Duration` is an ISO 8601 duration in the grammar of RFC 3339 Appendix A, with uppercase
designators (`P30D`, `PT15M`, `P1DT12H`).

## Transfer formats

### TransferFormat

The binding determines which formats can carry a given document or stream.

```lumen!
type TransferFormat is "json" | "jsonl" | "sse" | "markdown" | "page"
```
