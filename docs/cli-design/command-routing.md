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

Yes to the three-step rule, and yes to deciding it dynamically. Seven things make it work.

1. **One command, one round trip.** (Donna, 2026-12-09.) bd sends exactly one request per
   command line. Anything that would take two becomes a stdlib routine, so the service does the
   composing. bd never fans a command out and never reads before it writes.
2. **Keep two decisions apart.** *Binding* is what a command looks like: its name, flags and
   help. *Dispatch* is what bd sends. The earlier rulings (an operation's `cli.name` defines the
   verb; #579's `*Resource` family) settle binding. This question is dispatch. They do not
   conflict: bd binds to the operation and sends the smallest request that means the same.
3. **Read a command line as a small plan, not as one call.** `bd update X -p 1 --add-label a
   --status closed` is three steps: a field write, a label, and a close.
4. **Send each plan in the lowest single carrier that is exact and that the service offers.**
   The order is: the primitive, then a generic stdlib operation, then an issue operation.
5. **What makes a step more than a plain field write is declared by the type's package**, not
   known privately by bd.
6. **When no single exact carrier is offered, bd refuses and names what is missing.** It never
   sends a weaker request that looks like it worked.
7. **`bd show` shows every relationship by default, in both directions.** (Chris, through
   Donna, 2026-12-09.) Flags turn it off. See "The default for `show`" in section 6.

What is dynamic is the choice of carrier, made per command line from what bd learned when it
connected. What is not dynamic is what a flag means. That is fixed before bd looks at the
service.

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
No command is one round trip: they take two to six. And a two-id update is two separate
writes, not one atomic write. The as-built path inherits all of this from bd's v0 client; the
design below does not (#742).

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

### Most flags need nothing more than one primitive request

I classified every flag of the five commands by the least it needs from a service, under the
one-round-trip rule. The population is the 170 command-local flags in `--help` at `6f73bb989`. Ten more flags are hidden
aliases of these (`--body`, `--message`, `--state` and the like); each routes as the flag it stands for.
It leaves out `--help` and bd's global flags. The full table is in the appendix.

| Needs | Meaning |
|---|---|
| R | Nothing from the service: display, where input text comes from, a confirmation gate. |
| P | One request of the command's own primitive, as Core and the packages stand today. |
| Q | One request of the primitive, once the issue package projects one more thing (see "show and list"). |
| G | A generic stdlib routine. |
| D | Issue behaviour: an issue operation, or a rule the issue package declares. |
| X | Not portable over BDP as it stands. |

| Command | Flags | P | Q | G | D | R | X |
|---|---|---|---|---|---|---|---|
| `bd show` | 15 | 1 | 2 | 2 | 1 | 8 | 1 |
| `bd list` | 66 | 46 | 7 | 4 | 1 | 7 | 1 |
| `bd create` | 45 | 24 | 0 | 4 | 9 | 6 | 2 |
| `bd update` | 39 | 19 | 0 | 5 | 11 | 4 | 0 |
| `bd delete` | 5 | 3 | 0 | 0 | 1 | 1 | 0 |
| all five | 170 | 93 | 9 | 15 | 23 | 26 | 4 |

Read as reach, per kind of service:

| Service kind | Flags that could work | Today |
|---|---|---|
| Read-only Core (`get`, `list`) | 62 of the 81 `show` and `list` flags | 0 |
| Every primitive, no packages | 119 of 170 (R + P) | 0 |
| Plus the stdlib routines | 134 of 170 | 0 |
| Plus the issue package (its projections and operations) | 166 of 170 | n/a (no such service yet) |

Revised 2026-12-10: building `bd list` moved two of its flags out of P. `--wisp-type` is Q
(no type in the issue package declares a wisp type) and `--no-pinned` is G (it needs an OR).
The `list` and "all five" rows and the first three reach rows changed by that much. The new
`--where` flag is not in the 170: the population is still the flags at `6f73bb989`.

Only 23 flags (14%) are issue behaviour. The three-step rule is right about where the weight
is: most of what these commands do is one primitive request.

The id count is not a flag, so it is not in the table. A command with several ids
(`bd show A B`, `bd update A B`, `bd delete A B`) always needs a stdlib routine, because bd
will not send one request per id.

Three `create` flags counted P (`--skills`, `--context`, `--wisp-type`) have no declared
property in `issue.lumen` today; #579's elision line decides them.

### Some behaviour is not in any flag

Matching flags is not enough. Each command also has behaviour with no flag at all, and that
must match too.

| Command | Native bd, no flags | The primitive |
|---|---|---|
| `show` | The issue, plus its labels, its edges in both directions, parent, children and comment count. | `get` answers the issue. `labels`, `comments` and `dependencies` are computed properties, so they are in the answer, as references. `expand` inlines them in the same request. Dependents, parent and children are not projected yet. |
| `list` | Lists issues only. Hides closed and pinned issues and several types and planes; applies a default limit; draws a parent-child tree. | `list` answers every resource. bd adds the type condition and the default conditions in the same request. The tree needs each row's parent, which is not projected yet. |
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

**Dispatch** is new here. Having parsed the command line, bd sends the smallest single request
that means the same thing. stdlib already says this for two verbs:

> `bd get` / `bd delete` route a SINGLE id to the core primitive … and MULTIPLE ids to these
> stdlib ops …

This proposal makes that the general rule: it applies to flags as well as to the number of
ids, and to all five verbs.

For that to be sound, each stdlib routine needs one normative sentence: *its effect is the
atomic composition of the steps its inputs name; with exactly one step, it is that step.* Then
sending the primitive in place of the routine is correct by definition, and a conformance case
can check it (call the routine, call the primitive, compare).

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

Then, for the plan, bd picks **one** carrier:

1. **One step, one target, primitive-shaped:** send that primitive.
2. **One step that is an operation:** `call` it.
3. **Anything else** (several steps, or several targets): `call` the verb's stdlib routine, when
   `reflect` shows it declares every input the plan needs. That is `getMany`, `deleteMany`,
   `createResource` or `updateResource`; for conditions a flat filter cannot say, `query`.
4. **Otherwise refuse.** Exit 3, `capability-not-supported`, naming the flag and the operation
   that would have carried it. For example: "`--status` on an issue needs `updateResource` or
   `closeIssue`; this service offers neither."

There is no rung where bd composes requests itself. stdlib's own note says a client without
stdlib "fans the multi-id form out to N core primitives"; under the one-round-trip rule that
sentence goes (#741).

Five rules keep the result right.

- **The plan never depends on the carrier.** Only the envelope changes.
- **A primitive carries only steps whose whole meaning is in the request:** plain fields,
  guards, conditions, one target.
- **A managed property is never written by a bare `patch`** (see "What a raw patch should do").
- **bd does not read before it writes.** A guard travels in the write (`test` steps,
  `precondition`, `If-Match`). An edit that depends on the old value, such as appending to
  notes, is a stdlib routine.
- **A capability detail moves a step up, never sideways into the client.** `--sort` is a `list`
  parameter where the scope advertises `ListCaps.sort` (chris-bot does). Where it does not
  (bdp-rs), bd uses `query`, or refuses. The same goes for `expand` and `GetCaps.selector`,
  `--dry-run` and `DeleteCaps.dryRun`, `--if-revision` and the write's `ifRevision` cap.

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

bd learns two things **when it connects**, and stores them with the connection:
`/sys/capabilities` (which primitives, with which limits) and `reflect` (which operations, with
which parameters). Each command line is then routed from that record and costs one request.
bd refreshes the record when a response shows the service's revision has moved (#690).

The check is per parameter, not per operation. If a service's `updateResource` is older and
lacks a parameter the plan needs, the command is refused, naming the parameter.

Every command gets `--explain`: print the plan and the chosen carrier, send nothing. That is
the debugging tool, and it is also the test surface: a table of (command line, service profile)
to expected route, in the same style as bd's connect front-door matrix in donnabox/beads.

### 6. `show` and `list` are a `get` and a `list` with the right defaults

Donna's points 2 and 3, checked against the source. `Issue` declares `labels`, `comments` and
`dependencies` as `computed` properties (`issue.lumen:105-107`), so a plain `get` already
returns them. Core's `selector` has `include`, `omit` and `expand`, on `get` and on `list`. So
`bd show`'s expansion behaviour is a choice of selector, and its flags pick a different one:

| `bd show` | Selector on the one `get` |
|---|---|
| default | the item in full, plus every edge in both directions with a short line about its far end; omit comment bodies (revised 2026-12-09, below) |
| `--include-comments` | add `expand=comments` |
| `--brief-deps`, `--head` | `omit` the long text members |
| `--children`, `--include-dependents` | `expand` the matching projection |

Four things in the package stand between that table and one request. They are mine to design
and Rachel's to land.

- **`labels` projects references, not names** (the open note at `issue.lumen:105`). I recommend
  it project the names. Then `show` needs no expansion for labels, and the four label filters on
  `list` become flat conditions.
- **There is no `dependents`, `parent` or `children` projection.** `dependencies` covers one
  direction. Adding the other three as computed properties makes `--children`,
  `--include-dependents`, `list --parent`, `list --no-parent` and the default tree one request.
- **`expand` gives the edge, not the issue at its far end.** Native `show` prints each
  dependency's title and status. Either `dependencies` projects a lean summary (the other open
  note, at `issue.lumen:106`, asks the same for comments), or `expand` needs a second level.
  I recommend the lean summary.
- **Where the default selector is declared.** It is a CLI default for a type, so it belongs
  with the type's CLI hints, not in bd.

Two Core questions follow, both for Lydia (#743): whether `list` may filter and sort on a
computed property, and whether `get` and `list` refuse a selector they do not advertise, as
`export` does. bdp-rs advertises `selector: false` today.

#### The default for `show`: every relationship, both ways

Added 2026-12-09. Donna asked Chris what `bd show` should do with no flags. His answer: show
**all** inbound and outbound relationships, and give flags to turn that off. The aim is
discoverability. A reader should see what an item is connected to without knowing which flag
to ask with.

Native text output already does this: it prints both directions, grouped by edge type. Native
`--json` does not: it carries dependencies in full, and dependents only under
`--include-dependents`, whose help says "may be slow on hub beads". This section is about the
routed path. Changing native `--json` is a change to bd upstream and is not proposed here.

What it changes in this design:

- **The plan for a bare `bd show X` gains a step:** read one, and read its edges in both
  directions. It is still one request.
- **Core's selector does not do this by itself.** Donna expected `get` with a selector to
  return an item's relationships natively. As Core is written at RC4 it cannot, for any type:
  - The envelope is "fixed and closed", and a domain type "contributes only `body`"
    (`core.lumen#rep`). No envelope member holds a resource's edges.
  - A relationship is its own resource, and making one "does NOT touch either endpoint"
    (`core.lumen#rel`). So an item's body holds no edges either.
  - `expand` "inlines a ref-bearing member's target in place of the ref"
    (`core.lumen#selector`). It can only open a member that is already in the body, and only
    one level: it gives the edge, not the title of the item at its far end.
  - Core says where the rest lives: "Reachability and traversal through relationships are a
    corelib surface, not Core" (`core.lumen#rel`).
- **A selector does it wherever the type projects its edges.** A package may declare computed
  members that list a type's edges. `Issue.dependencies` is one: the outbound `Dependency`
  edges. Nothing lists the inbound ones. Add `dependents`, have both carry the short line about
  the far end, and a bare `bd show X` on an issue is one `get` with `expand`, as Donna assumed.
  Every edge the issue package defines refines `Dependency`, so for an issue those two members
  are all of its relationships. This is package work only.
- **For a type whose package projects nothing, there are two generic routes.** Core could
  reserve names any resource's edges expand under, alongside the advertised expandable-name set
  it already defers to 0.2.4. Or stdlib's `graph` at depth 1 (`roots: [X]`, `direction: both`),
  which exists but has three gaps. Both are in #770.
- **So the default climbs a short ladder** (decision D9):
  1. One `get`, expanding the edge members the type declares. Primitive first.
  2. Where the type declares none, the generic route, once one exists.
  3. Where a direction is left unread, bd says so in the output (decision D10).
- **Hubs.** An item with thousands of inbound edges is the reason native `--json` kept
  dependents behind a flag. A default needs a cap and the true total beside it ("50 of 2,311
  shown"), never a short list that reads as the whole list (decision D11).
- **The short line about a neighbor is per type.** For an issue it is title, status and
  priority. Because `expand` is one level, the edge members must carry it: the "lean summary"
  in the list above, now for both directions.

The flags that turn it off. They are generic, so they are declared once, on the generic read
that `show` binds to, not per type:

| Flag | bd sends |
|---|---|
| `--no-relationships` | one plain `get`: Donna's "show is a `get`" |
| `--no-inbound` | `get` expanding only the outbound members |
| `--no-outbound` | `get` expanding only the inbound members |

The names are a proposal. bd already uses the `--no-` form (`--no-parent`, `--no-labels`,
`--no-assignee`). Each also needs a native meaning, which is small: leave the sections out.

What bd can do today: none of the four services tried hosts the issue package, and none
advertises `graph`. Two of them (both bdp-rs stores) also advertise `selector: false`. So today
a routed `bd show` is rung 3 everywhere: one `get`, and one line that says relationships are
not shown and why.

#### `list` filters are one general test (added 2026-12-10)

Donna's point: most of `bd list`'s filter flags are a property name with an operator fixed, so
`list` does not need that many parameters. The build agrees. Of the 66 flags, 32 that bd now
sends are one test on one property, and 11 of the blocked ones would be too.

So bd has one general filter, and the property flags are shorthand for it:

```text
bd list --where 'priority<=1' --where 'status in open,blocked'
bd list --where 'missing assignee' --where '/metadata/team=a'
```

- **A test is `FIELD OP VALUE`.** `OP` is one of `=` `!=` `<` `<=` `>` `>=` `in` `matches`
  `contains` `excludes`. `has FIELD` and `missing FIELD` test whether a property is there.
- **A bare field is a member of the body** (`priority`, or `a/b` for a member of a member). A
  leading `/` starts at the resource's root (`/type`, `/createdAt`, `/metadata/team`).
- **A value keeps its JSON type**, since Core compares by it. Text that reads as a number,
  `true`, `false` or `null` is that value. Anything else is a string. Quotes keep it a string.
- **`--where` repeats.** Every test must hold, as in Core's flat filter.
- **bd sends Core's JSON filter.** The spelling is read by bd, so nothing new is asked of a
  service, and the optional compact `?where=` dialect is not used.

24 flags are shorthand with the field and operator fixed. bd holds them as one table, and
`bd bdp explain` prints each one's general form:

| Flag | Is `--where` |
|---|---|
| `--assignee V`, `--no-assignee` | `assignee=V`, `missing assignee` |
| `--priority V`, `--priority-min V`, `--priority-max V` | `priority=V`, `priority>=V`, `priority<=V` |
| `--external-ref V`, `--mol-type V` | `externalRef=V`, `molType=V` |
| `--pinned`, `--deferred` | `pinned=true`, `has deferUntil` |
| `--title V`, `--title-contains V`, `--desc-contains V`, `--notes-contains V`, `--external-contains V` | `title matches V`, `description matches V`, `notes matches V`, `externalRef matches V` |
| `--created-after V`, `--created-before V` | `/createdAt>V`, `/createdAt<V` |
| `--updated-after V`, `--updated-before V` | `/provenance/committedAt>V`, `/provenance/committedAt<V` |
| `--closed-*`, `--due-*`, `--defer-*` | `closedAt`, `dueAt`, `deferUntil` with `>` or `<` |

A shorthand flag does one thing `--where` does not: it converts what was typed (`P1` to `1`,
`tomorrow` to a timestamp). Eight more filter flags are tests that need more than one value or
more than one condition, and stay as they are: `--status`, `--id`, `--type`, `--exclude-type`,
`--overdue`, `--spec`, `--has-metadata-key` and `--metadata-field`.

Three things about the general form are worth knowing.

- **A test on `status` or `closedAt` shows closed issues too**, however it is typed. Without
  that, `--where status=closed` would return nothing, because `bd list` shows open issues by
  default.
- **`!=` does not match an issue that lacks the property.** That is Core's rule for every
  condition on an absent member. It is why "not pinned" cannot be said: it means "false or not
  there", which is an OR.
- **A prefix is a range.** `--spec docs/` is `specId>=docs/` and `specId<docs0`. Core orders
  strings by code point, so this is exact and needs no pattern dialect.

What is not settled: whether guessing a value's type from its text is right (`title=true`
sends a boolean unless quoted, the hazard #677 reports for `bdp call --arg`), or whether the
type's schema should decide; whether the issue-named flags stay in help or fold under `--where`;
whether a type's own properties should give the conversions (so `--where 'dueAt<tomorrow'`
works); and whether `bd show`, `update` and `delete` guards take the same spelling.

### 7. Worked examples

Three service kinds. **Read-only** is Core `get` and `list` and nothing else (chris-bot).
**Store** is every primitive and no packages (a bdp-rs store). **Stage 2** is the target:
primitives, stdlib and the issue package. Every cell is one request.

| Command line | Plan | Read-only | Store | Stage 2 |
|---|---|---|---|---|
| `bd show X` | read one, read its edges both ways | `get`, and a line: relationships not shown | same | `get` expanding `dependencies` and `dependents` |
| `bd show X --no-relationships` | read one | `get` | same | same |
| `bd show A B` | read one ×2 | refuse: needs `getMany` | refuse | `getMany` |
| `bd list -s open -p 1 --sort priority` | read set | `list` with sort | refuse: no sort, no `query` | `list` |
| `bd list --label a` | read set | `list`, once `labels` projects names | same | same |
| `bd list --ready` | act | refuse | refuse | `call listReadyWork` |
| `bd create "t" -p 1 -a me` | write fields | refuse | `create` | `create` |
| `bd create "t" -l a,b --deps blocks:B` | write fields, annotate ×2, relate | refuse | refuse | `createResource` |
| `bd update X -p 0 --if-status open` | write fields under a guard | refuse | `patch` | `patch` |
| `bd update A B -p 3` | write fields ×2 | refuse | refuse | `updateResource` |
| `bd update X --append-notes n` | an edit that depends on the old value | refuse | refuse | `updateResource` |
| `bd update X --status closed` | managed write | refuse | refuse | `updateResource`, which closes |
| `bd update X -p 1 --add-label a --status closed` | write fields, annotate, managed write | refuse | refuse | `updateResource` |
| `bd update X --claim` | act | refuse | refuse | `call claimIssue` |
| `bd delete X --force` | retire, reaping edges | refuse | `delete`, with `cascade=true` where advertised | same |
| `bd delete A B --force` | retire ×2 | refuse | refuse | `deleteMany` |
| `bd delete X --cascade` | act (descendants) | refuse | refuse | an issue operation |

On `bd serve` today every row goes through as-built, unchanged.

## What a raw patch should do

Donna's point 4. `bd update --status closed` is a trigger: it closes the issue. The ruling is
that the generic `updateResource` bakes that in. The question is what happens when someone
sends a plain `patch` that sets `status` to a done status.

**Context.** `issue.lumen` says the real closed signal is `closedAt`, not `status`, and that
readiness is computed from it. I ran the raw patch against a primitives-only store: it is
accepted, and the issue then says `status: closed` with no `closedAt`.

**Alternatives.**

| | What `patch` does | Cost |
|---|---|---|
| A. Gains the logic | Closes the issue, as `updateResource` would. | A close has inputs a JSON Patch cannot carry (a reason, `--force`, the session) and a refusal it cannot return (`CloseError.notClosable`, open children). So it would be a second, weaker close. `patch` would also stop meaning the same thing on every service, and the trigger would live in two places that must never drift. |
| B. Rejects | Faults, naming the operation to use. | The service must know the rule. A service that does not host the issue package cannot reject. |
| C. Sets the field blindly | Writes `status` and nothing else. | Silent damage. The issue reads as closed and computes as open: it still blocks its dependents, and nothing later repairs it. This is the 12-03 "light" behaviour. |

**Recommendation: B, reject.** A primitive should either do exactly what the request says or
say no. A is a primitive doing more than it was asked. C is a primitive doing what it was asked
and leaving a wrong issue behind.

**When exactly it rejects.** A `patch` is rejected if and only if all three hold:

1. the service hosts the resource's type, so it knows the type's declaration;
2. that type declares a requirement that only an operation can satisfy;
3. the representation the patch would produce breaks that requirement.

In every other case `patch` behaves exactly as it does today. A patch to a note is untouched. A
patch to an issue's title or priority is untouched. So is a patch that moves `status` from open
to blocked, because nothing is broken by it. Only the patch that would leave a done status with
no close bundle is refused.

**No Core change is needed** (Lydia, 2026-12-09, checked against `core.lumen` at `0a8d3e02`).
`patch` must already "validate against the representation the patch would produce", and
`validation-failed` (400) is already defined as "a well-formed body whose values violate a
declared constraint". Two package-side pieces are available:

- **(a) The close bundle as `readonly`** (`closedAt`, `closeReason`, `startedAt`). `patch`
  already faults `invalid-parameter` on a `readonly` member, so a patch could not fake a close
  by writing the bundle itself.
- **(b) The invariant "a done status requires `closedAt`".** This is not one of Core's
  structural schema constraints; those are per-field only. It has two homes that need no Core
  change. If the done statuses are a fixed list, it can ride the JSON Schema escape
  (`if`/`then`). If they are scope configuration, which is the likely case, the service
  enforces it under its existing duty to validate the result. The fault is `validation-failed`.

The fault can name the operation to use. Core's `Problem` has no member for that, but the
package may add its own extension member, and may say it in `detail`.

**(a) has a price, and it changes my recommendation for 0.2.3.** `import` is `put`/`create`,
and both ignore `readonly` members. So with the bundle `readonly`, a current-state import of a
closed issue drops `closedAt`, breaks invariant (b), and is rejected for that record
(`Conflicted`). History-restore does not help as written: it is `put`/`create` too, and the
only privileged apply the text states is for tombstones. Lydia confirmed this and filed it as
a Core gap, #744. Moving closed issues between services is something the bridge must do.

| | A status-only patch to a done status | A patch that writes status and the bundle together | Importing a closed issue |
|---|---|---|---|
| (b) alone | rejected | accepted: a coherent closed issue, but `closeIssue`'s own checks (open children) did not run | works |
| (a) + (b) | rejected | rejected | does not work by current-state import |

**Ruled (Donna, 2026-12-09): (b) alone for 0.2.3.** That was my recommendation, and Lydia agrees. It stops the damage that actually
happens, the incoherent issue, and keeps import working. (a) waits on #744.

To be plain about what that leaves open: with (b) alone, a patch that writes `status` and
`closedAt` together still closes an issue without `closeIssue`. That is accepted for 0.2.3.
Closing that door is (a), and (a) is blocked on #744.

**What B does not cover.** A service that does not host the issue package cannot know the rule,
so there a raw `patch` is blind whatever we rule. That is why bd itself never sends a managed
write as a bare `patch` (D3).

**Timing.** #579 deferred this to 0.2.4 pending Lydia's read. Her read is in: package work, no
wire change, no objection under the freeze. So it can land in 0.2.3, sequenced with the issue
package enrichment on #729.

## How this fits the earlier rulings

- **12-03, "3A": a verb binds only through an operation's `cli.name`.** Kept. That is binding.
- **12-03, #579: `bd create/update/delete` bind to the `*Resource` facades; light routing.**
  Kept. The facades are the binding and the rung-3 carrier. What is added: when the plan is one
  plain step, bd sends the primitive the facade is defined over. What is proposed to change:
  a raw `patch` of a managed property is rejected, not blind (see "What a raw patch should do").
- **12-05: the CLI surface is controllable only through declared operations.** Kept. Nothing
  here adds a flag or a verb that no operation declares.
- **12-08: `bd serve` offers as-built and `reflect` only, no Core primitives.** Kept. The first
  step of the carrier choice sends `bd serve` down the as-built path.
- **12-09: one command, one round trip.** Applied throughout. It removes every place the first
  draft let bd compose requests.

## What has to exist

| Where | What | Tracked |
|---|---|---|
| stdlib | `createResource` and `updateResource`, each with the "defined by its steps" sentence. Generic inputs from #579's class B: labels, edges at birth, dry run. | #579 |
| stdlib | `updateResource` over several ids, and an append to a text property. Both exist only because bd may not make two requests. | #579, #741 |
| stdlib | Strike the note that lets a client fan a multi-id command out to N primitives. | #741 |
| stdlib | One family name. `stdlib.lumen` says `getMany` / `deleteMany`; `bdp-cli.md` and #579 say `deleteResource`. | #739 |
| stdlib | A label operation, or labels only as inputs of the two facades. Today a label can be added only by a bare `create`, which skips the uniqueness guard. | #740 |
| stdlib | `batch` items cannot refer to an earlier item's result. Less urgent now that the facades, not `batch`, carry multi-step commands. | #738 |
| issue package | `labels` as names; computed `dependents`, `parent`, `children`; `dependencies` and `dependents` carry a short line about the far end (title, status, priority), a count, and a cap. | this PR |
| Core or stdlib | A generic way to read any resource's edges in one request: reserved `expand` names in Core, or stdlib `graph` with its three gaps closed. Not needed for issues. | #770 |
| stdlib | The three flags that turn `show`'s relationships off, declared on the generic read. | this PR |
| issue package | The managed-property declaration. Issue operations for the class-D create flows (`--parent`, `--waits-for`, `--validate`) and for deleting descendants. | #579, this PR |
| Core | A distinct fault for a failed `test` step. bd no longer depends on it once `--if-status` rides `?precondition=` (finding 6). | #730 |
| services | One spelling of the type condition; `If-Match` takes the quoted revision. | #747, #750 |
| Core | Whether `list` may filter and sort on computed properties; whether `get` and `list` refuse an unadvertised selector. | #743 |
| Core | Rejecting a raw `patch` of a managed property: whether the declaration fits in the package or needs Core. | #579 |
| reflect | Carry the CLI hints and the managed set, so a client need not be built against the package source. | #699 |
| bd | The plan parser, the router, `--explain`, the flag table with its drift test, and learning capabilities and operations at `bd connect`. | Stage 2 |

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
is safest and gives up the 57 flags of the three write commands that mean the same thing
everywhere. *Recommendation:* (b). A plain field is a plain field on any service.

**D3. bd treats `status` as managed as a whole, not only at the done boundary.**
*Context:* only the service knows which statuses are "done". The routing inside
`updateResource` still happens only at the boundary; this is about which writes bd hands to
it. *Alternatives:* (a) every `status` write goes to `updateResource`; (b) bd learns the
categories and sends a plain `patch` for the ordinary changes. *Trade-off:* (b) keeps `--status in_progress` working on a primitives-only
store, but it needs a new discovery surface and a second copy of the rule in the client.
*Recommendation:* (a) now. Revisit if the categories get reflected.

**D4. A raw `patch` that would break a type's declared requirement is rejected.** *Ruled
2026-12-09: yes, the invariant alone for 0.2.3; the `readonly` bundle waits on #744.*
Laid out in full under "What a raw patch should do". *Alternatives:* the patch gains the close
logic; it is rejected; it sets the field blindly. *Recommendation:* rejected, and only when the
service hosts the type, the type declares the requirement, and the patch's result breaks it.
Every other patch is unchanged.

**D5. A command with no single carrier is refused, with no opt-out.**
*Context:* your one-round-trip rule, applied to a service that lacks the stdlib routine: for
example `bd show A B` with no `getMany`, or `bd create -l a` with no `createResource`.
*Alternatives:* (a) refuse, naming the routine; (b) refuse by default, with a flag that lets bd
send several requests. *Trade-off:* (b) is convenient against thin services and is exactly the
behaviour the rule forbids. *Recommendation:* (a).

**D6. Which of `delete`'s native side effects are part of "right".**
*Context:* native `delete --force` also removes labels and events and rewrites text mentions in
other issues. *Alternatives:* (a) the generic route is Core's `delete` and nothing more; the
extras belong to an issue operation, or are dropped; (b) every issue delete goes through an
issue operation. *Trade-off:* (b) keeps exact native behaviour and gives up `delete` on every
service without the issue package. *Recommendation:* (a). Treat the text rewrite as as-built
behaviour that BDP does not carry, and record it as a known difference. `--cascade`
(descendants) is an issue operation either way.

**D7. Where bd's flag table lives for Stage 2.**
*Alternatives:* (a) a static table in bd, with a test that fails when it disagrees with the
package source; (b) render the commands from `reflect` at run time, as `bdp` does.
*Trade-off:* (b) is the end state but waits on #699 and on exact flag parity in the package.
*Recommendation:* (a) now, (b) later. The dispatch is dynamic in both.

**D8. On a service with no issue package, bd keeps an issue's close fields in step itself.**
*Context:* new on 2026-12-09, found by building it. D2(b) lets bd write plain fields to a plain
store. `status` is the awkward one: written blindly it leaves a closed issue with no `closedAt`,
which is the incoherent issue the hand-run showed, and the exact state your D4 ruling rejects
where the package is hosted. *Alternatives:* (a) refuse `--status` on a plain store; (b) write
`status` blindly; (c) bd sends one guarded `patch`: a move to `closed` also writes `closedAt`,
and every status change carries the precondition "`closedAt` is missing", so a change to an
already closed issue is answered 412. *Trade-off:* (a) is safest and makes `bd update --status`
useless on three of the four services tried. (b) has the reach and writes bad data. (c) is one
request, needs nothing new from any service, and writes an issue that passes the D4 invariant.
Its cost: bd carries a small copy of the close rule (the done status is the literal `closed`,
and a reopen through `bd update --status open` is refused, because bd may not read first to
learn whether the issue is closed). *Recommendation:* (c). It is built on the Stage 2 branch
and works unchanged on typegraph-bdp and both bdp-rs stores. Where the package is hosted, D3
still applies and the service's routine owns the rule.

**D9. Which request carries `show`'s default.**
*Context:* Chris's default, 2026-12-09: a bare `bd show X` shows every relationship, inbound and
outbound. It must be one request. Donna expected `get`'s selector to do it. Core's selector
cannot by itself (section 6); it can once the type projects its edges. *Alternatives:*
(a) the issue package projects both directions and `show` is one `get` with `expand`;
(b) Core reserves `expand` names for any resource's edges, so every type gets it;
(c) stdlib `graph` at depth 1. *Trade-off:* (a) is package work only, keeps `show` a cacheable
`get`, and covers every edge an issue can have. It does nothing for other types. (b) is what
"natively" means and covers every type; it is a Core wire addition, Lydia's to judge, and fits
with the expandable-name set Core already defers to 0.2.4. (c) needs no Core change and makes a
bare `show` a `call`; it has three gaps (#770) and no service offers it.
*Recommendation:* open again; see the note below. (a) is unaffected either way.

*State on 2026-12-09, nothing ruled.* I asked Lydia, who owns `core.lumen`, about (b). She
first leaned against it, and I recorded that here and agreed. She has since withdrawn that
lean, after Donna narrowed the ask in Lydia's session. As relayed to me by Lydia, the ask is:
per edge, only the relationship's type, its id and a ref to the opposite end. No shaped
resource at the far end. On that scope:

- The validator objection falls. `expand` already returns content the resource's revision
  cannot validate, and Core says nothing about it. That gap exists today.
- The "new index" objection is thin. `delete`'s cascade-or-restrict rule already makes a store
  that tracks edges find the ones that target a resource.
- Lydia now reads it as a small, capability-gated Core addition. Still to settle, each a
  sentence: where the list sits (an optional member on `ProjectedResource`), a cap with the
  true total, which reads take it, hidden far ends, clause or reserved `expand` name, and the
  release.

What the narrow form means for `bd show`: each edge prints as its type, its direction and the
id at the other end. It does not print the far end's title or status, which native text does.
An issue can still get that richer line from route (a), where the package's own members carry
it. So the two routes are not rivals: (b) is the floor for every type, and (a) is what a
package adds on top. `graph` (c) stays what it is for, traversal.

**D10. What the default does where the service can carry neither.**
*Context:* true of all four services today. D5 says a command with no single carrier is
refused. *Alternatives:* (a) refuse a bare `bd show`; (b) send one `get`, print the item, and
print one line naming what is not shown and why; (c) send a second request for the edges.
*Trade-off:* (a) makes `bd show` fail on every service we have. (c) breaks the one-round-trip
rule. (b) weakens D5 in one place: a default is not something the user asked for, so falling
short of it is reported, not refused. A flag the user typed is still refused when it cannot be
met. *Recommendation:* (b). The line goes to the text output, and to stderr under `--json`.

**D11. A cap on the default, for hubs.**
*Context:* an item can have thousands of inbound edges. Native `--json` kept dependents behind a
flag for that cost; Chris's default takes the flag away. *Alternatives:* (a) no cap;
(b) a cap per direction, with the true total always printed beside it, and a flag that lifts
it. *Trade-off:* (a) is the purest reading of "show all" and makes a plain `bd show` slow and
long on exactly the busiest items. (b) shows less on hubs, says so, and needs the cap and the
count from the issue package's projections. *Recommendation:* (b), 50 per direction. Worth asking Chris whether
a counted cap still meets his goal.

**D12. What carries each row's relationships on `list`.**
*Context:* native `bd list` prints a tree by parent, marks blocked issues, and its `--json`
has labels and three counts. A `list` answer has none of these (see "What the build found").
The `get` tryout (#783) returns relationships with one resource and says it is `get` only.
*Alternatives:* (a) the same two clauses on `list`, per row, with a small limit and the true
total; (b) the issue package's computed projections (`parent`, `labels` as values, counts),
which only a service hosting the package has; (c) leave `list` flat on a BDP service and say
so. *Trade-off:* (a) works on any service and makes every row cost a lookup, so it needs a low
cap. (b) is the cheapest answer and reaches no service today. (c) costs nothing and gives up
the tree. *Recommendation:* (a) with a limit of about 10 per row and totals, tried on the
stand-in first as `show` was; (b) later, as the better answer where the package is hosted.

## Proposed order of work

**Started 2026-12-09.** The flag table, the plan and the carrier choice exist as code on the
Stage 2 branch (`stage2/command-routing` in donnabox/beads), behind one command that only
explains: `bd bdp explain update bd-1 --status closed`. It prints the service as bd sees it, the
plan, and the one request bd would send or why it would refuse. A test fails when a flag has no
rule; it is how the ten hidden aliases were found.

Moves 1 and 2 below are built on that branch (donnabox/beads#390). In a workspace connected to
a native BDP service, the five commands now go through the router. `bd serve` is untouched. See
"What the build found".

Each move leaves as-built as the carrier wherever the ladder does not reach yet, so `bd serve`
never regresses.

1. **Reads.** The plan parser and router for `bd show` and `bd list`, with `--explain`, and the
   connect-time record of capabilities and operations. One `get`, one `list`. Both commands
   start working on any service that offers them.
2. **Plain writes.** `create`, `patch` and `delete` for class P, with guards carried in the
   write.
3. **The stdlib routines** (#579), with the "defined by its steps" sentence and conformance
   cases that compare routine and primitive.
4. **The issue package:** the projections that make `show` and `list` one request, the managed
   declaration, and the class-D operations. Then retire as-built for these five commands.

## What the build found

Built and run on 2026-12-09 against four native services: Paul's typegraph-bdp (`2a0c1e1`), a
bdp-rs file store, a bdp-rs versioned in-memory store, and chris-bot (read-only). None hosts the
issue package, so this is the D2 case throughout.

**It is one request.** Measured through a logging proxy in front of typegraph-bdp. `bd connect`
reads the service's capabilities and `reflect` once and records them in the user's cache. After
that `bd create`, `show`, `list`, `update` and `delete` each send exactly one request. A command
that cannot be one request sends none: it is refused with exit 3 and the reason.

**What each service did.** `0` is sent and answered. `3` is bd refusing because the service
does not offer what the command needs. `4` is the service refusing.

| Command | typegraph-bdp | bdp-rs file | bdp-rs versioned | chris-bot |
|---|---|---|---|---|
| `bd create "T" --type bug -p 1 --id X` | 0 | 0 | 0 | 3, no `create` |
| `bd show X` | 0 | 0 | 0 | 0 on its own ids |
| `bd list` (open issues) | 0 | 0 | 0 | 4, see #747 |
| `bd list --status open --priority-max 1` | 0 | 0 | 0 | 4, see #747 |
| `bd list --title-contains T` | 3, no `matches` condition | 0 | 0 | 4, see #747 |
| `bd list --created-after D --no-assignee` | 0 | 0 | 0 | 4, see #747 |
| `bd update X --title T2 --if-status open` | 0 | 0 | 0 | 3, no `patch` |
| `bd update X --title T3 --if-status blocked` (guard fails) | 4, 412 | 4, 412 | 4, 412 | 3 |
| `bd update X --type feature --assignee me` | 0 | 0 | 0 | 3 |
| `bd update X --status closed` (also writes `closedAt`) | 0 | 0 | 0 | 3 |
| `bd update X --status open` (X is closed) | 4, 412 | 4, 412 | 4, 412 | 3 |
| `bd list --status closed`, `bd list --all --type feature` | 0 | 0 | 0 | 4, see #747 |
| `bd delete X` (a preview) | 0 | 3, no `delete.dryRun` | 3, no `delete.dryRun` | 3, no `delete` |
| `bd delete X --force` | 0 | 0 | 0 | 3 |
| `bd show X Y` | 3, needs `getMany` | 3 | 3 | 3 |
| `bd update X --add-label a` | 3, needs `updateResource` | 3 | 3 | 3 |
| `bd list --ready` | 3, needs `listReadyWork` | 3 | 3 | 3 |

The table is reproducible: `~/lumen-bdp/playtest/rc4/interop.sh`.

**Findings.**

1. *The ladder holds.* Every command line ended in one request or a named refusal. No case
   needed a second request.
2. *The close rule fits in one guarded `patch`.* That is D8. All three writable services gave the
   same answers, including the 412 for a status change on a closed issue.
3. *bd sent `If-Match` without quotes*, so `--if-revision` failed on every service. Fixed on the
   branch; #750. Stage 1 has the same bug.
4. *Three services take three spellings of the type condition* (#747). bd sends the spelling a
   service advertises, which is right for typegraph-bdp and bdp-rs and wrong for chris-bot, so
   every `bd list` there is refused. Only the services can fix this.
5. *`--force` is not `cascade`.* bd first sent `cascade=true` for `--force`. A service that tracks
   no structural edges refuses the parameter, as Core says it must. bd now sends it only where
   `delete.cascade` is advertised.
6. *A failed `--if-status` was a 400, with two different codes* (`invalid-parameter`,
   `malformed-request`), because it rode a JSON Patch `test` step (#730). The same guard sent
   as `?precondition=` is answered 412 `precondition-failed` by all three. bd now carries
   `--if-status` and `--if-assignee` as a precondition where `patch.precondition` is
   advertised, and keeps the `test` step where it is not. That removes bd's need for #730.
7. *Preview needs `delete.dryRun`.* `bd delete X` without `--force` is a preview. bdp-rs does not
   advertise dry run, so the preview is refused there and `--force` is the only delete.
8. *Reads are thin until the package projects more.* `bd show` prints the stored properties.
   Labels, comments and dependencies wait on the issue package changes in section 6. It prints
   them silently: nothing says that relationships are missing. Under the 2026-12-09 default
   that silence is the defect (D10).

**The `show` default, tried (2026-12-09).** Donna asked to build it and see how it feels. On
the Stage 2 branch a bare `bd show` on a BDP service now asks for every relationship in both
directions and prints each as the line native `bd show` prints: direction, status, id, title,
priority, under the same headings (`DEPENDS ON`, `BLOCKS`, `PARENT`, `CHILDREN`, `RELATED`).
`--no-relationships`, `--no-inbound` and `--no-outbound` leave them out. `--json` prints the
answer as the service gave it. It is still one request.

- *No service can answer it*, so the playtest has a stand-in: a small proxy in front of
  typegraph-bdp that takes the two selector clauses sketched on #770 and finds the edges with
  the upstream's own `list`. The clause names, the answer shape and the two capability names bd
  looks for (`get.relationships`, `get.relationshipsFar`) are that sketch. None of it is Core,
  and D9 is still open.
- *Both forms of D9's Core route are runnable.* One stand-in returns a short summary of the far
  end (title, status, priority), which gives native's line. The other returns only the edge's
  type, its id and a reference to the far end, which is the narrow form. There bd prints the
  heading and the bare id (`→ imp-parse`), with no title and no status.
- *D10 as recommended:* where the service advertises neither, bd still sends the one `get`
  and prints a `RELATIONSHIPS` section with one line saying they are not shown and why. Under
  `--json` that line goes to stderr. `--include-dependents`, typed, is refused with exit 3.
- *D11 as recommended:* bd asks for at most 50 per direction, and the answer carries the true
  total. An issue with 60 inbound edges prints 50 and the line `inbound: 50 of 60 shown`.
- *A pinned read* (`ID@REV`) shows no relationships and says so: an edge never touches its
  ends' revisions, so an old revision has none of its own.
- *Edges exist today as plain resources.* typegraph-bdp and bdp-rs both store a resource whose
  body holds `source` and `target`, and both `list` it by `body.source.id` or
  `body.target.id`. So the far-end id is two `list` requests away on a real service now. What
  no service has is the one request that returns them with the resource.

Outside a BDP workspace the three new flags are refused for now. They have no native meaning yet.

**`bd list`, built out (2026-12-10).** Each of the 65 flags (all but `--watch`) was run alone
against typegraph-bdp and the bdp-rs file store.

| Result | Flags |
|---|---|
| Sent and answered on both | 42 |
| Sent and answered on bdp-rs only (typegraph-bdp has no `matches`) | 5 |
| Built, and no service here can answer: `--sort`, `--reverse`, `--deps`, `--include-comments`, `--format` | 5 |
| Refused: waits on a package projection (labels, parent, wisp type) | 7 |
| Refused: waits on an operation (`query`, `listReadyWork`) | 5 |
| Refused: no BDP form (`--offset`) | 1 |

The 42 include six display flags that are accepted and do nothing yet, since the rows are
still the generic table.

- *Default hiding is partly possible.* A plain `bd list` now leaves out gates and the agent,
  role and message types, as native does, with a `!=` on `/type` for each. It cannot leave out
  templates or pinned issues: both mean "false or not there", an OR, and Core's filter is a
  flat AND. It cannot leave out the ephemeral plane either: `storageClass` is optional on the
  wire, and a condition on an absent member matches nothing.
- *`--all` asks for the largest page the service states* (`maxLimit`), since one request is
  one page. Native `--all` is every row.
- *Order.* Where a service advertises `sort`, bd asks for native's order (priority, then id)
  and maps `--sort` and `--reverse`. Neither service sorts, so only unit tests cover this.
  Core orders titles by code point, where native folds case, and ids by code point, where
  native compares the number in them.
- *`--brief` and `--skip-labels`* go as the selector's `omit` where `list` takes a selector,
  and bd leaves the members out of the answer itself elsewhere.
- *The JSON is not yet enough to print native's list.* Each row is the whole resource, so
  every stored property is there. Four things native prints are relationships, not
  properties: the parent (the default tree), the blockers (the status glyph and "blocked by"),
  the labels, and the three counts in `--json`. This is `show`'s gap again, on `list` (D12).
- *Two service differences seen, not yet checked against current builds.* The bdp-rs store
  matched `!=` on an absent member, where Core says no match. typegraph-bdp matched the string
  `"1"` against the number `1`, where Core compares type and value.

**Not built yet:** the stdlib routines (move 3), any issue operation (move 4), the check of a
command's flags against an operation's reflected parameters, and a routed `bd reopen` (it is one
`patch`: set `status`, remove `closedAt`, precondition "`closedAt` is set").

## Appendix: every flag

Classes as defined above. Population: the command-local flags of the five commands at
donnabox/beads `6f73bb989`, without `--help` and without bd's global flags.

**`bd show`**

| needs | flags | why |
|---|---|---|
| P | `--include-comments` | `expand=comments` on the one `get` |
| Q | `--children` `--include-dependents` | `expand` of a computed `children` / `dependents` projection, which `Issue` does not declare yet. Under the 2026-12-09 default the inbound edges are shown without a flag, and `--include-dependents` asks only for the issues at their far end in full |
| G | `--refs` `--thread` | reverse lookup / thread walk: graph or search |
| D | `--current` | the actor's active issue: claim state plus local last-touched |
| R | `--brief-deps` `--comments-tail` `--head` `--id` `--local-time` `--long` `--short` `--watch` | display or operand spelling |
| X | `--as-of` | a Dolt commit; the portable form is ID@REV |

Proposed on 2026-12-09 and not in the population above: `--no-relationships` (P, a plain `get`),
`--no-inbound` and `--no-outbound` (Q, a `get` expanding one direction's projection).

**`bd list`**

| needs | flags | why |
|---|---|---|
| P | `--where` (new 2026-12-10, not in the 66) | any test on any property; each needs the condition it becomes |
| P | `--assignee` `--closed-after` `--closed-before` `--created-after` `--created-before` `--defer-after` `--defer-before` `--deferred` `--desc-contains` `--due-after` `--due-before` `--external-contains` `--external-ref` `--mol-type` `--no-assignee` `--notes-contains` `--pinned` `--priority` `--priority-max` `--priority-min` `--title` `--title-contains` `--updated-after` `--updated-before` | shorthand for one `--where` test (section 6): compare, matches, has or missing |
| P | `--exclude-type` `--has-metadata-key` `--id` `--metadata-field` `--overdue` `--spec` `--status` `--type` | a test that takes more than one value or one condition: a set, a type, a range, a key with its value |
| P | `--all` `--include-all-types` `--include-ephemeral` `--include-gates` `--include-infra` `--include-templates` `--limit` | limit; lifting default conditions |
| P | `--brief` `--skip-labels` | a selector omit, which bd does on the answer where `list` takes no selector |
| P | `--deps` `--format` `--include-comments` | `expand=dependencies` / `expand=comments` on the one `list` |
| P | `--reverse` `--sort` | P where the scope advertises sort on list; else G (query) or a full walk |
| Q | `--exclude-label` `--label` `--label-any` `--no-labels` | contains / containsAny / excludes / missing, once `labels` projects values instead of references |
| Q | `--no-parent` `--parent` | compare / missing on a computed `parent` projection, which `Issue` does not declare yet |
| Q | `--wisp-type` | compare on a wisp type, which no type in the issue package declares |
| G | `--empty-description` `--label-pattern` `--label-regex` `--no-pinned` | OR, or a pattern over each label: query |
| D | `--ready` | readiness is the issue package's definition |
| R | `--flat` `--long` `--max-rows` `--no-pager` `--pretty` `--tree` `--watch` | display and client guards |
| X | `--offset` | Core pages by cursor only |

**`bd create`**

| needs | flags | why |
|---|---|---|
| P | `--acceptance` `--append-notes` `--assignee` `--context` `--defer` `--description` `--design` `--due` `--estimate` `--event-actor` `--event-category` `--event-payload` `--event-target` `--external-ref` `--id` `--metadata` `--mol-type` `--notes` `--priority` `--skills` `--spec-id` `--title` `--type` `--wisp-type` | a member of create's WriteBody |
| G | `--deps` `--labels` | label and edge resources that need the new issue's id, in the same commit |
| G | `--file` | one issue per heading: many creates in one request |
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
| G | `--add-label` `--parent` `--remove-label` `--set-labels` | writes to label or edge resources beside the issue, in the same commit |
| G | `--append-notes` | append to a text field: JSON Patch cannot, and read-then-write is two round trips |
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
- #738, #739, #740: three stdlib gaps found while writing this.
- #741, #742, #743: what the one-round-trip rule changes, and two Core read questions.
- #744: `import` drops `readonly` members; blocks making the close bundle `readonly`.
- #770: no generic single request returns a resource's edges in both directions.
- `docs/cli-design/bdp-cli.md` §6: typed commands and how the write modifiers lower to `patch`.
- `specs/src/packs/stdlib/stdlib.lumen`: `getMany`, `deleteMany`, `batch`, `query`.
- `specs/src/packs/issue/issue.lumen`: the lifecycle note, and the create flows it designates.
