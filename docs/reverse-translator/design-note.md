# Reverse translator design note — OpenAPI 3.x + JSON Schema → Lumen

**Status:** tooling (not a normative spec change). Target is **Lumen** (the source-of-truth
form); BDP falls out of the existing forward `lumen → openapi/jsonschema` generators for free
once we have Lumen.

**Tool:** [`scripts/openapi-to-lumen.py`](../../scripts/openapi-to-lumen.py).
**Conformance harness:** [`scripts/openapi-to-lumen-roundtrip.py`](../../scripts/openapi-to-lumen-roundtrip.py).

---

## 1. The forward direction we are inverting

Two deterministic emitters make up the forward path (both in `scripts/`):

- **`lumen-to-jsonschema.py`**: lowers Lumen `type` declarations → a JSON Schema 2020-12
  `{$schema,$id,$defs}` bundle. Operations are skipped here.
- **`lumen-to-openapi.py`**: reads `## op` declarations carrying `/// openapi = {…}` hints →
  an OpenAPI 3.1.1 document. The component schemas are **not** regenerated from the Lumen arg;
  they are read verbatim from `specs/generated/schema/core.schema.json` and the only rewrite is
  `#/$defs/` → `#/components/schemas/`.

So a generated `core.openapi.json` is a mechanical transcription of two things: the
`/// openapi` hints (→ `paths`) and the lowered type bundle (→ `components.schemas`).

### The pivotal property

**O0's component schemas are already in `lumen-to-jsonschema`'s canonical normal form** — they
were produced *by it*. Therefore the reverse does **not** need to recover the Lumen *source
constructs*; it only needs to be a faithful inverse of the lowered *output forms*. Because both
directions pass through the same deterministic emitter, JSON key order and array order fall out
for free: if the reverse emits Lumen whose re-lowering has the same (key, value) content, the
emitter re-serialises it in the same order. This is why the round-trip can be exact on O even
while L drifts.

---

## 2. Forward rule → inverse (types / JSON Schema)

Every shape in `core.schema.json` (113 defs) maps to exactly one canonical Lumen emission. The
inverse targets the *lowered form*, so it is total over the shapes the forward can produce.

| JSON Schema form (O0) | Canonical Lumen emission (L1) | Re-lowers to |
|---|---|---|
| `{type:string}` | `type X is string` | same |
| `{type:string, format:F}` | `type X is string { format: "F" }` | same (refinement → `base.update`) |
| `{type:string, pattern:P}` | `type X is string { pattern: "P" }` | same |
| `{type:integer/number/boolean}` | `type X is integer/number/bool` | same |
| `{$ref:Y}` (+desc) | `type X = Y` | `{$ref:#/$defs/Y}` |
| `{type:array, items:I}` | `type X = [ inv(I) ]` | same |
| `{type:object, properties, required, additionalProperties:false}` | `type X { f: T, g?: U }` | `lower_inline_record` |
| `{…, additionalProperties:true}` | `type X { …, ...: any }` | open record |
| `{enum:[strings]}` | `type X = "a" \| "b"` | string-enum |
| `{oneOf:[…]}` (no discriminator) | `type X = A \| B \| …` | general union |
| `{oneOf:[…], discriminator:{propertyName:"kind"}}` | `type X = union { Tag { … } … }` | `lower_du` |
| `{allOf:[{$ref:Base},{object}]}` | `type X is Base { narrowing }` | `is`-with-narrowing |

**Property type inversion** (the `inv(·)` used inside records/arrays/unions):
`$ref`→name, `{type:string}`→`string`, `{}`→`any`, `{type:null}`→`null`,
`{const:"c"}`→`"c"`, inline `{enum:[…]}`→`"a" | "b"`, inline object→`{ … }`,
`{type:string,format:"uri"}`→inline `string { format: "uri" }`.

**Discriminated-union arms.** `lower_arm` is the fingerprint we invert:
- it appends `kind:{const:kebab(Tag)}` as the **last** property and forces `required = ["kind",
  …]` (kind **first**). We recover `Tag` by PascalCasing the kebab const and assert
  `kebab(Tag)==const` (else fall back).
- a bare `$ref` arm (a sub-union) inverts to a bare `TargetName` arm.

**Open unions** (`/// jsonschema = { open = true }`). The forward projects a declared-open union
into a shape with an extra escape arm: for a value enum, `{type:string, not:{enum:[known]}}`;
for a record union, `{type:object, required:["kind"], properties:{kind:{type:string,
not:{enum:[known]}}}}`. The reverse **detects that escape arm**, drops it, and re-emits
`/// jsonschema = { open = true }` plus the union of the remaining (strict) arms. Re-forwarding
re-projects the identical escape arm. (`IdentityBasis` and `Outcome` are the two open unions in
core.)

---

## 3. Forward rule → inverse (operations / OpenAPI paths)

`build_operation` assembles one operation from a `/// openapi` hint; the literal path comes from
a hardcoded `ROUTES[operationId]` table, **not** from the hint. The reverse reads each
`paths.<path>.<method>` operation and rebuilds the hint:

| Operation field (O0) | Hint field reconstructed | Notes |
|---|---|---|
| `operationId` | `operationId` | path need not be parsed — `ROUTES[operationId]` re-derives it |
| the method key (`get`/`post`/…) | `method` (upper-cased) | |
| `tags` | `tags` | |
| `summary` | `/// description:` line (set = summary) | fixpoint: `summary = desc.split('. ')[0][:120]`, and a stored summary already satisfies that |
| each `parameters[]` entry | `params.<key> = { in, name?, schema?, required }` | order preserved |
| `requestBody` | `request = { contentType, schema? }` | |
| a response with `description=="success"` | `success = { status, contentType?, schema? }` | `application/json` omitted (it is the default) |
| a response `application/problem+json`+`Problem`, `description=="problem"` | `problem.status += [code]` | |
| any other response | `responses[] += { status, schema?, description }` | O0 order preserved |
| `headers` on the 2xx responses | `responseHeaders = { … }` | taken once; forward re-attaches to every 2xx |

Response buckets are re-emitted so the forward re-merges them in its fixed
**success → responses → problem** order, reproducing O0's response-key order.

---

## 4. Recoverable vs. lost (why L1 is only *very similar* to L0)

The forward is lossy; the reverse recovers only the OpenAPI-observable surface and emits a flat
canonical normal form. What is **unrecoverable from OpenAPI alone**, and therefore the shape of
the L0→L1 drift:

1. **Refinement chains / `ref<T>`,`pinned<T>`,`unpinned<T>`** — all erase to `ResourceRef`. L1
   says `= ResourceRef`; the pinned-ness and the carried `T` are gone.
2. **`is`-hierarchies** — a scalar newtype `type IssueId is string` and a plain `string` both
   lower to `{type:string}`; L1 cannot tell a domain newtype from a bare string unless a
   refinement or `$ref` survived.
3. **`rel<F,T>` relationships** — lower to a bare `$ref` to the `rel` base; the endpoints erase.
4. **The package/member model** — not represented in OpenAPI; L1 is flat.
5. **Generic type variables** (`T`,`E`,`F`) — erase to `any` (`{}`).
6. **Tag unions that collapsed to an `enum`** — L1 re-emits a string enum, not a nullary-tag
   `union {}`.
7. **Param/inline types that `schema_ref` degraded to `{}`** — array params (`[JsonPointer]`),
   inline param enums (`"sync"|"async"`): the forward's *param* schema resolver only handles
   `$ref`/primitive/quoted-literal, so lists and complex exprs become `{}`. L1 reproduces the
   `{}` (so O round-trips) but the param's real type is lost.
8. **`pathItem`, `/// bdp`, `/// normative`, non-first-sentence of `/// description`** — ignored
   by the forward, so absent from O0 and from L1.

None of these breaks the O-fixpoint: the reverse reproduces the *lowered/degraded* form, so
re-forwarding yields identical OpenAPI. They are exactly the drift that makes L1 a *normal form*
of the OpenAPI rather than a reconstruction of L0.

---

## 5. The round-trip invariant (acceptance criterion)

Starting from a Lumen doc **L0 that we generated**:
`L0 --fwd--> O0 --rev--> L1 --fwd--> O1`.

1. **O1 must be byte-identical to O0.** The reverse recovered everything OpenAPI-observable, so
   re-forwarding is a fixpoint. `O1 ≠ O0` ⇒ a bug in the forward backend or the reverse. This
   doubles as a conformance test for the `lumen → openapi/jsonschema` backend.
2. **L1 is *very similar* to L0, not identical** (§4). From L1 on it is a true fixpoint:
   `rev(fwd(L1)) === L1` exactly. The harness verifies this idempotence.

The harness re-forwards L1 honestly: it regenerates the schema bundle with
`lumen-to-jsonschema.py(L1)` and runs `lumen-to-openapi.py(L1)` against *that* bundle (in a
scratch tree, because the openapi emitter reads the bundle from a fixed path), then diffs
`paths`, `components.schemas` and `info` against O0.

### MVP (beads v0) has no L0

The v0 OpenAPI was **not** emitted by our forward translator, so there is no L0 to compare.
The dev signal is instead the **gap**: induce `L_v0 = rev(O_v0)`, re-forward `O_v0' =
fwd(L_v0)`, and measure how far `O_v0'` is from `O_v0`. That gap is the worklist of what our
Lumen/OpenAPI model cannot yet express about the real beads protocol — the main deliverable's
value. See [`v0-gap-report.md`](v0-gap-report.md).
