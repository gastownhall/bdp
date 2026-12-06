# extern.cli scrub — vocabulary, divergences, and the three-file edit inventory

Rachel, 2026-12-05. Companion to [`reflection-beadtype.md`](reflection-beadtype.md) (the design of
record). This is the "pull together the edits to the three files" deliverable — the routing packet for
Lydia (core) and Shelly (CLI envelope / gate).

**Scanned:** `specs/src/packs/**` (cli.* usage), `docs/cli-design/bdp-cli.md` §6/§7, and
`specs/src/core/core.lumen @ eb47128b` (BeadSchema 547, TypeRef 567, authority 224/290–291, Bead 270).

---

## 1. The CLI-projection vocabulary today

The projection attributes are a bare **`cli.*`** namespace, written in the **old `///` metadata** form
(the form that is going away — see §2). Usage across the packs:

| attribute | uses | meaning | §7 role |
|---|---|---|---|
| `cli.name` | 73 | rename the verb/command | **rename** |
| `cli.positional` | 44 | param → positional arg N | flag/arg projection (§4) |
| `cli.flag` | 36 | param → `--flag` long name (presentational; property NOT renamed) | flag projection (§4) |
| `cli.alias` | 18 | short alias for a command/flag | flag projection (§4) |
| `cli.mount` | 5 | pack mount point (`"/"`, `"/memory"`) | **re-group / merge** (`/` = merge-to-root) |
| `cli.md` | 3 | help/markdown hint | help text |
| `cli.edge` | 3 | relationship-edge create sugar (`--blocks <ref>` → edge op) | adjacent (edge sugar) |
| `cli.default` | 2 | default value for a flag | flag projection (§4) |
| `cli.hidden` | 1 | hide from the CLI surface | **hide** |
| `cli.create` | 1 | create-command hint | create projection |

**Verdict:** the §7 override set we locked (rename / re-group / hide / promote + per-param flag
projection) **already exists** as `cli.name` / `cli.mount` / `cli.hidden` / `cli.flag` / `cli.alias` /
`cli.positional` / `cli.default`. The scrub is reconciliation, not green-field.

---

## 2. Namespace decision — `cli.*` → `extern.cli.*`

Two migrations touch these attributes; **both ride the 0.3.0 interface pass, neither happens in this
pass:**

1. **Bucket qualifier.** The canonical home is the **External-projections** bucket, so the projection
   namespace is **`extern.cli.*`** (the former `ffi.bdp.cli.*`). Today the packs use bare `cli.*` with
   no qualifier. The rename `cli.* → extern.cli.*` lands with the `ffi.* → extern.*` rename.
2. **Attribute spelling.** The `///` metadata form is the **old** Lumen syntax and is being retired for
   the YAML attribute form. The `///`→YAML migration is gated behind the literate branches landing, so
   this scrub leaves the `///` lines in place and only specifies the *target vocabulary*.

**Recommendation:** treat `extern.cli.*` as canonical in the spec prose now; migrate the pack
attribute spellings (both qualifier and `///`→YAML) in the interface pass, not here. **Open for
Donna/Lydia:** confirm `extern.cli.*` as the label and the sequencing. (See reflection-beadtype.md
"Still open" #4.)

---

## 3. Divergences — current bdp-cli.md / core vs the locked model

- **D1 — `--authority` is just an `Authority` URL; `PackageRef` is gone.** bdp-cli.md §6 (257–268)
  spells `--authority` as a bare **`PackageRef` (`{id, scope?, rev?}`)**. **`PackageRef` (and
  `PackageDef`) are retired** — the Package bead is deferred to 0.2.4, and the authority URL + binding
  node do its job, so there is no `PackageRef` to carry. `--authority <url>` carries an **`Authority`
  (a URL)** directly — exactly what core already models (core.lumen:224, 290–291 — authority
  caller-supplied or server-resolved from type; default → IANA → ad-hoc; `authority.rev` pins).
  **Edit:** strip the `PackageRef` framing from §6; `--authority <url>` = the Authority URL (the §6
  "Known limit" note about scope/rev is subsumed — `rev` rides the URL). A JSON-object value stays
  refused.
- **D2 — `--kind` is already banned, which is why `--member-type` is right.** §6 (270–275): "There is
  **no `--kind` flag and no `kind` argument** … the subtype selector is `--type` only." That ban is
  about **create / concrete-type selection**. Our **`--member-type`** is a *different* axis — the
  `reflect` filter (type|operation|channel) — so there is no contradiction, and it correctly avoids the
  overloaded `kind`. **Edit:** a one-line note in §7 that `--member-type` is the reflect filter, not a
  `--kind` resurrection.
- **D3 — §7 introspection: `TypeDef` → `BeadType`, `PackageDef`/`PackageRef` gone.** §7 (339–354) makes
  `bd type` / `bd pack` wrappers over `show`/`list` of `TypeDef` / `PackageDef`. **`TypeDef` is replaced
  by the `BeadType` we just defined**; **`PackageDef` / `PackageRef` are gone** (the Package bead is
  deferred to 0.2.4). Members surface via **`bd reflect`** over `BeadType` / `Operation` / `Channel`
  (`PackageMember`). **Edit:** restructure §7 around `bd reflect` (reflection-beadtype.md §6/§7);
  `bd type` stays as sugar over `bd reflect --member-type type`; `bd pack` becomes a thin listing over
  the **binding nodes** (`/sys/packages/<binding>` = authority + version), or defers with the Package
  bead; retire the `TypeDef` / `PackageDef` / `PackageRef` names.
- **D4 — type-name resolution is narrower than §4.** §6 (270–275) resolves `--type` by **last segment
  only**, ambiguous → refused. Locked §4 generalizes: `://`→plain-URL exact · `content/…`→IANA exact ·
  leading `/`→absolute BeadID · else **shortest-unique suffix** (not strictly last-segment). **Edit:**
  promote the resolution rule into a dedicated **§4** with the four branches + `--authority` bypass +
  PascalCase→kebab + type-driven flag parsing.
- **D5 — BeadSchema surgery (core).** core.lumen:547 still carries the pre-reflection union: has
  `Nominal{name,base,refinement?}`, `Record{fields,…}` (field name `fields`, no `access`),
  `Scalar{of}` / `Array{element}` (no constraint facets), and the type-as-value arm is `TypeRef{to}`.
  The in-source TODO (544) literally asks "do we need the `Nominal` arm?" — we answer it. **Edit (core,
  Lydia's lane):** drop `Nominal`; **drop** the type-as-value arm (`TypeRef`/`Type`) — no nominal data
  types to name (`Url`/`DateTime` are `Scalar{format}`); **add `Ref{to?}`** (`ref<T>`; `to` omitted ⇒ `ref<any>`);
  `Record.fields` → **`properties`** + `required` + `access?`; add the fixed constraint facets to
  `Scalar` / `Array`; keep `JsonSchema{text}` as the opaque-passthrough escape.

---

## 4. The three-file edit inventory

### A. `docs/cli-design/bdp-cli.md` — **mine** (§6/§7)
1. **New §4-equivalent "Type-name grammar"** (or fold into §6): the four-branch resolution + the
   `--authority <url> --type <name>` literal-`TypeRef` bypass + PascalCase→kebab lowering + type-driven
   flag parsing keyed on the param's BeadSchema arm (`Ref`/`Type` take the grammar). Supersedes the
   last-segment-only rule (D4).
2. **§6 `--authority`**: strip the retired `PackageRef` framing; `--authority <url>` carries the
   `Authority` URL (D1); keep "a JSON object is refused".
3. **§7 restructure around `bd reflect`** (D3): one `reflect` op; `bd reflect [--member-type
   type|operation|channel] [--authority <url>]`; `type`/`operation`/`channel` subtrees as sugar over
   `--member-type`; `bd type`/`bd pack` kept as sugar; `TypeDef`→`BeadType`; `PackageDef`/`PackageRef`
   retired (`bd pack` → listing over binding nodes, or deferred); note `--member-type` ≠ `--kind` (D2).
   `scope`/`capabilities` unchanged (`bd show sys/capabilities`).
4. Note the projection vocabulary is `extern.cli.*` (canonical), migration deferred (§2).

### B. `specs/src/packs/stdlib/stdlib.lumen` — **mine** (next to the alias ops)
1. The **`reflect`** operation: `reflect(authority?: Authority, memberType?: "type"|"operation"|
   "channel") returns [PackageMember] fails Problem` — pure, safe; rides `call`, no new wire.
2. The **`/sys/packages/<binding>/<name…>`** id-space convention + the binding node
   (`{authority, version}`) + reserved bindings **`-`** (local) and **`content`** (IANA). `reflect` is
   the CLI verb; `packages` is the bead namespace.
3. `typeof` / `istype` parked as **0.2.4** reflect verbs (not authored now).

### C. `specs/src/core/core.lumen` — **Lydia's single-writer lane; I DRAFT, route, coordinate**
1. **BeadSchema surgery** (D5): drop `Nominal`; **drop** the type-as-value arm (no nominal data types);
   add `Ref{to?}` (`to` omitted ⇒ `ref<any>`); `Record.fields`→`properties`+`required`+`access?`;
   `Scalar`/`Array` constraint facets; keep `JsonSchema{text}` + its opaque-passthrough rule.
2. **`PackageMember` base** (`is Bead`, abstract, sealed; `{packageAuthority?, memberName}`);
   **re-parent** `Operation` (790) and `Channel` (590) `is Bead` → `is PackageMember`; **drop
   `Operation.implementation`** (speculative carrier; re-addable non-breaking later); add **`BeadType`
   in core** as `is PackageMember` (TypeDef's successor) with `refines?: ref<BeadType>`, `abstract?`,
   `bodySchema`, `supertypes: [TypeRef] /*computed*/`.
3. **is-a / resolve-from-type** (reflection-beadtype.md §3): resources carry only their leaf `type`;
   the is-a closure lives type-side (ancestors + a service-maintained descendant index); no denormalized
   ancestor array on resources. `isType` (1308) resolves the descendant set then `type IN set`.
4. **Field naming** (Donna 2026-12-05): base fields **`packageAuthority`** / **`memberName`** (distinct
   from the envelope / `TypeRef` `authority`/`type` type-pair). Confirm core consistency; **Lydia's
   call** inside the core edit.
5. **All wire-affecting** → rides the 0.3.0 interface-pass core-wire increment (alongside `extern.*`),
   NOT rc4's bugs-only line.

---

## 5. Open for Donna / Lydia
- Confirm **`extern.cli.*`** as the projection label + the `cli.* → extern.cli.*` / `///`→YAML
  sequencing (interface pass).
- **Field naming** resolved to `packageAuthority`/`memberName`; confirm consistency with the
  envelope / `TypeRef` `authority`/`type` (Lydia, in the core edit).
- Core-wire increment **version label** + sequencing with the `extern.*` rename.

---

## 6. The authored reflect CLI surface (moved here from bdp-cli.md §6/§7)

Lifted so the reflect/type CLI design is reviewable as **design content** — Donna's substance-review
surface AND the rework input for #642 — while `bdp-cli.md` itself is kept OUT of #653 (restored to
main; the CLI rewrite lands on Shelly's #642). This is the substance I authored, not the routing.

**One shift since the first draft (Donna, 2026-12-05):** relationship types are now
`RelationshipType is BeadType` (a refinement), NOT a `relationship?: RelationshipFacet` side-facet —
"use the type system to model the type system." Consequence for the CLI: `type show` on a
relationship type renders a `RelationshipType` (a BeadType whose `source`/`target`/graph/RI fields
are inherited or narrowed down `refines`), and the reflect member-type filter treats it as an
ordinary `is-a` refinement under the `type` branch.

### 6.1  `--authority` — the member's authoritative body, as a bare URL
`--authority <url>`, never a wire object. Core models a member's authority as an `Authority` (a URL —
the authoritative body that defines the type; core.lumen §Authority, §TypeRef), so the CLI carries the
URL directly: every ref is bare (`--type issue/task`), and a value that looks like JSON is REFUSED
rather than coerced (guessing a leading `{` would silently guess the namespace the type resolves
against). `PackageRef` / `PackageDef` are RETIRED — the Package bead is deferred to 0.2.4, and the
authority URL (with an optional `rev` pin riding it) does their job. `--authority <url> --type <name>`
together are a literal `TypeRef` `{authority, type}` that bypasses suffix resolution — the explicit
authority pins the namespace.

### 6.2  Type-name grammar (normative)
`--type` and every type-name argument resolve by these branches, first match wins:
1. **`://` present** → a plain URL: an absolute `authority`+`type`, matched verbatim (no suffix search).
2. **`content/…` prefix** → an IANA media type (the reserved `content` binding), exact-match.
3. **leading `/`** → an absolute BeadID (a `/sys/packages/…` member address), resolved as-is.
4. **otherwise** → a **shortest-unique suffix** over known type paths; an ambiguous suffix is REFUSED
   with the candidate list (re-run with a longer, qualified path).

A **PascalCase** name is lowered to kebab at the boundary (`IssueTask` → `issue-task`). Flag parsing is
**type-driven**: a parameter whose BeadSchema arm is a `Ref` takes this same grammar for its value.
There is **no `--kind` flag** for top-level constructs — the subtype selector is `--type` only.

### 6.3  Introspection — `reflect`, `type`, `pack`
`reflect` / `type` / `pack` are NOT new primitives: `reflect` is the stdlib `reflect` op (rides
`call`), and `type` / `pack` are convenience wrappers over it + generic `show` / `list`. Each renders
human output; `--output-mode json` returns the plain rep.
- **`bdp reflect [--member-type type|operation|channel] [--authority <url>]`** — enumerate the scope's
  PackageMembers (its reflected type / operation / channel declarations). `--member-type` is the
  refinement filter (absent ⇒ all three); `--authority` filters on the member's own authoritative body.
  `--member-type` is NOT a `--kind` resurrection — it is the orthogonal reflect *facet* filter (which
  refinement of PackageMember), a different axis from construct selection.
- **`bdp type list` / `bdp type show <type>`** — sugar over `bd reflect --member-type type` (a list /
  show of the scope's `BeadType` resources — `TypeDef`'s successor). `type list` MUST surface the full
  type graph — the issue subtypes AND the `rel<>` dependency hierarchy (Dependency → ReadyAffecting →
  HardBlocking → Blocks/…); a `type list` that omits the dependency types is a lie. `type show` renders
  one `BeadType`: its `bodySchema` properties, `refines`, `abstract`, `supertypes`, edges — and, for a
  relationship type (a `RelationshipType`), its `source` / `target` / graph / RI.
- **`bdp pack list` / `bdp pack show <pack>`** — a thin listing over the binding nodes
  (`/sys/packages/<binding>` = authority + version), NOT a `PackageDef` (retired with `PackageRef`).
  Until the Package bead lands, `pack` groups a binding's members by their shared `--authority`.
- **`bdp pack install` / `uninstall`** — deferred to the 0.2.4 Package bead.

### 6.4  Relationship field names
`rel<F, T>` is `{ source, target }` (core.lumen) — edge ops take `source` / `target`, and a
`Dependency`'s JSON carries `body.source` / `body.target` (not `from` / `to`; that was the legacy link
CLI).

---

## 7. The CLI design, end to end — the four axes (consolidated for review)

Donna asked (2026-12-05) for the four CLI concerns pulled into **one reviewable place**: (1) where
operations surface in the command tree and how they're invoked, (2) how parameters become
command-line arguments, (3) how results and errors are rendered — streams and exit status, and (4)
the `extern.cli.*` projection attributes, specified per attribute. §6 above is the reflect-specific
worked example of these rules; this section is the **general design**. It is Donna's substance-review
surface and the rework input for Shelly's #642 (which lands the normative spelling in `bdp-cli.md`);
it is NOT itself the normative CLI spec. Source: `bdp-cli.md` §2/§3/§5/§6/§10 (on `main`, out of
#653) folded together with the locked reflection model.

### 7.1  Operations in the command tree — invoked via the `call` primitive

Two layers surface as commands:

- **The fixed primitives** — the fourteen-row core route table — are the generic, per-scope verbs,
  NOT per-pack: `scope` (discovery over `GET /sys/capabilities`), `show`/get, `list`, `create`,
  `put`, `update`/patch, `delete`, `revisions`, `call`, `cancel`, `pull`, `push`, `export`, `import`.
  They are the protocol floor and are **capability-gated** — a scope advertises which it offers;
  absent ⇒ `capability-not-supported` (not a bare 404). `get` + discovery are the only mandatory
  floor.
- **Declared operations** (the pack ops — `reflect`, `claim`, `close`, `dependencies.add`, the
  stdlib families…) are **NOT new primitives**. Each is invoked through the **`call` primitive**:
  `bdp call <opPath> …` → `POST /{opPath}/-/call`. By default an operation's command *is* its op
  path under `call`; `extern.cli.name` renames the verb and `extern.cli.mount` re-homes it — and
  `extern.cli.mount "/"` **merges it to the root**, so the op reads as a bare top-level verb (`bd
  claim` is sugar over `call issue/claim`). Authoring an op on `call` is a **pack change, not a
  frozen-core-wire change**.

So "where an operation shows up by default" = at its op path, reachable via `call`, lifted to an
ergonomic verb by `name`/`mount`, and **discoverable** via `reflect` (§6.3). A `call` returns an
`Outcome`, not a bare rep (7.3). `--principal` is a `call`-only flag: on a write, who is acting
reaches the service by authentication, never a flag (a `--principal` on `create`/`put` is a usage
error, refused `400` — not silently dropped).

### 7.2  Parameters as command-line arguments

Each parameter projects to an argument by its `extern.cli.*` attribute (7.4):

- `extern.cli.positional N` → a bare **positional** arg at slot N; absent ⇒ a **`--<kebab-property>`**
  long flag (presentational default — the wire property name is unchanged); `extern.cli.flag` picks
  a different long name; `extern.cli.alias` adds a short form (`-x`); `extern.cli.default` supplies a
  value when the flag is omitted.
- Write bodies: `create …` takes the rep body as typed `--<prop>` flags keyed on the rep's schema
  (`body: any`); `update …` is a root-addressed JSON-Patch.

**Type-driven parsing is the governing rule**: how a value is parsed is keyed on the parameter's
`BeadSchema` arm.

- A **`Ref`** arm (`ref<T>`) takes the **type-name grammar** (§6.2): `://`→plain-URL exact ·
  `content/…`→IANA exact · leading `/`→absolute BeadID · else **shortest-unique suffix** (ambiguous
  ⇒ refused with the candidate list). **PascalCase→kebab** at the boundary (`IssueTask` →
  `issue-task`).
- A **`Scalar{format}`** arm parses by its format; a **`Record`** body comes in as its typed
  `--<prop>` flags; a **`JsonSchema`** (opaque) arm takes a verbatim JSON value.
- `--authority <url>` (§6.1) is a **bare URL, never a wire object** — a JSON-looking value is
  REFUSED (guessing a leading `{` would silently guess the resolution namespace). `--authority <url>
  --type <name>` together are a literal `TypeRef {authority, type}` that bypasses suffix resolution.
- There is **no `--kind` flag** — the subtype selector is `--type` only; `--member-type` is the
  orthogonal `reflect` filter, not a `--kind` resurrection (D2).

Universal flags (§2) layer on every command: `--scope`, `--principal` (call-only), the read-shaping
set `--select`/`--include`/`--omit`/`--expand` (7.3), `--output-mode`, and `--if-revision` (a write's
optimistic-concurrency guard, `If-Match`).

### 7.3  Results, errors, streams, exit status

**Read shaping** (§5): every read accepts a **selector** — `--include <ptr>` / `--omit <ptr>` (JSON
pointers) / `--expand <name>` / `--select <spec>`; **`id` and `type` are never dropped**. Honored
server-side when the scope advertises `selector: true` (the projected read gets its own cacheable
identity), else the CLI projects client-side. Default shaping orders fields by importance (`id`,
`type`, `body`, then metadata / provenance / timestamps). Computed-default hiding (empty collections,
`false` flags) is **blocked on discovery** — it is specified "via each property's `computed` marker",
and hiding by PATTERN is the blanket guess the rule forbids (it would hide an authored `false`), so
it stays off until a scope serves those markers.

**Output modes** (`--output-mode`): `json` (default, pretty — the scripting form) · `raw` (compact) ·
`text` (**shape-aware**: a list/`Page` → a table, a singleton → a property view; §5.1). `jsonl` / `ids`
deferred. **Lists** return a `ResourcePage {items, cursor, head}`: walk while a `cursor` is present;
the terminal page **omits `cursor`** and sets `head: true` — a client MUST NOT read a missing cursor
as "ask again". `--limit`/`-n`, `--cursor <c>`.

**Faults and `Outcome`** (§10):

- A primitive returns its value or **faults** with an RFC 9457 `Problem` (the non-2xx body).
- A `call` returns an **`Outcome`**, internally `kind`-tagged: `success` (200) · `failure` (409 — a
  declared domain `E`) · `fault` (the Problem's status) · `canceled` (a 202-settled async).

**Exit status** (the ok/fault signal; the structured body is always emitted):

| exit | meaning | Outcome kind |
|---|---|---|
| `0` | ok | `success`, and `canceled` (a settled fate the caller asked for — non-zero would make cancel indistinguishable from failure) |
| `3` | `capability-not-supported` (501) | — |
| `4` | a 4xx — not-found / conflict / **domain failure** | `failure` |
| `5` | other | — |
| (the Problem's own status mapping) | a `fault` takes the same mapping a pre-dispatch Problem does — one Problem, one exit status, whichever side of dispatch raised it | `fault` |

A **local** refusal (a malformed `--arg`, an unterminated import stream, an unknown `--mode`) never
reaches the scope and has no Problem: it exits `5` (or `2` for an argument the parser rejects
outright). Only `0`/`3`/`4` carry wire meaning.

**Streams — PROPOSED (confirm, 7.5):** the structured result (rep / `Page` / `Outcome` / `Problem`)
goes to **stdout always**, success or fault, so `bdp … | jq` works on both and the exit status is
the signal; human progress, prompts, and diagnostics go to **stderr**. This matches §10's "the
Problem/Outcome body is always emitted", but §10 does not state the split explicitly — it is a CLI
decision for Donna/Shelly to ratify.

### 7.4  The `extern.cli.*` projection attributes — per-attribute spec

Canonical namespace is **`extern.cli.*`** (the External-projections bucket; the migration from bare
`cli.*` and from the old `///` form to YAML both ride the 0.3.0 interface pass — §2). The governing
invariant: **every attribute is OPTIONAL and PRESENTATIONAL — it shapes the CLI surface only, never
the wire, the operation's identity, or the property name.** The default projection with no attribute
is: op → a command at its op-path (invoked via `call`), param → a `--<kebab-property>` flag, body
props → typed `--<prop>` flags on `create`/`update`.

| attribute | solves | applied to | value schema | normative |
|---|---|---|---|---|
| `extern.cli.name` | the wire op-path isn't the ergonomic verb (`issue/claim` vs `claim`) | an operation (or channel) | `string` | renames the VERB only; the op path/identity and dispatch (`call <opPath>`) are unchanged; MUST be unique within its mount |
| `extern.cli.positional` | a primary param should be a bare positional, not a flag | a parameter | `integer` (slot N) | param → positional arg N; slots contiguous and unique within the op; the wire property name is unchanged; an optional param SHOULD be positional only if trailing |
| `extern.cli.flag` | present a param under a chosen `--long` name without renaming the property | a parameter | `string` (long name, no `--`) | presentational alias of the property; wire name unchanged; value parsed type-driven (7.2); absent ⇒ `--<kebab-property>` |
| `extern.cli.alias` | a short form for a heavily-used command or flag | an operation or a parameter | `string` (a short token; single-letter ⇒ `-x`) | resolves to the same command/flag; MUST NOT collide with another command/alias/flag in the same mount/op |
| `extern.cli.mount` | group or re-home a pack's commands (or merge to root) | a pack (or an operation) | `string` (mount path: `"/"`, `"/memory"`) | `"/"` = merge-to-root (verbs read as top-level); a non-root value nests them; affects the command tree only, never op paths |
| `extern.cli.md` | CLI help / markdown hint for `--help` | op / param / pack | `string` (markdown) | rendered in help only; no wire effect; distinct from a type/field `/// description` (the semantic doc) |
| `extern.cli.default` | a flag has a natural default so it can be omitted | a parameter | the param's own type (a literal) | supplies the value when the flag is absent; MUST type-check against the param schema; a CLI-surface default (the wire receives the resolved value) |
| `extern.cli.hidden` | keep an internal/advanced op or param off the visible surface | an operation or a parameter | `bool` | hides from help/listings; the command still WORKS if typed (hidden ≠ disabled); no wire or discovery effect |
| `extern.cli.edge` | relationship-edge create sugar — `--blocks <ref>` adds a dependency inline | a parameter/field whose type is a `rel`/`ref` edge | `string` (the edge flag name, e.g. `blocks`) | does NOT set a body field; dispatches a SEPARATE edge-create op (e.g. `dependencies.add`) after the primary create, with the new bead as `source` and the flag value as `target` (§6.4); pure sugar for a follow-up `call` — **exact dispatch is open (7.5)** |
| `extern.cli.create` | a create-command hint for a type | a type (or op) | `string`\|`bool` *(single current use — schema to confirm, 7.5)* | shapes the type's `create` projection; presentational; **least-settled — open (7.5)** |

### 7.5  Open in this section (for Donna / Shelly)
- **Stream split** (7.3): confirm "structured body → stdout always; diagnostics → stderr; exit
  status is the signal." Natural and consistent with §10, but §10 never states it.
- **`extern.cli.edge`** (7.4): confirm it dispatches a distinct follow-up edge op (`source` = new
  bead, `target` = flag value) rather than carrying a body field — and which op.
- **`extern.cli.create`** (7.4): one current use; its value schema and exact effect need a ruling.
- Namespace label + sequencing (`cli.* → extern.cli.*`, `///`→YAML) remain as in §2/§5.
