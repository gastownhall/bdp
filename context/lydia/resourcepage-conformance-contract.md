# Contract: `ResourcePage` conformance for `list` / `revisions`

**Scope:** the reads half of the #487 lockstep. Defines exactly what the generated
read-schema pin (`get`→`Resource`, `list`/`revisions`→`ResourcePage`) requires of (a) the
conformance gate's response-shape case and (b) both subjects' `do_list`.

**Source of truth:** `specs/src/core/core.lumen` on branch `lydia/caps-reads-staging` (#487).
Line numbers below are against that branch.

**Owners:** the gate response-shape case + the bdp subject `do_list` belong to the
conformance-gate owner; the `bdp-rs` `do_list` belongs to the `bdp-rs` owner; the pinned
spec is the Core spec owner's.

---

## 1. The pinned wire contract (what #487 fixed in the spec)

- **`get` → `Resource`**, **`list` / `revisions` → `ResourcePage`**; success `200`, media type
  `application/json` (core.lumen:155, :1214, :1235).
- **`ResourcePage`** (:672) = `{ items: [Resource], cursor: Cursor, head?: bool }`; **required
  `[items, cursor]`**. It is the concrete `Page<Resource>` the reads' `snapshot<Resource>`
  nature realizes as — the generic `Page<T>` (:661) leaves `items` open; `ResourcePage` pins it.
- **`Resource` = `rep<any>`** (:222) — a full representation, i.e. the `rep` envelope (:199):
  `id`, `type`, `body` **always present**; `authority?`, `metadata?`, `provenance?`,
  `createdAt?`, `storageClass?`, `retired?` optional (`rep` normative). `body` is the typed
  payload (`any` for an untyped `Resource`).
- **`Cursor is string`** (:631) — opaque, bound to this one stream + the selection it came from.

**The crux:** each element of `items` is a **full representation**, *not* a bare `ResourceId`/ref
and *not* an ids-only array. That is the contract hole #487 closed — both impls were returning
bare refs for `list` and staying green because no check read the element shape.

---

## 2. Acceptance criteria (what "conformant" means)

A conformant `list` / `revisions` `200` body MUST satisfy:

- **C1 — page shape.** A JSON object with `items` (array) and `cursor` (string); `head` an
  optional boolean; no other required members. Validates against
  `#/$defs/ResourcePage` (schema) / `#/components/schemas/ResourcePage` (OpenAPI).
- **C2 — element is a representation.** Every `items[*]` validates against `Resource` (`rep`):
  at least `id`, `type`, `body` present. A `ResourceId`/ref element, or an ids-only array body,
  is **non-conformant**.
- **C3 — projection.** With a selection param present (`select` / `include` / `omit` / `expand`),
  each item is the *projected* representation (subtrees included/omitted, named refs expanded).
  `type` and `id` are **never dropped**, even under `omit` (selector normative, :1248). Absent
  selection ⇒ the full representation.
- **C4 — `revisions` specifics.** Items are the revision representations in history order. A
  tombstone revision is a valid member: an untyped `Resource` (`rep<any>`, `body: null`,
  `retired: true`) per the `rep` normative. ids-only is reachable **only** as a `select`
  projection — it is **not** a default and **not** `list`'s shape.
- **C5 — transport.** `page`-only. `format=jsonl` or `sse` faults `400`; the `200` page body is
  the `ResourcePage` (:636).
- **C6 — floor controls honored.** `after` (resume), `limit` (window) and `format` must be
  *acted on*, not silently ignored; silently returning the whole set from the start is the
  non-conformant silent-failure class (`ReadRequest` normative, :643).

C1–C2 are the new teeth. C3–C6 restate existing obligations the pin now makes machine-readable.

---

## 3. The gate response-shape case (conformance-gate owner)

Add a case that drives the live subject and validates the `list` and `revisions` `200` bodies:

- **Positive:** body validates against `ResourcePage`, **and** `items[0]` (when the window is
  non-empty) validates against `Resource` (`rep` — has `id`/`type`/`body`). It must actually
  *read the element shape*, not merely assert `items` is an array — reading only the page
  envelope is what let the hole hide.
- **Negative witness (anti-vacuity):** a bare-ref body — `items` of `ResourceId` strings, or a
  top-level ids array — must **fail** this case. Pair the positive with this so the case reds the
  pre-flip subject and greens the flipped one. (Avoids the honest-by-accident trap: a case tested
  only on its passing side.)
- **Keying:** `op/list/response-shape`, `op/revisions/response-shape` (or the lane's convention).
  **No denominator move** — response-shape assertions over existing ops; the OpenAPI `paths`
  block is unchanged (13 ops / 9 paths).
- Optional: a `get` response-shape case (`get` → `Resource`, single `rep`, *not* paged; mind the
  tombstone case — a pinned `get` of a tombstone yields `rep<any>` `body: null`, :155/`rep`).

This case is what makes #487's read-schema pin *bite*; without it the contract is pinned but
unenforced.

---

## 4. The subject `do_list` flips (bdp subject → gate owner; `bdp-rs` → `bdp-rs` owner)

- **`do_list` MUST return a `ResourcePage`:** `items` = the current resources as full `rep`
  representations (envelope + `body`), each projected per the request's selection; `cursor` =
  the resume token; `head` optional. **Not** `Vec<ResourceId>` / `Vec<WireResourceId>`.
- **`do_revisions` is already Page-framed with full-rep elements** (per the capability-reads
  adjudication — only `do_list` is non-conformant). No change expected; **verify** it emits
  `ResourcePage`-shaped bodies (items are `rep`s) and leave it.
- **`bdp-rs` consumer fan-out:** the wire contract is `ResourcePage`, so the client decodes
  `WirePage<rep>` not `WirePage<WireResourceId>`, and the CLI `print_refs` path / the ~126
  consumer call sites move with it (per the adjudication's narrow-fix note). The in-tree model
  to follow is `do_revisions` / `resource_from_row`.

---

## 5. What this is NOT (guard against over-reading)

- **Not an ids-only default.** `list` has no ids-only shape; ids-only exists only as a `revisions`
  `select` projection. (Corrects the earlier refs-default misread — `ids-only` occurs only at
  core.lumen:1223/1228, both under `revisions`.)
- **Not a Core type change.** `Resource` / `Page` / `Cursor` are untouched; `ResourcePage` is the
  *named* concrete `Page<Resource>`. No new op, path, or denominator.
- **Not a fast-follow.** The spec authority ruled (2026-12-01) that §3 + §4 ride **in** the #487
  lockstep, not after it.

---

## 6. Lockstep bundle (all land together on the spec authority's word)

| Part | Owner | Status |
|------|-------|--------|
| a. #487 spec — caps + read-schema pin | Core spec owner | staged (`lydia/caps-reads-staging`) |
| b1. gate marker 11→13 + cap-surface registration | gate owner | done (`connie/caps-reads-gate` @ `0084f8d8`, no PR yet) |
| **b2. gate response-shape case (§3)** | gate owner | **this contract** |
| **c. bdp subject `do_list`→ResourcePage (§4)** | gate owner | **this contract** |
| **d. `bdp-rs` `do_list`→ResourcePage (§4)** | `bdp-rs` owner | **this contract** |

`#487` + `connie/caps-reads-gate`'s caps commit go green without §3/§4 (the pin adds no gate red),
so §3/§4 are what bind the subjects to the pinned contract. They land in the same lockstep, not
after.
