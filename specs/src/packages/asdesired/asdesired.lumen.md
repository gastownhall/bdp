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

## Designed operations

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
