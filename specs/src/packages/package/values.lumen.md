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

```lumen!
---jsonschema: { format: "uri" }
type AbsoluteUri is string
```

```lumen!
type BdpScope is AbsoluteUri
```

```lumen!
---
about: The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.
---
type Scope is
    null
  | BdpScope
  | "uri"
```

```lumen!
type ResourceId {
  scope?: Scope
  id:     string
  rev?:   Rev
}
```

## References and representations

```lumen!
type ResourceRef is ResourceId
```

## State and revisions

```lumen!
type Rev is string
```

## Tool annotations

```lumen!
type Metadata { ...: any }
```

## Authorities and numbers

```lumen!
type Authority is ResourceRef
```

```lumen!
---jsonschema: { type: "integer" }
type integer is number
```

## Paths

```lumen!
type PathString is string
```

## Versions

```lumen!
type SemVer is string
```

## Time spans

Use a duration for a gate timeout or a purge age. A client MAY accept
a spelling such as `--days 30`. Send only ISO 8601 text on the wire.

```lumen!
---: A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.
---jsonschema: { format: "duration" }
type Duration is string
```

### Requirements

#### [duration-iso8601] A `Duration` is ISO 8601 with uppercase designators

A `Duration` is an ISO 8601 duration in the grammar of RFC 3339 Appendix A, with uppercase
designators (`P30D`, `PT15M`, `P1DT12H`).

## Reply formats

```lumen!
type TransferFormat is "json" | "jsonl" | "sse"
```
