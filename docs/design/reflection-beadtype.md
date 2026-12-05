# Reflection surface — BeadSchema + the `BeadType` bead (v2, settled)

Rachel, 2026-12-05. Grounded in `bdp/specs/src/core/core.lumen @ eb47128b` and the yanked `TypeBead`
(`99d636fc`). **All four questions ruled by Donna 2026-12-05** — this is the design of record, pending
only where it lands and a couple of mechanism confirmations (end).

Ownership / lanes:
- **`BeadType` bead + reflection ops** → `stdlib.lumen` (a pack; mine, Shelly implements). Additive —
  `/sys` is a reserved first segment (core.lumen:284), so declaring the ops needs no core wire change.
- **`BeadSchema`/`TypeRef` surgery** → `core.lumen` = **Lydia's single-writer lane**. I DRAFT; route
  through Lydia to review + land (coordinate, not automerge).
- **`bdp-cli.md` §6/§7** (reflection-driven command-tree) → mine; these ARE the `extern.cli.*`
  projection attributes (the former `ffi.bdp.cli.*`). §1–§5/§10 + gate = Shelly's.

---

## The spine: one identity, two forms

A nominal type has **two forms of the same identity**, bridged by the self-describing def:

- **Externalized = `TypeRef` (`{ authority?, type }`).** Beads-agnostic, a global nominal name,
  **resolvable anywhere**, never assuming "this scope." Rides the wire, fills `BeadSchema`'s `TypeRef`
  arm, is handed around as a value. A resource's own type is this pair, unbundled into its envelope.
- **Internalized = `ref<BeadType>`.** The store-local graph pointer — pinnable, referential-integrity
  aware, what the refinement closure walks.
- **Bridge:** the `BeadType` bead carries its own `authority` + `type` as properties, so
  `ref<BeadType>` → externalize (read its `{authority,type}`) and `TypeRef` → internalize (resolve to
  the def) are inverse where both exist.

---

## #1 — BeadSchema: a closed structural AST that projects to a JSON Schema subset

The AST route is right; raw JSON Schema is never an input a *base* implementation must parse. Changes
from the live arm (core.lumen:547), all ruled:

- **DROP `Nominal`.** A type-as-value is either a **name** (`TypeRef`) or a **structure** (the
  structural arms) — no third thing; its open `refinement?` bag was a non-starter. (Closes the
  in-source open question at core.lumen:544.)
- **KEEP `JsonSchema { text }` as an advertised escape** — do NOT disallow advanced unconstrained-JSON-
  Schema uses; just don't require every implementation to support them. **Can't-process rule
  (Donna):** support is an advertised capability; an implementation that does not support a given
  `JsonSchema{text}` treats that value as **opaque pass-through** — it carries the body on read/write
  unchanged, performs **no** structural validation or projection of it, and **MUST NOT** claim it
  validated. It never rejects the resource for it. A producer discovers support via capability
  advertisement. (Advanced uses allowed; conformance floor stays small.)
- **ADD a closed refinement facet** so "100% structural" holds without an open bag: `Scalar` and
  `Array` gain a **fixed** constraint record (below). Enums stay `Union { options: [Literal] }`.
- **Fold `PropertyDeclaration` into the record arm**, and in BDP-type space call the members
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

## #2 — refinement is a bead-ism: `refines: ref<BeadType>`

One always-explicit carrier, no more implicit-in-the-path intra-authority vs `refines` cross-authority
split. **Refinement is a BEAD concept: there is no `ref<ResourceType>`; a bead type refines only
another bead type.** Content / registry types are never refined and never refine.

- `refines?: ref<BeadType>` — absent ⇒ a root. Soundness is the §2.1 inheritance rules unchanged:
  additive properties, narrowing-only override (never widen/drop), same-named child property must
  narrow — so `ref<Issue>` may hold a `Task`. Effective body = flatten(`refines` chain, base→leaf) ⊕ own.
- The value AST (`BeadSchema`) only ever **names** a parent (`TypeRef`) or carries **own** structure;
  nominal refinement lives on the bead, not inside `BeadSchema` (the other reason `Nominal` is gone).

---

## #3 — fast is-a without welding lineage to the address

**Edge-spelling and is-a-speed are orthogonal.** Take the graph-native edge AND keep is-a fast:

- **Authoritative edge:** `refines: ref<BeadType>` (above) — lives in the graph model.
- **Derived closure index:** the service walks the `refines` chain **once at type-definition write
  time** and materializes each type's **ancestor set** (transitive closure). Read-time is-a is an
  index lookup, never a per-query graph walk. Population is keyed on #types (dozens), not #resources;
  a pinned authority makes the closure immutable and cacheable.
- **Resource-level filtering:** denormalize each type's ancestor set onto its resources as an indexed
  array; `isType` (core.lumen:1308) becomes **array-contains** (GIN-indexable) — as fast as the old
  prefix scan, with **no compact-token path** and no qualified-name syntax (every node keeps its real
  identity; nothing is compressed).
- **"Deal with the not":** the denormalized closure answers is-a, **is-NOT-a** (∉ the set — the
  direction a pointer-walk would climb to root to prove), and the **authority-not-loaded** case (the
  set is stamped locally; no ref resolution needed) — all without touching the edge.

**Resolution `TypeRef → ref<BeadType>` is a PARTIAL function; its domain is exactly
"types whose authority is a resolvable BDP defining document."** Branch on Bead-vs-Content:
1. **authority absent** (relative) → local def lookup.
2. **authority = a BDP defining document** → resolve to the (possibly foreign-scope) def bead at
   `authority ⊕ sys/types/{type}`. Unreachable scope ⇒ a **soft ref**; the closure still answers is-a.
3. **authority = registry / plain URL (IANA, a schema URL) / duck-typed** → **no `BeadType`.** A
   terminal external identity: valid as a citation, matched by **exact identity only**, no `refines`,
   no closure, no structural introspection; body is Content (opaque) or the `JsonSchema{text}` escape.

So the refinement graph (`refines` + closure) is defined **only** over BDP-defining-authority bead
types; IANA / plain-URL / duck-typed types are externalized-only exact-match leaves outside it. The
externalized↔internalized bijection deliberately breaks for registry types — correctly, since you
never refine or introspect `application/json`. Resolution is a Types-layer capability, not core.

---

## #4 — the `BeadType` bead (`stdlib.lumen`)

```
type BeadType is Bead {
  /// This type's OWN authority — absolute in a def discovered under /sys/types; MAY be omitted
  /// in-document (the current document is then the authority). With `type`, this IS its global TypeRef.
  authority?: Authority

  /// This type's OWN global nominal name within `authority` — the externalized identity. Not a
  /// lineage path; the hierarchy lives in `refines` + the derived closure (#3).
  type:       PathString

  /// The refinement parent — a bead-ism: ref<BeadType>, bead types only. Absent ⇒ a root (#2).
  refines?:   ref<BeadType>

  /// True ⇒ not directly instantiable; a bead MUST use a concrete (leaf) type.
  abstract?:  bool

  /// This type's body as a 100%-structural BeadSchema (a Record for a bead). Replaces the old
  /// `properties: [PropertyDeclaration]` — one AST, one projection (#1).
  bodySchema: BeadSchema

  /// SERVICE-DERIVED: the transitive `refines` closure (ancestor TypeRefs), the is-a index (#3).
  /// `computed` — never authored; revision-transparent.
  ancestors:  [ TypeRef ]   // computed
}
```
Downstream (Lydia/Shelly, after this lands): the read-only `/sys/{types,operations,channels}` roots
return `rep<BeadType>` / `rep<Operation>` / `rep<Channel>`. `Operation` and `Channel` are already core
definitional beads; `BeadType` is the new stdlib one for nominal bead types.

---

## Still open (small)

1. **Housing** — where this doc lands: `bdp/docs/design/`, `lumen/docs/design/`, or working notes?
   (The BeadSchema changes go to Lydia as a proposal regardless; I won't touch `core.lumen` directly.)
2. **Confirm def addressing** — `authority ⊕ sys/types/{type}` as the canonical resolve target.
3. **`JsonSchema{text}` can't-process semantics** — the opaque-passthrough rule above, to be written
   into the spec prose + an advertised capability flag.
4. **Conformance author** — unassigned (Donna's call; not blocking authoring).
