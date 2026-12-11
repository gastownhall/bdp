# asdesired: the operations bd's commands should call

This is the Stage 2 working file (donnabox/beads#392). It sits beside `asbuilt.lumen.md` and lists every bd command that touches the store, with the asbuilt (v0) operations it calls today. Each command becomes ONE package operation: one command, one round trip.

The list is measured, not hand-written, by `scripts/stage2-audit/` on donnabox/beads#392 (`replay.py`, then `analyze.py`, then `gen_asdesired.py`). Every command shape gc and its packs issue (the served corpus), plus probes for the commands the corpus misses, was replayed over BDP against `bd serve`, and a proxy recorded each call. `getContext` is left out: it opens nearly every command, and its replacement is designed separately (see *Before the first operation*).

## Ground rules (Donna, 2026-12-11)

This file ships in 7 days, so the rules are ruthless:
- **Everything goes in this file.** It holds the new definition of every operation and type this exercise touches, standard library and issue alike. `bdp-cli.lumen.md` holds the projection rules. Where things finally live is decided only after implementation proves this file out.
- **The package files are directional, not binding.** `stdlib`, `issue` and the rest hold real design decisions but are somewhat speculative. Start from them and adjust. Sticking closer to asbuilt than to them is fine.
- **No new primitives.**
- **Generalize the bulk import.** The v0 surface came in as `*Issue*` operations. The main job is finding which ones are really generic (issue → resource). A generic operation is a standard-library `<verb>Resources` operation; one that needs issue meaning stays issue-specific (`issueReady`).
- **Respect the five fine-tuned designs, and do them LAST:** `showResources` (was `showMany`, getMany), `listResources`, `deleteResources` (was `deleteMany`), `createResource` and `updateResource`. Create, get and update for Issue versus Resource is a hard problem; it is not front-loaded.
- **Easy wins first, to prime the pump:** `count` and `show`. `query` is not an early one.
- **Brianna owns the issue and dependency type hierarchy.** Start from `issue.lumen.md`'s types and copy them here; they are malleable.

## How to read a section

- **Calls today:** the asbuilt operations the command calls, in order, one line per distinct sequence, with how many runs took it.
- **Pattern:** why a compound command makes more than one call.
  - **A**: it looks each issue up (`getIssue`) and then acts. Ruled (2026-12-11): a package operation takes the id as given and resolves it on the server, so the lookup goes away.
  - **B**: it reads settings (`getSetting`, `listSettings`) and then acts. Ruled (2026-12-11): the server applies its own config, so the read goes away.
  - **A+B**: both, then one action.
  - **fan-out**: it repeats one read per item, which a many-item operation replaces.
  - **workflow**: a real multi-step workflow. It needs its own designed operation.
- **Successor:** the package operation the plan's ledger names for the asbuilt call that does the work. "none yet" means no package operation is declared for it.

## Generic or issue-specific: the categorization

> **Open** — First cut by Brianna, 2026-12-11; three calls ruled below. Donna's rule: the v0 surface was bulk-imported as `*Issue*` operations, but many are generic. A generic operation becomes a standard-library operation named `<verb>Resources` (`countIssues` → `countResources`, `queryIssues` → `queryResources`). An operation that is really about issues stays in `issue` (`issueReady`).

**Generic: replaced by a standard-library `*Resources` operation (or a Core primitive).** Each of these works on any resource; nothing in it needs issue semantics.

| asbuilt | becomes | today's stdlib name |
|---|---|---|
| `queryIssues` | `queryResources` | `query` |
| `countIssues` | `countResources` | `count` |
| `listIssues` | `listResources` | (none yet) |
| `batchGetIssues` | `showResources` | `showMany` |
| `deleteIssues` | `deleteResources` | `deleteMany` |
| `listRelatedIssues` | `graphResources`? | `graph` |
| `applyBatch`, `batchCreateIssues` | `batchResources`? | `batch` |
| `compareAndSetMetadata` | a generic metadata compare-and-set: metadata is on every resource | (filed under `issue` today) |
| `createIssue`, `getIssue`, `updateIssue` | Core `create`, `show`, `patch` (the primitive fallback, later) | — |
| `listEvents` | Core `pull` on the changefeed | — |
| `getContext` | gone: the operation-signature read replaces it | — |

**Issue-specific: stays in `issue`.** Each needs what an issue means: status and close, readiness, claims, blocking dependencies, molecules.

`listReadyWork` (`issueReady`), `countReadyWork`, `listBlockedIssues`, `claimIssue`, `releaseIssue`, `heartbeatIssue`, `claimNextIssue`, `reclaimIssues`, `closeIssue`, `reopenIssue`, `batchCloseIssues` (a batch of `close`), `advanceMolecule`, `getStats` (counts by issue status), `sweepIssues`, `listBlockingAnnotations`, and the dependency family: `addDependencies`, `removeDependency`, `listDependencies`, `countDependencyEdges`, `getDependencyTree`, `listDependencyCycles`.

**Other packages:** `memory` (`rememberMemory`, `forgetMemory`, `listMemories`, `getMemory`) and `ops` (`health`, `listSettings`, `getSetting`, `setSetting`, `unsetSetting`).

**Ruled (Donna, 2026-12-11):**
- **`addComment` targets a resource, not an issue.** In `bd serve`'s CI there are only issues, so it just works there. On arbitrary beads, the general implementation needs Comment/Annotation types; that is a second pass, on Shelly's side.
- **Dependencies: the dependency operations only, for now.** The issue and dependency types are Brianna's, copied here from `issue.lumen.md` and malleable.
- **Names: this file gives everything its new definition**, standard library included, starting from what `stdlib` and the other packages have.

## Before the first operation: the operation-signature read

Ruled 2026-12-11:

- **The read is Core `show`.** `GET /sys/packages/<binding>/<name>` returns the `Operation` resource: its signature, its effect markers and its bead metadata. Core already says an Operation is a resource that `show` reads. There is no new operation and no Core change. `bd serve` gains the route, which serves the descriptor that `stdlib/reflect` already builds.
- **bd caches the descriptor.** It reads the descriptor again only when its copy is cold or the service says the operation changed, so a command stays one round trip. The server still validates every call, so a stale copy can only produce a worse error message, never wrong behavior.
- **Over BDP, bd stops calling `getContext`.** Capabilities come from discovery, and the project pin comes from `/sys/capabilities` metadata (gastownhall/bdp#689). `getContext` stays in asbuilt for v0.
- **Help text and CLI hints live where Core declares them** (gastownhall/bdp#873, ruled 2026-12-11; this replaces the D3.a bootstrap):
  - every operation, type, channel, parameter and record property has a declared `about`. There is no copy in `metadata.about`;
  - each parameter has its own `metadata` bag, which carries tool hints only: `metadata.extern.cli` = `{ "positional", "flag", "short", "default", "hidden", "source" }`. `default` keeps the parameter's own JSON type;
  - a record property has the same `about` and `metadata` bag, which carries G2's `filters`;
  - the return clause has `Signature.returns` = `{ about?, metadata? }`;
  - the operation-level `extern.cli` keeps `mount`, `name`, `aliases`, `hidden` and G1's `modeOf`; the type-level one carries G3's `selectors`;
  - a server serves `about` and the bags verbatim and never interprets `extern`;
  - CLI short help is the first sentence of `about`, derived by the client. The catalog's `summary` is dropped.

## CLI attributes the projection lacks: G1–G4 (ruled)

Drafted by Brianna, reviewed by Rachel. **Ruled by Donna on 2026-12-11:**
- G1 (a) now, for speed. The target folds the mode into the operation.
- G2 approved as drafted.
- G3 split: a flag that changes the data is a select or expand the service handles; a flag that only changes printing stays in the client.
- G4 approved as drafted.

The projection check (`scripts/stage2-audit/projection_check.py` on donnabox/beads#392) compares each package operation's projected command with bd's pinned command tree. On 2026-12-11, against main `a0f58f6c`:
- 64 operations carry a CLI name, and 1 projects exactly.
- 22 belong to command groups the packages declare and bd doesn't have yet (`bd memory …`, `bd ops …`). These are new surface, not errors.
- 9 name a command bd doesn't have. Most are reached in bd through a flag on another command (G1).
- 112 distinct product flags have no projected source.

Most of the 112 fall into four shapes the current hints can't say. The rest are plain parameters missing from the package text, which is a data fix, not a design question.

All four use the layout above (#873), and every hint lives under `extern.cli`. Each hint is said ONCE: on the operation, on one parameter, or on a type that many operations share.

### G1: mode flags (a flag that calls a different operation)

`bd ready --claim` claims the next ready issue, and `bd update --claim` claims one. One command, two operations: the flag picks which.

**Strawman:** the second operation binds itself to the first OPERATION as a mode, in its operation-level `extern.cli`:

```yaml
# on issue/claim-next
extern:
  cli:
    modeOf: { of: "issue/ready", flag: "claim" }
```

- The projection adds `--claim` to `issue/ready`'s command. With it set, the command calls `issue/claim-next` instead.
- `of` names the operation, not the CLI name, so renaming a command can't silently orphan a mode.
- Flags whose names match a parameter on both operations are shared. Any others belong only to the mode.
- **Ruled (Donna, 2026-12-11):** `modeOf` is right for now, because it gets bd moving fastest. The target is different: `issue/ready` takes a `claim` parameter itself and does the claim-next work on the server. Then a client that isn't bd (gc, an agent) asks for "the next ready issue, claimed" in one call, and `--claim` projects as an ordinary parameter flag. The same fold applies to the other modes when each one's turn comes.
- `bd create --file` is a mode too: it calls `stdlib/batch` instead of `create`, and its file is a G4 source on batch's parameter.
- **Checker rule:** two operations claiming the same mode flag on one operation is an error.

`count --by-status` is NOT a mode: it is `count`'s grouping parameter, which waits on the groupBy ruling.

### G2: filter flags (many flags fold into one `where`)

About 40 flags (`--priority-min`, `--status`, `--created-after`, `--no-assignee`, `--deferred` …) each add one condition to the same `where`, combined by `and`. bd's own routing table already records the condition each one makes (`internal/bdproute/testdata/flag-table.md`): `--priority-min` is `priority>=VALUE`, and `--no-assignee` is `missing assignee`.

**Strawman:** declare the filter flags once, on the TYPE's property, not on each operation. Each one names its arm of Core's condition union and, for `compare`, its operator, using the wire's own names, so lowering is mechanical and checkable against the union:

```yaml
# on BeadType issue/Issue
properties:
  priority:
    extern:
      cli:
        filters:
          - { flag: "priority",     arm: "compare", op: "eq" }
          - { flag: "priority-min", arm: "compare", op: "ge" }
          - { flag: "priority-max", arm: "compare", op: "le" }
  assignee:
    extern:
      cli:
        filters:
          - { flag: "assignee",    arm: "compare", op: "eq", short: "a" }
          - { flag: "no-assignee", arm: "missing" }
```

- A `where` parameter opts in by naming the type: `extern.cli.filters: { from: "issue/Issue" }`. Every operation that does so (`list`, `count`, `query`, `search`, `stale`, `ready`) gets the same flags, so 40 flags are said once rather than on six commands.
- A flag's value fills the condition's value. A flag on an arm that takes no value (`missing`, `has`) is a bool.
- **Checker rule:** a type filter flag with the same name as one of the operation's own parameter flags is an error.

**Open:**
- Some flags are not one condition: `--overdue` compares two fields, and `--label` waits on labels projecting values (#820).
- Some flags are not on the type: `--parent` is a computed projection Issue doesn't declare yet.

### G3: presentation flags (two kinds)

**Ruled (Donna, 2026-12-11).** The test is whether the flag changes what comes back from the service.

**It changes the data, so it is a select or expand that the service handles.** The type names a selector, and the flag sends it:
- `--brief` means fewer fields, which is a select. bd trims the answer itself today only because the service takes no selector yet.
- `--include-comments` is an expand.
- `--head` and `--comments-tail` are a limit inside an expand.
- `--watch` keeps reading as things change. Over BDP that is a feed (`pull`), not a format.

**Settled spelling (Brianna and Rachel, 2026-12-11).** The value is core's own `selector` ([[core.lumen#selector]]), verbatim, so nothing new is spelled:

```yaml
# on BeadType issue/Issue
extern:
  cli:
    selectors:
      - { flag: "brief",            selector: { omit: [ "/body/description", "/body/design", "/body/notes" ] } }
      - { flag: "include-comments", selector: { expand: [ "comments" ] } }
```

- The generator checks each entry against core's `selector` and against the type's real properties. An `omit` path naming a property Issue doesn't have fails the build.
- The client sends the whole selector on the wire. There is no named selector on the server and no Core change; the name is only the flag.
- **Checker rule:** a flag that names both a selector and a parameter is an error, the same clash as G2's.

**It only changes printing, so it stays in bd and out of the package entirely:** `--local-time`, `--pretty`, `--tree`, `--flat`, `--no-pager`, `--max-rows`, and `--short` and `--id` (how ids are spelled). Putting them in the package would make every client that isn't bd carry bd's display choices.

They must not vanish from the projection check either. The checker reads a bd-owned list of printing-only flags, excludes them from the gap, and REPORTS their count on every run (for example "17 printing-only, excluded"). A list that hides a gap without counting it is how 112 becomes 0 without anyone noticing.

"Applies to the type" includes its containers: a page or feed of Issue gets Issue's flags. Root flags (`--json`, `--quiet` …) stay bd's own and are not compared.

### G4: input sourcing (a flag fills a parameter from a file or stdin)

`--reason-file` fills `close`'s reason, `--body-file` and `--design-file` fill text fields, and `--stdin` reads a value from standard input.

**Strawman:** one hint on the parameter's bag, `extern.cli.source`:

```yaml
# on issue/close, parameter closeReason
extern:
  cli:
    flag: "reason"
    short: "r"
    source: { file: "reason-file", stdin: true }
```

- `file` names the flag that reads the parameter from a path. `stdin: true` lets `-` (or `--stdin`, where bd already has it) read it from standard input.
- The server sees only the value.
- **Checker rule:** at most one parameter per operation may read stdin.

## Operations, one per command (first pass)

> **Open** — Generated by Brianna, 2026-12-11, at Donna's ask: one dummy operation for every operation we plan to build, each carrying the bd command it maps to. **Parameters and returns are placeholders**, scrubbed in a second pass: most operations take `()` and return `any`. This section is meant to be wrong in places; correct it here, not in a side conversation.

How to read it:
- **Every bd command that touches the store maps to one operation**, through `extern.cli.name` (and `aliases`). A command no operation names is either local or listed under *Not here*.
- **No `mount`.** Every name is a full bd command path from the root, so `"dep add"` is `bd dep add`.
- **Generic operations are in `stdlib`; operations that need issue meaning are in `issue`.** `memory` and `ops` keep their own.
- **An array parameter at the last positional takes the rest of the arguments.** `bd show a b c` sends `refs: ["a", "b", "c"]`. This is a projection rule for `bdp-cli.lumen.md` (`[cli-positional-rest]`, to be written).

### `stdlib`: generic operations

The five fine-tuned designs come first here, as dummies only: `showResources`, `listResources`, `deleteResources`, `createResource`, `updateResource`. Their real design comes last (Ground rules). `countResources` and `addComment` have full drafts under *Full drafts*, so they are not repeated here.

```lumen!
---: Show resources by id.
---extern.cli.name: "show"
---extern.cli.aliases: [ "view" ]
---bdp.path: stdlib/showResources
readonly operation showResources(
    ---: The ids, from the positional arguments.
    ---extern.cli.positional: 0
    refs: [ ref<any> ]
  ) -> any

---: List resources.
---extern.cli.name: "list"
---bdp.path: stdlib/listResources
readonly operation listResources() -> any

---: Delete resources by id.
---extern.cli.name: "delete"
---bdp.path: stdlib/deleteResources
operation deleteResources(
    ---extern.cli.positional: 0
    refs: [ ref<any> ]
  ) -> any

---: Create a resource. `bd create --file` is batch's mode of this command.
---extern.cli.name: "create"
---extern.cli.aliases: [ "new" ]
---bdp.path: stdlib/createResource
operation createResource() -> any

---: Update resources by id.
---extern.cli.name: "update"
---bdp.path: stdlib/updateResource
operation updateResource(
    ---extern.cli.positional: 0
    refs: [ ref<any> ]
  ) -> any

---: Find resources with bd's query language.
---extern.cli.name: "query"
---bdp.path: stdlib/queryResources
readonly operation queryResources(
    ---extern.cli.positional: 0
    where: QueryExpr
  ) -> any

---: Find resources by free text.
---extern.cli.name: "search"
---bdp.path: stdlib/searchResources
readonly operation searchResources(
    ---extern.cli.positional: 0
    text?: string
  ) -> any

---: Apply many writes as one request: `bd create --file`.
---extern.cli.modeOf: { of: "stdlib/createResource", flag: "file" }
---bdp.path: stdlib/batchResources
operation batchResources() -> any

---: The relationship graph around resources.
---extern.cli.name: "graph"
---bdp.path: stdlib/graphResources
readonly operation graphResources(
    ---extern.cli.positional: 0
    ref?: ref<any>
  ) -> any

---: A resource's comments.
---extern.cli.name: "comments"
---bdp.path: stdlib/listComments
readonly operation listComments(
    ---extern.cli.positional: 0
    target: ref<any>
  ) -> any

---: Add labels to resources.
---extern.cli.name: "label add"
---bdp.path: stdlib/addLabels
operation addLabels(
    ---extern.cli.positional: 0
    refs: [ ref<any> ]
  ) -> any

---: Remove labels from resources.
---extern.cli.name: "label remove"
---bdp.path: stdlib/removeLabels
operation removeLabels(
    ---extern.cli.positional: 0
    refs: [ ref<any> ]
  ) -> any

---: A resource's labels.
---extern.cli.name: "label list"
---bdp.path: stdlib/listLabels
readonly operation listLabels(
    ---extern.cli.positional: 0
    target?: ref<any>
  ) -> any

---: A resource's revisions.
---extern.cli.name: "history"
---bdp.path: stdlib/resourceHistory
readonly operation resourceHistory(
    ---extern.cli.positional: 0
    target: ref<any>
  ) -> any

---: Set a metadata value only if it still holds the expected one. No bd command calls it today.
---extern.cli.hidden: true
---bdp.path: stdlib/compareAndSetMetadata
operation compareAndSetMetadata() -> any

---: Export resources as one file.
---extern.cli.name: "export"
---bdp.path: stdlib/exportResources
readonly operation exportResources() -> any

---: Import resources from one file.
---extern.cli.name: "import"
---bdp.path: stdlib/importResources
operation importResources(
    ---extern.cli.positional: 0
    ---extern.cli.source: { file: "file", stdin: "stdin" }
    data: text
  ) -> any

---: The changefeed: `bd events tail`, which replaces asbuilt `listEvents` and `watchEvents`.
---extern.cli.name: "events tail"
---bdp.path: stdlib/tailEvents
readonly operation tailEvents() -> any

---: Resources not updated for a while.
---extern.cli.name: "stale"
---bdp.path: stdlib/staleResources
readonly operation staleResources() -> any

---: Resources with the same content.
---extern.cli.name: "duplicates"
---bdp.path: stdlib/duplicateResources
readonly operation duplicateResources() -> any

---: Resources with similar content.
---extern.cli.name: "find-duplicates"
---bdp.path: stdlib/similarResources
readonly operation similarResources() -> any

---: Check resources against their type's rules.
---extern.cli.name: "lint"
---bdp.path: stdlib/lintResources
readonly operation lintResources(
    ---extern.cli.positional: 0
    refs?: [ ref<any> ]
  ) -> any

---: The types this scope offers.
---extern.cli.name: "types"
---bdp.path: stdlib/listTypes
readonly operation listTypes() -> any
```

### `issue`: operations that need issue meaning

Each needs what an issue is: status and close, readiness, claims, blocking, gates, molecules. The dependency operations are here too; the issue and dependency types are Brianna's to write next (Ground rules).

```lumen!
---: Issues ready to work on. With `claim`, claims the next one on the server.
---extern.cli.name: "ready"
---bdp.path: issue/ready
readonly operation readyIssues() -> any

---: How many issues are ready.
---extern.cli.hidden: true
---bdp.path: issue/readyCount
readonly operation countReadyIssues() -> any

---: Issues that are blocked, with what blocks them.
---extern.cli.name: "blocked"
---bdp.path: issue/blocked
readonly operation blockedIssues() -> any

---: Close issues.
---extern.cli.name: "close"
---extern.cli.aliases: [ "done" ]
---bdp.path: issue/close
operation closeIssues(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: Reopen issues.
---extern.cli.name: "reopen"
---bdp.path: issue/reopen
operation reopenIssues(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: Assign an issue.
---extern.cli.name: "assign"
---bdp.path: issue/assign
operation assignIssue(
    ---extern.cli.positional: 0
    ref: ref<Issue>,
    ---extern.cli.positional: 1
    assignee: string
  ) -> any

---: Defer issues.
---extern.cli.name: "defer"
---bdp.path: issue/defer
operation deferIssues(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: Undefer issues.
---extern.cli.name: "undefer"
---bdp.path: issue/undefer
operation undeferIssues(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: Claim an issue: `bd update --claim`.
---extern.cli.modeOf: { of: "stdlib/updateResource", flag: "claim" }
---bdp.path: issue/claim
operation claimIssue() -> any

---: Release claims.
---extern.cli.name: "unclaim"
---bdp.path: issue/unclaim
operation unclaimIssues(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: Renew a claim's lease.
---extern.cli.name: "heartbeat"
---extern.cli.aliases: [ "hb" ]
---bdp.path: issue/heartbeat
operation heartbeatIssue(
    ---extern.cli.positional: 0
    ref: ref<Issue>
  ) -> any

---: Release claims whose lease expired.
---extern.cli.name: "reclaim"
---bdp.path: issue/reclaim
operation reclaimIssues() -> any

---: Make a wisp a durable issue.
---extern.cli.name: "promote"
---bdp.path: issue/promote
operation promoteIssue(
    ---extern.cli.positional: 0
    ref: ref<Issue>
  ) -> any

---: Set one state dimension of an issue.
---extern.cli.name: "set-state"
---bdp.path: issue/setState
operation setIssueState(
    ---extern.cli.positional: 0
    ref: ref<Issue>,
    ---extern.cli.positional: 1
    assignment: string
  ) -> any

---: Read one state dimension of an issue.
---extern.cli.name: "state"
---bdp.path: issue/state
readonly operation issueState(
    ---extern.cli.positional: 0
    ref: ref<Issue>,
    ---extern.cli.positional: 1
    dimension: string
  ) -> any

---: Counts of issues by status.
---extern.cli.name: "status"
---extern.cli.aliases: [ "stats" ]
---bdp.path: issue/status
readonly operation issueStatus() -> any

---: Delete closed issues past their retention.
---extern.cli.name: "purge"
---bdp.path: issue/purge
operation purgeIssues() -> any

---: An issue's children.
---extern.cli.name: "children"
---bdp.path: issue/children
readonly operation childIssues(
    ---extern.cli.positional: 0
    parent: ref<Issue>
  ) -> any

---: Issues whose parent is missing.
---extern.cli.name: "orphans"
---bdp.path: issue/orphans
readonly operation orphanIssues() -> any

---: Recompute which issues are blocked.
---extern.cli.name: "recompute-blocked"
---bdp.path: issue/recomputeBlocked
operation recomputeBlocked() -> any

---: Progress of each epic.
---extern.cli.name: "epic status"
---bdp.path: issue/epicStatus
readonly operation epicStatus() -> any

---: Add a dependency.
---extern.cli.name: "dep add"
---bdp.path: issue/dep/add
operation addDependency(
    ---extern.cli.positional: 0
    from: ref<Issue>,
    ---extern.cli.positional: 1
    to: ref<Issue>
  ) -> any

---: Remove a dependency.
---extern.cli.name: "dep remove"
---extern.cli.aliases: [ "dep rm" ]
---bdp.path: issue/dep/remove
operation removeDependency(
    ---extern.cli.positional: 0
    from: ref<Issue>,
    ---extern.cli.positional: 1
    to: ref<Issue>
  ) -> any

---: Issues' dependencies.
---extern.cli.name: "dep list"
---bdp.path: issue/dep/list
readonly operation listDependencies(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: An issue's dependency tree.
---extern.cli.name: "dep tree"
---bdp.path: issue/dep/tree
readonly operation dependencyTree(
    ---extern.cli.positional: 0
    ref: ref<Issue>
  ) -> any

---: Dependency cycles.
---extern.cli.name: "dep cycles"
---bdp.path: issue/dep/cycles
readonly operation dependencyCycles() -> any

---: How many dependency edges.
---extern.cli.hidden: true
---bdp.path: issue/dep/count
readonly operation countDependencies() -> any

---: Create a gate.
---extern.cli.name: "gate create"
---bdp.path: issue/gate/create
operation createGate() -> any

---: List gates.
---extern.cli.name: "gate list"
---bdp.path: issue/gate/list
readonly operation listGates(
    ---extern.cli.positional: 0
    ref?: ref<Issue>
  ) -> any

---: Check gates and close the ones whose condition holds.
---extern.cli.name: "gate check"
---bdp.path: issue/gate/check
operation checkGates() -> any

---: Add a waiter to a gate.
---extern.cli.name: "gate add-waiter"
---bdp.path: issue/gate/addWaiter
operation addGateWaiter(
    ---extern.cli.positional: 0
    gate: ref<Issue>,
    ---extern.cli.positional: 1
    waiter: string
  ) -> any

---: Delete molecules and their steps.
---extern.cli.name: "mol burn"
---bdp.path: issue/mol/burn
operation burnMolecules(
    ---extern.cli.positional: 0
    refs: [ ref<Issue> ]
  ) -> any

---: The molecule in progress.
---extern.cli.name: "mol current"
---bdp.path: issue/mol/current
readonly operation currentMolecule(
    ---extern.cli.positional: 0
    ref?: ref<Issue>
  ) -> any

---: Turn an epic into a formula.
---extern.cli.name: "mol distill"
---bdp.path: issue/mol/distill
operation distillMolecule(
    ---extern.cli.positional: 0
    epic: ref<Issue>,
    ---extern.cli.positional: 1
    formula?: string
  ) -> any

---: A molecule's progress.
---extern.cli.name: "mol progress"
---bdp.path: issue/mol/progress
readonly operation moleculeProgress(
    ---extern.cli.positional: 0
    ref?: ref<Issue>
  ) -> any

---: Squash a molecule into one issue.
---extern.cli.name: "mol squash"
---bdp.path: issue/mol/squash
operation squashMolecule(
    ---extern.cli.positional: 0
    ref: ref<Issue>
  ) -> any

---: Advance a molecule to its next step. No bd command calls it today.
---extern.cli.hidden: true
---bdp.path: issue/mol/advance
operation advanceMolecule() -> any
```

### `memory`

```lumen!
---: Remember something.
---extern.cli.name: "remember"
---bdp.path: memory/remember
operation rememberMemory() -> any

---: Forget a memory.
---extern.cli.name: "forget"
---bdp.path: memory/forget
operation forgetMemory() -> any

---: List memories.
---extern.cli.name: "memories"
---bdp.path: memory/memories
readonly operation listMemories() -> any

---: Recall one memory.
---extern.cli.name: "recall"
---bdp.path: memory/recall
readonly operation recallMemory() -> any

---: Memories and workflow context for an agent's prompt.
---extern.cli.name: "prime"
---bdp.path: memory/prime
readonly operation primeMemories() -> any
```

### `ops`

```lumen!
---: Is the service up.
---extern.cli.name: "ping"
---bdp.path: ops/health
readonly operation health() -> any

---: All settings.
---extern.cli.name: "config list"
---bdp.path: ops/config/list
readonly operation listSettings() -> any

---: One setting.
---extern.cli.name: "config get"
---bdp.path: ops/config/get
readonly operation getSetting() -> any

---: Set a setting.
---extern.cli.name: "config set"
---bdp.path: ops/config/set
operation setSetting() -> any

---: Unset a setting.
---extern.cli.name: "config unset"
---bdp.path: ops/config/unset
operation unsetSetting() -> any
```

### Not here

- **Local commands:** `bd context`, `bd version`, `bd sql`, `bd backup status`. They never reach the store over BDP. `getContext` is gone (*Before the first operation*).
- **Folded into another operation:** asbuilt `listBlockingAnnotations` into `blockedIssues`; `claimNextIssue` into `readyIssues` (G1's `claim`); `batchCloseIssues` into `closeIssues`; `batchCreateIssues` and `applyBatch` into `batchResources`; `listEvents` and `watchEvents` into `tailEvents`.

## Full drafts

> **Open** — Drafts by Brianna, 2026-12-11, for Donna's review. The keyword follows the B2 ruling (lumen#49): `readonly operation` for a read, `operation` for a write. This file is excluded from the generators (`scripts/pack_sources.py`), so these fences are checked by review, not by the build, until the file is proven out.

### `countResources` (replaces `countIssues` and `stdlib/count`)

How many resources match, and, when asked, how many fall in each group. It is generic: nothing in it needs to know what an issue is. `bd count` calls it.

It starts from asbuilt `countIssues`, not from `stdlib/count`, in three ways:
- **It can group.** asbuilt answers `{total, groups}`; `stdlib/count` answers a bare integer and cannot group. bd's `--by-*` flags need groups, so `groupBy` is back, as a field path rather than a closed list of names.
- **`total` is not the sum of the groups.** A field that holds a list (labels, later) puts one resource in several groups. The service counts `total` once.
- **The filters are one `where`, not 33 parameters.** bd turns its filter flags into a `QueryExpr` (G2: the flags come from the counted type's property hints). The service sees one predicate.

```lumen!
---: How many current resources in `scope` match `where`, and with `groupBy`, how many in each group.
---extern.cli.name: "count"
---bdp.path: stdlib/countResources
readonly operation countResources(
    ---: Where to count.
    scope: Scope,

    ---: |
      Which resources to count. Absent counts every current resource in `scope`. bd builds it
      from the counted type's filter flags (G2), so `bd count --status open` sends a `compare`.
    ---extern.cli.flag: where
    ---extern.cli.filters: { from: "issue/Issue" }
    where?: QueryExpr,

    ---: |
      Group the count by the value at this field. Absent, the answer carries `total` only.
    ---extern.cli.hidden: true
    groupBy?: FieldPath
  )
  ---: The count.
  -> ResourceCount

---: The size of a matching set, and its groups when `groupBy` asked for them.
type ResourceCount {
  ---: How many resources match. Never the sum of `groups`: a list field puts one resource in several groups.
  total: integer,

  ---: |
    One entry per distinct value at `groupBy`, present exactly when `groupBy` was sent. A value
    no matching resource holds is absent, not zero. A resource with no value at the field is
    counted under `key: null`.
  groups?: [ CountGroup ]
}

---: One group of a grouped count.
type CountGroup {
  ---: The value at `groupBy`, as stored. bd names it as it always has (`P1`, `(unassigned)`).
  key: any,
  ---: How many matching resources hold it.
  count: integer
}
```

**How bd's flags reach it.** Every flag of `bd count` either builds `where`, picks `groupBy`, or only prints:

| bd flags | reach the operation as | status |
|---|---|---|
| `--status`, `--priority`, `--type`, `--assignee`, `--id`, `--title` | a `compare` filter from an Issue property (G2) | ready |
| `--title-contains`, `--desc-contains`, `--notes-contains` | a `matches` filter, substring | ready; bd's are case-insensitive and `matches` has no case option (Decision 3) |
| `--priority-min`, `--priority-max`, `--created-*`, `--updated-*`, `--closed-*` | `compare` `ge` / `le` filters; bd normalizes the dates first | ready |
| `--no-assignee`, `--empty-description` | a `missing` filter | ready |
| `--exclude-status`, `--exclude-type` | `not` around an `in` filter | needs a negation hint on `CliFilter` (Decision 2) |
| `--include-ephemeral`, `--include-infra` | bd's own default exclusions, lowered into `where`; the operation has no defaults | ready: bd already does this |
| `--label`, `--label-any`, `--no-labels`, `--parent`, `--no-parent` | a filter across a relationship | waits on the issue type hierarchy (below) |
| `--metadata-field`, `--has-metadata-key` | a filter whose field comes from the value (`key=value`) | open: a hint that takes the field from the value |
| `--by-status`, `--by-priority`, `--by-type`, `--by-assignee` | `groupBy` with that property's path | needs a group-flag hint (Decision 1) |
| `--by-label` | — | refused over BDP until labels are a field: bd already refuses it |
| `--output-mode` | — | printing only (G3) |

**bd today.** bd already sends `stdlib/count` with `where`, and already sends `groupBy` with a field path as a trial behind the setting `bdp.count-groupby`, reading `{total, groups: [{key, count}]}`. This draft makes the trial the design. The client change is the operation's name and dropping the setting.

**Decisions for Donna:**
1. **A group flag.** `groupBy` takes a field path, but bd spells it as one flag per property (`--by-status`). Proposal: a property hint `extern.cli.groupFlag: "by-status"` on the Issue properties that can group, read the way G2 reads filters. The alternative is a single `--group-by status` flag, which changes bd's surface.
2. **Negated filters.** `--exclude-status a,b` is `not (status in [a, b])`. Proposal: `CliFilter` gains `negate: true`, so the flag is declared as a filter like the others.
3. **Case.** bd's `--title-contains` ignores case. Proposal: `matches` with `using: "substring"` is case-insensitive for counting and querying alike; the other choice is a case option on `matches`, which is a Core change.

### `addComment` (replaces asbuilt `addComment` and `issue/comment`)

Adds a comment to a resource. Ruled 2026-12-11: the target is a resource, not an issue. In `bd serve`'s CI every resource is an issue, so it works there as is. On arbitrary resources it needs the Comment/Annotation types, which is a second pass on Shelly's side.

```lumen!
---: Add a comment to a resource.
---extern.cli.name: "comment"
---extern.cli.aliases: [ "comments add" ]
---bdp.path: stdlib/addComment
operation addComment(
    ---: The resource to comment on.
    ---extern.cli.positional: 0
    target: ref<any>,

    ---: The comment text. bd reads it from the rest of the line, from `--file`, or from `--stdin`.
    ---extern.cli.positional: 1
    ---extern.cli.source: { file: "file", stdin: "stdin" }
    body: text
  )
  ---: The new comment.
  -> rep<Comment>
```

- **No `author` parameter.** The author comes from the request's provenance, as `issue/comment` already says. asbuilt took an `author`; `bd comments add --author` is the only command that sets it, and over BDP it is refused until Donna says otherwise.
- **The name stays `addComment`.** It acts on one resource, so `<verb>Resources` does not fit.
- **`bd comment` and `bd comments add` are one operation.** `comments add` becomes an alias. Their flag spellings differ today (`-f` and `--author` on one, `--stdin` on the other); the projection gives both the union.

<!-- generated by scripts/stage2-audit/gen_asdesired.py: begin -->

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

<!-- generated: end -->
