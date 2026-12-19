# Legacy Stdlib linker inputs

Only the frozen single-file catalog needs these declarations. The RC7
distribution uses the four reads and their supporting schemas directly.
This file defines no operations.

```lumen!
---: Free text — a nominal string.
type text is string
```

```lumen!
---: |
  Annotation — a rev-neutral resource that points AT a target resource and carries its own payload.
abstract type Annotation is Bead {
  ---: The annotated resource, as a soft reference.
  target: ref<resource>,
}
```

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

```lumen!
---: Label — a named tag on a target resource.
type Label is Annotation {
  ---: |
    The tag. Together with `target`, it is the natural key, which 0.2.3 enforces with a
    package-layer upsert guard (§1.2).
  name: text,
}
```

<!-- legacy tail -->

```lumen!
---: A general-purpose scoped key-value entry.
type KvEntry is Bead {
  ---: The entry's value, opaque text. The key is the resource `id`.
  value: string,
}
```

```lumen!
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
