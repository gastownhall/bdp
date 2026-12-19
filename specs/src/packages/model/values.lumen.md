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
type TransferFormat is "json" | "jsonl" | "sse" | "markdown"
```
