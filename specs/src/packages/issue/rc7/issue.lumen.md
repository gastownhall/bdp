---
distribution: BDP Common Packages
status: draft
implementation: partial
package: issue
version: 0.1.0-draft.1
extern.cli.mount: /
imports:
  model: "^0.2"
  core: "^0.2"
  annotation: "^0.1"
files:
  - operations.lumen.md
---

# Issue

A dependency belongs to the issue that depends on another issue. A child
stores its parent. A parent reads its children by following that field
backwards. See the [operations](operations.lumen.md) for the CLI bindings.

```lumen!
using model
using core
using annotation
```

## text

```lumen!
---: Free text — a nominal string.
type text is string
```

## Issue

```lumen!
---: Issue — a unit of work.
---extern.bdp.title: title
---extern.bdp.body: description
type Issue is Bead {
  ---: The issue's one-line title. Required, 1–255 characters.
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

  ---: 0 (P0, the highest) to 4. Never absent, and 2 by default on the CLI.
  ---extern.cli.short: p
  ---extern.cli.default: 2
  ---extern.cli.filters: [ { flag: "priority", short: "p", arm: "compare", op: "eq" }, { flag: "priority-min", arm: "compare", op: "ge" }, { flag: "priority-max", arm: "compare", op: "le" } ]
  ---jsonschema: { minimum: 0, maximum: 4 }
  priority: integer,

  ---: The body of the issue.
  ---extern.cli.short: d
  ---extern.cli.filters: [ { flag: "desc-contains", arm: "matches" }, { flag: "empty-description", arm: "missing" } ]
  description?:        Markdown,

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
  ---jsonschema: { minimum: 0 }
  estimatedMinutes?:   integer,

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

  ---: When work started. Set by `claimIssue`.
  startedAt?:   Timestamp,

  ---: When the issue closed. Null while it is open. This is the canonical closed signal.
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

  ---: Set or clear this issue's parent.
  ---extern.bdp.relationship: ParentChild
  parent?: ref<Issue>,
  ---: Outgoing values. Only the dependency operations edit this set.
  readonly dependencies: set<Dependency>,

  computed children { inverse(Issue.parent) },
  computed dependents: set<ref<Issue>>,
  computed blockedBy: set<ref<Issue>>,
  computed blocks: set<ref<Issue>>,
  computed blockedByCount { count value.blockedBy },
  computed isBlocked: bool,
  computed ready: bool,
  computed labels: set<ref<Label>>,
  computed comments: [ref<Comment>],

  ---: |
    The unique creation principal URI when evidenced. Never authored.
  computed createdBy?: text,

  ---: |
    The stored state's commit time when available. Never authored.
  computed updatedAt?: Timestamp,

  ---: |
    The session that closed the issue.
  readonly closedBySession?:  text,

  ---: |
    The commit-ordered create sequence, for ephemeral-plane rows.
  readonly arrivalSeq?:       integer,

  ---: |
    When the current claim lease expires. Absent when unclaimed.
  readonly leaseExpiresAt?:   Timestamp,

  ---: |
    The last heartbeat on the current claim.
  readonly heartbeatAt?:      Timestamp,

  ---: |
    The node that granted the current lease.
  readonly leaseGrantedNode?: text,

  ---: |
    How many times the issue has been compacted.
  readonly compactionLevel?:  integer,

  ---: |
    When the issue was last compacted.
  readonly compactedAt?:      Timestamp,
}
```

### Requirements

#### [issue-creation-evidence] Project the creator and last write independently

Use the [provenance](../../../protocol.lumen.md#s2-4) of the represented
stored state, including on pinned reads. Project `createdBy` as the
principal URI when `provenance.creation.principals` evidences exactly
one distinct ID. Separate assertions and authenticated facts with the
same ID remain separate evidence. The projection conveys no assurance
of authentication. Omit the field when there is no evidence or multiple
distinct IDs. Never select by array position or supply an empty string.

Project `updatedAt` from `provenance.committedAt` when available,
including on unversioned stores. Omit it otherwise. Writing a Label or
Comment alone changes neither value on its target. Apply the same rules
to whole reads, List and Query. Neither field is writable.

## Bug

```lumen!
---: Bug — a defect.
type Bug is Issue {}
```

## Feature

```lumen!
---: Feature — a new capability.
type Feature is Issue {}
```

## Task

```lumen!
---: Task — a unit of work with no finer classification.
type Task is Issue {}
```

## Chore

```lumen!
---: Chore — maintenance or housekeeping work.
type Chore is Issue {}
```

## Decision

```lumen!
---: Decision — a decision record (often linked by `supersedes` or `relates-to`).
type Decision is Issue {}
```

## Spike

```lumen!
---: Spike — a timeboxed investigation to reduce uncertainty.
type Spike is Issue {}
```

## Story

```lumen!
---: |
  Story — a user story: a feature from the user's perspective.
type Story is Issue {}
```

## Epic

```lumen!
---: |
  Epic — a parent that aggregates child issues. Its rollups are COMPUTED from the children projection.
type Epic is Issue {
  ---: |
    How many children the epic has.
  computed totalChildren:  integer,

  ---: |
    How many of them are closed.
  computed closedChildren: integer,

  ---: |
    Every child is closed.
  computed closeable:      bool,
}
```

## Milestone

```lumen!
---: Milestone — marks completion of a set of related issues. Holds no work of its own.
type Milestone is Issue {
  ---: |
    Every issue that targets the milestone is closed.
  computed closeable: bool,
}
```

## Message

```lumen!
---: |
  Message — an inter-agent message. Carries a sender and lives on the ephemeral (wisp) plane.
---bdp.storageClass: ephemeral
---bdp.cutCandidate: true
type Message is Issue {
  ---: The native sender string, not a ref.
  sender?: text,
}
```

## Molecule

```lumen!
---: Molecule — a swarm/patrol/work coordination unit. Beads Common provides `advanceMolecule`.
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

## Gate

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

## Event

```lumen!
---: Event — an operational state change (append-only). Lives on the ephemeral (wisp) plane.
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

## MolType

```lumen!
---: MolType — molecule coordination kind.
type MolType is "swarm" | "patrol" | "work"
```

## WorkType

```lumen!
---: WorkType — assignment model.
type WorkType is "mutex" | "open_competition"
```

## BondRef

```lumen!
---: BondRef — a reference to a constituent proto in a compound molecule's lineage.
type BondRef is ref<Issue>
```

## Dependency

If A needs B before it can proceed, A owns a Blocks value
and target B. The pair has no separate ID, revision or delete receipt.
The source revision identifies the version of the set.

```lumen!
---extern.bdp.unique: true
abstract type Dependency is Relationship {
  computed source: ref<Issue>,
  target: ref<Issue>,
  threadId?: text,
  metadata?: Metadata,
  readonly createdBy?: text,
  readonly createdAt?: Timestamp
}

---extern.bdp.acyclic: true
abstract type SchedulingDependency is Dependency {}
type Blocks is SchedulingDependency {}
type ConditionalBlocks is SchedulingDependency {}
type ParentChild is SchedulingDependency {}

type WaitsFor is Dependency {}
type Related is Dependency {}
type DiscoveredFrom is Dependency {}
type RepliesTo is Dependency {}
type RelatesTo is Dependency {}
type Duplicates is Dependency {}
type Supersedes is Dependency {}
type AuthoredBy is Dependency {}
type AssignedTo is Dependency {}
type ApprovedBy is Dependency {}
type Attests is Dependency {}
type Tracks is Dependency {}
type Until is Dependency {}
type CausedBy is Dependency {}
type Validates is Dependency {}
type DelegatedFrom is Dependency {}

---: External spellings for concrete dependency types in Issue operations.
type DependencyTypeName is "blocks" | "conditional-blocks" | "waits-for"
  | "parent-child" | "related" | "discovered-from" | "replies-to"
  | "relates-to" | "duplicates" | "supersedes" | "authored-by"
  | "assigned-to" | "approved-by" | "attests" | "tracks" | "until"
  | "caused-by" | "validates" | "delegated-from"

type DependencyEntry {
  source: ref<Issue>,
  dependency: Dependency
}
```

### Requirements

#### [issue-dependency-family] Preserve the concrete relationship type

Dependency and SchedulingDependency are grouping types. Store only
concrete descendants. Map each `DependencyTypeName` spelling to the
local type by capitalizing each hyphen-separated word and joining them.
For example, `conditional-blocks` selects ConditionalBlocks and
`relates-to` selects RelatesTo. Resolve these names under the installed
Issue authority. Reject unknown names and ambiguous mappings.

The subtype determines behavior. There is no writable `kind` property.
For compatibility, serialize the concrete type as the existing `kind`
tag in a dependency object and use the same spelling for a native
dependency row. Decode it once, rejecting missing or conflicting tags.
A value with tag `blocks` and target B is a Blocks instance. Its target
and optional payload are ordinary fields. A compact `parent` reference
always means ParentChild and needs no tag. Synthesize `parent-child`
when projecting it into a dependency entry. Return the owner in
`DependencyEntry.source` without duplicating it inside the value.

#### [issue-dependency-lookup] Locate one occurrence by family and endpoints

Resolve the source and target and search the source's stored occurrences
for a Dependency or any subtype targeting that identity. Include the
compact parent and exclude unrelated references and computed inverses.
The inherited uniqueness rule allows at most one match. Refuse inconsistent
state rather than choosing among duplicates. Apply visibility and write
authorization before revealing a conflict or changing either owner.

For example, if A blocks on B and B has parent C, C cannot conditionally
block on A. A directional Related return link is legal if its pair is
free. Removing B → C clears B.parent. Removing A → B erases the matching
set element. Neither removal needs a type argument or a relationship ID.

#### [issue-dependency-owner] Store one value per ordered pair

Initialize `dependencies` to the empty set. The service maintains this
field through `addDependency` and `removeDependency`. Reject a caller's
attempt to replace it through generic create or update. An array encodes
the set without imposing order. Reject repeated targets even when type
or metadata differs. Preserve available creator facts on edits.

This candidate supports current, local Issue endpoints. Require a live
target and reject self-links, foreign scopes and pinned destinations.
A source revision on a write guards the current owner. Reject the guard
on an unversioned scope. Never drop a pin.
An unsupported dependency type must fail explicitly.

#### [issue-parent-slot] Store the parent on the child

The child is the source. Setting or clearing `parent` is an ordinary
Issue edit. The children set is its visible inverse. A `parent-child`
entry exists only in dependency reads and shares the target slot with
the stored set. Never store it twice. Adding a second parent refuses
with `existingParent`. Reparent through a single parent edit. Reject
thread or metadata payloads on parent entries.

For example, if C has parent P and a blocking dependency on B, an
outgoing [Stdlib graph](../../stdlib/stdlib.lumen.md#graph) read from C
at depth one with both targets visible and no path filter reaches P
and B. The occurrence pointers are `/parent` and, for a single
dependency, `/dependencies/0/target`. Selecting `parent` reaches only
P. A service that cannot follow a requested path must refuse the read.
The wire tag `blocks` selects a concrete type. It is not a property path.

#### [issue-dependency-write] Return the changed owner

The default type is Blocks. Repeating an add of the same concrete type preserves
omitted values and updates supplied metadata or thread ID. A different
type for the same target refuses with `alreadyExists`. Remove an existing
pair by its endpoints. An absent pair fails with `resource-not-found`.
Adding or removing `relates-to` changes both directions atomically.
`related` is directional. Validate both owners before changing either.

Return the resulting source Issue. On versioned scopes only changed
owners advance revision.
A failed write or exact repeat changes no revision. Derived changes to
another issue never advance its revision. On a versioned scope read a pinned owner to see
the dependency values at that revision. Removing a value creates no
dependency tombstone.

#### [issue-scheduling-cycle] Validate the combined graph

Check `blocks`, `conditional-blocks` and child-to-parent arcs together,
including ordinary parent edits. Reject a cycle across kinds. Exclude
soft links and `waits-for` gates. Validate against the final graph under
the same serialization boundary as the write. Two competing opposite
adds cannot both commit. A refused replacement preserves the old graph.

For a generic write, classify the cycle by the edges required to
establish it. Check the proposed scheduling edges alone first, then
include destination edges retained in the final graph. A proposed edge
can come from an earlier record of the same import. Exclude edges that
the write removes or replaces.

| Scheduling cycle | HTTP status | Problem code | Retry |
|---|---|---|---|
| Proposed edges alone | 400 | `validation-failed` | `never` |
| Requires retained destination edges | 409 | `referential-integrity` | `after-state-change` |

A cycle is not a failed guard. An actual failed Core `precondition`
still gives 412 `precondition-failed` under
[Protocol §5.2](../../../protocol.lumen.md#s5-2). Preserve revision
guard rules. After dispatch, return a Problem in a fault Reply.
Keep declared Issue failures such as `addDependency`'s `would-cycle`.
For [import](../../../protocol.lumen.md#s6-3), apply the same distinction
when diagnosing a cycle. The table governs Problems. A completed import
evaluation still reports conflicts by record position in its ImportReport
under the selected conflict policy.

For example, A already depends on B through `blocks`. A Core update
setting B's parent to A requires that existing edge to form a cycle,
so it fails with 409 even if a supplied title predicate matches.
Removing A's dependency permits the same parent edit. Supplying both
edges in a single input establishes the cycle without destination state.

#### [issue-blocked-by] Distinguish direct and inherited blocking

`dependents` contains visible owners of any effective dependency on this
issue. `blockedBy` contains the distinct direct blockers. `blocks` is its
inverse. An unclosed target blocks for `blocks` and `conditional-blocks`.
A `waits-for` target blocks while it has children and its gate is unmet.
The default `metadata.gate` of `all-children` needs every child closed.
`any-children` needs one closed child. An empty group passes either gate.
`metadata.also_blocks = true` additionally requires the target itself
to close. Reject unknown gates.

An unclosed issue is blocked if it has a direct blocker or its parent
is blocked. A child can have zero direct blockers and still be blocked.

#### [issue-close-transition] Check the transition on every write path

Every stored Issue whose status the workflow classifies as done MUST have
a non-null `closedAt`. In the default workflow this includes `closed`.
Validate the resulting state after applying service-set values. Reject
an invalid result with `validation-failed` (400) before committing it.
An import may preserve the original timestamp.

Refuse closure with direct blockers, open children or another actor's
active claim. Inherited blocking alone cannot prevent closing a child.
Apply these checks to `closeIssue` and to any Core edit that would close
an issue. Check the current graph and claim in the write transaction.
The registered update handler performs the transition in that same
invocation, even when the caller supplied a timestamp.
An implementation that cannot check a generic transition must refuse it.
Only an explicitly authorized force request can bypass workflow checks.
Access checks still apply.

When an open child or a direct blocker prevents an otherwise valid
Core edit from closing the issue, return a 409 `referential-integrity`
Reply fault with retry `after-state-change`. This applies both without
a guard and when the guard matches. Preserve the issue and its revision.
After resolving the obstacle, retry as a new invocation. A failed caller
guard still yields 412 with `revision-mismatch` for a stale `ifRevision`
or `precondition-failed` for a false predicate. The dedicated `closeIssue`
operation retains its declared `not-closable` failure for a blocked close.

A successful close sets `closedAt` and ends the lease. In the default
workflow reopening clears `closedAt`, the assignee and claim state so
the next worker can claim the issue if it is ready.

#### [issue-claim-transitions] Protect an active claim across status changes

Check ownership independently of the status label. Another actor cannot
defer the issue or replace its active claim through a generic edit.
When the holder defers work, release the assignment and lease in the same
write. Clear the heartbeat and granting node when ending the lease.
Refusal preserves the issue, its claim and its revision.

On [current-state import](../../../protocol.lumen.md#s6-3), retain the
source assignment and workflow status but clear `leaseExpiresAt`,
`heartbeatAt` and `leaseGrantedNode` from the restored Issue. Apply
this rule before comparing stored state, whether the source lease was
active, renewed, expired or already released. Preview predicts the
same result. Replaying the file cannot revive a lease. Lease-dependent
privileges require a new claim. The source assignment grants no right
to displace an active destination claim. The faithful history rules
for stored revision values remain unchanged.

A replacement that would clear or displace a live destination lease
MUST conflict even when the assignees match. Preview and commit make
the same decision on unchanged inputs. Preserve the destination on
refusal and leave an unchanged replay untouched.

An assignment without a lease has no expiry, whether restored or made
by hand. `reclaimIssues` reclaims only actual expired leases. To requeue
such an assignment, an authorized operator can use a guarded Core Update
where supported. Read the assigned Issue, confirm that no lease exists
and remove `/assignee` with a body JSON Patch. Guard the observed revision
or use a precondition checking the observed assignee and absence of a
lease. Recheck authorization and the guard in the write transaction.
A matching assignee grants no permission. Refuse stale reassignment or
revoked access without effects. Clearing the assignment makes the issue
eligible for claim-next only if it also matches the filters and is ready.
If no authorized guarded recovery action is available, document the
missing administrative capability rather than treating the assignment
as expired.

#### [issue-ready-view] Use one snapshot for readiness

For the default workflow, ready requires open status, no closure, no
blocking, and neither the issue nor its immediate parent deferred.
Use the same effective clock, visibility and readiness predicate for
ready list, count and claim-next. Apply the requested filters before
limiting results. A provider unable to check a required dependency
must fail rather than treating an incomplete graph as ready.

Assignment alone does not remove an otherwise ready issue from the
list or count. `claimNextIssue` selects an unassigned matching ready
issue and claims it atomically. If all matches are assigned it returns
`noneReady`, even when the ready count is positive.

#### [issue-dependency-reads] Preserve direction and identity

List and count the same effective entries, including parent projections.
Each entry carries the source ID. Include the observed owner revision
on a versioned scope. On an [unversioned scope](../../../protocol.lumen.md#s2-3)
omit the revision. A response validator cannot serve as a pin.
The issue list projects matching targets. The tree includes the root at depth
zero and follows outgoing effective dependencies breadth first up to
`maxDepth`. Reject negative depth. Omission visits the reachable graph.
Emit each Issue once at its minimum distance. Cycles reports
only scheduling cycles, including mixed cycles in imported data.
If the provider cannot inspect an imported graph, it must refuse the
diagnostic instead of reporting an empty set of cycles.
listBlockingDependencies returns only the dependency entries responsible for direct blocking.

#### [issue-retirement] Preserve surviving owners

Refuse both delete preview and commit with `referential-integrity` while
a surviving Issue would retain a dependency or parent reference to the
retired target. This includes nonblocking links. Neither a preview nor
a refusal changes either endpoint. Remove the links explicitly first.
Check again at commit. Do not cascade into other issues.
