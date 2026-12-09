# Reverse translator — OpenAPI 3.x + JSON Schema → Lumen

A deterministic **reverse** of the forward Lumen→OpenAPI/JSON-Schema generators.
Given an OpenAPI document it induces a **flat, canonical Lumen normal form** (plain
records + operations). The target is **Lumen** (the source-of-truth form); BDP falls
out of the existing forward Lumen→BDP generator once we have Lumen.

Because the forward is lossy (it erases refinement chains, `rel<F,T>`, `is`-hierarchies
and the package model), the reverse recovers only the OpenAPI-observable surface. So a
round-trip gives **identical OpenAPI** but only **very similar Lumen** — see the design
note.

## Deliverables

| file | what |
|---|---|
| [`scripts/openapi-to-lumen.py`](../../scripts/openapi-to-lumen.py) | the tool: OpenAPI JSON → Lumen. Stdlib-only (convert YAML first). Prints a `GAPS:` worklist on stderr. |
| [`scripts/openapi-to-lumen-roundtrip.py`](../../scripts/openapi-to-lumen-roundtrip.py) | the conformance harness: invariants #1 (identical OpenAPI) and #2 (L1 is a fixpoint). |
| [`design-note.md`](design-note.md) | the forward rule → inverse mapping, and the recoverable-vs-lost ledger. |
| [`v0-induced.lumen`](v0-induced.lumen) | Lumen induced from the beads v0 HTTP protocol (106 types + 47 ops). |
| [`v0-gap-report.md`](v0-gap-report.md) | the O_v0 vs O_v0' gap = the model-growth worklist (A1–A8). |

## The round-trip invariant (acceptance criterion)

For a Lumen doc **L0 we generated**: `L0 --fwd--> O0 --rev--> L1 --fwd--> O1`.

1. **O1 is byte-identical to O0.** The reverse recovered everything OpenAPI-observable,
   so re-forwarding is a fixpoint. Doubles as a conformance test for the forward backend.
2. **L1 is a fixpoint of the normal form:** `rev(fwd(L1)) === L1`.

Verified on our own generated corpus (`specs/generated/openapi/core.openapi.json`,
10 paths / 113 schemas):

```bash
python3 scripts/openapi-to-lumen-roundtrip.py
```
```
[ ok ] core.openapi.json  invariant #1: O1 === O0 (10 paths, 113 schemas)
[ ok ] core.openapi.json  invariant #2: L1 is a fixpoint (rev(fwd(L1)) === L1)
ALL INVARIANTS HOLD
```

## Reproducing the beads v0 induction

The v0 spec is YAML; the tool takes JSON (stdlib-only, like the forward scripts).
Convert once with any YAML→JSON tool, e.g.:

```bash
python3 scripts/openapi-to-lumen.py openapi.v0.json docs/reverse-translator/v0-induced.lumen
```

Running the harness on the v0 JSON reports invariant #1 *failures* — that diff, net of
the YAML→JSON key-ordering artifact, **is** the gap measured in the gap report.

## Status & scope

Tooling, not a normative spec change (spec-shape questions go to Donna). Verified inverse
on the core corpus; a first-draft model + finite worklist for beads v0. It does not
reconstruct the lost dimensions (refinements, `rel<>`, hierarchies, packages) — those are
not OpenAPI-observable by construction.
