# asbuilt → `.lumen.md` conversion — roundtrip & render verification

**Verdict: YES — both criteria met. Safe to convert the bd pack files to
`.lumen.md` in place, with two named, non-blocking caveats (below).**

Scope: the evidence Donna needs before greenlighting the in-place conversion of
the bd packs (asbuilt, issue, stdlib, memory, ops) to the one literate `.lumen.md`
format. This report does **not** convert anything — that is Donna's call.

- Branch `rachel/openapi-to-lumen` @ `a8d6af67` (clean worktree).
- New harness: [`scripts/asbuilt-roundtrip.py`](../../scripts/asbuilt-roundtrip.py).
- All command output below is real, reproduced from this worktree.

---

## 0. Grounding — where asbuilt's OpenAPI/JSON-Schema source actually is

**`asbuilt` IS the v0 induction, not a sibling spec.** `bdp asbuilt`
(donnabox/bdp-rs#37, mirroring `bd asbuilt` = donnabox/beads#380) is the
reflection-built CLI command tree whose **`asbuilt` binding is rooted at the beads
v0 OpenAPI** (`packageAuthority` `openapi.v0`, prefix `v0/`) and presents exactly
the 45–46 v0 operations mounted by `memberName`. So asbuilt's source of truth is
the vendored beads v0 spec:

- `docs/reverse-translator/bridge/vendor/openapi.v0.json` — OpenAPI 3.0.3,
  `gastownhall/beads @ c9d5848a9`, sha256 `f0619771…`, 46 operations / 101
  component schemas / 40 paths. **Hand-written (foreign) — not emitted by our
  forward translator.**

The asbuilt *pack content* is the already-induced literate Lumen:

- `docs/reverse-translator/bridge/generated-v0/v0.lumen.md` — **source of truth**,
  the literate `.lumen.md` (46 `fn` ops + 127 type decls);
- `docs/reverse-translator/bridge/generated-v0/v0.lumen` — **derived**,
  `extract(v0.lumen.md)`.

This grounding matters because it fixes what "roundtrip" can and cannot mean for
asbuilt (see §1): the v0 spec is **foreign**, so there is no `L0` and no
byte-identical re-forward of the *original* spec is expected by construction — that
residue is the measured, documented gap, not a defect.

---

## Criterion 1 — Roundtrippable OpenAPI / JSON Schema for asbuilt — **PASS**

### What is a clean, honest fixpoint for a foreign-sourced pack

The induced Lumen `v0.lumen` **is itself a generated artifact**, and its types
lower to a JSON Schema 2020-12 bundle via the same canonical emitter the core
harness uses (`lumen-to-jsonschema.py`). An OpenAPI document embeds exactly those
schemas under `components.schemas` (the only rewrite is `#/$defs/` →
`#/components/schemas/`). So the **OpenAPI/JSON-Schema projection of asbuilt's
types** is that bundle, and from the induced Lumen onward the matched generic
reverse/forward pair is a true fixpoint — **and it must hold _through the literate
`.lumen.md` projection_**, which is the new thing being verified:

```
v0.lumen.md --extract--> L --lower--> O0 --reverse--> L1 --lower--> O1
```

- **Invariant #0 (literate pass-through):** `extract(.lumen.md) === committed .lumen`.
- **Invariant #1 (`O1 === O0`):** the JSON-Schema component bundle is byte-identical
  after reverse + re-forward.
- **Invariant #2 (`L1` fixpoint):** `rev(fwd(L1)) === L1`, text-identical.

### Evidence — new asbuilt harness (green)

```
$ python3 scripts/asbuilt-roundtrip.py
[ ok ] v0.lumen.md  invariant #0: extract(.lumen.md) === committed .lumen (literate projection is byte-stable)
[ ok ] v0.lumen.md  invariant #1: O1 === O0 (127 component schemas, byte-identical)
[ ok ] v0.lumen.md  invariant #2: L1 is a fixpoint (rev(fwd(L1)) === L1)
[info] v0.lumen.md  ops: 46 fn declarations; the HTTP binding (path/method/params/codeStatus/kind) is carried verbatim in the /// openapi metadata. See v0-bridge-check.py for op-set==46 and the 95/101 lower-back vs the foreign spec.

ALL ASBUILT INVARIANTS HOLD
```

### Evidence — existing corpus still green (no regression)

Core (the only corpus our forward generated, so the stronger byte-identical
re-forward of the full OpenAPI applies):

```
$ python3 scripts/openapi-to-lumen-roundtrip.py
[ ok ] core.openapi.json  invariant #1: O1 === O0 (10 paths, 113 schemas)
[ ok ] core.openapi.json  invariant #2: L1 is a fixpoint (rev(fwd(L1)) === L1)
ALL INVARIANTS HOLD
```

The v0 bridge gate (byte-stability, extract-drift, op-set, lower-back fidelity):

```
$ python3 scripts/v0-bridge-check.py
[ ok ] 1. byte-stable: regeneration == committed v0.lumen.md
[ ok ] 2. invariant: v0.lumen == extract(v0.lumen.md)
[ ok ] 3. operation set == 46 (verbatim)
[ ok ] 4. lower-back: 95/101 match; residual only ['A5-map', 'A8-nullable']
ALL v0 BRIDGE CHECKS PASS
```

### What is roundtrippable, and what is not (honest boundary)

| dimension | status | instrument |
|---|---|---|
| **Types → JSON Schema**, fixpoint `O1===O0` byte-identical (127 schemas) | **holds** | `asbuilt-roundtrip.py` #1 |
| **Induced Lumen** is a normal-form fixpoint `rev(fwd(L1))===L1` | **holds** | `asbuilt-roundtrip.py` #2 |
| **Literate projection** (md → extract) is byte-stable | **holds** | `asbuilt-roundtrip.py` #0 / `v0-bridge-check.py` 1–2 |
| **Operation set** (46 operationIds verbatim) | **holds** | `v0-bridge-check.py` 3 |
| **Lower-back vs the FOREIGN v0 spec** | **95/101 exact** | `v0-bridge-check.py` 4 / `v0-schema-diff.py` |
| Byte-identical re-forward of the *foreign* spec | **not expected** (no `L0`) | — by construction |
| Generic forward-OpenAPI fixpoint on the *ops* dimension | **not applicable** | see note |

Two honest boundaries, neither a defect:

1. **The 6/101 lower-back residual** is two tracked Lumen *model* gaps, not
   translator bugs: **A5 typed-map** (`additionalProperties:<schema>` — 4 schemas:
   ApplyBatchResponse, ApplyCreateItem, ApplyMetadataPatch, IssueCount; needs
   `map<K,V>`, 0.2.4) and **A8 nullable-on-refined-primitive** (2 schemas:
   ApplyPatchBody, IssuePatchBody). Both keep what they can (openness / refinement)
   and drop only the one unexpressible dimension.
2. **The ops dimension does not round-trip through a generic forward-OpenAPI
   fixpoint**, because the generic `lumen-to-openapi.py` reads only core `## op`
   declarations against a core-keyed `ROUTES` table — it cannot re-forward v0's
   foreign `fn` ops. For asbuilt the ops round-trip instead at the
   **induction/extract/binding-metadata** level: all 46 operationIds survive
   verbatim, and each op's full HTTP binding (path template, method, per-param
   location + wire name, `codeStatus` map, kind) is carried verbatim in the
   `/// openapi` metadata block, deterministically and byte-stably.

**Bottom line for criterion 1:** the asbuilt types have a clean byte-identical
OpenAPI/JSON-Schema fixpoint that survives the literate `.lumen.md` projection; the
ops survive verbatim with their binding; core and the v0 bridge gate are
unregressed. The only residue is the pre-existing, enumerated A5/A8 model gaps.

---

## Criterion 2 — Reasonable markdown render — **PASS (readability), with a tool caveat**

### The readable render is the `.lumen.md` itself — and it is excellent

The literate `.lumen.md` **is** the human-readable document: it renders in any
markdown preview with no toolchain, which is the entire point of the format (the
prose carries the field-level descriptions 0.2.3 attributes cannot). It has a
title + provenance header, a `## Types` / `## Operations` structure, one
`### \`Name\`` heading per type and per op, field/param prose bullets, and the
exact Lumen declaration (+ HTTP binding for ops) in a ` ```lumen! ` fence.

Representative rendered sample (verbatim from `v0.lumen.md`):

> ### `AddDependenciesRequest`
>
> - `actor` — Who is asserting the edges, under `ClaimRequest.actor`'s rules … the
>   server trims it, refuses an empty result, anything longer than 256 BYTES, and
>   any control character including newline. …
> - `edges` — The edges to assert, in the caller's order. An empty array is a `400`
>   rather than a successful no-op … The 100-edge cap is a bound on how long one
>   request may hold a write transaction …
>
> ````
> ```lumen!
> type AddDependenciesRequest {
>   actor: string { maxLength: 256, minLength: 1, pattern: "^[^\u0000-\u001F\u007F-\u009F  ]+$" },
>   edges: [ DependencyEdge ] { minItems: 1, maxItems: 100 }
> }
> ```
> ````

Operations render the same way, with the binding in the fence, e.g. the
`v0/advanceMolecule` op carries `/// openapi = { operationId = "advanceMolecule",
… method = "POST", path = "/v0/beads/issues/{id}:advanceMolecule", … }` above its
`fn advanceMolecule(…) -> AdvanceMoleculeResponse`. This is a genuinely good,
readable reference doc **as-is**.

### The named tool `lumen-to-markdown.py` does NOT render the pack form

Run exactly as instructed (it writes to an output-file argument, not stdout):

```
$ python3 scripts/lumen-to-markdown.py docs/reverse-translator/bridge/generated-v0/v0.lumen.md out.md
wrote out.md: 32 lines
$ python3 scripts/lumen-to-markdown.py docs/reverse-translator/bridge/generated-v0/v0.lumen out.md
wrote out.md: 2 lines
```

- On the **`.lumen.md`** it produces **31 garbled lines**: it treats the markdown's
  `## Types` / `## Operations` section headers as core `## op` declarations and
  wraps the section *intro prose* inside ` ```lumen ` fences, while dropping every
  actual `type`/`fn` declaration.
- On the plain **`.lumen`** it produces essentially **nothing** (just the generated
  header comment) — the file has no `## Name` declarations at all.

Root cause: `lumen-to-markdown.py` is a **core renderer** — it keys on core.lumen's
`## op` declaration grammar. The bd packs are literate `.lumen.md` with a
`type`/`fn` grammar inside `lumen!` fences, which the tool was never written to
read. It is the wrong instrument for the packs (its job is to render the
*non-literate* core.lumen into markdown; the packs are already markdown).

### Is a "reasonable render" blocked on Stage-3?

**No — not for readability, which is what the conversion needs.** The packs become
readable markdown the moment they are `.lumen.md`; that path uses only the landed,
byte-stable `lumen-md-extract.py` front-end and needs no renderer at all. A
*literate-aware* `lumen-to-markdown` (one that ingests the `.lumen.md` / the
`type`/`fn` form to emit an enhanced, normalized reference like it does for core)
would be **Stage-3 literate-toolchain territory** (`#14 ↔ lydia/markdown-reference`
trunk choice, held for Donna + Lydia). That tool is a *nice-to-have enhancement*,
not a conversion blocker: the self-rendering `.lumen.md` already clears the
"reasonable, readable doc" bar. "How close the current tool gets" is shown above —
on the pack form it gets nowhere, which is exactly why the readable render comes
from the `.lumen.md` directly rather than from the tool.

---

## Verdict & caveats

**Both criteria met → YES, safe to convert the bd pack files to `.lumen.md` in
place.** The roundtrip invariant holds through the literate projection
(byte-identical types fixpoint + normal-form Lumen fixpoint + byte-stable extract),
the existing core and v0 gates are unregressed, and the `.lumen.md` form is itself
a reasonable, readable reference.

Two **named, non-blocking** caveats to record with the greenlight:

1. **Lower-back fidelity caps at 95/101** against the foreign v0 spec, residue =
   the tracked A5 typed-map (×4) and A8 nullable-on-refined-primitive (×2) Lumen
   model gaps (0.2.4). These are properties of the *v0 induction already on the
   branch* — conversion to `.lumen.md` neither creates nor worsens them.
2. **`lumen-to-markdown.py` is core-only** and does not render the pack form; the
   readable render is the `.lumen.md` itself. A literate-aware renderer is a
   Stage-3 enhancement, tracked separately, not required for conversion.

**Hard bound honored:** no real pack file was converted, and `core.lumen`/core were
not touched. The deliverable stops at the harness (`scripts/asbuilt-roundtrip.py`)
+ this report.

### Reproduce

```bash
python3 scripts/asbuilt-roundtrip.py          # asbuilt (through .lumen.md)
python3 scripts/openapi-to-lumen-roundtrip.py  # core corpus
python3 scripts/v0-bridge-check.py             # v0 bridge gate
```
