# `bd` on a BDP service: every command that is not about issues

**Status: a design for review, with a trial build. Nothing here is ruled unless it says so.**
Brianna, 2026-12-10. Asked for by Donna: "the detailed design to get 100% compatibility with
the BD CLI for everything that is NOT issue-specific", built and tested on as many services as
can be reached. The build is on donnabox/beads branch `stage2/command-routing` (draft
donnabox/beads#390). The eight commands already done are in gastownhall/bdp#807, and the
reasoning for how a flag is routed is in gastownhall/bdp#737. This page does not repeat them.

## The answer in short

`bd` has 324 command paths and 994 flags. Sorted by what each needs from a BDP service:

| | Paths | What happens on a BDP service |
|---|---|---|
| Already on a BDP service (#807) | 8 | one request each |
| Already speaks BDP (`bd bdp ...`, `bd call`, `bd connect`) | 17 | nothing to do |
| No store involved (`bd help`, `bd setup`, `bd completion`) | 50 | works today, unchanged |
| **This design: builds on Core and the standard library** | **41** | one request each; below |
| **This design: waits on the operations package** | **17** | named, and refused until that package is built |
| **This design: no BDP form yet** | **4** | each is a gap with a recommendation |
| Issue-specific | 122 | out of scope here: they need the issue package |
| The backend's own (`bd dolt`, `bd vc`, `bd sync`, `bd init`) | 65 | refused, with the reason and what to use instead |

So 62 command paths are the work of this page. Today every one of them that touches the store
fails in a BDP workspace with "the service does not offer bd's v0 operations". The appendix
lists all 324.

## What "not issue-specific" means

A command, or a flag, is **issue-specific** when it needs something only the issue package
defines: a rule (a claim, a close, a lease), a relationship (a dependency, a parent), or a
computed view (ready, blocked). Everything else is not.

This is the same line #737 draws for flags. A plain test or write on a field bd knows by name
is not issue behaviour, even when the field is `priority`. So `bd count --status open` is in
scope, and `bd close` is not.

## What "100% compatible" means

For a command in scope, in a workspace connected to a BDP service:

1. **The same command line is accepted.** Every flag is carried, or refused by name with the
   reason. No flag is silently dropped.
2. **The same thing is printed.** Text output and `--json` output have the native shape. bd
   turns the service's answer into the value the native command prints, and calls the native
   printer. `--output-mode json` prints the service's own answer instead (decision 6).
3. **The same exit code**, with one addition: 3 when bd refuses before sending (rule 6 of #807).
4. **The same effect**, as a later read shows it.
5. **One command is one request.** (Donna, 2026-12-09.) Two exceptions are asked for below, in
   decisions 2 and 7.

## How a command finds its request

**A command binds to an operation.** (Donna, 2026-12-03: a CLI verb binds only through a
declared operation; a bare type gets a thin family of operations.) So each command here has
one operation it stands for: `bd kv get` is `stdlib/kv/get`, `bd remember` is
`memory/remember`, `bd count` is `stdlib/count`.

**bd picks the carrier from what the service offers**, in this order:

1. The operation, when the service reflects it. One `call`.
2. Otherwise the one primitive the operation's own text says it is a thin face of, when that
   is one request with the same result. `stdlib/kv/get` says it is `get` of a `KvEntry`, so on
   a service with no kv family bd sends that `get`.
3. Otherwise bd refuses (exit 3), and names the operation the service would need.

Step 2 is decision 1 below. It is what lets most of this page run today on four services that
host no standard library at all. Where this is heading is the section "A stable set of CLI
operations" below: an operation for every command, so step 1 is the normal case.

## The commands

"Needs" is what bd reads from the capabilities record or from reflection. "Today" is whether
any service I can reach can carry it.

### More reads

| Command | The request | Needs | Today |
|---|---|---|---|
| `bd versions ID` | `GET /{id}/-/revisions` | `revisions` | yes |
| `bd count [filters]` | `call stdlib/count {where}` | `count` reflected | stand-in only |
| `bd count --by-status` (and `-priority`, `-type`, `-assignee`) | `call stdlib/count {where, groupBy}` | a `groupBy` argument: **gap 1** | no |
| `bd search TEXT [filters]` | `call stdlib/query`: title contains TEXT, or the id starts with it, and the filters | `query` reflected | Shelly's next build |
| `bd stale [--days N]` | `call stdlib/stale {days, where, limit}`; else `list` with a test on the last write time | `stale` reflected; else `list` with `compare` and `list.sort` | yes, by `list` |
| `bd duplicates` | `call stdlib/duplicates {type, fields}` | `duplicates` reflected | no |
| `bd find-duplicates` | `call stdlib/similar {type, mode, threshold, limit}` | `similar` reflected | no |
| `bd lint [ID...]` | `call stdlib/lint {where, limit}` | `lint` reflected | no |
| `bd status` | `call stdlib/count`, grouped by status | gap 1 | no |
| `bd ping` | `GET /` | nothing: it is the floor | yes, everywhere |
| `bd info` | `GET /`, and the stored capabilities record | nothing | yes |
| `bd where`, `bd context` | no request: the service URL and what bd knows of it | nothing | yes |

- **`bd versions`** prints the native shape: `{"versions": [...], "recording": true}`. A
  service whose `revisionModel` is `unversioned` answers "recording is off", as natively.
- **`bd count`** takes the same 30 filter flags as `bd list`, lowered the same way. The label
  and parent filters are issue projections and are refused, as on `bd list`.
- **`bd search`** is exact, not ranked: natively it is a substring of the title or a prefix
  of the id, across every status. That is a `query`, so it needs nothing `bd query` does not.
  The standard library's `search` is ranked text search, a different promise; bd does not
  use it for this command.
- **`bd stale`** by `list` is: issues, open or in progress, last written more than N days
  ago, oldest first. `--status` narrows. The label flags are refused.
- **`bd duplicates --auto-merge`** closes and links issues. It is issue-specific and refused.
  `bd find-duplicates --method ai` runs a model on the client over a full read of the store;
  on a BDP service it maps to `similar` with `mode: semantic`, where a service offers that.
- **`bd status`** also prints recent git activity. That part is local and stays.

### Writes in bulk

| Command | The request | Needs | Today |
|---|---|---|---|
| `bd import FILE` | `POST /-/import` | `import` | yes (Shelly's) |
| `bd batch` | `call stdlib/batch {items, atomic: true}` | `batch` reflected | stand-in only |
| `bd show A B` | `call stdlib/showResources {resources}` | `showResources` reflected (proposed name for `getMany`) | stand-in only |
| `bd delete A B` | `call stdlib/deleteResources {resources}` | `deleteResources` reflected (proposed name for `deleteMany`) | stand-in only |
| `bd update A B ...` | `call stdlib/batch` of one `patch` each | `batch` reflected | stand-in only |
| `bd edit ID` | `GET /{id}`, the editor, then `PATCH /{id}` guarded by the revision read | `get`, `patch.ifRevision` | yes: decision 7 |
| `bd q TITLE`, `bd create-form` | as `bd create` | `create` | yes |
| `bd priority ID N` | as `bd update --priority` | `patch` | yes |
| `bd note ID TEXT` | as `bd update --append-notes` | `updateResource` | no |

- **`bd import`** flags map one to one onto Core's `ImportStrategy`: `--dedup`,
  `--allow-stale`, `--dry-run`. The file is a BDP export stream, the one `bd export` writes on
  a BDP service, so `bd export | bd import` goes round. A native bd JSONL file holds issues in
  bd's own shape; turning it into issue resources is issue work, and is refused for now
  (decision 5). bd tells the two apart by the first line.
- **`bd batch`** lines become batch items, in order, `atomic: true`, as natively one
  transaction. `update ID key=value` is a `patch` item and `create TYPE PRIORITY TITLE` is a
  `create` item. `close` and `dep` lines are issue operations: a batch that holds one is
  refused whole, before sending, unless the service reflects the issue operation.

### Key-value data

| Command | The operation | The primitive under it | Today |
|---|---|---|---|
| `bd kv get KEY` | `stdlib/kv/get` | `GET /kv/{key}` | yes |
| `bd kv set KEY VALUE` | `stdlib/kv/set` | `PUT /kv/{key}` | yes |
| `bd kv list [--prefix P]` | `stdlib/kv/list` | `GET /-/list`, type `stdlib/KvEntry` | yes |
| `bd kv clear KEY` | `stdlib/kv/clear` | `PUT /kv/{key}` with the empty value | yes |

- The operation family is the one ruled on 2026-12-03 (lost with gastownhall/bdp#572, being
  brought back by Shelly). It returns the lean `{key, value}`.
- Reserved keys (`memory.`, `sync.`, `config.` and the rest) are refused by bd before
  sending, as natively, and by `kv/set` on the service.
- A key that is not set: `bd kv get` prints "(not set)" and exits 1, as natively.
- **Clear writes the empty value; it does not delete.** A service that keeps revisions never
  reuses the id of a removed resource, so a deleted key could never be set again (measured on
  three services, gastownhall/bdp#811). Native bd already reads an empty value as "not set",
  so bd does the same here, and `bd kv list` leaves such keys out.
- **Where a key lives is decision 3.** The text says the key is the resource's id. Built here
  as `kv/` and then the key.

### Memories

| Command | The operation | The primitive under it | Today |
|---|---|---|---|
| `bd remember TEXT [--key K]` | `memory/remember` | `PUT /{key}` of a `memory/Memory` | yes |
| `bd recall KEY` | `memory/recall` | `GET /{key}` | yes |
| `bd memories [SEARCH]` | `memory/memories` | `GET /-/list`, type `memory/Memory` | yes |
| `bd forget KEY` | `memory/forget` | `DELETE /{key}` | yes |

- With no `--key`, bd makes the key from the text, as natively, so the write is still one
  `put`.
- `bd memories SEARCH` adds a `matches` test on the title and the body.
- `--force` is about a local size budget (`memories.budget-chars`). It needs a count of what
  is stored, which is a second request. bd writes without the budget check and says so.
- **A forgotten key cannot be remembered again on a service that keeps revisions**, on the
  primitive carrier: the delete spends the id. bd refuses with a hint that says why.
  **Gap 11.**
- `bd forget` on the primitive carrier needs `delete.precondition`. A memory key is a bare
  id, so bd guards the delete with "is a memory"; without the guard it could remove some
  other resource, and bd refuses.

### Comments and labels

The standard library defines both as resources that point at their target. It defines no
operation for either. The issue package has `issue/comment`. So today the primitive is the
only carrier, and **gap 2** is the missing operation family.

| Command | The request | Needs | Today |
|---|---|---|---|
| `bd comments ID` | `GET /-/list`: type `stdlib/Comment`, `target` is ID | `list` with `compare` | yes |
| `bd comment ID TEXT`, `bd comments add ID TEXT` | `POST /-/create` of a `stdlib/Comment` | `create` | yes |
| `bd label add ID NAME`, `bd tag ID NAME` | `PUT /labels/{target}/{name}` of a `stdlib/Label` | `put` | yes |
| `bd label remove ID NAME` | `DELETE /labels/{target}/{name}` | `delete` | yes |
| `bd label list ID` | `GET /-/list`: type `stdlib/Label`, `target` is ID | `list` with `compare` | yes |
| `bd label list-all` | `call stdlib/count`, grouped by name; else `list` of every Label | gap 1; else `list` | yes, by `list` |
| `bd label rename OLD NEW` | a new operation: **gap 3** | | no |
| `bd label remove ID --prefix P` | a filter form of `stdlib/deleteResources` | not proposed yet | no |
| several ids, or several labels, in one command | `call stdlib/batch` | `batch` reflected | stand-in only |

- **Comments print in the native shape**: id, target, author, text, time. The author is the
  one the service computed from who wrote it. `comments add --author NAME` asks to write as
  someone else, which no BDP request can do; it is refused.
- **Comment order** is by birth time, then id, as the standard library says. bd sorts the set
  itself.
- **A label's id is made from its key** (decision 4). That is what makes add, remove and
  "add it twice" each one request with no lookup.
- **A removed label cannot be added again on a service that keeps revisions**, for the same
  reason as a forgotten memory. **Gap 11.**
- Comments made in the same second have no order to recover on a service that stamps to the
  second (gastownhall/bdp#812). The other places where the output is not yet the native one
  are listed in gastownhall/bdp#813.
- `bd comments ID` natively fails when ID does not exist. One `list` cannot tell "no such
  issue" from "no comments". On a BDP service bd prints an empty list. **Gap 4.**

### Events

| Command | The request | Needs | Today |
|---|---|---|---|
| `bd events tail [--since C] [--limit N]` | `GET /sys/changes/-/pull?after=C&limit=N` | `pull` | yes (bdp-rs) |
| `bd events tail --follow` | the same, as a stream | `pull.sse` or `pull.jsonl` | no |
| `bd events export` | `pull` from the start, to the end | `pull` | yes (bdp-rs) |
| `bd events prune` | no operation | | no |

These cannot be the same byte for byte, and should not pretend to be:

- A native record is `{seq, ts, op, issue_id, actor, issue}`. A BDP change is Core's
  `ChangeEvent`. bd prints the service's record as it is, one a line.
- `--since` natively takes a number. On a BDP service it takes the cursor the last run
  printed, and `0` means the start.

### Settings and upkeep: the operations package

The package (`specs/src/packages/ops`) names the right operation for each of these, and says
of itself "specified, not built". So the design is the mapping, and each command is refused
until a service offers the operation.

| Command | The operation |
|---|---|
| `bd config get`, `set`, `unset`, `list`, `show` | `ops/config/get`, `set`, `unset`, `list` |
| `bd config set-many` | `stdlib/batch` of `ops/config/set` |
| `bd gc`, `bd compact`, `bd flatten`, `bd admin compact` | `ops/maintain` |
| `bd purge` | `ops/purge` |
| `bd prune`, `bd admin cleanup` | a filter form of `stdlib/deleteResources` (type, status and age); not proposed yet |
| `bd recompute-blocked` | `ops/recompute` |
| `bd events prune` | none: **gap 5** |

`bd config` has two halves. Keys kept in the workspace's own `config.yaml` (among them
everything under `bdp.`) never reach the service and work today. Keys kept in the store are
the ones that need `ops/config`.

### No BDP form yet

| Command | Why | Recommendation |
|---|---|---|
| `bd rename OLD NEW` | no primitive changes an id | refuse. An alias (`sys/aliases`) gives a second name, which is not a rename. |
| `bd rename-prefix` | the same, for every id | refuse |
| `bd diff FROM TO` | compares two commits of the whole store; BDP has a revision per resource and no store-wide one | refuse; `bd history ID` and `bd events tail` are the BDP reads |
| `bd restore ID` | reads content from before a Dolt compaction | refuse; `bd bdp get ID@REV` reads any kept revision |

### The backend's own

`bd dolt`, `bd vc`, `bd branch`, `bd sync`, `bd federation`, `bd backup`, `bd conflicts`,
`bd repo`, `bd migrate`, `bd sql`, `bd init`, `bd bootstrap`, `bd serve`, `bd doctor`: each is
about the local database, its history or its peers. A BDP workspace has none. bd refuses
each with one sentence saying so. Two point somewhere useful: `bd backup` names
`bd export --all`, and `bd doctor` names `bd ping`.

### The flags every command takes

| Flag | On a BDP service |
|---|---|
| `--json`, `--format json` | the native JSON shape for the commands on this page (decision 6) |
| `--output-mode json` | the service's answer to the one request sent, on every routed and generic command (decision 6) |
| `--quiet`, `--verbose`, `--no-color` | bd's own, unchanged |
| `--readonly` | bd refuses every write before sending |
| `--actor NAME` | refused on a writing command when the flag is given: the service decides who the caller is, and a write under a name the service did not record would be a wrong record. **Gap 6.** |
| `--db`, `--database`, `--global`, `--dolt-auto-commit`, `--sandbox`, `--ignore-schema-skew` | about a local database: refused when given |
| `-C DIR` | unchanged: it picks the workspace |

## Decisions for Donna

Each is built the recommended way so it can be tried. None is ruled.

**1. May bd send the primitive when the service does not offer the operation?** Ruled
(Donna, 2026-12-10, second ruling, replacing her first of the same day): "If operation is
there, use it. If not, if primitive is there, use it. Else fail." That is the order in "How a
command finds its request" above. The first ruling (primitive first, when its one request
answers the command line by itself) was built and measured, then reverted: on Shelly's build it
refused `bd memories SEARCH` and `bd label list-all`, and `bd kv list --prefix` hit a glob that
bdp-rs advertises and refuses (gastownhall/bdp#818). The rest of this entry is the record of
the question.
- Context: the 3A ruling says a verb binds to an operation. No service reflects `kv/get`,
  `memory/remember` or the rest today.
- Alternatives: (a) operation only; (b) the operation first, else the primitive it is a thin
  face of.
- Trade-offs: (a) is one rule, and nothing on this page runs anywhere until services host
  the families. (b) runs today on bdp-rs and typegraph, and it is safe only where the
  operation's text makes it a plain face of one primitive. An operation with a rule of its
  own (the reserved-key guard) has that rule kept by bd as well.
- Recommendation: (b), limited to the operations whose text says "a facade over" a primitive.

**2. May a read that natively returns everything follow the cursor?** Ruled (Donna,
2026-12-10): (b). Cursored sequences are being remodeled as channels, so how bd reads to the
end follows Lydia's remodel. Lydia (2026-12-10): in 0.2.3 `list` and `revisions` stay
one page and a cursor, and following cursor-only pages to a page with no cursor is right.
The change feed never ends, so `bd events export` stops at the first page with `head: true`
(bd does). Her 0.2.4 proposal, not ruled, moves a filtered read to `pull` on
`/sys/resources`; bd's loop would change only its URL.
- Context: `bd kv list`, `bd comments ID`, `bd label list`, `bd memories`, `bd versions` and
  `bd events export` print a whole set, and their JSON shapes have no place for a cursor.
- Alternatives: (a) one request, print the first page, warn; (b) follow the cursor to the
  end; (c) an operation that returns the whole set.
- Trade-offs: (a) keeps one request and quietly breaks every script on a long set. (b) is
  the same read continued: under #806 the cursor carries the selection, so nothing is
  re-sent and nothing fans out. (c) only moves the paging into the operation's answer.
- Recommendation: (b), for these six, with `--limit` still honoured where the command has it.
  It also argues for `bd export` following its cursor, which #807 leaves the other way.

**3. Where does a kv key live?**
- Context: the kv text says "the id is the key". Then `bd kv set bd-12 x` is a `put` at
  `bd-12`, which replaces an issue with that id.
- Alternatives: (a) the key is the id; (b) the id is `kv/` and then the key; (c) the key is
  the id and `kv/set` must refuse an id held by another type.
- Trade-offs: (a) lets a typo destroy a resource. (c) fixes the operation but not the plain
  `put`, which cannot check a type in the same request. (b) cannot collide, makes "every kv
  entry" a cheap read by prefix, and costs three characters in `bd show kv/KEY`.
- Recommendation: (b). The same question exists for `bd remember --key`; there a Memory is a
  bead in its own right and its key is its id, as the memory package says. I left that alone.
- One thing (b) does not do by itself (Lydia's Core read): a client can still create some other
  resource with an id under `kv/`. So the kv text should also say that `kv/set` refuses an id
  held by another type, or that `kv/` holds kv entries only.

**4. How is a label's id made?**
- Context: a Label's key is (target, name). Core cannot derive an id from a key before 0.2.4,
  so the text asks the service to guard it, and admits two replicas can make two labels.
- Alternatives: (a) `create`, and trust the service's guard; (b) `put` at an id made from the
  key: `labels/`, the target's id, `/`, the name. The id is always three segments: in both the
  target's id and the name, `%` and `/` are percent-encoded, and so is a value that is only
  `-`. (An id may hold `/`, so without that, target `a/b` with name `c` and target `a` with
  name `b/c` would be one id. Lydia's Core read caught this.)
- Trade-offs: (a) needs a lookup before every remove, and gives duplicates on a store with no
  guard. (b) makes add, re-add and remove one request each on any store, and gives the
  replica guarantee now: the same key is the same id everywhere. Its cost is that the rule
  for making the id becomes part of the standard library, and every client must follow it.
- Recommendation: (b), written into the standard library next to `Label`.

**5. What file does `bd import` read?**
- Alternatives: (a) only a BDP export stream; (b) also native bd JSONL, converted by bd.
- Trade-offs: (b) is what moves a project from native bd onto a BDP service, and it is the
  issue package's mapping run backwards over every field, comment, label and dependency.
- Recommendation: (a) now. (b) is real work and belongs with the issue commands.

**6. What does `--json` print?** Ruled in part (Donna, 2026-12-10).
- Ruled: `--json` stays as it is today, so CI keeps passing: the eight commands of #807
  print BDP resources, the commands on this page print native shapes. The BDP json, the
  service's answer to the one request sent, is printed under `--output-mode json` on every
  routed and generic command.
- Open: what `--json` prints in the end. Chris rules on that.
- Context: the commands here have small native shapes (`{"count": 3}`, a key and a value),
  and scripts read them.
- Recommendation for the final ruling: native shapes under `--json` everywhere, through the
  native printers, so they cannot drift.

**7. May `bd edit` read and then write?**
- Context: the command is a read, a person in an editor, then a write. The rule against
  reading before writing was about hidden extra requests.
- Recommendation: allow it. The write is guarded by the revision that was read, so an edit
  that raced another is refused, not lost.

## A stable set of CLI operations

**Direction (Donna, 2026-12-10):** "the CLI work should focus WAY less on primitives at this
point and instead on a stable set of operations that map 1:1 to CLI commands. show/list are
unique. For everything else, I think we default to an operation that was specifically designed
to work well with the current CLI. And for completeness, we already have "showMany" and
"deleteMany" - we can do the same for list, revisions, et al."

Then, the same day:
- "the same for list, revisions" means **CLI-shaped operations** over them.
- "I would not bother at this point to do patchMany/putMany. I think updateMany is sufficient
  given that we don't have put/patch CLI surface to worry about."
- "I'll defer to you if you want to use a single name for many|one. Like: showResources(resources:
  [ref<any>], ...), updateResources(resources: [ref<any>], ...), deleteResources(resources:
  [ref<any>], ...)"

- Asked whether `bd list` and `bd history` should get their own operations or stay on the
  `enumerate` and `revisions` reads: "Own operations". The primitives stay as bd's fallback.

**Decided (Brianna, holding the package-design pen): one operation per command, for one
resource or many, named with the plural.** The argument is always `resources`, a list. So
`bd show A` and `bd show A B` are the same operation with one or two entries, and a command
binds to exactly one operation, as the 3A rule wants. The rest of this section is a proposal
for the standard library, not ruled text.

- **Each operation is shaped for its command.** Its arguments are the command's flags. Its
  answer carries what the command prints, so the one request is enough. That is also the fix
  for the reads in gastownhall/bdp#813 whose answers are references only.
- **The primitive stays as the fallback** (decision 1): bd sends the operation if the service
  offers it, else the primitive under it, else it refuses. `show` and `list` are the
  primitives that matter most here: they are what a service with no standard library still
  answers.
- **No `put` or `patch` forms.** The CLI has no `put` or `patch` commands; `bd update` is the
  one write.

| Command | Operation | State |
|---|---|---|
| `bd show ID...` | `stdlib/showResources`; else Core `show` for one id | renames `getMany` |
| `bd list` | `stdlib/listResources`; else Core `list` (`enumerate`) | new |
| `bd update ID... [flags]` | `stdlib/updateResources`; else Core `patch` for one id | new; `batch` today for several |
| `bd delete ID...` | `stdlib/deleteResources`; else Core `delete` for one id | renames `deleteMany` |
| `bd history ID`, `bd versions ID` | `stdlib/showHistory`; else Core `revisions` | new |
| `bd count`, `bd status`, `bd label list-all` | `stdlib/count` with `groupBy` | `count` in the text; `groupBy` is gap 1 |
| `bd search`, `bd stale` | `stdlib/query`, `stdlib/stale` | in the text (`stale` is gap 9) |
| `bd kv get/set/clear/list` | `stdlib/kv/...` | being brought back (gap 7); kv deferred |
| `bd remember`, `recall`, `memories`, `forget` | `memory/...` | in the memory package |
| `bd comment(s)` | `stdlib/comment/add`, `stdlib/comment/list` | new (gap 2) |
| `bd label add/remove/list/rename` | `stdlib/label/...` | new (gap 2); waits on gastownhall/bdp#817 |
| `bd duplicates`, `find-duplicates`, `lint` | `stdlib/duplicates`, `similar`, `lint` | in the text; answers to carry the printed columns |
| `bd batch` | `stdlib/batch` | in the text (gap 10) |
| `bd import`, `bd export`, `bd events` | Core `import`, `export`, the change feed | unchanged: they speak BDP's own format |
| `bd config`, `gc`, `purge` and the rest | the operations package | specified, not built |

While services move, bd reads the old names too (`getMany`, `showMany`, `deleteMany`); the new
name wins when a service offers both.

### Proposed: `stdlib/showResources`

`getMany` renamed, with `refs` renamed `resources`. Nothing else changes: one consistent
snapshot, answered as `found` (each hit tagged with the ref the caller passed) and `missing`.

```lumen
---: Resolves one or more refs within one scope against a single consistent snapshot.
---cli.name: "show"
---bdp.path: stdlib/showResources
fn showResources(
    ---: The refs to resolve.
    resources: [ ref<any> ],

    ---: Projects each hit.
    select?:   selector
  )
  ---: The hits, each tagged with the ref the caller passed, and the refs that did not resolve.
  -> ShowResourcesResult
```

`ShowResourcesResult` is today's `GetManyResult`, renamed.

### Proposed: `stdlib/listResources`

`bd list` in one request, answered with what it prints.

```lumen
---: The current resources in `scope` that match `where`, up to `limit`, in one answer.
---cli.name: "list"
---bdp.path: stdlib/listResources
fn listResources(
    ---: Where to look.
    scope:   Scope,

    ---: The command's filter flags, lowered as `bd query` lowers them.
    where?:  QueryExpr,

    ---: The sort keys, primary first (`--sort`, `--reverse`).
    sort?:   [ Sort ],

    ---: The most to return (`--limit`). 0 means as many as the service's `maxLimit` allows.
    limit?:  integer = 50,

    ---: Projects each resource.
    select?: selector
  )
  ---: The resources, and whether `limit` cut the answer short.
  -> ListResourcesResult
```

`ListResourcesResult` is `{ items: [Resource], truncated: bool }`.

- **Why not `query`?** `query` answers with a page and a way to read on. `bd list` prints one
  set and, natively, a note when `--limit` cut it short ("use --limit 0 for all"). With no
  cross-command resume in 0.2.3, the note is all bd needs.
- **The 50 default** is native bd's. Every read is bounded by the service's `maxLimit`
  (Core), so `limit` never asks for more than that: 0 means up to `maxLimit`, and `truncated`
  says when the answer was cut. bd then prints native's note.

### Proposed: `stdlib/updateResources`

`bd update` in one request, for one resource or many.

```lumen
---: Applies one change to one or more resources, settling each target as its own outcome.
---cli.name: "update"
---bdp.path: stdlib/updateResources
command updateResources(
    ---: The targets.
    resources:     [ unpinned<any> ],

    ---: The change, as Core `patch` takes it: the command's field flags, lowered as today.
    patch:         Patch,

    ---: Compute every outcome without committing.
    dryRun?:       bool = false,

    ---: Revision guard; one target only (faults `400` when `len(resources) ≠ 1`).
    ifRevision?:   Rev,

    ---: State guard (`--if-status` and the like). A target that fails it is `blocked`.
    precondition?: Filter
  )
  ---: One outcome per target, in request order.
  -> [ UpdateOutcome ]
```

- **Its guards are `deleteResources`' guards,** and each target settles as its own outcome,
  as `deleteResources` does. The change itself is exactly Core `patch`'s; the operation adds
  arity, not new update semantics.
- **Not atomic.** Native `bd update A B` updates each issue and reports each. A caller that
  needs all or nothing uses `batch` with `atomic: true`.
- `UpdateOutcome` follows `DeleteOutcome`: updated (with the new revision), blocked, missing,
  or a fault.

### Proposed: `stdlib/deleteResources`

`deleteMany` renamed, with `refs` renamed `resources`. `cascade`, `dryRun`, `ifRevision` and
`precondition` are unchanged, and so is the `[ DeleteOutcome ]` answer.

### Proposed: `stdlib/showHistory`

`bd history ID` and `bd versions ID` in one request.

```lumen
---: The kept revisions of one resource, newest first, in one answer.
---cli.name: "history"
---bdp.path: stdlib/showHistory
fn showHistory(
    ---: The resource.
    resource: ref<any>,

    ---: The most to return, the newest kept (`--limit`). 0 means up to the service's `maxLimit`.
    limit?:   integer = 0,

    ---: Projects each revision.
    select?:  selector
  )
  ---: The revisions, whether the service records them, and whether `limit` cut them short.
  -> ShowHistoryResult
```

`ShowHistoryResult` is `{ revisions: [Resource], recording: bool, truncated: bool }`.

- **Newest first**, as native bd prints both commands. Measured 2026-12-10 in a throwaway native
  workspace: three edits of one issue; `bd history` and `bd versions` both list the newest
  first, and `bd history --limit 1` keeps the newest.
- **`recording`** is the field native `bd versions --json` prints. It is `false` on a service
  whose `revisionModel` is `unversioned`, which answers with no revisions instead of a fault.
  bd then prints what native prints when recording is off.
- **One resource, not a list.** Native `bd history` and `bd versions` take one id.
- **Bounded like every read:** `maxLimit` caps it, and `truncated` says when it did.
- `bd history --events` (database audit events) stays refused: it is about bd's own store.

## What the specs need

| # | Gap | Whose |
|---|---|---|
| 1 | `stdlib/count` has no `groupBy`. `bd count --by-*`, `bd status` and `bd label list-all` each need grouped counts in one request. | standard library (mine to propose) |
| 2 | No operation family for comments and labels, where the 3A rule wants one. | standard library |
| 3 | No way to change many resources in one request: `bd update A B`, and by a filter, `bd label rename`. `updateResources` (proposed above) covers the first; the second waits on gastownhall/bdp#817. | standard library |
| 4 | Whether creating an annotation whose target never existed is refused. The text says a target may be retired; it is silent on never existing. | standard library |
| 5 | No operation for trimming the change feed. | operations package |
| 6 | No way for a trusted caller to name the actor (`--actor`, `comments add --author`). | Core, with the authn guidance (#732) |
| 7 | `stdlib/kv` is not on main (lost with #572); decision 3 changes its ids. | Shelly is bringing it back |
| 8 | `KvEntry` and `Memory` ids can collide with any other resource. | standard library, memory package |
| 9 | `stale` in the standard library still takes a duration and reads `updatedAt`. The ruled fix (`days`, the last commit time) was lost with #572. | Shelly is bringing it back |
| 10 | `BatchItem` does not say what a primitive's arguments are called inside a batch. Core's answer (Lydia): the parameter names of its declaration, so a patch item is `resource` and `patch`. One sentence in the `BatchItem` text. | standard library |
| 11 | A resource whose id is made from its key cannot be written again after it is removed, on a service that keeps revisions (`permanent` ids). Measured: gastownhall/bdp#811, with four alternatives. `bd kv clear` avoids it; labels and memories cannot. | standard library, memory package; Donna to rule |

## Measured: the first wave

`bd kv`, `bd remember` and its three, `bd comment` and `bd comments`, `bd label` and `bd tag`,
`bd versions` and `bd ping` are built (donnabox/beads#390, at ac3c4cd86). One script runs up
to 50 checks per service and judges each by the content of the answer.

| Service | Carrier | Pass | Not passed |
|---|---|---|---|
| bdp-rs, branch `shelly/stdlib-list-experiment` | primitives | 47 | 2: add again after remove (gap 11) |
| bdp-rs, in-memory store | primitives | 47 | 2: the same |
| bdp-rs, file store (keeps no revisions) | primitives | 48 | `bd versions` is refused, saying the service keeps no revisions |
| typegraph-bdp, sqlite | primitives | 47 | 2: the same as the first row |
| a stand-in that adds the `kv` and `memory` operations | operations | 47 | 2: the same |
| chris-bot (read only) | primitives | 1 (`bd ping`) | 3 lists refused: its is-type test has another spelling (gastownhall/bdp#747) |

The stand-in is mine on both ends: it shows that bd sends what this page says, and nothing
about a real service. No real service reflects the `kv` or `memory` operations yet.

## Measured: the second wave

Built on the same branch, at bf4361b72 (db0005fdc with the three commands named below): `bd count`, `bd search`, `bd stale`, `bd status`,
`bd list --sort` sent as `query`, `bd show` and `bd delete` of several ids, `bd update` of
several ids, `bd batch`, `bd label add` and `remove` of several, `bd import`, `bd events tail`
and `export`, `bd priority`, `bd q`, `bd edit`, `bd create-form`, the flags every command
takes, and a class in bd for every one of the 324 command paths. The script now runs up to 86
checks per service, both waves together.

| Service | Pass | Refused by bd (exit 3) | Not passed |
|---|---|---|---|
| a stand-in with `count`, `getMany` (proposed `showResources`), `deleteMany`, `batch`, `query`, `kv`, `memory` | 82 | 2: grouped counts, off by default (gap 1) | 2: gap 11 |
| bdp-rs, branch `shelly/stdlib-list-experiment` (`query`, cut `export`, `import`) | 68 | 12: no `count`, `getMany` (proposed `showResources`), `deleteMany`, `batch` | 2: gap 11 |
| bdp-rs, in-memory store | 63 | 19: those, and no `query` | 2: gap 11 |
| bdp-rs, file store | 64 | 19 | `bd versions`: it keeps no revisions |
| typegraph-bdp, sqlite | 60 | 20: those, and no `matches`, no `export` | 2: gap 11 |

- **Every refusal sends nothing, exits 3, and names the operation that is missing.** Nothing
  fails in any other way on any of the five.
- The eight commands of #807 are 51 of 51 on Shelly's build and on the stand-in.
- A real import (a whole export, back into the store it came from) ran on three bdp-rs
  stores. No resource was doubled, but each record was written again as a new revision:
  with no `dedup`, Core's import applies every record. Native `bd import` keeps the local row
  on a tie, so `bd import --dedup` is the nearer match there, and bd's tally cannot tell a
  new resource from a rewritten one (gastownhall/bdp#813).
- `bd stale` has only been seen to return an empty list: every test resource is from today.
- The stand-in cannot roll back, so "a batch with a failing line changes nothing" passes
  there because the failing line is checked first. It says nothing about a real `batch`.

What the build settled, and where it left the text of this page:

- **`bd count` has no primitive under it.** No one request counts, so it is refused without
  `stdlib/count`. The grouped forms and `bd status` are behind the setting
  `bdp.count-groupby`, because `groupBy` is not in the text (gap 1).
- **`bd search` needs `query`.** A title or an id is an OR, and Core's `list` has none.
- **`bd stale` goes as `query`, oldest first**, not as `stdlib/stale`: no service offers it,
  and its text disagrees with its ruling (gap 9).
- **`bd events` prints Core's change events**, not bd's journal records. `--since` is refused:
  it is a number, and a place in the feed is a cursor. `--follow` is refused until bd reads
  the feed as a stream.
- **`bd edit` is behind the setting `bdp.edit`** until decision 7 is ruled.
- **`bd import` and `bd export` are not a round trip by default** (gastownhall/bdp#814): the
  default export is partial, and Core's import refuses a partial stream. `bd export --all` is.
- **A batch item names its primitive bare** (`patch`, `create`, `put`, `delete`), with the
  target as the argument `resource`. The text calls `op` a path and does not say what a
  primitive's path is. This belongs with gap 10.
- **`bd duplicates`, `bd find-duplicates` and `bd lint` are built against stubs only**
  (db0005fdc). Each is one `call` of `stdlib/duplicates`, `similar` or `lint`; no service or
  stand-in reflects them, so on every service tested each is refused, exit 3, naming its
  operation. Their answers are references only, so the native title, status and priority
  columns have no source in one request (gastownhall/bdp#813).
- **`bd where`, `bd info` and `bd context` are unchanged.** They answer about the workspace
  and touch no store, as natively.
- Two services answer `pull` in two shapes; bd reads both (gastownhall/bdp#815).
- The places where output or flags are not the native ones are in gastownhall/bdp#813.

## Build order

1. `bd kv`, `bd remember` and its three, `bd comments`, `bd label`, `bd versions`, `bd ping`,
   `bd priority`, `bd q`: primitives only, so they run on real services now.
2. `bd count`, `bd search`, `bd stale`, `bd import`, `bd events`: need `query`, `count`,
   `import` or `pull`.
3. `bd batch` and the several-ids forms: need `batch`, `showResources`, `updateResources`, `deleteResources`.
4. Refusals with reasons for the backend's own commands, the operations package's commands
   and the four with no form.

A table in bd classes every command path, as this page's appendix does, and a test fails
when a command is added without a class.

## Appendix: every command path

<!-- Generated by classify.py from bd's pinned command tree (cmd/bd/testdata/command_tree/tree.golden). -->

### Already on a BDP service (#807)

8 command paths.

| Command | Flags of its own | Carried by |
|---|---|---|
| `bd create` | 50 | `create` |
| `bd delete` | 6 | `delete` |
| `bd export` | 12 | `export` |
| `bd history` | 4 | `revisions` |
| `bd list` | 71 | `list` |
| `bd query` | 9 | stdlib `query` |
| `bd show` | 19 | `get` |
| `bd update` | 44 | `patch` |

### Already speaks BDP

17 command paths.

`bd asbuilt`, `bd bdp`, `bd bdp call`, `bd bdp create`, `bd bdp delete`, `bd bdp explain`, `bd bdp get`, `bd bdp list`, `bd bdp pull`, `bd bdp put`, `bd bdp revisions`, `bd bdp update`, `bd call`, `bd connect`, `bd pull`, `bd reflect`, `bd stdlib`.

### This design: builds on Core and the standard library

41 command paths.

| Command | Flags of its own | Carried by |
|---|---|---|
| `bd batch` | 3 | stdlib `batch` |
| `bd comment` | 2 | `create` of a `stdlib/Comment` |
| `bd comments` | 1 | `list` of `stdlib/Comment` |
| `bd comments add` | 2 | `create` of a `stdlib/Comment` |
| `bd context` | 0 | no request: prints the service URL |
| `bd count` | 35 | stdlib `count` |
| `bd create-form` | 1 | `create` (the form is bd's own) |
| `bd duplicates` | 2 | stdlib `duplicates` |
| `bd edit` | 5 | `get`, then a guarded `patch` |
| `bd events` | 0 | group |
| `bd events export` | 1 | `pull` of `sys/changes` |
| `bd events tail` | 4 | `pull` of `sys/changes` |
| `bd find-duplicates` | 6 | stdlib `similar` |
| `bd forget` | 0 | `memory/forget`, or `delete` |
| `bd import` | 4 | `import` |
| `bd info` | 3 | `GET /` and the capabilities record |
| `bd kv` | 0 | stdlib `kv` family, or the primitive under it |
| `bd kv clear` | 0 | stdlib `kv` family, or the primitive under it |
| `bd kv get` | 0 | stdlib `kv` family, or the primitive under it |
| `bd kv list` | 1 | stdlib `kv` family, or the primitive under it |
| `bd kv set` | 0 | stdlib `kv` family, or the primitive under it |
| `bd label` | 0 | group |
| `bd label add` | 0 | `put` of a `stdlib/Label` |
| `bd label list` | 0 | `list` of `stdlib/Label` |
| `bd label list-all` | 0 | stdlib `count` grouped by name, or `list` |
| `bd label remove` | 1 | `delete` of a `stdlib/Label` |
| `bd label rename` | 1 | needs a new operation |
| `bd lint` | 2 | stdlib `lint` |
| `bd memories` | 0 | `memory/memories`, or `list` |
| `bd note` | 2 | as `bd update --append-notes`: waits on `updateResource` |
| `bd ping` | 0 | `GET /` |
| `bd priority` | 0 | `patch` (as `bd update --priority`) |
| `bd q` | 4 | `create` (as `bd create --silent`) |
| `bd recall` | 0 | `memory/recall`, or `get` |
| `bd remember` | 2 | `memory/remember`, or `put` |
| `bd search` | 26 | stdlib `query` |
| `bd stale` | 6 | stdlib `stale`, or `list` |
| `bd status` | 4 | stdlib `count`, grouped |
| `bd tag` | 0 | as `bd label add` |
| `bd versions` | 0 | `revisions` |
| `bd where` | 0 | no request: prints the service URL |

### This design: waits on the operations package

17 command paths.

| Command | Flags of its own | Carried by |
|---|---|---|
| `bd admin` | 0 | group |
| `bd admin cleanup` | 5 | stdlib `deleteResources`, filter form |
| `bd admin compact` | 15 | `ops/maintain` |
| `bd compact` | 3 | `ops/maintain` |
| `bd config` | 0 | group |
| `bd config get` | 0 | `ops/config/get` |
| `bd config list` | 0 | `ops/config/list` |
| `bd config set` | 1 | `ops/config/set` |
| `bd config set-many` | 1 | stdlib `batch` of `ops/config/set` |
| `bd config show` | 1 | `ops/config/list` |
| `bd config unset` | 0 | `ops/config/unset` |
| `bd events prune` | 1 | no operation yet |
| `bd flatten` | 2 | `ops/maintain` |
| `bd gc` | 6 | `ops/maintain` |
| `bd prune` | 6 | stdlib `deleteResources`, filter form |
| `bd purge` | 7 | `ops/purge` |
| `bd recompute-blocked` | 0 | `ops/recompute` |

### This design: no BDP form yet

4 command paths.

| Command | Flags of its own | Carried by |
|---|---|---|
| `bd diff` | 0 | no store-wide revision to compare |
| `bd rename` | 0 | no primitive changes an id |
| `bd rename-prefix` | 3 | no primitive changes an id |
| `bd restore` | 1 | compaction is the backend's |

### No store involved: works today

50 command paths.

`bd`, `bd audit`, `bd audit label`, `bd audit record`, `bd codex-hook`, `bd comments list`, `bd completion`, `bd completion bash`, `bd completion fish`, `bd completion powershell`, `bd completion zsh`, `bd cursor-hook`, `bd formula`, `bd formula convert`, `bd formula list`, `bd formula schema`, `bd formula show`, `bd help`, `bd hooks`, `bd hooks install`, `bd hooks list`, `bd hooks run`, `bd hooks uninstall`, `bd human`, `bd init-safety`, `bd mail`, `bd metrics`, `bd metrics example`, `bd metrics off`, `bd metrics on`, `bd onboard`, `bd preflight`, `bd prime`, `bd quickstart`, `bd rules`, `bd rules audit`, `bd rules compact`, `bd schema`, `bd send-metrics`, `bd setup`, `bd upgrade`, `bd upgrade ack`, `bd upgrade review`, `bd upgrade status`, `bd version`, `bd worktree`, `bd worktree create`, `bd worktree info`, `bd worktree list`, `bd worktree remove`.

### Issue-specific: out of scope

86 command paths.

`bd assign`, `bd blocked`, `bd children`, `bd close`, `bd cook`, `bd defer`, `bd dep`, `bd dep add`, `bd dep cycles`, `bd dep list`, `bd dep relate`, `bd dep remove`, `bd dep tree`, `bd dep unrelate`, `bd duplicate`, `bd epic`, `bd epic close-eligible`, `bd epic status`, `bd gate`, `bd gate add-waiter`, `bd gate check`, `bd gate create`, `bd gate discover`, `bd gate list`, `bd gate resolve`, `bd gate show`, `bd graph`, `bd graph check`, `bd heartbeat`, `bd human dismiss`, `bd human list`, `bd human respond`, `bd human stats`, `bd label propagate`, `bd link`, `bd merge-slot`, `bd merge-slot acquire`, `bd merge-slot check`, `bd merge-slot create`, `bd merge-slot release`, `bd migrate-issues`, `bd migrate-personal`, `bd mol`, `bd mol bond`, `bd mol burn`, `bd mol current`, `bd mol distill`, `bd mol last-activity`, `bd mol pour`, `bd mol progress`, `bd mol ready`, `bd mol seed`, `bd mol show`, `bd mol squash`, `bd mol stale`, `bd mol wisp`, `bd mol wisp create`, `bd mol wisp gc`, `bd mol wisp list`, `bd orphans`, `bd promote`, `bd provenance`, `bd provenance by-ref`, `bd provenance log`, `bd provenance record`, `bd ready`, `bd reclaim`, `bd reopen`, `bd set-state`, `bd ship`, `bd state`, `bd state list`, `bd statuses`, `bd supersede`, `bd swarm`, `bd swarm create`, `bd swarm list`, `bd swarm status`, `bd swarm validate`, `bd todo`, `bd todo add`, `bd todo done`, `bd todo list`, `bd types`, `bd unclaim`, `bd undefer`.

### Issue-specific: a tracker sync client

36 command paths.

`bd ado`, `bd ado projects`, `bd ado pull`, `bd ado push`, `bd ado status`, `bd ado sync`, `bd github`, `bd github pull`, `bd github push`, `bd github repos`, `bd github status`, `bd github sync`, `bd gitlab`, `bd gitlab projects`, `bd gitlab pull`, `bd gitlab push`, `bd gitlab status`, `bd gitlab sync`, `bd jira`, `bd jira pull`, `bd jira push`, `bd jira status`, `bd jira sync`, `bd linear`, `bd linear pull`, `bd linear push`, `bd linear status`, `bd linear sync`, `bd linear teams`, `bd notion`, `bd notion connect`, `bd notion init`, `bd notion pull`, `bd notion push`, `bd notion status`, `bd notion sync`.

### The backend's own: refused, with a reason

65 command paths.

`bd admin reset`, `bd backup`, `bd backup init`, `bd backup remove`, `bd backup restore`, `bd backup status`, `bd backup sync`, `bd bootstrap`, `bd branch`, `bd config apply`, `bd config drift`, `bd config validate`, `bd conflicts`, `bd conflicts list`, `bd conflicts resolve`, `bd conflicts show`, `bd db-proxy-child`, `bd doctor`, `bd dolt`, `bd dolt clean-databases`, `bd dolt commit`, `bd dolt drop-database`, `bd dolt killall`, `bd dolt pull`, `bd dolt push`, `bd dolt remote`, `bd dolt remote add`, `bd dolt remote list`, `bd dolt remote remove`, `bd dolt remote reset-data`, `bd dolt set`, `bd dolt show`, `bd dolt start`, `bd dolt status`, `bd dolt stop`, `bd dolt test`, `bd federation`, `bd federation add-peer`, `bd federation list-peers`, `bd federation remove-peer`, `bd federation status`, `bd federation sync`, `bd init`, `bd migrate`, `bd migrate from-proxied-server-to-server`, `bd migrate from-proxied-server-to-shared-server`, `bd migrate from-server-to-proxied-server`, `bd migrate from-shared-server-to-proxied-server`, `bd migrate hooks`, `bd migrate issues`, `bd migrate legacy-sqlite`, `bd migrate schema`, `bd migrate sync`, `bd repo`, `bd repo add`, `bd repo list`, `bd repo remove`, `bd repo sync`, `bd serve`, `bd sql`, `bd sync`, `bd vc`, `bd vc commit`, `bd vc merge`, `bd vc status`.

