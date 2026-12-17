---
package: beads-oss
version: 0.2.3
extern.cli.mount: /
---

# Beads OSS · draft for review

This Beads-owned package covers operations specific to the open-source
product. The client selects a service before discovery. All operations
use Call at the installed member ID. No operation accepts a scope argument,
a filesystem path to a checkout, or a command line.

## Provenance

A reference is an opaque external identifier. A producer can attach several
events to the same reference. Return every match in ascending event time,
undated events last, breaking ties by event ID. No matches yields `[]`.
Resolve partial issue IDs in the selected service before reading or recording.
The result always names the resolved issue. Preserve the native JSON spelling.

```lumen!
type EventKind is "cut" | "claim" | "suspend" | "resume" | "handoff" | "commit" | "land" | "used"
type RefKind is "git-sha" | "pr" | "work-id" | "transcript" | "branch"

---jsonschema: { format: "date-time" }
type EventTime is string

type ProvenanceEvent {
  id: string
  issue_id: string
  kind: EventKind
  actor?: string
  ref?: string
  ref_kind?: RefKind
  payload?: string
  source: string
  occurred_at?: EventTime
  created_at: EventTime
}

type RecordReceipt {
  id: string
  inserted: bool
  issue_id: string
  kind: EventKind
}

module provenance {
  ---: List provenance events bound to an external reference.
  ---extern.cli.name: "provenance by-ref"
  fn byRef(
    ---extern.cli.positional: 0
    ref: string
  ) -> [ProvenanceEvent]

  ---: List provenance events for one issue.
  ---extern.cli.name: "provenance log"
  fn log(
    ---extern.cli.positional: 0
    issue: string,
    kind?: string
  ) -> [ProvenanceEvent]

  ---: Record an event once for the resolved issue and producer.
  ---extern.cli.name: "provenance record"
  operation record(
    issue: string,
    kind: EventKind,
    source: string,
    actor?: string,
    ref?: string,
    ---extern.cli.flag: ref-kind
    refKind?: RefKind,
    at?: EventTime,
    payload?: string
  ) -> RecordReceipt
}
```

Use the existing Beads event identity function. A second insertion of the
same event returns the original ID and `inserted: false`. A replay of a
keyed Call follows Protocol replay rules. Keep payloads opaque, including
JSON-looking strings. Reject blank sources and the reserved source
`ingest-backfill` after trimming and case folding. Require a nonempty ref
or an RFC 3339 time. A ref kind requires a ref. For `git-sha`, require
exactly 40 lowercase hexadecimal digits. Enforce these cross-field rules
in the provider before writing.

## Repository maintenance

Orphan detection runs against the service's repository. When the service
has no repository history, report that limitation. Never scan the client's
working directory. Match every label in `label` and at least one in a
nonempty `labelAny`. The result contains only open or in-progress issues referenced in
commits. The native CLI controls presentation and confirmation. In this
draft, `--fix` remains a client workflow over the returned IDs, with
explicit confirmation before closing issues. JSON output stays read-only.

```lumen!
type Orphan {
  issue_id: string
  title: string
  status: string
  latest_commit?: string
  latest_commit_message?: string
}

---jsonschema: { type: "integer", minimum: 0 }
type RowCount is number

type RecomputeReport {
  rows_corrected: RowCount
  rows_abstained: RowCount
  maintained_by?: string
}

---: Find open issues referenced in repository history.
---extern.cli.name: "orphans"
fn orphans(
  ---extern.cli.short: l
  label?: [string],
  ---extern.cli.flag: label-any
  labelAny?: [string],
  details?: bool
) -> [Orphan]

---: Repair stale blocked flags after a pull.
---extern.cli.name: "recompute-blocked"
operation recomputeBlocked() -> RecomputeReport
```

Recomputation is a write. When the server already maintains blocked flags,
report zero corrected and abstained rows and identify the maintainer.

## Merge slots

The provider selects the slot for the current project. Omit holder to use the
authenticated actor. Queue only with explicit wait consent. A busy slot,
a queued request and a successful acquisition have distinct receipts.
Preserve the caller's native exit behavior for busy and waiting results.
Never release on behalf of another holder without provider authorization.

```lumen!
---jsonschema: { type: "integer" }
type Integer is number

type SlotCreated {
  id: string
  status: string
}

type SlotStatus {
  id: string
  available: bool
  holder?: string | null
  waiters?: [string] | null
  error?: string
}

type SlotAcquisition {
  id: string
  acquired: bool
  holder: string
  waiting?: bool
  position?: RowCount
}

type SlotRelease {
  id: string
  released: bool
}

module mergeSlot {
  ---: "Check merge slot availability."
  ---extern.cli.name: "merge-slot check"
  fn check() -> SlotStatus

  ---: "Create a merge slot bead for the current rig."
  ---extern.cli.name: "merge-slot create"
  operation create() -> SlotCreated

  ---: "Acquire the merge slot."
  ---extern.cli.name: "merge-slot acquire"
  operation acquire(
    ---: "Use this holder or default to the authenticated actor."
    ---extern.cli.flag: holder
    holder?: string,
    ---: "Add to waiters list if slot is held"
    ---extern.cli.flag: wait
    wait?: bool
  ) -> SlotAcquisition

  ---: "Release the merge slot."
  ---extern.cli.name: "merge-slot release"
  operation release(
    ---: "Who is releasing the slot (for verification)"
    ---extern.cli.flag: holder
    holder?: string
  ) -> SlotRelease
}
```

## Issue workflows

Use the resolved issue IDs in receipts. IssueView is an open result projection
of Beads issue JSON. Its fields are read-only here. Issue remains responsible
for the canonical issue type. An empty list is an array. Keep the current
native status and exit handling for cycles and incomplete batches.

The client resolves text sources before dispatch. Combine trailing response
words as the native command does and reject competing sources. Do not send
client file paths or read process stdin at the service. Human statistics
classify closed issues by the dismissal reason and include all pending statuses.
The scalar return for rename is the new ID. Resolve, respond and dismiss complete
without a result body. These are proposed wire values for text-only commands.

```lumen!
type IssueView {
  id: string
  title: string
  status: string
  priority?: Integer
  issue_type?: string
  ...: any
}

type DuplicateReceipt {
  duplicate: string
  canonical: string
  status: string
}

type SupersedeReceipt {
  superseded: string
  replacement: string
  status: string
}

type EpicStatus {
  epic: IssueView
  total_children: RowCount
  closed_children: RowCount
  eligible_for_close: bool
}

type ClosedEpics {
  closed: [string]
  count: RowCount
  reason: string
}

type GateDiscovery {
  matched: RowCount
}

type CycleSummary {
  cycle_count: RowCount
}

type GraphCheck {
  clean: bool
  cycles: [[string]] | null
  summary: CycleSummary
}

type HumanStats {
  total: RowCount
  pending: RowCount
  responded: RowCount
  dismissed: RowCount
}

type LabelChange {
  status: string
  issue_id: string
  label: string
}

type LabelRename {
  old_label: string
  new_label: string
  merged: RowCount
  dry_run?: bool
  status?: string
  renamed?: RowCount
  count?: RowCount
  issues?: [LabelPreview]
}

type LabelPreview {
  issue_id: string
  title: string
}

type Shipped {
  status: string
  capability: string
  issue_id: string
  label?: string
  would_add?: string
}

type TodoDone {
  closed: [string]
  reason: string
}

---: "Mark an issue as a duplicate of another."
---extern.cli.name: "duplicate"
operation duplicate(
  ---extern.cli.positional: 0
  id: string,
  ---: "Canonical issue ID (required)"
  ---extern.cli.flag: of
  of: string
) -> DuplicateReceipt

---: "Mark an issue as superseded by a replacement issue."
---extern.cli.name: "supersede"
operation supersede(
  ---extern.cli.positional: 0
  id: string,
  ---: "Replacement issue ID (required)"
  ---extern.cli.flag: with
  replacement: string
) -> SupersedeReceipt

module epic {
  ---: "Close epics where all children are complete."
  ---extern.cli.name: "epic close-eligible"
  operation closeEligible(
    ---: "Preview what would be closed without making changes"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Close reason applied to every epic closed"
    ---extern.cli.flag: reason
    ---extern.cli.short: "r"
    ---extern.cli.default: "All children completed"
    reason?: string
  ) -> ClosedEpics | [EpicStatus]
}

module gate {
  ---: "Discover await_id for gh:run gates."
  ---extern.cli.name: "gate discover"
  operation discover(
    ---: "Filter by branch. Defaults to the current branch."
    ---extern.cli.flag: branch
    ---extern.cli.short: "b"
    branch?: string,
    ---: "Show matches without updating"
    ---extern.cli.flag: dry-run
    ---extern.cli.short: "n"
    dryRun?: bool,
    ---: "Max runs to query from GitHub"
    ---extern.cli.flag: limit
    ---extern.cli.short: "l"
    ---extern.cli.default: 10
    limit?: Integer,
    ---: "Max age for gate/run matching"
    ---extern.cli.flag: max-age
    ---extern.cli.short: "a"
    ---extern.cli.default: "30m0s"
    maxAge?: string
  ) -> GateDiscovery

  ---: "Manually resolve (close) a gate."
  ---extern.cli.name: "gate resolve"
  operation resolve(
    ---extern.cli.positional: 0
    gateId: string,
    ---: "Reason for resolving the gate"
    ---extern.cli.flag: reason
    ---extern.cli.short: "r"
    reason?: string
  ) -> null

  ---: "Show a gate issue."
  ---extern.cli.name: "gate show"
  fn show(
    ---extern.cli.positional: 0
    gateId: string
  ) -> IssueView
}

module graph {
  ---: "Check dependency graph integrity."
  ---extern.cli.name: "graph check"
  fn check() -> GraphCheck
}

module human {
  ---: "Dismiss a human-needed bead."
  ---extern.cli.name: "human dismiss"
  operation dismiss(
    ---extern.cli.positional: 0
    issueId: string,
    ---: "Reason for dismissal (optional)"
    ---extern.cli.flag: reason
    reason?: string
  ) -> null

  ---: "List human-needed beads."
  ---extern.cli.name: "human list"
  fn list(
    ---: "Use comma-separated statuses or all for every status"
    ---extern.cli.flag: status
    ---extern.cli.short: "s"
    status?: string
  ) -> [IssueView]

  ---: "Respond to a human-needed bead."
  ---extern.cli.name: "human respond"
  operation respond(
    ---extern.cli.positional: 0
    issueId: string,
    ---: "Response text"
    ---extern.cli.flag: response
    ---extern.cli.short: "r"
    ---extern.cli.source: { file: "file", stdin: true }
    response: string
  ) -> null

  ---: "Show summary statistics for human-needed beads."
  ---extern.cli.name: "human stats"
  fn stats() -> HumanStats
}

module label {
  ---: "Propagate a label from a parent issue to all its children."
  ---extern.cli.name: "label propagate"
  operation propagate(
    ---extern.cli.positional: 0
    parentId: string,
    ---extern.cli.positional: 1
    label: string
  ) -> [LabelChange]

  ---: "Rename a label across every issue and wisp that carries it."
  ---extern.cli.name: "label rename"
  operation rename(
    ---extern.cli.positional: 0
    oldLabel: string,
    ---extern.cli.positional: 1
    newLabel: string,
    ---: "Estimate the affected and merged counts without renaming"
    ---extern.cli.flag: dry-run
    dryRun?: bool
  ) -> LabelRename
}

---: "Rename an issue ID."
---extern.cli.name: "rename"
operation rename(
  ---extern.cli.positional: 0
  oldId: string,
  ---extern.cli.positional: 1
  newId: string
) -> string

---: "Publish a capability for cross-project dependencies."
---extern.cli.name: "ship"
operation ship(
  ---extern.cli.positional: 0
  capability: string,
  ---: "Preview without making changes"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Ship even if issue is not closed"
  ---extern.cli.flag: force
  force?: bool
) -> Shipped

module todo {
  ---: "Add a new TODO item."
  ---extern.cli.name: "todo add"
  operation add(
    ---extern.cli.positional: 0
    title: string,
    ---: "Description"
    ---extern.cli.flag: description
    ---extern.cli.short: "d"
    description?: string,
    ---: "Priority (0-4, default 2)"
    ---extern.cli.flag: priority
    ---extern.cli.short: "p"
    ---extern.cli.default: 2
    priority?: Integer
  ) -> IssueView

  ---: "Mark TODO(s) as done."
  ---extern.cli.name: "todo done"
  operation done(
    ---extern.cli.positional: 0
    ---jsonschema: { minItems: 1 }
    ids: [string],
    ---: "Reason for closing. Defaults to Completed."
    ---extern.cli.flag: reason
    reason?: string
  ) -> TodoDone

  ---: "List TODO items."
  ---extern.cli.name: "todo list"
  fn list(
    ---: "Show all TODOs including completed"
    ---extern.cli.flag: all
    all?: bool
  ) -> [IssueView]
}
```

## Molecules and swarms

Resolve prototypes and dependency IDs in the selected service. Formula
files stay local. A server may resolve a formula by name only from its own
authorized collection. Preserve every repeated variable binding in order.
Dry runs must leave the store unchanged. Never silently turn an unavailable
preview into an applied change. A spawn preview lists prospective item
titles without minting permanent IDs.

The legacy bare wisp form delegates to wisp create when given a prototype.
Without a prototype it prints help. Do not install two writers. The native
todo parent similarly delegates to todo list. The swarm operations expose
the existing static analysis and issue records, with no scheduler policy.

```lumen!
type PrefixRename {
  old_id: string
  new_id: string
}

type PrefixCollision {
  old_root: string
  wanted_root: string
  assigned_root: string
  reason: string
  conflict_id?: string
  ids: [string]
}

type UnrepointedEdge {
  issue_id: string
  depends_on_id: string
  wanted_depends_on_id: string
  type: string
  error: string
}

type PrefixRepair {
  target_prefix: string
  prefixes_found: RowCount
  issues_repaired: RowCount
  issues_unchanged: RowCount
  dry_run: bool
  renames: [PrefixRename]
  collisions: [PrefixCollision]
  unrepointed_edges: [UnrepointedEdge]
}

type PrefixChange {
  old_prefix: string
  new_prefix: string
  issues_count?: RowCount
  config_repaired?: bool
  mint_only?: bool
  dry_run?: bool
  allowed_prefixes_added?: [string] | null
}

type Bond {
  source_id: string
  bond_type: string
  bond_point?: string
}

type BondPreview {
  dry_run: true
  a: string
  b: string
  bond_type: string
}

type BondResult {
  result_id: string
  result_type: string
  bond_type: string
  spawned?: RowCount
  id_mapping?: {...: string}
}

type Activity {
  molecule_id: string
  last_activity: EventTime
  source: string
  source_step_id?: string
}

type Spawned {
  new_epic_id: string
  id_mapping: {...: string}
  created: RowCount
  phase: string
  attached?: RowCount
}

type SpawnPreview {
  dry_run: true
  titles: [string]
}

type Gated {
  molecule_id: string
  molecule_title: string
  closed_gate: IssueView
  ready_step: IssueView
}

type ReadyGated {
  molecules: [Gated] | null
  count: RowCount
}

type DependencyView {
  issue_id: string
  depends_on_id: string
  type: string
  ...: any
}

type ParallelStep {
  step_id: string
  status: string
  is_ready: bool
  parallel_group: string
  blocked_by: [string] | null
  blocks: [string] | null
  can_parallel: [string] | null
}

type ParallelAnalysis {
  molecule_id: string
  total_steps: RowCount
  ready_steps: RowCount
  parallel_groups: {...:[string]}
  steps: {...:ParallelStep}
}

type Molecule {
  root: IssueView
  issues: [IssueView]
  dependencies: [DependencyView] | null
  variables: [string] | null
  is_compound: bool
  bonded_from: [Bond] | null
  parallel?: ParallelAnalysis
}

type StaleMolecule {
  id: string
  title: string
  total_children: RowCount
  closed_children: RowCount
  assignee?: string
  blocking_issues?: [string]
  blocking_count: RowCount
}

type StaleReport {
  stale_molecules: [StaleMolecule] | null
  total_count: RowCount
  blocking_count: RowCount
}

type Wisp {
  id: string
  title: string
  status: string
  priority: Integer
  type: string
  labels?: [string]
  created_at: EventTime
  updated_at: EventTime
  old?: bool
}

type Wisps {
  wisps: [Wisp] | null
  count: RowCount
  old_count?: RowCount
}

type WispCleanup {
  cleaned_ids: [string] | null
  cleaned_count: RowCount
  candidates?: RowCount
  dry_run?: bool
}

type ClosedWispPreview {
  candidates: RowCount
  dry_run: true
}

type ClosedWispCleanup {
  deleted_count: RowCount
  deleted?: [string] | null
  ...: any
}

type ReadyFront {
  wave: Integer
  issues: [string] | null
  titles?: [string]
}

type SwarmNode {
  id: string
  title: string
  status: string
  priority: Integer
  depends_on: [string] | null
  depended_on_by: [string] | null
  wave: Integer
}

type Analysis {
  epic_id: string
  epic_title: string
  total_issues: RowCount
  closed_issues: RowCount
  ready_fronts: [ReadyFront] | null
  max_parallelism: RowCount
  estimated_sessions: RowCount
  warnings: [string] | null
  errors: [string] | null
  swarmable: bool
  issues?: {...:SwarmNode}
}

type SwarmCreated {
  swarm_id: string
  epic_id: string
  coordinator: string
  analysis: Analysis
}

type SwarmItem {
  id: string
  title: string
  epic_id: string
  epic_title: string
  status: string
  coordinator: string
  total_issues: RowCount
  completed_issues: RowCount
  active_issues: RowCount
  progress_percent: number
}

type SwarmList {
  swarms: [SwarmItem]
}

type SwarmIssue {
  id: string
  title: string
  assignee?: string
  blocked_by?: [string]
  closed_at?: string
}

type SwarmStatus {
  epic_id: string
  epic_title: string
  total_issues: RowCount
  completed: [SwarmIssue] | null
  active: [SwarmIssue] | null
  ready: [SwarmIssue] | null
  blocked: [SwarmIssue] | null
  progress_percent: number
  active_count: RowCount
  ready_count: RowCount
  blocked_count: RowCount
}

---: "Rename the issue prefix for all issues in the database."
---extern.cli.name: "rename-prefix"
operation renamePrefix(
  ---extern.cli.positional: 0
  newPrefix: string,
  ---: "Preview changes without applying them"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Use the new prefix for new issues while retaining existing IDs and accepting the old prefix"
  ---extern.cli.flag: mint-only
  mintOnly?: bool,
  ---: "Repair database with multiple prefixes by consolidating them"
  ---extern.cli.flag: repair
  repair?: bool
) -> PrefixChange | PrefixRepair

module mol {
  ---: "Bond two protos or molecules together."
  ---extern.cli.name: "mol bond"
  ---extern.cli.aliases: ["/mol/fart"]
  operation bond(
    ---extern.cli.positional: 0
    a: string,
    ---extern.cli.positional: 1
    b: string,
    ---: "Custom title for compound proto (proto+proto only)"
    ---extern.cli.flag: as
    alias?: string,
    ---: "Preview what would be created"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Force spawn as vapor (ephemeral, Ephemeral=true)"
    ---extern.cli.flag: ephemeral
    ephemeral?: bool,
    ---: "Force spawn as liquid (persistent, Ephemeral=false)"
    ---extern.cli.flag: pour
    pour?: bool,
    ---: "Custom child reference with {{var}} substitution (e.g., arm-{{polecat_name}})"
    ---extern.cli.flag: ref
    ref?: string,
    ---: "Choose sequential, parallel, or conditional bonding"
    ---extern.cli.flag: type
    ---extern.cli.default: "sequential"
    type?: string,
    ---: "Variable substitution for spawned protos (key=value)"
    ---extern.cli.flag: var
    variables?: [string]
  ) -> BondResult | BondPreview

  ---: "Show last activity timestamp for a molecule."
  ---extern.cli.name: "mol last-activity"
  fn lastActivity(
    ---extern.cli.positional: 0
    moleculeId: string
  ) -> Activity

  ---: "Instantiate a proto as a persistent mol (solid -> liquid)."
  ---extern.cli.name: "mol pour"
  operation pour(
    ---extern.cli.positional: 0
    protoId: string,
    ---: "Assign the root issue to this agent/user"
    ---extern.cli.flag: assignee
    assignee?: string,
    ---: "Proto to attach after spawning (repeatable)"
    ---extern.cli.flag: attach
    attach?: [string],
    ---: "Choose sequential, parallel, or conditional attachment"
    ---extern.cli.flag: attach-type
    ---extern.cli.default: "sequential"
    attachType?: string,
    ---: "Preview what would be created"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Substitute key=value and reject names the prototype cannot consume"
    ---extern.cli.flag: var
    variables?: [string]
  ) -> Spawned | SpawnPreview

  ---: "Find molecules ready for gate-resume dispatch."
  ---extern.cli.name: "mol ready"
  fn ready(
    ---: "Find molecules ready for gate-resume dispatch (always on for this subcommand)"
    ---extern.cli.flag: gated
    gated?: bool
  ) -> ReadyGated

  ---: "Show molecule details."
  ---extern.cli.name: "mol show"
  fn show(
    ---extern.cli.positional: 0
    moleculeId: string,
    ---: "Show parallel step analysis"
    ---extern.cli.flag: parallel
    ---extern.cli.short: "p"
    parallel?: bool
  ) -> Molecule

  ---: "Detect molecules with all children closed but root still open."
  ---extern.cli.name: "mol stale"
  fn stale(
    ---: "Include molecules with 0 children"
    ---extern.cli.flag: all
    all?: bool,
    ---: "Only show molecules blocking other work"
    ---extern.cli.flag: blocking
    blocking?: bool,
    ---: "Only show unassigned molecules"
    ---extern.cli.flag: unassigned
    unassigned?: bool
  ) -> StaleReport

  module wisp {
    ---: "Instantiate a proto as a wisp (solid -> vapor)."
    ---extern.cli.name: "mol wisp create"
    operation create(
      ---extern.cli.positional: 0
      protoId: string,
      ---: "Preview what would be created"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Create only the root issue (no child step issues)"
      ---extern.cli.flag: root-only
      rootOnly?: bool,
      ---: "Substitute key=value and reject names the prototype cannot consume"
      ---extern.cli.flag: var
      variables?: [string]
    ) -> Spawned | SpawnPreview

    ---: "Garbage collect old/abandoned wisps."
    ---extern.cli.name: "mol wisp gc"
    operation gc(
      ---: "Age threshold for abandoned wisp detection"
      ---extern.cli.flag: age
      ---extern.cli.default: "1h"
      age?: string,
      ---: "Also clean closed wisps older than threshold"
      ---extern.cli.flag: all
      all?: bool,
      ---: "Delete all closed wisps (ignores --age threshold)"
      ---extern.cli.flag: closed
      closed?: bool,
      ---: "Preview what would be cleaned"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Exclude wisps of these types from GC (comma-separated, e.g., agent,rig)"
      ---extern.cli.flag: exclude-type
      excludeType?: [string],
      ---: "Delete the previewed items"
      ---extern.cli.flag: force
      ---extern.cli.short: "f"
      force?: bool
    ) -> WispCleanup | ClosedWispCleanup | ClosedWispPreview | CleanupPreview

    ---: "List all wisps in current context."
    ---extern.cli.name: "mol wisp list"
    fn list(
      ---: "Include closed wisps"
      ---extern.cli.flag: all
      all?: bool,
      ---: "Filter by issue type (e.g., agent, task, patrol)"
      ---extern.cli.flag: type
      type?: string
    ) -> Wisps
  }
}

module swarm {
  ---: "Create a swarm molecule from an epic."
  ---extern.cli.name: "swarm create"
  operation create(
    ---extern.cli.positional: 0
    epicId: string,
    ---: "Coordinator address (e.g., my-project/witness)"
    ---extern.cli.flag: coordinator
    coordinator?: string,
    ---: "Create new swarm even if one already exists"
    ---extern.cli.flag: force
    force?: bool
  ) -> SwarmCreated

  ---: "List all swarm molecules."
  ---extern.cli.name: "swarm list"
  fn list() -> SwarmList

  ---: "Show current swarm status."
  ---extern.cli.name: "swarm status"
  fn status(
    ---extern.cli.positional: 0
    epicOrSwarmId: string
  ) -> SwarmStatus

  ---: "Validate epic structure for swarming."
  ---extern.cli.name: "swarm validate"
  fn validate(
    ---extern.cli.positional: 0
    epicId: string,
    ---: "Include detailed issue graph in output"
    ---extern.cli.flag: verbose
    verbose?: bool
  ) -> Analysis
}
```

## Issue Synchronization

Each provider module under `synchronization` delegates to the configured
tracker on the service. The client
must never submit a token, local credential path or environment variable.
Status responses report configuration state without secret values, including
masked values. Install only the integrations authorized for this scope.

Pull and push preserve ordered positional selections. Missing selections
use the native tracker defaults. Reject competing directions or preference
flags before calling a tracker. A dry run cannot change the remote, local
records, cursor, or tracking metadata. Apply the check to hooks too.
Keep explicit false separate from omission, especially for update-refs
and no-ephemeral. A successful pull advances its checkpoint only after the
complete result has been applied. This package describes the existing CLI.
It does not replace the generic IssueTracker adapter.

Use the shared sync result for ordinary tracker.Engine results. Azure and
GitLab have extended flat results for full sync. GitLab push also includes
the link pass. GitHub repository names, GitLab project summaries and redacted
status fields are the structured counterparts of native text reports.

```lumen!
type TrackerCounts {
  pulled: RowCount
  pushed: RowCount
  created: RowCount
  updated: RowCount
  skipped: RowCount
  conflicts: RowCount
  errors: RowCount
}

type SyncResult {
  success: bool
  stats: TrackerCounts
  last_sync?: string
  error?: string
  warnings?: [string]
}

type AzureSync {
  pulled: RowCount
  pushed: RowCount
  created: RowCount
  updated: RowCount
  skipped: RowCount
  conflicts: RowCount
  errors: RowCount
  dry_run: bool
  links_pushed?: RowCount
  warnings?: [string]
  bootstrap_matched?: RowCount
  reconciled?: bool
  reconcile_checked?: RowCount
  reconcile_deleted?: RowCount
  reconcile_denied?: RowCount
}

type GitLabSync {
  pulled: RowCount
  pushed: RowCount
  created: RowCount
  updated: RowCount
  skipped: RowCount
  conflicts: RowCount
  errors: RowCount
  dry_run: bool
  links_pushed: RowCount
  links_license_skipped?: RowCount
  milestones_updated?: RowCount
  warnings?: [string]
}

type LinearFresh {
  is_fresh: true
  skipped: bool
  age?: string
  last_pull?: string
  stats?: TrackerCounts
  warnings?: [string] | null
}

type AzureStatus {
  org: string
  project: string
  projects?: [string]
  has_token: bool
  url?: string
  configured: bool
  error?: string
}

type GitHubStatus {
  configured: bool
  owner: string
  repo: string
  url?: string
  error?: string
}

type GitLabStatus {
  configured: bool
  url: string
  project_id: string
  group_id?: string
  default_project_id?: string
  error?: string
}

type JiraStatus {
  configured: bool
  jira_url: string
  jira_project: string
  jira_projects: [string] | null
  last_sync: string
  total_issues: RowCount
  with_jira_ref: RowCount
  pending_push: RowCount
}

type LinearStatus {
  configured: bool
  has_api_key: bool
  has_oauth: bool
  auth_mode: string
  team_id: string
  team_ids: [string] | null
  last_sync: string
  total_issues: RowCount
  with_linear_ref: RowCount
  pending_push: RowCount
}

type NotionStatus {
  ready: bool
  data_source_id?: string
  view_url?: string
  schema_version?: string
  configured?: bool
  saved_config_present?: bool
  config_source?: string
  error?: string
  ...: any
}

type AzureProject {
  id: string
  name: string
  description: string
  url: string
  state: string
}

type GitLabProject {
  id: Integer
  name: string
  path_with_namespace: string
  web_url: string
}

type LinearTeam {
  id: string
  name: string
  key: string
}

type NotionSetup {
  action: string
  database_id?: string
  data_source_id?: string
  view_url?: string
  message?: string
}

module synchronization {
  module ado {
    ---: "Show Azure DevOps sync status."
    ---extern.cli.name: "ado status"
    fn status() -> AzureStatus

    ---: "Pull specific items from Azure DevOps."
    ---extern.cli.name: "ado pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Push specific beads to Azure DevOps."
    ---extern.cli.name: "ado push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Sync issues with Azure DevOps."
    ---extern.cli.name: "ado sync"
    operation sync(
      ---: "Filter to ADO area path (e.g., \\\"Project\\\\Team\\\")"
      ---extern.cli.flag: area-path
      areaPath?: string,
      ---: "Enable heuristic matching for first sync"
      ---extern.cli.flag: bootstrap-match
      bootstrapMatch?: bool,
      ---: "Show what would be synced without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Filter to ADO iteration path (e.g., \\\"Project\\\\Sprint 1\\\")"
      ---extern.cli.flag: iteration-path
      iterationPath?: string,
      ---: "Never create new items in either direction (pull or push)"
      ---extern.cli.flag: no-create
      noCreate?: bool,
      ---: "Limit push to this bead and its descendants (push only). Mutually exclusive with --issues."
      ---extern.cli.flag: parent
      parent?: string,
      ---: "On conflict, use Azure DevOps version"
      ---extern.cli.flag: prefer-ado
      preferAdo?: bool,
      ---: "On conflict, keep local beads version"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "On conflict, use most recent version (default)"
      ---extern.cli.flag: prefer-newer
      preferNewer?: bool,
      ---: "Project name(s) to sync (overrides configured project/projects)"
      ---extern.cli.flag: project
      project?: [string],
      ---: "Only pull issues from Azure DevOps"
      ---extern.cli.flag: pull-only
      pullOnly?: bool,
      ---: "Only push issues to Azure DevOps"
      ---extern.cli.flag: push-only
      pushOnly?: bool,
      ---: "Force reconciliation scan for deleted items"
      ---extern.cli.flag: reconcile
      reconcile?: bool,
      ---: "Filter to ADO states, comma-separated (e.g., \\\"New,Active,Resolved\\\")"
      ---extern.cli.flag: states
      states?: string,
      ---: "Filter to work item types, comma-separated (e.g., \\\"Bug,Task,User Story\\\")"
      ---extern.cli.flag: types
      types?: string
    ) -> AzureSync

    ---: "List accessible Azure DevOps projects."
    ---extern.cli.name: "ado projects"
    fn projects() -> [AzureProject]
  }

  module github {
    ---: "Show GitHub sync status."
    ---extern.cli.name: "github status"
    fn status() -> GitHubStatus

    ---: "Pull specific items from GitHub."
    ---extern.cli.name: "github pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Push specific beads to GitHub."
    ---extern.cli.name: "github push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Sync issues with GitHub."
    ---extern.cli.name: "github sync"
    operation sync(
      ---: "Show what would be synced without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Limit push to this bead and its descendants (push only). Mutually exclusive with --issues."
      ---extern.cli.flag: parent
      parent?: string,
      ---: "On conflict, use GitHub version"
      ---extern.cli.flag: prefer-github
      preferGithub?: bool,
      ---: "On conflict, keep local beads version"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "On conflict, use most recent version (default)"
      ---extern.cli.flag: prefer-newer
      preferNewer?: bool,
      ---: "Only pull issues from GitHub"
      ---extern.cli.flag: pull-only
      pullOnly?: bool,
      ---: "Only push issues to GitHub"
      ---extern.cli.flag: push-only
      pushOnly?: bool
    ) -> SyncResult

    ---: "List accessible GitHub repositories."
    ---extern.cli.name: "github repos"
    fn repos() -> [string]
  }

  module gitlab {
    ---: "Show GitLab sync status."
    ---extern.cli.name: "gitlab status"
    fn status() -> GitLabStatus

    ---: "Pull specific items from GitLab."
    ---extern.cli.name: "gitlab pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Push specific beads to GitLab."
    ---extern.cli.name: "gitlab push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> GitLabSync

    ---: "Sync issues with GitLab."
    ---extern.cli.name: "gitlab sync"
    operation sync(
      ---: "Filter by assignee username"
      ---extern.cli.flag: assignee
      assignee?: string,
      ---: "Show what would be synced without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Exclude these issue types from sync (comma-separated)"
      ---extern.cli.flag: exclude-type
      excludeType?: string,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Filter by labels (comma-separated, AND logic)"
      ---extern.cli.flag: label
      label?: string,
      ---: "Filter by milestone title"
      ---extern.cli.flag: milestone
      milestone?: string,
      ---: "Exclude ephemeral issues from push by default"
      ---extern.cli.flag: no-ephemeral
      ---extern.cli.default: true
      noEphemeral?: bool,
      ---: "Limit push to this bead and its descendants (push only). Mutually exclusive with --issues."
      ---extern.cli.flag: parent
      parent?: string,
      ---: "On conflict, use GitLab version"
      ---extern.cli.flag: prefer-gitlab
      preferGitlab?: bool,
      ---: "On conflict, keep local beads version"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "On conflict, use most recent version (default)"
      ---extern.cli.flag: prefer-newer
      preferNewer?: bool,
      ---: "Filter to issues from this project ID (group mode)"
      ---extern.cli.flag: project
      project?: string,
      ---: "Only pull issues from GitLab"
      ---extern.cli.flag: pull-only
      pullOnly?: bool,
      ---: "Only push issues to GitLab"
      ---extern.cli.flag: push-only
      pushOnly?: bool,
      ---: "Only sync these issue types (comma-separated, e.g. 'epic,feature,task')"
      ---extern.cli.flag: type
      type?: string
    ) -> GitLabSync

    ---: "List accessible GitLab projects."
    ---extern.cli.name: "gitlab projects"
    fn projects() -> [GitLabProject]
  }

  module jira {
    ---: "Show Jira sync status."
    ---extern.cli.name: "jira status"
    fn status() -> JiraStatus

    ---: "Pull specific items from Jira."
    ---extern.cli.name: "jira pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Push specific beads to Jira."
    ---extern.cli.name: "jira push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Synchronize issues with Jira."
    ---extern.cli.name: "jira sync"
    operation sync(
      ---: "Only create new issues, don't update existing"
      ---extern.cli.flag: create-only
      createOnly?: bool,
      ---: "Preview sync without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Limit push to this bead and its descendants (push only). Mutually exclusive with --issues."
      ---extern.cli.flag: parent
      parent?: string,
      ---: "Prefer Jira version on conflicts"
      ---extern.cli.flag: prefer-jira
      preferJira?: bool,
      ---: "Prefer local version on conflicts"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "Project key(s) to sync (overrides configured project/projects)"
      ---extern.cli.flag: project
      project?: [string],
      ---: "Pull issues from Jira"
      ---extern.cli.flag: pull
      pull?: bool,
      ---: "Push issues to Jira"
      ---extern.cli.flag: push
      push?: bool,
      ---: "Sync open, closed or all issues"
      ---extern.cli.flag: state
      ---extern.cli.default: "all"
      state?: string
    ) -> SyncResult
  }

  module linear {
    ---: "Show Linear sync status."
    ---extern.cli.name: "linear status"
    fn status() -> LinearStatus

    ---: "Pull specific items from Linear."
    ---extern.cli.name: "linear pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Import Linear relations as bd dependencies when pulling"
      ---extern.cli.flag: relations
      relations?: bool
    ) -> SyncResult

    ---: "Push specific beads to Linear."
    ---extern.cli.name: "linear push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Synchronize issues with Linear."
    ---extern.cli.name: "linear sync"
    operation sync(
      ---: "Only create new issues, don't update existing"
      ---extern.cli.flag: create-only
      createOnly?: bool,
      ---: "Preview sync without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Exclude issues of these types (can be repeated)"
      ---extern.cli.flag: exclude-type
      excludeType?: [string],
      ---: "Include ephemeral issues (wisps, etc.) when pushing to Linear"
      ---extern.cli.flag: include-ephemeral
      includeEphemeral?: bool,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Reconstruct Linear project milestones as local epic parents when pulling"
      ---extern.cli.flag: milestones
      milestones?: bool,
      ---: "Fail immediately if another sync is running instead of waiting"
      ---extern.cli.flag: no-wait
      noWait?: bool,
      ---: "Limit push to this beads ticket and its descendants"
      ---extern.cli.flag: parent
      parent?: string,
      ---: "Prefer Linear version on conflicts"
      ---extern.cli.flag: prefer-linear
      preferLinear?: bool,
      ---: "Prefer local version on conflicts"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "Pull issues from Linear"
      ---extern.cli.flag: pull
      pull?: bool,
      ---: "Pull only if Linear data is stale (skip if fresh)"
      ---extern.cli.flag: pull-if-stale
      pullIfStale?: bool,
      ---: "Push issues to Linear"
      ---extern.cli.flag: push
      push?: bool,
      ---: "Import Linear relations as bd dependencies when pulling"
      ---extern.cli.flag: relations
      relations?: bool,
      ---: "Sync open, closed or all issues"
      ---extern.cli.flag: state
      ---extern.cli.default: "all"
      state?: string,
      ---: "Team ID(s) to sync (overrides configured team_id/team_ids)"
      ---extern.cli.flag: team
      team?: [string],
      ---: "Staleness threshold for --pull-if-stale (default 20m)"
      ---extern.cli.flag: threshold
      ---extern.cli.default: "20m0s"
      threshold?: string,
      ---: "Only sync issues of these types (can be repeated)"
      ---extern.cli.flag: type
      type?: [string],
      ---: "Update external_ref after creating Linear issues"
      ---extern.cli.flag: update-refs
      ---extern.cli.default: true
      updateRefs?: bool
    ) -> SyncResult | LinearFresh

    ---: "List available Linear teams."
    ---extern.cli.name: "linear teams"
    fn teams() -> [LinearTeam]
  }

  module notion {
    ---: "Show Notion sync status."
    ---extern.cli.name: "notion status"
    fn status() -> NotionStatus

    ---: "Pull specific items from Notion."
    ---extern.cli.name: "notion pull"
    operation pull(
      ---extern.cli.positional: 0
      refs?: [string],
      ---: "Preview pull without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Push specific beads to Notion."
    ---extern.cli.name: "notion push"
    operation push(
      ---extern.cli.positional: 0
      beadIds?: [string],
      ---: "Preview push without making changes"
      ---extern.cli.flag: dry-run
      dryRun?: bool
    ) -> SyncResult

    ---: "Sync issues with Notion."
    ---extern.cli.name: "notion sync"
    operation sync(
      ---: "Only create missing remote pages, do not update existing ones"
      ---extern.cli.flag: create-only
      createOnly?: bool,
      ---: "Preview changes without making mutations"
      ---extern.cli.flag: dry-run
      dryRun?: bool,
      ---: "Comma-separated bead IDs to sync selectively (e.g., bd-abc,bd-def). Mutually exclusive with --parent."
      ---extern.cli.flag: issues
      issues?: string,
      ---: "Limit push to this bead and its descendants (push only). Mutually exclusive with --issues."
      ---extern.cli.flag: parent
      parent?: string,
      ---: "On conflict, keep the local beads version"
      ---extern.cli.flag: prefer-local
      preferLocal?: bool,
      ---: "On conflict, use the Notion version"
      ---extern.cli.flag: prefer-notion
      preferNotion?: bool,
      ---: "Only pull issues from Notion"
      ---extern.cli.flag: pull
      pull?: bool,
      ---: "Only push issues to Notion"
      ---extern.cli.flag: push
      push?: bool,
      ---: "Sync open, closed or all issues"
      ---extern.cli.flag: state
      ---extern.cli.default: "all"
      state?: string
    ) -> SyncResult

    ---: "Create a dedicated Beads database in Notion."
    ---extern.cli.name: "notion init"
    operation init(
      ---: "Parent page ID"
      ---extern.cli.flag: parent
      parent: string,
      ---: "Database title"
      ---extern.cli.flag: title
      ---extern.cli.default: "Beads Issues"
      title?: string
    ) -> NotionSetup

    ---: "Connect bd to an existing Notion database or data source."
    ---extern.cli.name: "notion connect"
    operation connect(
      ---: "Existing Notion database or data source URL"
      ---extern.cli.flag: url
      url: string
    ) -> NotionSetup
  }
}
```

## Repository administration

These maintenance operations require explicit per-operation authorization.
Do not infer permission from the ability to read issues. A provider that
does not offer maintenance must omit these bindings. Verify destructive
consent independently of permissions. The server never prompts, opens
an editor or falls back to a client path. For commands that require an
explicit force or apply flag to write, omission remains a preview or refusal.
Reject conflicting modes and enforce existing retention policies.

Backup destinations and restore sources belong to the service administrator.
Accept only configured or allowlisted destinations. Keep credentials out of
URLs, arguments and replies. Do not interpret client paths against the server
filesystem. Reject local-only paths. The server bounds event pruning by its
retention policy and requires a positive sequence number. Preserve the
native summary for empty sweeps and the distinct preview and applied counts.

```lumen!
type Cleanup {
  deleted_count: RowCount
  message?: string
  retention_required?: RowCount
  ...: any
}

type CleanupPreview {
  preview: bool
  dry_run: bool
  issue_ids: [string]
  cascade: bool
  would_delete?: RowCount
  would_delete_ids?: [string] | null
  ...: any
}

type CompactCandidate {
  id: string
  title: string
  ...: any
}

type CandidateSummary {
  total_candidates: RowCount
  total_content_bytes: RowCount
  ...: any
}

type CompactionCandidates {
  candidates: [CompactCandidate] | null
  summary: CandidateSummary
  dry_run?: bool
  tier?: Integer
}

type CompactionTier {
  candidates: RowCount
  total_size: RowCount
  implemented?: bool
}

type CompactionStats {
  tier1: CompactionTier
  tier2: CompactionTier
}

type CompactionDone {
  success: bool
  tier?: Integer
  issue_id?: string
  saved_bytes?: Integer
  ...: any
}

type CompactionEmpty {
  message: string
  count: RowCount
}

type BackupDestination {
  backup_url: string
  backup_name: string
  initialized: bool
}

type BackupState {
  backup: {...: any} | null
  dolt: {...: any}
  size_cap: {...: any}
  database_size?: {...: any}
}

type BackupSync {
  synced: bool
  duration: string
}

type BackupRemoved {
  removed: bool
}

type BackupRestore {
  restored: bool
  source: string
}

type HistoryPreview {
  dry_run: true
  ...: any
}

type HistoryRewrite {
  success: bool
  commits_before?: RowCount
  commits_after?: RowCount
  message?: string
  ...: any
}

type PrunedEvents {
  pruned: RowCount
}

type GcPhase {
  name: string
  skipped: bool
  detail?: string
}

type GcResult {
  dry_run: bool
  elapsed_ms: RowCount
  phases: [GcPhase]
  retention_required?: RowCount
  dolt_gc?: {...: any}
}

type SchemaMigration {
  status: string
  latest_version: Integer
  applied?: RowCount
  mode?: string
  note?: string
}

type PrunePreview {
  dry_run: true
  prune_count: RowCount
  ...: any
}

type Pruned {
  pruned_count: RowCount
  message?: string
  ...: any
}

module admin {
  ---: "Delete closed issues to reduce database size."
  ---extern.cli.name: "admin cleanup"
  operation cleanup(
    ---: "Delete parent-child descendants while retaining other dependents"
    ---extern.cli.flag: cascade
    cascade?: bool,
    ---: "Preview what would be deleted without making changes"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Only delete closed wisps (transient molecules)"
    ---extern.cli.flag: ephemeral
    ephemeral?: bool,
    ---: "Actually delete (without this flag, shows error)"
    ---extern.cli.flag: force
    ---extern.cli.short: "f"
    force?: bool,
    ---: "Only delete issues closed more than N days ago (0 = all closed issues)"
    ---extern.cli.flag: older-than
    olderThan?: Integer
  ) -> Cleanup | CleanupPreview

  ---: "Compact old closed issues to save space."
  ---extern.cli.name: "admin compact"
  operation compact(
    ---: "Actor name for audit trail"
    ---extern.cli.flag: actor
    ---extern.cli.default: "agent"
    actor?: string,
    ---: "Process all candidates"
    ---extern.cli.flag: all
    all?: bool,
    ---: "Export candidates for review"
    ---extern.cli.flag: analyze
    analyze?: bool,
    ---: "Apply the supplied summary"
    ---extern.cli.flag: apply
    apply?: bool,
    ---: "Compact automatically"
    ---extern.cli.flag: auto
    auto?: bool,
    ---: "Issues per batch"
    ---extern.cli.flag: batch-size
    ---extern.cli.default: 10
    batchSize?: Integer,
    ---: "Run Dolt garbage collection on the active database"
    ---extern.cli.flag: dolt
    dolt?: bool,
    ---: "Preview without compacting"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Force compact (bypass checks, requires --id)"
    ---extern.cli.flag: force
    force?: bool,
    ---: "Compact specific issue"
    ---extern.cli.flag: id
    id?: string,
    ---: "Limit number of candidates (0 = no limit)"
    ---extern.cli.flag: limit
    limit?: Integer,
    ---: "Show compaction statistics"
    ---extern.cli.flag: stats
    stats?: bool,
    ---: Summary text supplied by the caller.
    ---extern.cli.source: { file: "summary", stdin: true }
    summaryText?: string,
    ---: "Compaction tier (only tier 1 is implemented)"
    ---extern.cli.flag: tier
    ---extern.cli.default: 1
    tier?: Integer,
    ---: "Parallel workers"
    ---extern.cli.flag: workers
    ---extern.cli.default: 5
    workers?: Integer
  ) -> CompactionCandidates | CompactionStats | CompactionDone | CompactionEmpty | HistoryPreview | HistoryRewrite
}

module backup {
  ---: "Set up a Dolt backup destination."
  ---extern.cli.name: "backup init"
  ---extern.cli.aliases: ["/backup/add"]
  operation init(
    ---extern.cli.positional: 0
    path: string
  ) -> BackupDestination

  ---: "Remove the configured backup destination."
  ---extern.cli.name: "backup remove"
  ---extern.cli.aliases: ["/backup/rm"]
  operation remove() -> BackupRemoved

  ---: "Restore database from a Dolt backup."
  ---extern.cli.name: "backup restore"
  operation restore(
    ---extern.cli.positional: 0
    path?: string,
    ---: "Overwrite existing database with backup contents"
    ---extern.cli.flag: force
    force?: bool
  ) -> BackupRestore

  ---: "Show last backup status."
  ---extern.cli.name: "backup status"
  fn status() -> BackupState

  ---: "Push database to configured Dolt backup."
  ---extern.cli.name: "backup sync"
  operation sync() -> BackupSync
}

---: "Squash old Dolt commits to reduce history size."
---extern.cli.name: "compact"
operation compact(
  ---: "Keep commits newer than N days"
  ---extern.cli.flag: days
  ---extern.cli.default: 30
  days?: Integer,
  ---: "Preview without making changes"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Confirm commit squash"
  ---extern.cli.flag: force
  ---extern.cli.short: "f"
  force?: bool
) -> HistoryPreview | HistoryRewrite

module events {
  ---: "Delete journal records below a sequence number (retention)."
  ---extern.cli.name: "events prune"
  operation prune(
    ---: "delete records with seq less than this value"
    ---extern.cli.flag: before
    ---jsonschema: { minimum: 1 }
    before: Integer
  ) -> PrunedEvents
}

---: "Squash all Dolt history into a single commit."
---extern.cli.name: "flatten"
operation flatten(
  ---: "Preview without making changes"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Confirm irreversible history squash"
  ---extern.cli.flag: force
  ---extern.cli.short: "f"
  force?: bool
) -> HistoryPreview | HistoryRewrite

---: "Decay old issues, compact commits and collect garbage."
---extern.cli.name: "gc"
operation gc(
  ---: "Preview without making changes"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Skip confirmation prompts"
  ---extern.cli.flag: force
  ---extern.cli.short: "f"
  force?: bool,
  ---: "Collect all generations, including space left by the default passes"
  ---extern.cli.flag: full
  full?: bool,
  ---: "Delete closed issues older than N days"
  ---extern.cli.flag: older-than
  ---extern.cli.default: 90
  olderThan?: Integer,
  ---: "Skip issue deletion phase"
  ---extern.cli.flag: skip-decay
  skipDecay?: bool,
  ---: "Skip Dolt garbage collection phase"
  ---extern.cli.flag: skip-dolt
  skipDolt?: bool
) -> GcResult

module migrate {
  ---: "Apply pending schema migrations (idempotent)."
  ---extern.cli.name: "migrate schema"
  operation schema(
    ---: "Request migration by the designated operator. The service must authorize the request."
    ---extern.cli.flag: force
    force?: bool
  ) -> SchemaMigration
}

---: "Delete old closed beads to reclaim space and shrink exports."
---extern.cli.name: "prune"
operation prune(
  ---: "Preview what would be pruned with stats"
  ---extern.cli.flag: dry-run
  dryRun?: bool,
  ---: "Actually prune (without this, shows preview)"
  ---extern.cli.flag: force
  ---extern.cli.short: "f"
  force?: bool,
  ---: "Delete closed beads even when open beads reference them"
  ---extern.cli.flag: ignore-references
  ignoreReferences?: bool,
  ---: "Only prune beads closed more than N ago (e.g., 30d, 2w, 60, 36h)"
  ---extern.cli.flag: older-than
  olderThan?: string,
  ---: "Only prune beads matching ID glob pattern (e.g., 'gm-old-*')"
  ---extern.cli.flag: pattern
  pattern?: string,
  ---: "Retire every pruned id with a permanent tombstone so it can never be created again (see --help)"
  ---extern.cli.flag: retain-ids
  retainIds?: bool
) -> PrunePreview | Pruned

---: "Restore the pre-compaction content of a compacted issue."
---extern.cli.name: "restore"
operation restore(
  ---extern.cli.positional: 0
  issueId: string,
  ---: "Write the restored content back into the issue instead of previewing it"
  ---extern.cli.flag: apply
  apply?: bool
) -> IssueView
```

## Version control and replication

Only the service accesses the repository. Resolve remote names against
the service configuration. The CLI folds the optional Dolt remote
positional and its flag into one argument and refuses conflicting sources.
The provider must reject credential-bearing or unauthorized URLs.
Honor read-only scopes, local-only and no-push settings, and origin checks.
An unknown or ambiguous remote is an error. Never substitute the default
for a supplied name. Do not infer permission to overwrite from noninteractive
input. A remote overwrite requires a separate confirmed workflow.

Branch is conservatively a write because supplying a name creates one.
Federation status fetches from peers, so it is also conservatively marked
as an operation. The result distinguishes remote changes from local pending
changes. For the text-only Dolt commands, commit returns whether a commit
was made and transfers report a status and optional reason.

```lumen!
type BranchList {
  current: string
  branches: [string] | null
}

type NewBranch {
  created: string
}

type DiffEntry {
  IssueID: string
  DiffType: string
  OldValue: IssueView | null
  NewValue: IssueView | null
}

type ConflictTable {
  table: string
  count: RowCount
  keys?: [string]
}

type MergeBlockers {
  merging: bool
  schema_conflict_tables?: [string]
  constraint_violations?: [ConflictTable]
}

type ConflictSummary {
  conflicts: RowCount
  tables: [ConflictTable] | null
  blockers: MergeBlockers
  blockers_error?: string
}

type FieldValue {
  name: string
  base: string | null
  ours: string | null
  theirs: string | null
}

type ConflictRow {
  table: string
  key: string
  our_diff_type?: string
  their_diff_type?: string
  base_exists: bool
  our_exists: bool
  their_exists: bool
  fields: [FieldValue] | null
}

type ConflictDetails {
  conflicts: RowCount
  rows: [ConflictRow] | null
}

type Resolution {
  remaining: RowCount
  committed: bool
  resolved?: RowCount
  strategy?: string
  merging?: bool
  blockers: MergeBlockers
}

type DoltTransfer {
  status: string
  reason?: string
}

type Remote {
  name: string
  url: string
  status: string
  sql_url?: string
  cli_url?: string
}

type RemoteAdded {
  name: string
  url: string
}

type RemoteRemoved {
  name: string
  removed: bool
}

type Peer {
  Name: string
  URL: string
}

type PeerRemoved {
  removed: string
}

type PeerAdded {
  added: string
  url: string
  has_auth: bool
  sovereignty: string
}

type PeerPosition {
  Peer: string
  LastSync: EventTime
  LocalAhead: Integer
  LocalBehind: Integer
  HasConflicts: bool
}

type PeerState {
  Status: PeerPosition | null
  URL: string
  Reachable: bool
  ReachError: string
}

type PeerReport {
  peers: [PeerState] | null
  pendingChanges: RowCount
}

type SyncPeer {
  Peer: string
  StartTime: EventTime
  EndTime: EventTime
  Fetched: bool
  Merged: bool
  Pushed: bool
  PulledCommits: RowCount
  PushedCommits: RowCount
  ...: any
}

type PeerSync {
  peers: [string]
  results: [SyncPeer | null] | null
}

type RepoSync {
  status: string
  attempts: RowCount
  rows_corrected: RowCount
  pushed: bool
  pulled?: bool
  push_skipped?: bool
  conflicts?: [string]
  conflicts_preexisting?: bool
  conflicts_live?: bool
  last_push_error?: string
  last_recompute_error?: string
  ...: any
}

type Commit {
  committed: bool
  message: string
  hash?: string
}

type MergeConflict {
  IssueID: string
  Field: string
  ...: any
}

type Merge {
  merged: string
  conflicts: RowCount | [MergeConflict] | null
  resolved_with?: string
}

type Version {
  branch: string
  commit: string
}

---: "List or create branches."
---extern.cli.name: "branch"
operation branch(
  ---extern.cli.positional: 0
  name?: string
) -> BranchList | NewBranch

module conflicts {
  ---: "List tables and issues with live merge conflicts."
  ---extern.cli.name: "conflicts list"
  fn list() -> ConflictSummary

  ---: "Show conflicted rows field by field (base/ours/theirs)."
  ---extern.cli.name: "conflicts show"
  fn show(
    ---extern.cli.positional: 0
    issueId?: string,
    ---: "Show every column, not just the fields that diverged"
    ---extern.cli.flag: all-fields
    allFields?: bool,
    ---: "Restrict to one conflicted table"
    ---extern.cli.flag: table
    table?: string
  ) -> ConflictDetails

  ---: "Resolve merge conflicts with --ours or --theirs."
  ---extern.cli.name: "conflicts resolve"
  operation resolve(
    ---extern.cli.positional: 0
    issueIds?: [string],
    ---: "Resolve whole tables instead of named issues"
    ---extern.cli.flag: all
    all?: bool,
    ---: "Commit a merge whose conflicts are already resolved"
    ---extern.cli.flag: conclude
    conclude?: bool,
    ---: "Resolve without committing the merge"
    ---extern.cli.flag: no-commit
    noCommit?: bool,
    ---: "Keep our side"
    ---extern.cli.flag: ours
    ours?: bool,
    ---: "Choose ours or theirs"
    ---extern.cli.flag: strategy
    strategy?: string,
    ---: "Choose a table. Defaults to issues."
    ---extern.cli.flag: table
    table?: string,
    ---: "Take their side"
    ---extern.cli.flag: theirs
    theirs?: bool
  ) -> Resolution
}

---: "Show changes between two commits or branches."
---extern.cli.name: "diff"
fn diff(
  ---extern.cli.positional: 0
  fromRef: string,
  ---extern.cli.positional: 1
  toRef: string
) -> [DiffEntry] | null

module dolt {
  ---: "Create a Dolt commit from pending changes."
  ---extern.cli.name: "dolt commit"
  operation commit(
    ---: "Supply an explicit commit message"
    ---extern.cli.flag: message
    ---extern.cli.short: "m"
    message?: string
  ) -> bool

  ---: "Pull commits from Dolt remote."
  ---extern.cli.name: "dolt pull"
  operation pull(
    ---: "Pull from a specific named remote instead of the default"
    ---extern.cli.flag: remote
    remote?: string,
    ---: "Choose ours or theirs for unresolved conflicts in embedded storage"
    ---extern.cli.flag: strategy
    strategy?: string
  ) -> DoltTransfer

  ---: "Push commits to Dolt remote."
  ---extern.cli.name: "dolt push"
  operation push(
    ---: "Force push (overwrite remote changes)"
    ---extern.cli.flag: force
    force?: bool,
    ---: "Never derive a Dolt remote from git origin (also BD_NO_REMOTE_ADOPT=1)"
    ---extern.cli.flag: no-adopt
    noAdopt?: bool,
    ---: "Push to a specific named remote instead of the default"
    ---extern.cli.flag: remote
    remote?: string,
    ---: "Consent to adopting a Dolt remote derived from git origin when none is configured"
    ---extern.cli.flag: yes
    ---extern.cli.short: "y"
    yes?: bool
  ) -> DoltTransfer

  module remote {
    ---: "Add a Dolt remote."
    ---extern.cli.name: "dolt remote add"
    operation add(
      ---extern.cli.positional: 0
      name: string,
      ---extern.cli.positional: 1
      url: string,
      ---: "Allow adding a Dolt remote whose URL matches the git origin (proceed with a warning instead of aborting)"
      ---extern.cli.flag: allow-git-origin
      allowGitOrigin?: bool
    ) -> RemoteAdded

    ---: "List configured Dolt remotes."
    ---extern.cli.name: "dolt remote list"
    fn list() -> [Remote]

    ---: "Remove a Dolt remote."
    ---extern.cli.name: "dolt remote remove"
    operation remove(
      ---extern.cli.positional: 0
      name: string
    ) -> RemoteRemoved
  }
}

module federation {
  ---: Register an authorized peer with provider-managed credentials.
  ---extern.cli.name: "federation add-peer"
  operation addPeer(
    ---extern.cli.positional: 0
    name: string,
    ---extern.cli.positional: 1
    url: string,
    ---: "Sovereignty tier (T1, T2, T3, T4)"
    ---extern.cli.flag: sovereignty
    sovereignty?: string,
    ---: "SQL username for authentication"
    ---extern.cli.flag: user
    ---extern.cli.short: "u"
    user?: string
  ) -> PeerAdded

  ---: "List configured federation peers."
  ---extern.cli.name: "federation list-peers"
  fn listPeers() -> [Peer]

  ---: "Remove a federation peer."
  ---extern.cli.name: "federation remove-peer"
  operation removePeer(
    ---extern.cli.positional: 0
    name: string
  ) -> PeerRemoved

  ---: "Show federation sync status."
  ---extern.cli.name: "federation status"
  operation status(
    ---: "Specific peer to check"
    ---extern.cli.flag: peer
    peer?: string
  ) -> PeerReport

  ---: "Synchronize with a peer town."
  ---extern.cli.name: "federation sync"
  operation sync(
    ---: "Specific peer to sync with"
    ---extern.cli.flag: peer
    peer?: string,
    ---: "Conflict resolution strategy (ours|theirs)"
    ---extern.cli.flag: strategy
    strategy?: string
  ) -> PeerSync
}

---: "Pull, check for conflicts, repair is_blocked, and push (the federation loop)."
---extern.cli.name: "sync"
operation sync(
  ---: "Maximum pull/push attempts before reporting a transient retry exhaustion (exit 3)"
  ---extern.cli.flag: attempts
  ---extern.cli.default: 3
  attempts?: Integer,
  ---: "Never derive a Dolt remote from git origin (also BD_NO_REMOTE_ADOPT=1)"
  ---extern.cli.flag: no-adopt
  noAdopt?: bool,
  ---: "Sync with a specific named remote instead of the default"
  ---extern.cli.flag: remote
  remote?: string,
  ---: "Consent to adopting a Dolt remote derived from git origin when none is configured"
  ---extern.cli.flag: yes
  ---extern.cli.short: "y"
  yes?: bool
) -> RepoSync

module vc {
  ---: "Create a commit with all staged changes."
  ---extern.cli.name: "vc commit"
  operation commit(
    ---: "Commit message"
    ---extern.cli.flag: message
    ---extern.cli.short: "m"
    ---extern.cli.source: { stdin: true }
    message: string
  ) -> Commit

  ---: "Merge a branch into the current branch."
  ---extern.cli.name: "vc merge"
  operation merge(
    ---extern.cli.positional: 0
    branch: string,
    ---: "Choose ours or theirs"
    ---extern.cli.flag: strategy
    strategy?: string
  ) -> Merge

  ---: "Show current branch and uncommitted changes."
  ---extern.cli.name: "vc status"
  fn status() -> Version
}
```

## Multi-repository operations

Use server-recognized repository identifiers. No arbitrary host paths or
directory traversal. Local names must resolve to these authorized identities
before the call. The provider checks permission on each repository, including
both ends of a migration. Repository removal can also remove imported issues.
Reject empty files, competing filters, and ambiguous selectors before sending
a migration. Never convert an empty selection into a migration of all issues.
A dry run returns a plan. An applied migration returns a single receipt.
The client may render both the plan and the receipt for compatibility.

```lumen!
type RepoAdded {
  path: string
  added: bool
}

type RepoRemoved {
  path: string
  removed: bool
  issues_deleted: RowCount
}

type Repositories {
  primary: string
  additional: [string] | null
}

type RepositoriesSynced {
  synced: bool
  repos_synced: RowCount
  repos_skipped: RowCount
  issues_imported: RowCount
}

type MigrationPlan {
  total_selected: RowCount
  added_by_dependency: RowCount
  incoming_edges: RowCount
  outgoing_edges: RowCount
  orphans: RowCount
  orphan_samples?: [string]
  issue_ids: [string]
  from: string
  to: string
}

type Migration {
  plan: MigrationPlan
  dry_run?: bool
  message?: string
  success?: bool
}

type NoMatches {
  message: string
}

type SyncBranch {
  branch: string
  status?: string
  message?: string
  previous?: string
  changed?: bool
  dry_run?: bool
}

module repo {
  ---: "Add an additional repository to sync."
  ---extern.cli.name: "repo add"
  operation add(
    ---extern.cli.positional: 0
    path: string
  ) -> RepoAdded

  ---: "List all configured repositories."
  ---extern.cli.name: "repo list"
  fn list() -> Repositories

  ---: "Remove a repository from sync configuration."
  ---extern.cli.name: "repo remove"
  operation remove(
    ---extern.cli.positional: 0
    path: string
  ) -> RepoRemoved

  ---: "Manually trigger multi-repo sync."
  ---extern.cli.name: "repo sync"
  operation sync(
    ---: "Show detailed sync progress"
    ---extern.cli.flag: verbose
    verbose?: bool
  ) -> RepositoriesSynced
}

module migrate {
  ---: "Move issues between repositories."
  ---extern.cli.name: "migrate issues"
  operation issues(
    ---: "Show plan without making changes"
    ---extern.cli.flag: dry-run
    dryRun?: bool,
    ---: "Source repository (required)"
    ---extern.cli.flag: from
    fromRepo: string,
    ---: "Specific issue IDs to migrate (can specify multiple)"
    ---extern.cli.flag: id
    id?: [string],
    ---: "Select none, upstream, downstream or closure"
    ---extern.cli.flag: include
    ---extern.cli.default: "none"
    include?: string,
    ---: "Filter by labels (can specify multiple)"
    ---extern.cli.flag: label
    label?: [string],
    ---: "Filter by priority (0-4)"
    ---extern.cli.flag: priority
    ---extern.cli.default: -1
    priority?: Integer,
    ---: "Filter by status (open/closed/all)"
    ---extern.cli.flag: status
    status?: string,
    ---: "Fail on orphaned dependencies or missing repos"
    ---extern.cli.flag: strict
    strict?: bool,
    ---: "Destination repository (required)"
    ---extern.cli.flag: to
    toRepo: string,
    ---: "Filter by issue type (bug/feature/task/epic/chore/decision)"
    ---extern.cli.flag: type
    type?: string,
    ---: "Only include dependencies from source repo"
    ---extern.cli.flag: within-from-only
    ---extern.cli.default: true
    withinFromOnly?: bool,
    ---: "Skip confirmation prompt"
    ---extern.cli.flag: yes
    yes?: bool
  ) -> Migration | NoMatches

  ---: "Set up sync.branch workflow for multi-clone setups."
  ---extern.cli.name: "migrate sync"
  operation sync(
    ---extern.cli.positional: 0
    branch: string,
    ---: "Show what would be done without making changes"
    ---extern.cli.flag: dry-run
    dryRun?: bool
  ) -> SyncBranch
}
```

## Service settings and diagnostics

Listing settings must filter out secrets, memories, client environment
variables and machine-specific paths. The CLI composes local origin data
after a successful response. Only server settings go to set-many. Reject
mixed-scope changes before writing, validate all pairs before the first
write and never echo credentials. Settings delegated to beads-common must
not gain a second public writer here.

Audit is optional. A service must explicitly enable its own audit sink.
The authenticated actor supplies attribution. Map JSON on stdin to the
named fields, rejecting unsupported members. Never forward raw stdin.

The SQL contract is for privileged, explicitly authorized deployments only.
Do not install it in a general service. CSV is client rendering. Return
typed rows for reads or an affected-row report for writes. Never issue a
query on the local machine as a fallback for refusal.

```lumen!
type Setting {
  key: string
  value: string
  location: string
}

type SettingOrigin {
  key: string
  value: string
  source: string
}

type SchemaInfo {
  tables: [string]
  schema_version: string
  config: {...: string}
  sample_issue_ids: [string]
  detected_prefix: string
}

type ServiceInfo {
  mode: string
  issue_count?: RowCount
  config?: {...: string}
  schema?: SchemaInfo
}

type IssueState {
  issue_id: string
  states: {...: string}
}

type BuiltinStatus {
  name: string
  category: string
  icon: string
  description: string
}

type CustomStatus {
  name: string
  category: string
}

type Statuses {
  built_in_statuses: [BuiltinStatus]
  custom_statuses?: [CustomStatus]
}

type AuditRecord {
  id: string
  kind: string
}

type AuditLabel {
  id: string
  parent_id: string
  label: string
}

type AffectedRows {
  rows_affected: Integer
}

type SqlAcknowledgement {
  status: "ok"
}

type SqlRow {
  ...: string|number|bool|null
}

module config {
  ---: "Set multiple configuration values in one operation."
  ---extern.cli.name: "config set-many"
  operation setMany(
    ---extern.cli.positional: 0
    ---jsonschema: { minItems: 1 }
    pairs: [string]
  ) -> [Setting]

  ---: "Show all effective configuration with provenance."
  ---extern.cli.name: "config show"
  fn show(
    ---: "Filter by source (e.g., config.yaml, env, default, metadata, database, git)"
    ---extern.cli.flag: source
    source?: string
  ) -> [SettingOrigin]
}

---: "Show database information."
---extern.cli.name: "info"
fn info(
  ---: "Include schema information in output"
  ---extern.cli.flag: schema
  schema?: bool
) -> ServiceInfo

module state {
  ---: "List all state dimensions on an issue."
  ---extern.cli.name: "state list"
  fn list(
    ---extern.cli.positional: 0
    issueId: string
  ) -> IssueState
}

---: "List valid issue statuses."
---extern.cli.name: "statuses"
fn statuses() -> Statuses

module audit {
  ---: "Append an audit interaction entry."
  ---extern.cli.name: "audit record"
  operation record(
    ---: "Error string (llm_call/tool_call)"
    ---extern.cli.flag: error
    error?: string,
    ---: "Exit code (tool_call)"
    ---extern.cli.flag: exit-code
    ---extern.cli.default: -1
    exitCode?: Integer,
    ---: "Related issue id (bd-...)"
    ---extern.cli.flag: issue-id
    issueId?: string,
    ---: "Entry kind (e.g. llm_call, tool_call, label)"
    ---extern.cli.flag: kind
    kind: string,
    ---: "Model name (llm_call)"
    ---extern.cli.flag: model
    model?: string,
    ---: "Prompt text (llm_call)"
    ---extern.cli.flag: prompt
    prompt?: string,
    ---: "Response text (llm_call)"
    ---extern.cli.flag: response
    response?: string,
    ---: "Tool name (tool_call)"
    ---extern.cli.flag: tool-name
    toolName?: string
  ) -> AuditRecord

  ---: "Append a label entry referencing an existing interaction."
  ---extern.cli.name: "audit label"
  operation label(
    ---extern.cli.positional: 0
    entryId: string,
    ---: "Label value (e.g. \\\"good\\\" or \\\"bad\\\")"
    ---extern.cli.flag: label
    label: string,
    ---: "Reason for label"
    ---extern.cli.flag: reason
    reason?: string
  ) -> AuditLabel
}

---: "Execute raw SQL against the beads database."
---extern.cli.name: "sql"
operation sql(
  ---extern.cli.positional: 0
  query: string
) -> [SqlRow] | AffectedRows | SqlAcknowledgement
```
