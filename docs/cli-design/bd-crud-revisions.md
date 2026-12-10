# `bd` on a BDP service: create, read, update, delete, history, query and export

**Status: experimental, for trial. Nothing here is ruled unless it says so.**
Brianna, 2026-12-10. Built on donnabox/beads branch `stage2/command-routing` (draft
donnabox/beads#390). The reasoning behind the design is in gastownhall/bdp#737; this page is
the short form a service author or a tester can work from.

## What this covers

Eight `bd` commands, in a workspace connected to a BDP service:

| Command | What it does | The one request |
|---|---|---|
| `bd show ID` | read one | `GET /{id}` |
| `bd list` | read many | `GET /-/list` |
| `bd create TITLE` | create | `POST /-/create` |
| `bd update ID` | change | `PATCH /{id}` |
| `bd delete ID` | delete | `DELETE /{id}` |
| `bd history ID` | read the revisions | `GET /{id}/-/revisions` |
| `bd query EXPR` | read many, by an expression | `POST /sys/packages/stdlib/query/-/call` |
| `bd export` | write the store out as a stream | `GET /-/export` |

In any other workspace the eight commands run as they always have. Nothing here changes them.

## The rules

**1. One command is one request.** (Donna, 2026-12-09.) bd never reads before it writes, and
never sends two requests to do one thing.

**2. bd decides before it sends.** When a workspace connects, bd reads two things once and
keeps them: the service's capabilities (`GET /sys/capabilities`) and, where the service offers
it, the operations it reflects. Every later command uses that record. If the record turns out
to be stale (the service answers "not supported"), bd drops it and reads again next time.

**3. A flag the service cannot carry in that one request is refused.** bd says which flag,
and what the service would need to offer. It does not fall back to several requests, and it
does not quietly ignore the flag.

**4. Every flag is one of six kinds.** There are 205 flags across the eight commands.

| Kind | Count | What it means | Works today |
|---|---|---|---|
| primitive | 108 | part of the one request | yes, where the service advertises what the flag needs |
| client only | 38 | display, or where input text comes from | yes, everywhere |
| issue projection | 8 | one request, once the issue type projects one more thing (label names, a parent) | no service yet |
| stdlib | 19 | needs a standard library operation (`getMany`, `query`, `createResource`, `updateResource`, `graph`) | `bd query`'s own four, where the service offers `query`; the rest, no service yet |
| issue | 23 | issue behaviour: a claim, a close, a storage class | no service yet |
| not portable | 9 | no BDP form (a Dolt commit, a repository route, an offset) | never |

The appendix lists every flag with its kind. It is generated from bd's routing table, and a
test in bd fails when the two differ.

**5. Output.** `--output-mode` on every command: `text` (the default), `markdown`
(experimental), `json` (pretty) or `raw` (the service's answer, byte for byte). The
`bdp.output-mode` setting changes the default. (Donna, 2026-12-10: use this switch; the legacy
`--json` shapes are a later question.)

**6. Exit codes.** 0, done. 3, bd refused before sending: the service cannot carry it. 4, the
service refused; its Problem is printed. 5, the command line was wrong, or the service could
not be reached.

`bd bdp explain COMMAND ...` prints what bd would send, or why it would refuse, and sends
nothing.

## Each command

### `bd show ID`

```http
GET /{id}
```

- `ID@REV` reads one revision.
- One id only. Two or more need `getMany`.
- **Relationships.** By default `bd show` asks for the resource's relationships, in both
  directions, in the same request (Chris's default, 2026-12-09). That is the selector addition
  tried in gastownhall/bdp#783. It is not in Core. Where a service does not advertise it, bd
  sends the plain `get`, prints the resource, and prints one line saying relationships are not
  shown and why. `--no-relationships`, `--no-inbound` and `--no-outbound` leave them off.
- `--include-comments` needs `get.selector`.

### `bd list`

First page:

```http
GET /-/list?where=<Filter>&sort=<[SortKey]>&select=<selector>&limit=<n>
```

Later pages (gastownhall/bdp#806; Donna, 2026-12-10: "the filter/selector et al are only sent
on the first request"):

```http
GET /-/list?after=<cursor>&limit=<n>
```

**What bd adds when the user types nothing.** These match native `bd list`:

- issues only: an `is-type` condition on `issue`;
- four types hidden: `issue/gate`, `issue/agent`, `issue/role`, `issue/message`;
- open only: `body.closedAt` is missing. A test on `status` or `closedAt` lifts this;
- 50 rows. `--limit N` changes it. `--all` asks for the service's largest page;
- ordered by priority, then id, where the service advertises `list.sort`.

**Filters.** One general flag, repeatable, all must hold:

```text
--where 'FIELD OP VALUE'      OP is  =  !=  <  <=  >  >=  in  matches  contains  excludes
--where 'has FIELD'           --where 'missing FIELD'
```

A bare field is a member of the body (`priority`, `a/b` for a member of a member). A leading
`/` starts at the root (`/type`, `/createdAt`, `/metadata/team`). A value keeps its JSON type:
`1` is a number, `"1"` is text. bd always sends Core's JSON `Filter`.

Twenty-four older flags are shorthand for one `--where` each (`--priority-max 1` is
`--where 'priority<=1'`). The appendix gives each one's spelling.

Each filter needs the service to advertise its condition kind in `list.conditions`
(`compare`, `matches`, `has`, `missing`, `is-type`).

**Continuing.** When more rows remain, the page carries a cursor and bd prints it.
`bd list --cursor C` asks for the next page. It sends the cursor and a page size, and nothing
of the query. A filter, order or selector flag given with `--cursor` is refused by bd: `bd
list` adds conditions the user never typed, so "the same flags again" is not something a user
can check by eye.

**Known gaps** (each is an issue): no "or", and no "false or not there", in one flat filter
(#800); a row does not carry its parent, blockers, labels or counts (#801).

### `bd create TITLE`

```http
POST /-/create
{ "type": "issue/<type>", "requestedId": {"kind":"exact","value":"<id>"},
  "body": { "title": ..., "status": "open", "priority": 2, ... }, "metadata": { ... } }
```

- `--type bug` is the type `issue/bug`. The default is `issue/task`.
- `--id` asks for that exact id. Without it the service chooses.
- `status: open` and `priority: 2` are bd's defaults; the issue type requires both.
- Twenty-four flags are members of the body.
- Labels, dependencies and a parent are other resources that need the new id, so they need
  `createResource`, which carries them in the same commit.

### `bd update ID`

```http
PATCH /{id}                      a JSON Patch
If-Match: "<rev>"                from --if-revision; needs patch.ifRevision
```

- Each field flag is one JSON Patch operation.
- `--if-status` and `--if-assignee` are JSON Patch tests in the same patch.
- **Status on a service with no issue package.** bd sends one guarded patch. A move to
  `closed` also writes `closedAt`. Every status change carries the precondition "`closedAt` is
  missing", so changing an issue that is already closed is answered 412. This needs
  `patch.precondition`. The cost: `bd update --status open` cannot reopen a closed issue,
  because bd may not read first. (Recommended in #737 as D8; not ruled.)
- Where the issue package is hosted, status belongs to its `updateResource` and bd adds
  nothing of its own.
- Labels, a parent, `--append-notes` and `--claim` need an operation.

### `bd delete ID`

```http
DELETE /{id}?dryRun=true         a bare `bd delete ID`, and --dry-run: a preview
DELETE /{id}                     --force: delete
DELETE /{id}?cascade=true        --force, where the service advertises delete.cascade:
                                 delete, and reap the edges that point at it
```

- A bare `bd delete ID` is a preview, as it is natively. It needs `delete.dryRun`.
- `--if-revision` is `If-Match`. It needs `delete.ifRevision`.
- `--cascade` (also delete the children) is issue behaviour and needs an operation.
- Native `delete` also rewrites text that mentions the issue. BDP does not carry that.
  (Recommended in #737 as D6; not ruled.)

### `bd history ID`

```http
GET /{id}/-/revisions?limit=<n>
GET /{id}/-/revisions?after=<cursor>&limit=<n>
```

- Each item is the resource as it stood at one revision, with that revision's provenance.
- `--limit N` is the page size. `--cursor C` continues.
- `--events` (the database's audit log) has no BDP form and is refused.

### `bd query EXPR`

```http
POST /sys/packages/stdlib/query/-/call
{ "arguments": [ { "name": "where", "value": <QueryExpr> },
                 { "name": "sort",  "value": [ { "field": [...], "order": "asc" } ] },
                 { "name": "limit", "value": 50 } ] }

GET /{channel id}/-/pull?after=<cursor>&limit=<n>
```

The first is `bd query EXPR`. The second is `bd query --cursor C`. This is the standard
library's `query` as gastownhall/bdp#806 states it: the reply holds the first rows, and names
a channel only when more remain.

**The expression is bd's own query language, unchanged.** bd parses it and sends the
predicate the operation takes:

| bd | sent as |
|---|---|
| `a AND b`, `a OR b`, `NOT a` | `all`, `any`, `not` |
| `priority<=1`, `status=open`, `assignee=sam`, `owner=`, `mol_type=`, `metadata.K=V` | one `compare` condition |
| `title=text`, `description=text`, `notes=text` | `matches`, by substring |
| `type=bug` | the `is-type` condition |
| `assignee=none`, `description=none` | `missing` |
| `has_metadata_key=K` | `has` |
| `id=bd-*`, `spec=auth*` | `matches`, by glob; with no wildcard, `compare` |
| `created>7d`, `updated<2026-12-01`, `closed=...`, `started=...` | `compare` on the timestamp; a span is that long ago, and `=` is the whole day |
| `pinned=true`, `template=true`, `ephemeral=true` | `compare`; `=false` is the negation |
| `field!=value` | `not` of the equality |

`!=` is sent as the negation of `=` because Core's own `ne` never matches a resource that
lacks the member, and natively `assignee!=sam` does include unassigned issues.

- **Around the expression** bd puts the same frame as `bd list`: issues only, without the
  gate and infrastructure types, and open only unless the expression tests `status` or
  `closed`, or `--all` is given.
- **Order.** `--sort NAME` and `--reverse` are the call's `sort`. The default is priority,
  then id. Unlike `bd list`, this needs nothing more from the service: order is part of the
  operation.
- **Size.** `--limit N` is the call's `limit`, 50 by default. `--limit 0` sends none, and the
  service's own page size applies.
- **More rows.** The printed page has `items` and, only when a channel carries more, one
  `cursor`. That cursor is bd's: it holds the channel's id and a position, since #806 says a
  position means nothing without its channel. `bd query --cursor C` is one `pull` of that
  channel, and its page carries the next cursor until the last page, which has none.
- **`--cursor` takes no expression, `--sort` or `--all`.** bd refuses them before sending.
- **A channel the service has let go of** answers 410, and bd says to run the query again.
- **`label=` and `parent=` are refused** (exit 3). Each is a relationship to another resource,
  and no test on one resource answers it. They need `via`, and the issue package has yet to
  name the edges.
- `--offset` has no BDP form. `--long` and `--parse-only` are bd's own.

### `bd export`

```http
GET /-/export?where=<filter>&limit=<n>
GET /-/export?revisions=true
GET /-/export?after=<cursor>&limit=<n>
```

- **The answer is written as the service wrote it**: JSON lines, a begin record, one resource
  a line, an end record with the count. `--output FILE` writes a file; otherwise stdout.
- **Default set.** Native `bd export` writes issues, without gates and infrastructure. Over
  BDP the default sends that as `where`, so the stream's begin record says `partial: true`.
  `--include-infra` keeps the infrastructure types. `--all` sends no `where` at all: every
  resource, the stream Core calls a true backup.
- **`--where 'FIELD OP VALUE'`** (repeatable, new) adds a test, as on `bd list`.
- **`--revisions`** (new) asks for every revision. It needs `export.revisions`, and it takes
  no `--where`: Core refuses a filter on a history export.
- **A cut export.** `--limit N` (new) asks for at most N records in one answer. When the
  service cuts the stream it names a cursor in the `BDP-Cursor` header, and bd prints
  "Continue with: bd export --cursor C" on stderr. `bd export --cursor C` (new) sends the
  cursor and, at most, a size. With `--output`, the part is added to the end of the file, so
  the parts make one whole export.
- **`--cursor` takes no `--where`, `--all` or `--revisions`.** bd refuses them before sending.
- `--scrub`, `--exclude-owner` and `--include-memories` have no BDP form and are refused.

## What a service has to offer

bd reads these members of the capabilities record. A member that is absent means "no", and
bd refuses the flags that need it.

| Member | Used by |
|---|---|
| `get`, `list`, `create`, `patch`, `delete`, `revisions` present | the command at all |
| `get.selector` | `show --include-comments` |
| `list.conditions` (which kinds) | every filter; `is-type` for any `bd list` |
| `list.sort` | the default order, `--sort`, `--reverse` |
| `list.selector` | `--brief` on the service side, `--deps`, `--include-comments` |
| `list.maxLimit` | `--all` |
| `patch.ifRevision`, `delete.ifRevision` | `--if-revision` |
| `patch.precondition` | `update --status` where no issue package is hosted |
| `delete.dryRun` | a bare `bd delete`, `--dry-run` |
| `delete.cascade` | `--force` also reaps the edges that would block the delete |
| `call` present, and `query` reflected in the standard library | `bd query` |
| `pull` present | `bd query --cursor` |
| `list.conditions` (which kinds) | the tests inside a `bd query` expression and a `bd export --where` |
| `export` present | `bd export` |
| `export.revisions` | `bd export --revisions` |

And the cursor rule of #806: `after` alone is a whole request on `list`, `revisions` and
`export`, and a `pull` of a query's channel carries a position and a size and nothing else.

## Decisions taken for the trial

Each is my recommendation in #737, built so it can be tried. None is ruled.

- **A service with no issue package gets reads and plain field writes** (D2). Anything
  managed or multi-step is refused.
- **No opt-out from one request** (D5). A command with no single carrier is refused.
- **bd keeps the close fields in step on a plain store** (D8), as under `bd update` above.
- **A default that cannot be met is reported, not refused** (D10). Only `bd show`'s
  relationships today. A flag the user typed is still refused.

Three more, new with `bd query` and `bd export`. They are mine, and not yet in #737.

- **`bd query` prints one cursor that holds the channel and the position.** The other way is
  two values, a channel and a cursor. One value is one thing to paste, and it cannot be
  mixed up with a `bd list` cursor: bd tells them apart and says so.
- **`bd export` exports what native `bd export` does by default**, so the default stream is
  marked `partial`, and a faithful backup is `bd export --all`. The other way is to export
  everything by default, which makes `--all` mean nothing and differs from native bd.
- **`bd export` is one request, so a cut export is several commands.** bd does not follow the
  cursor itself. That keeps rule 1. The other way is for bd to follow the cursor until the
  end record, which is one command for the user and several requests.

## Open points

1. `bd export` reads the whole answer into memory and refuses one over 32 MiB
   (gastownhall/bdp#809). `--limit` with `--cursor` works under that today.
2. `--brief` with `--cursor` on a service with no selector: bd trims page 1 itself and cannot
   know to trim page 2. Today that combination is refused.
3. `--offset` has no BDP form.
4. The legacy `--json` shapes (Donna: later).
5. The eight flags that wait on the issue type's projections, and the 38 that wait on an
   operation, are all refused today, on every service. They are the next work, not this trial.
6. `label=` and `parent=` in a `bd query` wait on the issue package naming its edges for `via`.
7. The same sort key is spelled two ways: Core's `list` takes `{field, direction}` and the
   standard library's `query` takes `{field, order}`. bd sends each what it takes.
8. Which leaf conditions a `query` takes: settled in #806 (at `daa6c895`): "The scope's
   ListCaps.conditions bound the leaves". bd reads `list.conditions` for them.

## Appendix: every flag


### `bd show`: one `get`

19 flags: 5 primitive, 9 client only, 1 issue projection, 2 stdlib, 1 issue, 1 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--include-comments` | primitive | `get.selector` | expand=comments on the one get |
| `--include-dependents` | primitive | `get.relationships` | the inbound relationships clause on the one get, which bd show asks for by default |
| `--no-inbound` | primitive |  | leaves relationships, or one direction of them, off the one get |
| `--no-outbound` | primitive |  | leaves relationships, or one direction of them, off the one get |
| `--no-relationships` | primitive |  | leaves relationships, or one direction of them, off the one get |
| `--brief-deps` | client only |  | display, or how the id is spelled |
| `--comments-tail` | client only |  | display, or how the id is spelled |
| `--head` | client only |  | display, or how the id is spelled |
| `--id` | client only |  | display, or how the id is spelled |
| `--local-time` | client only |  | display, or how the id is spelled |
| `--long` | client only |  | display, or how the id is spelled |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--short` | client only |  | display, or how the id is spelled |
| `--watch` | client only |  | display, or how the id is spelled |
| `--children` | issue projection | `get.selector` | expand of a computed children projection, which Issue does not declare yet |
| `--refs` | stdlib | `graph` | a reverse lookup or thread walk: the standard library's graph |
| `--thread` | stdlib | `graph` | a reverse lookup or thread walk: the standard library's graph |
| `--current` | issue | an operation no package declares yet | the actor's active issue: claim state plus what this client last touched |
| `--as-of` | not portable |  | a Dolt commit; the portable form is ID@REV |

### `bd list`: one `list`

69 flags: 48 primitive, 8 client only, 7 issue projection, 4 stdlib, 1 issue, 1 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--all` | primitive |  | the limit, or lifting a default condition |
| `--assignee` | primitive | `list.conditions.compare` | `--where 'assignee=VALUE'` |
| `--brief` | primitive |  | a selector omit, which bd applies to the answer itself when the service has no selector |
| `--closed-after` | primitive | `list.conditions.compare` | `--where 'closedAt>VALUE'` |
| `--closed-before` | primitive | `list.conditions.compare` | `--where 'closedAt<VALUE'` |
| `--created-after` | primitive | `list.conditions.compare` | `--where '/createdAt>VALUE'` |
| `--created-before` | primitive | `list.conditions.compare` | `--where '/createdAt<VALUE'` |
| `--cursor` | primitive |  | the next page of an earlier list: the cursor alone, since the filter, the order and the selector travel only on the first request |
| `--defer-after` | primitive | `list.conditions.compare` | `--where 'deferUntil>VALUE'` |
| `--defer-before` | primitive | `list.conditions.compare` | `--where 'deferUntil<VALUE'` |
| `--deferred` | primitive | `list.conditions.has` | `--where 'has deferUntil'` |
| `--deps` | primitive | `list.selector` | expand=dependencies or expand=comments on the one list |
| `--desc-contains` | primitive | `list.conditions.matches` | `--where 'description matches VALUE'` |
| `--due-after` | primitive | `list.conditions.compare` | `--where 'dueAt>VALUE'` |
| `--due-before` | primitive | `list.conditions.compare` | `--where 'dueAt<VALUE'` |
| `--exclude-type` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--external-contains` | primitive | `list.conditions.matches` | `--where 'externalRef matches VALUE'` |
| `--external-ref` | primitive | `list.conditions.compare` | `--where 'externalRef=VALUE'` |
| `--format` | primitive | `list.selector` | expand=dependencies or expand=comments on the one list |
| `--has-metadata-key` | primitive | `list.conditions.has` | a has condition on the metadata key named |
| `--id` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--include-all-types` | primitive |  | the limit, or lifting a default condition |
| `--include-comments` | primitive | `list.selector` | expand=dependencies or expand=comments on the one list |
| `--include-ephemeral` | primitive |  | the limit, or lifting a default condition |
| `--include-gates` | primitive |  | the limit, or lifting a default condition |
| `--include-infra` | primitive |  | the limit, or lifting a default condition |
| `--include-templates` | primitive |  | the limit, or lifting a default condition |
| `--limit` | primitive |  | the limit, or lifting a default condition |
| `--metadata-field` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--mol-type` | primitive | `list.conditions.compare` | `--where 'molType=VALUE'` |
| `--no-assignee` | primitive | `list.conditions.missing` | `--where 'missing assignee'` |
| `--notes-contains` | primitive | `list.conditions.matches` | `--where 'notes matches VALUE'` |
| `--overdue` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--pinned` | primitive | `list.conditions.compare` | `--where 'pinned=true'` |
| `--priority` | primitive | `list.conditions.compare` | `--where 'priority=VALUE'` |
| `--priority-max` | primitive | `list.conditions.compare` | `--where 'priority<=VALUE'` |
| `--priority-min` | primitive | `list.conditions.compare` | `--where 'priority>=VALUE'` |
| `--reverse` | primitive | `list.sort` | list's sort where the service advertises it, else the standard library's query |
| `--skip-labels` | primitive |  | a selector omit, which bd applies to the answer itself when the service has no selector |
| `--sort` | primitive | `list.sort` | list's sort where the service advertises it, else the standard library's query |
| `--spec` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--status` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--title` | primitive | `list.conditions.matches` | `--where 'title matches VALUE'` |
| `--title-contains` | primitive | `list.conditions.matches` | `--where 'title matches VALUE'` |
| `--type` | primitive | `list.conditions.compare` | compare conditions that take more than the one value: a set, a type, a range, or a key with its value |
| `--updated-after` | primitive | `list.conditions.compare` | `--where '/provenance/committedAt>VALUE'` |
| `--updated-before` | primitive | `list.conditions.compare` | `--where '/provenance/committedAt<VALUE'` |
| `--where` | primitive |  | any test on any property; each needs the condition it becomes |
| `--flat` | client only |  | display, and client-side guards |
| `--long` | client only |  | display, and client-side guards |
| `--max-rows` | client only |  | display, and client-side guards |
| `--no-pager` | client only |  | display, and client-side guards |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--pretty` | client only |  | display, and client-side guards |
| `--tree` | client only |  | display, and client-side guards |
| `--watch` | client only |  | display, and client-side guards |
| `--exclude-label` | issue projection |  | contains, containsAny, excludes or missing, once labels projects values instead of references |
| `--label` | issue projection |  | contains, containsAny, excludes or missing, once labels projects values instead of references |
| `--label-any` | issue projection |  | contains, containsAny, excludes or missing, once labels projects values instead of references |
| `--no-labels` | issue projection |  | contains, containsAny, excludes or missing, once labels projects values instead of references |
| `--no-parent` | issue projection |  | compare or missing on a computed parent projection, which Issue does not declare yet |
| `--parent` | issue projection |  | compare or missing on a computed parent projection, which Issue does not declare yet |
| `--wisp-type` | issue projection |  | compare on a wisp type, which no type in the issue package declares |
| `--empty-description` | stdlib | `query` | an OR, or a pattern over each label: the standard library's query |
| `--label-pattern` | stdlib | `query` | an OR, or a pattern over each label: the standard library's query |
| `--label-regex` | stdlib | `query` | an OR, or a pattern over each label: the standard library's query |
| `--no-pinned` | stdlib | `query` | an OR, or a pattern over each label: the standard library's query |
| `--ready` | issue | `listReadyWork` | readiness is the issue package's definition |
| `--offset` | not portable |  | Core pages by cursor only |

### `bd create`: one `create`

46 flags: 24 primitive, 7 client only, 4 stdlib, 9 issue, 2 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--acceptance` | primitive |  | a member of create's body |
| `--append-notes` | primitive |  | a member of create's body |
| `--assignee` | primitive |  | a member of create's body |
| `--context` | primitive |  | a member of create's body |
| `--defer` | primitive |  | a member of create's body |
| `--description` | primitive |  | a member of create's body |
| `--design` | primitive |  | a member of create's body |
| `--due` | primitive |  | a member of create's body |
| `--estimate` | primitive |  | a member of create's body |
| `--event-actor` | primitive |  | a member of create's body |
| `--event-category` | primitive |  | a member of create's body |
| `--event-payload` | primitive |  | a member of create's body |
| `--event-target` | primitive |  | a member of create's body |
| `--external-ref` | primitive |  | a member of create's body |
| `--id` | primitive |  | a member of create's body |
| `--metadata` | primitive |  | a member of create's body |
| `--mol-type` | primitive |  | a member of create's body |
| `--notes` | primitive |  | a member of create's body |
| `--priority` | primitive |  | a member of create's body |
| `--skills` | primitive |  | a member of create's body |
| `--spec-id` | primitive |  | a member of create's body |
| `--title` | primitive |  | a member of create's body |
| `--type` | primitive |  | a member of create's body |
| `--wisp-type` | primitive |  | a member of create's body |
| `--allow-empty-description` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--body-file` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--design-file` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--dry-run` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--silent` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--stdin` | client only |  | where the text comes from, what is printed, or a client-side preview |
| `--deps` | stdlib | `createResource` | edge resources that need the new issue's id, in the same commit |
| `--file` | stdlib | an operation no package declares yet | one issue per heading is many creates in one request, and no operation takes them yet |
| `--graph` | stdlib | an operation no package declares yet | many issues with edges among them: a batch whose items refer to each other (gastownhall/bdp#738) |
| `--labels` | stdlib | `createResource` | label resources that need the new issue's id, in the same commit |
| `--ephemeral` | issue | an operation no package declares yet | the storage class is set by the service in Core |
| `--no-history` | issue | an operation no package declares yet | the storage class is set by the service in Core |
| `--no-inherit-labels` | issue | an operation no package declares yet | child id derivation, label inheritance, a fan-out gate or template lint: the issue package names these create operations and declares none |
| `--parent` | issue | an operation no package declares yet | child id derivation, label inheritance, a fan-out gate or template lint: the issue package names these create operations and declares none |
| `--status` | issue | `createResource` | a plain member for an open status; creating in a done status needs the close fields too |
| `--storage-class` | issue | an operation no package declares yet | the storage class is set by the service in Core |
| `--validate` | issue | an operation no package declares yet | child id derivation, label inheritance, a fan-out gate or template lint: the issue package names these create operations and declares none |
| `--waits-for` | issue | an operation no package declares yet | child id derivation, label inheritance, a fan-out gate or template lint: the issue package names these create operations and declares none |
| `--waits-for-gate` | issue | an operation no package declares yet | child id derivation, label inheritance, a fan-out gate or template lint: the issue package names these create operations and declares none |
| `--force` | not portable |  | repository routing, or a database-prefix override |
| `--repo` | not portable |  | repository routing, or a database-prefix override |

### `bd update`: one `patch`

40 flags: 19 primitive, 5 client only, 5 stdlib, 11 issue.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--acceptance` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--await-id` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--clear-notes` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--description` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--design` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--due` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--estimate` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--external-ref` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--if-assignee` | primitive |  | a JSON Patch test in the same patch |
| `--if-revision` | primitive | `patch.ifRevision` | If-Match on the one patch |
| `--if-status` | primitive |  | a JSON Patch test in the same patch |
| `--metadata` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--notes` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--priority` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--set-metadata` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--spec-id` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--title` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--type` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--unset-metadata` | primitive |  | one JSON Patch operation on the body or the metadata |
| `--allow-empty-description` | client only |  | where the text comes from |
| `--body-file` | client only |  | where the text comes from |
| `--design-file` | client only |  | where the text comes from |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--stdin` | client only |  | where the text comes from |
| `--add-label` | stdlib | `updateResource` | label resources beside the issue, in the same commit |
| `--append-notes` | stdlib | `updateResource` | appending to a text field: JSON Patch cannot, and read-then-write is two requests |
| `--parent` | stdlib | `updateResource` | an edge resource beside the issue, in the same commit |
| `--remove-label` | stdlib | `updateResource` | label resources beside the issue, in the same commit |
| `--set-labels` | stdlib | `updateResource` | label resources beside the issue, in the same commit |
| `--assignee` | issue | `updateResource` | a live claim makes the assignee lease behavior |
| `--claim` | issue | `claimIssue` | a claim lease |
| `--defer` | issue | `updateResource` | clearing a deferral restores readiness |
| `--ephemeral` | issue | an operation no package declares yet | a storage class change; the storage class is set by the service in Core |
| `--force` | issue | `updateResource` | who closed the issue, or overriding a close guard |
| `--history` | issue | an operation no package declares yet | a storage class change; the storage class is set by the service in Core |
| `--no-history` | issue | an operation no package declares yet | a storage class change; the storage class is set by the service in Core |
| `--persistent` | issue | an operation no package declares yet | a storage class change; the storage class is set by the service in Core |
| `--session` | issue | `updateResource` | who closed the issue, or overriding a close guard |
| `--status` | issue | `updateResource` | entering or leaving a done status is a close or a reopen |
| `--ttl` | issue | `claimIssue` | a claim lease |

### `bd delete`: one `delete`

6 flags: 3 primitive, 2 client only, 1 issue.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--dry-run` | primitive | `delete.dryRun` | delete's own dryRun |
| `--force` | primitive |  | the confirmation gate, plus Core cascade=true: reap the edges that would otherwise block the delete |
| `--if-revision` | primitive | `delete.ifRevision` | If-Match on the one delete |
| `--from-file` | client only |  | where the ids come from |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--cascade` | issue | an operation no package declares yet | also delete the parent-child descendants; Core cascade reaps edges, never the issues at their far end |

### `bd history`: one `revisions`

4 flags: 2 primitive, 1 client only, 1 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--cursor` | primitive |  | the next page of an earlier history: the cursor alone |
| `--limit` | primitive |  | the page size of the one revisions read |
| `--output-mode` | client only |  | how the answer is printed: text, markdown, json or raw |
| `--events` | not portable |  | the database's own audit events; a BDP service's history is the resource's revisions |

### `bd query`: one `call`

9 flags: 1 primitive, 3 client only, 4 stdlib, 1 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--cursor` | primitive |  | the next page of an earlier query: one pull of its channel, by the channel and the cursor alone |
| `--long` | client only |  | display, or a check of the expression that sends nothing |
| `--output-mode` | client only |  | display, or a check of the expression that sends nothing |
| `--parse-only` | client only |  | display, or a check of the expression that sends nothing |
| `--all` | stdlib |  | closed issues too: one test fewer in the call's predicate |
| `--limit` | stdlib |  | the call's own limit: how many rows the reply holds |
| `--reverse` | stdlib |  | the call's own sort |
| `--sort` | stdlib |  | the call's own sort |
| `--offset` | not portable |  | a position in a result is its cursor's; a count of rows to skip is not sent |

### `bd export`: one `export`

12 flags: 6 primitive, 3 client only, 3 not portable.

| Flag | Kind | Needs | What it is |
|---|---|---|---|
| `--all` | primitive |  | leaves bd's default type tests off the one export's where: every resource, a true backup |
| `--cursor` | primitive |  | the next part of an earlier export: the cursor alone, since the filter travels only on the first request |
| `--include-infra` | primitive |  | leaves the infrastructure types in: fewer tests in the one export's where |
| `--limit` | primitive |  | export's own limit: how many records one answer holds |
| `--revisions` | primitive | `export.revisions` | export's own revisions: every revision, not the current state |
| `--where` | primitive |  | one test in the one export's where, written FIELD OP VALUE |
| `--no-memories` | client only |  | where the stream is written, or a note about a flag that is not sent |
| `--output` | client only |  | where the stream is written, or a note about a flag that is not sent |
| `--verbose` | client only |  | where the stream is written, or a note about a flag that is not sent |
| `--exclude-owner` | not portable |  | who created an issue is in its provenance, which has no portable test yet |
| `--include-memories` | not portable |  | bd remember's records are the local store's own; on a service, --all exports whatever it holds |
| `--scrub` | not portable |  | bd's own heuristic for test records, run over the local store |
