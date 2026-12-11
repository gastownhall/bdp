# memory — knowledge, obligations and the links between them

The `memory` package models two things on the 0.2.3 resource model:

- **Memories** — units of arbitrary knowledge.
- **Constraints** — obligations, a family of Memory subtypes (policies, requirements, scenarios, specifications).

It also models the five relationships that connect them, and a command surface derived from that model. It is a companion to the `issue` and `stdlib` packages, and a sibling of `issue` in form.

## How to read this file

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. Everything outside those fences is prose and is not extracted. Inside the fences, every attribute is a `---` line of YAML (donnabox/lumen#47): `---: text` is a description (Markdown), and `---key: value` (no space after `---`) carries keyed metadata such as CLI hints. When it extracts the fences, `scripts/lumen-md-extract.py` lowers them to the one-line `/// key: value` form the generators read. That lowered form is also committed, generated, at `specs/generated/packages/memory.lumen`, for anyone who generates from it.

Each declaration follows one layout: a heading naming it; a sentence or two of prose introducing it; its fence, which opens with the declaration's own short `---:` description and in which each field, parameter, union option and return clause carries its own `---:` description; then free-form prose. What a conforming service must do is stated separately, in the **requirements** that follow. A requirement is a prose section introduced by a ` ```yaml ` block carrying its `id`, `type: requirement`, and `applies-to` (the declarations it governs). Each one names a single testable constraint.

## Where this package comes from

This is a **port** of the preview-3 Memory pack (the end-of-lifed "v0.1") onto the 0.2.3 model.

The biggest change is how relationships are written. Preview 3 wrote them in a markdown link/edge language. Here they are first-class **relationship resources** (`rel<F, T>`, from core). That is the same construct the `issue` package uses for `Dependency`. It is **not** the obsolete graph-mode edge model.

## Source of authority

[[memory-cli.md]] is the design intent for **what** relationships exist and what they mean: their endpoints, ownership, cardinality and acyclicity.

It is **not** the authority for the command surface. Its generic link-creation CLI (`bd link create --type …`, and the `bd memory …` facades over it) is superseded. A `rel<F, T>` relationship is a resource, so §2 follows the 0.2.3 resource model and the `issue` pattern instead. A relationship is created, deleted and read with the core primitives and the package commands below. That is exactly how `issue` creates a `Dependency` through `addDependency` and `create`, never through a generic link-create CLI.

## Design principles

The package is shaped by four principles, shared with `issue`:

1. **Model before commands.** §1 models Memories and their relationships completely. §2's commands are a thin surface over that model, never the reverse.
2. **Relationships are resources.** A relationship between two beads is a `rel<F, T>`: a bead with its own identity, revision history and provenance (core `rel`). The five Memory relationships (References, SupersededBy, Requires, Subrequirement, SubjectTo) are concrete relationship types. The §2.B commands create them over core `create`, and the §2.C reads traverse them. A bare `ref<T>` in a body field is data, not a relationship.
3. **Ownership follows core referential integrity.** Writing an **owned** link revises its source, not its target (SupersededBy, Requires, Subrequirement, SubjectTo). Plain References is **unowned** and revises neither endpoint. Preview 3's at-most-one pointers (`supersededBy`, `subrequirementOf`) become **computed** reverse-lookup projections of the owning links. They are never authored fields, and reading them never changes a revision.
4. **Compatibility by rendering.** The familiar `bd memory …` names render over this model. Output format is the separate `--output-format` option, never part of a command's meaning, so no signature here mentions it.

## Shared types

### `markdown`

Markdown text. It is a nominal refinement of `string`, and it lowers to a nominal over `string`.

```lumen!
---: Markdown text — a nominal string (lowers to a nominal over string).
type markdown is string
```

## §1. The model

### §1.1 Memory

The root of the package. A Memory is open and directly instantiable: plain Memories exist, and the Constraint family refines it.

#### `Memory`

A unit of arbitrary knowledge.

Memory — a unit of arbitrary knowledge. Plain memories exist and the Constraint family refines subtypes. `title`/`status` are the named-content labels; `body` is Markdown and MAY be empty.

```lumen!
---: Memory — a unit of arbitrary knowledge.
type Memory is Bead {
  ---: An optional named-content label (`--title`).
  ---cli.flag: --title
  ---jsonschema: { minLength: 1 }
  title?:  string,

  ---: The Markdown content (`--body`). It may be empty.
  ---cli.flag: --body
  body:    markdown,

  ---: An optional descriptive label (`--status`). It adds no workflow transition.
  ---cli.flag: --status
  ---jsonschema: { minLength: 1 }
  status?: string,

  ---: |
    Computed: the Memory's successor, if it has one (see [[#req.memory-superseded-by-computed]]).
  computed supersededBy: ref<SupersededBy>,
}
```

```yaml
id: req.memory-no-relationship-fields
type: requirement
applies-to: ["#Memory"]
```

#### A Memory holds no relationship fields

A Memory holds no relationship fields. Its context pointers, its replacement and (for the Constraint subtypes) its obligations are `rel<F, T>` links (§1.3), not fields here. `createdAt`, `revision` and provenance live on the core envelope, not in the body.

```yaml
id: req.memory-superseded-by-computed
type: requirement
applies-to: ["#Memory", "#SupersededBy"]
```

#### `supersededBy` is computed

`supersededBy` is computed: it is the projection of this Memory's at most one outgoing `SupersededBy` link (§1.3.2). It is revision-transparent: reading it never advances the Memory's revision, emits no event, and never enters its content hash. It is absent when the Memory has no successor.

### §1.2 The Constraint family

A Constraint is a kind of Memory that expresses an obligation. Its obligations (what it requires, what it nests under, what it governs) are links (§1.3), not fields. Its parent, `subrequirementOf`, is the computed projection of its at most one incoming `Subrequirement` link.

#### `Constraint`

The abstract base of the family. Only the four concrete subtypes below are instantiated: creating one requires a concrete type, while a read may select the whole family through the abstract name.

Constraint — an obligation expressed as a Memory. Abstract: only the concrete subtypes below are instantiated (creation requires a concrete Type; a read may select the family through the abstract name).

```lumen!
---: Constraint — an obligation expressed as a Memory.
abstract type Constraint is Memory {
  ---: |
    Computed: the Constraint's parent, if it has one (see
    [[#req.constraint-subrequirement-of-computed]]).
  computed subrequirementOf: ref<Subrequirement>,
}
```

```yaml
id: req.constraint-subrequirement-of-computed
type: requirement
applies-to: ["#Constraint", "#Subrequirement"]
```

#### `subrequirementOf` is computed

`subrequirementOf` is computed: it is the at most one incoming `Subrequirement` link that nests this Constraint under a parent (§1.3.4). It is revision-transparent, and absent when the Constraint has no parent.

#### The four concrete Constraints

- **`Policy`** — an independently maintained rule, such as a data-handling policy.
- **`Requirement`** — a necessary condition, often a subrequirement of a Specification.
- **`Scenario`** — an expected-behaviour case, often a subrequirement of a Specification.
- **`Specification`** — a composite Constraint, decomposed into Requirement and Scenario subrequirements.

```lumen!
---: Policy — an independently maintained rule (e.g. a data-handling policy).
type Policy is Constraint {}
```

```lumen!
---: Requirement — a necessary condition, often a subrequirement of a Specification.
type Requirement is Constraint {}
```

```lumen!
---: Scenario — an expected-behaviour case, often a subrequirement of a Specification.
type Scenario is Constraint {}
```

```lumen!
---: |
  Specification — a composite Constraint decomposed into Requirement and Scenario subrequirements.
type Specification is Constraint {}
```

### §1.3 The relationship links

Five concrete relationship types, each a `rel<F, T>` resource. Every link is a bead with its own identity, revision history and provenance, and its `source` and `target` are structural.

A link carries **no named content**. It is a pure structural edge, read by identity and provenance (`bd show`). Creating, re-typing or deleting a link is a delete-plus-create of the link resource. It does not touch a non-owning endpoint's revision. Deleting a link leaves a tombstone.

| Link | From → to | Owned by | Cardinality | Cycles |
|---|---|---|---|---|
| `References` | Memory ↔ any resource | nobody | many | allowed |
| `SupersededBy` | old Memory → new Memory | old | ≤1 outgoing | forbidden |
| `Requires` | Constraint → Constraint | source | many | allowed |
| `Subrequirement` | parent → child Constraint | parent | ≤1 incoming | forbidden |
| `SubjectTo` | any Bead → Constraint | subject | many | — |

#### `References`

A context pointer between a Memory and any resource: the canonical "this refers to that". It is unowned, so writing it revises neither endpoint.

References — a context pointer linking a Memory and any resource, the Memory on EITHER end. UNOWNED: a write revises neither endpoint. The canonical "this refers to that".

```lumen!
---: References — a context pointer linking a Memory and any resource, the Memory on EITHER end.
type References is rel<resource, resource> {}
```

The Memory can be on either end.

```yaml
id: req.references-endpoints
type: requirement
applies-to: ["#References"]
```

#### At least one end is a Memory

A reference is `rel<Memory, resource> | rel<resource, Memory>`: at least one endpoint is a Memory, and the other may be any resource, with the Memory on either side. The structural parent is the widest `rel<resource, resource>`. The writer enforces the one-end-a-Memory restriction, because the signature cannot narrow to it.

```yaml
id: req.references-parallel-and-cycles
type: requirement
applies-to: ["#References"]
```

#### Parallel references and cycles are allowed

References is not `unique`. Parallel References over one pair coexist (separate calls do not deduplicate), and cycles are allowed.

```yaml
id: req.references-no-self-link
type: requirement
applies-to: ["#References"]
```

#### No self-references

A self-link (source and target the same identity) is refused.

```yaml
id: req.references-unowned
type: requirement
applies-to: ["#References"]
```

#### No source-revision guard

References is unowned, so it takes no source-revision guard.

#### `SupersededBy`

Normative succession: the old Memory (source) has been replaced by the new one (target), and readers should follow the new one for current guidance.

SupersededBy — normative succession: OLD (source) has been replaced by NEW (target); readers should follow NEW for current guidance. OWNED by OLD: recording it revises OLD, not NEW. Both endpoints are distinct Memory identities.

```lumen!
---: |
  SupersededBy — normative succession: OLD (source) has been replaced by NEW (target).
type SupersededBy is acyclic rel<Memory, Memory> {}
```

The old Memory owns the link, so recording it revises the old Memory, not the new one. The two endpoints are distinct Memories.

```yaml
id: req.superseded-by-one-successor
type: requirement
applies-to: ["#SupersededBy", "#supersedeMemory"]
```

#### A Memory has at most one successor

A source has at most one outgoing SupersededBy link. An existing one refuses a second, even when the second names the same new Memory. This is a per-source cardinality of one, not per-pair uniqueness, which is why `Memory.supersededBy` (§1.1) projects it as a single ref.

```yaml
id: req.superseded-by-acyclic
type: requirement
applies-to: ["#SupersededBy"]
```

#### The replacement graph is acyclic

The replacement graph is acyclic.

```yaml
id: req.superseded-by-no-side-effects
type: requirement
applies-to: ["#SupersededBy"]
```

#### Superseding changes nothing else

Recording succession does not approve the new Memory, change status, rewrite SubjectTo declarations, or erase history. The old Memory stays readable, and its References are unchanged.

#### `Requires`

A necessary dependency between two Constraints: the source's obligations include the target, which is maintained independently. The source owns the link.

Requires — a necessary-dependency Link between two Constraints: SOURCE's obligations include TARGET, which is maintained independently. OWNED by SOURCE. Stating the dependency neither executes either Constraint nor proves satisfaction.

```lumen!
---: Requires — a necessary-dependency Link between two Constraints.
type Requires is rel<Constraint, Constraint> {}
```

Stating the dependency neither executes either Constraint nor proves it is satisfied.

```yaml
id: req.requires-cycles
type: requirement
applies-to: ["#Requires", "#listRequirements"]
```

#### Requires cycles are permitted

A Requires cycle through distinct Constraints is permitted. A read must stop repeated expansion while keeping the edges it selected.

```yaml
id: req.requires-no-self-link
type: requirement
applies-to: ["#Requires"]
```

#### No self-requirement

A same-identity self-link is refused.

```yaml
id: req.requires-owned-guard
type: requirement
applies-to: ["#Requires"]
```

#### Requires accepts a source-revision guard

Requires is owned, so a source-revision guard is accepted.

#### `Subrequirement`

The child (target) is a subrequirement of the parent (source), nested to any depth. The parent owns the link.

Subrequirement — CHILD (target) is a subrequirement of PARENT (source), nested arbitrarily deep; a refinement of `Requires` (a subrequirement is a necessary dependency). OWNED by PARENT. Matches `Specification` nesting `Requirement`|`Scenario`.

```lumen!
---: |
  Subrequirement — CHILD (target) is a subrequirement of PARENT (source), nested arbitrarily deep.
type Subrequirement is Requires, acyclic rel<Constraint, Constraint> {}
```

It refines `Requires`, since a subrequirement is a necessary dependency, and it matches a `Specification` nesting its `Requirement`s and `Scenario`s.

The declaration restates `acyclic rel<Constraint, Constraint>` alongside `is Requires`, because acyclicity is the part `Requires` does not have.

```yaml
id: req.subrequirement-is-requires
type: requirement
applies-to: ["#Subrequirement", "#Requires"]
```

#### A Subrequirement is a Requires

A Subrequirement link is a Requires link for family reads (`is Requires`).

```yaml
id: req.subrequirement-one-parent
type: requirement
applies-to: ["#Subrequirement", "#createSubrequirement"]
```

#### A Constraint has at most one parent

A child has at most one live incoming Subrequirement link. A second is refused, even from the same parent. So `Constraint.subrequirementOf` (§1.2) projects it as a single ref, and subrequirements form a tree of any depth.

```yaml
id: req.subrequirement-acyclic
type: requirement
applies-to: ["#Subrequirement"]
```

#### The Subrequirement graph is acyclic

The Subrequirement graph is acyclic.

```yaml
id: req.subrequirement-not-exhaustive
type: requirement
applies-to: ["#Subrequirement"]
```

#### Children do not replace the parent

Nesting children does not claim they cover all of the parent's obligations. The parent's own body still applies.

#### `SubjectTo`

A declaration that a subject (source) is governed by a Constraint (target). The source may be any Bead whose installed type and writer support owning this link, and the subject owns the link under that installed ownership.

SubjectTo — a declaration that SUBJECT (source) is governed by CONSTRAINT (target). SOURCE may be any Bead whose installed Type and writer support ownership of this Link; the target is a Constraint. OWNED by SUBJECT (under its installed ownership declaration).

```lumen!
---: SubjectTo — a declaration that SUBJECT (source) is governed by CONSTRAINT (target).
type SubjectTo is rel<Bead, Constraint> {}
```

```yaml
id: req.subject-to-endpoints
type: requirement
applies-to: ["#SubjectTo", "#createSubjectTo"]
```

#### Who can be subject to a Constraint

The source is a Bead that declares ownership support (for example, native Issue support in the Issue type and writer). The target is a Constraint or an admitted refinement.

```yaml
id: req.subject-to-no-self-link
type: requirement
applies-to: ["#SubjectTo"]
```

#### No self-subjection

A same-identity self-link is refused.

```yaml
id: req.subject-to-no-side-effects
type: requirement
applies-to: ["#SubjectTo"]
```

#### Declaring governance changes nothing else

Recording a declaration neither executes the Constraint, establishes compliance, nor changes readiness.

```yaml
id: req.subject-to-owned-guard
type: requirement
applies-to: ["#SubjectTo"]
```

#### SubjectTo accepts a source-revision guard

SubjectTo is owned, so a source-revision guard is accepted where ownership is installed.

## §2. The command surface

The commands are derived from §1, following `issue`:

- **§2.A** — the generic verbs, which render core primitives. They are pinned as thin declared ops in §2.D.
- **§2.0** — the error model.
- **§2.B** — commands that create the relationship resources.
- **§2.C** — reads that traverse the relationships.

Queries are `fn` (safe); writes are `command`. Signatures model the **shape**, with representative parameters rather than every field. The relationship **semantics** are [[memory-cli.md]]'s. The command **form** follows the 0.2.3 resource model and `issue`, not `memory-cli.md`'s superseded link-create CLI.

**CLI mount.** The package mounts at `bd memory` (`cli.mount: "/memory"`), so its ops render as `bd memory reference`, `bd memory requires`, and so on. `remember`, `recall`, `memories` and `forget` are also kept as top-level compatibility aliases (§2.A). `cli.mount` is a package-level hint. It is stated here in prose until the package-machinery spec defines where a package declaration carries it.

### Lean return views

A Memory read returns its **content**, not the provenance envelope. The CLI should never have to dig through provenance to show a title or body. `bd show` and core `show` return the full `rep<Memory>` when the envelope is wanted.

#### `MemorySummary`

The lean row for lists and traversals: the Memory's ref and its two labels, with no body and no provenance. Use `recall` for the full content and `bd show` for the full envelope.

MemorySummary — the lean row view of a Memory for lists and traversals: its ref and the two content labels, no body and no provenance. Full content via `recall`; full envelope via `bd show`.

```lumen!
---: MemorySummary — the lean row view of a Memory for lists and traversals.
type MemorySummary = { ref: ResourceRef, title?: string, status?: string }
```

#### `MemoryView`

The lean single-Memory view: the `body` and the `title` and `status` labels, without the provenance envelope.

MemoryView — the lean single-Memory view: the `body` content and the `title`/`status` labels, without the provenance envelope. `bd show` returns the full `rep<Memory>`.

```lumen!
---: MemoryView — the lean single-Memory view.
type MemoryView = { title?: string, status?: string, body: markdown }
```

### §2.A Generic verbs render core primitives

| Verb | Core primitive |
|---|---|
| `remember` | `put(Memory)` upsert, or `create` |
| `recall` | `show(ref<Memory>)` |
| `memories` | `list(Memory, where?)` |
| `update` | `patch(ref<Memory>, …)` |
| `forget` | `delete(ref<Memory>)` |
| `show` | `show(ref<Memory>)` |

`remember`, `recall`, `memories` and `forget` are the canonical Memory spellings of the existing top-level commands; both paths share one handler.

A generic verb gains no Memory-specific behaviour; that lives in §2.B and §2.C. These four are still pinned as thin declared ops in §2.D, so their CLI shape is specified. `remember` is an upsert (keyed by `--key`, otherwise a create). `recall` is a `show` projected to the lean content, while `show` returns the full envelope. `memories` is a `list`, and `forget` is a `delete`.

Ordinary Bead CRUD is otherwise left to the core primitives. A relationship, being a resource, is likewise created, deleted and read with those primitives. §2.B adds a package command only where a relationship has behaviour beyond a bare `create`: endpoint eligibility, self-links, cardinality and acyclicity.

### §2.0 The error model

As in `issue` §2.0, primitives fault and operations declare a `Result<T, E>`:

- A **primitive** returns its value or faults with a `Problem` (not found, conflict, precondition). That is a transport-level fault, not a domain error.
- A relationship-creating **command** that can say a domain "no" declares `Result<T, E>`. `T` is the created `rep<X>`, and `E` lists that op's business-rule refusals only.
- **Safe reads** (`fn`) read or fault, and carry no domain error.

Each creating command has its own refusal set:

- `ReferenceError` — for `createReference`.
- `SupersedeError` — for `supersedeMemory`.
- `RequiresError` — for `createRequires`.
- `SubrequirementError` — for `createSubrequirement`; it covers the one-parent rule and acyclicity.
- `SubjectToError` — for `createSubjectTo`.

```lumen!
---: Domain refusals of `createReference`.
type ReferenceError      =
  ---: Neither end is a Memory.
  "ineligible-endpoints"
  ---: Both ends are the same resource.
  | "self-link"
```

```lumen!
---: Domain refusals of `supersedeMemory`.
type SupersedeError      =
  ---: |
    `old` already has a successor.
  "existing-successor"
  ---: The link would close a cycle in the replacement graph.
  | "would-cycle"
  ---: An endpoint is not an eligible Memory.
  | "ineligible-endpoint"
```

```lumen!
---: Domain refusals of `createRequires`.
type RequiresError       =
  ---: An endpoint is not a Constraint.
  "ineligible-endpoints"
  ---: Both ends are the same Constraint.
  | "self-link"
```

```lumen!
---: Domain refusals of `createSubrequirement` (≤1 incoming; acyclic).
type SubrequirementError =
  ---: |
    `child` already has a parent.
  "existing-parent"
  ---: The link would close a cycle in the Subrequirement graph.
  | "would-cycle"
  ---: An endpoint is not a Constraint.
  | "ineligible-endpoints"
```

```lumen!
---: Domain refusals of `createSubjectTo`.
type SubjectToError      =
  ---: |
    `constraint` is not a Constraint.
  "ineligible-target"
  ---: Both ends are the same resource.
  | "self-link"
  ---: |
    `subject`'s installed type does not support owning this link.
  | "ownership-unsupported"
```

### §2.B Relationship-creating commands

Each command creates one concrete relationship resource through core `create`, and enforces that type's rules: endpoint eligibility, self-links, cardinality and acyclicity. It returns the created `rep<X>` or a domain refusal. This is `issue`'s `addDependency` pattern, a package command over a `rel` resource, not a facade over a generic link-create CLI. Each takes its two endpoints as positional arguments.

#### `createReference`

Creates a References link between a Memory and any resource, with the Memory on either end (§1.3.1).

Create a References Link between a Memory and any resource (the Memory on either end; unowned; §1.3.1). Eligible pairs only; a self-Link refuses; no owner guard. `bd memory reference`. (`memory/reference`.)

```lumen!
---: |
  Create a References Link between a Memory and any resource (the Memory on either end; unowned;
  §1.3.1).
---cli.name: "reference"
---bdp.path: memory/reference
command createReference(
    ---: One end of the link (positional 0).
    ---cli.positional: 0
    source: ref<resource>,

    ---: The other end (positional 1).
    ---cli.positional: 1
    referent: ref<resource>
  )
  ---: The created `References` link.
  -> Result<rep<References>, ReferenceError>
```

There is no owner guard, since References is unowned. `bd memory reference`.

#### `supersedeMemory`

Records that the old Memory is superseded by the new one, creating the `SupersededBy` link owned by the old Memory (§1.3.2). `bd memory supersede`.

Record that OLD is superseded by NEW — creates the ≤1 outgoing, acyclic `SupersededBy` Link owned by OLD (§1.3.2). `bd memory supersede`. (`memory/supersede`.)

```lumen!
---: |
  Record that OLD is superseded by NEW — creates the ≤1 outgoing, acyclic `SupersededBy` Link owned
  by OLD (§1.3.2).
---cli.name: "supersede"
---bdp.path: memory/supersede
command supersedeMemory(
    ---: The Memory being replaced (positional 0).
    ---cli.positional: 0
    old: ref<Memory>,

    ---: Its replacement (positional 1).
    ---cli.positional: 1
    new: ref<Memory>
  )
  ---: The created `SupersededBy` link.
  -> Result<rep<SupersededBy>, SupersedeError>
```

#### `createRequires`

Records that one Constraint requires another, creating the owned `Requires` link (§1.3.3). `bd memory requires`.

Record that one Constraint requires another — creates the owned, cyclic `Requires` Link (§1.3.3). `bd memory requires`. (`memory/requires`.)

```lumen!
---: |
  Record that one Constraint requires another — creates the owned, cyclic `Requires` Link (§1.3.3).
---cli.name: "requires"
---bdp.path: memory/requires
command createRequires(
    ---: The Constraint that requires (positional 0).
    ---cli.positional: 0
    dependent: ref<Constraint>,

    ---: The Constraint it requires (positional 1).
    ---cli.positional: 1
    dependency: ref<Constraint>
  )
  ---: The created `Requires` link.
  -> Result<rep<Requires>, RequiresError>
```

#### `createSubrequirement`

Nests one Constraint as a subrequirement of another, creating the owned `Subrequirement` link (§1.3.4). `bd memory subrequirement`.

Nest a Constraint as a subrequirement of another — creates the owned, ≤1-incoming, acyclic `Subrequirement` Link (§1.3.4). `bd memory subrequirement`. (`memory/subrequirement`.)

```lumen!
---: Nest a Constraint as a subrequirement of another.
---cli.name: "subrequirement"
---bdp.path: memory/subrequirement
command createSubrequirement(
    ---: The enclosing Constraint (positional 0).
    ---cli.positional: 0
    parent: ref<Constraint>,

    ---: The Constraint nested under it (positional 1).
    ---cli.positional: 1
    child: ref<Constraint>
  )
  ---: The created `Subrequirement` link.
  -> Result<rep<Subrequirement>, SubrequirementError>
```

#### `createSubjectTo`

Declares that a Bead is subject to a Constraint, creating the owned `SubjectTo` link (§1.3.5).

Declare that a Bead is subject to a Constraint — creates the owned `SubjectTo` Link (§1.3.5). Source must install ownership support. `bd memory subject-to`. (`memory/subject-to`.)

```lumen!
---: Declare that a Bead is subject to a Constraint — creates the owned `SubjectTo` Link (§1.3.5).
---cli.name: "subject-to"
---bdp.path: memory/subject-to
command createSubjectTo(
    ---: The governed Bead (positional 0).
    ---cli.positional: 0
    subject: ref<Bead>,

    ---: The Constraint that governs it (positional 1).
    ---cli.positional: 1
    constraint: ref<Constraint>
  )
  ---: The created `SubjectTo` link.
  -> Result<rep<SubjectTo>, SubjectToError>
```

The source must have ownership support installed. `bd memory subject-to`.

### §2.C Relationship reads

Each read takes one or more roots and returns a bounded, consistent tree view. The signature models the nodes the traversal reaches. All of them are safe (`fn`).

How far a read goes depends on the read:

- **Family traversals** take `--depth N` (by default a 1000-hop bound).
- **Direct reads** go one hop and take no `--depth`: `referenced-by`, `supersedes`, `required-by`, `parent` and `subjects`.
- **`constraints`** is a staged bound: SubjectTo first, then Requires.

No read floats pins, and none transfers one subject's governing rules onto another under shared expansion.

Reads that reach Memories or Constraints return the lean `MemorySummary`. Three reads (`references`, `referenced-by` and `subjects`) reach **arbitrary** resources, which have no Memory projection. Those return `rep<resource>` or `rep<Bead>` until core has a resource summary (see the open question at the end of this section).

#### `listReferences`

The context of a resource: the resources reached by following References from the root, out to `depth`.

The direct-and-onward context of a resource — the resources reached by following References from the root(s), to `depth`. (`memory/references`.)

```lumen!
---: The direct-and-onward context of a resource.
---cli.name: "references"
---bdp.path: memory/references
fn listReferences(
    ---: Where to start (positional 0).
    ---cli.positional: 0
    root:   ref<resource>,

    ---: How many hops to follow (`--depth`).
    ---cli.flag: --depth
    depth?: integer
  )
  ---: |
    The resources reached, as full representations: they can be of any type, so there is no lean
    summary for them.
  -> [ rep<resource> ]
```

#### `listReferencedBy`

The resources that directly reference the root: its incoming References, one hop.

```lumen!
---: |
  The resources that directly reference the root — the incoming References (one hop).
  (`memory/referenced-by`.)
---cli.name: "referenced-by"
---bdp.path: memory/referenced-by
fn listReferencedBy(
    ---: The resource whose referrers to list (positional 0).
    ---cli.positional: 0
    root: ref<resource>
  )
  ---: The referring resources, as full representations.
  -> [ rep<resource> ]
```

#### `getSuccessorChain`

A Memory's replacement path: the acyclic chain of successors, followed out to `depth`.

The replacement path from a Memory — the acyclic SupersededBy chain of successors, followed to `depth`. (`memory/successor`.)

```lumen!
---: |
  The replacement path from a Memory — the acyclic SupersededBy chain of successors, followed to
  `depth`.
---cli.name: "successor"
---bdp.path: memory/successor
fn getSuccessorChain(
    ---: The Memory to start from (positional 0).
    ---cli.positional: 0
    root:   ref<Memory>,

    ---: How many successors to follow (`--depth`).
    ---cli.flag: --depth
    depth?: integer
  )
  ---: The successors in chain order, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

#### `listSupersedes`

The Memories the root directly supersedes: its incoming SupersededBy links, one hop.

```lumen!
---: |
  The Memories directly superseded BY the root — the incoming SupersededBy Links (one hop).
  (`memory/supersedes`.)
---cli.name: "supersedes"
---bdp.path: memory/supersedes
fn listSupersedes(
    ---: The Memory whose predecessors to list (positional 0).
    ---cli.positional: 0
    root: ref<Memory>
  )
  ---: The superseded Memories, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

#### `listRequirements`

A Constraint's requirements: the Constraints reached by following Requires from the root, out to `depth`. Subrequirement links are included, since they refine Requires.

A Constraint's requirements — the Constraints reached by following Requires (Subrequirement included, as a Requires refinement) from the root(s), to `depth`. (`memory/requirements`.)

```lumen!
---: |
  A Constraint's requirements — the Constraints reached by following Requires from the root(s), to
  `depth`.
---cli.name: "requirements"
---bdp.path: memory/requirements
fn listRequirements(
    ---: The Constraint to start from (positional 0).
    ---cli.positional: 0
    root:   ref<Constraint>,

    ---: How many hops to follow (`--depth`).
    ---cli.flag: --depth
    depth?: integer
  )
  ---: The required Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

#### `listRequiredBy`

The Constraints that directly require the root: its incoming Requires links, one hop.

```lumen!
---: |
  The Constraints that directly require the root — the incoming Requires Links (one hop).
  (`memory/required-by`.)
---cli.name: "required-by"
---bdp.path: memory/required-by
fn listRequiredBy(
    ---: The Constraint whose dependents to list (positional 0).
    ---cli.positional: 0
    root: ref<Constraint>
  )
  ---: The requiring Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

#### `getSubrequirements`

A Constraint's subrequirements over the Subrequirement subgraph, out to `depth`. Nested children are shown before other Requires dependencies.

A Constraint's subrequirements — its child subrequirements over the Subrequirement subgraph, to `depth` (nested children shown before other Requires dependencies). (`memory/subrequirements`.)

```lumen!
---: A Constraint's subrequirements — its child subrequirements over the Subrequirement subgraph.
---cli.name: "subrequirements"
---bdp.path: memory/subrequirements
fn getSubrequirements(
    ---: The parent Constraint (positional 0).
    ---cli.positional: 0
    root:   ref<Constraint>,

    ---: How many levels to descend (`--depth`).
    ---cli.flag: --depth
    depth?: integer
  )
  ---: The subrequirements, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

#### `getParent`

A Constraint's parent: its incoming Subrequirement link, one hop, so zero or one result.

```lumen!
---: |
  The ≤1 parent of a Constraint — the incoming Subrequirement Link (one hop; 0 or 1).
  (`memory/parent`.)
---cli.name: "parent"
---bdp.path: memory/parent
fn getParent(
    ---: The Constraint whose parent to find (positional 0).
    ---cli.positional: 0
    root: ref<Constraint>
  )
  ---: The parent as a one-row list, or an empty list when there is none.
  -> [ MemorySummary ]
```

#### `listConstraints`

The obligations that explicitly govern a subject: the Constraints it is subject to, then what those Constraints require.

The obligations explicitly governing a subject — the Constraints reached from the subject over SubjectTo, then those Constraints' Requires (a staged bound, not one generic traversal). (`memory/constraints`.)

```lumen!
---: The obligations explicitly governing a subject.
---cli.name: "constraints"
---bdp.path: memory/constraints
fn listConstraints(
    ---: The governed Bead (positional 0).
    ---cli.positional: 0
    subject: ref<Bead>
  )
  ---: The governing Constraints, as `MemorySummary` rows.
  -> [ MemorySummary ]
```

The read follows SubjectTo from the subject, then those Constraints' Requires. It is a staged bound, not one generic traversal.

#### `listSubjects`

The subjects directly subject to a Constraint: its incoming SubjectTo links, one hop.

The subjects directly subject to a Constraint — the incoming SubjectTo Links (one hop, direct only). (`memory/subjects`.)

```lumen!
---: |
  The subjects directly subject to a Constraint — the incoming SubjectTo Links (one hop, direct
  only).
---cli.name: "subjects"
---bdp.path: memory/subjects
fn listSubjects(
    ---: The Constraint whose subjects to list (positional 0).
    ---cli.positional: 0
    constraint: ref<Constraint>
  )
  ---: The governed Beads, as full representations.
  -> [ rep<Bead> ]
```

> [!question] Open: a lean row for arbitrary resources
> The three cross-resource reads (`references`, `referenced-by`, `subjects`) reach arbitrary resources, so they return `rep<resource>` or `rep<Bead>` rather than a lean summary. A lean cross-type row (ref, display label and type) would need a core-level `ResourceSummary`. This is parked as a core question.

### §2.D Convenience entry points

The four retained compatibility names (§2.A), pinned as **thin** declared ops so their CLI shape is specified rather than left to rendering.

Each adds no behaviour beyond the one core primitive it renders. Writes are `command` and reads are `fn`. A core fault (not found, conflict, precondition) surfaces as a `Problem`, so none of them declares a domain `Result<T, E>`. They return the lean content views; `bd show` gives the full `rep<Memory>`.

#### `remember`

Creates a Memory, or upserts onto `--key` when one is given: the Memory spelling of `put` or `create`.

Remember a Memory — create one, or upsert onto `--key` when given; the Memory spelling of `put`/`create` (§2.A). Returns the stored content (lean `MemoryView`; full envelope via `bd show`). `bd memory remember` / top-level `remember`. (`memory/remember`.)

```lumen!
---: |
  Remember a Memory — create one, or upsert onto `--key` when given; the Memory spelling of
  `put`/`create` (§2.A).
---cli.name: "remember"
---bdp.path: memory/remember
command remember(
    ---: The Memory's title (positional 0).
    ---cli.positional: 0
    title: string,

    ---: Upsert onto this id instead of creating (`--key`).
    ---cli.flag: --key
    key?:  Id,

    ---: The Markdown content (`--body`).
    ---cli.flag: --body
    body?: markdown
  )
  ---: The stored content, as a `MemoryView`; `bd show` gives the full envelope.
  -> MemoryView
```

Available as `bd memory remember` and top-level `remember`.

#### `recall`

Reads a Memory by id and returns its content (`title`, `status` and `body`), not the provenance envelope. Available as `bd memory recall` and top-level `recall`.

Recall a Memory by id — returns its content (`title`/`status`/`body`), not the provenance envelope; `bd show` (core `show`) is the full `rep<Memory>`. `bd memory recall` / top-level `recall`. (`memory/recall`.)

```lumen!
---: |
  Recall a Memory by id — returns its content (`title`/`status`/`body`), not the provenance
  envelope.
---cli.name: "recall"
---bdp.path: memory/recall
fn recall(
    ---: The Memory's id (positional 0).
    ---cli.positional: 0
    key: Id
  )
  ---: Its content as a `MemoryView`, without the provenance envelope.
  -> MemoryView
```

#### `forget`

Deletes a Memory by id: the Memory spelling of `delete`. It is idempotent on an existing Memory.

Forget a Memory by id — the Memory spelling of `delete`; returns the tombstone `Rev` ([[core.lumen#delete]]). Idempotent on an existing Memory. `bd memory forget` / top-level `forget`. (`memory/forget`.)

```lumen!
---: |
  Forget a Memory by id — the Memory spelling of `delete`; returns the tombstone `Rev`
  ([[core.lumen#delete]]).
---cli.name: "forget"
---bdp.path: memory/forget
idempotent command forget(
    ---: The Memory's id (positional 0).
    ---cli.positional: 0
    key: Id
  )
  ---: The tombstone `Rev` ([[core.lumen#delete]]).
  -> Rev
```

Available as `bd memory forget` and top-level `forget`.

#### `memories`

Lists Memories, optionally narrowed by `searchText`, as lean `MemorySummary` rows. Available as `bd memory memories` and top-level `memories`.

List Memories — the Memory spelling of `enumerate`, optionally narrowed by `searchText`; returns lean `MemorySummary` rows (`recall`/`bd show` for a given one). `bd memory memories` / top-level `memories`. (`memory/memories`.)

```lumen!
---: List Memories — the Memory spelling of `enumerate`, optionally narrowed by `searchText`.
---cli.name: "memories"
---bdp.path: memory/memories
fn memories(
    ---: Narrows the list (positional 0).
    ---cli.positional: 0
    searchText?: string
  )
  ---: The matching Memories, as `MemorySummary` rows.
  -> [ MemorySummary ]
```
