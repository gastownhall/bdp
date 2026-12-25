# Memory operations

See [memory](memory.lumen.md) for field ownership, atomicity and read semantics.

```lumen!
using model
using core
```

## createReference

```lumen!
---: Record a context reference and return the Memory that stores it.
---extern.cli.name: "reference"
---bdp.path: memory/reference
operation createReference(
    ---: One end of the link (positional 0).
    ---extern.cli.positional: 0
    source: ResourceRef,

    ---: The other end (positional 1).
    ---extern.cli.positional: 1
    referent: ResourceRef
  )
  -> Result<rep<Memory>, ReferenceError>
```

## supersedeMemory

```lumen!
---: Set the successor and return the Memory being replaced.
---extern.cli.name: "supersede"
---bdp.path: memory/supersede
operation supersedeMemory(
    ---: The Memory being replaced (positional 0).
    ---extern.cli.positional: 0
    old: ref<Memory>,

    ---: Its replacement (positional 1).
    ---extern.cli.positional: 1
    new: ref<Memory>
  )
  -> Result<rep<Memory>, SupersedeError>
```

## createRequires

```lumen!
---: Add an obligation and return the dependent Constraint.
---extern.cli.name: "requires"
---bdp.path: memory/requires
operation createRequires(
    ---: The Constraint that requires (positional 0).
    ---extern.cli.positional: 0
    dependent: ref<Constraint>,

    ---: The Constraint it requires (positional 1).
    ---extern.cli.positional: 1
    dependency: ref<Constraint>
  )
  -> Result<rep<Constraint>, RequiresError>
```

## createSubrequirement

```lumen!
---: Set the parent and return the child Constraint.
---extern.cli.name: "subrequirement"
---bdp.path: memory/subrequirement
operation createSubrequirement(
    ---: The enclosing Constraint (positional 0).
    ---extern.cli.positional: 0
    parent: ref<Constraint>,

    ---: The Constraint nested under it (positional 1).
    ---extern.cli.positional: 1
    child: ref<Constraint>
  )
  -> Result<rep<Constraint>, SubrequirementError>
```

## createSubjectTo

```lumen!
---: Attach a governing constraint and return the governed bead.
---extern.cli.name: "subject-to"
---bdp.path: memory/subject-to
operation createSubjectTo(
    ---: The governed Bead (positional 0).
    ---extern.cli.positional: 0
    subject: ref<Bead>,

    ---: The Constraint that governs it (positional 1).
    ---extern.cli.positional: 1
    constraint: ref<Constraint>
  )
  -> Result<rep<Bead>, SubjectToError>
```

## listReferences

```lumen!
---: Follow outgoing context references.
---extern.cli.name: "references"
---bdp.path: memory/references
readonly operation listReferences(
    ---: Where to start (positional 0).
    ---extern.cli.positional: 0
    root:   ResourceRef,

    ---: How many hops to follow (`--depth`).
    ---extern.cli.flag: depth
    depth?: integer
  )
  ---: |
    The resources reached, as full representations: they can be of any type, so there is no lean
    summary for them.
  -> [ Resource ]
```

## listReferencedBy

```lumen!
---: List sources that refer to the requested resource.
---extern.cli.name: "referenced-by"
---bdp.path: memory/referenced-by
readonly operation listReferencedBy(
    ---: The resource whose referrers to list (positional 0).
    ---extern.cli.positional: 0
    root: ResourceRef
  )
  ---: The referring resources, as full representations.
  -> [ Resource ]
```

## getSuccessorChain

```lumen!
---: Follow replacements in order, excluding the starting Memory.
---extern.cli.name: "successor"
---bdp.path: memory/successor
readonly operation getSuccessorChain(
    ---: The Memory to start from (positional 0).
    ---extern.cli.positional: 0
    root:   ref<Memory>,

    ---: How many successors to follow (`--depth`).
    ---extern.cli.flag: depth
    depth?: integer
  )
  ---: The successors in chain order, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## listSupersedes

```lumen!
---: List immediate predecessors of a Memory.
---extern.cli.name: "supersedes"
---bdp.path: memory/supersedes
readonly operation listSupersedes(
    ---: The Memory whose predecessors to list (positional 0).
    ---extern.cli.positional: 0
    root: ref<Memory>
  )
  ---: The superseded Memories, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## listRequirements

```lumen!
---: Expand explicit and nested requirements.
---extern.cli.name: "requirements"
---bdp.path: memory/requirements
readonly operation listRequirements(
    ---: The Constraint to start from (positional 0).
    ---extern.cli.positional: 0
    root:   ref<Constraint>,

    ---: How many hops to follow (`--depth`).
    ---extern.cli.flag: depth
    depth?: integer
  )
  ---: The required Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## listRequiredBy

```lumen!
---: Expand dependents and enclosing constraints.
---extern.cli.name: "required-by"
---bdp.path: memory/required-by
readonly operation listRequiredBy(
    ---: The Constraint whose dependents to list (positional 0).
    ---extern.cli.positional: 0
    root: ref<Constraint>
  )
  ---: The requiring Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## getSubrequirements

```lumen!
---: List nested constraints through containment alone.
---extern.cli.name: "subrequirements"
---bdp.path: memory/subrequirements
readonly operation getSubrequirements(
    ---: The parent Constraint (positional 0).
    ---extern.cli.positional: 0
    root:   ref<Constraint>,

    ---: How many levels to descend (`--depth`).
    ---extern.cli.flag: depth
    depth?: integer
  )
  ---: The subrequirements, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## getParent

```lumen!
---: Return the immediate parent if present.
---extern.cli.name: "parent"
---bdp.path: memory/parent
readonly operation getParent(
    ---: The Constraint whose parent to find (positional 0).
    ---extern.cli.positional: 0
    root: ref<Constraint>
  )
  ---: The parent as a one-row list, or an empty list when there is none.
  -> [ MemorySummary ]
```

## listConstraints

```lumen!
---: List the obligations of a subject and their requirements.
---extern.cli.name: "constraints"
---bdp.path: memory/constraints
readonly operation listConstraints(
    ---: The governed Bead (positional 0).
    ---extern.cli.positional: 0
    subject: ref<Bead>
  )
  ---: The governing Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## listSubjects

```lumen!
---: List direct subjects of a constraint.
---extern.cli.name: "subjects"
---bdp.path: memory/subjects
readonly operation listSubjects(
    ---: The Constraint whose subjects to list (positional 0).
    ---extern.cli.positional: 0
    constraint: ref<Constraint>
  )
  ---: The governed Beads, as full representations.
  -> [ rep<Bead> ]
```

## remember

These four operations apply Core behavior through Memory arguments and
views. No second HTTP invocation is required. Remember uses Core upsert
when a key is supplied and creates a Memory otherwise. Recall uses Show
on the addressed Memory without following replacements. Memories uses
List over matching Memories and returns summaries.

```lumen!
---: Create or update a Memory by key.
---extern.cli.name: "remember"
---extern.cli.aliases: [/remember]
---bdp.path: memory/remember
operation remember(
    ---: The Memory's title (positional 0).
    ---extern.cli.positional: 0
    title: string,

    ---: Upsert onto this id instead of creating (`--key`).
    ---extern.cli.flag: key
    key?:  ref<Memory>,

    ---: The Markdown content (`--body`).
    ---extern.cli.flag: body
    body?: Markdown
  )
  ---: The stored content as a MemoryView.
  -> MemoryView
```

## recall

```lumen!
---: Read a Memory by key without following replacements.
---extern.cli.name: "recall"
---extern.cli.aliases: [/recall]
---bdp.path: memory/recall
readonly operation recall(
    ---: The Memory's id (positional 0).
    ---extern.cli.positional: 0
    key: ref<Memory>
  )
  ---: Its content as a `MemoryView`, without the provenance envelope.
  -> MemoryView
```

## forget

Check the live unpinned key and its Memory type in the deletion
transaction. Refuse a different type without effects. Apply [Core
Delete](../../core/core.lumen.md#delete) authorization, guards, preview,
cascade consent and atomic retirement, including declared dependents.
Return DeleteResult with unpinned preview references. On commit return
actual tombstone pins on versioned stores and unpinned references on
unversioned stores. Preserve idempotence.

```lumen!
---: Preview or retire a Memory and its declared dependents.
---extern.bdp.limits: core.DeleteLimits
---extern.cli.name: "forget"
---extern.cli.aliases: [/forget]
---bdp.path: memory/forget
idempotent operation forget(
    ---: The Memory's id (positional 0).
    ---extern.cli.positional: 0
    key: unpinned<Memory>,
    ---extern.cli.flag: if-revision
    ifRevision?: Rev,
    precondition?: Filter,
    cascade?: bool,
    ifAffected?: string,
    ---extern.cli.default: true
    dryRun?: bool
  )
  -> DeleteResult
```

## memories

```lumen!
---: List matching Memory summaries.
---extern.cli.name: "memories"
---extern.cli.aliases: [/memories]
---bdp.path: memory/memories
readonly operation memories(
    ---: Narrows the list (positional 0).
    ---extern.cli.positional: 0
    searchText?: string
  )
  ---: The matching Memories, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

## ReferenceError

```lumen!
---: Domain refusals of `createReference`.
type ReferenceError is
  ---: Neither end is a Memory.
  "ineligible-endpoints"
  ---: Both ends are the same resource.
  | "self-link"
```

## SupersedeError

```lumen!
---: Domain refusals of `supersedeMemory`.
type SupersedeError is
  ---: |
    `old` already has a successor.
  "existing-successor"
  ---: The link would close a cycle in the replacement graph.
  | "would-cycle"
  ---: An endpoint is not an eligible Memory.
  | "ineligible-endpoint"
```

## RequiresError

```lumen!
---: Domain refusals of `createRequires`.
type RequiresError is
  ---: An endpoint is not a Constraint.
  "ineligible-endpoints"
  ---: Both ends are the same Constraint.
  | "self-link"
```

## SubrequirementError

```lumen!
---: Domain refusals of `createSubrequirement` for an existing parent or containment cycle.
type SubrequirementError is
  ---: |
    `child` already has a parent.
  "existing-parent"
  ---: The link would close a cycle in the Subrequirement graph.
  | "would-cycle"
  ---: An endpoint is not a Constraint.
  | "ineligible-endpoints"
```

## SubjectToError

```lumen!
---: Domain refusals of `createSubjectTo`.
type SubjectToError is
  ---: |
    `constraint` is not a Constraint.
  "ineligible-target"
  ---: Both ends are the same resource.
  | "self-link"
  ---: |
    `subject`'s installed type does not support owning this link.
  | "ownership-unsupported"
```
