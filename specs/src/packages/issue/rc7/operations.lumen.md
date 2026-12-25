# Issue operations

See [issue](issue.lumen.md) for field ownership, atomicity and read semantics.

```lumen!
using model
using core
```

## listReadyWork

```lumen!
---: List ready issues that match the filters.
---extern.cli.name: "ready"
---bdp.path: issue/ready
readonly operation listReadyWork(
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

## countReadyWork

```lumen!
---: Count ready issues that match the filters.
---extern.cli.name: "ready-count"
---bdp.path: issue/ready-count
readonly operation countReadyWork(
    ---: Only count issues of this type.
    type?: PathString,

    ---: Leave out issues of this type.
    excludeType?: PathString
  )
  ---: The count.
  -> integer
```

## listBlockedIssues

```lumen!
---: List directly or indirectly blocked issues.
---extern.cli.name: "blocked"
---bdp.path: issue/blocked
readonly operation listBlockedIssues(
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

## getContext

```lumen!
---: Read the working context for an actor.
---extern.cli.name: "context"
---bdp.path: issue/context
readonly operation getContext(
    ---: The actor to shape the context for.
    ---extern.cli.short: a
    assignee?: string
  )
  ---: The context, as an open representation.
  -> rep<any>
```

## getStats

```lumen!
---: Summarize issue status and workload.
---extern.cli.name: "stats"
---bdp.path: issue/stats
readonly operation getStats()
  -> rep<any>
```

## Claim ownership

### Requirements

#### [issue-claim-actor] Establish one effective actor

For `claimIssue`, `claimNextIssue`, `heartbeatIssue` and an
ownership-dependent `releaseIssue`, the service MUST establish one
effective actor under its identity policy. A service-approved local
identity qualifies. Caller assertions alone grant no authority. Neither
the order of provenance principals nor an `ifAssignee` argument selects
the actor. Apply this rule even when the scope does not record provenance.

Keep authentication, authorization and [dispatch](../../../protocol.lumen.md#s5-2)
checks independent. A refusal before dispatch remains a bare Problem.
When an otherwise permitted invocation runs without a unique effective
actor, return the declared `actor-required` failure without changing any
Issue, assignment, lease or revision. This includes an ambiguous actor.
Use a [failure Reply](../../../protocol.lumen.md#s5-4) with HTTP 409.
The error carries no identity details.

With one effective actor apply the existing operation rules. For example,
on an active lease held by Alice, a heartbeat or owner-only release by
Bob fails with `not-owner`, even if Bob supplies Alice's name as the
expected assignee on release. A claim by Bob on that Issue still fails
with `already-claimed`. No failed ownership check changes the claim.

## claimIssue

```lumen!
---: Claim an issue for the caller.
---extern.cli.name: "claim"
---bdp.path: issue/claim
operation claimIssue(
    ---: The issue to claim.
    ---extern.cli.positional: 0
    issue: ref<Issue>
  )
  ---: The claimed issue.
  -> Result<rep<Issue>, ClaimError>
```

## claimNextIssue

```lumen!
---: Claim the next matching ready issue.
---extern.cli.name: "claim-next"
---bdp.path: issue/claim-next
operation claimNextIssue(
    ---: Only claim an issue of this type.
    ---extern.cli.flag: type
    type?: PathString
  )
  ---: The claimed issue.
  -> Result<rep<Issue>, ClaimNextError>
```

## releaseIssue

```lumen!
---: Release the current claim.
---extern.cli.name: "unclaim"
---bdp.path: issue/unclaim
operation releaseIssue(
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

## heartbeatIssue

```lumen!
---: Renew the current claim lease.
---extern.cli.name: "heartbeat"
---bdp.path: issue/heartbeat
operation heartbeatIssue(
    ---: The claimed issue.
    ---extern.cli.positional: 0
    issue: ref<Issue>
  )
  ---: The issue, with its lease extended.
  -> Result<rep<Issue>, HeartbeatError>
```

## closeIssue

```lumen!
---: Close an issue after checking blockers, children and claims.
---extern.cli.name: "close"
---bdp.path: issue/close
operation closeIssue(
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

## reopenIssue

```lumen!
---: Reopen a closed issue.
---extern.cli.name: "reopen"
---bdp.path: issue/reopen
operation reopenIssue(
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

### Requirements

#### [issue-reopen-reason] Retain a supplied reason with the transition

When `reopenIssue` succeeds with a supplied `reason` and the scope
supports [provenance](../../../protocol.lumen.md#s2-4), the service
MUST store the exact text under the literal key `issue.reopenReason`
in the resulting state's `provenance.metadata`. Preserve the caller's
message and unrelated provenance metadata. If the caller supplied a
different value for that key in `Request.provenance.metadata`, refuse
before any effects. On a versioned scope, reading the reopening
revision after later edits MUST still return the original reason.

For example, a caller can supply a message independently of the reason.

```json
{
  "arguments": {"issue": {"id": "bugs/42"}, "reason": "Regression on retry"},
  "provenance": {"message": "Review build 8", "metadata": {"build": 8}}
}
```

The committed provenance then includes the following fields.

```json
{
  "message": "Review build 8",
  "metadata": {"build": 8, "issue.reopenReason": "Regression on retry"}
}
```

A scope without provenance MAY retain the supplied reason in a durable
implementation-specific record associated with this transition, such
as an audit entry. This fallback does not authorize accepting caller
provenance on that scope. If the service cannot retain the supplied
reason, it MUST refuse before reopening the issue. An omitted reason
requires no reason record.

## deferIssue

```lumen!
---: Defer work until the requested time.
---extern.cli.name: "defer"
---bdp.path: issue/defer
operation deferIssue(
    ---: The issue to defer.
    ---extern.cli.positional: 0
    issue:  ref<Issue>,

    ---: When it returns to ready work. Omit it to defer indefinitely.
    ---extern.cli.positional: 1
    until?: Timestamp
  )
  ---: The deferred issue.
  -> rep<Issue>
```

## reclaimIssues

```lumen!
---: Reclaim issues with expired leases.
---extern.cli.name: "reclaim"
---bdp.path: issue/reclaim
operation reclaimIssues(
    ---: Only reclaim issues matching this filter.
    where?: Filter
  )
  ---: The reclaimed issues.
  -> [ rep<Issue> ]
```

## addDependency

```lumen!
---: Add an outgoing dependency and return the source Issue.
---extern.cli.name: "dep add"
---bdp.path: issue/dep/add
operation addDependency(
    ---: The issue that owns the dependency.
    ---extern.cli.positional: 0
    source:     ref<Issue>,

    ---: The target Issue.
    ---extern.cli.positional: 1
    target: ref<Issue>,

    ---: Concrete dependency type. Defaults to blocks.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?: DependencyTypeName,

    ---: The conversation grouping.
    ---extern.cli.hidden: true
    threadId?:  text,
    ---: Dependency data including gate settings for waits-for.
    ---extern.cli.hidden: true
    metadata?: Metadata
  )
  -> Result<rep<Issue>, DepAddError>
```

## removeDependency

```lumen!
---: Remove a dependency by its endpoints and return the source Issue.
---extern.cli.name: "dep remove"
---bdp.path: issue/dep/remove
operation removeDependency(
    ---: The dependent issue.
    ---extern.cli.positional: 0
    source: ref<Issue>,

    ---: What it depended on.
    ---extern.cli.positional: 1
    target: ref<Issue>
  )
  -> rep<Issue>
```

## listDependencies

```lumen!
---: List dependency values together with their source references.
---extern.cli.name: "dep edges"
---bdp.path: issue/dep/edges
readonly operation listDependencies(
    ---: The issue whose edges to list.
    ---extern.cli.positional: 0
    source?: ref<Issue>,

    ---: Only edges of this exact concrete type.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?: DependencyTypeName
  )
  -> [DependencyEntry]
```

## countDependencyEdges

```lumen!
---: Count matching outgoing dependency entries.
---extern.cli.name: "dep count"
---bdp.path: issue/dep/count
readonly operation countDependencyEdges(
    ---: Only edges from this issue.
    source?: ref<Issue>,

    ---: Only edges of this exact concrete type.
    type?: DependencyTypeName
  )
  ---: The count.
  -> integer
```

## listRelatedIssues

```lumen!
---: List target issues reached through matching dependencies.
---extern.cli.name: "dep list"
---bdp.path: issue/dep/list
readonly operation listRelatedIssues(
    ---: The issue to start from.
    ---extern.cli.positional: 0
    source: ref<Issue>,

    ---: Only follow edges of this exact concrete type.
    ---extern.cli.short: t
    ---extern.cli.flag: type
    type?: DependencyTypeName
  )
  ---: The related issues.
  -> [ rep<Issue> ]
```

## getDependencyTree

```lumen!
---: Walk outgoing dependencies in breadth-first order.
---extern.cli.name: "dep tree"
---bdp.path: issue/dep/tree
readonly operation getDependencyTree(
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

## listDependencyCycles

```lumen!
---: Find cycles in the scheduling graph.
---extern.cli.name: "dep cycles"
---bdp.path: issue/dep/cycles
readonly operation listDependencyCycles()
  -> [ [ rep<Issue> ] ]
```

## listBlockingDependencies

```lumen!
---: List the entries that directly block an issue.
---extern.cli.name: "blocking-annotations"
---bdp.path: issue/listBlockingDependencies
readonly operation listBlockingDependencies(
    ---: Only the blockers of this issue.
    ---extern.cli.flag: issue
    issue?: ref<Issue>
  )
  -> [DependencyEntry]
```

## ClaimError

```lumen!
---: Domain refusals of `claimIssue`.
type ClaimError is union {
  ---: The service could not establish a single effective actor.
  actorRequired {}
  ---: Already claimed by another worker.
  alreadyClaimed {}
  ---: The issue is closed.
  closed {}
}
```

## ClaimNextError

```lumen!
---: Domain refusals of `claimNextIssue`.
type ClaimNextError is union {
  ---: The service could not establish a single effective actor.
  actorRequired {}
  ---: No issue is ready to claim.
  noneReady {}
}
```

## ReleaseError

```lumen!
---: Domain refusals of `releaseIssue`.
type ReleaseError is union {
  ---: The service could not establish a single effective actor.
  actorRequired {}
  ---: The issue is not claimed.
  notClaimed {}
  ---: The caller is not the current owner.
  notOwner {}
}
```

## HeartbeatError

```lumen!
---: Domain refusals of `heartbeatIssue`.
type HeartbeatError is union {
  ---: The service could not establish a single effective actor.
  actorRequired {}
  ---: The issue is not claimed.
  notClaimed {}
  ---: The caller is not the current owner.
  notOwner {}
  ---: The claim lease has expired.
  leaseExpired {}
}
```

## CloseError

```lumen!
---: Domain refusals of `closeIssue`.
type CloseError is union {
  ---: The issue is already closed.
  alreadyClosed {}
  notAssignee {}
  directBlockers { blockers: set<ref<Issue>> }
  ---: The number of open children preventing closure.
  notClosable { openChildren: integer }
}
```

## ReopenError

```lumen!
---: Domain refusal of `reopenIssue`.
type ReopenError is union {
  ---: The issue is not closed.
  notClosed {}
}
```

## DepAddError

```lumen!
---: Domain refusals of `addDependency`.
type DepAddError is union {
  ---: The edge would create a cycle in an acyclic graph.
  wouldCycle    { source: ref<Issue>, blocker: ref<Issue>, blockerIsAncestor: bool }
  existingParent {}
  selfLink {}
  ---: The pair already has a different kind.
  alreadyExists { existingType: PathString, requestedType: PathString }
}
```
