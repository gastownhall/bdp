---
distribution: BDP Common Packages
status: experimental
implementation: prototype
---

# Synchronizing issues

This experimental module of the Issue package defines a portable view of
work in one tracker. Providers translate their own workflows and fields.
Two installations can exchange work through one client without knowing
each other's storage model. The existing Issue model remains unchanged.

## Values

A target names the current native resource in the addressed service.
These local reference forms deliberately omit scope. A result can carry
the resolved revision of that resource. The web URL is for display.

```lumen!
type SyncTarget {
  ---jsonschema: { minLength: 1 }
  id: string
}

type SyncRef {
  ---jsonschema: { minLength: 1 }
  id: string,
  ---jsonschema: { minLength: 1 }
  rev?: string
}

type SyncStatus is "open" | "in_progress" | "deferred" | "closed"
type SyncIssueType is "task" | "bug" | "feature" | "story" | "epic" | "chore" | "spike" | "decision" | "milestone"
type SyncField is "title" | "description" | "status" | "blocked" | "priority" | "issueType" | "assignee" | "labels"
type SyncKind is "Blocks" | "ParentChild" | "Related" | "Duplicates"
type SyncDirection is "incoming" | "outgoing"

type SyncDependency {
  kind: SyncKind,
  direction: SyncDirection,
  peer: SyncTarget
}
```

### Fields

An issue can be in progress and manually blocked at the same time.
Optional fields permit partial support without fabricating values.
The three field records distinguish observed values, creation inputs
and partial edits.

```lumen!
type SyncFields {
  ---jsonschema: { minLength: 1 }
  title: string,
  description: string | null,
  status: SyncStatus,
  blocked?: bool,
  priority?: integer { 0..4 },
  issueType?: SyncIssueType,
  assignee?: string | null,
  ---jsonschema: { uniqueItems: true }
  labels?: [string]
}

type SyncCreate {
  ---jsonschema: { minLength: 1 }
  title: string,
  description?: string | null,
  status?: SyncStatus,
  blocked?: bool,
  priority?: integer { 0..4 },
  issueType?: SyncIssueType,
  assignee?: string | null,
  ---jsonschema: { uniqueItems: true }
  labels?: [string]
}

---jsonschema: { minProperties: 1 }
type SyncChanges {
  ---jsonschema: { minLength: 1 }
  title?: string,
  description?: string | null,
  status?: SyncStatus,
  blocked?: bool,
  priority?: integer { 0..4 },
  issueType?: SyncIssueType,
  assignee?: string | null,
  ---jsonschema: { uniqueItems: true }
  labels?: [string]
}

type SyncIssue {
  ref: SyncRef,
  fields: SyncFields,
  ---jsonschema: { uniqueItems: true }
  dependencies?: [SyncDependency],
  updatedAt?: string,
  url?: string,
  identifier?: string
}
```

### Limits

Each member advertises its own restrictions through the
[installed operation](../../model/model.lumen.md#operation-limits). A read describes
what it can report. A write describes what it accepts.

```lumen!
type SyncLimits {
  ---jsonschema: { uniqueItems: true }
  fields?: [SyncField],
  ---jsonschema: { uniqueItems: true }
  statuses?: [SyncStatus],
  ---jsonschema: { uniqueItems: true }
  dependencyKinds?: [SyncKind],
  ---jsonschema: { minimum: 0 }
  maxDependencyEdits?: integer,
  mixedEdits?: bool,
  since?: bool,
  ifRevision?: bool
}
```

## Operations

```lumen!
module sync {
  ---: Read one normalized issue by local native ID.
  ---extern.bdp.limits: SyncLimits
  ---bdp.path: issue/sync/fetchIssue
  readonly operation fetchIssue(target: SyncTarget) -> SyncIssue

  ---: Read visible issues, optionally since an inclusive modification time.
  ---extern.bdp.limits: SyncLimits
  ---bdp.path: issue/sync/fetchIssues
  readonly operation fetchIssues(since?: string) -> [SyncIssue]

  ---: Create one issue with optional links to existing peers.
  ---extern.bdp.limits: SyncLimits
  ---bdp.path: issue/sync/createIssue
  operation createIssue(fields: SyncCreate, dependencies?: [SyncDependency]) -> SyncIssue

  ---: Apply a field delta or explicit dependency edits to one issue.
  ---extern.bdp.limits: SyncLimits
  ---bdp.path: issue/sync/updateIssue
  operation updateIssue(
    target: SyncTarget,
    fields?: SyncChanges,
    addDependencies?: [SyncDependency],
    removeDependencies?: [SyncDependency],
    ifRevision?: string
  ) -> SyncIssue
}
```

## Requirements

### [sync-binding] Discover the installed operations

Use the independently pinned Issue authority URI for this experimental
module and its resolved dependencies. Match it exactly as required by
[Model](../../model/model.lumen.md#type-identity-use-the-authority-and-path-together).
A historical ResourceRef requires a trusted mapping of the full identity.
Resolve each relative member name, for example `sync/fetchIssue`, against
that authority. Reject ambiguous bindings. POST a
[Call](../../../protocol.lumen.md#s5-2) to the installed operation ID.
Use JSON Request and Reply. Reads need no key. For automated writes
verify keyed retry support on that particular installed operation.
No argument selects the service. The caller addresses each endpoint
directly. A service MUST NOT delegate a call based on a supplied reference.

### [sync-identity] Preserve correspondence

IDs MUST be valid local Protocol paths. Targets and peers MUST be unpinned.
Qualify a returned local reference with the service base before exporting it.
Use the pair of scope identity and local ID for correspondence. Verify scope
continuity on reconnect as required by [discovery](../../../protocol.lumen.md#s4-1).
A versioned result includes its resolved native revision. An unversioned
result omits it. A revision does not cover separately stored relationships.

If addresses can be reused, the provider MUST supply a stable, nonempty
`identifier` for the lifetime of the issue, unique within the scope. A
changed identity at a known address requires explicit rebinding. Never
pair by title, display URL or position in a collection. Keep mapping
state separately for each endpoint. Bind existing issues explicitly or
use the confirmed create receipt. Preserve other bindings on each edit.

### [sync-read] Observe the current state

`fetchIssue` returns one visible issue at the requested ID. Apply Protocol
404 and 410 rules for missing and retired targets. The full `fetchIssues` walk takes
`arguments: {}` and returns an unordered array of all visible current
issues, once per ID. A provider MUST finish its upstream pagination or
report failure. Do not truncate a successful result. Return an empty
array for an empty successful walk. No snapshot, stable order or history
is implied. Revisit the collection to find concurrent inserts. Confirm
known issues with point reads when the inventory lags. A missing row
or a failed read MUST NOT trigger a deletion or advance a baseline.

### [sync-incremental] Read changes to current issues

`updatedAt` is the native issue modification time when known. Never
substitute the observation time. Both it and `since` use valid Gregorian
UTC seconds in `YYYY-MM-DDTHH:MM:SSZ` form (years 0001–9999, seconds
00–59). Floor finer precision. Reject malformed or null bounds with
400 before dispatch. A valid unsupported bound receives 501.

`fetchIssues({since: t})` applies the same walk rules and returns only
issues with `updatedAt >= t`. Include all ties, including distinct edits
to the same issue seen on successive walks. Each walk returns only the
current observation per ID. A provider supporting this filter MUST supply
`updatedAt` on every inventory row and fail a walk it cannot complete.
An empty result gives no new watermark.

Keep a separate checkpoint per scope, binding and visibility context.
Start with a full walk. Advance only after the complete walk and durable
local application, using the greatest observed modification time, never
the client clock. Never regress the checkpoint. Retry inclusively with
overlap and compare identity and content even on equal timestamps.
A timestamp cannot establish completeness. Repeat full walks periodically
and after visibility changes to repair late arrivals, changes to links
that leave issue times unchanged and previously hidden issues. Absence
never authorizes removal. Use full walks for installations without the
verified optional argument or with `since: false`.

### [sync-conflicts] Resolve concurrent edits explicitly

Compare both sides with the last successfully applied state before
choosing a winner. Equal content needs no write. When both changed
and diverge, default to a conflict. An explicit policy may prefer the
local or remote value, or prefer the strictly newer comparable edit time.
If either time is missing, the clocks are incomparable or the times tie,
the newer policy MUST leave the conflict unresolved. Preserve the prior
baseline. Never use a timestamp as a revision guard or relax write safety.

### [sync-fields] Normalize without erasing information

`open` means outstanding work, `in_progress` active work, `deferred`
deliberately postponed work and `closed` terminal work, including canceled
work. A service with only open and closed states may collapse nonterminal
workflow states on read. Preserve the original workflow state on unrelated
edits. `blocked` is a manual impediment. True asserts it and false clears
only that assertion. Neither operation changes dependencies. Neither
closing a prerequisite nor adding an edge changes this field. A client
may combine the assertion with its own computed dependency state for display.

`issueType` describes work kind, independently of the native resource
type. Priority runs from 0 (highest) to 4. Assignee names are provider-local.
Require an explicit mapping before translating identities across systems.
Labels form an unordered set of distinct strings. Replace only managed
labels, preserving provider-owned markers. An empty set clears managed
labels. Nullable values clear on explicit null. An omitted optional value
on read conveys no observation. Clients MUST preserve local values for
unobserved fields. A supported manual flag MUST return false when clear.

### [sync-write] Apply explicit intent

Create requires a title and defaults to open, no description, no manual
impediment and no requested links. Other omitted fields use provider
defaults. Report the actual stored values. Use resolved peer references
for any initial links. When both nodes are new, obtain their identities
before requesting a link. Update requires a nonempty field delta or at
least one dependency edit. Omitted fields and links remain unchanged.
A successful write returns the observed normalized issue including its
native reference. Never synthesize success by echoing input. Never advance
a sync baseline on failure, ambiguous outcome or incomplete local apply.

### [sync-links] Address the dependency from either end

Each entry names the peer relative to this issue. Outgoing places this
issue at the source and incoming at the target. For A depending on B,
A reports outgoing Blocks to B and B reports incoming Blocks from A.
For C parenting A, C reports outgoing ParentChild to A and A reports
incoming ParentChild from C. Beads stores the child pointing to its
parent. Duplicates points from the duplicate to the original. Related is
symmetric and each side reports outgoing to the other. Use outgoing for
Related writes. Reject self-links, repeated edges and contradictory edits.
Resolve and authorize both endpoints before writing. Add ensures presence,
remove ensures absence. Do not silently replace a different parent.

Return visible supported incident edges when observed. Omission means
unknown. An empty array reports no visible supported links. Neither
authorizes unlink. Translate peers through confirmed bindings and defer
unresolved edges. Deduplicate by kind and ordered endpoint pair, ignoring
order for Related. Only an explicit removal may propagate deletion. This
version provides no automatic removal log.

### [sync-limits] Publish restrictions per member

Apply [operation limits](../../model/model.lumen.md#operation-limits-install-bind-restrictions-to-the-defining-contract)
with `limitsFor` matching the installed Issue version. Missing restrictions
on a verified installation mean full support. A legacy declaration without
that evidence gives no such guarantee.

| Limit | Meaning |
| --- | --- |
| fields | Allowed field names for reading or writing. Reads must include title, description and status. Create must accept title. |
| statuses | Observable or accepted status values. Create includes open. |
| dependencyKinds | Kinds visible on reads or accepted on writes. Empty means none. |
| maxDependencyEdits | Maximum combined number of additions and removals per write, including initial links. Zero disallows link edits. |
| mixedEdits | False forbids changing fields and links together. |
| since | False forbids the optional fetchIssues time bound. Applies only to that member. |
| ifRevision | False forbids the update guard. |

Write-only restrictions have no effect on reads. The update guard has no
effect on other members. Write limits constrain inputs. Results use the
point read contract. Reject unsupported requests before effects. Do not
silently split a combined request into weaker calls.

### [sync-safety] Refuse unsafe writes and recover uncertain ones

Use the [Protocol dispatch boundary](../../../protocol.lumen.md#s5-2).
Malformed arguments receive a bare 400 Problem. A valid request for an
unsupported feature, including an unenforceable guard, receives 501
`capability-not-supported` before effects. A supported `ifRevision` MUST
compare the target revision atomically with the edit. A mismatch yields
a 412 `precondition-failed` Reply fault without mutation. Never drop a
guard. Require explicit single-writer selection for unguarded sync.

Advertise atomic execution only when guaranteed. On partial or uncertain
execution return a fault and require readback. Before recording a new intent or dispatching an automated write, require
`idempotency: true` on the selected member. This includes link edits on
`updateIssue`. Missing or false support prevents dispatch. If support
disappears after a lost reply, retain the unresolved intent and do not
retry until support and journal continuity are reestablished.
Supply a key for both writes and
apply [the retry rules](../../../protocol.lumen.md#s5-8), including original
receipt replay, authorization checks, durable intent before external
effects, conflicting reuse refusal and 503 on unresolved retry. A caller
MUST preserve the original key and payload. If journal continuity for
the principal cannot be established, keep the write pending.
A proven pre-dispatch refusal of the original attempt may retire its intent. A refusal on a retry cannot by itself
establish that the original attempt had no effect. Complete
interrupted local application from the receipt without reissuing effects.

## GitHub experiment profile

One repository is one scope. Exclude pull requests. Use decimal issue
numbers as local IDs and the immutable numeric GitHub issue ID as a
string in `identifier`. Use the HTML issue URL for display. Reserve
`status::blocked` for the manual flag. Exclude it from ordinary labels
and reject attempts to set it through that array. Preserve the flag
on label-only writes and all other labels on flag-only writes. Reject
unsupported assignments and unrepresentable edits before mutation.

| Member | Supported fields | Statuses | Link kinds |
| --- | --- | --- | --- |
| fetchIssue, fetchIssues | title, description, status, blocked, assignee, labels | open, closed | Blocks, ParentChild |
| createIssue | same | open | none |
| updateIssue | same | open, closed | Blocks, ParentChild |

Return GitHub `updated_at` as `updatedAt` and support inclusive `since`.
This profile permits at most one link edit per update, no mixed edits,
no guard and no initial links. It requires a single writer. The authority
pin identifies a contract, never a credential or proof of journal continuity.
