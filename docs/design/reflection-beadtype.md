# Reflection surface — the `Definition` base, `BeadSchema`, and the `bd reflect` surface (v3, converged)

Rachel, 2026-12-05. Grounded in `bdp/specs/src/core/core.lumen @ eb47128b`, the yanked `TypeBead`
(`99d636fc`), and the superseded `experimental/package.lumen` (the prior Package/Definition design).
**Converged with Donna 2026-12-05** across the reflection design dialogue — this is the design of
record and the proposal to Lydia for the core-wire pieces.

**What v3 adds over v2:** a `Definition` **base** bead type the three kinds refine; the
identity/binding/id-space model (`/sys/reflection/<binding>/…`); `authority` as a plain **URL** (the
spec's own, for now); the `bd reflect` operation surface; and the explicit **core-wire increment**
this now requires. `package.lumen`'s `Package` bead is **superseded** — a plain authority URL does its
job, the binding node does the registry's.

---

## Lanes / where each piece lands

- **Core (`core.lumen`) — Lydia's single-writer lane; I DRAFT, route, coordinate (not automerge):**
  the `Definition` base + its three refinements; the re-parent of `Operation`/`Channel` from
  `is Bead` → `is Definition`; `BeadType` **in core** as `is Definition` (Donna 2026-12-05 — it
  belongs with its siblings); the `BeadSchema` surgery (§1). **These are wire-affecting** (new base
  fields, changed lineage/projection on `Operation`/`Channel`), so they ride the reflection
  **core-wire increment** (the 0.3.0 interface pass, alongside the `extern.*` rename) — NOT rc4's
  bugs-only line. Donna has accepted the wire bill.
- **stdlib (`stdlib.lumen`) — mine, next to the alias ops:** the `reflect` operation(s) (§6).
- **`bdp-cli.md` §6/§7 — mine:** the `bd reflect` command surface = the `extern.cli.*` projection of
  the reflect op.
- **The `/sys/reflection/<binding>/…` id-space + binding node (§5)** — reflection-surface convention
  (mine), over def beads whose bead *types* core defines.

---

## The model in one picture

- **Global identity = `{ authority, name }`.** `authority` is a **URL** (for now, the defining spec
  document's own URL in the bdp repo; `Authority = ResourceRef`, core.lumen:289). It is what a
  `TypeRef` carries and what every `Definition` self-describes — resolvable/citeable anywhere, never
  assuming "this scope." A resource in the wild carries `type: { authority: <core.lumen URL>, name }`
  — it cites the very document that defines it ("the specification is the authority", literalized).
- **Local binding = a throwaway alias** the importer assigns (`import <URL> as issue`): compact,
  disambiguates duplicate names across authorities, and lets two versions of one authority bind to
  different names. **Immaterial and rebindable** (Donna).
- **BeadID = a local address**, `/sys/reflection/<binding>/ns…/name`. Because the binding is throwaway,
  **the id is an address, not identity** — so anything persistent/cross-scope (a stored `refines`, a
  resource's `type`, any wire `TypeRef`) carries the **global `{authority, name}`**, never the local
  id. Rebind = a local re-home the service re-resolves.

---

## §0 — the `Definition` base (core; sealed)

```
type Definition is Bead {
  authority?: Authority    // the pack's global identity — a URL (the spec doc, for now); omitted in-document
  name:       PathString   // the def's global nominal name within `authority`; for a BeadType this is the `type` a TypeRef cites
}                          // abstract — a concrete def is always one of the three below

type BeadType  is Definition { refines?: ref<BeadType>, abstract?: bool,
                               bodySchema: BeadSchema, ancestors: [TypeRef] /* computed */ }
type Operation is Definition { signature: Signature, implementation?: any,
                               pure?: bool, safe?: bool, idempotent?: bool, atomic?: bool }
type Channel   is Definition { pushSchema?: BeadSchema, pullSchema?: BeadSchema,
                               direction: "source"|"sink"|"duplex", retention: Retention,
                               cardinality: "single"|"broadcast" }
```

- **Sealed to the three** — BDP has exactly three definitional kinds; a closed axis, not an extension
  point.
- **Why a base, not a union:** `ref<Definition>` / `set<ref<Definition>>` only typecheck if
  `Definition` is a **nominal bead type** — a `ref` targets a nominal type (so the is-a closure
  applies), not a bare structural union. And the base factors the shared `{authority, name}` instead
  of repeating it per kind.
- **The payoff (Donna's clincher):** "all definitions from an authority" is one filter —
  `isType Definition` + `authority == X` — **binding-independent and version-robust** (it catches
  every binding of X). This is why `authority`/`name` sit on the base: every def self-describes.
- **Refinement stays type-only.** `Definition` does NOT make ops/channels refinable: `refines` is
  `ref<BeadType>`, bead types only; ops/channels never refine. The base is identity + the all-defs
  handle, nothing more.
- **Re-parent:** `Operation` and `Channel` move from `is Bead` (core.lumen:590, 790) to
  `is Definition`, gaining the inherited identity; `BeadType` joins them in core (was headed for
  stdlib in v2).

---

## §1 — BeadSchema: a closed structural AST that projects to a JSON Schema subset

The AST route is right; raw JSON Schema is never an input a *base* implementation must parse. Changes
from the live arm (core.lumen:547), all ruled:

- **DROP `Nominal`.** A type-as-value is either a **name** (`TypeRef`) or a **structure** (the
  structural arms) — no third thing; its open `refinement?` bag was a non-starter. (Closes the
  in-source open question at core.lumen:544.)
- **KEEP `JsonSchema { text }` as an advertised escape** — do NOT disallow advanced
  unconstrained-JSON-Schema uses; just don't require every implementation to support them.
  **Can't-process rule (Donna):** support is an advertised capability; an implementation that does not
  support a given `JsonSchema{text}` treats that value as **opaque pass-through** — carries the body on
  read/write unchanged, performs **no** structural validation or projection of it, **MUST NOT** claim
  it validated, and never rejects the resource for it. A producer discovers support via capability
  advertisement.
- **ADD a closed refinement facet** so "100% structural" holds without an open bag: `Scalar` and
  `Array` gain a **fixed** constraint record (below). Enums stay `Union { options: [Literal] }`.
- **Fold `PropertyDeclaration` into the record arm**; in BDP-type space the members are
  **properties** (Donna's term), carrying `required` + the access mode.

```
union BeadSchema =
    Scalar  { of: "string" | "number" | "bool" | "bytes",
              constraints?: { min?: number, max?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
  | Literal { value: any }
  | Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly" } ], open: bool }
  | DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
  | Union   { options: [ BeadSchema ] }
  | Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer } }
  | Set     { element: BeadSchema, on?: [ LocalName ] }
  | TypeRef { to: TypeRef }
  | JsonSchema { text: string }          // advertised escape; opaque-passthrough if unsupported
```

Closed and structural but for the one advertised escape → implementable floor, and it still projects
byte-identically to the frozen JSON Schema subset for external consumers.

---

## §2 — refinement is a bead-ism: `refines: ref<BeadType>`

One always-explicit carrier; no implicit-in-the-path vs `refines` split. **Refinement is a BEAD
concept: there is no `ref<ResourceType>`; a bead type refines only another bead type.** Content /
registry types are never refined and never refine.

- `refines?: ref<BeadType>` — absent ⇒ a root. Soundness is the §2.1 inheritance rules unchanged:
  additive properties, narrowing-only override (never widen/drop), same-named child property must
  narrow — so `ref<Issue>` may hold a `Task`. Effective body = flatten(`refines` chain, base→leaf) ⊕ own.
- The value AST (`BeadSchema`) only ever **names** a parent (`TypeRef`) or carries **own** structure;
  nominal refinement lives on the bead, not inside `BeadSchema` (the other reason `Nominal` is gone).

---

## §3 — fast is-a, and resolution via the binding

**Edge-spelling and is-a-speed are orthogonal.** Take the graph-native edge AND keep is-a fast:

- **Authoritative edge:** `refines: ref<BeadType>` (§2) — lives in the graph model.
- **Derived closure index:** the service walks the `refines` chain **once at type-definition write
  time** and materializes each type's **ancestor set** (transitive closure). Read-time is-a is an
  index lookup, never a per-query graph walk. Population is keyed on #types (dozens), not #resources.
- **Resource-level filtering:** denormalize each type's ancestor set onto its resources as an indexed
  array; `isType` (core.lumen:1308) becomes **array-contains** (GIN-indexable) — as fast as the old
  prefix scan, with no compact-token path and no qualified-name syntax.
- **"Deal with the not":** the denormalized closure answers is-a, **is-NOT-a** (∉ the set), and the
  **authority-not-loaded** case (the set is stamped locally; no ref resolution) — all without touching
  the edge.

### Resolution `TypeRef → BeadType` — a `get` through the binding (partial)

1. **authority absent** (relative) → the current/default binding → `get /sys/reflection/<default>/<type>`.
2. **authority = a locally bound URL** → reverse-lookup the URL among the `/sys/reflection/<binding>`
   nodes (each carries `{authority, version}`) → `<binding>` → `get /sys/reflection/<binding>/<type>`.
   (Several versions bound ⇒ select by version.)
3. **authority = an unbound / foreign / registry URL** (IANA, a schema URL, duck-typed) → **not
   resolvable to a local `BeadType`.** A terminal citation: exact-identity match only, no `refines`,
   no introspection. The denormalized ancestor closure (stamped on local resources) still answers
   is-a without resolution.

So resolution is a pure lookup + `get` — no `Package` graph, no authority→Package table (the binding
node **is** the table). It is a reflection-layer capability, not a core primitive. Ops/channels have no
analogous externalized reference — they are reached by plain `ref<Operation>`/`ref<Channel>` (id), and
self-describe `{authority, name}` via the base for authority-scoped enumeration.

---

## §5 — identity, binding, and the id space

```
/sys/reflection/<binding>/<ns…>/<name>     // a def's local BeadID — <ns…> variable-depth
/sys/reflection/<binding>                   // the binding node — a bead carrying { authority: URL, version }
```

- `<binding>` is the throwaway local alias; kind is a **facet** (which refinement of `Definition`),
  not a path segment — one namespace per binding, a name resolves to one declaration.
- The binding node at `/sys/reflection/<binding>` **is** the binding record (`{authority, version}`);
  defs are its children. No separate `sys/bindings` table.
- `/sys/` keeps reflection infra from colliding with user beads (`sys` reserved, core.lumen:284);
  `reflection` (the noun / parked beads) is distinct from `bd reflect` (the verb).
- Local/ad-hoc authority (relative) → reserved `-` binding (`/sys/reflection/-/…`), matching the
  action fence's reserved `-` segment.

---

## §6 — the `bd reflect` surface (stdlib)

One pure stdlib operation, filters, a concrete `[Definition]` return:

```
reflect(authority?: Authority, kind?: "type" | "operation" | "channel")   // pure, safe
    returns [Definition] fails Problem
```

| CLI | call | returns |
|---|---|---|
| `bd reflect` | `reflect()` | all defs, all authorities |
| `bd reflect --authority <id>` | `reflect(authority)` | all defs for one authority |
| `bd reflect types [--authority <id>]` | `reflect(kind: "type", …)` | `[BeadType]` |
| `bd reflect operations [--authority <id>]` | `reflect(kind: "operation", …)` | `[Operation]` |
| `bd reflect channels [--authority <id>]` | `reflect(kind: "channel", …)` | `[Channel]` |

- The `Definition` base is what lets this be **one op** with a `[Definition]` return (sealed ⇒
  exhaustively matchable), not three ops + a client-side merge.
- `--authority` filters on the def body's `authority` (§0) — binding-independent. Accepts the authority
  URL; a binding name is a cheap client-side resolve.
- Pure/safe, rides `call` — **no new wire protocol** (the wire bill is the `Definition`/re-parent in
  core, not the op).
- `capabilities` stays `bd show sys/capabilities` — not under `reflect`.

---

## Deferred / retired

- **Retired:** the `Package` bead + install-graph + `dependsOn`/semver resolution (`package.lumen`).
  A plain authority URL replaces `Package`; the binding node replaces the registry.
- **Deferred:** cross-authority (foreign, unbound) `TypeRef` resolution to a live def; `version` as a
  `TypeRef` field (version lives on the binding for now); pinned-`rev` authority URLs (the
  `BDP_SPEC_REVISION` stamp supplies these when wanted); install / rebind operations.

---

## Still open (small)

1. **Field naming** — `Definition.name` (general) vs v2's `BeadType.type`. I propose `name` on the
   base; for a BeadType it is exactly the `type` a `TypeRef` cites. Lydia's call within the core edit.
2. **`JsonSchema{text}` can't-process semantics** — the opaque-passthrough rule (§1), into spec prose
   + an advertised capability flag.
3. **Conformance author** — unassigned (Donna's call; not blocking authoring).
4. **The core-wire increment's version label + sequencing with the `extern.*` rename** — both ride the
   interface pass; Lydia/Donna sequence.
