# Reflection surface — the `PackageMember` base, `BeadSchema`, and the `bd reflect` surface (v6, stamped in RC4)

Rachel, 2026-12-05; **refreshed 2026-12-08 to the shapes that STAMPED in `bdp-core-0.2.3-rc4`
(main @ `ae2c501e`, specRevision `8bbd46c8`)**. Originally grounded in `core.lumen @ eb47128b`, the
yanked `TypeBead` (`99d636fc`), and the superseded `experimental/package.lumen`. **Converged with Donna
2026-12-05** across the reflection design dialogue, then materialized by Lydia into `core.lumen` and
shipped as **#653 Reflection V1** — this is the design of record, now reconciled with the landed,
stamped wire.

**v5 folds in Donna's review pass (2026-12-05):** drop `Operation.implementation`; two distinguished
base fields **`packageAuthority` + `memberName`** — the member's IDENTITY, not a `TypeRef` reference
(Donna ruling — see §0); rename `ancestors` → **`supertypes`**; **drop the `Type`
BeadSchema arm** (`Url`/`DateTime` are `Scalar{format}`, not nominal types to name); `Ref.to` optional
(`ref<any>`); sealing by-construction (not a language feature); and the `DU.tag` / constraint answers.
Core landed e32e29bf; see §0 for the cross-package / `supertypes` answer.

**v6 reconciles this doc with the STAMPED `core.lumen` (RC4 @ `ae2c501e`), not a pre-land draft.**
What moved between the 2026-12-05 convergence and the stamp, now reflected below: `refines` is a
**`TypeRef`** (cross-authority-capable), not `ref<BeadType>` (§0/§2/§3); `supertypes` is a **`computed`,
non-settable** member, and is-a reads it as **`T ∈ supertypes ∪ { leaf type }`, reflexive** (§3); the
drafted `JsonSchema { text }` escape became **`JsonType { jsonSchema: JsonSchemaSource, id? }`** with a
`JsonSchemaSource` (`Inline` | `Url`) helper and pinned-trusted `$ref` resolution (§1); `Scalar.of`
gained **`integer`** (`type integer is number`) and the constraint facets took their JSON Schema
spellings — **`minimum`/`maximum`/`exclusiveMinimum`/`exclusiveMaximum`/`multipleOf`** — with `Array`
gaining **`uniqueItems`** (§1); and the `listCondition.isType` is-a/exact filter + the **fixed, reserved
core type paths** landed (§"folded in"). The whole reflection increment rode **RC4 (0.2.3)**, not the
0.3.0 interface pass the 2026-12-05 draft anticipated (the rc1 wire freeze is a blast-radius judgement,
not a hard gate).

**What v4 settled over v3:**
- **`Definition` base → `PackageMember`** (Chris/Donna) — a member *of a Package*; the name answers
  "member of what".
- **Vocabulary:** a **Package** has a versioned global identity = its **authority** (a URL) and
  contains **PackageMembers** whose **names are hierarchical** (variable-depth paths — no separate
  "module" concept, the hierarchy is just the name). The Package bead itself is **deferred to 0.2.4**
  (non-breaking add); for now the authority URL + the binding node do its job.
- **Id-space root `/sys/packages/…`** (was `/sys/reflection/…`). `packages` is the bead namespace
  where mounted members are parked; **`reflect`** is now *just* the CLI command tree.
- **§3 flipped to resolve-from-type** (Donna) — the is-a closure lives on the **type**, not
  denormalized onto resources. Cheap re-parent, honest under an unloaded authority, reads still fast.
- **`BeadSchema`:** add a **`Ref { to? }`** arm (`ref<T>`, the missing spelling) and rename the
  type-as-value arm `TypeRef` → **`Type`** (the old name collided with its own payload).
- **`content/`** reserved binding (IANA media types) for naming non-bead content types on the CLI.
- New **§4** (the `--type` / `--authority` CLI grammar) and **§7** (operation → CLI projection).
- **`typeof` / `istype`** parked as **0.2.4** reflect verbs.

---

## Lanes / where each piece lands

- **Core (`core.lumen`) — Lydia's single-writer lane; I DRAFT, route, coordinate (not automerge):**
  the `PackageMember` base + its three refinements; the re-parent of `Operation`/`Channel` from
  `is Bead` → `is PackageMember`; `BeadType` **in core** as `is PackageMember` (Donna 2026-12-05 — it
  belongs with its siblings); the `BeadSchema` surgery (§1). **These are wire-affecting** (new base
  fields, changed lineage/projection on `Operation`/`Channel`). **LANDED — Lydia materialized them and
  they STAMPED in `bdp-core-0.2.3-rc4` (main @ `ae2c501e`) as #653 Reflection V1.** (They rode RC4
  rather than being deferred to the 0.3.0 interface pass the 2026-12-05 draft anticipated: the rc1 wire
  freeze is a blast-radius judgement, not a hard gate, and the reflection bill was accepted for 0.2.3.
  The `extern.*` rename is a separate, still-pending interface change.)
- **stdlib (`stdlib.lumen`) — mine, next to the alias ops:** the `reflect` operation(s) (§6), and the
  `/sys/packages` namespace convention (§5).
- **`bdp-cli.md` §6/§7 — mine:** the `bd reflect` command surface, the `--type`/`--authority` grammar
  (§4), and the operation → CLI projection (§7) = the `extern.cli.*` projection vocabulary.

---

## The model in one picture

- **Global identity = `{ authority, type }`** (a `TypeRef`). `authority` is a **URL** — the Package's
  versioned global identity (for now, the defining spec document's own URL in the bdp repo; `Authority =
  ResourceRef`, core [`Authority`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#authority)). It is what a `TypeRef` carries and what every `PackageMember`
  self-describes — resolvable/citeable anywhere, never assuming "this scope." A resource in the wild
  carries `type: { authority: <core.lumen URL>, type }` — it cites the very document that defines it
  ("the specification is the authority", literalized).
- **Package.** A **Package** is the versioned container identified by its authority; its members'
  **names are hierarchical** (variable-depth paths) — the hierarchy is just the name, not a separate
  layer. The Package bead is deferred (0.2.4); the authority URL is its identity today.
- **Local binding = a throwaway alias** the importer assigns to a Package (`import <URL> as issue`):
  compact, disambiguates duplicate names across Packages, and lets two versions of one Package bind to
  different names. **Immaterial and rebindable** (Donna).
- **BeadID = a local address**, `/sys/packages/<binding>/<name…>` (the member's hierarchical name hangs
  off the binding). Because the binding is throwaway, **the id is an address, not identity** — so
  anything persistent/cross-scope (a stored `refines`, a resource's `type`, any wire `TypeRef`) carries
  the **global `TypeRef`**, never the local id. Rebind = a local re-home the service re-resolves.

---

## §0 — the `PackageMember` base (core; sealed)

```
type PackageMember is Bead {
  packageAuthority?: Authority    // the member's identity-authority — a URL; absent ⇒ relative/in-document
  memberName:        PathString   // the member's own hierarchical name — its IDENTITY, not a reference
}                                 // abstract + sealed — always one of the three below

type BeadType  is PackageMember { refines?: TypeRef, abstract?: bool,
                                  bodySchema: BeadSchema,
                                  computed supertypes: [TypeRef] /* the refines chain to root, frozen — §3 */ }
type Operation is PackageMember { signature: Signature,
                                  pure?: bool, safe?: bool, idempotent?: bool, atomic?: bool }
type Channel   is PackageMember { pushSchema?: BeadSchema, pullSchema?: BeadSchema,
                                  direction: "source"|"sink"|"duplex", retention: Retention,
                                  cardinality: "single"|"broadcast" }
```

- **Field names — two distinguished fields `packageAuthority` + `memberName` (Donna 2026-12-05,
  RULING — overriding the single-`TypeRef` reversal).** These are the member's own **IDENTITY** — WHO
  this member is — **not a reference to a type**. A `TypeRef` that *cites* this member carries the same
  `(authority, type)` values, but a TypeRef is a **reference** (a citation) while these are **identity**;
  that is exactly why they get distinguished names rather than being bundled as a TypeRef — so the two
  roles never collapse (identity is what the member IS; a TypeRef is a pointer to it). `packageAuthority`
  (the member's authoritative body — a URL) is likewise a different **subject** from the bead's
  ENVELOPE `authority` (which classifies the bead as a `"beadtype"`/`"operation"`/`"channel"`) — the
  one authority *concept* borne by two subjects, not two *kinds* of authority (addresses Lydia's #596
  worry: distinguished naming marks it, it does not hide it). This also moots the MemberRef question
  and the member-centric TypeRef-rename open: TypeRef stays a type-only **reference**, member identity
  is its own fields. (Landed core — this turn; Lydia to confirm against the envelope + :568.)
- **`supertypes`** (renamed from `ancestors`, Donna) — the transitive supertype chain, computed, the
  `refines` chain up to root (not subtypes). **We do bind the package graph:** the authored edge
  `refines` is a **`TypeRef`** (cross-authority-capable — **stamped change:** it was drafted as an
  in-store `ref<BeadType>`, but the portability argument below applies to the binding edge too, so the
  stamped form makes it a `TypeRef` resolved at define/install), and the service resolves it to walk
  the graph and compute the closure — that resolution *is* the is-a query (§3). The *materialized*
  `supertypes` field is likewise a frozen **`[TypeRef]`** for two reasons about the shipped
  artifact, not the live query: (1) **portability** — a `BeadType` travels with its Package into other
  scopes, where a store-local `ref<BeadType>` id is meaningless but a `TypeRef` global identity still
  names the supertype; (2) **no cross-package RI** — a supertype in an optionally-loaded foreign
  Package must not impose referential-integrity/cascade on this store, and a `TypeRef` is a citation,
  not an RI edge. (Donna, "just asking": yes, to *run* the query we resolve-and-bind; `[TypeRef]` only
  governs what we freeze *onto* the portable bead. Landed core e32e29bf.)
  - **Donna's cross-package Q (2026-12-05): "if A refines B refines C refines D and you don't have B
    installed, how can you know C and D are ancestors?"** You don't walk the chain at query time — you
    walk it **once**, at A's definition/install, when the package graph is bound, and **freeze** the
    resolved ancestors `[B, C, D]` as TypeRefs onto A's own `BeadType.supertypes`. An is-a query then
    reads A's frozen list **locally** — B/C/D need not be installed; their global names are already
    baked into A's descriptor. The `refines: TypeRef` edge is the one-time *binding* edge (resolved at define/install, cross-authority-capable); the
    `[TypeRef]` list is its frozen fruit. So **yes, we bind the package graph — at install, not at
    every query** (answers round-2 #2). The failure mode Donna probes — install A but **not** B's
    package — means `refines → B` can't resolve, so `supertypes` can't complete: that's a
    **dependency-resolution** concern (a cross-package `refines` *is* a package dependency). **Pinned
    to the 0.2.4 Package bead** (`package.lumen` `dependsOn`/`lock`): whether a missing ancestor
    package **fails the install** or records a **partial chain** is that spec's call, not core's. Core
    (e32e29bf) states only the mechanism: `refines` resolved at bind time, `supertypes` frozen, read
    local. And Donna's framing holds — cross-package is **only a type-reference problem** for now
    (ops/channels don't refine cross-package).
- **Dropped `Operation.implementation` (Donna 2026-12-05):** the old `implementation?: any` carrier
  (core's "mounted AST; present ⇒ stored, absent ⇒ intrinsic native") is **removed** as a speculative
  carrier — operations are intrinsic/native for now; a stored-body carrier can be re-added
  non-breaking later. (Core change; see cli-scrub §4C.)
- **Sealed to the three** — BDP has exactly three definitional kinds; a closed axis. **Enforcement
  (Donna 2026-12-05):** by **construction**, not a language feature — core is the sole author of
  `PackageMember` and its three refinements, so nothing outside adds a fourth. We do **not** add a
  `sealed` language mechanism now: few queries are polymorphic over `PackageMember` (Donna), so the
  exhaustive-match guarantee isn't worth a feature. The base still earns its keep via
  `ref<PackageMember>` + the all-members handle; revisit a real seal only if polymorphic-over-member
  queries proliferate.
- **Why a base, not a union:** `ref<PackageMember>` / `set<ref<PackageMember>>` only typecheck if
  `PackageMember` is a **nominal bead type** — a `ref` targets a nominal type (so the is-a closure
  applies), not a bare structural union. And the base factors the shared identity instead of repeating
  it per kind.
- **The payoff (Donna's clincher):** "all members of a Package" is one filter — `isType PackageMember`
  + `packageAuthority == X` — **binding-independent and version-robust** (it catches every binding
  of X). This is why `packageAuthority`/`memberName` sit on the base: every member self-describes.
- **Refinement stays type-only.** `PackageMember` does NOT make ops/channels refinable: `refines` is
  a `TypeRef` naming a **bead type** only; ops/channels never refine. The base is identity + the all-members
  handle, nothing more.
- **Re-parent:** `Operation` and `Channel` move from `is Bead` (core [`Operation`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#operation), [`Channel`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#channel)) to
  `is PackageMember`, gaining the inherited identity; `BeadType` joins them in core (was headed for
  stdlib in v2).

---

## §1 — BeadSchema: a closed structural AST that projects to a JSON Schema subset

The AST route is right; raw JSON Schema is never an input a *base* implementation must parse. Changes
from the live arm (core [`BeadSchema`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#beadschema)), all ruled:

- **DROP `Nominal`.** Its open `refinement?` bag was a non-starter; a schema value is either a
  **structure** (the structural arms) or a **reference** (`Ref`) — no third thing. (Closes the
  in-source open question on core [`BeadSchema`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#beadschema).)
- **ADD `Ref { to?: TypeRef }` — a resource reference (`ref<T>`)** — the spelling that was missing
  entirely (the gap behind Donna's "TypeRef smell"). Naming (Donna's Q): kept **`Ref`** (not
  `ResourceRef` — that collides with core's `Authority = ResourceRef`; and `Ref` matches `ref<T>`).
  **`to` is optional** — omitted ⇒ `ref<any>`, an untyped reference.
- **DROP the old type-as-value arm (`TypeRef`/`Type`) entirely (Donna 2026-12-05).** It would only
  *name a nominal type*, but BDP has no nominal **data** types to name — the things you'd reach for
  (`Url`, `DateTime`) are `Scalar { of: "string", constraints: { format: "uri" | "date-time" } }`,
  structural, not nominal; and nominal **bead** types are *referenced* (`Ref`), not embedded by value.
  So nothing uses it. (If we ever coin nominal data types — named scalar refinements — the arm returns
  with that feature.)
- **The escape is `JsonType { jsonSchema: JsonSchemaSource, id? }`** (stamped) — a JSON Schema document
  carried **by value or by URL**; do NOT disallow advanced unconstrained-JSON-Schema uses, just don't
  require every implementation to support them. (This replaced the drafted `JsonSchema { text }`: the
  document source is a `JsonSchemaSource` DU — `Inline { text }` | `Url { url }` — so by-value vs
  by-URL is one arm, illegal states unrepresentable, and lighting up URL resolution later is NOT a wire
  change. `id?` is a JSON Pointer in URI-fragment form — `#/$defs/ChangeEvent` — naming the referent
  inside the resolved document; `#`/omitted ⇒ the whole document. An `id` that doesn't resolve leaves
  the `JsonType` opaque pass-through, never a rejection.)
  **Can't-process rule (Donna):** support is an advertised capability; an implementation that does not
  resolve a given `Url` (or does not support a given `Inline`, or meets an unapproved reference) treats
  that `JsonType` as **opaque pass-through** — carries the body on read/write unchanged, performs **no**
  structural validation or projection of it, **MUST NOT** claim it validated, and never rejects the
  resource for it. A producer discovers support via capability advertisement.
  **Pinned-trusted resolution (stamped, SSRF guard):** a `Url`, and every `$ref` / `$dynamicRef` /
  `$schema` or redirect met while processing an `Inline` body OR a resolved `Url`, is followed ONLY to
  pinned, trusted, already-local documents — a reference to an unapproved target is NOT fetched, and no
  value that arrived on the wire steers an outbound network read.
- **ADD a closed refinement facet** so "100% structural" holds without an open bag: `Scalar` and
  `Array` gain a **fixed** constraint record (below). Enums stay `Union { options: [Literal] }`.
- **Constraints & deterministic lowering (Donna's Q): yes.** The constraint facets took their **JSON
  Schema spellings** (stamped): `minimum`/`maximum`/`exclusiveMinimum`/`exclusiveMaximum`/`multipleOf`
  on numbers, `minLength`/`maxLength`/`pattern`/`format` on strings, `minItems`/`maxItems`/`uniqueItems`
  on arrays — exactly the JSON Schema validation keywords; Lumen expresses all of them. The `BeadSchema`
  **value** serializes as the DU below (that is its wire form); SEPARATELY, an external tooling step
  **projects** a `BeadSchema` to a JSON Schema document, and it is *that projection* — not the value —
  that is **deterministic over the defined structural subset** (byte-identical to the frozen subset).
  Anything outside the subset rides the `JsonType` escape, carried verbatim and lossless; no byte
  identity is claimed beyond the subset, so the v0.2.0 freeze is not reopened.
- **`Scalar.of` gained `integer`** (stamped) — `type integer is number`, a distinct type keyword (a
  number with zero fractional part), so `of: "string" | "number" | "integer" | "bool" | "bytes"`.
  Everything finer (int32/int64/float, signedness) stays `format` or a `minimum` facet — there is no
  unsigned type.
- **`DU.tag` (Donna's Q):** the `tag` is the **variant discriminant** — a peer discriminator field on
  the wire, the DU selector — exactly Lumen's DU-arm discriminant (what `kind` used to spell before the
  keyword was killed; DU = union-of-variants, the tag is the discriminant).
- **Fold `PropertyDeclaration` into the record arm**; in BDP-type space the members are
  **properties** (Donna's term), carrying `required` + the access mode.

```
type BeadSchema =
    Scalar  { of: "string" | "number" | "integer" | "bool" | "bytes",
              constraints?: { minimum?: number, maximum?: number,
                              exclusiveMinimum?: number, exclusiveMaximum?: number,
                              multipleOf?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
  | Literal { value: any }
  | Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly" } ], open: bool }
  | DU      { arms: [ { tag: string, payload?: BeadSchema } ] }   // tag = the variant discriminant (peer discriminator field)
  | Union   { options: [ BeadSchema ] }
  | Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
  | Set     { element: BeadSchema, on?: [ LocalName ] }
  | Ref     { to?: TypeRef }                                 // ref<T>; `to` omitted ⇒ ref<any>
  | JsonType { jsonSchema: JsonSchemaSource, id?: string }   // JSON Schema doc, by value or URL; id = JSON Pointer into resolved doc

type JsonSchemaSource =
    Inline { text: string }        // the JSON Schema document, verbatim and self-contained
  | Url    { url: string }         // a URL resolving to the document — pinned + trusted, never a blind fetch
```

Closed and structural but for the one advertised `JsonType` escape → implementable floor; the external
**projection** to JSON Schema is byte-identical over the frozen subset, while anything outside it rides
`JsonType` verbatim and lossless (the §1 note above).

---

## §2 — refinement is a bead-ism: `refines: TypeRef` (a bead type)

One always-explicit carrier; no implicit-in-the-path vs `refines` split. **Refinement is a BEAD
concept: there is no `ref<ResourceType>`; a bead type refines only another bead type.** Content /
registry types are never refined and never refine.

- `refines?: TypeRef` — the immediate parent **bead type** (MAY be cross-authority), resolved at
  define/install; absent ⇒ a root. Soundness is the §2.1 inheritance rules unchanged:
  additive properties, narrowing-only override (never widen/drop), same-named child property must
  narrow — so `ref<Issue>` may hold a `Task`. Effective body = flatten(`refines` chain, base→leaf) ⊕ own.
- Nominal refinement lives on the **bead** (`refines: TypeRef`), never inside `BeadSchema` —
  which now carries only **structure** (no type-as-value arm; the other reason `Nominal` is gone).

---

## §3 — fast is-a: resolve from the type, not the resource

**Decision (Donna 2026-12-05): the is-a closure lives on the type, never denormalized onto resources.**
Edge-spelling and is-a speed stay orthogonal — take the graph-native edge AND keep reads fast:

- **Authoritative edge:** `refines: TypeRef` (§2) — the binding edge, resolved at define/install.
- **Type-side closure (computed, cached):** the service walks `refines` once at type-definition write
  time and maintains, per type, its **supertype chain** (`supertypes: [TypeRef]`, up to root) and its
  **descendant set** (every type that refines it, directly or transitively). Population is keyed on
  #types (dozens), immutable under a pinned authority, cacheable.
- **Resources carry only their leaf `type`** — one `TypeRef` identity, nothing denormalized. `type`
  stays pure identity.
- **is-a filtering** ("all resources that are-a `Issue`"): expand `Issue` → its descendant set
  `{Issue, Task, Bug, …}` (type-side, tiny, cached) → `WHERE resource.type IN (that set)` — a B-tree
  `IN` over a small set, the same index kept for exact-type queries. Reads stay fast; no second
  denormalized index to maintain.
- **Point is-a** ("is R a `Issue`?", with `R.type = X`): `Issue ∈ supertypes(X) ∪ { X }` — **reflexive**,
  reading X's frozen `supertypes` (the stamped `listCondition.isType` `is-a` test; `exact` tests leaf equality).
- **Why this over denormalize-onto-resource:**
  - **Re-parent is cheap.** Changing a type's `refines` recomputes the type-side closure (O(#types))
    and touches **no resources**. Denormalizing would rewrite every affected resource (O(#resources)).
  - **Unloaded authority fails honestly.** The descendant set is computed from what is loaded *now*,
    so a missing sub-authority is known *at query time* and can be surfaced ("incomplete — authority X
    not loaded"), instead of a silently-stale baked array answering a wrong "no".
  - The only case denormalize wins is a type with *thousands* of descendants (a long `IN` list) — not
    BDP (dozens of types).

### Resolution `TypeRef → BeadType` — a `get` through the binding (partial)

(`BeadType` is the successor to v0.2.x's `TypeDef` — see cli-scrub D3.)

1. **authority absent** (relative) → the current/default binding → `get /sys/packages/<default>/<name>`.
2. **authority = a locally bound URL** → reverse-lookup the URL among the `/sys/packages/<binding>`
   nodes (each carries `{authority, version}`) → `<binding>` → `get /sys/packages/<binding>/<name>`.
   (Several versions bound ⇒ select by version.)
3. **authority = an unbound / foreign / registry URL** (IANA, a schema URL, duck-typed) → **not
   resolvable to a local `BeadType`.** A terminal citation: exact-identity match only, no `refines`,
   no introspection. The type-side closure still answers is-a for types that *are* loaded.

So resolution is a pure lookup + `get` — no Package graph, no authority→Package table (the binding node
**is** the table, until the 0.2.4 Package bead slots in non-breaking). It is a reflection-layer
capability, not a core primitive. Ops/channels have no analogous externalized reference — they are
reached by plain `ref<Operation>`/`ref<Channel>` (id), and self-describe their identity via the base
for authority-scoped enumeration.

---

## §4 — naming a type on the CLI: `--type` and `--authority`

A `--type` value is resolved by a **rightmost-segment-suffix, shortest-unique-wins** rule over the
locally mounted tree, with a few exact-match escapes:

- `scheme://…` (contains `://`) → a **plain URL**, matched by exact identity (a foreign/registry
  authority). No suffix search.
- `content/…` → the reserved **`content`** binding (IANA media types): `content/text/xml` = the media
  type `text/xml`, exact match. (§5.)
- leading `/` → an **absolute BeadID** (`/sys/packages/<binding>/…/<name>`), exact.
- otherwise → a **bead-type suffix**: match the value against the tail segments of mounted type names;
  the **shortest unique** match wins; ambiguity is an error that lists the candidates.

- **`--authority <url> --type <name>` bypasses** the suffix search and the binding: it constructs the
  literal `TypeRef { authority: <url>, type: <name> }` directly. The escape hatch for "I know exactly
  which one."
- **PascalCase source → kebab wire/CLI form.** Type names are PascalCase in Lumen source and lower to
  kebab-case for the wire, the id, and the CLI (`BeadType` → `bead-type`). The fold happens at
  lowering, once.
- **Flag parsing is type-driven.** A command's flags are parsed off each parameter's `BeadSchema` arm:
  a `Ref{to}` parameter takes the `--type` grammar above; a `Scalar{of:"bool"}` is a switch; and so on.
  `ref<T>` and these type-naming rules are baked in deep because they are foundational, not per-command
  bespoke.

---

## §5 — identity, binding, and the id space

```
/sys/packages/<binding>/<name…>   // a member's local BeadID — <name…> is the member's hierarchical name (variable-depth)
/sys/packages/<binding>            // the binding node — a bead carrying { authority: URL, version }
```

- **`<binding>`** is the throwaway local alias for a **Package** (an authority at a version).
  Immaterial, rebindable.
- **`<name…>`** is the member's **hierarchical name** (its `memberName`) — variable-depth path
  segments, not a separate "module" layer; the hierarchy is just the name. The member type is a
  **facet** (which refinement of `PackageMember`), not a path segment — one namespace per binding, a
  name resolves to one member.
- The binding node at `/sys/packages/<binding>` **is** the binding record (`{authority, version}`);
  members are its children. No separate bindings table. (The 0.2.4 `Package` bead, when it lands, slots
  in here non-breaking.)
- `/sys/` keeps package infra from colliding with user beads (`sys` reserved, core [`PathString`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md#pathstring)).
  **`packages`** is the bead namespace (where mounted members are parked); **`reflect`** is the CLI
  verb over them — distinct things, deliberately.
- **Reserved bindings:**
  - **`-`** — local/ad-hoc authority (relative, in-document): `/sys/packages/-/…`, matching the action
    fence's reserved `-` segment.
  - **`content`** — the IANA media-type registry, pre-bound and exact-match: `content/text/xml`. Gives
    non-bead content types a CLI home without the protocol leaving bead-space. (Locked: `content`, not
    `iana`.)

---

## §6 — the `bd reflect` surface (stdlib)

One pure stdlib operation, a `memberType` filter, a concrete `[PackageMember]` return:

```
reflect(authority?: Authority, memberType?: "type" | "operation" | "channel")   // pure, safe
    returns [PackageMember] fails Problem
```

| CLI | call | returns |
|---|---|---|
| `bd reflect` | `reflect()` | all members, all Packages |
| `bd reflect --authority <url>` | `reflect(authority)` | all members of one Package |
| `bd reflect --member-type type [--authority <url>]` | `reflect(memberType: "type", …)` | `[BeadType]` |
| `bd reflect --member-type operation [--authority <url>]` | `reflect(memberType: "operation", …)` | `[Operation]` |
| `bd reflect --member-type channel [--authority <url>]` | `reflect(memberType: "channel", …)` | `[Channel]` |

- The filter parameter is **`memberType`**, surfaced as **`--member-type`** (not `--kind` — `kind` is
  overloaded across the repo). The `type` / `operation` / `channel` **subtrees** off `bd reflect`
  (`bd reflect types …`) are reserved as sugar over `--member-type`.
- The `PackageMember` base is what lets this be **one op** with a `[PackageMember]` return (sealed ⇒
  exhaustively matchable), not three ops + a client-side merge.
- `--authority` filters on the member's own `packageAuthority` (§0) — binding-independent. Accepts
  the authority URL; a binding name is a cheap client-side resolve.
- Pure/safe, rides `call` — **no new wire protocol** (the wire bill is the `PackageMember`/re-parent in
  core, not the op).
- `capabilities` stays `bd show sys/capabilities` — not under `reflect`.

---

## §7 — operation → CLI command tree (projection)

Hybrid: an operation's **hierarchical name is the default command tree**, overridable by `extern.cli.*`.

- **Default:** the leading segments of an operation's hierarchical name → command groups, the final
  segment → the verb. An operation named `x/foo` in a Package bound as `quux` projects to `bd quux x
  foo` — **binding-rooted** (the binding name first, the name's segments next). A top-level `bar` →
  `bd quux bar`.
- **Name vs id (Donna's Q):** the projection keys off the **`memberName`** (the member's own identity),
  not the mutable bead id. By default the id's terminal segments *are* the `memberName` segments
  (`/sys/packages/<binding>/<name…>`), so they're identical; they diverge only under a rebind/remap,
  and keying off `memberName` keeps the CLI surface stable across a rebind.
- **`extern.cli.*` overrides** the default per op or per name-group (rename, re-group, hide, promote).
- **Segregation is the default, not forced.** Each Package gets its own binding-rooted subtree by
  default, so two authorities don't silently collide. But Packages **can** merge under one node via
  explicit **`cli.mount`** — that is exactly what mounting at `/` means.
- **Root is special:** it holds the reserved core verbs (`get` / `put` / `list` / `call` / …) and is
  the canonical merge target. A Package mounts to root only deliberately.
- **Flags** (§4): op parameters → flags, parsed by their `BeadSchema` arm; property names lower
  PascalCase → kebab.

---

## Deferred / retired

- **Deferred to 0.2.4 (non-breaking add):**
  - the **`Package` bead** — a first-class bead for a Package (name / version / members), slotting in
    at the binding node. For now a plain **authority URL** + the binding node do its job; adding the
    bead later is additive.
  - **`typeof` / `istype` as reflect verbs** — `bd reflect typeof <id>` → `ref<BeadType> | null`;
    `bd reflect istype <subject> <type>` → bool. (Distinct from the **`listCondition.isType`** FILTER —
    the `is-a` / `exact` type test on `list` — which DID land in RC4; these are the CLI reflect verbs.)
  - an **`Operation` stored-body carrier** (the dropped `implementation?`), if a stored/mounted-AST
    operation turns out to be needed.
- **Retired:** `package.lumen`'s install-graph — `dependsOn` / semver resolution and the
  `packInstall|packUninstall|packList|packShow|packLock` pack-management surface. (A future Package
  bead need not carry the dependency machinery.)
- **Deferred:** cross-authority (foreign, unbound) `TypeRef` resolution to a live def; `version` as a
  `TypeRef` field (version lives on the binding for now); pinned-`rev` authority URLs (the
  `BDP_SPEC_REVISION` stamp supplies these when wanted); install / rebind operations.

---

## Folded in from reflection-PR triage (2026-12-05, Donna)

Two issues from the `reflection`-labeled list were pulled into this increment because they bear directly
on what it lands:

- **#609 — relationship types in `BeadType` (was a real GAP).** As first landed, `BeadType` could not
  describe a relationship type (`type X is <modifiers> rel<F, T>`) — only `refines` + `bodySchema`, no
  endpoints, no RI/graph modifiers — so `bd reflect` / `bd type show` on a `Dependency`/`Blocks` edge was
  incomplete. **Modeled (Donna ruling, 2026-12-05) as a REFINEMENT, not a side-facet:**
  `type RelationshipType is BeadType { source?/target?: TypeRef, referentialIntegrity?: "cascade"|"dangle",
  unique?/acyclic?/symmetric?/reflexive?: bool }`. The first cut added a `relationship?: RelationshipFacet`
  field on `BeadType`; Donna: *"RelationshipType seems sooooo much more correct. We aren't using basic
  features of our type system to model our type system? Very suspect."* — so relationship-ness is a
  `BeadType` refinement, carried by `is`, like everything else ("use the type system to model the type
  system"). A type's DESCRIPTOR is a `RelationshipType` (rather than a plain `BeadType`) exactly when its
  lineage roots at core `rel`; the RelationshipType fields are inherited/narrowed down `refines` like any
  refined attribute. Refinement stays SINGLE — the `is Parent, acyclic rel<…>` comma form is one nominal
  parent + a relationship-structure restipulation (on the `RelationshipType` descriptor), not multiple
  inheritance (confirmed: Lumen and BDP both single-refinement). New core type path reserved (#608):
  `beadtype/relationship-type`.
  *Verified against `issue.lumen` (2026-12-05):* `rel` is the ROOT nominal base of the whole tree
  (`abstract type Dependency is unique rel<Issue, resource>` :262), never a second parent — every
  comma-form (`Blocks`/`ConditionalBlocks`/`ParentChild`) sits on a nominal parent that already carries
  `rel` via `Dependency`, so each is a restipulation (narrow endpoints + add `acyclic`); the pack itself
  says so (:283-286, 299). Field dimensions map 1:1: `referentialIntegrity: cascade` set at
  `ReadyAffecting` and inherited down (:290-291); `unique` at `Dependency`, inherited+preserved;
  `acyclic` as a LEAF-only restipulation (sits on neither `ReadyAffecting` nor `HardBlocking`, :283).
  **One inherited open dependency:** the `source`/`target`-narrows-down-`refines` rule rides
  `issue.lumen`'s own flagged question — "whether a refinement may narrow a parent rel's endpoints is a
  Lumen-scrub question" (:292, where `ReadyAffecting` narrows `resource`→`Issue`). RelationshipType mirrors
  the pack's INTENT and adds no new risk, but if the Lumen scrub rules endpoint-narrowing illegal, both
  `issue.lumen` and the RelationshipType `source`/`target` semantics change together.
- **#608 (+ #600 tail) — fixed core type paths stated & reserved.** Stated the LITERAL core type paths
  (`rel`/`beadtype`/`operation`/`channel`/`alias`/`capabilities`/`content`; `Bead`/`PackageMember` are
  abstract, no path) and RESERVED the `(core-authority, type)` identities — a client create/put that
  resolves to a reserved core system type is refused, so `isType` over a core system type never mixes in
  client data; a client's same-named type under its OWN authority is a distinct TypeRef and allowed. This
  resolves the `capabilities` vs `core/capabilities` disagreement (the `core/` form is wrong — the
  authority carries that role, never a path segment), and pins Operation/Channel identity (#600's ask;
  Alias/Capabilities get it here too).

## Status at the RC4 stamp (what was "still open", now resolved)

1. **Field naming — SETTLED + STAMPED.** Two distinguished base fields **`packageAuthority` +
   `memberName`** — the member's IDENTITY, NOT a `TypeRef` reference. The `MemberRef` question and the
   member-centric TypeRef-rename open are MOOT — TypeRef stays a type-only reference. The
   envelope-vs-identity `authority` concern (Lydia's #596) is resolved in the stamped `TypeRef` prose
   (`core.lumen` §TypeRef): the two are the one authority *concept* on two subjects, and a served
   `TypeRef` is NORMALISED to its ABSOLUTE form at the discovery boundary (#596 → A).
2. **The old type-as-value arm is DROPPED — STAMPED.** `core.lumen` states it outright: "There is NO
   nominal-type-as-value arm." Every use re-expresses as `Ref{to}` / a `BeadType` reference /
   `Scalar{format}` (`Url`/`DateTime`); reflect returns `[PackageMember]` beads, never inline type
   descriptors. It returns only if we later coin named scalar-refinement types.
3. **`JsonType` can't-process + SSRF semantics — STAMPED.** The opaque-passthrough rule and the
   pinned-trusted `$ref` / `$dynamicRef` / `$schema` / redirect resolution are now normative `core.lumen`
   prose on `JsonSchemaSource` (§1), with support capability-advertised.
4. **Conformance** — Connie owns the reflection conformance lane (the obligation-ledger + witness), and a
   v1 reflect subject + cases landed alongside #653; the "49/49" figure is the *core* profile, not the
   reflect profile.
5. **Sequencing** — the reflection core-wire pieces stamped in **RC4 (0.2.3)**, not the 0.3.0 interface
   pass. The **`extern.*` rename** (the open-bag `ffi.*` → `extern.*` prefix) is the remaining
   interface-pass change, still pending; it is independent of this increment.
