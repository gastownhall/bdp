# v0 bridge — extraction readiness report

Input: vendored `openapi.v0.yaml` @ gastownhall/beads c9d5848a9 (sha256 f0619771), OpenAPI 3.0.3.

## Operation set: 46 operations
- distinct operationIds: 46
- operations without an operationId: 0 
- methods: {'POST': 20, 'GET': 22, 'DELETE': 2, 'PUT': 1, 'PATCH': 1}
- **check op-set == 46: PASS**

## Failure types (409-only rule): 12/46 ops
- shared registry = 14 distinct 409 codes: ['already_claimed', 'already_exists', 'dependency_cycle', 'dependency_exists', 'events_journal_disabled', 'issue_pinned', 'lease_not_held', 'not_assignee', 'not_claimable', 'not_closable', 'not_releasable', 'notes_overwrite_refused', 'precondition_failed', 'template_read_only']
  - `addDependencies` → ['dependency_cycle', 'dependency_exists']
  - `applyBatch` → ['already_claimed', 'already_exists', 'dependency_cycle', 'dependency_exists', 'issue_pinned', 'not_assignee', 'not_closable', 'notes_overwrite_refused', 'precondition_failed', 'template_read_only']
  - `claimIssue` → ['already_claimed', 'not_claimable']
  - `closeIssue` → ['issue_pinned', 'not_assignee', 'not_closable', 'precondition_failed', 'template_read_only']
  - `createIssue` → ['already_exists', 'dependency_cycle']
  - `deleteIssues` → ['precondition_failed']
  - `heartbeatIssue` → ['already_claimed', 'lease_not_held']
  - `listEvents` → ['events_journal_disabled']
  - `releaseIssue` → ['already_claimed', 'not_releasable', 'precondition_failed']
  - `reopenIssue` → ['precondition_failed']
  - `updateIssue` → ['already_claimed', 'dependency_cycle', 'dependency_exists', 'not_claimable', 'not_closable', 'notes_overwrite_refused', 'precondition_failed', 'template_read_only']
  - `watchEvents` → ['events_journal_disabled']

## Consumer requirements
- param/body names needing a wire-name in metadata (not a Lumen identifier): 1
  - `watchEvents`: `Last-Event-ID` (header)
- param/body name collisions within an op (brief says none expected): 0 

## Streaming ops (source, not callable via `call`): ['watchEvents']

## Per-operation shape

| operationId | method | path | #params | #body | success | failure |
|---|---|---|---|---|---|---|
| `addComment` | POST | `/v0/beads/issues/{id}/comments` | 1 | 2 | Comment | — |
| `addDependencies` | POST | `/v0/beads/dependencies:add` | 0 | 2 | AddDependenciesResponse | dependency_cycle,dependency_exists |
| `advanceMolecule` | POST | `/v0/beads/issues/{id}:advanceMolecule` | 1 | 2 | AdvanceMoleculeResponse | — |
| `applyBatch` | POST | `/v0/beads/issues:batchApply` | 0 | 5 | ApplyBatchResponse | already_claimed,already_exists,dependency_cycle,dependency_exists,issue_pinned,not_assignee,not_closable,notes_overwrite_refused,precondition_failed,template_read_only |
| `batchCloseIssues` | POST | `/v0/beads/issues:batchClose` | 0 | 5 | BatchCloseResponse | — |
| `batchCreateIssues` | POST | `/v0/beads/issues:batchCreate` | 0 | 2 | BatchCreateResponse | — |
| `batchGetIssues` | POST | `/v0/beads/issues:batchGet` | 0 | 1 | BatchGetIssuesResult | — |
| `claimIssue` | POST | `/v0/beads/issues/{id}:claim` | 1 | 1 | ClaimResponse | already_claimed,not_claimable |
| `claimNextIssue` | POST | `/v0/beads/issues:claimNext` | 16 | 1 | ClaimNextResponse | — |
| `closeIssue` | POST | `/v0/beads/issues/{id}:close` | 1 | 6 | CloseIssueResponse | issue_pinned,not_assignee,not_closable,precondition_failed,template_read_only |
| `compareAndSetMetadata` | POST | `/v0/beads/issues/{id}:casMetadata` | 1 | 4 | CompareAndSetMetadataResponse | — |
| `countDependencyEdges` | GET | `/v0/beads/dependencies:count` | 4 | 0 | EdgeCounts | — |
| `countIssues` | GET | `/v0/beads/issues:count` | 31 | 0 | IssueCount | — |
| `countReadyWork` | GET | `/v0/beads/ready:count` | 15 | 0 | ReadyCount | — |
| `createIssue` | POST | `/v0/beads/issues` | 0 | 30 | Issue | already_exists,dependency_cycle |
| `deleteIssues` | POST | `/v0/beads/issues:delete` | 0 | 6 | DeleteIssuesResult | precondition_failed |
| `forgetMemory` | DELETE | `/v0/beads/memories/{key}` | 1 | 0 | Memory | — |
| `getContext` | GET | `/v0/beads/context` | 0 | 0 | ContextResponse | — |
| `getDependencyTree` | GET | `/v0/beads/dependencies/tree` | 4 | 0 | DependencyTreePage | — |
| `getIssue` | GET | `/v0/beads/issues/{id}` | 4 | 0 | IssueDetails | — |
| `getMemory` | GET | `/v0/beads/memories/{key}` | 1 | 0 | Memory | — |
| `getSetting` | GET | `/v0/beads/config/{key}` | 1 | 0 | Setting | — |
| `getStats` | GET | `/v0/beads/stats` | 2 | 0 | StatsResponse | — |
| `health` | GET | `/healthz` | 0 | 0 | Health | — |
| `heartbeatIssue` | POST | `/v0/beads/issues/{id}:heartbeat` | 1 | 1 | HeartbeatIssueResponse | already_claimed,lease_not_held |
| `listBlockedIssues` | GET | `/v0/beads/blocked` | 4 | 0 | BlockedPage | — |
| `listBlockingAnnotations` | GET | `/v0/beads/dependencies/blocking` | 2 | 0 | BlockingAnnotations | — |
| `listDependencies` | GET | `/v0/beads/dependencies` | 2 | 0 | DependencyEdges | — |
| `listDependencyCycles` | GET | `/v0/beads/dependencies/cycles` | 0 | 0 | CyclesPage | — |
| `listEvents` | GET | `/v0/beads/events` | 2 | 0 | EventsPage | events_journal_disabled |
| `listIssues` | GET | `/v0/beads/issues` | 54 | 0 | IssuesPage | — |
| `listMemories` | GET | `/v0/beads/memories` | 1 | 0 | MemoriesPage | — |
| `listReadyWork` | GET | `/v0/beads/ready` | 18 | 0 | ReadyPage | — |
| `listRelatedIssues` | GET | `/v0/beads/issues/{id}/related` | 3 | 0 | RelatedIssues | — |
| `listSettings` | GET | `/v0/beads/config` | 0 | 0 | SettingsPage | — |
| `queryIssues` | GET | `/v0/beads/issues:query` | 5 | 0 | QueryPage | — |
| `reclaimIssues` | POST | `/v0/beads/issues:reclaim` | 0 | 9 | ReclaimIssuesResult | — |
| `releaseIssue` | POST | `/v0/beads/issues/{id}:release` | 1 | 3 | ReleaseIssueResponse | already_claimed,not_releasable,precondition_failed |
| `rememberMemory` | POST | `/v0/beads/memories` | 0 | 2 | RememberedMemory | — |
| `removeDependency` | POST | `/v0/beads/dependencies:remove` | 0 | 3 | RemoveDependencyResponse | — |
| `reopenIssue` | POST | `/v0/beads/issues/{id}:reopen` | 1 | 3 | ReopenIssueResponse | precondition_failed |
| `setSetting` | PUT | `/v0/beads/config/{key}` | 1 | 1 | Setting | — |
| `sweepIssues` | POST | `/v0/beads/issues:sweep` | 0 | 9 | SweepResult | — |
| `unsetSetting` | DELETE | `/v0/beads/config/{key}` | 1 | 0 | RemovedSetting | — |
| `updateIssue` | PATCH | `/v0/beads/issues/{id}` | 1 | 11 | UpdateIssueResponse | already_claimed,dependency_cycle,dependency_exists,not_claimable,not_closable,notes_overwrite_refused,precondition_failed,template_read_only |
| `watchEvents` | GET | `/v0/beads/events:watch` | 2 | 0 | string (stream) | events_journal_disabled |

## Component schemas: 101
