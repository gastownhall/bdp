# issue — units of work and the dependency graph between them

The `issue` package models a unit of work (an **Issue**) and the dependency graph between issues, on the 0.2.3 resource model. Issues and their subtypes are beads. A **Dependency** is a first-class relationship, an edge resource rather than a set of refs, and the blocked facts are computed projections over the graph. §2 derives the command surface from the §1 model.

## How to read this file

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. Everything outside those fences is prose and is not extracted. The older `specs/src/packs/issue/issue.lumen` is kept until a removal decision but is no longer a generation source.

Each declaration follows one layout: a heading naming it; one or two sentences that are its description; its fence; a **Parameters** (or, for a record, **Fields**) list; for an operation, a **Returns** list, which for a `Result<T, E>` names the `success` value and each `failure`; then free-form prose. What a conforming service must do is stated separately, in the **requirements** that follow. A requirement is a prose section introduced by a ` ```yaml ` block carrying its `id`, `type: requirement`, and `applies-to` (the declarations it governs). Each one names a single testable constraint.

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
/// description: Free text — a nominal string.
type text is string
```

## §1. The model

### §1.1 Issue: a unit of work

#### `Issue`

A unit of work. It holds its own work, lifecycle and lease state; its dependency edges, labels and comments are separate resources that it surfaces through computed projections.

```lumen!
/// description: Issue — a unit of work. `owner`/`assignee` are native human strings, deliberately NOT BDP refs (outside BDP attribution).
/// cli.edge: `--blocks TARGET` — this issue blocks TARGET: a `Blocks` edge source = TARGET (the blocked/dependent), target = this issue (the blocker). Native: TARGET depends on this issue.
/// cli.edge: `--blocked-by TARGET` — this issue is blocked by TARGET: a `Blocks` edge source = this issue (the blocked/dependent), target = TARGET (the blocker). Native `bd dep add <this> <TARGET>`.
/// cli.edge: `--deps TYPE:ID` creates a dependency of the named concrete type; a bare `ID` defaults to `Blocks`.
/// cli: `--labels`/`-l` (on create) and `--add-label`/`--remove-label`/`--set-labels` (on update) are annotation sugar — they create/delete rev-neutral stdlib `Label` resources ([[stdlib.lumen#Label]]) targeting the issue; `labels` is the computed reverse-lookup projection (over `Label.target = this issue`), never a written Issue field.
/// cli: the gnarly create flows are designated operations (`cli.create`), not flag sugar — `--parent` (hierarchical child + id derivation), `--graph` (plan file), `-f`/`--file` (one issue per `##` heading).

type Issue is Bead {
  // -- required --
  /// cli.positional: 0
  title:    string { minLength: 1, maxLength: 255 },
  // a built-in or provider-configured value
  /// cli.alias: -s
  /// cli.default: open
  status:   string { minLength: 1 },             // free, provider-configured; canonical open/closed is `closedAt` (§lifecycle), not this label
  // 0 = P0; never absent
  /// cli.alias: -p
  /// cli.default: 2
  priority: integer { 0..4 },

  // -- optional work fields --
  /// cli.alias: -d
  description?:        text,
  /// cli.flag: --acceptance
  acceptanceCriteria?: text,
  design?:             text,
  notes?:              text,
  // owner/assignee are native human strings — NOT BDP refs
  owner?:              string { maxLength: 255 },
  /// cli.alias: -a
  assignee?:           string { maxLength: 255 },
  /// cli.alias: -e
  /// cli.flag: --estimate
  estimatedMinutes?:   integer { min: 0 },
  /// cli.flag: --spec-id
  specId?:             text,
  /// cli.flag: --external-ref
  externalRef?:        string,
  // native federation origin — the adapter/system a cross-system import came through
  sourceSystem?:       text,

  // -- lifecycle (set by the lifecycle ops, not by patch; createdAt lives on Resource) --
  startedAt?:   Timestamp,
  closedAt?:    Timestamp,
  closeReason?: text,
  // hide from ready work until this time
  /// cli.flag: --defer
  deferUntil?:  Timestamp,
  /// cli.flag: --due
  dueAt?:       Timestamp,

  // a persistent context marker, not a work item
  pinned?: bool,

  // -- computed: readiness over the dependency graph (revision-transparent) --
  // LIFECYCLE (confirmed): the canonical "closed" signal is `closedAt` being set —
  // NOT the free `status` string; open ⇔ `closedAt` null (and not deferred). Lifecycle
  // transitions are owned by the verbs, never a raw patch: `claimIssue` sets `status` +
  // a lease (+ `startedAt`); `closeIssue`/`reopenIssue` write the
  // `closedAt`/`closeReason`/`closedBySession` bundle. Routing the generic `update`
  // through a stdlib `updateResource` facade (so `bd update --status <done>` delegates to
  // the verbs) + the symmetric `createResource` are tracked for RC4.
  // isBlocked(X) = X is the SOURCE of an open hard-blocking edge whose TARGET (the blocker) is unclosed (`closedAt` null)
  computed isBlocked:      bool,
  computed blockedByCount: integer,

  // -- computed: annotation + edge projections (reverse lookups; see §1.2 and the stdlib annotation model) --
  computed labels:       set<ref<Label>>,  // OPEN (lean pass): project label VALUES (set<text>) instead of refs?
  computed comments:     [ ref<Comment> ],  // OPEN (lean pass): project the product's comment shape instead of refs?
  computed dependencies: [ ref<Dependency> ],

  // -- computed: provenance projection --
  // createdBy — the create actor, projected from provenance (beads' created_by), for
  // wire-shape parity; the sibling of updatedAt (= provenance.committedAt). Never authored.
  computed createdBy: text,

  // -- readonly: service-stored state — non-settable, but NOT
  //    revision-transparent (so NOT `computed`, which is DERIVED). The reference
  //    backend proved the distinction: a lease is stored, not recomputed. --
  readonly closedBySession:  text,
  // arrivalSeq = commit-ordered create sequence (ephemeral-plane rows)
  readonly arrivalSeq:       integer,
  // lease / heartbeat (ephemeral, node-local; absent when unclaimed)
  readonly leaseExpiresAt:   Timestamp,
  readonly heartbeatAt:      Timestamp,
  readonly leaseGrantedNode: text,
  // compaction state
  readonly compactionLevel:  integer,
  readonly compactedAt:      Timestamp,
}
```

**Fields**

- `title` — The issue's one-line title; required, 1–255 characters.
- `status` — A free, provider-configured status label such as `open` or `in_progress`. It is not the canonical open/closed signal; `closedAt` is.
- `priority` — 0 (P0, the highest) to 4; never absent, and 2 by default on the CLI.
- `description` — The body of the issue.
- `acceptanceCriteria` — What must be true for the issue to be done.
- `design` — Design notes.
- `notes` — Free working notes.
- `owner` — Who owns the issue, as a native human string, not a BDP ref.
- `assignee` — Who is working the issue, as a native human string, not a BDP ref.
- `estimatedMinutes` — The estimated effort in minutes.
- `specId` — The specification this issue implements.
- `externalRef` — A reference into an external tracker.
- `sourceSystem` — The adapter or system a cross-system import came through (native federation origin).
- `startedAt` — When work started; set by `claimIssue`.
- `closedAt` — When the issue closed; null while it is open. This is the canonical closed signal.
- `closeReason` — Why the issue closed.
- `deferUntil` — Hide the issue from ready work until this time.
- `dueAt` — When the issue is due.
- `pinned` — Marks a persistent context marker rather than a work item.
- `isBlocked` — Computed: the issue is the source of an open hard-blocking edge whose target (the blocker) is unclosed.
- `blockedByCount` — Computed: how many such blockers there are.
- `labels` — Computed: the `Label` annotations whose `target` is this issue.
- `comments` — Computed: the `Comment` annotations whose `target` is this issue, ordered by `(createdAt, id)`.
- `dependencies` — Computed: the `Dependency` edges whose source is this issue.
- `createdBy` — Computed: the create actor, projected from provenance (the sibling of `updatedAt`); never authored.
- `closedBySession` — Read-only: the session that closed the issue.
- `arrivalSeq` — Read-only: the commit-ordered create sequence, for ephemeral-plane rows.
- `leaseExpiresAt` — Read-only: when the current claim lease expires; absent when unclaimed.
- `heartbeatAt` — Read-only: the last heartbeat on the current claim.
- `leaseGrantedNode` — Read-only: the node that granted the current lease.
- `compactionLevel` — Read-only: how many times the issue has been compacted.
- `compactedAt` — Read-only: when the issue was last compacted.

**Computed versus read-only.** A `computed` field is *derived* and revision-transparent. A `readonly` field is service-stored state: callers cannot set it, but it is not revision-transparent. The reference backend proved the distinction: a lease is stored, not recomputed.

**The lifecycle.** The canonical closed signal is `closedAt` being set, not the free `status` string: an issue is open exactly when `closedAt` is null (and it is not deferred). The lifecycle verbs own the transitions, never a raw patch. `claimIssue` sets `status` and a lease (and `startedAt`); `closeIssue` and `reopenIssue` write the `closedAt` / `closeReason` / `closedBySession` bundle.

> **Todo** — route the generic `update` through a `stdlib` `updateResource` facade, so that `bd update --status <done>` delegates to the lifecycle verbs, together with the symmetric `createResource` (tracked for RC4).

**CLI hints.** The `cli.edge` lines describe the edge-creating flags on `create`: `--blocks`, `--blocked-by` and `--deps`. The label flags (`--labels`/`-l` on create; `--add-label`, `--remove-label` and `--set-labels` on update) are annotation sugar: they create or delete `stdlib` `Label` resources ([[stdlib.lumen#Label]]) targeting the issue. The complex create flows (`--parent`, `--graph`, `-f`/`--file`) are designated operations, not flag sugar.

**Elided from the model.** Internal routing and hydration state never reaches the wire: `contentHash`, `rowVersion` (surfaced instead as the Resource `revision`), `sourceRepo`, `idPrefix`, `prefixOverride`, `wispPlaneOverride`, `originalSize` and `isLitePartial`.

```yaml
id: req.issue-no-edge-fields
type: requirement
applies-to: ["#Issue", "#Dependency"]
```

##### An issue holds no dependency edges as fields

An Issue holds NO dependency edges as fields. A dependency is a `Dependency` relationship resource (§1.2).

```yaml
id: req.issue-blocked-facts-computed
type: requirement
applies-to: ["#Issue"]
```

##### The blocked facts are computed and revision-transparent

The blocked facts (`isBlocked`, `blockedByCount`) are COMPUTED from the Dependency graph and are revision-transparent: reading or recomputing one never advances the Issue's revision, emits no change event, and never enters its content hash.

```yaml
id: req.issue-annotations-not-fields
type: requirement
applies-to: ["#Issue"]
```

##### Labels and comments are annotations, not fields

Labels and comments are rev-neutral annotation resources ([[stdlib.lumen#Annotation]]) that point AT an Issue; they are not fields of it. `labels` surfaces `stdlib` `Label` and `comments` surfaces `stdlib` `Comment`, each a reverse lookup on `target = this issue`.

### §1.1.1 Issue subtypes: the 13 native issue types

Each native issue type (the `type` discriminator) is a kind of Issue. The native flat row's type-specific columns distribute onto the subtype that uses them. Seven subtypes add no properties, four add fields, and `Epic` and `Milestone` add computed rollups only.

#### `Bug`

A defect.

```lumen!
/// description: Bug — a defect.
type Bug is Issue {}
```

#### `Feature`

A new capability.

```lumen!
/// description: Feature — a new capability.
type Feature is Issue {}
```

#### `Task`

A unit of work with no finer classification.

```lumen!
/// description: Task — a unit of work with no finer classification.
type Task is Issue {}
```

#### `Chore`

Maintenance or housekeeping work.

```lumen!
/// description: Chore — maintenance or housekeeping work.
type Chore is Issue {}
```

#### `Decision`

A decision record, often linked by `Supersedes` or `RelatesTo`.

```lumen!
/// description: Decision — a decision record (often linked by `Supersedes` / `RelatesTo`).
type Decision is Issue {}
```

#### `Spike`

A timeboxed investigation to reduce uncertainty.

```lumen!
/// description: Spike — a timeboxed investigation to reduce uncertainty.
type Spike is Issue {}
```

#### `Story`

A user story: a feature from the user's perspective.

```lumen!
/// description: Story — a user story: a feature from the user's perspective.
type Story is Issue {}
```

#### `Epic`

A parent that aggregates child issues. Its rollups are computed over the `ParentChild` edges, not stored columns.

```lumen!
/// description: Epic — a parent that aggregates child issues. Its rollups are COMPUTED over the `ParentChild` edges, not stored columns.
type Epic is Issue {
  computed totalChildren:  integer,
  computed closedChildren: integer,
  computed closeable:      bool,      // all children closed
}
```

**Fields**

- `totalChildren` — Computed: how many children the epic has.
- `closedChildren` — Computed: how many of them are closed.
- `closeable` — Computed: every child is closed.

#### `Milestone`

Marks the completion of a set of related issues and holds no work of its own. Its completion is computed over the issues that target it.

```lumen!
/// description: Milestone — marks completion of a set of related issues; holds no work of its own. Its completion is COMPUTED over the issues that target it.
type Milestone is Issue {
  computed closeable: bool,
}
```

**Fields**

- `closeable` — Computed: every issue that targets the milestone is closed.

#### `Message`

An inter-agent message. It carries a sender and lives on the ephemeral (wisp) plane (§1.1.2).

```lumen!
/// description: Message — an inter-agent message. Carries a sender; lives on the ephemeral (wisp) plane (see §1.1.2).
/// metadata: PLACEHOLDER `bdp.storageClass = "ephemeral"` (§1.1.2).
/// metadata: `bdp.cutCandidate = true` — old-fleet inter-agent chatter; retired-fleet vestige, review for removal.
type Message is Issue {
  // native sender string — NOT a ref
  sender?: text,
}
```

**Fields**

- `sender` — The native sender string, not a ref.

> **Open** — `Message` is marked `bdp.cutCandidate`: old-fleet inter-agent chatter, a vestige of a retired fleet, under review for removal.

#### `Molecule`

A swarm, patrol or work coordination unit; `advanceMolecule` (§2.B) steps it.

```lumen!
/// description: Molecule — a swarm/patrol/work coordination unit; `advanceMolecule` (§2.B) steps it.
/// metadata: `bdp.cutCandidate = true` — old-fleet swarm/patrol coordination; retired-fleet vestige, review for removal.
type Molecule is Issue {
  molType?:    MolType,          // swarm | patrol | work    (empty = work)
  workType?:   WorkType,         // mutex | open_competition (empty = mutex)
  isTemplate?: bool,             // a read-only template molecule
  bondedFrom?: [ BondRef ],      // compound lineage — the constituent protos
}
```

**Fields**

- `molType` — The coordination kind: `swarm`, `patrol` or `work` (empty means `work`).
- `workType` — The assignment model: `mutex` or `open_competition` (empty means `mutex`).
- `isTemplate` — Marks a read-only template molecule.
- `bondedFrom` — The compound lineage: the constituent protos.

> **Open** — `Molecule` is marked `bdp.cutCandidate`: old-fleet swarm and patrol coordination, under review for removal.

#### `Gate`

An asynchronous coordination primitive: it waits on a condition and then clears.

```lumen!
/// description: Gate — an async coordination primitive: it waits on a condition and clears.
/// metadata: `bdp.cutCandidate` — `sourceFormula`/`sourceLocation` (the formula/cooking language is retired) and `waiters` (fleet mail) are candidates for removal; the `await*` core stays.
type Gate is Issue {
  awaitType?:      text,         // condition type: gh:run | gh:pr | timer | human | mail
  awaitId?:        text,         // condition identifier (run id, PR number, …)
  timeout?:        Duration,     // max wait before escalation
  waiters?:        [ text ],     // mail addresses notified when the gate clears
  sourceFormula?:  text,         // formula where the step was defined (cooking origin)
  sourceLocation?: text,         // path within that formula, e.g. "steps[0]"
}
```

**Fields**

- `awaitType` — The condition type: `gh:run`, `gh:pr`, `timer`, `human` or `mail`.
- `awaitId` — The condition's identifier, such as a run id or a PR number.
- `timeout` — The longest wait before escalation.
- `waiters` — Mail addresses notified when the gate clears.
- `sourceFormula` — The formula where the step was defined (its cooking origin).
- `sourceLocation` — The path within that formula, such as `steps[0]`.

> **Open** — `sourceFormula` and `sourceLocation` (the formula language is retired) and `waiters` (fleet mail) are candidates for removal; the `await*` core stays.

#### `Event`

An operational state change, append-only. It lives on the ephemeral (wisp) plane (§1.1.2).

```lumen!
/// description: Event — an operational state change (append-only); lives on the ephemeral (wisp) plane.
/// metadata: PLACEHOLDER `bdp.storageClass = "ephemeral"` (§1.1.2).
/// metadata: `bdp.cutCandidate = true` — old-fleet operational chatter; retired-fleet vestige, review for removal.
type Event is Issue {
  eventKind?: text,              // namespaced, e.g. "patrol.muted", "agent.started"
  actor?:     text,              // entity URI that caused the event
  target?:    text,              // entity URI or issue id affected
  payload?:   text,              // event-specific JSON
}
```

**Fields**

- `eventKind` — The namespaced kind, such as `patrol.muted` or `agent.started`.
- `actor` — The entity URI that caused the event.
- `target` — The entity URI or issue id affected.
- `payload` — Event-specific JSON.

> **Open** — `Event` is marked `bdp.cutCandidate`: old-fleet operational chatter, under review for removal.

**Supporting types for the subtype fields.** `Molecule` uses the next three.

#### `MolType`

A molecule's coordination kind.

```lumen!
/// description: MolType — molecule coordination kind.
type MolType = "swarm" | "patrol" | "work"
```

#### `WorkType`

A molecule's assignment model.

```lumen!
/// description: WorkType — assignment model.
type WorkType = "mutex" | "open_competition"
```

#### `BondRef`

A reference to a constituent proto in a compound molecule's lineage.

```lumen!
/// description: BondRef — a reference to a constituent proto in a compound molecule's lineage.
type BondRef = ref<Issue>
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

```lumen!
/// description: Dependency — a relationship FROM an Issue, carried as a first-class edge resource. It has its own identity, revision history and provenance; `createdBy`/`threadId` are ordinary body properties, not a second-class metadata bag. `unique` keys the edge by its natural key `(source, target)` — at most ONE Dependency between a given pair, regardless of type; its id derives deterministically from that pair, and `type` is a non-key attribute of that single edge.
abstract type Dependency is unique rel<Issue, resource> {
  // createdBy — the create actor, projected from provenance (as Issue.createdBy); never authored
  computed createdBy: text,
  threadId?:  text,     // conversation grouping carried from the native row (authored)
}
```

**Fields**

- `createdBy` — Computed: the create actor, projected from provenance (as `Issue.createdBy`); never authored.
- `threadId` — The conversation grouping carried from the native row (authored).

`createdBy` and `threadId` are ordinary body properties, not a second-class metadata bag.

**One edge per pair.** `unique` keys the edge by its natural key `(source, target)`: there is at most ONE Dependency between a given pair, whatever its type. Its id derives deterministically from that pair, and `type` is a non-key attribute of that single edge. There is no in-place retype; changing a type is remove and re-add.

```yaml
id: req.dependency-endpoint-revisions
type: requirement
applies-to: ["#Dependency"]
```

##### An edge never touches its endpoints' revisions

Creating a Dependency, changing its type (remove + re-add) or deleting it does NOT touch its endpoints' revisions; the edge carries its own identity and history.

```yaml
id: req.dependency-delete-tombstone
type: requirement
applies-to: ["#Dependency"]
```

##### Deleting an edge leaves a tombstone

Deleting a Dependency is a tombstone (a terminal revision), not an erasure.

```yaml
id: req.dependency-target-resource
type: requirement
applies-to: ["#Dependency", "#ReadyAffecting"]
```

##### A dependency may point at any resource

The parent target is `resource`, not `Issue`. Most edges point at Issues, but the attribution edges point at a principal (`AuthoredBy`, `AssignedTo`, `ApprovedBy`, `DelegatedFrom`), `Attests` at a skill or claim, and `CausedBy` at the triggering event. Only the homogeneous Issue→Issue subset (`ReadyAffecting` and below) narrows the target, and only a homogeneous graph can be `acyclic`.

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

```lumen!
/// description: ReadyAffecting — an edge that affects an issue's ready-work status; both endpoints are Issues. Abstract. NOT acyclic as a whole (`WaitsFor` permits mutual waits — see §1.3).
/// referential-integrity: cascade
abstract type ReadyAffecting is Dependency rel<Issue, Issue> {}
```

It carries `referential-integrity: cascade` ([[core.lumen#rel]]), inherited by `HardBlocking`, `Blocks`, `ConditionalBlocks`, `WaitsFor` and `ParentChild`. The rest of the `Dependency` tree keeps the default `dangle`.

> **Open** — whether a refinement may narrow a parent rel's endpoints is a Lumen question. The intent is the conformance list `is Dependency rel<Issue, Issue>`.

```yaml
id: req.ready-affecting-cascade
type: requirement
applies-to: ["#ReadyAffecting"]
```

##### The ready-affecting graph does not outlive its issues

The ready-affecting Issue→Issue dependency graph does not outlive its issues: deleting an endpoint reaps these edges (or, without `cascade`, restricts the delete with `referential-integrity`).

```yaml
id: req.dependency-default-dangle
type: requirement
applies-to: ["#Dependency"]
```

##### Other edges survive a retired endpoint

Outside the `ReadyAffecting` subtree, a `Dependency` keeps the default `dangle`: an attribution or pointer edge (`AuthoredBy`, `CausedBy`, …) survives a retired endpoint and resolves to its tombstone.

```yaml
id: req.ready-affecting-narrows
type: requirement
applies-to: ["#ReadyAffecting"]
```

##### Ready-affecting edges are Issue→Issue

`ReadyAffecting` narrows the parent target from `resource` to `Issue`.

#### `HardBlocking`

A hard dependency (⊂ ready-affecting): while the target is unclosed, the source is blocked (not ready) and the target is its blocker. It is abstract, and not acyclic as a whole, because its member `WaitsFor` permits mutual waits.

```lumen!
/// description: HardBlocking — a hard dependency (⊂ ready-affecting): an open edge where the SOURCE depends on the TARGET — while the target is unclosed the source is blocked (not ready), and the target is the blocker. Abstract. NOT acyclic as a whole — `WaitsFor` is a member and permits mutual waits.
abstract type HardBlocking is ReadyAffecting {}
```

#### `Blocks`

The default hard dependency: the source depends on the target. `a Blocks b` means a is blocked and b is the blocker; a is not ready until b closes.

```lumen!
/// description: Blocks — the default hard dependency: the SOURCE depends on the TARGET. `a Blocks b` ⇒ a is blocked, b is the blocker; a is not ready until b closes, and closing b unblocks a. Matches native `bd dep add <source> <target>` — source = the blocked/dependent issue (`issue_id`), target = what it depends on (`depends_on_id`). The default dependency type. ACYCLIC (a cycle is a deadlock).
type Blocks is HardBlocking, acyclic rel<Issue, Issue> {}
```

It matches native `bd dep add <source> <target>`: the source is the blocked, dependent issue (`issue_id`), and the target is what it depends on (`depends_on_id`). It is acyclic, because a cycle is a deadlock.

```yaml
id: req.blocks-acyclic
type: requirement
applies-to: ["#Blocks"]
```

##### `Blocks` is acyclic and stays unique

`acyclic` restipulates `rel<Issue, Issue>`; `unique` is inherited and preserved.

#### `ConditionalBlocks`

A conditional block: "B runs only if A fails". It is acyclic.

```lumen!
/// description: ConditionalBlocks — "B runs only if A fails"; a conditional block. ACYCLIC.
type ConditionalBlocks is HardBlocking, acyclic rel<Issue, Issue> {}
```

#### `WaitsFor`

A fanout gate: wait for dynamically discovered children. It is not acyclic, because a mutual wait is legitimate gate semantics, not a deadlock.

```lumen!
/// description: WaitsFor — a fanout gate: wait for dynamically-discovered children. NOT acyclic — a mutual wait is legitimate gate semantics, not a deadlock.
type WaitsFor is HardBlocking {}
```

#### `ParentChild`

Hierarchy: `source` is the parent of `target`. It is ready-affecting and structural but not hard-blocking, and the hierarchy is acyclic.

```lumen!
/// description: ParentChild — hierarchy: `source` is the parent of `target`. Ready-affecting and structural, NOT hard-blocking; the hierarchy is ACYCLIC.
type ParentChild is ReadyAffecting, acyclic rel<Issue, Issue> {}
```

```yaml
id: req.parent-child-acyclic
type: requirement
applies-to: ["#ParentChild"]
```

##### `ParentChild` is acyclic

`acyclic` restipulates `rel<Issue, Issue>`.

### §1.4 The remaining dependency types

These are plain edges, and their target stays `resource`. None affects ready work, and several point at non-Issue resources (see [[#req.dependency-target-resource]]).

#### `Related`

A generic relation between two issues.

```lumen!
/// description: Related — a generic relation between two issues.
type Related is Dependency {}
```

#### `DiscoveredFrom`

This issue was discovered while working the target.

```lumen!
/// description: DiscoveredFrom — this issue was discovered while working the target.
type DiscoveredFrom is Dependency {}
```

#### `RepliesTo`

Conversation threading: a reply to the target.

```lumen!
/// description: RepliesTo — conversation threading: a reply to the target.
type RepliesTo is Dependency {}
```

#### `RelatesTo`

A loose knowledge-graph edge.

```lumen!
/// description: RelatesTo — a loose knowledge-graph edge.
type RelatesTo is Dependency {}
```

#### `Duplicates`

A deduplication link: this issue duplicates the target.

```lumen!
/// description: Duplicates — a deduplication link: this issue duplicates the target.
type Duplicates is Dependency {}
```

#### `Supersedes`

A replacement link: the target is superseded by this issue. It is not a version relation.

```lumen!
/// description: Supersedes — a replacement link: the target is superseded by this issue. NOT a version relation.
type Supersedes is Dependency {}
```

#### `AuthoredBy`

The creator relationship; the target is a principal, not an Issue.

```lumen!
/// description: AuthoredBy — creator relationship; target is a principal, not an Issue.
type AuthoredBy is Dependency {}
```

#### `AssignedTo`

The assignment relationship; the target is a principal.

```lumen!
/// description: AssignedTo — assignment relationship; target is a principal.
type AssignedTo is Dependency {}
```

#### `ApprovedBy`

The approval relationship; the target is a principal.

```lumen!
/// description: ApprovedBy — approval relationship; target is a principal.
type ApprovedBy is Dependency {}
```

#### `Attests`

Skill attestation: the source attests that the target has a skill. The target is a skill or claim.

```lumen!
/// description: Attests — skill attestation ("source attests target has a skill"); target is a skill/claim.
type Attests is Dependency {}
```

#### `Tracks`

A convoy-to-issue tracking edge; non-blocking.

```lumen!
/// description: Tracks — a convoy→issue tracking edge; non-blocking.
type Tracks is Dependency {}
```

#### `Until`

Active until the target closes, for example muted until an issue resolves.

```lumen!
/// description: Until — active until the target closes (e.g. muted until an issue resolves).
type Until is Dependency {}
```

#### `CausedBy`

Triggered by the target, as an audit trail; the target is often an event.

```lumen!
/// description: CausedBy — triggered by the target (audit trail); target is often an event.
type CausedBy is Dependency {}
```

#### `Validates`

A validation relationship.

```lumen!
/// description: Validates — a validation relationship.
type Validates is Dependency {}
```

#### `DelegatedFrom`

Work delegated from the target (a parent or principal); completion cascades up.

```lumen!
/// description: DelegatedFrom — work delegated from the target (a parent/principal); completion cascades up.
type DelegatedFrom is Dependency {}
```

## §2. The command surface, derived from §1

There are three tiers. §2.A is the generic verbs, which *are* core primitives and are not redefined here. §2.B is issue behaviour. §2.C is the dependency graph. Queries are `fn` (safe); batches are `command`. Full argument lists are folded from the callable catalog (`specs/types/issue/callables.md`); the signatures below model the shape with representative parameters, not every field.

### §2.A Generic verbs → core primitives

The package *renders* the trained names, and each lowers to the primitive beside it. A generic verb gains no issue-specific behaviour; behaviour lives in §2.B and §2.C.

| Verb | Lowers to |
|---|---|
| `create` | `create(Issue)` |
| `show` | `get(ref<Issue>)` |
| `list` | `list(Issue, where?)` |
| `update` | `patch(ref<Issue>, …)` |
| `delete` | `delete(ref<Issue>)` |
| `get-many` | batch `get` / `list` |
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
/// description: Domain refusals of `claimIssue`.
type ClaimError = union {
  /// description: Already claimed by another worker.
  alreadyClaimed
  /// description: The issue is closed.
  closed
}
```

#### `ClaimNextError`

The domain refusal of `claimNextIssue`.

```lumen!
/// description: Domain refusal of `claimNextIssue`.
type ClaimNextError = union {
  /// description: No issue is ready to claim.
  noneReady
}
```

#### `ReleaseError`

The domain refusals of `releaseIssue`.

```lumen!
/// description: Domain refusals of `releaseIssue`.
type ReleaseError = union {
  /// description: The issue is not claimed.
  notClaimed
  /// description: The caller is not the current owner.
  notOwner
}
```

#### `HeartbeatError`

The domain refusals of `heartbeatIssue`.

```lumen!
/// description: Domain refusals of `heartbeatIssue`.
type HeartbeatError = union {
  /// description: The issue is not claimed.
  notClaimed
  /// description: The caller is not the current owner.
  notOwner
  /// description: The claim lease has expired.
  leaseExpired
}
```

#### `CloseError`

The domain refusals of `closeIssue`.

```lumen!
/// description: Domain refusals of `closeIssue`. `notClosable` carries the count of open children (or live blockers) that blocked the close when `force` was not set.
type CloseError = union {
  /// description: The issue is already closed.
  alreadyClosed
  /// description: The issue has open children or a live blocker and `force` was not set; `openChildren` is how many blocked the close.
  notClosable { openChildren: integer }
}
```

`notClosable` carries the count of open children (or live blockers) that blocked the close when `force` was not set.

#### `ReopenError`

The domain refusal of `reopenIssue`.

```lumen!
/// description: Domain refusal of `reopenIssue`.
type ReopenError = union {
  /// description: The issue is not closed.
  notClosed
}
```

#### `AdvanceError`

The domain refusals of `advanceMolecule`.

```lumen!
/// description: Domain refusals of `advanceMolecule`.
type AdvanceError = union {
  /// description: The issue is not a molecule.
  notAMolecule
  /// description: There is no next step.
  noNextStep
  /// description: The step's gate is unmet.
  gateUnmet
}
```

#### `CasError`

The domain refusal of `compareAndSetMetadata`, under optimistic concurrency.

```lumen!
/// description: Domain refusal of `compareAndSetMetadata` (optimistic concurrency).
type CasError = union {
  /// description: The expected value did not match the current one.
  expectationMismatch
}
```

#### `DepAddError`

The domain refusals of `addDependency`.

```lumen!
/// description: Domain refusals of `addDependency`.
type DepAddError = union {
  /// description: The edge would create a cycle in an acyclic graph. Carries the thin cycle context — the dependent, the blocker, and whether the blocker is already an ancestor; full cycle PATHS are a separate read ([[issue.lumen#listDependencyCycles]]).
  wouldCycle    { source: ref<Issue>, blocker: ref<Issue>, blockerIsAncestor: bool }
  /// description: A Dependency already exists between this pair — one edge per pair (`unique` on `(source, target)`, [[issue.lumen#Dependency]]). Carries the existing and requested concrete types; change a type by remove + re-add.
  alreadyExists { existingType: PathString, requestedType: PathString }
}
```

`wouldCycle` carries only the thin cycle context; full cycle paths are a separate read ([[issue.lumen#listDependencyCycles]]). `alreadyExists` enforces one edge per pair ([[issue.lumen#Dependency]]).

### §2.B Issue operations

**CLI mount.** This package mounts at the `bd` root (`cli.mount: "/"`), so its operations render as `bd ready`, `bd close` and `bd dep add`, not `bd issue …`. `cli.mount` is a package-level hint. Until the package-machinery spec ([[bdppacks.md]]) defines a package-declaration anchor, it is stated here in prose rather than as a structured line.

Each operation carries a structured `cli.name` (its command). Where a parameter is positional, short-aliased or a renamed flag, it carries a per-parameter `cli.*` hint; an un-hinted parameter renders as `--<name>`.

#### `listReadyWork`

The claimable frontier: issues that are open (`closedAt` null), unblocked, not deferred, and not already claimed or in progress. `bd ready`.

```lumen!
/// description: Ready work — the CLAIMABLE FRONTIER: issues that are open (closedAt null), unblocked, not deferred, AND not already claimed / in_progress. (Native excludes active claims — ready means claimable.) (`issue/ready`.)
/// cli.name: "ready"
fn listReadyWork(
    /// cli.flag: --type
    type?:        PathString,
    /// cli.flag: --exclude-type
    excludeType?: PathString,
    /// cli.alias: -a
    assignee?:    string,
    /// cli.alias: -n
    limit?:       integer
  ) -> [ rep<Issue> ]
```

**Parameters**

- `type` — Only issues of this type.
- `excludeType` — Leave out issues of this type.
- `assignee` — Only issues assigned to this person.
- `limit` — At most this many.

**Returns**

The ready issues.

Native excludes active claims: ready means claimable.

#### `countReadyWork`

How many issues are ready: the size of the claimable frontier (see `listReadyWork`). `bd ready-count`.

```lumen!
/// description: Count of ready work (the claimable frontier; see `listReadyWork`). (`issue/ready-count`.)
/// cli.name: "ready-count"
fn countReadyWork(type?: PathString, excludeType?: PathString) -> integer
```

**Parameters**

- `type` — Only count issues of this type.
- `excludeType` — Leave out issues of this type.

**Returns**

The count.

#### `listBlockedIssues`

Open issues with at least one open blocker. `bd blocked`.

```lumen!
/// description: Blocked issues — open issues with at least one open blocker. (`issue/blocked`.)
/// cli.name: "blocked"
fn listBlockedIssues(
    /// cli.flag: --type
    type?:  PathString,
    /// cli.alias: -n
    limit?: integer
  ) -> [ rep<Issue> ]
```

**Parameters**

- `type` — Only issues of this type.
- `limit` — At most this many.

**Returns**

The blocked issues.

#### `getContext`

Work-shaping context for an actor: the standard "what should I do" projection. `bd context`.

```lumen!
/// description: Work-shaping context for an actor — the standard "what should I do" projection. (`issue/context`.)
/// cli.name: "context"
fn getContext(
    /// cli.alias: -a
    assignee?: string
  ) -> rep<any>
```

**Parameters**

- `assignee` — The actor to shape the context for.

**Returns**

The context, as an open representation.

#### `getStats`

Aggregate issue statistics. `bd stats`.

```lumen!
/// description: Aggregate issue statistics. (`issue/stats`.)
/// cli.name: "stats"
fn getStats() -> rep<any>
```

**Returns**

The statistics, as an open representation.

#### `claimIssue`

Claims an issue for the acting principal. `bd claim`.

```lumen!
/// description: Claim an issue for the acting principal (the actor rides in provenance, never a parameter). (`issue/claim`.)
/// cli.name: "claim"
command claimIssue(
    /// cli.positional: 0
    issue: ref<Issue>
  ) -> Result<rep<Issue>, ClaimError>
```

**Parameters**

- `issue` — The issue to claim.

**Returns**

- `success` — The claimed issue.
- `failure` — A `ClaimError`:
  - `alreadyClaimed` — Another worker already holds the claim.
  - `closed` — The issue is closed.

The actor rides in provenance and is never a parameter.

#### `claimNextIssue`

Claims the next ready issue for the acting principal. `bd claim-next`.

```lumen!
/// description: Claim the next ready issue for the acting principal. (`issue/claim-next`.)
/// cli.name: "claim-next"
command claimNextIssue(
    /// cli.flag: --type
    type?: PathString
  ) -> Result<rep<Issue>, ClaimNextError>
```

**Parameters**

- `type` — Only claim an issue of this type.

**Returns**

- `success` — The claimed issue.
- `failure` — A `ClaimNextError`:
  - `noneReady` — No issue is ready to claim.

#### `releaseIssue`

Releases a claimed issue. `bd unclaim`.

```lumen!
/// description: Release a claimed issue. (`issue/unclaim`.)
/// cli.name: "unclaim"
command releaseIssue(
    /// cli.positional: 0
    issue: ref<Issue>,
    /// cli.flag: --if-assignee
    ifAssignee?: string
  ) -> Result<rep<Issue>, ReleaseError>
```

**Parameters**

- `issue` — The issue to release.
- `ifAssignee` — Release only if this is the current assignee.

**Returns**

- `success` — The released issue.
- `failure` — A `ReleaseError`:
  - `notClaimed` — The issue is not claimed.
  - `notOwner` — The caller is not the current owner.

#### `heartbeatIssue`

Refreshes the lease on a claimed issue. `bd heartbeat`.

```lumen!
/// description: Refresh the lease/fence on a claimed issue. (`issue/heartbeat`.)
/// cli.name: "heartbeat"
command heartbeatIssue(
    /// cli.positional: 0
    issue: ref<Issue>
  ) -> Result<rep<Issue>, HeartbeatError>
```

**Parameters**

- `issue` — The claimed issue.

**Returns**

- `success` — The issue, with its lease extended.
- `failure` — A `HeartbeatError`:
  - `notClaimed` — The issue is not claimed.
  - `notOwner` — The caller is not the current owner.
  - `leaseExpired` — The claim lease has already expired.

#### `closeIssue`

Closes an issue, recording a reason. `bd close`.

```lumen!
/// description: Close an issue, recording a reason. (`issue/close`.)
/// cli.name: "close"
command closeIssue(
    /// cli.positional: 0
    issue:        ref<Issue>,
    /// cli.alias: -r
    /// cli.flag: --reason
    closeReason?: text,
    /// cli.flag: --force
    /// description: Close even when the issue has open children or live blockers — the policy override; without it such a close refuses `not-closable`.
    force?:       bool = false
  ) -> Result<rep<Issue>, CloseError>
```

**Parameters**

- `issue` — The issue to close.
- `closeReason` — Why it is closing.

**Returns**

- `success` — The closed issue.
- `failure` — A `CloseError`:
  - `alreadyClosed` — The issue is already closed.
  - `notClosable` — Open children or a live blocker stand in the way and `force` was not set.

#### `reopenIssue`

Reopens a closed issue, recording a reason. `bd reopen`.

```lumen!
/// description: Reopen a closed issue, recording a reason. (`issue/reopen`.)
/// cli.name: "reopen"
command reopenIssue(
    /// cli.positional: 0
    issue:   ref<Issue>,
    /// cli.alias: -r
    /// cli.flag: --reason
    reason?: text
  ) -> Result<rep<Issue>, ReopenError>
```

**Parameters**

- `issue` — The issue to reopen.
- `reason` — Why it is reopening.

**Returns**

- `success` — The reopened issue.
- `failure` — A `ReopenError`:
  - `notClosed` — The issue is not closed.

#### `advanceMolecule`

Advances a molecule or workflow step on an issue. `bd advance`.

```lumen!
/// description: Advance a molecule/workflow step on an issue. (`issue/advance`.)
/// cli.name: "advance"
command advanceMolecule(
    /// cli.positional: 0
    issue: ref<Issue>
  ) -> Result<rep<Issue>, AdvanceError>
```

**Parameters**

- `issue` — The molecule to advance.

**Returns**

- `success` — The molecule, one step on.
- `failure` — An `AdvanceError`:
  - `notAMolecule` — The issue is not a molecule.
  - `noNextStep` — There is no next step.
  - `gateUnmet` — The step's gate is unmet.

#### `deferIssue`

Defers an issue out of ready work until a time, or indefinitely. `bd defer <id>`.

```lumen!
/// description: Defer an issue out of ready work until a time (or indefinitely) — a lifecycle verb that sets `deferUntil`; `bd defer <id>`. (`issue/defer`.)
/// cli.name: "defer"
command deferIssue(
    /// cli.positional: 0
    issue:  ref<Issue>,
    /// cli.positional: 1
    until?: Timestamp
  ) -> rep<Issue>
```

**Parameters**

- `issue` — The issue to defer.
- `until` — When it returns to ready work; omit it to defer indefinitely.

**Returns**

The deferred issue.

It is a lifecycle verb that sets `deferUntil`.

#### `reclaimIssues`

Reclaims issues whose lease has expired. `bd reclaim`.

```lumen!
/// description: Reclaim issues whose lease has expired. (`issue/reclaim`.)
/// cli.name: "reclaim"
command reclaimIssues(where?: Filter) -> [ rep<Issue> ]
```

**Parameters**

- `where` — Only reclaim issues matching this filter.

**Returns**

The reclaimed issues.

#### `addComment`

Adds a comment: writes a `stdlib` `Comment` annotation ([[stdlib.lumen#Comment]]) targeting the issue, rev-neutrally. `bd comment <id> <text>`.

```lumen!
/// description: Add a comment — writes a stdlib `Comment` annotation ([[stdlib.lumen#Comment]]) targeting the issue (rev-neutral); `author` is projected from provenance, not a parameter. `bd comment <id> <text>` (or read the text from `-f FILE`). (`issue/comment`.)
/// cli.name: "comment"
command addComment(
    /// cli.positional: 0
    issue: ref<Issue>,
    /// cli.positional: 1
    body:  text
  ) -> rep<Comment>
```

**Parameters**

- `issue` — The issue to comment on.
- `body` — The comment text (or read it from `-f FILE`).

**Returns**

The new comment.

`author` is projected from provenance, not a parameter.

> **Open** — move `addComment` (and the `--labels` / `--add-label` sugar) to the `stdlib` package, beside the `Label` and `Comment` types it already owns. That is cross-package and shares `stdlib` with #572, so it is sequenced after #572 lands.

#### `compareAndSetMetadata`

Sets a metadata value only if it still holds the expected value (optimistic concurrency). `bd metadata compare-and-set`.

```lumen!
/// description: Compare-and-set a metadata value under optimistic concurrency. (`issue/metadata/compare-and-set`.)
/// cli.name: "metadata compare-and-set"
command compareAndSetMetadata(issue: ref<Issue>, key: string, expected?: any, value: any) -> Result<rep<Issue>, CasError>
```

**Parameters**

- `issue` — The issue whose metadata to set.
- `key` — The metadata key.
- `expected` — The value the caller expects the key to hold now; absent means the key is unset.
- `value` — The new value.

**Returns**

- `success` — The updated issue.
- `failure` — A `CasError`:
  - `expectationMismatch` — The current value did not match `expected`.

#### `sweepIssues`

Sweeps closed or stale issues: the purge and prune batch, which differ only in tier defaults. `bd purge` (alias `prune`).

```lumen!
/// description: Sweep closed/stale issues — the prune/purge batch (differs only in tier defaults). (`issue/purge`, `issue/prune`.)
/// cli.name: "purge"
/// cli.alias: prune
command sweepIssues(tier?: string, dryRun?: bool) -> ImportReport
```

**Parameters**

- `tier` — Which tier to sweep.
- `dryRun` — Report what would be swept without sweeping it.

**Returns**

An `ImportReport` of what was swept.

### §2.C The dependency graph

#### `addDependency`

Adds a dependency edge: creates a `Dependency` resource (by default a `Blocks`) with fail-if-exists semantics. `bd dep add <source> <target>`.

```lumen!
/// description: Add a dependency edge — CREATES a Dependency resource (default concrete type `Blocks`) with create-semantics (fail-if-exists). `source` = the dependent/blocked issue, `target` = what it depends on (the blocker); `bd dep add <source> <target>`. A re-add of an EXISTING pair REFUSES — one edge per pair ([[issue.lumen#Dependency]]) — faulting `DepAddError.alreadyExists` (409) with the existing and requested types; it is NOT an upsert. Change an edge's type by remove + re-add (native `bd`'s flow). (`issue/dep/add`.)
/// cli.name: "dep add"
command addDependency(
    /// cli.positional: 0
    source:     ref<Issue>,
    /// cli.positional: 1
    target:     ref<resource>,
    /// cli.alias: -t
    /// cli.flag: --type
    type?:      PathString,
    // threadId is not surfaced on the CLI — native dep/add carries no flag; it rides in
    // metadata, reachable via the generic `--set-property`. (createdBy is the create actor —
    // now a computed provenance projection on Dependency, §1.2 — never a caller input.)
    /// cli.hidden
    threadId?:  text
  ) -> Result<rep<Dependency>, DepAddError>
```

**Parameters**

- `source` — The dependent, blocked issue.
- `target` — What it depends on: the blocker.
- `type` — The concrete dependency type; `Blocks` by default.
- `threadId` — The conversation grouping. Hidden on the CLI: native `dep add` has no flag for it, so it is reachable through the generic `--set-property`.

**Returns**

- `success` — The new `Dependency` edge.
- `failure` — A `DepAddError`:
  - `wouldCycle` — The edge would close a cycle in an acyclic graph.
  - `alreadyExists` — An edge already joins this pair (409), carrying the existing and requested types.

Re-adding an existing pair refuses; it is not an upsert. Change an edge's type by remove and re-add, as native `bd` does. `createdBy` is the create actor, a computed provenance projection on `Dependency` (§1.2), never a caller input.

#### `removeDependency`

Removes a dependency edge: deletes (tombstones) the `Dependency` identified by its `(source, target)` pair. `bd dep remove <source> <target>`.

```lumen!
/// description: Remove a dependency edge — DELETES (tombstones) the Dependency resource, identified by its `(source, target)` pair — one edge per pair, so no type is needed (native `bd dep remove <source> <target>`), symmetric with `dep add`. (`issue/dep/remove`.)
/// cli.name: "dep remove"
command removeDependency(
    /// cli.positional: 0
    source: ref<Issue>,
    /// cli.positional: 1
    target: ref<resource>
  ) -> Rev
```

**Parameters**

- `source` — The dependent issue.
- `target` — What it depended on.

**Returns**

The tombstone's revision.

There is one edge per pair, so no type is needed; this is symmetric with `dep add`.

#### `listDependencies`

The dependency edges of an issue: the `Dependency` resources on a source. `bd dep edges`.

```lumen!
/// description: The dependency edges of an issue — the Dependency resources on a source. (`issue/dep/edges`.)
/// cli.name: "dep edges"
fn listDependencies(
    /// cli.positional: 0
    source?: ref<Issue>,
    /// cli.alias: -t
    /// cli.flag: --type
    type?:   PathString
  ) -> [ rep<Dependency> ]
```

**Parameters**

- `source` — The issue whose edges to list.
- `type` — Only edges of this type.

**Returns**

The edges.

#### `countDependencyEdges`

Counts dependency edges. `bd dep count`.

```lumen!
/// description: Count dependency edges. (`issue/dep/count`.)
/// cli.name: "dep count"
fn countDependencyEdges(source?: ref<Issue>, type?: PathString) -> integer
```

**Parameters**

- `source` — Only edges from this issue.
- `type` — Only edges of this type.

**Returns**

The count.

#### `listRelatedIssues`

The issues reached from a source across the dependency relations. `bd dep list`.

```lumen!
/// description: Related issues — the targets reached from a source across the dependency relations. (`issue/dep/list`.)
/// cli.name: "dep list"
fn listRelatedIssues(
    /// cli.positional: 0
    source: ref<Issue>,
    /// cli.alias: -t
    /// cli.flag: --type
    type?:  PathString
  ) -> [ rep<Issue> ]
```

**Parameters**

- `source` — The issue to start from.
- `type` — Only follow edges of this type.

**Returns**

The related issues.

#### `getDependencyTree`

The dependency tree from a root: the transitive closure over the hard-blocking subgraph. `bd dep tree`.

```lumen!
/// description: The dependency tree from a root — the transitive closure over the hard-blocking subgraph. Lowers to the traversal `root -> HardBlocking+`. (`issue/dep/tree`.)
/// cli.name: "dep tree"
fn getDependencyTree(
    /// cli.positional: 0
    root:      ref<Issue>,
    /// cli.alias: -d
    /// cli.flag: --max-depth
    maxDepth?: integer
  ) -> [ rep<Issue> ]
```

**Parameters**

- `root` — The issue to start from.
- `maxDepth` — How deep to walk.

**Returns**

The issues in the tree.

It lowers to the traversal `root -> HardBlocking+`.

#### `listDependencyCycles`

The blocking cycles over `Blocks` and `ConditionalBlocks`. `bd dep cycles`.

```lumen!
/// description: Dependency cycles — the reported blocking cycles, over `Blocks` + `ConditionalBlocks` (`WaitsFor`'s mutual waits are legitimate and excluded). (`issue/dep/cycles`.)
/// cli.name: "dep cycles"
fn listDependencyCycles() -> [ [ rep<Issue> ] ]
```

**Returns**

Each cycle, as the list of issues on it.

`WaitsFor`'s mutual waits are legitimate and excluded.

#### `listBlockingAnnotations`

The open blockers that make issues blocked. `bd blocking-annotations`.

```lumen!
/// description: Blocking annotations — the open blockers that make issues blocked. (`issue/blocking-annotations`.)
/// cli.name: "blocking-annotations"
fn listBlockingAnnotations(
    /// cli.flag: --issue
    issue?: ref<Issue>
  ) -> [ rep<Dependency> ]
```

**Parameters**

- `issue` — Only the blockers of this issue.

**Returns**

The blocking edges.
