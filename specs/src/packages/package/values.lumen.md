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

## Reply formats

```lumen!
type OutputFormat is "json" | "jsonl" | "sse"
```
