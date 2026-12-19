# Beads Protocol — CLI (`bdp`)

The `bdp` CLI is a **generic, discovery-driven `rep<T>` client**. Two layers:

- **Universal verbs** — the BDP primitives + the read-shaping/projection rules. Identical
  against any `rep<T>` scope; the CLI hard-codes no domain knowledge.
- **Typed commands** — generated *at runtime* from the connected scope's discovery
  (`GET /sys/capabilities` → `packs`): per-type `create` flags and per-operation
  signatures. So `bdp issue create "<title>" -p 1` and `bdp claim <ref>` exist only
  because the connected scope advertises the Issue pack.

This document is the **universal surface**: the primitives and the projection rules. The
typed surface is specified by each pack ([issue.lumen.md](packages/issue/issue.lumen.md),
[stdlib.lumen.md](packages/stdlib/stdlib.lumen.md)); §"Typed commands" pins how the
CLI renders it. The pre-v0.2 beads CLI (Links, History, Transfer, …) is archived in
[legacy-beads-cli.md](../../docs/cli-design/legacy-beads-cli.md) and is NOT part of v0.2.3.

> **Deferred to a later pass** (noted but not specified here): stdin/`--file` input
> mechanics, the full `--output-mode` mode set, and `pack install`/`uninstall`.

> **Conformance coordinate.** This document is the **CLI surface** and is
> **non-endpoint-normative**: where it names a route, status or shape, *[core.lumen]* is the
> source and this is a convenience restatement. Checked against **core.lumen at `a3540816`**
> (`specs/generated/openapi/core.openapi.json` for the route table, read programmatically) and
> against a live deployed scope. A restatement without a coordinate is how this document came to
> carry a route table that no implementation had served for weeks, so the coordinate is part of
> the document. **When the two disagree, core.lumen wins and this file is the bug.**
>
> Citations here name a **section** (`core.lumen#PathString`), never a line. The first draft of
> this update cited `core.lumen#1639`, computed against the pinned revision — at `main` that line
> sits in a different section entirely. A line number is stale the moment anything above it moves.
>
> *Brought up to 0.2.3 on 2026-12-01.* What moved: the route table (7 of 14 rows), the
> id/action mechanism (`:verb` → the action fence), `/sys/capabilities` (now a bead), and
> `list`/`revisions` returning `ResourcePage` with full `rep` items. The reasoning that produced
> the old `:verb` proposal was sound and is preserved in §3 — only its conclusion was overtaken.

[core.lumen]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#PathString]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#ServiceDescriptor]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#ResourcePage]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#Capabilities]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#Alias]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md

---

## 1. Connecting to a scope

A `bdp` invocation targets one **scope**, named by its URI (`BdpScope` = an `AbsoluteUri`;
in v0 this is also the reachable base URL). Resolution order:

```
--scope <uri>  ›  $BDP_SCOPE  ›  the saved default (bdp connect <uri>)  ›  http://127.0.0.1:8787
```

- `bdp connect <uri>` reads the scope's discovery, verifies it, and saves it as the default.
- `bdp connect` (no arg) prints the current default; `bdp connect --clear` forgets it.
- `--scope` is the only name (BDP addresses *scopes*, not transports). There is NO
  `--server`/`--service` alias — nothing has shipped, so no back-compat is carried.

> **`--store`, an implementation extension (not part of this surface).** §1 resolves a scope by
> URI, which presupposes something serving it. The Rust reference client also drives a backend
> with NO service in front of it — `inmem:`, `fs:<path>`, `pg[:<conn>]` — which is how the
> backends are exercised by hand and what the service side serves. That is outside BDP, so it
> gets a different flag name rather than overloading `--scope`, and it wins over `--scope` as the
> more specific instruction ("drive exactly this store"). `remote:<uri>` is the overlap, and
> `--scope` is the better spelling for it.

## 2. Universal flags (accepted on every command)

These are cross-cutting; they layer uniformly onto the generic verbs AND the typed pack
commands (see §6).

| flag | effect |
|---|---|
| `--scope <uri>` | the target scope (§1) |
| `--principal <id>` | the acting principal — `call` ONLY, see below |
| `--select` / `--include <ptr>` / `--omit <ptr>` / `--expand <name>` | read projection (§5) |
| `--output-mode <mode>` | Select the response format through Accept ([Core output mode](packages/core/wire.lumen.md#service-output-mode-use-one-standard-format-preference)). |
| `--request-metadata <json>` | Supply one request metadata object ([Core service flags](packages/core/wire.lumen.md#service-metadata-cli-project-provider-flags-at-the-selected-scope)). |
| `--if-revision <rev>` | optimistic-concurrency guard on a write (`If-Match`) |

> **`--principal` is a `call` flag, and this table used to claim otherwise.** It said the principal
> "rides in a write/call's `provenance`". The write half is not merely unimplemented — it is
> refused by the wire. [core.lumen] lists `provenance` among the SERVICE-SET envelope members
> (with `createdAt`, `retired`, `storageClass`): supplied on `put` it is IGNORED, and supplied on
> `create` it is refused `400` `invalid-parameter`, "because `create` is a closed input and a
> writer MUST NOT forge such a value at birth". `WriteBody` admits the member only so a
> `get` → `put` round-trip of a whole `rep` validates against the schema.
>
> Confirmed against a live scope: a `create` carrying `provenance.principals` answers `400`
> `invalid-parameter` while the identical `create` without it answers `201`.
>
> The one carrier is `Request.provenance` on `call`, which core declares as "the caller's part of
> provenance only (principals/message/metadata); never server fields" — so `--principal` sends
> `principals` and nothing else (a caller cannot supply `basis`). **On a write, who is acting
> reaches the service by authentication, not by a flag**, and a service "MUST NOT invent a
> principal to fill an absent role". A `--principal` on `create`/`put` is therefore a usage error
> rather than a silently dropped argument.

## 3. The primitives — route table

Routes are relative to the scope base URL. Two first segments are reserved: `/sys/*`
(in-band system **resources**, `show`-addressed) and `/bdp/*` (the protocol's own fixed routes
and **static artifacts only**) ([core.lumen#PathString]).

An action or projection on a target is separated from it by the **action fence**, a bare `-`
segment ([core.lumen#PathString]): `/{id}/-/revisions`, and with an
empty left side `/-/enumerate`, `/-/create`. The fence is matched on the **RAW path, before
percent-decoding**, and is the LAST `/-/` in the path; the right side is validated against a
closed, fence-free set of actions, and a right side that is not a known action faults `404`.
No resource-id segment may be a bare `-` — a literal hyphen-only segment inside an id MUST be
percent-encoded (`%2D`) and a write that would mint one is refused — so a crafted `%2D` never
forges the fence and the id/action split is deterministic.

The scope root `/` is **not** the collection: `GET /` is the `ServiceDescriptor`, and the
collection read is `GET /-/enumerate` ([core.lumen#ServiceDescriptor]).


| command (CLI) | primitive | method · route | notes |
|---|---|---|---|
| `scope` | discovery | `GET /sys/capabilities` | the mandatory floor; a `show` on a `/sys` bead → `rep<Capabilities>`; §7 |
| `show <ref>` | show | `GET /{id}` | → a `rep` |
| `list` | enumerate | `GET /-/enumerate` | a page of resources, resume at this URL with `after` |
| `create …` | create | `POST /-/create` | body = the rep (`body: any`); §6 |
| `put <ref> …` | put | `PUT /{id}` | create-or-replace; `If-Match` guard; `--revive` puts over a tombstone (`?revive=true`) |
| `update <ref> …` | patch | `PATCH /{id}` | root-addressed JSON-Patch; §6 |
| `delete <ref>` | delete | `DELETE /{id}` | needs `--force`; tombstones; `?cascade`, `?dryRun` |
| `revisions <ref>` | revisions | `GET /{id}/-/revisions` | history → a `Page`. The fence, **not** a bare `/revisions` suffix — ids contain slashes |
| `call <path> …` | call | `POST /{opPath}/-/call` | one request; arguments below |
| `changes` | changes | `GET /-/changes` | JSON Lines to catch up, SSE to follow, resume after an ordinal |
| `export` | export | `GET /-/export` | JSONL snapshot (a scope action, under the fence — `/bdp/*` is static artifacts only) |
| `import` | import | `POST /-/import` | JSONL load → `ImportAck` |

> **The id/action ambiguity, and how 0.2.3 settled it.** This section used to specify a
> `:verb` suffix (`GET /{id}:revisions`) and route `list`/`create` at the bare root, on the
> grounds that resource ids contain `/` (e.g. `foo/bar/one`) so a bare `/revisions` suffix is
> ambiguous with an id segment. **That reasoning is sound and the problem is real** — but
> core.lumen resolved it with the **action fence** instead, and the fence does strictly more
> than `:verb` did: because it is matched pre-decode and ids may not carry a bare `-` segment,
> the split is deterministic AND a crafted `%2D` cannot forge it
> ([core.lumen#PathString]). No core.lumen fix is pending; the table
> above describes the proposed 0.2.3 wire.

For `call`, send a JSON request and select a response format from the
operation descriptor. Delivery and local display are separate choices.
A CLI can consume JSON Lines while printing a table. Check the terminal
reply before reporting success, even if all expected items arrived.
Map its outcome using §10 even after HTTP 200. Missing or invalid settlement
leaves the outcome unknown (exit 5). Do not retry automatically. In particular,
distinguish a bare authentication refusal from a dispatched `Reply.fault`
before acting on a 401. A status alone cannot establish that a call never ran.

> `scripts/check-cli-coverage.py` checks this table against the generated wire on every run.

**Capability gating.** A scope advertises which primitives it offers; **absent means not
supported**. `show` + discovery are the only mandatory floor. A request for an un-offered
primitive is refused `capability-not-supported` (not a bare 404). Internal/runtime-native
primitives (e.g. the store's atomic `apply`) are NOT BDP wire primitives and MUST NOT appear
in the advertised capabilities.

**`call`'s arguments — the flag says the type.** `bdp call <path>` sends ONE request, and each argument sets one property of `Request.arguments` by name. Reject repeated names across both flags. With no arguments send `{}` for that field.

- `--arg name=value` sends `value` as a **string**, however it looks: `--arg title=true` sends the text `"true"`.
- `--arg-json name=JSON` sends any other type, parsed as JSON: `--arg-json n=1`, `--arg-json dry=true`, `--arg-json 'tags=["a","b"]'`. A value that isn't valid JSON is a **local** refusal (§10), and nothing is sent.

Nothing is guessed from how a value looks. A guess turned a title of `true` into a boolean (gastownhall/bdp#677). bdp-rs implements this at `ea2c6ac`.

## 4. Scope in a resource id

A resource id carries a `scope` that is either **`This`** (a local/relative ref — the common
case) or the scope's **base URL** as an `AbsoluteUri` (a cross-scope ref). It is NEVER the
internal scope *name* (`inmem`, …). `This`/absent and the base URL are the only legal forms.

## 5. Projection — read-shaping

Every read (`show`, `list`, `revisions`, and the discovered `query`) accepts a **selector**
that projects the `rep` before it is returned ([core.lumen#selector](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md)):

- `--include <json-pointer>` — keep only these subtrees (repeatable).
- `--omit <json-pointer>` — drop these subtrees (repeatable).
- `--expand <name>` — inline a named reference instead of leaving it a ref.
- `--select <spec>` — shorthand that lowers to the above.

`id` and `type` are never dropped. When honored **server-side** (a scope advertising
`selector: true`), the selector is a query-string parameter, so a projected read has its own
cacheable identity. When a scope advertises `selector: false`, the CLI applies
`--include`/`--omit` as a **client-side projection** of the received rep (no cache benefit,
same view); `--expand` (inlining a ref) requires server support. The default output shaping
below is always client-side. Server-side honoring is the tracked follow-up.

**Default output shaping** (so `show` isn't a wall of noise):
1. Field order by importance: `id`, `type`, `body`, then `metadata` / `provenance` /
   timestamps / envelope.
2. **Default-valued computed fields are omitted by default** — BLOCKED on discovery, see the note
   after this list — empty collections
   (`labels: []`, `comments: []`, `dependencies: []`), zero counts (`blockedByCount: 0`),
   and false flags (`isBlocked: false`) — precisely, via each property's `computed` marker
   in discovery (no blanket guessing; a non-computed field is never hidden). They appear
   only under `--include`/`--expand`.

> **Shaping rule 2 is blocked on discovery, not merely unimplemented.** It is specified to work
> "via each property's `computed` marker in discovery", and no scope yet serves the `TypeDef`
> resources those markers live on (§7 `type list`). Hiding empty collections and false flags BY
> PATTERN is the blanket guess this rule explicitly forbids, and it would silently hide an
> authored `false`. So the reference client implements rules 1 and 5's projection and leaves this
> one alone until discovery can answer it. Recorded here because "omitted by default" reads as
> done, and it is not.

**Lists** return a [core.lumen#ResourcePage] with an `items` array and a `cursor` only
when more items remain. Each item is a full representation unless the request selects
a projection.

`--limit <n>` caps the window, `--cursor <c>` resumes after it. With no `--limit`, a read returns the whole current set in one page, bounded
by the scope's advertised `maxLimit` (a larger set returns `maxLimit` + a resume cursor).
`--limit` is ALSO spelled `-n`, matching `bd`'s `-n, --limit`, so the two CLIs can be
compared side by side without rewriting the flag.

A walk TERMINATES by the cursor going away: the terminal page omits `cursor` entirely and
sets `head: true` (bdp#492 ruled the field ABSENT on the last page, not present-and-null).
A client therefore loops while a `cursor` is present and MUST NOT treat a null or missing
`cursor` as "ask again" — that is the difference between a walk that ends and one that
spins. `head` is the same fact in positive form, for a reader that would rather test a
boolean than a field's presence.

### 5.1 The `text` output mode — tables & property views

`--output-mode text` renders by the **shape of the response**:

- A **list / `Page`** → a **table**: one row per item; columns are the type's summary
  properties (default: `id`, the title/name, `status`, `priority`; a type MAY later declare
  its columns via a `cli.summary` hint). Long values truncate; `--limit`/`--cursor` page it.
- A **single resource** → a **property view**: `id` and `type` first, then the body properties
  as aligned `key: value` lines, grouped, with empty computed collections omitted.

Both honor the default shaping (§5) and any `--include`/`--omit`. `text` is the natural TTY
mode; `json` stays the default and the scripting form.

## 6. Typed commands — `create`, `update`, pack operations

The **type drives the shape of the command**: the CLI reads a type's property declarations +
`cli` hints and each operation's signature from discovery, and renders the verb. It ships no
pack knowledge.

**EXACT correspondence (normative).** For a pack like Issue, the rendered command shape — the
verbs, their positionals, flags, short aliases, defaults, and edge sugar — MUST match the
pack's declaration (issue.lumen's `cli` hints + op signatures) **exactly**: no command or flag
the pack does not declare, none it declares missing. The only additions are the **universal
flags** (§2), which layer on uniformly, and (deferred) the stdin/`--file` input mechanics.

**Native parity + superset (A/B).** Where a pack mirrors a native tool (Issue ↔ `bd`), its
declared `cli` hints SHOULD use the SAME domain flag names/aliases as the native command, so
`bdp` and `bd` are A/B-comparable on the domain surface. `bdp` is then a **superset**: the
native domain flags (via the pack) PLUS the canonical universals — `--output-mode`, the
filter/selector flags, the write-guard set — layered uniformly (§2). (This requires an
issue.lumen ↔ `bd` flag diff to align the hints; tracked for the review.)

**`create`.** Each body property is a flag whose long name is the property's own name, which a
`cli.flag` hint may override (presentational only — e.g. `estimatedMinutes` renders `--estimate`;
the property is NOT renamed); a short alias is added where `cli.alias` gives one, and positionals
where `cli.positional` is set. `--type <type>` picks the concrete type (resolved by last segment —
see **Type-name resolution** below); `--metadata <json>` sets the open metadata record. The
concrete type is required — there is no pack-shipped default (a scope `defaultType` or
`$BDP_DEFAULT_TYPE` may supply one; a pack MUST NOT).

**`--authority` — the package namespace, as a bare ref.** `--authority pkg/issue`, NOT the wire
object. The wire member is a `PackageRef` (`{id, scope?, rev?}`), and mirroring that on a command
line is the API layer's job, not the CLI's: every other ref here is bare (`--type issue/task`, a
bare `<ref>` positional), and a lone JSON-object flag is both inconsistent and shell-quoting-prone.
A value that looks like JSON is REFUSED rather than coerced — guessing what a leading `{` means
would be guessing the namespace a reader resolves the type against, which must never be silent.
`authority` is a writable `WriteBody` member and round-trips `create` → read-back (Lydia, 2026-12-01);
it is a separate axis from the type path, so `kind == type` stands.

> **Known limit, recorded rather than discovered twice.** A bare ref cannot express an authority in
> a non-default scope or at a pinned revision, both of which `PackageRef` admits. Bare id is the
> right default; a `scope/id` or pinned spelling extends it later without reopening the choice.

**Type-name resolution (normative).** `--type` and every type-name argument accept a **leaf
(last-segment) name**: the CLI matches the final `/`-segment of each known type's path. An
unambiguous match resolves; an **ambiguous** leaf (two installed types share it) is **refused** —
the error lists the candidates and the user re-runs with a longer, qualified path. There is **no
`--kind` flag and no `kind` argument** for top-level constructs; the subtype selector is `--type`
only.

**Write modifiers — the canonical 5 + 5.** `create` and `update` share ONE modifier set over
the two open sub-trees, `/body` (properties) and `/metadata` — five operations each, all
lowering to root-addressed JSON-Patch:

| property flag | metadata flag | effect |
|---|---|---|
| `--properties <json>` | `--metadata <json>` | shallow-**merge** the object in |
| `--replace-properties <json>` | `--replace-metadata <json>` | **replace** the whole sub-tree |
| `--set-property K=V` | `--set-metadata K=V` | set one key (repeatable) |
| `--unset-property K` | `--unset-metadata K` | remove one key (repeatable) |
| `--patch-properties <jsonpatch>` | `--patch-metadata <jsonpatch>` | apply an RFC-6902 patch |

The **typed per-property `--<prop>` flags** (from the type's cli hints) are sugar over
`--set-property` on `/body`.

**Lowering.** Every modifier lowers to the root-addressed `patch` primitive:
`--set-property k=v` → `add /body/k` · `--unset-property k` → `remove /body/k` ·
`--properties J` → one `add /body/<key>` per key (a shallow **merge-set**, NOT whole-replace) ·
`--replace-properties J` → `replace /body` · `--patch-properties A` → `A` with every path
**rebased under `/body`** (`/status` → `/body/status`). The `/metadata` five mirror this under
`/metadata`. A raw `--patch <jsonpatch>` (root-addressed — `/body/…`, `/metadata/…`, `/type`,
`/authority`) is the escape hatch for what the structured flags don't reach (e.g. `/type`).

**Exclusivity.** Per sub-tree, the **key** ops (typed `--<prop>`, `--set-property`,
`--unset-property`, `--properties`) compose — a key touched by more than one is **refused**.
The **whole-tree** ops (`--replace-properties`, `--patch-properties`) are each **exclusive**
with every other modifier on that sub-tree. `/body` and `/metadata` are independent (mix
freely across them); a raw `--patch` is exclusive with all of the above.

**create vs update.** On `create` (no prior state) only the **initializers** apply —
`--properties` / `--set-property` / typed `--<prop>` (+ the `/metadata` mirror), plus
`--type` and the edge sugar. The **mutators** (`--replace-*` / `--unset-*` /
`--patch-*`, and raw `--patch`) presume existing state and are `update`-only.

**Guards.** `--if-revision <rev>` (If-Match — whole-resource OCC) is accepted on `update` AND
`put`. The value-level CAS guards `--expect-property <field>=<value>` / `--expect-metadata
<key>=<value>` (both repeatable) are `update`-ONLY: each lowers to a JSON-Patch `test` op
prepended to the patch (`{op:test, path:/body/<field>, value}`, resp. `/metadata/<key>`), so
the write is refused — `expectation-mismatch` (422) — if the current value differs. That
mechanism fits `update`'s patch, not `put`'s whole-rep replace; for a CAS'd whole-body replace,
use `update --replace-properties {…} --expect-property …`. The guards are **prepended**, so
they compose with every modifier and are not subject to the whole-tree exclusivity.

**Edge sugar.** A type's `cli.edge` hints render as repeatable create flags that also invoke an
edge op (e.g. `--blocks <ref>` / `--blocked-by <ref>` → an `issue/dep/add` with `type: Blocks`).

**Relationship field names.** `rel<F, T>` is `{ source, target }` (core.lumen) — so edge ops
take `source`/`target` and a `Dependency`'s JSON carries `body.source`/`body.target`. (Not
`from`/`to`; that was the legacy link CLI.)

### 6.1 The `extern.cli` hint vocabulary

These are the CLI hints a package may write, and where each one goes. A client projects its commands from them. `lumen-to-callables` checks every `extern.cli` key against these types: an unknown key, or a value of the wrong type, fails the build.

The hints ride in the metadata bags Core declares (gastownhall/bdp#873):
- the package's own front matter;
- an operation's bead `metadata`;
- each parameter's own `metadata`;
- each record property's own `metadata`;
- a type's bead `metadata`.

They always sit under `extern.cli`. BDP serves them verbatim and never interprets `extern`. Help text is not a hint: it is the declared `about` on the same declaration, and a client derives short help from its first sentence.

Rulings behind this section: gastownhall/bdp#699 (the original layout), and Donna's G1–G4 rulings of 2026-12-11, recorded in `specs/src/packages/proposed/proposed.lumen.md` on gastownhall/bdp#871.

```lumen!
---: A long flag name, written without the dashes in front.
---jsonschema: { pattern: "^[a-z0-9][a-z0-9-]*$" }
type CliFlagName is string

---: A one-letter short flag, written without the dash.
---jsonschema: { pattern: "^[A-Za-z]$" }
type CliShortName is string

---: The package's hints, in its front matter.
type CliPackageHints {
  ---: The command path every operation of the package sits under. Absent means `/`, the root.
  mount?: PathString
}

---: An operation's hints, under its bead's `metadata.extern.cli`.
type CliOperationHints {
  ---: The command's words under the package mount. Absent means the words derived from the path (§6.2).
  name?:    string,
  ---: More absolute command paths that reach the same operation, such as `/remember`.
  aliases?: [ PathString ],
  ---: Left out of help listings. The command still runs.
  hidden?:  bool,
  ---: |
    This operation is reached as a flag on another operation's command (G1). A bootstrap: the
    target is that the other operation takes the mode as a parameter.
  modeOf?:  CliMode
}

---: One operation reached as a flag on another operation's command.
type CliMode {
  ---: The operation whose command carries the flag, by its package path, such as `issue/ready`.
  of:   PathString,
  ---: The flag that selects this operation.
  flag: CliFlagName
}

---: A parameter's hints, under the parameter's own `metadata.extern.cli`.
type CliParameterHints {
  ---: Read from this positional slot, counted from 0, instead of a flag.
  positional?: integer,
  ---: The long flag. Absent means the parameter's name in kebab case.
  flag?:       CliFlagName,
  ---: More long flags for the same value, such as `--body` for `--description`.
  aliases?:    [ CliFlagName ],
  ---: The short flag.
  short?:      CliShortName,
  ---: The value used when the flag is absent, as a JSON value of the parameter's own type.
  default?:    any,
  ---: Left out of help. The flag still works.
  hidden?:     bool,
  ---: Where else the value may come from (G4).
  source?:     CliSource,
  ---: On a `where` parameter, take the filter flags its type declares (G2).
  filters?:    CliFiltersFrom
}

---: More places a parameter's value may come from.
type CliSource {
  ---: A flag that reads the value from the file at the path it names.
  file?:  CliFlagName,
  ---: The value may be read from standard input. At most one parameter per operation sets this.
  stdin?: bool
}

---: Where a `where` parameter gets its filter flags.
type CliFiltersFrom {
  ---: The type whose properties declare them, by its package path, such as `issue/Issue`.
  from: PathString
}

---: A record property's hints, under the property's own `metadata.extern.cli`.
type CliPropertyHints {
  ---: Set from this positional slot on a create, instead of a flag.
  positional?: integer,
  ---: The long flag that sets the property on a create or update.
  flag?:       CliFlagName,
  ---: More long flags for the same property.
  aliases?:    [ CliFlagName ],
  ---: The short flag.
  short?:      CliShortName,
  ---: The value a create uses when the flag is absent, as a JSON value of the property's own type.
  default?:    any,
  ---: Left out of help.
  hidden?:     bool,
  ---: The filter flags that test this property (G2).
  filters?:    [ CliFilter ]
}

---: One filter flag, which adds one condition on its property to the `where` it joins.
type CliFilter {
  ---: The flag.
  flag:   CliFlagName,
  ---: The short flag.
  short?: CliShortName,
  ---: The arm of Core's `listCondition` the flag makes, by its wire name.
  arm:    ConditionKind,
  ---: For the `compare` arm, its operator.
  op?:    "eq" | "ne" | "lt" | "le" | "gt" | "ge" | "in"
}

---: A type's hints, under its bead's `metadata.extern.cli`.
type CliTypeHints {
  ---: Flags that ask the service for a selector on this type, its pages and its feeds (G3).
  selectors?: [ CliSelector ]
}

---: A flag that sends one of Core's selectors.
type CliSelector {
  ---: The flag.
  flag:     CliFlagName,
  ---: The selector the flag sends, verbatim, in Core's own shape.
  selector: selector
}
```

##### Requirements

- [cli-hint-closed] An `extern.cli` key that none of these types declares fails the build, and so does a value of the wrong type.
- [cli-filter-arm] A `CliFilter` with `arm: "compare"` names an `op`. On any other arm, `op` is absent. A filter on an arm that takes no value (`has`, `missing`) is a bool flag.
- [cli-flag-clash] On one command, no flag comes from two places: a parameter (its flag, an alias or a `source.file`), a mode, a filter or a selector. This holds for short flags as well as long ones: a parameter's `short` and a filter's `short` are both the same `-x`. A clash fails the build.
- [cli-universal-bind] Reserve the §2 spellings on every command. Reject collisions from derived parameter flags, property flags, aliases, file inputs, modes, filters and selectors, including short flags. A parameter with the same meaning as a universal flag can bind it once per command through an explicit `flag` hint. For example, `flag: select` binds the projection parameter to `--select`. A matching derived name never establishes a binding. The client handles `--output-mode` and `--request-metadata` directly. Neither can bind an operation argument. Service hints retain Core's built-in, operation, then service precedence.
- [cli-mode-unique] No two operations claim the same `modeOf` flag on the same operation.
- [cli-stdin-once] At most one parameter of an operation sets `source.stdin`.
- [cli-selector-checked] Every `CliSelector.selector` is a valid Core `selector`, and its `include` and `omit` pointers name properties the type declares.
- [cli-printing-not-here] A flag that only changes how a client prints is not a hint. It stays in that client (G3).

### 6.2 Names: from a module to a command

A package declares OPERATIONS; a client exposes COMMANDS. One name serves both, spelled three ways, each derived from the last.

```lumen
module issue {
  module gate {
    ---: Add a waiter to a gate.
    operation addWaiter(gate: ref<Issue>, waiter: string) -> rep<Issue>
  }
}
```

| where | spelling |
|---|---|
| Lumen | `issue.gate.addWaiter` |
| the operation's path | `issue/gate/addWaiter` |
| the command | `gate add-waiter` |

- **The path comes from the module nesting.** A package source declares its operations inside Lumen `module` blocks. The top-level module is the package, and each nested module is a folder. The path is the module names and the operation's own name, joined by `/`. A `bdp.path` on the operation overrides it.
- **The package prefix qualifies.** An operation is named by its path's last segment (`issue/close`, not `issue/closeIssues`). So names need only be unique within their module: `stdlib/kv/set` and `ops/config/set` are both `set`.
- **The path is a name, not where the operation is called.** An installed operation is called at its path from the root, `/sys/packages/<binding>/<name>` ([core.lumen#call]): `<binding>` is the binding its package is installed under, the package's name unless the service rebinds it, and `<name>` is the member's `memberName` (`query`), which is its path without the package. So `stdlib/query` is called at `/sys/packages/stdlib/query/-/call` by default, and never at `/stdlib/query/-/call`.
- **The command is the path without its package, each segment lowered.** A segment is camelCase. It lowers to its command word by splitting before each capital, lowercasing, and joining with `-`: `addWaiter` is `add-waiter`. Each folder is a command group. `extern.cli.name` overrides the derived words.
- **Packages mount at the root** unless their front matter names a `mount`. So commands from different packages may share a group: `stdlib/dep/relate` is `dep relate` and `issue/dep/add` is `dep add`.

> **Open** — Lumen's file-level module header (`module issue` with no braces) is not in the language yet. Until it is, each top-level module is one block inside one `lumen!` fence, and a block cannot span fences.

##### Requirements

- [cli-path-from-modules] An operation's path is its module nesting and its name joined by `/`, unless `bdp.path` gives one. An operation outside every module with no `bdp.path` fails the build, and so does a path two operations share.
- [cli-identifier-round-trip] An operation or module name is camelCase with acronyms written as words (`getUrl`, not `getURL`). So its command word lowers back to the same name.
- [cli-command-derived] An operation's command is its path without the package, each segment lowered to a dashed word, unless `extern.cli.name` gives one. Two operations with the same command fail the build.
- [cli-mode-no-command] An operation with `modeOf` has no command of its own. It is reached only through its flag, and giving it a `name` as well fails the build.
- [cli-positional-rest] An array parameter in the last positional slot takes the rest of the positional arguments: `show a b c` sends `refs: ["a", "b", "c"]`. Positional slots are contiguous from 0.
- [cli-array-spelling] For an array parameter or property, read each flag occurrence as a CSV record and append its elements in occurrence order. For example, `--labels a --labels b,c` supplies `["a","b","c"]`. Use CSV double quotes around an element containing a comma, as in `--labels '"a,b",c'`. Each positional argument supplies one whole element, including any commas. This rule applies to package arguments and properties. Core's duplicate-key rule still applies to service request metadata.
- [cli-own-flags] An operation's own flags come from its parameters, except a filter `where`. An explicit universal binding under `cli-universal-bind` supplies the argument without creating another flag. Otherwise a non-positional parameter without a `source` has a flag, spelled by its `flag` hint or its dashed name. A positional parameter, or one with a `source`, has a flag only when its `flag` hint names one: `create --title` beside the title positional, `--description` beside `--body-file`. Each alias and each `source.file` adds one more. `cli-flag-clash` is checked against these, plus the operation's filter and selector flags, plus the flags of the modes that target it.

## 7. Introspection — `scope`, `type`, `pack`

- `bdp scope` — the scope's **discovery document** (capabilities + packs). It **IS a bead**:
  `/sys/capabilities` is a `/sys` resource read by `get`, so the response is
  `rep<Capabilities>` — `{id, type: "core/capabilities", body: {core, scope, packs?}}` — and
  the advertisement rides in `body` ([core.lumen#Capabilities] says it is read "by `get` on the
  well-known `/sys/capabilities` resource"; `get`'s 200 is pinned to `Resource` by bdp#487).
  This section previously said the opposite — "raw resources, not a rep". Donna ruled it a bead
  on 2026-12-01 and directed it made so across the land, and the live deployed reference was
  already serving it rep-wrapped. `bdp scope` renders the `body` for a human, which is a
  presentation choice and not a second wire shape. (Was `scope-inspect`.)

`type` and `pack` are **NOT new primitives** — they are **convenience wrappers around the
generic `show` / `list`**, targeting the scope's `TypeDef` / `PackageDef` resources. Each
accepts domain-specific flags and renders HUMAN output tailored to the domain; `--output-mode
json` always returns the plain underlying rep.

- `bdp type list` — `list` over the `TypeDef` resources. **MUST surface the full type graph** —
  the issue subtypes AND the `rel<>` dependency hierarchy (Dependency → ReadyAffecting →
  HardBlocking → Blocks/…). A `type list` that omits the dependency types is a lie; discovery
  must emit them.
- `bdp type show <type>` — `show` of one `TypeDef`: properties, `extends`, `abstract`, edges.
  `<type>` resolves by last segment (§6 Type-name resolution); an ambiguous leaf is refused with
  the candidate list.
- `bdp pack list` — `list` over the `PackageDef` resources (name, version, mount).
- `bdp pack show <pack>` — `show` of one `PackageDef`: its types + operations.
- `bdp pack install <ref>` / `uninstall <pack>` — **deferred** (a real mutating lifecycle
  capability, not a `show`/`list` wrapper; advertised when offered, stubbed for now).

## 8. Aliases — `alias`

A human-friendly name bound to a resource, kept in a well-known registry at
`/sys/aliases/<name>` (a system resource, like `/sys/packages` / `/sys/capabilities`). An alias
is a **single-hop, same-scope** pointer (never an alias of an alias, never cross-scope);
resolving through it is a transparent rewrite — the reply carries `Content-Location` naming the
target's canonical id. See [core.lumen#Alias](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md).

- `bdp alias <name> <target>` — bind; the shorthand for `set`. **Git-style precedence:** if the
  first argument is a known subcommand (`set`/`unset`/`show`/`list`) it dispatches there, so to
  bind an alias whose name collides with one, use the explicit `set` form.
- `bdp alias set <name> <target>` — bind or repoint (`PUT /sys/aliases/<name>`).
- `bdp alias create <name> <target>` — bind only if the name is **free**: `PUT /sys/aliases/<name>`
  under `If-None-Match: *`, which faults `identity-taken` on a live name (never an overwrite). For
  muscle-memory parity with `bd` / create-then-fail clients; a bare `set` is the upsert. Per
  [core.lumen#Alias] **Reading 1** (Donna, 2026-12-02) — `create` is NOT a reserved-root `create`
  primitive write under `sys/`; it is the standard id-rooted `put` + `ifAbsent`, so no new wire is
  involved. (`patch` on an alias stays refused — repoint is the one-field `put`.)
- `bdp alias unset <name>` — remove the binding (`DELETE /sys/aliases/<name>`); the target is untouched.
- `bdp alias show <name>` — read the alias record (`GET /sys/aliases/<name>`): its `target` and
  repoint history. Succeeds iff `<name>` is a bound alias, so it doubles as the is-an-alias
  check. (To follow the alias to its target resource, use an ordinary `bdp show <name>` — the
  overlay resolves it transparently.)
- `bdp alias list [<target>]` — the reverse lookup: with `<target>`, the names that point at it
  (`list /sys/aliases` filtered on `target`); with no argument, every alias in the scope.

> **Every one of these is GATED on the advertised `aliases` capability**, checked before anything
> is sent, and the gate is the substance of the subcommand rather than ceremony. [core.lumen] is
> explicit that aliases "are present only when the scope advertises the `aliases` capability" — and
> that "no alias-specific operation exists", which is why these are five wrappers and not a
> primitive.
>
> What the gate protects against, measured against a live `fs`-backed scope advertising no
> `aliases` **before the service-side guard below landed**: `PUT /sys/aliases/x` answered **200**
> and stored a resource with `type: "alias"` and a `target`, while `GET /x` answered **404**. The
> binding looked perfect and resolved nothing. An operator reaching for a bare `put` — the obvious
> move with no `alias` subcommand — got exactly that. A refusal is strictly better than an inert
> binding, so an ungated `alias` would be worse than none. The client gate and the service now
> agree, but they are independent: the gate still earns its place against an older service.
>
> **That `200` is now a refusal, and the rule behind it is narrower than "aliases are special".**
> Reserved first segments (`sys`, `bdp`) refuse every write by DEFAULT — Donna's ruling of
> 2026-12-01: creating a resource directly under `sys` must fail, and since an intrinsic *may*
> define writes on its own or a subordinate id but is unlikely to, refusal is the default rather
> than the exception. The check is segment-bounded, so `system/x` stays an ordinary writable id.
>
> The one carve-out is **`put` and `delete`, at a binding under `sys/aliases/`, on a scope that
> advertises `aliases`** — no other verb and no other path. That is exactly the set
> [core.lumen#Alias] sanctions: `put` binds or repoints, `delete` removes, `get` reads, `list` over
> `sys/aliases` filtered on `target` enumerates. `create` is **not** an alias verb, and `patch`
> appears only in the OVERLAY rule — a patch on an alias *name* acts on the *target*, because "the
> binding itself is addressed directly at `sys/aliases/{name}`, never through the overlay". The
> narrowing is load-bearing rather than tidy: with the verb check disabled, a `create` proposing
> `sys/aliases/byCreate` answered **201**.
>
> **This was a design gap, not a conformance defect**, and an earlier draft of this note had it
> the other way round. core.lumen is *silent* on write semantics under a reserved prefix, so there
> was no spec'd wire for an implementation to diverge from; it needed a ruling, and got one.
> (bdp#504 filed it with the class deliberately left open, which was the right call.)
>
> **Not yet implemented:** the `bdp alias <name> <target>` git-style precedence shorthand (use the
> explicit `set`), and the reverse-lookup filter's comparison, which is unsettled — core says the
> match is `target` "against the canonical id string" while the stored member is a `ref` object,
> and no scope advertising `aliases` exists to settle which. The reference client builds the
> string form and labels it unexercised.

## 9. The service-side CLI — `bdpd serve`

> **First-cut shape, for design** (replaces the ad-hoc `bdp-issue-serve`). The service side
> gets its own binary so the client (`bdp`) stays purely a client.

> **Open: the reference client currently serves too.** `bdp serve --bind <addr>` exists in the
> Rust client, because one trait behind two front ends is the claim that implementation
> demonstrates, and it is what the fleet serves with today. Whether that moves to a separate
> binary per this section, or `bdp serve` stays, is undecided — recorded as a question rather
> than settled by whichever shipped first.

A single service binary (`bdpd`, name TBD) runs a backend behind the BDP HTTP surface:

```
bdpd serve --backend <inmem|postgres|fs> [--port <p>] [--scope <name|uri>] [--default-type <path>] [--no-default-type]
```

- One uniform `serve` verb (shaped after `bd serve`); the backend is selected, not a distinct
  binary per backend (aggregator). `--scope` names/identifies the served scope; `--default-type`
  sets the deployment create-default (a scope fact, never a pack hint).
- Prints its listening address; the client points `--scope`/`bdp connect` at it.

## 10. Errors, exit status, Outcome rendering

- A primitive returns its value or **faults** with an RFC 9457 `Problem` (the non-2xx body).
- A `call` returns an `Outcome`, internally `kind`-tagged: `success` (200) · `failure` (409,
  a declared domain `E`) · `fault` (the Problem's status) · `canceled` (202-settled async).
- Exit status: `0` ok · `3` capability-not-supported (501) · `4` a 4xx (not-found, conflict,
  domain failure) · `5` other. The Problem/Outcome body is always emitted.
- **The `Outcome` kinds mapped onto those statuses**, which the list above left implicit:
  `success` → `0` · `failure` → `4` (it IS the "domain failure" that row names) ·
  `fault` → the Problem's own status, by the same mapping a pre-dispatch Problem takes, so one
  Problem gets one exit status whichever side of dispatch raised it · `canceled` → `0`. Canceled
  is a SETTLED fate the caller asked for, not a breakage; exiting non-zero on it would make
  cancellation indistinguishable from failure to a script.
- A **usage error** exits `1`. This includes an unknown command or flag, a missing required
  argument, an extra argument, or an invalid flag value (such as a malformed `--arg` or an
  unknown `--mode`). The same rule applies whether the parser or the command rejects the
  invocation. The command does not dispatch the requested operation or emit a Problem.
- Other local failures, such as an unterminated import stream, and transport failures, such
  as an unreachable server, exit `5`.

---

### Open / deferred (tracked for the review)

- `--output-mode`: the `text` table/property view is specified (§5.1); the `jsonl`/`ids`
  modes, the `cli.summary` table-column hint, and stdin/`--file` input are the next pass.
- `pack install`/`uninstall` lifecycle capability.
- `rel<F, T>` endpoints: **`source`/`target`** (resolved — bd's dep output is
  `issue_id`/`depends_on_id`, and `from`/`to` is inverse-oriented).
- The alias registry mechanism (how names bind/resolve) — confirm in the addressing design.
- §5 shaping rule 2 (computed-field hiding) — blocked until a scope serves `TypeDef`s with
  `computed` markers; see the note in §5.
- `ListCaps.sort` has **no carrier on the wire**, so there is no `--sort` flag to add and none is
  missing. The field is in `ListCaps`' required set and documented "Whether server-side sort is
  offered", but no operation in [core.lumen] or the generated OpenAPI declares a `sort` parameter
  (measured at `e4c687ef`: `sort` occurs exactly twice in each file, both times in that one
  schema), and nothing carries it implicitly — `ConditionKind` is eight predicates, and every
  `order` in core is stream/commit order in export/import. A deployed scope advertises
  `"sort": true` today. Tracked for 0.2.4 as a wire fix; **not** a CLI gap, and a flag added here
  would have nothing to send. Sorting also interacts with cursor paging, since `after`-continuation
  is only defined relative to an ordering, so the carrier is an ordering model and not one
  parameter.
- `alias` precedence sugar and the reverse-lookup filter comparison (§8).
- §9's client/service split — `bdp serve` exists today; see the note in §9.
- Backend-discovery cleanups this doc assumes: drop the legacy top-level `operations` list
  (the `packs[].operations` are authoritative), filter `apply` out of wire caps, emit the
  dependency types, disambiguate the type-level `edges` field from the `dep edges` op.

---

## Appendix A — beads 1.3.4 v0 HTTP protocol parity

**Why this exists.** The end goal is `bd connect` speaking BDP alongside the `bdp` client, so
**every operation in beads 1.3's v0 HTTP protocol must be expressible over BDP** without losing a
1.3.* capability. This appendix is the durable registry of that audit: the v0 operation checklist,
each operation's BDP home, and every misalignment found. New `bdp` flags MAY be added; existing
1.3.* behaviour MUST keep working.

**Pinned surfaces (audit coordinate).**
- Compatibility floor: `donnabox/beads` tag `v1.3.4` (`a60c4c3a`); v0 protocol = `internal/httpapi/routes.go` + `engdocs/design/bd-serve-v0.md` + the `cmd/bd/*_proxied_server.go` handlers.
- BDP spec: `gastownhall/bdp@6e3de3dd`, `core.lumen` blob `bde5c748` (13 primitives); stdlib `stdlib.lumen`; issue pack `issue.lumen`.
- BDP CLI impl: `bdp-cleanroom-v023@61121f9` (`crates/bdp-cli`).
- Audit order (Donna, 2026-12-02): **primitives → stdlib → issue.lumen.**

**Sidebar convention.** Where a misalignment attaches to a specific place in this doc, a
recognizable inline marker is left there: a block-quote beginning `> ⚠ PARITY[A-NNN]:` naming the
registry id below, so the collected view (this appendix) and the co-located view stay linked.

**Status legend.** `unaudited` = not yet checked · `ok` = covered, verified · `gap` = a logged
misalignment (see registry) · `watch` = suspected gap, not yet confirmed. The "BDP home" column is
a **hypothesis/roadmap until its phase audit**, not a verified claim.

**Sweep status (2026-12-01): all three phases complete — every v0 operation audited.** The beads 1.3.4
v0 HTTP surface maps onto BDP core primitives + stdlib + issue.lumen + ops.lumen with **four open gaps**,
none a hard `bd connect` blocker except where noted:
- **A-001** (degrades) — core `list` has no sort; sort via stdlib `query.sort`; the keyset ordering model
  is #498 (wire → Lydia).
- **A-002** (degrades) — `issues:delete` batch → stdlib `batch`; cascade/dryRun = #515 (I own).
- **A-006** (BLOCKS) — `closeIssue` cannot express `not_closable` (open-children refusal) + no force
  override (I own: extend issue.lumen).
- **A-007** (BLOCKS + ruling) — `addDependency` upserts a duplicate; beads refuses (`dependency_exists`)
  → needs a Donna ruling; `would-cycle` lacks structured context (I own the enrichment).

**A-003 / A-004 / A-005 resolved:** CAS conflict codes ride the issue.lumen ops' typed `Result<_,XError>`;
dependency reads + cycle detection exist (`graph`, `listDependencyCycles`, `getDependencyTree`); `getStats`
exists. issue.lumen already covers ~90% of the beads issue surface; config.* lives in ops.lumen. The only
WIRE gap for Lydia is #498 (A-001). The rest is issue.lumen/CLI work I own, plus one ruling (A-007).

### A.1 v0 operation checklist (38 operations)

| v0 operation | HTTP | cap token | BDP home (hypothesis) | phase | status |
|---|---|---|---|---|---|
| issues.get | GET /issues/{id} | issues.get | primitive `get` | primitives | ok |
| issues.list | GET /issues | issues.list | primitive `list` (no sort carrier) | primitives | **gap A-001** |
| issues.query | GET /issues:query | issues.query | stdlib `query` (bool/traversal + `sort` + select) | stdlib | ok |
| issues.count | GET /issues:count | issues.count | stdlib `count` (scalar; faceted `stats`=A-005) | stdlib | ok |
| issues.related | GET /issues/{id}/related | issues.related | issue.lumen `listRelatedIssues` (dep list) | issue | ok |
| comments.list | GET /issues/{id}/comments | — | `addComment`→`IssueComment` annotation; read via core `list`/`query` | issue | ok |
| issues.create | POST /issues | issues.create | primitive `create` (fields=issue.lumen; batch→stdlib) | primitives | ok |
| issues.update | PATCH /issues/{id} | issues.update | primitive `patch`; CAS via `precondition` (compare/has/missing) | primitives | ok (see A-003) |
| issues.delete | POST /issues:delete | issues.delete | primitive `delete`; batch→stdlib; cascade/dryRun=#515 | primitives | **note A-002** |
| issues.claim | POST /issues/{id}:claim | issues.claim | issue.lumen `claimIssue` → `ClaimError`(already-claimed\|closed) | issue | ok |
| issues.release | POST /issues/{id}:release | issues.release | issue.lumen `releaseIssue` (+`ifAssignee`) → `ReleaseError` | issue | ok |
| issues.close | POST /issues/{id}:close | issues.close | issue.lumen `closeIssue` → `CloseError` | issue | **gap A-006** |
| issues.reopen | POST /issues/{id}:reopen | issues.reopen | issue.lumen `reopenIssue` → `ReopenError`(not-closed) | issue | ok |
| issues.casMetadata | POST /issues/{id}:casMetadata | — | issue.lumen `compareAndSetMetadata` → `CasError` | issue | ok |
| issues.claimNext | POST /issues:claimNext | — | issue.lumen `claimNextIssue` → `ClaimNextError`(none-ready) | issue | ok |
| issues.sweep | POST /issues:sweep | issues.sweep | issue.lumen `sweepIssues`(tier, dryRun) | issue | ok |
| issues.batchCreate | POST /issues:batchCreate | — | stdlib `batch(atomic:false)` — best-effort matches beads | stdlib | ok |
| issues.batchApply | POST /issues:batchApply | — | stdlib `batch` of `patch` (CAS per item) | stdlib | ok |
| issues.batchClose | POST /issues:batchClose | — | stdlib `batch` (best-effort; survivors commit) | stdlib | ok |
| dependencies.list | GET /dependencies | dependencies.list | issue.lumen `listDependencies` (dep edges) | issue | ok |
| dependencies.count | GET /dependencies:count | dependencies.count | issue.lumen `countDependencyEdges` | issue | ok |
| dependencies.blocking | GET /dependencies/blocking | dependencies.blocking | issue.lumen `listBlockingAnnotations` / `graph` | issue | ok |
| dependencies.cycles | GET /dependencies/cycles | dependencies.cycles | stdlib `graph` (cycle-closing edges emitted); add-time enforce=A-004 | stdlib | ok (read) |
| dependencies.tree | GET /dependencies/tree | dependencies.tree | stdlib `graph` (roots/edgeTypes/direction/depth) | stdlib | ok |
| dependencies.add | POST /dependencies:add | dependencies.add | issue.lumen `addDependency` → `DepAddError`(would-cycle) | issue | **gap A-007** |
| dependencies.remove | POST /dependencies:remove | dependencies.remove | issue.lumen `removeDependency` (by source,target,type) | issue | ok |
| ready.list | GET /ready | ready.list | issue.lumen `listReadyWork` | issue | ok |
| ready.count | GET /ready:count | ready.count | issue.lumen `countReadyWork` | issue | ok |
| stats.get | GET /stats | stats.get | issue.lumen `getStats` → `Resource` (faceted body) | issue | ok (A-005) |
| context | GET /context | — | issue.lumen `getContext` | issue | ok |
| config.list | GET /config | config.list | ops.lumen `listConfig(prefix?)` (`config list`) | ops | ok |
| config.get | GET /config/{key} | config.get | ops.lumen `getConfig(key)` (`config get`) | ops | ok |
| config.set | PUT /config/{key} | config.set | ops.lumen `setConfig` → `config-key-protected` on reserved ns | ops | ok |
| config.unset | DELETE /config/{key} | config.unset | ops.lumen `unsetConfig(key)` → `Rev` (`config unset`) | ops | ok |
| memories.list | GET /memories | memories.list | memory.lumen: core `list` / `memories` over `Memory` | memory | ok (doc B-102) |
| memories.get | GET /memories/{key} | memories.get | memory.lumen: core `get` / `recall` / `show` over `Memory` | memory | ok (doc B-102) |
| memories.remember | POST /memories | memories.remember | memory.lumen `remember` command (upsert) | memory | ok (doc B-102) |
| memories.forget | DELETE /memories/{key} | memories.forget | memory.lumen `forget` command (= `delete`, idempotent) | memory | ok (doc B-102) |
| events.list | GET /events | events.list | primitive `changes` (JSON Lines) | primitives | direct read |
| events.watch | GET /events:watch | events.watch | primitive `changes` (SSE) | primitives | direct read |

### A.2 misalignment registry

**Resolution principle (Donna, 2026-12-02).** Issue-specific semantics that don't generalize become
**operations in issue.lumen** (invoked via the `call` primitive — a pack change, *not* a frozen-core-wire
change), which is the established pattern and the default disposition for issue-workflow gaps. The core
wire is frozen at 0.2.3-rc1; a genuine core-wire gap is rare and goes to Lydia for combined
conformance-coverage-in-one-PR. New issue.lumen operations are authored under Donna's grant and landed
through Lydia's `specs/src` combined-PR process. **`bdp-cli.md` itself is exempt from conformance
tests for now (Donna, 2026-12-02)** — we iterate freely on it to shape the spec, and the conformance
piece is built once the spec is good; only core wire + `specs/src` changes carry the coverage gate.

_One entry per confirmed misalignment, keyed `A-NNN`; `watch` rows above become entries here once a
phase audit confirms them. Severity: **blocks** (no BDP expression of a 1.3.* operation) ·
**degrades** (expressible but loses semantics/ergonomics) · **cosmetic**. Disposition: fix-in-cli ·
**new/extended issue.lumen op** (default for issue-specific) · stdlib op · wire-gap→Lydia (core, rare) ·
needs-ruling._

**A-001 — `list` has no sort / ordering carrier.** _Axis 2 (wire). Severity: degrades. Disposition:
wire-gap→Lydia (= gastownhall/bdp#498, the ordering model)._ beads 1.3.4 `GET /v0/beads/issues` pages
with an order-tagged keyset cursor and accepts `sort=created|priority` (both proven-total keys; a cursor
replayed under a different `sort` is refused `invalid_cursor`). BDP `list` is `page`-only with an opaque
`after` cursor and **no `sort` parameter on the wire** — `ListCaps.sort` is advertised but nothing carries
it (measured; #498), and `after`-continuation is defined only relative to an ordering. So `bd connect` over
BDP cannot offer sorted paging nor the keyset guarantees on `created`/`priority`. The fix is an ordering
model (cursor order-tag + the two total keys), not one flag — already filed as #498 for 0.2.4. **Not a
`bd connect` blocker** (list still works in default order; a client can sort a page), but a real capability
loss. Sidebar at §Open/deferred `ListCaps.sort`.
> _Refinement (stdlib pass, 2026-12-01):_ the sort **capability** is not wholly absent — stdlib `query`
> carries `sort?: [Sort]` (`Sort = { field: FieldPath, order: "asc"|"desc" }`), so a beads-class scope
> that offers `query` CAN order by `["createdAt"]` / `["body","priority"]`. So the residual gap narrows
> to two points, both #498's subject: (1) core `list` — the mandatory floor beads' DEFAULT list endpoint
> maps to — still has no sort, so sort requires the scope to offer the optional `query`; and (2) the
> **ordering/pagination model** is unspecified — whether `query`/`list`'s opaque `after` cursor is
> order-tagged so resume is keyset-stable and a cross-`sort` cursor replay faults (beads' `invalid_cursor`
> guarantee). Severity holds at _degrades_; the capability loss is narrower than first logged.

**A-002 — `issues.delete` is a batch/collection custom method; BDP `delete` is per-id.** _Axis 3 (CLI
shape). Severity: degrades (ergonomic). Disposition: stdlib `batch` + CLI facade._ beads 1.3.4
`POST /v0/beads/issues:delete` deletes many ids in one call (`bd delete <id...>`, `--from-file`); BDP
`delete` is single-id. Multi-id delete maps to stdlib `deleteMany`, one call for all the ids; the CLI never
fans it out to one `delete` per id, and refuses the multi-id form on a scope without `deleteMany`. Cascade/dry-run parity (`bd delete --cascade/--dry-run`) is separately
covered by the in-flight #515 delete-referential-integrity change. Resolved at stdlib/CLI level, not a core
gap. _(Revisit in the stdlib phase.)_

**A-003 — precondition failure is `precondition-failed` (412); beads v0 returns typed 409 conflict
codes.** _Axis 3 (CLI / error fidelity). Severity: degrades (error fidelity, not capability). Disposition:
issue.lumen compound op._ The CAS **mechanism** is present and complete: `patch` + `?precondition=<Filter>`
with the `listCondition` grammar (`compare` eq/ne/…, `has`, `missing`) over the `body`/`metadata` roots
covers every beads conditional update — `if-status` (`compare body.status eq`), `if-assignee`
(`compare body.assignee eq`), **claim-if-unassigned** (`missing body.assignee` — an explicit absence
predicate, so no absence-is-not-a-guard trap), and `casMetadata` (`compare metadata.<k> eq`). What does
**not** carry across is the fault: BDP faults a single `precondition-failed` (412), whereas beads v0's
custom methods (`:claim`, `:close`) return typed **409** conflict codes (`already_claimed`, `not_closable`,
`dependency_cycle`, …) as RFC 9457 problem+json — the codes `bd` clients match on. The issue.lumen
`claim`/`close` operations (issue phase, authored on `call`) own the translation: evaluate the
precondition, and on 412 emit the beads-specific 409 conflict code so `bd connect` surfaces what clients
expect. Not a core-wire gap. _(Revisit in the issue phase — it drives the shape of the `claim`/`close`
issue.lumen ops.)_

**A-004 — dependency-cycle ENFORCEMENT (add-time `dependency_cycle` 409) has no stdlib home; it is
issue.lumen.** _Axis 3 (semantics). Severity: ok for reads, degrades for the write guard. Disposition:
issue.lumen rel-create op._ The dependency READS all map to stdlib `graph`: `dependencies.tree` →
`graph(roots, edgeTypes, direction, depth)`; `dependencies.cycles` → `graph` emits every cycle-closing
edge (BFS visits each node once, terminates on cycles, and "a cycle-closing edge is still emitted"), so a
client detects cycles from the `Subgraph`; `blocking`/`blocked-by` → `graph` with `direction` in/out over
the blocks rel. What stdlib does NOT provide is the WRITE-TIME guard: beads rejects adding a dependency
that would create a cycle with a typed `409 dependency_cycle`. That enforcement belongs to the issue.lumen
`dependencies.add` op (a rel-create authored on `call`) — it runs the cycle check before committing the
edge and faults the beads conflict code. Not a core/stdlib gap; an issue-pack op responsibility.
_(Issue phase.)_

**A-005 — faceted `stats` has no single-call stdlib aggregate; `count` is scalar.** _Axis 3 (ergonomic).
Severity: degrades (works via N calls). Disposition: issue.lumen `stats` op (or N `count` calls)._ stdlib
`count(scope, where)` returns a single `integer` — no GROUP BY / faceting. beads `stats` (`GET /stats`)
returns grouped counts (open/closed/in-progress by status, counts by priority). Two routes: issue the
scalar `count` once per facet value (correct, but N round-trips), or author an issue.lumen `stats` op on
`call` that computes the faceted reduction service-side and returns the breakdown beads clients expect.
The latter is the clean parity path (Donna authorized authoring issue.lumen ops). Not a core-wire gap.
_(Issue phase — pairs with `ready.count` and `context`.)_
> **RESOLVED (issue pass, 2026-12-01):** issue.lumen already defines `getStats() -> Resource` — the
> faceted breakdown rides in the returned `Resource`'s body. The op exists; nothing to author. A-005 closed.
> _(A-004 likewise: issue.lumen has a dedicated `listDependencyCycles() -> [[rep<Issue>]]` returning cycle
> PATHS, plus `getDependencyTree`/`listDependencies`/`countDependencyEdges`; the cycle-enforcement home is
> `addDependency`'s `DepAddError` — see A-007 for its thin context.)_

**A-006 — `closeIssue` cannot express beads' `not_closable` (open-children / live-blocker refusal) and
has no force override.** _Axis 3 (semantics + CLI). Severity: BLOCKS (a real beads refusal `bd connect`
cannot reproduce). Disposition: extend issue.lumen `closeIssue` + `CloseError`._ beads `:close` enforces a
close policy: an issue with OPEN CHILDREN is refused with a `409 not_closable` carrying the open-children
count (`CloseOpenChildrenError{OpenChildren}` in `internal/httpapi/close.go`), overridable by a force /
cascade option (`force_close_policy`, `include_dependents`). issue.lumen's `CloseError = "already-closed"`
has only the already-closed arm — no not-closable arm, no count member — and `closeIssue(issue,
closeReason?)` has no `force`/`cascade` parameter. So `bd connect` over BDP would close an issue beads
would refuse, or could not surface WHY beads refused. **Fix (I own it — Donna authorized issue.lumen
ops):** add a `not-closable` arm to `CloseError` carrying the open-child count, and a `force?: bool`
(and/or `includeDependents?: bool`) parameter to `closeIssue`. Design in this appendix; land in issue.lumen
coordinated with Lydia (single-writer on specs/src). _(Issue phase — authored, pending.)_

**A-007 — `addDependency` UPSERTS a duplicate; beads REFUSES it (`dependency_exists`). Plus `would-cycle`
carries no structured context.** _Axis 3 (semantics). Severity: BLOCKS (behavioural divergence) — NEEDS
A RULING. Disposition: Donna ruling + extend issue.lumen `DepAddError`._ Two sub-findings:
> (a) **Re-add semantics diverge — a ruling, not just an op edit.** issue.lumen `addDependency` states a
> same-key re-add "is the upsert that `unique` already implies" → silent success. beads REFUSES a duplicate
> edge with `409 dependency_exists` (verified: "a pair carrying another type is `dependency_exists` with
> both types", `internal/httpapi/dependency_edit_test.go`). A `bd` client that relies on the refusal to
> detect "already linked" gets a false success over BDP. Which behaviour is canonical is Donna's call
> ([[fix-direction-needs-the-ruling]]); flag to Lydia → Donna. If beads wins, add a `already-exists` arm to
> `DepAddError` and drop the silent upsert.
> (b) **Thin cycle context.** beads' cycle refusal 409 carries `issue_id`, `blocker_id`,
> `blocker_is_ancestor`; `DepAddError = "would-cycle"` is a bare tag with no members. Enrich the arm to
> carry those (so `bd connect` can render the ancestor case). _Note: beads v0 REJECTS `skip_cycle_check` as
> an unknown parameter, so there is NO skip-cycle-flag gap — the check is always enforced._
_(Issue phase — (a) blocked on a ruling; (b) authored, pending.)_

### A.3 Proposed issue.lumen deltas (A-006, A-007) — design ready, landing blocked

These are the concrete changes to `specs/src/packs/issue/issue.lumen` for the two issue-phase gaps. Design
here (my file); **the landing is in Lydia's single-writer domain** — hold until she confirms she is not
mid-edit, then propose on a branch for her review. A-007(a) is additionally blocked on Donna's ruling.

**A-006 — `closeIssue` + `CloseError`.** Add the open-children refusal and a force override:
```
command closeIssue(
    issue:           ref<Issue>,
    closeReason?:    text,
    force?:          bool = false,   // override the open-children/live-blocker policy (beads force_close_policy)
    includeDependents?: bool = false // close dependents too (beads include_dependents)
  ) -> Result<rep<Issue>, CloseError>
// CloseError gains a not-closable arm that must CARRY the open-child count (see the error-model note).
```

**A-007(b) — `DepAddError`.** If A-007(a) rules "refuse", add `already-exists`; enrich `would-cycle` with
the blocker context (`blocker_is_ancestor`, the two ids) beads' 409 carries.

**Cross-cutting error-model question for Lydia (the real design point under both).** issue.lumen's typed
errors are **bare string unions** (`CloseError = "already-closed"`, `DepAddError = "would-cycle"`, …). But
beads' 409s carry **structured extension members** — the open-child COUNT on `not_closable`, both dep TYPES
and `blocker_is_ancestor` on the dependency conflicts. A bare string arm cannot carry them. Two ways to
close this, and it is a MODEL decision, not a per-op one:
- **(i) Promote the error arms to structured DUs** — e.g. `CloseError = union { alreadyClosed {}, notClosable { openChildren: integer } }` — so the context rides the typed `Result`'s `E`.
- **(ii) Keep bare-string arms and define a problem-EXTENSION convention** — the `call` fault's problem+json
  carries the members, mirroring how beads' RFC 9457 bodies do, and the string arm stays a discriminator.
(i) keeps the typing end-to-end but touches every structured error; (ii) is lighter but splits an error's
identity (the arm) from its data (the extension). This affects `ClaimError`/`ReleaseError`/`CasError` too
wherever beads attaches context. Recommend (i) for the arms beads enriches, (ii) for the rest — but it is
Lydia's model to set. _(Flagged in the sweep-complete message to Lydia; A-003's 412→409 translation rides
whichever convention wins.)_

_End of Appendix A._

---

## Appendix B — Trifecta convergence (`bd` 1.3.* ↔ `bdp-cli.md` ↔ `*.lumen`)

**Why this exists.** Appendix A audited ONE direction — can BDP *express* every beads 1.3.* v0
operation. Convergence is broader: the three surfaces that describe the same system must agree.
This appendix is the durable, complete registry of where they do and do not.

1. **`bd` 1.3.* v0 HTTP** — the compatibility floor (38 operations; Appendix A).
2. **`*.lumen`** — the normative pack specs: `core` (13 primitives) + `stdlib` + `issue` + `memory` + `ops`.
3. **`bdp-cli.md`** — this document, the CLI surface.

Three axes of coherence: **(α)** every `bd` v0 op expressible over BDP — Appendix A, *done*;
**(β)** every `*.lumen` operation *documented* in `bdp-cli.md`; **(γ)** every `bd` CLI flag
covered by a pack `cli` hint (§6 EXACT-correspondence). Appendix A settled α. **This appendix
settles β and γ** — and β is where the newly-found disconnects live. Note the surfaces are not
equal sets: `*.lumen` is a SUPERSET of `bd` v0 (BDP adds `search` / `graph` / `similar` / `lint` /
`stale` / `kv`, the alias registry, the memory relationship ops, and the admin ops), so for those
extras "coherence" means *documenting* them, not beads-parity.

**Audit coordinate.** `gastownhall/bdp@6e3de3dd`; blobs `core bde5c748` · `stdlib be52af11` ·
`issue 55517df3` · `memory 1c55d200` · `ops 1a8d7f3e`. Floor: `donnabox/beads@a60c4c3a` (v1.3.4).
`bdp-cli.md` is conformance-exempt (Donna, 2026-12-02); only core-wire + `specs/src` carry the gate.

> **Triage is deferred (Donna, 2026-12-02).** Wire-change candidates are flagged (§B.4) but NOT
> assigned to 0.2.3-vs-0.2.4 — that call waits until the whole list is in view. The core wire is
> frozen at 0.2.3-rc1; a pack op authored on the `call` primitive is NOT a wire change.

### B.1 Convergence verdict (the headline)

The three surfaces are **coherent on the core data plane** and diverge in three bounded clusters:

- **Core primitives** (`get`/`list`/`create`/`put`/`patch`/`delete`/`revisions`/`changes`/`call`/`export`/`import`)
  — fully coherent across all three. `bd`'s point / collection / event ops map 1:1 (Appendix A);
  `core.lumen` is the source; `bdp-cli.md §3` documents the route table. The only blemish is
  ordering (A-001).
- **Cluster 1 — four known product gaps** (Appendix A, unchanged): **A-001** sort/ordering (wire,
  #498, 0.2.4) · **A-002** multi-id/cascade delete (wire, #515, in-flight) · **A-006** `closeIssue`
  not-closable + force (issue.lumen pack op) · **A-007** dep re-add refuse + cycle context
  (issue.lumen pack op + one ruling).
- **Cluster 2 — three `bdp-cli.md` documentation gaps** (the β axis, NEW): the **stdlib**,
  **memory** and **ops** command surfaces exist in `*.lumen` with `cli` hints and render
  *generically* via §6's discovery-driven mechanism, but `bdp-cli.md` never *documents* them. A
  reader cannot see from this document that `bd query` / `bd memory remember` / `bd config set`
  exist, and the A/B-with-`bd` comparison (§6) cannot be drawn. **B-101 / B-102 / B-103.**
- **Cluster 3 — one error-model decision** (B-104): typed `Result<_,E>` arms are bare strings;
  beads' 409s carry structured members. A model call for Lydia (DU-vs-string).

**The load-bearing finding for triage: almost nothing here is a core-wire change.** Of every
divergence across all three surfaces, exactly **two** touch the frozen core wire — **#498**
(sort/ordering model) and **#515** (delete referential-integrity / cascade) — and both are already
filed / in-flight. Everything else is either a **pack operation** authored on the `call` primitive
(A-006, A-007, and the stdlib / memory / ops ops themselves) or a **`bdp-cli.md` documentation**
pass (B-101 / B-102 / B-103). So "make all three coherent" is overwhelmingly pack-authoring +
doc-writing, not wire surgery. (§B.4.)

### B.2 Surface convergence matrix

| capability | `bd` 1.3.* v0 | `*.lumen` home | `bdp-cli.md` | convergence |
|---|---|---|---|---|
| point read | `issues.get` | core `get` | §3 `show` ✓ | **coherent** |
| point write | `issues.create` / `.update` | core `create` / `patch`; `put` | §3 ✓ + §6 ✓ | **coherent** |
| collection read | `issues.list` | core `list` | §3 `list` ✓ | coherent **except sort** (A-001) |
| rich query | `issues.query` | stdlib `query` (+`sort`,`select`) | §5 names `query`; **no command section** | **B-101** (doc) |
| count | `issues.count` | stdlib `count` | undocumented | **B-101** (doc) |
| faceted stats | `stats.get` | issue `getStats → Resource` | §6 generic | coherent (A-005 closed) |
| text search | — (not v0 HTTP) | stdlib `search` | undocumented | **B-101** (doc; BDP-native extra) |
| dedup / lint / stale | — (bd CLI-only) | stdlib `duplicates`/`similar`/`lint`/`stale` | undocumented | **B-101** (doc; BDP-native extra) |
| kv side-store | — | stdlib `KvEntry` (generic `get`/`put`/`list`/`delete`) | undocumented | **B-101** (doc) |
| delete | `issues.delete` (batch) | core `delete`; stdlib `deleteResource` | §3 single ✓; **multi/cascade undocumented** | **A-002** + **B-101** |
| issue workflow | `:claim`/`:release`/`:close`/`:reopen`/`:casMetadata`/`:claimNext`/`:sweep` | issue `claimIssue`/`releaseIssue`/`closeIssue`/… | §6 generic; `bdp claim` named | coherent **except close** (A-006) |
| dependencies | `:add`/`:remove`/`.list`/`.count`/`.tree`/`.cycles`/`.blocking` | issue `addDependency`/… + stdlib `graph` | §6 edge sugar; **`graph` undocumented** | **A-007** + **B-101** |
| ready work / context | `ready.list`/`.count`, `context` | issue `listReadyWork`/`countReadyWork`/`getContext` | §6 generic | **coherent** |
| config | `config.get`/`.set`/`.list`/`.unset` | ops `getConfig`/`setConfig`/`listConfig`/`unsetConfig` | §9 is `bdpd serve` only; **client cmds undocumented** | **B-103** (doc) |
| admin | — (bd `compact`/`gc`/`purge`, non-v0) | ops `maintain`/`purge`/`recompute`/`health` | undocumented | **B-103** (doc; BDP-native extra) |
| memory | `memories.list`/`.get`/`.remember`/`.forget` | memory `memories`/`recall`/`remember`/`forget` (+ 5 rel ops) | **absent** | **B-102** (doc) |
| events / changefeed | `events.list`/`.watch` | core `changes` (JSON Lines or SSE) | §3 `changes` | direct read |
| aliases | — (not v0 HTTP) | `core.lumen#Alias` (`put`/`delete`/`get`/`list`) | §8 ✓ (+`create` now) | **coherent** (Reading 1) |

### B.3 Divergence registry (continues Appendix A's `A-NNN` with `B-NNN`)

_Cluster-1 gaps keep their `A-NNN` ids (Appendix A). The β/model gaps below are new. Disposition
vocabulary as A.2._

**B-101 — the stdlib command surface is undocumented in `bdp-cli.md`.** _Axis β (doc). Severity:
degrades (discoverability + A/B parity), NOT behaviour. Disposition: fix-in-cli (new doc section)._
`stdlib.lumen` declares `query` / `search` / `graph` / `batch` / `count` / `getMany` / `deleteResource`
/ `stale` / `duplicates` / `similar` / `lint` + the `KvEntry` type, each with `cli.mount:"/"` and a
`cli.name` so the aggregate tree renders `bd query` / `bd search` / `bd graph` / `bd count` / … and
the **arity-dispatch** rule (`bd get` / `bd delete` route a SINGLE id to the core primitive and
MULTIPLE ids to `getMany` / `deleteResource`; `stdlib.lumen` L438–442). §6's discovery-driven
rendering COVERS this behaviourally, but `bdp-cli.md` has no stdlib section, so the surface is
invisible to a reader and un-A/B-able against `bd`. _Fix (I own): add a §"Standard-library
commands" enumerating the stdlib verbs, their flags/positionals (from the `cli` hints), and the
arity-dispatch. Post-triage authoring pass._

**B-102 — the memory command surface is absent from `bdp-cli.md`; and A.1 mis-marked `memories.*`
"deferred".** _Axis β (doc) + an Appendix-A correction. Severity: degrades (doc). Disposition:
fix-in-cli + A.1 corrected in this commit._ `memory.lumen` is landed with a real op surface:
`remember` (upsert), `forget` (= `delete`, idempotent), `recall` (= `get`), `memories` (= `list`),
`show` (= `get`), plus the relationship ops `createReference` / `supersedeMemory` / `createRequires`
/ `createDefines` / `createSubjectTo` and their reads. The beads v0 `memories.list`/`.get`/`.remember`/`.forget`
map onto `list`/`get`/`remember`/`forget` over the `Memory` type — **not deferred**. The A.1 rows
are corrected in this commit (phase `memory`, status `ok (doc B-102)`). `bdp-cli.md` documents none
of it. _Fix (I own): a §"Memory commands" doc section (the canonical `remember`/`forget`/`recall`/`memories`
spellings + the rel ops). (Supersedes the earlier "agent-memory plane held" belief — that hold was
lifted 2026-11-25; memory.lumen HAS ops.)_

**B-103 — the ops/admin client command surface is undocumented; §9 covers only `bdpd serve`.**
_Axis β (doc). Severity: degrades (doc). Disposition: fix-in-cli (new doc section)._ `ops.lumen`
declares the CLIENT-side ops `getConfig` / `listConfig` / `setConfig` / `unsetConfig` (the v0
`config.*` parity set, "ok" in A.1), plus `health` / `maintain` / `purge` / `recompute` (BDP-native
admin, the generalisation of `bd compact`/`gc`/`purge`). These render `bd config get/set/list/unset`,
`bd maintain`, `bd purge`, … via §6 — but `bdp-cli.md §9` only documents the SERVICE binary
(`bdpd serve`), so the client admin surface is undocumented. _Fix (I own): a §"Operational commands"
section (config CRUD + maintain/purge/recompute/health), distinct from §9's service CLI._

**B-104 — typed `Result<_,E>` arms are bare strings; beads' 409s carry structured members.**
_Axis γ + model. Severity: BLOCKS fidelity where beads attaches context. Disposition: model decision
→ Lydia._ This is the cross-cutting design point under A-003 / A-006 / A-007(b) and is restated here
as the registry's single model entry. `CloseError = "already-closed"`, `DepAddError = "would-cycle"`,
`ClaimError`, `CasError`, … are bare-string unions; beads' RFC 9457 409s carry the open-child COUNT,
the two dependency TYPES, `blocker_is_ancestor`, etc. Two closures — (i) promote the enriched arms to
structured DUs; (ii) keep bare strings + a problem-EXTENSION convention on the `call` fault.
Recommend (i) for the arms beads enriches, (ii) for the rest — **Lydia's model to set** (see A.3's
error-model note; #528 stages the issue.lumen half pending it).

**B-105 — `cli.summary` / text-mode column hints not yet carried.** _Axis γ. Severity: cosmetic.
Disposition: fix-in-cli (later pass)._ §5.1's `text` table columns and §5 shaping-rule-2
(computed-field hiding) both wait on discovery serving `TypeDef`s with `computed` / `cli.summary`
markers (§5 sidebar). No new divergence — logged so the trifecta list is complete.

### B.4 Wire-change candidates — 0.2.3-vs-0.2.4 triage

> **Ruled 2026-12-02 (Donna).** **#498 → accepted into 0.2.3** (take the `sort` param). **#519**
> (`rep.type` struct-vs-string, filed since this appendix) **→ flat** — `rep.type` stays a flat
> `PathString`; the fix is prose-only (correct `isType`'s §1319/§1340 wording), **no wire move**.
> **#515 (delete-RI) has since landed** on `gastownhall/bdp` main (merge `b69b5e5d`). So the RC3
> core wire = **rc1-frozen + #515 + #498(sort param)**. NOTE: the external-review wave (#520–#525,
> #504, #499) opened further `area:core` issues after this appendix; none moves the frozen wire
> beyond #498 — their wire-vs-prose split is the pending triage pass, not yet recorded here.

The two divergences below are the only ones that touch the frozen core wire. Everything else in
§B.3 and Cluster-1 is a pack op (authored on `call`) or a `bdp-cli.md` doc pass — **no core-wire
change**.

- **#498 — ordering model (A-001).** Touches core `list` (no `sort` carrier on the wire) + the
  cursor order-tag that makes `after`-resume keyset-stable. Pack `query` already carries `sort?`, so
  the residual is the MANDATORY floor + the pagination model. _**Ruled 0.2.3** (Donna, 2026-12-02):
  take the `sort` param. Core `list` gains the wire carrier (grammar keyed to `ListCaps.sort`);
  bdp-cli.md's `list` surface mirrors it once Lydia shapes it in `specs/src`._
- **#515 — delete referential integrity / cascade (A-002).** Touches core `delete`'s
  inbound-reference-tracking CAPABILITY (advertised) + the stdlib `deleteResource` facade
  (`onIncident` dangle/fail/sever/cascade, `dryRun`).
  _**Landed** on main (merge `b69b5e5d`, 2026-12-02): core `delete` gained `cascade` + `dryRun`,
  now returns `DeleteResult` (superset of `{rev}` with `cascaded[]`), and added the
  `referential-integrity` (409) fault + `DeleteCaps`. The stdlib `deleteResource` facade layers
  over it. RC3's frozen wire includes this._

_Not wire (listed to close the triage): A-006, A-007, B-101, B-102, B-103, B-104 — all pack-op or
doc. The alias Reading-1 (`create` = `put` + `If-None-Match:*`) is wire-NEUTRAL: it reuses the
existing `put`/`create` mechanism, no new primitive ([core.lumen#Alias])._

### B.5 Disposition — what lands when

- **Tonight (my file, conformance-exempt):** this Appendix B; the A.1 `memories.*` correction
  (B-102); the §8 `alias create → put + ifAbsent` mapping (Reading 1, unblocked).
- **Lydia (her `specs/src` domain):** `core.lumen#Alias` Reading-1 prose (confirmed; wire-neutral;
  independent of #515) · issue.lumen A-006/A-007b (#528, after #515) · the B-104 error-model
  convention.
- **Donna (rulings + triage):** A-007(a) re-add refuse-vs-upsert · #498 / #519 / #515 **ruled
  2026-12-02** (§B.4) · the remaining `area:core` backlog (#520–#525, #504, #499) wire-vs-prose
  triage is pending.
- **Next authoring pass (post-triage, I own):** the stdlib / memory / ops command sections in
  `bdp-cli.md` (B-101 / B-102 / B-103), making β coherent.

_End of Appendix B._
