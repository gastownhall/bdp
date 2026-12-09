# Routing bd's core commands: primitive, generic operation, or issue operation

Status: proposal, for Donna's ruling. Author: Brianna (Stage-2 design pen). 2026-12-09.

Scope: `bd show`, `bd list`, `bd create`, `bd update` and `bd delete`, when bd is connected to a
BDP service. It does not design the issue package, `query`/`search`, or memory. Those are the
next buckets, and they build on the rule set here.

## The question

Donna, 2026-12-08:

> How do we get the core bd CLI commands (e.g., bd delete|create|show|update|list) that would
> LIKELY map to bdp primitives to actually "be right"?
>
> - If flags and semantics match, use primitive.
> - If the flags and semantics are generic but don't match a primitive, define an operation in
>   stdlib (e.g., updateResource) and map to that.
> - If the flags and semantics are issue specific, route to an issue-specific operation.
>
> I think that perhaps the ideal is to dynamically figure it out to get maximum reach?

## Short answer

Yes to the three-step rule, and yes to deciding it dynamically. Five things make it work.

1. **Keep two decisions apart.** *Binding* is what a command looks like: its name, flags and
   help. *Dispatch* is what bd sends. The earlier rulings (an operation's `cli.name` defines the
   verb; #579's `*Resource` family) settle binding. This question is dispatch. They do not
   conflict: bd binds to the operation and sends the smallest request that means the same.
2. **Read a command line as a small plan, not as one call.** `bd update X -p 1 --add-label a
   --status closed` is three steps: a field write, a label, and a close.
3. **Send each plan in the lowest carrier that is exact and that the service offers.** The order
   is: the primitive, then a generic stdlib operation, then an issue operation.
4. **What makes a step more than a plain field write is declared by the type's package**, not
   known privately by bd. Core already reflects which properties are `readonly` or `computed`.
   One small declaration is missing: which writable properties are *managed* by an operation.
5. **When no exact carrier is offered, bd refuses and names what is missing.** It never sends a
   weaker request that looks like it worked.

What is dynamic is the choice of carrier, made per command line from the service's
capabilities and its reflected operations. What is not dynamic is what a flag means. That is
fixed before bd looks at the service.

## What I measured

All of this is from `bd-next` at donnabox/beads `6f73bb989` and the RC4 playtest services, on
2026-12-09. Spec text is gastownhall/bdp `main` at `0a8d3e02`.

### Today no flag changes the route

Against `bd serve`, I ran each command with representative flags and read the request log.

| Command line | Operations sent (all `sys/packages/asbuilt/*`) |
|---|---|
| `bd show X` | `getIssue` ×3 |
| `bd show A B` | `getIssue` ×6 |
| `bd list` | `getContext`, `listSettings`, `listIssues`, `listDependencies` |
| `bd list --status open -p 2 -a nobody` | `getContext`, `listSettings`, `listIssues` |
| `bd list --ready` | `getContext`, `listSettings`, `listReadyWork`, `listDependencies` |
| `bd create "t" -p 1 -t bug -a me` | `getContext`, `createIssue` |
| `bd create "t" --parent P --deps blocks:B` | `getContext`, `getIssue` ×2, `createIssue` |
| `bd update X -p 0` | `getContext`, `getIssue`, `updateIssue` |
| `bd update A B -p 3` | `getContext`, `getIssue` ×2, `updateIssue` ×2 |
| `bd update X --status closed`, `--claim`, `--add-label` | `getContext`, `getIssue`, `updateIssue` |
| `bd delete A B --force` | `getContext`, `getIssue` ×2, `deleteIssues` |

Three things to notice. Every command goes through the as-built operations, whatever the flags.
Every write already reads the issue first. And a two-id update is already two separate writes,
not one atomic write.

### So today the five commands reach one kind of service

| Service | Offers | The five commands today |
|---|---|---|
| `bd serve` (and bdp-rs in front of it) | `call`, as-built operations, `reflect` | all work |
| bdp-rs store (`rust:fs:`) | Core's read and write primitives | none work |
| bdp-rs versioned store (`rust:inmem:`) | the same, plus `revisions` | none work |
| chris-bot | `get`, `list`, `export`; stdlib `query`, `count`, `search` | none work |

On the last three, each command stops with "does not offer bd's v0 operations". A service that
could answer `bd list` with a `list` request never gets asked.

"Work" here means the request can be made and is answered correctly. `bd list` lists issues,
so on a service that holds none (chris-bot holds articles) the correct answer is an empty
list. The services this reach matters for are the ones that hold issue-typed data without the
as-built operations: a bdp-rs store, a BDP head over another tracker, and the Stage-2 target.

### Most flags need nothing more than a primitive

I classified every flag of the five commands by the least it needs from a service. The
population is the 170 command-local flags in `--help` at `6f73bb989`. It leaves out `--help`
and bd's global flags. The full table is in the appendix.

| Needs | Meaning |
|---|---|
| R | Nothing from the service: display, where input text comes from, a confirmation gate. |
| P | One request of the command's own primitive. |
| C | Several primitive requests whose composition is exact (extra reads, or a read then a guarded write). |
| A | Several primitive writes that native bd commits together. |
| G | A generic stdlib operation (`query`, `graph`, an atomic `batch`). |
| D | Issue behaviour: an issue operation, or a rule the issue package declares. |
| X | Not portable over BDP as it stands. |

| Command | Flags | P | C | A | G | D | R | X |
|---|---|---|---|---|---|---|---|---|
| `bd show` | 15 | 0 | 3 | 0 | 2 | 1 | 8 | 1 |
| `bd list` | 66 | 45 | 8 | 0 | 4 | 1 | 7 | 1 |
| `bd create` | 45 | 24 | 1 | 2 | 1 | 9 | 6 | 2 |
| `bd update` | 39 | 19 | 1 | 4 | 0 | 11 | 4 | 0 |
| `bd delete` | 5 | 3 | 0 | 0 | 0 | 1 | 1 | 0 |
| all five | 170 | 91 | 13 | 6 | 7 | 23 | 26 | 4 |

Read as reach, per kind of service:

| Service kind | Flags that could work | Today |
|---|---|---|
| Read-only Core (`get`, `list`) | 71 of the 81 `show` and `list` flags | 0 |
| Every primitive, no packages | 130 of 170 (R + P + C) | 0 |
| Plus stdlib (`batch`, `query`, `graph`, the facades) | 143 of 170 | 0 |
| Plus the issue package | 166 of 170 | n/a (no such service yet) |

Only 23 flags (14%) are issue behaviour. The three-step rule is right about where the weight
is: most of what these commands do is primitive-shaped.

Two caveats on the P count. Three `create` flags (`--skills`, `--context`, `--wisp-type`) have
no declared property in `issue.lumen` today; #579's elision line decides them. And the label
filters on `list` are counted C, not P, because `Issue.labels` projects references today. If it
comes to project values (the open note at `issue.lumen:105`), they become P.

### Some behaviour is not in any flag

Matching flags is not enough. Each command also has behaviour with no flag at all, and that
must match too.

| Command | Native bd, no flags | The primitive |
|---|---|---|
| `show` | The issue, plus its labels, its edges in both directions, parent, children and comment count. | `get` answers the issue. Labels, comments and dependencies are computed references, so bd makes more reads. |
| `list` | Lists issues only. Hides closed and pinned issues and several types and planes; applies a default limit; draws a parent-child tree. | `list` answers every resource. bd adds the type condition and the default conditions, and lists the edges. |
| `create` | Fills type, priority and status; mints an id under the workspace prefix. | `create` takes what it is given. bd fills the defaults and asks for a prefix id. |
| `update` | One write to the issue. | `patch`. |
| `delete` | Refuses while other issues depend on this one. `--force` removes those links, the labels and the events, and rewrites mentions of the id in other issues' text. | `delete` refuses (409) while a `cascade`-typed edge points at it. `cascade=true` reaps those edges. It touches no other resource. |

`delete` also shows that **the same flag name is not the same meaning**. bd's `--cascade` also
deletes the issue's parent-child descendants. Core's `cascade` reaps edges and never the issues
at their far end. Core's `cascade=true` is what bd calls `--force`.

### A hand-run of the rule on a primitives-only service

On the bdp-rs store, using the `bd bdp` primitive verbs for what the router would send:

- `bd create "t" -p 2` as one `create` of type `issue/task`: works.
- `bd update X -p 0 --if-status open` as one `patch` with a `test` step first: works. With a
  false guard it is refused, though with a 400 that cannot be told from a malformed request
  (#730).
- `bd list --status open -p 1` as one `list` with two conditions: works.
- `bd update X --status closed` as a raw `patch`: **accepted, and wrong.** The row now says
  `status: closed` with no `closedAt`, which `issue.lumen` calls the real closed signal.

The last line is the whole problem in one example. The flag is a body property, the primitive
takes it, and the result is an incoherent issue.

## The design

### 1. Binding and dispatch are separate decisions

**Binding** stays as ruled. A verb exists on the command line because an operation declares it
(`cli.name`), and its flags are that operation's parameters plus the type's properties. For
these five verbs the binding operations are stdlib's `getMany`, `deleteMany`, and #579's
`createResource` and `updateResource`, plus `list` and `query` for `bd list`.

**Dispatch** is new here. Having parsed the command line, bd sends the smallest request that
means the same thing. stdlib already says this for two verbs:

> `bd get` / `bd delete` route a SINGLE id to the core primitive … and MULTIPLE ids to these
> stdlib ops … A client whose scope does not advertise stdlib fans the multi-id form out to N
> core primitives and synthesizes the partition / outcome list itself.

This proposal takes that sentence and makes it the general rule: it applies to flags as well as
to the number of ids, and to all five verbs.

For that to be sound, each facade needs one normative sentence: *its effect is the atomic
composition of the steps its inputs name; with exactly one step, it is that step.* Then sending
the primitive in place of the facade is correct by definition, and a conformance case can check
it (call the facade, call the primitive, compare).

### 2. A command line is a plan of steps

bd parses flags into steps of seven kinds.

| Step | What it is | Natural carrier |
|---|---|---|
| read one | One resource by id. | `get` |
| read set | The resources that match conditions, in an order. | `list`; `query` when the conditions need OR or a walk |
| write fields | Set or remove plain body or metadata members, under guards. | `create` (new) or `patch` (existing) |
| retire | Delete one resource. | `delete` |
| annotate | Add or remove a label or comment. | A stdlib operation. Label uniqueness is kept at the operation layer in 0.2.3, and stdlib declares no label operation yet. |
| relate | Add or remove an edge. | `create` or `delete` of the relationship resource |
| act | A named operation of the type: close, reopen, claim, defer, list ready work. | `call` |

The plan is built from the command line alone. bd has not looked at the service yet.

### 3. Choosing the carrier

First bd settles **which issue model the service hosts**, from `reflect`:

- the issue package: use the ladder below, all of it;
- only the as-built package (`bd serve` today): send the whole command through as-built, as now;
- neither, or no `reflect` at all: use the ladder below, and expect it to end early for
  anything in class D.

This first step is a lookup, not trial and error. `bd serve` advertises `get`, but it answers
404 for an issue id by ruling, so "try the primitive and see" would report a live issue as
missing.

Then, for the plan:

1. **One step, one target, primitive-shaped:** send that primitive.
2. **One step that is an operation:** `call` it.
3. **Several steps:** send one request that commits them together. Use the verb's stdlib facade
   when `reflect` shows it declares every input the plan needs. Otherwise use stdlib `batch`
   with `atomic: true`.
4. **Several steps that do not depend on each other** (the same write to N ids; N reads), when
   rung 3 is not offered: send N requests and report one outcome per target. This is what native
   bd does today for a two-id update.
5. **Otherwise refuse.** Exit 3, `capability-not-supported`, naming the flag and the operation
   that would have carried it. For example: "`--status` on an issue needs `updateResource` or
   `closeIssue`; this service offers neither."

Six rules keep the result right.

- **The plan never depends on the carrier.** Only the envelope changes.
- **A primitive carries only steps whose whole meaning is in the request:** plain fields,
  guards, conditions, one target.
- **A managed property is never written by a bare `patch`** (next section).
- **Steps that depend on each other travel in one atomic request, or not at all.** A new issue
  plus its labels and edges is the standard case.
- **Reads may always be composed.** Several reads are exact, only slower. That is why class C
  counts as reachable everywhere.
- **A capability detail can move a step.** `--sort` is a `list` parameter where the scope
  advertises `ListCaps.sort` (chris-bot does). Where it does not (bdp-rs), bd walks every page
  and sorts locally, or refuses past `--max-rows`. `--dry-run` on `delete` needs
  `DeleteCaps.dryRun`. `--if-revision` needs the write's `ifRevision` cap.

### 4. Where the knowledge comes from

bd needs to know, for every flag, which step it makes. Three sources, in order.

**Core, fixed in bd.** Filters, selectors, paging, guards and the "5 + 5" write modifiers mean
the same for every type. `bdp-cli.md` §6 already defines how they lower to `patch`.

**The type's schema, through `reflect`.** `BeadSchema` already lists each property with
`access: computed | readonly`. A flag that names an ordinary property is a plain field write. A
flag that names a `readonly` or `computed` one cannot be a field write; `patch` refuses it.

**One new declaration: managed properties.** Some properties are writable, because import and
sync must write them, yet an interactive write must go through an operation. `issue.lumen` says
so in a comment ("set by the lifecycle ops, not by patch") but nothing declares it. #579 named
this gap when strict enforcement was deferred to 0.2.4: it "needs a pack-declared 'this
field's category transitions are verb-managed' guard". I propose declaring it now, as data,
and enforcing it later.

For `Issue` the managed set is short:

| Property | Why a plain write is wrong | Operations that own it |
|---|---|---|
| `status` | Entering or leaving the done category is a close or a reopen, and `claimIssue` sets it together with a lease. Which statuses are "done" is scope configuration, so only the service can tell. | `closeIssue`, `reopenIssue`, `claimIssue` |
| `closedAt`, `closeReason`, `startedAt` | The close and claim bundles. | `closeIssue`, `reopenIssue`, `claimIssue` |
| `assignee`, while a live claim exists | It is a lease, not a name. | `claimIssue`, `releaseIssue` |
| `deferUntil`, when cleared | Clearing restores readiness. | `deferIssue` sets it; no operation declares the clearing yet |

The one declaration has three readers:

- **bd's router** sends a managed write to a carrier that runs the type's rules.
- **stdlib `updateResource`** on the service uses it for the light routing ruled on 12-03. The
  generic engine stays generic; the issue package ships the rule.
- **Strict enforcement (0.2.4)** uses it to make a raw `patch` of a managed property fault,
  naming the operation. Then even a client with no router is safe.

Reflection carries no such metadata today (#699). Until it does, bd's flag table is built from
the package source and checked against it by a test, so the two cannot drift.

### 5. What "dynamic" means in practice

bd reads two things once per connection and caches them against the service's revision:
`/sys/capabilities` (which primitives, with which limits) and `reflect` (which operations, with
which parameters). Each command line is then routed with no extra round trip. Today every
command but `show` already spends a `getContext` call, so this is not a new cost.

The check is per parameter, not per operation. If a service's `updateResource` is older and
lacks a parameter the plan needs, bd moves to the next rung.

Every command gets `--explain`: print the plan and the chosen carrier, send nothing. That is
the debugging tool, and it is also the test surface: a table of (command line, service profile)
to expected route, in the same style as bd's connect front-door matrix in donnabox/beads.

### 6. Worked examples

Three service kinds. **Read-only** is Core `get` and `list` and nothing else (chris-bot).
**Store** is every primitive and no packages (a bdp-rs store). **Stage 2** is the target:
primitives, stdlib and the issue package.

| Command line | Plan | Read-only | Store | Stage 2 |
|---|---|---|---|---|
| `bd show X` | read one, then reads of its labels and edges | `get` + `list` | same | same |
| `bd show A B` | read one ×2 | `get` ×2 | `get` ×2 | `getMany` |
| `bd list -s open -p 1 --sort priority` | read set | `list` with sort | `list`, sorted locally | `list` |
| `bd list --ready` | act | refuse | refuse | `call listReadyWork` |
| `bd create "t" -p 1 -a me` | write fields | refuse | `create` | `create` |
| `bd create "t" -l a,b --deps blocks:B` | write fields, annotate ×2, relate | refuse | refuse: no atomic carrier | `createResource` |
| `bd update X -p 0 --if-status open` | write fields under a guard | refuse | `patch` | `patch` |
| `bd update A B -p 3` | write fields ×2, independent | refuse | `patch` ×2 | `patch` ×2 |
| `bd update X --append-notes n` | read one, then a guarded write | refuse | `get`, then `patch` with a `test`; retry on a miss | same |
| `bd update X --status closed` | managed write | refuse | refuse: needs the issue package | `updateResource`, which calls `closeIssue` |
| `bd update X -p 1 --add-label a --status closed` | write fields, annotate, managed write | refuse | refuse | `updateResource` |
| `bd update X --claim` | act | refuse | refuse | `call claimIssue` |
| `bd delete X --force` | retire, reaping edges | refuse | `delete`, with `cascade=true` where the scope advertises it | same |
| `bd delete A B --force` | retire ×2, independent | refuse | `delete` ×2 | `deleteMany` |
| `bd delete X --cascade` | act (descendants) | refuse | refuse | an issue operation |

On `bd serve` today every row goes through as-built, unchanged.

## How this fits the earlier rulings

- **12-03, "3A": a verb binds only through an operation's `cli.name`.** Kept. That is binding.
- **12-03, #579: `bd create/update/delete` bind to the `*Resource` facades; light routing.**
  Kept. The facades are the binding and the rung-3 carrier. What is added: when the plan is one
  plain step, bd may send the primitive the facade is defined over.
- **12-05: the CLI surface is controllable only through declared operations.** Kept. Nothing
  here adds a flag or a verb that no operation declares.
- **12-08: `bd serve` offers as-built and `reflect` only, no Core primitives.** Kept. The first
  step of the carrier choice sends `bd serve` down the as-built path.

## What has to exist

| Where | What | Tracked |
|---|---|---|
| stdlib | `createResource` and `updateResource`, each with the "defined by its steps" sentence. Inputs from #579's class B that are generic: labels, edges at birth, append to a text field, dry run. | #579 |
| stdlib | `batch` items cannot refer to an earlier item's result, so "create, then label the new id" needs a caller-proposed id. Decide whether that is enough. | #738 |
| stdlib | One family name. `stdlib.lumen` says `getMany` / `deleteMany`; `bdp-cli.md` and #579 say `deleteResource`. | #739 |
| stdlib | A label operation, or labels only as inputs of the two facades. Today a label can be added only by a bare `create`, which skips the uniqueness guard. | #740 |
| issue package | The managed-property declaration. Issue operations for the class-D create flows (`--parent`, `--waits-for`, `--validate`) and for deleting descendants. | #579, this PR |
| Core | Nothing for 0.2.3. A distinct fault for a failed `test` step, so `--if-status` can keep its exit code. Strict enforcement of managed properties in 0.2.4. | #730 |
| reflect | Carry the CLI hints and the managed set, so a client need not be built against the package source. | #699 |
| bd | The plan parser, the router, `--explain`, and the flag table with its drift test. | Stage 2 |

## Decisions I need from Donna

**D1. Binding and dispatch both stand.**
*Context:* the 12-03 ruling says the verbs bind to facades, not primitives; last night's rule
says call the primitive when it aligns. *Alternatives:* (a) both stand, as two layers; (b) the
new rule replaces the old, and verbs bind straight to primitives. *Trade-off:* (b) is simpler
to say but puts back the problem 3A solved: a primitive has no place to declare flags like
labels. *Recommendation:* (a).

**D2. What bd does on a service that does not host the issue package.**
*Context:* bdp-rs stores and chris-bot. *Alternatives:* (a) reads only; (b) reads, plus writes
of plain fields, refusing anything managed or multi-step; (c) everything as raw primitives.
*Trade-off:* (c) has the most reach and writes incoherent issues, as the hand-run showed. (a)
is safest and gives up the 59 flags of the three write commands that mean the same thing
everywhere. *Recommendation:*
(b). A plain field is a plain field on any service.

**D3. bd treats `status` as managed as a whole, not only at the done boundary.**
*Context:* only the service knows which statuses are "done". #579's light routing still
happens only at the boundary; this is about which writes bd hands to the facade. *Alternatives:* (a) every `status`
write needs a rule-running carrier; (b) bd learns the categories and sends a plain `patch` for
the ordinary changes. *Trade-off:* (b) keeps `--status in_progress` working on a primitives-only
store, but it needs a new discovery surface and a second copy of the rule in the client.
*Recommendation:* (a) now. Revisit if the categories get reflected.

**D4. Dependent steps with no atomic carrier are refused.**
*Context:* `bd create -l a --deps blocks:B` on a service with no `createResource` and no
`batch`. *Alternatives:* (a) refuse; (b) send the steps in order and report each; (c) refuse
unless the user passes an explicit opt-in. *Trade-off:* (b) can leave a half-made issue that
native bd could never produce. *Recommendation:* (a), and add (c) only if playtests ask for it.

**D5. Which of `delete`'s native side effects are part of "right".**
*Context:* native `delete --force` also removes labels and events and rewrites text mentions in
other issues. *Alternatives:* (a) the generic route is Core's `delete` and nothing more; the
extras belong to an issue operation, or are dropped; (b) every issue delete goes through an
issue operation. *Trade-off:* (b) keeps exact native behaviour and gives up `delete` on every
service without the issue package. *Recommendation:* (a). Treat the text rewrite as as-built
behaviour that BDP does not carry, and record it as a known difference. `--cascade`
(descendants) is an issue operation either way.

**D6. Where bd's flag table lives for Stage 2.**
*Alternatives:* (a) a static table in bd, with a test that fails when it disagrees with the
package source; (b) render the commands from `reflect` at run time, as `bdp` does.
*Trade-off:* (b) is the end state but waits on #699 and on exact flag parity in the package.
*Recommendation:* (a) now, (b) later. The dispatch is dynamic in both.

## Proposed order of work

Each move leaves as-built as the carrier wherever the ladder does not reach yet, so `bd serve`
never regresses.

1. **Reads.** The plan parser and router for `bd show` and `bd list`, with `--explain`. Reads
   are exact by construction and need no package work. Both commands start working on any
   service that offers `get` and `list`.
2. **Plain writes.** `create`, `patch`, `delete` for class P, the guarded read-then-write, and
   independent fan-out.
3. **The stdlib facades** (#579), with the "defined by its steps" sentence and conformance
   cases that compare facade and primitive.
4. **The issue package:** the managed declaration and the class-D operations. Then retire
   as-built for these five commands.

## Appendix: every flag

Classes as defined above. Population: the command-local flags of the five commands at
donnabox/beads `6f73bb989`, without `--help` and without bd's global flags.

**`bd show`**

| needs | flags | why |
|---|---|---|
| C | `--children` `--include-comments` `--include-dependents` | one more list, of the edges or comments that point at the id |
| G | `--refs` `--thread` | reverse lookup / thread walk: graph or search |
| D | `--current` | the actor's active issue: claim state plus local last-touched |
| R | `--brief-deps` `--comments-tail` `--head` `--id` `--local-time` `--long` `--short` `--watch` | display or operand spelling |
| X | `--as-of` | a Dolt commit; the portable form is ID@REV |

**`bd list`**

| needs | flags | why |
|---|---|---|
| P | `--all` `--include-all-types` `--include-ephemeral` `--include-gates` `--include-infra` `--include-templates` `--limit` | limit; lifting default conditions |
| P | `--assignee` `--deferred` `--exclude-type` `--external-ref` `--id` `--mol-type` `--no-assignee` `--no-pinned` `--overdue` `--pinned` `--priority` `--priority-max` `--priority-min` `--spec` `--status` `--type` `--wisp-type` | compare / has / missing / isType conditions |
| P | `--brief` `--skip-labels` | a selector omit |
| P | `--closed-after` `--closed-before` `--created-after` `--created-before` `--defer-after` `--defer-before` `--due-after` `--due-before` `--updated-after` `--updated-before` | compare on a timestamp |
| P | `--desc-contains` `--external-contains` `--notes-contains` `--title` `--title-contains` | matches substring (case rule unspecified) |
| P | `--has-metadata-key` `--metadata-field` | has / compare on /metadata |
| P | `--reverse` `--sort` | P where the scope advertises sort on list; else G (query) or a full walk |
| C | `--deps` `--format` `--include-comments` | one more list, of the edges or comments among the rows |
| C | `--exclude-label` `--label` `--label-any` `--no-labels` | list the Label annotations first, then the issues (one request if `labels` comes to project values) |
| C | `--parent` | list the ParentChild edges of the parent, then the issues |
| G | `--empty-description` `--label-pattern` `--label-regex` `--no-parent` | OR, a pattern over annotations, or an anti-join: query |
| D | `--ready` | readiness is the issue package's definition |
| R | `--flat` `--long` `--max-rows` `--no-pager` `--pretty` `--tree` `--watch` | display and client guards |
| X | `--offset` | Core pages by cursor only |

**`bd create`**

| needs | flags | why |
|---|---|---|
| P | `--acceptance` `--append-notes` `--assignee` `--context` `--defer` `--description` `--design` `--due` `--estimate` `--event-actor` `--event-category` `--event-payload` `--event-target` `--external-ref` `--id` `--metadata` `--mol-type` `--notes` `--priority` `--skills` `--spec-id` `--title` `--type` `--wisp-type` | a member of create's WriteBody |
| C | `--file` | one create per heading |
| A | `--deps` `--labels` | label and edge resources that need the new issue's id |
| G | `--graph` | many issues with edges among them: an atomic batch with cross-references |
| D | `--ephemeral` `--no-history` `--storage-class` | storageClass is service-set in Core |
| D | `--no-inherit-labels` `--parent` `--validate` `--waits-for` `--waits-for-gate` | child id derivation, label inheritance, fan-out gate, template lint |
| D | `--status` | P for an open status; creating in the done category needs the close bundle |
| R | `--allow-empty-description` `--body-file` `--design-file` `--dry-run` `--silent` `--stdin` | text source, output, client-side preview |
| X | `--force` `--repo` | repository routing; database-prefix override |

**`bd update`**

| needs | flags | why |
|---|---|---|
| P | `--acceptance` `--await-id` `--clear-notes` `--description` `--design` `--due` `--estimate` `--external-ref` `--metadata` `--notes` `--priority` `--set-metadata` `--spec-id` `--title` `--type` `--unset-metadata` | one JSON Patch op on /body or /metadata |
| P | `--if-assignee` `--if-revision` `--if-status` | JSON Patch test ops; If-Match |
| C | `--append-notes` | get, then patch with a test on the old value; retry on conflict |
| A | `--add-label` `--parent` `--remove-label` `--set-labels` | writes to label or edge resources beside the issue |
| D | `--assignee` | P when no live claim exists; a live claim makes it lease behaviour |
| D | `--claim` `--force` `--session` `--ttl` | claim lease, close attribution, guard override |
| D | `--defer` | P to set; clearing restores readiness (deferIssue) |
| D | `--ephemeral` `--history` `--no-history` `--persistent` | storage-class transitions; storageClass is service-set in Core |
| D | `--status` | P for an ordinary change; entering or leaving the done category is close/reopen |
| R | `--allow-empty-description` `--body-file` `--design-file` `--stdin` | where the text comes from |

**`bd delete`**

| needs | flags | why |
|---|---|---|
| P | `--dry-run` `--if-revision` | delete's own `dryRun` and `If-Match`, where the scope advertises them |
| P | `--force` | the confirmation gate, plus Core `cascade=true`: reap the edges that would otherwise block the delete |
| D | `--cascade` | also delete the parent-child descendant issues; Core `cascade` reaps edges, never the issues at their far end |
| R | `--from-file` | where the ids come from |

## Related

- #579: the `*Resource` family and the create/update input inventory.
- #699: reflection carries no CLI-projection metadata.
- #730: a failed JSON Patch `test` has no specified fault.
- #735: the scope command tree is specified three ways.
- #738, #739, #740: the three stdlib gaps found while writing this.
- `docs/cli-design/bdp-cli.md` §6: typed commands and how the write modifiers lower to `patch`.
- `specs/src/packs/stdlib/stdlib.lumen`: `getMany`, `deleteMany`, `batch`, `query`.
- `specs/src/packs/issue/issue.lumen`: the lifecycle note, and the create flows it designates.
