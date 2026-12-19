---
distribution: BDP Common Packages
status: draft
implementation: partial
extern.cli.mount: /
---

# issue — units of work and the dependency graph between them

The `issue` package models a unit of work (an **Issue**) and the dependency graph between issues, on the 0.2.3 resource model. Issues and their subtypes are beads. A **Dependency** is a first-class relationship, an edge resource rather than a set of refs, and the blocked facts are computed projections over the graph. §2 derives the command surface from the §1 model.

## How to read this file

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. Everything outside those fences is prose and is not extracted. Inside the fences, every attribute is a `---` line of YAML (donnabox/lumen#47): `---: text` is a description (Markdown), and `---key: value` (no space after `---`) carries keyed metadata such as CLI hints. When it extracts the fences, `scripts/lumen-md-extract.py` lowers them to the one-line `/// key: value` form the generators read. That lowered form is also committed, generated, at `specs/generated/packages/issue.lumen`, for anyone who generates from it.

Each declaration follows one layout: a heading naming it; a sentence or two of prose introducing it; its fence, which opens with the declaration's own short `---:` description and in which each field, parameter, union option and return clause carries its own `---:` description; then free-form prose. What a conforming service must do is stated separately, in the declaration's **Requirements** section: one heading per requirement, reading `[id] Title`, with the requirement's text below it. The id is the requirement's stable name; rewording the title or the text keeps it. A Requirements section under a section heading rather than a declaration applies to the declarations of that section. Each requirement names a single testable constraint.

## Design principles

The package is shaped by five principles:

1. **Model before commands.** §1 models Issue and Dependency completely. §2's commands are a thin surface over that model, never the reverse.
2. **Specific before general.** These are the *issue* commands. Generalising the parts that recur across packages is a later pass, not this file.
3. **Verbs lower to primitives; behaviour is an operation.** The generic create, show, list, update and delete verbs *are* the core primitives (§2.A). Only issue-specific behaviour is a declared operation (§2.B, §2.C).
4. **Compatibility by rendering.** The trained command names render over this model. Output format is the separate `--output-mode` option, never part of a command's meaning, so no signature here mentions it.
5. **Dependencies are edge resources.** `dep add` and `dep remove` create and delete a Dependency. The blocked facts are computed and revision-transparent.

## Shared types

### `text`

Free text: a nominal refinement of `string`.

```lumen!
---: Free text — a nominal string.
type text is string
```

## §1. The model

### §1.1 Issue: a unit of work

#### `Issue`

A unit of work. It holds its own work, lifecycle and lease state; its dependency edges, labels and comments are separate resources that it surfaces through computed projections.

Issue — a unit of work. `owner`/`assignee` are native human strings, deliberately NOT BDP refs (outside BDP attribution).

```lumen!
---: Issue — a unit of work.
type Issue is Bead {
  ---: The issue's one-line title; required, 1–255 characters.
  ---extern.cli.positional: 0
  ---jsonschema: { minLength: 1, maxLength: 255 }
  ---extern.cli.filters: [ { flag: "title", arm: "matches" }, { flag: "title-contains", arm: "matches" } ]
  title:    string,

  ---: A free, provider-configured status label such as `open` or `in_progress`.
  ---extern.cli.short: s
  ---extern.cli.default: open
  ---jsonschema: { minLength: 1 }
  ---extern.cli.filters: [ { flag: "status", short: "s", arm: "compare", op: "in" } ]
  status:   string,

  ---: 0 (P0, the highest) to 4; never absent, and 2 by default on the CLI.
  ---extern.cli.short: p
  ---extern.cli.default: 2
  ---extern.cli.filters: [ { flag: "priority", short: "p", arm: "compare", op: "eq" }, { flag: "priority-min", arm: "compare", op: "ge" }, { flag: "priority-max", arm: "compare", op: "le" } ]
  priority: integer { 0..4 },

  ---: The body of the issue.
  ---extern.cli.short: d
  ---extern.cli.filters: [ { flag: "desc-contains", arm: "matches" }, { flag: "empty-description", arm: "missing" } ]
  description?:        text,

  ---: What must be true for the issue to be done.
  ---extern.cli.flag: acceptance
  acceptanceCriteria?: text,

  ---: Design notes.
  design?:             text,

  ---: Free working notes.
  ---extern.cli.filters: [ { flag: "notes-contains", arm: "matches" } ]
  notes?:              text,

  ---: Who owns the issue, as a native human string, not a BDP ref.
  ---jsonschema: { maxLength: 255 }
  owner?:              string,

  ---: Who is working the issue, as a native human string, not a BDP ref.
  ---extern.cli.short: a
  ---jsonschema: { maxLength: 255 }
  ---extern.cli.filters: [ { flag: "assignee", short: "a", arm: "compare", op: "eq" }, { flag: "no-assignee", arm: "missing" } ]
  assignee?:           string,

  ---: The estimated effort in minutes.
  ---extern.cli.short: e
  ---extern.cli.flag: estimate
  estimatedMinutes?:   integer { min: 0 },

  ---: The specification this issue implements.
  ---extern.cli.flag: spec-id
  ---extern.cli.filters: [ { flag: "spec", arm: "compare", op: "eq" } ]
  specId?:             text,

  ---: A reference into an external tracker.
  ---extern.cli.flag: external-ref
  ---extern.cli.filters: [ { flag: "external-ref", arm: "compare", op: "eq" }, { flag: "external-contains", arm: "matches" } ]
  externalRef?:        string,

  ---: The adapter or system a cross-system import came through (native federation origin).
  sourceSystem?:       text,

  ---: When work started; set by `claimIssue`.
  startedAt?:   Timestamp,

  ---: When the issue closed; null while it is open. This is the canonical closed signal.
  ---extern.cli.filters: [ { flag: "closed-after", arm: "compare", op: "gt" }, { flag: "closed-before", arm: "compare", op: "lt" } ]
  closedAt?:    Timestamp,

  ---: Why the issue closed.
  closeReason?: text,

  ---: Hide the issue from ready work until this time.
  ---extern.cli.flag: defer
  ---extern.cli.filters: [ { flag: "defer-after", arm: "compare", op: "gt" }, { flag: "defer-before", arm: "compare", op: "lt" }, { flag: "deferred", arm: "has" } ]
  deferUntil?:  Timestamp,

  ---: When the issue is due.
  ---extern.cli.flag: due
  ---extern.cli.filters: [ { flag: "due-after", arm: "compare", op: "gt" }, { flag: "due-before", arm: "compare", op: "lt" } ]
  dueAt?:       Timestamp,

  ---: Marks a persistent context marker rather than a work item.
  ---extern.cli.filters: [ { flag: "pinned", arm: "compare", op: "eq" } ]
  pinned?: bool,

  ---: |
    Computed: the issue is the source of an open hard-blocking edge whose target (the blocker) is
    unclosed.
  computed isBlocked:      bool,

  ---: |
    Computed: how many such blockers there are.
  computed blockedByCount: integer,

  ---: |
    Computed: the `Label` annotations whose `target` is this issue.
  computed labels:       set<ref<Label>>,

  ---: |
    Computed: the `Comment` annotations whose `target` is this issue, ordered by `(createdAt, id)`.
  computed comments:     [ ref<Comment> ],

  ---: |
    Computed: the `Dependency` edges whose source is this issue.
  computed dependencies: [ ref<Dependency> ],

  ---: |
    Computed: the create actor, projected from provenance; never authored.
  computed createdBy: text,

  ---: |
    Computed: the current revision's `provenance.committedAt`, the last-write time; never authored.
  computed updatedAt: Timestamp,

  ---: |
    Read-only: the session that closed the issue.
  readonly closedBySession:  text,

  ---: |
    Read-only: the commit-ordered create sequence, for ephemeral-plane rows.
  readonly arrivalSeq:       integer,

  ---: |
    Read-only: when the current claim lease expires; absent when unclaimed.
  readonly leaseExpiresAt:   Timestamp,

  ---: |
    Read-only: the last heartbeat on the current claim.
  readonly heartbeatAt:      Timestamp,

  ---: |
    Read-only: the node that granted the current lease.
  readonly leaseGrantedNode: text,

  ---: |
    Read-only: how many times the issue has been compacted.
  readonly compactionLevel:  integer,

  ---: |
    Read-only: when the issue was last compacted.
  readonly compactedAt:      Timestamp,
}
```

- `status` — A free, provider-configured status label such as `open` or `in_progress`. It is not the canonical open/closed signal; `closedAt` is.
- `createdBy` — Computed: the create actor, projected from provenance (the sibling of `updatedAt`) for wire-shape parity with native `created_by`; never authored.
- `updatedAt` — Computed: the current revision's `provenance.committedAt` ([[core.lumen#Provenance]]), projected onto the body for wire-shape parity with native `updated_at`. The datum lives in provenance; this is a read-only derived view, never a stored or authored field (the same logic as `labels` and `comments`).
- `leaseExpiresAt` — Read-only: when the current claim lease expires; absent when unclaimed. Lease and heartbeat state is ephemeral and node-local.

**Computed versus read-only.** A `computed` field is *derived* and revision-transparent. A `readonly` field is service-stored state: callers cannot set it, but it is not revision-transparent. The reference backend proved the distinction: a lease is stored, not recomputed.

> **Open** — `labels` and `comments` project refs today. A leaner pass may project label values (`set<text>`) and the product's comment shape instead.

**The lifecycle.** The canonical closed signal is `closedAt` being set, not the free `status` string: an issue is open exactly when `closedAt` is null (and it is not deferred). The lifecycle verbs own the transitions, never a raw patch. `claimIssue` sets `status` and a lease (and `startedAt`); `closeIssue` and `reopenIssue` write the `closedAt` / `closeReason` / `closedBySession` bundle. `createdAt` lives on `Resource`, not here.

A closed issue therefore needs its close bundle: an issue whose `status` is `closed` must have `closedAt` set ([[#issue-closed-requires-closed-at]]). A write that would leave `closed` with no `closedAt` is refused, and `closeIssue` is the operation to use. A patch that writes `status` and `closedAt` together is accepted and closes the issue without `closeIssue`'s checks; that residual is accepted for 0.2.3, and closing it waits on making the bundle `readonly` (#744).

> **Todo** — route the generic `update` through a `stdlib` `updateResource` facade, so that `bd update --status <done>` delegates to the lifecycle verbs, together with the symmetric `createResource` (tracked for RC4).

**CLI hints.** These describe the issue's create and update flags. The edge and label flags are not CLI metadata: they follow from the model (a `Blocks` relationship has Issue endpoints; a `Label` targets an issue), so a client derives them (`docs/design/extern-cli-review.md`).

- `--blocks TARGET` — this issue blocks TARGET: a `Blocks` edge with source = TARGET (the blocked, dependent issue) and target = this issue (the blocker). Natively, TARGET depends on this issue.
- `--blocked-by TARGET` — this issue is blocked by TARGET: a `Blocks` edge with source = this issue (the blocked, dependent issue) and target = TARGET (the blocker). Native `bd dep add <this> <TARGET>`.
- `--deps TYPE:ID` — creates a dependency of the named concrete type; a bare `ID` defaults to `Blocks`.
- `--labels`/`-l` (on create) and `--add-label`/`--remove-label`/`--set-labels` (on update) are annotation sugar. They create or delete rev-neutral `stdlib` `Label` resources ([[stdlib.lumen#Label]]) targeting the issue; `labels` is the computed reverse-lookup projection (over `Label.target = this issue`), never a written Issue field.
- The complex create flows are designated operations (`extern.cli.create`), not flag sugar: `--parent` (a hierarchical child, with id derivation), `--graph` (a plan file) and `-f`/`--file` (one issue per `##` heading).

**Elided from the model.** Internal routing and hydration state never reaches the wire: `contentHash`, `rowVersion` (surfaced instead as the Resource `revision`), `sourceRepo`, `idPrefix`, `prefixOverride`, `wispPlaneOverride`, `originalSize` and `isLitePartial`.

##### Requirements

###### [issue-blocked-facts-computed] The blocked facts are computed and revision-transparent

The blocked facts (`isBlocked`, `blockedByCount`) are COMPUTED from the Dependency graph and are revision-transparent: reading or recomputing one never advances the Issue's revision, emits no change event, and never enters its content hash.

###### [issue-annotations-not-fields] Labels and comments are annotations, not fields

Labels and comments are rev-neutral annotation resources ([[stdlib.lumen#Annotation]]) that point AT an Issue; they are not fields of it. `labels` surfaces `stdlib` `Label` and `comments` surfaces `stdlib` `Comment`, each a reverse lookup on `target = this issue`.

###### [issue-closed-requires-closed-at] A closed issue requires `closedAt`

An `Issue` whose `status` is `closed` MUST have `closedAt` set. This is the literal `closed` status, as bd keys `closedAt` today: a custom status configured as done counts for close policy, but not here. A service that hosts the `issue` package enforces it on every write to an `Issue`, validating the representation the write would produce, as `patch` already must ([[core.lumen#patch]]). A write whose result breaks it faults `validation-failed` (400) and writes nothing. The problem's `detail` SHOULD name `closeIssue` as the operation to use. No other write is affected: a write is refused by this requirement only when its result has status `closed` and no `closedAt`.

### §1.1.1 Issue subtypes: the 13 native issue types

Each native issue type (the `type` discriminator) is a kind of Issue. The native flat row's type-specific columns distribute onto the subtype that uses them. Seven subtypes add no properties, four add fields, and `Epic` and `Milestone` add computed rollups only.

#### `Bug`

A defect.

```lumen!
---: Bug — a defect.
type Bug is Issue {}
```

#### `Feature`

A new capability.

```lumen!
---: Feature — a new capability.
type Feature is Issue {}
```

#### `Task`

A unit of work with no finer classification.

```lumen!
---: Task — a unit of work with no finer classification.
type Task is Issue {}
```

#### `Chore`

Maintenance or housekeeping work.

```lumen!
---: Chore — maintenance or housekeeping work.
type Chore is Issue {}
```

#### `Decision`

A decision record, often linked by `Supersedes` or `RelatesTo`.

```lumen!
---: Decision — a decision record (often linked by `Supersedes` / `RelatesTo`).
type Decision is Issue {}
```

#### `Spike`

A timeboxed investigation to reduce uncertainty.

```lumen!
---: Spike — a timeboxed investigation to reduce uncertainty.
type Spike is Issue {}
```

#### `Story`

A user story: a feature from the user's perspective.

```lumen!
---: |
  Story — a user story: a feature from the user's perspective.
type Story is Issue {}
```

#### `Epic`

A parent that aggregates child issues. Its rollups are computed over the `ParentChild` edges, not stored columns.

```lumen!
---: |
  Epic — a parent that aggregates child issues. Its rollups are COMPUTED over the `ParentChild`
  edges, not stored columns.
type Epic is Issue {
  ---: |
    Computed: how many children the epic has.
  computed totalChildren:  integer,

  ---: |
    Computed: how many of them are closed.
  computed closedChildren: integer,

  ---: |
    Computed: every child is closed.
  computed closeable:      bool,
}
```

#### `Milestone`

Marks the completion of a set of related issues and holds no work of its own. Its completion is computed over the issues that target it.

Milestone — marks completion of a set of related issues; holds no work of its own. Its completion is COMPUTED over the issues that target it.

```lumen!
---: Milestone — marks completion of a set of related issues; holds no work of its own.
type Milestone is Issue {
  ---: |
    Computed: every issue that targets the milestone is closed.
  computed closeable: bool,
}
```

#### `Message`

An inter-agent message. It carries a sender and lives on the ephemeral (wisp) plane (§1.1.2).

```lumen!
---: |
  Message — an inter-agent message. Carries a sender; lives on the ephemeral (wisp) plane (see
  §1.1.2).
---bdp.storageClass: ephemeral
---bdp.cutCandidate: true
type Message is Issue {
  ---: The native sender string, not a ref.
  sender?: text,
}
```

> **Open** — `Message` is marked `bdp.cutCandidate`: old-fleet inter-agent chatter, a vestige of a retired fleet, under review for removal.

#### `Molecule`

A swarm, patrol or work coordination unit; `advanceMolecule` (§2.B) steps it.

```lumen!
---: Molecule — a swarm/patrol/work coordination unit; `advanceMolecule` (§2.B) steps it.
---bdp.cutCandidate: true
type Molecule is Issue {
  ---: |
    The coordination kind: `swarm`, `patrol` or `work` (empty means `work`).
  molType?:    MolType,

  ---: |
    The assignment model: `mutex` or `open_competition` (empty means `mutex`).
  workType?:   WorkType,

  ---: Marks a read-only template molecule.
  isTemplate?: bool,

  ---: |
    The compound lineage: the constituent protos.
  bondedFrom?: [ BondRef ],
}
```

> **Open** — `Molecule` is marked `bdp.cutCandidate`: old-fleet swarm and patrol coordination, under review for removal.

#### `Gate`

An asynchronous coordination primitive: it waits on a condition and then clears.

```lumen!
---: |
  Gate — an async coordination primitive: it waits on a condition and clears.
---bdp.cutCandidate: [sourceFormula, sourceLocation, waiters]
type Gate is Issue {
  ---: |
    The condition type: `gh:run`, `gh:pr`, `timer`, `human` or `mail`.
  awaitType?:      text,

  ---: The condition's identifier, such as a run id or a PR number.
  awaitId?:        text,

  ---: The longest wait before escalation.
  timeout?:        Duration,

  ---: Mail addresses notified when the gate clears.
  waiters?:        [ text ],

  ---: The formula where the step was defined (its cooking origin).
  sourceFormula?:  text,

  ---: The path within that formula, such as `steps[0]`.
  sourceLocation?: text,
}
```

> **Open** — `sourceFormula` and `sourceLocation` (the formula language is retired) and `waiters` (fleet mail) are candidates for removal; the `await*` core stays.

#### `Event`

An operational state change, append-only. It lives on the ephemeral (wisp) plane (§1.1.2).

```lumen!
---: Event — an operational state change (append-only); lives on the ephemeral (wisp) plane.
---bdp.storageClass: ephemeral
---bdp.cutCandidate: true
type Event is Issue {
  ---: The namespaced kind, such as `patrol.muted` or `agent.started`.
  eventKind?: text,

  ---: The entity URI that caused the event.
  actor?:     text,

  ---: The entity URI or issue id affected.
  target?:    text,

  ---: Event-specific JSON.
  payload?:   text,
}
```

> **Open** — `Event` is marked `bdp.cutCandidate`: old-fleet operational chatter, under review for removal.

**Supporting types for the subtype fields.** `Molecule` uses the next three.

#### `MolType`

A molecule's coordination kind.

```lumen!
---: MolType — molecule coordination kind.
type MolType is "swarm" | "patrol" | "work"
```

#### `WorkType`

A molecule's assignment model.

```lumen!
---: WorkType — assignment model.
type WorkType is "mutex" | "open_competition"
```

#### `BondRef`

A reference to a constituent proto in a compound molecule's lineage.

```lumen!
---: BondRef — a reference to a constituent proto in a compound molecule's lineage.
type BondRef is ref<Issue>
```

### §1.1.2 Storage class: a wisp is ephemeral

`storageClass` lives on `Resource` (`versioned`, `unversioned` or `ephemeral`). The native model routes liveness and operational chatter (heartbeats, pings, and patrol, GC, recovery, error and escalation reports) onto the ephemeral (wisp) plane through a per-row flag, and that chatter surfaces as `Message` and `Event`.

Conceptually, `Message` and `Event` *are* ephemeral, but that cannot be pinned in the language. `storageClass` is a Resource-level concern, not a property in the bead's properties bag, so a type-level pin would have to be modelled as a metadata property. That is a genuine limitation of the "BDP on top, user data in a nested value" model.

> **Open** — as a placeholder until a systemic fix, a type pins its plane with a reserved metadata property, `bdp.storageClass`, in the metadata bag: `Message` and `Event` carry `bdp.storageClass = "ephemeral"`. This records the intent in the model without a language change. A systemic in-language storage-class modifier replaces it later.

### §1.1.3 Annotations: labels and comments come from `stdlib`

The as-built `IssueLabel` and `IssueComment` are retired. Labels and comments are the generic `stdlib` annotation types, `Label` and `Comment` over `Annotation` ([[stdlib.lumen#Annotation]]), which target *any* resource through a soft `target: ref<resource>`. An issue's annotations are those whose `target` is the issue, and §1.1's computed `labels` and `comments` are the reverse-lookup projections over `target`.

What carried over in the unification:

- `IssueLabel` (`issue`, `name`) became `stdlib` `Label` (`target`, `name`). The per-issue key generalises to a per-target key, which 0.2.3 enforces with a package-layer upsert guard ([[stdlib.lumen#Label]]).
- `IssueComment`'s writable `author?` became `stdlib` `Comment`'s computed `author`. The creating actor is projected from provenance, not a write input, matching the reference implementation (no author parameter) and mirroring this package's own computed `createdBy`.
- `stdlib` `Comment` also gains optional threading (`inReplyTo`). The issue's flat `comments` projection ignores it and orders by `(createdAt, id)`.

Both stay rev-neutral to the issue: writing one never advances the issue's revision.

### §1.2 Dependency: the relationship, as an edge resource

#### `Dependency`

A relationship from an Issue, carried as a first-class edge resource with its own identity, revision history and provenance. It is abstract: only the concrete subtypes below are instantiated.

Dependency — a relationship FROM an Issue, carried as a first-class edge resource. It has its own identity, revision history and provenance; `createdBy`/`threadId` are ordinary body properties, not a second-class metadata bag. `unique` keys the edge by its natural key `(source, target)` — at most ONE Dependency between a given pair, regardless of type; its id derives deterministically from that pair, and `type` is a non-key attribute of that single edge.

```lumen!
---: Dependency — a relationship FROM an Issue, carried as a first-class edge resource.
abstract type Dependency is unique rel<Issue, resource> {
  ---: |
    Computed: the create actor, projected from provenance (as `Issue.createdBy`); never authored.
  computed createdBy: text,

  ---: The conversation grouping carried from the native row (authored).
  threadId?:  text,
}
```

`createdBy` and `threadId` are ordinary body properties, not a second-class metadata bag.

**One edge per pair.** `unique` keys the edge by its natural key `(source, target)`: there is at most ONE Dependency between a given pair, whatever its type. Its id derives deterministically from that pair, and `type` is a non-key attribute of that single edge. There is no in-place retype; changing a type is remove and re-add.

##### Requirements

###### [dependency-endpoint-revisions] An edge never touches its endpoints' revisions

Creating a Dependency, changing its type (remove + re-add) or deleting it does NOT touch its endpoints' revisions; the edge carries its own identity and history.

###### [dependency-delete-tombstone] Deleting an edge leaves a tombstone

Deleting a Dependency is a tombstone (a terminal revision), not an erasure.

###### [dependency-default-dangle] Other edges survive a retired endpoint

Outside the `ReadyAffecting` subtree, a `Dependency` keeps the default `dangle`: an attribution or pointer edge (`AuthoredBy`, `CausedBy`, …) survives a retired endpoint and resolves to its tombstone.

### §1.3 Readiness capabilities as abstract types

"Affects ready work" and "hard-blocking" are capabilities that *nest* (hard-blocking ⊂ ready-affecting), so each is an intermediate abstract type and a capability check is a type-path *prefix* test:

- ready-affecting? → `dependency/ready-affecting/*`
- hard-blocking? → `dependency/ready-affecting/hard-blocking/*`

Both ready-affecting endpoints are Issues, so the subtree narrows to Issue→Issue.

**Acyclicity cuts across the hierarchy; it is not a prefix.** The enforced-acyclic set is { `Blocks`, `ConditionalBlocks`, `ParentChild` }:

- `WaitsFor` is hard-blocking, but a *mutual* wait is legitimate fanout-gate semantics, not a deadlock, so it is not acyclic.
- `ParentChild` is acyclic but not hard-blocking.

So `acyclic` sits on neither `ReadyAffecting` nor `HardBlocking`; it is stated per concrete type. This is the genuine cross-cutting-capability case: a marker that does not fit the single-inheritance path, unlike the nesting ones above. Under the `acyclic` rule the keyword restipulates the rel (`acyclic rel<Issue, Issue>`); `unique` is inherited from `Dependency`, and the restipulation keeps it.

#### `ReadyAffecting`

An edge that affects an issue's ready-work status; both endpoints are Issues. It is abstract, and not acyclic as a whole, because `WaitsFor` permits mutual waits.

ReadyAffecting — an edge that affects an issue's ready-work status; both endpoints are Issues. Abstract. NOT acyclic as a whole (`WaitsFor` permits mutual waits — see §1.3).

```lumen!
---: ReadyAffecting — an edge that affects an issue's ready-work status; both endpoints are Issues.
---referential-integrity: cascade
abstract type ReadyAffecting is Dependency rel<Issue, Issue> {}
```

It carries `referential-integrity: cascade` ([[core.lumen#rel]]), inherited by `HardBlocking`, `Blocks`, `ConditionalBlocks`, `WaitsFor` and `ParentChild`. The rest of the `Dependency` tree keeps the default `dangle`.

> **Open** — whether a refinement may narrow a parent rel's endpoints is a Lumen question. The intent is the conformance list `is Dependency rel<Issue, Issue>`.

##### Requirements

###### [ready-affecting-cascade] The ready-affecting graph does not outlive its issues

The ready-affecting Issue→Issue dependency graph does not outlive its issues: deleting an endpoint reaps these edges (or, without `cascade`, restricts the delete with `referential-integrity`).

###### [ready-affecting-narrows] Ready-affecting edges are Issue→Issue

`ReadyAffecting` narrows the parent target from `resource` to `Issue`.

#### `HardBlocking`

A hard dependency (⊂ ready-affecting): while the target is unclosed, the source is blocked (not ready) and the target is its blocker. It is abstract, and not acyclic as a whole, because its member `WaitsFor` permits mutual waits.

HardBlocking — a hard dependency (⊂ ready-affecting): an open edge where the SOURCE depends on the TARGET — while the target is unclosed the source is blocked (not ready), and the target is the blocker. Abstract. NOT acyclic as a whole — `WaitsFor` is a member and permits mutual waits.

```lumen!
---: HardBlocking — a hard dependency (⊂ ready-affecting).
abstract type HardBlocking is ReadyAffecting {}
```

#### `Blocks`

The default hard dependency: the source depends on the target. `a Blocks b` means a is blocked and b is the blocker; a is not ready until b closes.

Blocks — the default hard dependency: the SOURCE depends on the TARGET. `a Blocks b` ⇒ a is blocked, b is the blocker; a is not ready until b closes, and closing b unblocks a. Matches native `bd dep add <source> <target>` — source = the blocked/dependent issue (`issue_id`), target = what it depends on (`depends_on_id`). The default dependency type. ACYCLIC (a cycle is a deadlock).

```lumen!
---: |
  Blocks — the default hard dependency: the SOURCE depends on the TARGET.
type Blocks is HardBlocking, acyclic rel<Issue, Issue> {}
```

It matches native `bd dep add <source> <target>`: the source is the blocked, dependent issue (`issue_id`), and the target is what it depends on (`depends_on_id`). It is acyclic, because a cycle is a deadlock.

##### Requirements

###### [blocks-acyclic] `Blocks` is acyclic and stays unique

`acyclic` restipulates `rel<Issue, Issue>`; `unique` is inherited and preserved.

#### `ConditionalBlocks`

A conditional block: "B runs only if A fails". It is acyclic.

```lumen!
---: ConditionalBlocks — "B runs only if A fails"; a conditional block. ACYCLIC.
type ConditionalBlocks is HardBlocking, acyclic rel<Issue, Issue> {}
```

#### `WaitsFor`

A fanout gate: wait for dynamically discovered children. It is not acyclic, because a mutual wait is legitimate gate semantics, not a deadlock.

WaitsFor — a fanout gate: wait for dynamically-discovered children. NOT acyclic — a mutual wait is legitimate gate semantics, not a deadlock.

```lumen!
---: |
  WaitsFor — a fanout gate: wait for dynamically-discovered children.
type WaitsFor is HardBlocking {}
```

#### `ParentChild`

Hierarchy: `source` is the parent of `target`. It is ready-affecting and structural but not hard-blocking, and the hierarchy is acyclic.

ParentChild — hierarchy: `source` is the parent of `target`. Ready-affecting and structural, NOT hard-blocking; the hierarchy is ACYCLIC.

```lumen!
---: |
  ParentChild — hierarchy: `source` is the parent of `target`.
type ParentChild is ReadyAffecting, acyclic rel<Issue, Issue> {}
```

##### Requirements

###### [parent-child-acyclic] `ParentChild` is acyclic

`acyclic` restipulates `rel<Issue, Issue>`.

### §1.4 The remaining dependency types

These are plain edges, and their target stays `resource`. None affects ready work, and several point at non-Issue resources (see [[#dependency-target-resource]]).

#### `Related`

A generic relation between two issues.

```lumen!
---: Related — a generic relation between two issues.
type Related is Dependency {}
```

#### `DiscoveredFrom`

This issue was discovered while working the target.

```lumen!
---: DiscoveredFrom — this issue was discovered while working the target.
type DiscoveredFrom is Dependency {}
```

#### `RepliesTo`

Conversation threading: a reply to the target.

```lumen!
---: |
  RepliesTo — conversation threading: a reply to the target.
type RepliesTo is Dependency {}
```

#### `RelatesTo`

A loose knowledge-graph edge.

```lumen!
---: RelatesTo — a loose knowledge-graph edge.
type RelatesTo is Dependency {}
```

#### `Duplicates`

A deduplication link: this issue duplicates the target.

```lumen!
---: |
  Duplicates — a deduplication link: this issue duplicates the target.
type Duplicates is Dependency {}
```

#### `Supersedes`

A replacement link: the target is superseded by this issue. It is not a version relation.

```lumen!
---: |
  Supersedes — a replacement link: the target is superseded by this issue. NOT a version relation.
type Supersedes is Dependency {}
```

#### `AuthoredBy`

The creator relationship; the target is a principal, not an Issue.

```lumen!
---: AuthoredBy — creator relationship; target is a principal, not an Issue.
type AuthoredBy is Dependency {}
```

#### `AssignedTo`

The assignment relationship; the target is a principal.

```lumen!
---: AssignedTo — assignment relationship; target is a principal.
type AssignedTo is Dependency {}
```

#### `ApprovedBy`

The approval relationship; the target is a principal.

```lumen!
---: ApprovedBy — approval relationship; target is a principal.
type ApprovedBy is Dependency {}
```

#### `Attests`

Skill attestation: the source attests that the target has a skill. The target is a skill or claim.

```lumen!
---: Attests — skill attestation ("source attests target has a skill"); target is a skill/claim.
type Attests is Dependency {}
```

#### `Tracks`

A convoy-to-issue tracking edge; non-blocking.

```lumen!
---: Tracks — a convoy→issue tracking edge; non-blocking.
type Tracks is Dependency {}
```

#### `Until`

Active until the target closes, for example muted until an issue resolves.

```lumen!
---: Until — active until the target closes (e.g. muted until an issue resolves).
type Until is Dependency {}
```

#### `CausedBy`

Triggered by the target, as an audit trail; the target is often an event.

```lumen!
---: CausedBy — triggered by the target (audit trail); target is often an event.
type CausedBy is Dependency {}
```

#### `Validates`

A validation relationship.

```lumen!
---: Validates — a validation relationship.
type Validates is Dependency {}
```

#### `DelegatedFrom`

Work delegated from the target (a parent or principal); completion cascades up.

```lumen!
---: DelegatedFrom — work delegated from the target (a parent/principal); completion cascades up.
type DelegatedFrom is Dependency {}
```

### Requirements

#### [issue-no-edge-fields] An issue holds no dependency edges as fields

An Issue holds NO dependency edges as fields. A dependency is a `Dependency` relationship resource (§1.2).

#### [dependency-target-resource] A dependency may point at any resource

The parent target is `resource`, not `Issue`. Most edges point at Issues, but the attribution edges point at a principal (`AuthoredBy`, `AssignedTo`, `ApprovedBy`, `DelegatedFrom`), `Attests` at a skill or claim, and `CausedBy` at the triggering event. Only the homogeneous Issue→Issue subset (`ReadyAffecting` and below) narrows the target, and only a homogeneous graph can be `acyclic`.

## §2. The command surface, derived from §1

There are three tiers. §2.A is the generic verbs, which *are* core primitives and are not redefined here. §2.B is issue behaviour. §2.C is the dependency graph. Queries are `fn` (safe); batches are `command`. Full argument lists are folded from the callable catalog (`specs/types/issue/callables.md`); the signatures below model the shape with representative parameters, not every field.

### §2.A Generic verbs → core primitives

The package *renders* the trained names, and each lowers to the primitive beside it. A generic verb gains no issue-specific behaviour; behaviour lives in §2.B and §2.C.

| Verb | Lowers to |
|---|---|
| `create` | `create(Issue)` |
| `show` | `show(ref<Issue>)` |
| `list` | `enumerate(where: is Issue ∧ where?)` |
| `update` | `patch(ref<Issue>, …)` |
| `delete` | `delete(ref<Issue>)` |
| `get-many` | batch `show` / `enumerate` |
| `count` | `list(Issue, where?)`, counted |
| `query` | `list(Issue, where)` |

The batch forms (create-many, close-many, batch-apply, delete-many, get-many) are the generic batch primitives applied to Issue. They render per this table and are not issue behaviour.

### §2.0 The error model

A **primitive** returns its value or faults with a `Problem`, the universal fault channel (not-found, conflict, precondition), out of band. It declares no `E` and is not cancellable.

An **operation** (a `call` callable) settles as `Outcome<T, E> = Result<T, E> | fault | canceled`. So a command with its own domain "no" declares `Result<T, E>`: `T` is the resulting `rep<Issue>`, and `E` is that operation's *domain* refusals: business rules only, while not-found and malformed input stay `Problem`s.

Safe queries (`fn`) read or fault. A `fn` may also declare `Result<T, E>` for a read with a domain "no"; no read below carries a domain refusal today, so they stay plain `fn`. `Result`, `rep` and `Problem` are core types.

Each arm of an error type is described inside its fence, and each operation's **Returns** lists the arms it can refuse with.

#### `ClaimError`

The domain refusals of `claimIssue`.

```lumen!
---: Domain refusals of `claimIssue`.
type ClaimError is union {
  ---: Already claimed by another worker.
  alreadyClaimed
  ---: The issue is closed.
  closed
}
```

#### `ClaimNextError`

The domain refusal of `claimNextIssue`.

```lumen!
---: Domain refusal of `claimNextIssue`.
type ClaimNextError is union {
  ---: No issue is ready to claim.
  noneReady
}
```

#### `ReleaseError`

The domain refusals of `releaseIssue`.

```lumen!
---: Domain refusals of `releaseIssue`.
type ReleaseError is union {
  ---: The issue is not claimed.
  notClaimed
  ---: The caller is not the current owner.
  notOwner
}
```

#### `HeartbeatError`

The domain refusals of `heartbeatIssue`.

```lumen!
---: Domain refusals of `heartbeatIssue`.
type HeartbeatError is union {
  ---: The issue is not claimed.
  notClaimed
  ---: The caller is not the current owner.
  notOwner
  ---: The claim lease has expired.
  leaseExpired
}
```

#### `CloseError`

The domain refusals of `closeIssue`.

Domain refusals of `closeIssue`. `notClosable` carries the count of open children (or live blockers) that blocked the close when `force` was not set.

```lumen!
---: Domain refusals of `closeIssue`.
type CloseError is union {
  ---: The issue is already closed.
  alreadyClosed
  ---: |
    The issue has open children or a live blocker and `force` was not set; `openChildren` is how
    many blocked the close.
  notClosable { openChildren: integer }
}
```

`notClosable` carries the count of open children (or live blockers) that blocked the close when `force` was not set.

#### `ReopenError`

The domain refusal of `reopenIssue`.

```lumen!
---: Domain refusal of `reopenIssue`.
type ReopenError is union {
  ---: The issue is not closed.
  notClosed
}
```

#### `AdvanceError`

The domain refusals of `advanceMolecule`.

```lumen!
---: Domain refusals of `advanceMolecule`.
type AdvanceError is union {
  ---: The issue is not a molecule.
  notAMolecule
  ---: There is no next step.
  noNextStep
  ---: The step's gate is unmet.
  gateUnmet
}
```

#### `CasError`

The domain refusal of `compareAndSetMetadata`, under optimistic concurrency.

```lumen!
---: Domain refusal of `compareAndSetMetadata` (optimistic concurrency).
type CasError is union {
  ---: The expected value did not match the current one.
  expectationMismatch
}
```

#### `DepAddError`

The domain refusals of `addDependency`.

```lumen!
---: Domain refusals of `addDependency`.
type DepAddError is union {
  ---: The edge would create a cycle in an acyclic graph.
  wouldCycle    { source: ref<Issue>, blocker: ref<Issue>, blockerIsAncestor: bool }
  ---: A Dependency already exists between this pair.
  alreadyExists { existingType: PathString, requestedType: PathString }
}
```

- `wouldCycle` — The edge would create a cycle in an acyclic graph. Carries the thin cycle context — the dependent, the blocker, and whether the blocker is already an ancestor; full cycle PATHS are a separate read ([[issue.lumen#listDependencyCycles]]).
- `alreadyExists` — A Dependency already exists between this pair — one edge per pair (`unique` on `(source, target)`, [[issue.lumen#Dependency]]). Carries the existing and requested concrete types; change a type by remove + re-add.

`wouldCycle` carries only the thin cycle context; full cycle paths are a separate read ([[issue.lumen#listDependencyCycles]]). `alreadyExists` enforces one edge per pair ([[issue.lumen#Dependency]]).

### §2.B Issue operations

**CLI mount.** This package mounts at the `bd` root (`extern.cli.mount: /`, in this file's front matter), so its operations render as `bd ready`, `bd close` and `bd dep add`, not `bd issue …`.

Each operation carries a structured `extern.cli.name` (its command). Where a parameter is positional, has a short form or a renamed flag, it carries a per-parameter `extern.cli.*` hint; an un-hinted parameter renders as `--<name>`.

#### `listReadyWork`

The claimable frontier: issues that are open (`closedAt` null), unblocked, not deferred, and not already claimed or in progress. `bd ready`.

Ready work — the CLAIMABLE FRONTIER: issues that are open (closedAt null), unblocked, not deferred, AND not already claimed / in_progress. (Native excludes active claims — ready means claimable.) (`issue/ready`.)

```lumen!
---: |
  Ready work — the CLAIMABLE FRONTIER: issues that are open (closedAt null), unblocked, not
  deferred.
---extern.cli.name: "ready"
---bdp.path: issue/ready
fn listReadyWork(
    ---: Only issues of this type.
    ---extern.cli.flag: type
    type?:        PathString,

    ---: Leave out issues of this type.
    ---extern.cli.flag: exclude-type
    excludeType?: PathString,

    ---: Only issues assigned to this person.
    ---extern.cli.short: a
    assignee?:    string,

    ---: At most this many.
    ---extern.cli.short: n
    limit?:       integer
  )
  ---: The ready issues.
  -> [ rep<Issue> ]
```

Native excludes active claims: ready means claimable.

#### `countReadyWork`

How many issues are ready: the size of the claimable frontier (see `listReadyWork`). `bd ready-count`.

```lumen!
---: Count of ready work (the claimable frontier; see `listReadyWork`). (`issue/ready-count`.)
---extern.cli.name: "ready-count"
---bdp.path: issue/ready-count
fn countReadyWork(
    ---: Only count issues of this type.
    type?: PathString,

    ---: Leave out issues of this type.
    excludeType?: PathString
  )
  ---: The count.
  -> integer
```

#### `listBlockedIssues`

Open issues with at least one open blocker. `bd blocked`.

```lumen!
---: Blocked issues — open issues with at least one open blocker. (`issue/blocked`.)
---extern.cli.name: "blocked"
---bdp.path: issue/blocked
fn listBlockedIssues(
    ---: Only issues of this type.
    ---extern.cli.flag: type
    type?:  PathString,

    ---: At most this many.
    ---extern.cli.short: n
    limit?: integer
  )
  ---: The blocked issues.
  -> [ rep<Issue> ]
```

#### `getContext`

Work-shaping context for an actor: the standard "what should I do" projection. `bd context`.

```lumen!
---: |
  Work-shaping context for an actor — the standard "what should I do" projection. (`issue/context`.)
---extern.cli.name: "context"
---bdp.path: issue/context
fn getContext(
    ---: The actor to shape the context for.
    ---extern.cli.short: a
    assignee?: string
  )
  ---: The context, as an open representation.
  -> rep<any>
```

#### `getStats`

Aggregate issue statistics. `bd stats`.

```lumen!
---: Aggregate issue statistics. (`issue/stats`.)
---extern.cli.name: "stats"
---bdp.path: issue/stats
fn getStats()
---: The statistics, as an open representation.
-> rep<any>
```

#### `claimIssue`

Claims an issue for the acting principal. `bd claim`.

```lumen!
---: |
  Claim an issue for the acting principal (the actor rides in provenance, never a parameter).
  (`issue/claim`.)
---extern.cli.name: "claim"
---bdp.path: issue/claim
command claimIssue(
    ---: The issue to claim.
    ---extern.cli.positional: 0
    issue: ref<Issue>
  )
  ---: The claimed issue.
  -> Result<rep<Issue>, ClaimError>
```

The actor rides in provenance and is never a parameter.

#### `claimNextIssue`

Claims the next ready issue for the acting principal. `bd claim-next`.

```lumen!
---: Claim the next ready issue for the acting principal. (`issue/claim-next`.)
---extern.cli.name: "claim-next"
---bdp.path: issue/claim-next
command claimNextIssue(
    ---: Only claim an issue of this type.
    ---extern.cli.flag: type
    type?: PathString
  )
  ---: The claimed issue.
  -> Result<rep<Issue>, ClaimNextError>
```

#### `releaseIssue`

Releases a claimed issue. `bd unclaim`.

```lumen!
---: Release a claimed issue. (`issue/unclaim`.)
---extern.cli.name: "unclaim"
---bdp.path: issue/unclaim
command releaseIssue(
    ---: The issue to release.
    ---extern.cli.positional: 0
    issue: ref<Issue>,

    ---: Release only if this is the current assignee.
    ---extern.cli.flag: if-assignee
    ifAssignee?: string
  )
  ---: The released issue.
  -> Result<rep<Issue>, ReleaseError>
```

#### `heartbeatIssue`

Refreshes the lease on a claimed issue. `bd heartbeat`.

```lumen!
---: Refresh the lease/fence on a claimed issue. (`issue/heartbeat`.)
---extern.cli.name: "heartbeat"
---bdp.path: issue/heartbeat
command heartbeatIssue(
    ---: The claimed issue.
    ---extern.cli.positional: 0
    issue: ref<Issue>
  )
  ---: The issue, with its lease extended.
  -> Result<rep<Issue>, HeartbeatError>
```

#### `closeIssue`

Closes an issue, recording a reason. `bd close`.

```lumen!
---: Close an issue, recording a reason. (`issue/close`.)
---extern.cli.name: "close"
---bdp.path: issue/close
command closeIssue(
    ---: The issue to close.
    ---extern.cli.positional: 0
    issue:        ref<Issue>,

    ---: Why it is closing.
    ---extern.cli.short: r
    ---extern.cli.flag: reason
    closeReason?: text,
    ---extern.cli.flag: force
    ---: Close even when the issue has open children or live blockers — the policy override.
    force:       bool = false
  )
  ---: The closed issue.
  -> Result<rep<Issue>, CloseError>
```

- `force` — Close even when the issue has open children or live blockers — the policy override; without it such a close refuses `not-closable`.

#### `reopenIssue`

Reopens a closed issue, recording a reason. `bd reopen`.

```lumen!
---: Reopen a closed issue, recording a reason. (`issue/reopen`.)
---extern.cli.name: "reopen"
---bdp.path: issue/reopen
command reopenIssue(
    ---: The issue to reopen.
    ---extern.cli.positional: 0
    issue:   ref<Issue>,

    ---: Why it is reopening.
    ---extern.cli.short: r
    ---extern.cli.flag: reason
    reason?: text
  )
  ---: The reopened issue.
  -> Result<rep<Issue>, ReopenError>
```

#### `advanceMolecule`

Advances a molecule or workflow step on an issue. `bd advance`.

```lumen!
---: Advance a molecule/workflow step on an issue. (`issue/advance`.)
---extern.cli.name: "advance"
---bdp.path: issue/advance
command advanceMolecule(
    ---: The molecule to advance.
    ---extern.cli.positional: 0
    issue: ref<Issue>
  )
  ---: The molecule, one step on.
  -> Result<rep<Issue>, AdvanceError>
```

#### `deferIssue`

Defers an issue out of ready work until a time, or indefinitely. `bd defer <id>`.

Defer an issue out of ready work until a time (or indefinitely) — a lifecycle verb that sets `deferUntil`; `bd defer <id>`. (`issue/defer`.)

```lumen!
---: |
  Defer an issue out of ready work until a time (or indefinitely) — a lifecycle verb that sets
  `deferUntil`.
---extern.cli.name: "defer"
---bdp.path: issue/defer
command deferIssue(
    ---: The issue to defer.
    ---extern.cli.positional: 0
    issue:  ref<Issue>,

    ---: When it returns to ready work; omit it to defer indefinitely.
    ---extern.cli.positional: 1
    until?: Timestamp
  )
  ---: The deferred issue.
  -> rep<Issue>
```

It is a lifecycle verb that sets `deferUntil`.

#### `reclaimIssues`

Reclaims issues whose lease has expired. `bd reclaim`.

```lumen!
---: Reclaim issues whose lease has expired. (`issue/reclaim`.)
---extern.cli.name: "reclaim"
---bdp.path: issue/reclaim
command reclaimIssues(
    ---: Only reclaim issues matching this filter.
    where?: Filter
  )
  ---: The reclaimed issues.
  -> [ rep<Issue> ]
```

#### `addComment`

Adds a comment: writes a `stdlib` `Comment` annotation ([[stdlib.lumen#Comment]]) targeting the issue, rev-neutrally. `bd comment <id> <text>`.

Add a comment — writes a stdlib `Comment` annotation ([[stdlib.lumen#Comment]]) targeting the issue (rev-neutral); `author` is projected from provenance, not a parameter. `bd comment <id> <text>` (or read the text from `-f FILE`). (`issue/comment`.)

```lumen!
---: |
  Add a comment — writes a stdlib `Comment` annotation ([[stdlib.lumen#Comment]]) targeting the
  issue (rev-neutral).
---extern.cli.name: "comment"
---bdp.path: issue/comment
command addComment(
    ---: The issue to comment on.
    ---extern.cli.positional: 0
    issue: ref<Issue>,

    ---: The comment text (or read it from `-f FILE`).
    ---extern.cli.positional: 1
    body:  text
  )
  ---: The new comment.
  -> rep<Comment>
```

`author` is projected from provenance, not a parameter.

> **Open** — move `addComment` (and the `--labels` / `--add-label` sugar) to the `stdlib` package, beside the `Label` and `Comment` types it already owns. That is cross-package and shares `stdlib` with #572, so it is sequenced after #572 lands.

#### `compareAndSetMetadata`

Sets a metadata value only if it still holds the expected value (optimistic concurrency). `bd metadata compare-and-set`.

```lumen!
---: |
  Compare-and-set a metadata value under optimistic concurrency. (`issue/metadata/compare-and-set`.)
---extern.cli.name: "metadata compare-and-set"
---bdp.path: issue/metadata/compare-and-set
command compareAndSetMetadata(
    ---: The issue whose metadata to set.
    issue: ref<Issue>,

    ---: The metadata key.
    key: string,

    ---: The value the caller expects the key to hold now; absent means the key is unset.
    expected?: any,

    ---: The new value.
    value: any
  )
  ---: The updated issue.
  -> Result<rep<Issue>, CasError>
```

#### `sweepIssues`

Sweeps closed or stale issues: the purge and prune batch, which differ only in tier defaults. `bd purge` (alias `prune`).

```lumen!
---: |
  Sweep closed/stale issues — the prune/purge batch (differs only in tier defaults). (`issue/purge`,
  `issue/prune`.)
---
extern.cli.name: "purge"
extern.cli.aliases: [/prune]
bdp.path: issue/sweepIssues
---
command sweepIssues(
    ---: Which tier to sweep.
    tier?: string,

    ---: Report what would be swept without sweeping it.
    dryRun?: bool
  )
  ---: An `ImportReport` of what was swept.
  -> ImportReport
```

### §2.C The dependency graph

#### `addDependency`

Adds a dependency edge: creates a `Dependency` resource (by default a `Blocks`) with fail-if-exists semantics. `bd dep add <source> <target>`.

Add a dependency edge — CREATES a Dependency resource (default concrete type `Blocks`) with create-semantics (fail-if-exists). `source` = the dependent/blocked issue, `target` = what it depends on (the blocker); `bd dep add <source> <target>`. A re-add of an EXISTING pair REFUSES — one edge per pair ([[issue.lumen#Dependency]]) — faulting `DepAddError.alreadyExists` (409) with the existing and requested types; it is NOT an upsert. Change an edge's type by remove + re-add (native `bd`'s flow). (`issue/dep/add`.)

```lumen!
---: |
  Add a dependency edge — creates a Dependency resource (default type `Blocks`); fails if one
  exists.
---extern.cli.name: "dep add"
---bdp.path: issue/dep/add
command addDependency(
    ---: The dependent, blocked issue.
    ---extern.cli.positional: 0
    source:     ref<Issue>,

    ---: |
      What it depends on: the blocker.
    ---extern.cli.positional: 1
    target:     ref<resource>,

    ---: The concrete dependency type; `Blocks` by default.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?:      PathString,

    ---: The conversation grouping.
    ---extern.cli.hidden: true
    threadId?:  text
  )
  ---: The new `Dependency` edge.
  -> Result<rep<Dependency>, DepAddError>
```

- `threadId` — The conversation grouping. Hidden on the CLI: native `dep add` has no flag for it, so it is reachable through the generic `--set-property`.

Re-adding an existing pair refuses; it is not an upsert. Change an edge's type by remove and re-add, as native `bd` does. `createdBy` is the create actor, a computed provenance projection on `Dependency` (§1.2), never a caller input.

#### `removeDependency`

Removes a dependency edge: deletes (tombstones) the `Dependency` identified by its `(source, target)` pair. `bd dep remove <source> <target>`.

Remove a dependency edge — DELETES (tombstones) the Dependency resource, identified by its `(source, target)` pair — one edge per pair, so no type is needed (native `bd dep remove <source> <target>`), symmetric with `dep add`. (`issue/dep/remove`.)

```lumen!
---: |
  Remove a dependency edge — DELETES (tombstones) the Dependency resource, identified by its
  `(source, target)` pair.
---extern.cli.name: "dep remove"
---bdp.path: issue/dep/remove
command removeDependency(
    ---: The dependent issue.
    ---extern.cli.positional: 0
    source: ref<Issue>,

    ---: What it depended on.
    ---extern.cli.positional: 1
    target: ref<resource>
  )
  ---: The tombstone's revision.
  -> Rev
```

There is one edge per pair, so no type is needed; this is symmetric with `dep add`.

#### `listDependencies`

The dependency edges of an issue: the `Dependency` resources on a source. `bd dep edges`.

```lumen!
---: The dependency edges of an issue — the Dependency resources on a source. (`issue/dep/edges`.)
---extern.cli.name: "dep edges"
---bdp.path: issue/dep/edges
fn listDependencies(
    ---: The issue whose edges to list.
    ---extern.cli.positional: 0
    source?: ref<Issue>,

    ---: Only edges of this type.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?:   PathString
  )
  ---: The edges.
  -> [ rep<Dependency> ]
```

#### `countDependencyEdges`

Counts dependency edges. `bd dep count`.

```lumen!
---: Count dependency edges. (`issue/dep/count`.)
---extern.cli.name: "dep count"
---bdp.path: issue/dep/count
fn countDependencyEdges(
    ---: Only edges from this issue.
    source?: ref<Issue>,

    ---: Only edges of this type.
    type?: PathString
  )
  ---: The count.
  -> integer
```

#### `listRelatedIssues`

The issues reached from a source across the dependency relations. `bd dep list`.

```lumen!
---: |
  Related issues — the targets reached from a source across the dependency relations.
  (`issue/dep/list`.)
---extern.cli.name: "dep list"
---bdp.path: issue/dep/list
fn listRelatedIssues(
    ---: The issue to start from.
    ---extern.cli.positional: 0
    source: ref<Issue>,

    ---: Only follow edges of this type.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?:  PathString
  )
  ---: The related issues.
  -> [ rep<Issue> ]
```

#### `getDependencyTree`

The dependency tree from a root: the transitive closure over the hard-blocking subgraph. `bd dep tree`.

The dependency tree from a root — the transitive closure over the hard-blocking subgraph. Lowers to the traversal `root -> HardBlocking+`. (`issue/dep/tree`.)

```lumen!
---: The dependency tree from a root — the transitive closure over the hard-blocking subgraph.
---extern.cli.name: "dep tree"
---bdp.path: issue/dep/tree
fn getDependencyTree(
    ---: The issue to start from.
    ---extern.cli.positional: 0
    root:      ref<Issue>,

    ---: How deep to walk.
    ---extern.cli.short: d
    ---extern.cli.flag: max-depth
    maxDepth?: integer
  )
  ---: The issues in the tree.
  -> [ rep<Issue> ]
```

It lowers to the traversal `root -> HardBlocking+`.

#### `listDependencyCycles`

The blocking cycles over `Blocks` and `ConditionalBlocks`. `bd dep cycles`.

Dependency cycles — the reported blocking cycles, over `Blocks` + `ConditionalBlocks` (`WaitsFor`'s mutual waits are legitimate and excluded). (`issue/dep/cycles`.)

```lumen!
---: Dependency cycles — the reported blocking cycles.
---extern.cli.name: "dep cycles"
---bdp.path: issue/dep/cycles
fn listDependencyCycles()
---: Each cycle, as the list of issues on it.
-> [ [ rep<Issue> ] ]
```

`WaitsFor`'s mutual waits are legitimate and excluded.

#### `listBlockingAnnotations`

The open blockers that make issues blocked. `bd blocking-annotations`.

```lumen!
---: |
  Blocking annotations — the open blockers that make issues blocked. (`issue/blocking-annotations`.)
---extern.cli.name: "blocking-annotations"
---bdp.path: issue/blocking-annotations
fn listBlockingAnnotations(
    ---: Only the blockers of this issue.
    ---extern.cli.flag: issue
    issue?: ref<Issue>
  )
  ---: The blocking edges.
  -> [ rep<Dependency> ]
```
