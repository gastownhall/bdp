# asdesired: the operations bd's commands should call

This is the Stage 2 working file (donnabox/beads#392). It sits beside `asbuilt.lumen.md` and lists every bd command that touches the store, with the asbuilt (v0) operations it calls today. Each command becomes ONE package operation: one command, one round trip.

The list is measured, not hand-written, by `scripts/stage2-audit/` on donnabox/beads#392 (`replay.py`, then `analyze.py`, then `gen_asdesired.py`). Every command shape gc and its packs issue (the served corpus), plus probes for the commands the corpus misses, was replayed over BDP against `bd serve`, and a proxy recorded each call. `getContext` is left out: it opens nearly every command, and its replacement is designed separately (see *Before the first operation*).

> **Todo** — This skeleton carries no declarations yet. A section gains a ` ```lumen! ` draft only where its operation is new or changes; where an existing package operation already fits, the section links to it. Approved drafts move to their package file.

## How to read a section

- **Calls today:** the asbuilt operations the command calls, in order, one line per distinct sequence, with how many runs took it.
- **Pattern:** why a compound command makes more than one call.
  - **A**: it looks each issue up (`getIssue`) and then acts. Ruled (2026-12-11): a package operation takes the id as given and resolves it on the server, so the lookup goes away.
  - **B**: it reads settings (`getSetting`, `listSettings`) and then acts. Ruled (2026-12-11): the server applies its own config, so the read goes away.
  - **A+B**: both, then one action.
  - **fan-out**: it repeats one read per item, which a many-item operation replaces.
  - **workflow**: a real multi-step workflow. It needs its own designed operation.
- **Successor:** the package operation the plan's ledger names for the asbuilt call that does the work. "none yet" means no package operation is declared for it.

## Before the first operation: the operation-signature read

Ruled 2026-12-11:

- **The read is Core `show`.** `GET /sys/packages/<binding>/<name>` returns the `Operation` resource: its signature, its effect markers and its bead metadata. Core already says an Operation is a resource that `show` reads. There is no new operation and no Core change. `bd serve` gains the route, which serves the descriptor that `stdlib/reflect` already builds.
- **bd caches the descriptor.** It reads the descriptor again only when its copy is cold or the service says the operation changed, so a command stays one round trip. The server still validates every call, so a stale copy can only produce a worse error message, never wrong behavior.
- **Over BDP, bd stops calling `getContext`.** Capabilities come from discovery, and the project pin comes from `/sys/capabilities` metadata (gastownhall/bdp#689). `getContext` stays in asbuilt for v0.
- **Help text, for now, lives in the bead's metadata.** It moves to Core when gastownhall/bdp#873 lands:
  - an operation's `about` text is `metadata.about`;
  - each parameter has a bag, `metadata.parameters.<name>` = `{ "about": …, "extern": { "cli": { "positional", "flag", "short", "default", "hidden" } } }`;
  - the operation-level `extern.cli` keeps `mount`, `name`, `aliases` and `hidden`;
  - a BeadType does the same, with `metadata.about` and `metadata.properties.<name>`;
  - CLI short help is the first sentence of `about`.

## Compound commands

32 commands make two or more asbuilt calls in at least one run.

### `bd assign`

- **Asbuilt ops called:** `getIssue`, `updateIssue`
- **Pattern:** A
- **Successor:** `patch`
- **Calls today:**
  - `getIssue` → `updateIssue`

### `bd children`

- **Asbuilt ops called:** `listSettings`, `listIssues`
- **Pattern:** B ×2
- **Successor:** `stdlib/listResources`
- **Calls today:**
  - `listSettings` → `listIssues` ×2

### `bd close`

- **Asbuilt ops called:** `getIssue`, `batchCloseIssues`, `closeIssue`
- **Pattern:** A ×8
- **Successor:** `stdlib/batch`, `issue/close`
- **Calls today:**
  - `getIssue` → `batchCloseIssues` ×5
  - `getIssue` → `getIssue` → `batchCloseIssues` ×2
  - `getIssue` → `closeIssue` (exited 13)

### `bd comment`

- **Asbuilt ops called:** `getIssue`, `addComment`
- **Pattern:** A
- **Successor:** `issue/comment`
- **Calls today:**
  - `getIssue` → `addComment`

### `bd comments`

- **Asbuilt ops called:** `getIssue`
- **Pattern:** fan-out ×2
- **Successor:** `show`
- **Calls today:**
  - `getIssue` → `getIssue` ×2

### `bd comments add`

- **Asbuilt ops called:** `getIssue`, `addComment`
- **Pattern:** A
- **Successor:** `issue/comment`
- **Calls today:**
  - `getIssue` → `addComment`

### `bd create`

- **Asbuilt ops called:** `getSetting`, `getIssue`, `createIssue`, `listSettings`, `applyBatch`
- **Pattern:** B ×5, A+B ×3, A
- **Successor:** `create`, `stdlib/batch`
- **Calls today:**
  - `getSetting` → `getSetting` → `createIssue` ×5
  - `getSetting` → `getSetting` → `getIssue` → `createIssue`
  - `getIssue` → `createIssue`
  - `listSettings` → `getSetting` → `getSetting` → `getIssue` → `getIssue` → `getIssue` → `applyBatch`
  - `listSettings` → `getSetting` → `getSetting` → `getIssue` → `getIssue` → `applyBatch`
  - `createIssue`
  - (no call) (exited 1)

### `bd delete`

- **Asbuilt ops called:** `getIssue`, `deleteIssues`
- **Pattern:** A ×6
- **Successor:** `stdlib/deleteMany`
- **Calls today:**
  - `getIssue` → `deleteIssues` ×3
  - `getIssue` → `getIssue` → `deleteIssues` ×2
  - `getIssue` → `deleteIssues` (exited 13)

### `bd dep add`

- **Asbuilt ops called:** `getIssue`, `addDependencies`, `listDependencyCycles`
- **Pattern:** workflow ×2
- **Successor:** `issue/dep/add`, `issue/dep/cycles`
- **Calls today:**
  - `getIssue` → `getIssue` → `addDependencies` → `listDependencyCycles` ×2

### `bd dep list`

- **Asbuilt ops called:** `getIssue`, `listRelatedIssues`, `listDependencies`
- **Pattern:** workflow, A
- **Successor:** `stdlib/graph`, `issue/dep/list`
- **Calls today:**
  - `getIssue` → `listRelatedIssues` → `listDependencies`
  - `getIssue` → `listRelatedIssues`
  - `listDependencies`

### `bd dep remove`

- **Asbuilt ops called:** `getIssue`, `listDependencies`, `removeDependency`
- **Pattern:** workflow ×2
- **Successor:** `issue/dep/list`, `issue/dep/remove`
- **Calls today:**
  - `getIssue` → `listDependencies` → `removeDependency` → `getIssue` → `getIssue`
  - `getIssue` → `listDependencies` → `removeDependency`

### `bd dep tree`

- **Asbuilt ops called:** `getIssue`, `getDependencyTree`
- **Pattern:** A ×2
- **Successor:** `issue/dep/tree`
- **Calls today:**
  - `getIssue` → `getDependencyTree` ×2

### `bd export`

- **Asbuilt ops called:** `listIssues`, `listDependencies`, `getIssue`, `getSetting`, `listMemories`
- **Pattern:** workflow ×2
- **Successor:** `stdlib/listResources`, `issue/dep/list`, `memory/memories`
- **Calls today:**
  - `listIssues` → `listDependencies` → `getIssue` → `getSetting` → `getSetting` → `listMemories`
  - `listIssues` → `listDependencies` → `listDependencies` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getSetting` → `getSetting`

### `bd gate add-waiter`

- **Asbuilt ops called:** `getIssue`, `updateIssue`
- **Pattern:** A
- **Successor:** `patch`
- **Calls today:**
  - `getIssue` → `updateIssue`

### `bd gate check`

- **Asbuilt ops called:** `queryIssues`, `closeIssue`
- **Pattern:** workflow
- **Successor:** `stdlib/query`, `issue/close`
- **Calls today:**
  - `queryIssues` ×3
  - `queryIssues` → `closeIssue` → `closeIssue`

### `bd gate create`

- **Asbuilt ops called:** `getIssue`, `createIssue`
- **Pattern:** A
- **Successor:** `create`
- **Calls today:**
  - `getIssue` → `createIssue`

### `bd graph`

- **Asbuilt ops called:** `getIssue`, `listDependencies`
- **Pattern:** A
- **Successor:** `issue/dep/list`
- **Calls today:**
  - `getIssue` → `listDependencies`

### `bd heartbeat`

- **Asbuilt ops called:** `getIssue`, `heartbeatIssue`
- **Pattern:** A ×5
- **Successor:** `issue/heartbeat`
- **Calls today:**
  - `getIssue` → `heartbeatIssue` (exited 1) ×3
  - `getIssue` → `heartbeatIssue` ×2

### `bd label add`

- **Asbuilt ops called:** `getIssue`, `updateIssue`
- **Pattern:** A ×2
- **Successor:** `patch`
- **Calls today:**
  - `getIssue` → `updateIssue` ×2

### `bd label remove`

- **Asbuilt ops called:** `getIssue`, `updateIssue`
- **Pattern:** A
- **Successor:** `patch`
- **Calls today:**
  - `getIssue` → `updateIssue`

### `bd list`

- **Asbuilt ops called:** `listSettings`, `listIssues`, `listDependencies`
- **Pattern:** B ×26, workflow ×2
- **Successor:** `stdlib/listResources`, `issue/dep/list`
- **Calls today:**
  - `listSettings` → `listIssues` ×26
  - `listSettings` → `listIssues` → `listDependencies` ×2

### `bd mol burn`

- **Asbuilt ops called:** `getIssue`, `listDependencies`, `deleteIssues`, `getSetting`
- **Pattern:** workflow ×2
- **Successor:** `issue/dep/list`, `stdlib/deleteMany`
- **Calls today:**
  - `getIssue` → `getIssue` → `getIssue` → `getIssue` → `listDependencies` → `listDependencies` → `deleteIssues`
  - `getIssue` → `getSetting` → `getSetting` (exited 1)

### `bd mol current`

- **Asbuilt ops called:** `listIssues`, `listDependencies`, `batchGetIssues`, `listRelatedIssues`, `getIssue`
- **Pattern:** workflow ×3
- **Successor:** `stdlib/listResources`, `issue/dep/list`, `stdlib/showMany`, `stdlib/graph`
- **Calls today:**
  - `listIssues` → `listDependencies` → `listDependencies` → `batchGetIssues` → `batchGetIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listDependencies` → `batchGetIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listDependencies` ×2
  - `getIssue` → `batchGetIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listDependencies`

### `bd mol distill`

- **Asbuilt ops called:** `getIssue`, `listDependencies`
- **Pattern:** workflow
- **Successor:** `issue/dep/list`
- **Calls today:**
  - `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `listDependencies` → `listDependencies` → `listDependencies`

### `bd mol progress`

- **Asbuilt ops called:** `getIssue`, `batchGetIssues`, `listRelatedIssues`
- **Pattern:** workflow
- **Successor:** `stdlib/showMany`, `stdlib/graph`
- **Calls today:**
  - `getIssue` → `batchGetIssues` → `listRelatedIssues`

### `bd mol squash`

- **Asbuilt ops called:** `getIssue`, `listDependencies`, `deleteIssues`, `createIssue`, `closeIssue`, `updateIssue`
- **Pattern:** workflow ×2
- **Successor:** `issue/dep/list`, `stdlib/deleteMany`, `create`, `issue/close`, `patch`
- **Calls today:**
  - `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `getIssue` → `listDependencies` → `listDependencies` → `listDependencies` → `deleteIssues` → `createIssue` → `closeIssue` → `deleteIssues` → `closeIssue` → `updateIssue`
  - `getIssue` → `getIssue` → `getIssue` → `getIssue` → `listDependencies` → `listDependencies` → `deleteIssues` → `createIssue` → `closeIssue` → `deleteIssues` → `closeIssue` → `updateIssue`

### `bd promote`

- **Asbuilt ops called:** `getIssue`, `updateIssue`, `addComment`
- **Pattern:** workflow
- **Successor:** `patch`, `issue/comment`
- **Calls today:**
  - `getIssue` → `updateIssue` → `addComment`

### `bd ready`

- **Asbuilt ops called:** `listReadyWork`, `getIssue`, `batchGetIssues`, `listRelatedIssues`, `listDependencies`, `claimNextIssue`
- **Pattern:** workflow
- **Successor:** `issue/ready`, `stdlib/showMany`, `stdlib/graph`, `issue/dep/list`, `issue/claim-next`
- **Calls today:**
  - `listReadyWork` ×11
  - `getIssue` → `batchGetIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listRelatedIssues` → `listDependencies`
  - `claimNextIssue`

### `bd reopen`

- **Asbuilt ops called:** `getIssue`, `reopenIssue`
- **Pattern:** A ×2
- **Successor:** `issue/reopen`
- **Calls today:**
  - `getIssue` → `reopenIssue` ×2

### `bd set-state`

- **Asbuilt ops called:** `getIssue`, `createIssue`, `updateIssue`
- **Pattern:** workflow
- **Successor:** `create`, `patch`
- **Calls today:**
  - `getIssue` → `createIssue` → `updateIssue`

### `bd show`

- **Asbuilt ops called:** `getIssue`, `queryIssues`
- **Pattern:** fan-out ×3, workflow
- **Successor:** `stdlib/query`
- **Calls today:**
  - `getIssue` ×4
  - `getIssue` → `getIssue` → `getIssue` → `getIssue`
  - `queryIssues` → `getIssue`
  - `getIssue` (exited 1)
  - `getIssue` → `getIssue` → `getIssue`
  - `getIssue` → `getIssue`

### `bd update`

- **Asbuilt ops called:** `getIssue`, `updateIssue`
- **Pattern:** A ×29, workflow
- **Successor:** `patch`
- **Calls today:**
  - `getIssue` → `updateIssue` ×23
  - `getIssue` → `updateIssue` (exited 13) ×4
  - `getIssue` → `updateIssue` (exited 1) ×2
  - `getIssue` → `updateIssue` → `getIssue` → `updateIssue`

## 1:1 commands

25 commands make exactly one asbuilt call.

| command | asbuilt op | successor | runs |
|---|---|---|---|
| `bd blocked` | `listBlockedIssues`, `listBlockingAnnotations` | `issue/blocked`, `issue/blocking-annotations` | 6 |
| `bd config get` | `getSetting` | `ops/config/get` | 2 |
| `bd config list` | `listSettings` | `ops/config/list` | 1 |
| `bd config set` | `setSetting` | `ops/config/set` | 1 |
| `bd config unset` | `unsetSetting` | `ops/config/unset` | 1 |
| `bd count` | `countIssues` | `stdlib/count` | 3 |
| `bd defer` | `getIssue` | `show` | 1 |
| `bd dep cycles` | `listDependencyCycles` | `issue/dep/cycles` | 1 |
| `bd forget` | `forgetMemory` | `memory/forget` | 1 |
| `bd gate list` | `queryIssues` | `stdlib/query` | 2 |
| `bd history` | `getIssue` | `show` | 1 (a run exited nonzero; its sequence may be cut short) |
| `bd label list` | `getIssue` | `show` | 1 |
| `bd memories` | `listMemories` | `memory/memories` | 1 |
| `bd prime` | `listMemories` | `memory/memories` | 1 |
| `bd purge` | `sweepIssues` | `issue/sweepIssues` | 2 |
| `bd query` | `queryIssues` | `stdlib/query` | 6 |
| `bd recall` | `getMemory` | `memory/recall` | 1 |
| `bd reclaim` | `reclaimIssues` | `issue/reclaim` | 2 |
| `bd remember` | `rememberMemory` | `memory/remember` | 1 |
| `bd search` | `listIssues` | `stdlib/listResources` | 2 |
| `bd state` | `getIssue` | `show` | 1 |
| `bd status` | `getStats` | `issue/stats` | 3 |
| `bd types` | `listSettings` | `ops/config/list` | 1 |
| `bd unclaim` | `getIssue` | `show` | 1 (a run exited nonzero; its sequence may be cut short) |
| `bd undefer` | `getIssue` | `show` | 1 |

## Operations no command calls

10 asbuilt operations were called by no command in the replay. Some have no CLI caller (only `bd serve` uses them); for others, no probe reached them.

| asbuilt op | successor |
|---|---|
| `advanceMolecule` | `issue/advance` |
| `batchCreateIssues` | `stdlib/batch` |
| `claimIssue` | `issue/claim` |
| `compareAndSetMetadata` | `issue/metadata/compare-and-set` |
| `countDependencyEdges` | `issue/dep/count` |
| `countReadyWork` | `issue/ready-count` |
| `health` | `ops/health` |
| `listEvents` | none yet |
| `releaseIssue` | `issue/unclaim` |
| `watchEvents` | none yet |

## Local commands

14 commands made no asbuilt call in the replay: they work locally, or refused before calling.

`bd backup status`, `bd context`, `bd duplicates`, `bd epic status`, `bd events tail`, `bd find-duplicates`, `bd import`, `bd lint`, `bd orphans`, `bd ping`, `bd recompute-blocked`, `bd sql`, `bd stale`, `bd version`
