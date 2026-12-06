# beads v0 gap report — the model-growth worklist

The MVP: induce `L_v0 = reverse(O_v0)` from the beads v0 HTTP OpenAPI, re-forward
`O_v0' = forward(L_v0)`, and measure how far `O_v0'` is from `O_v0`. The v0 OpenAPI
was **not** emitted by our forward translator, so there is no round-trip fixpoint to
expect — **the gap is the deliverable**: it is the worklist of what our Lumen /
forward-translator model cannot yet express about the real beads protocol.

- **Input:** `internal/httpapi/spec/openapi.v0.yaml` (beads repo) — OpenAPI 3.0.3,
  hand-written, 41 paths / **47 operations** / **106 component schemas**.
- **Induced:** [`v0-induced.lumen`](v0-induced.lumen) — 106 types + 47 operations,
  flat canonical normal form.
- **Tool gaps reported:** 773 (every unexpressible construct, from the tool's own
  `GAPS:` report).

## Headline recovery

| dimension | recovered | note |
|---|---|---|
| **operations** | **47 / 47** operationIds preserved | every op induced and re-forwarded |
| **operation paths** | **0 / 41** literal paths | forward routes a foreign `operationId` to `/-/<id>`; real paths (`/v0/beads/issues:claim`) are table-only (see **A1**) |
| **component schemas (structural)** | **88 / 106** | identical once the known-lossy dimensions below are set aside (descriptions, vendor pins, bounds, forced-closed records) |
| **component schemas (byte-exact)** | 0 / 106 | every v0 schema carries field-level descriptions, which the model cannot represent (**A3**) — this one dimension alone blocks byte-exactness everywhere |

So the **structure** of the protocol — records, fields, requiredness, unions, refs,
operations, request/response wiring — comes back cleanly (88/106, 47/47). The residue
is a small, well-defined set of model features the Lumen/forward path is missing.

## The worklist (what to ADD to express the real beads protocol)

Ordered by leverage. Counts are occurrences in the v0 induction.

| # | gap | occ. | what it needs |
|---|---|---|---|
| **A1** | **Literal path not in the op hint.** The forward's path comes from a hardcoded core `ROUTES` table; a foreign `operationId` falls back to `/-/<id>`, so no real v0 path survives. | 47 | Carry the literal path template in `/// openapi` (the forward's own comment already flags this as "a later spec pass"). Highest leverage — it is the whole paths dimension. |
| **A2** | **Weak param/response schema resolver.** `schema_ref` handles only `$ref` / primitive / quoted-literal / `AbsoluteHttpUrl`; array params (`items`), string `format`, inline `enum`, numeric bounds and `default` all degrade to `{}`. | 105 | Let params/responses reuse the full JSON-Schema lowering, or reference named component schemas, instead of the thin resolver. |
| **A3** | **No field-level descriptions.** Lumen records carry a type-level `/// description` only; every per-field doc is dropped. | 442 | A per-field doc surface in the record grammar + lowering to the property's `description`. Biggest single fidelity loss. |
| **A4** | **Records are always closed.** The forward emits `additionalProperties:false` on every object; a v0 object that omits `additionalProperties` (open by default) cannot be reproduced. | 68 | An explicit open/closed/omit distinction in the record model (today only `...: any` → `additionalProperties:true`). |
| **A6** | **Problem responses are one fixed shape.** The `problem.status` bucket hardcodes `application/problem+json` + the `Problem` schema + description `"problem"`; a problem response with its own summary (every v0 4xx) or a non-`Problem` error body is not representable. | 54 | Let a problem/fault response carry a schema and a description. |
| **A5** | **No typed map.** `additionalProperties: <schema>` (e.g. `metadata: map<string, MetadataValue>`) has no Lumen form; only the untyped open record `...: any`. | 4 | A `map<K,V>` type (lowers to `additionalProperties: <schema>`). Structurally important — metadata/label maps. |
| **A7** | **Array / numeric bounds dropped.** `minItems`/`maxItems` on arrays, `minimum` on numbers (in both schemas and params). | 10+ | Array/number refinements that also survive the param resolver (ties to **A2**). |
| **A8** | **OpenAPI 3.0 `nullable`.** | 1 | Map `nullable:true` to a `T | null` union on read. |

### Minor / mechanical
- Open records emit an empty `properties: {}` the source omits (harmless, cosmetic).
- An inline `{type:string, enum:[…]}` recovers its **values** as a Lumen enum, but the
  companion `type:string` is not reproduced (a Lumen enum lowers to a bare `{enum}`).

## Correctly OUT of the model (not worklist — do not "fix")
- **`x-go-type` / `x-go-type-import`** vendor extensions (53 occ.) — Go-codegen pins,
  intentionally dropped; they are the beads server's build concern, not the protocol.
- **`components.parameters` / `responses` / `securitySchemes`**, `info` envelope,
  `openapi` version, `jsonSchemaDialect` vs `x-bd-source` — generator identity and
  deployment posture; expected to differ.

## How this serves "VASTLY accelerating" the bridge

The 88/106 structural recovery means the induced `v0-induced.lumen` is already a usable
first-draft Lumen model of the live beads surface; the worklist above (A1–A8) is the
*exact, finite* set of model extensions needed to make it faithful. Each row is a
concrete spec/tooling task with a measured payoff, and re-running
`openapi-to-lumen.py` + the diff re-measures progress after each one lands.

> Relationship to Brianna's `brianna/v0-bridge-doc`: her `docs/v0-bridge/induced/*.lumen`
> are **hand-authored** rich as-built spec docs (the induced→enhanced→idealized method).
> This file is the **mechanical** induction + measurement. They are complementary: the
> hand authoring is where judgment about the *enhanced/idealized* target lives; the tool
> is the deterministic baseline and the progress meter.
