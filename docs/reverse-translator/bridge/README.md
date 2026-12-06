# OpenAPI → Lumen — the v0 bridge form

The **bridge-shaped** output of the reverse translator: the beads v0 HTTP surface as
Lumen, shaped for the v0 bridge consumer per
[donnabox/bdp-rs `docs/bridge/06-openapi-to-lumen-brief.md`](https://github.com/donnabox/bdp-rs).
This supersedes the generic flat induction in [`../`](../README.md) for v0 (that one
is the deterministic baseline + round-trip proof; this one is the consumer artifact).

## Pipeline

```
openapi.v0.yaml  --vendor+pin-->  vendor/openapi.v0.json
                 --induce------>  (v0_extract.py: one syntax-free semantic model)
                 --render------>  generated-v0/v0.lumen.md     (SOURCE OF TRUTH, literate)
                 --extract----->  generated-v0/v0.lumen        (DERIVED, team/bridge compat)
```

One induction, one source (`.lumen.md`), one derivation (`.lumen` = extract of the
`lumen!` fences). The normative trio (md / openapi / jsonschema) is generated from
`.lumen.md`; the plain `.lumen` is a courtesy for raw-Lumen readers and what `rust:v0`
consumes. See [`generated-v0/README.md`](generated-v0/README.md) for provenance,
fidelity, and the invariant.

## Tools (all stdlib-only)

| script | role |
|---|---|
| `scripts/v0_extract.py` | OpenAPI → a syntax-free operation/type model (the induction hub; D6-independent, stable across 0.2.3/0.3.0). |
| `scripts/openapi-to-lumen-v0.py` | render the model to `v0.lumen.md` (literate source). Reuses the verified type inverter in `scripts/openapi-to-lumen.py`. |
| `scripts/lumen-md-extract.py` | the cfront extractor: `v0.lumen` = concat of the `lumen!` fences. `--check` is the drift gate. |
| `scripts/v0-schema-diff.py` | lower-back fidelity: lowered `$defs` vs the spec's `components.schemas`, with the gap-family classification. |
| `scripts/v0-bridge-check.py` | one gate asserting all four done-criteria (byte-stable, invariant, op-set==46, 95/101 lower-back). |

## Reproduce

```bash
python3 scripts/openapi-to-lumen-v0.py docs/reverse-translator/bridge/vendor/openapi.v0.json \
        docs/reverse-translator/bridge/generated-v0/v0.lumen.md
python3 scripts/lumen-md-extract.py docs/reverse-translator/bridge/generated-v0/v0.lumen.md \
        docs/reverse-translator/bridge/generated-v0/v0.lumen
python3 scripts/v0-bridge-check.py
```

## Status vs the brief

| done-criterion | result |
|---|---|
| 1. parses + byte-stable golden | byte-stable ✓; `lumen parse` is a subset (not the oracle — see below), fidelity gated by lower-back |
| 2. operation set == 46 verbatim | ✓ |
| 3. types lower back to spec schemas | **95/101 exact**; residual = A5 typed-map (×4) + A8 refined-nullable (×2), both tracked Lumen gaps |
| 4. oracle diff dispositioned | ✓ zero translator bugs — [`generated-v0/oracle-diff.md`](generated-v0/oracle-diff.md) |

### The reference parser is a subset, not the oracle

`lumen parse` (crates/lumen-parse) cannot parse the authoritative spec corpus itself
(it rejects `macro`, `intrinsic`, field defaults `x: T = v`, `#`-range refinements).
It is a thin subject parser, so it is **not** the 0.2.3 conformance oracle and must
not be wired as a CI gate expecting real 0.2.3. The fidelity instrument here is the
forward lower-back (`lumen-to-jsonschema`). The subset-parser gaps are tracked for the
parser lane.

### Model gaps (tracked as gastownhall/bdp issues, label `bdpbridge`)

- **A5 — typed map** (`additionalProperties:<schema>`): no 0.2.3 surface; emitted as
  an open `{ ...: any }` (openness kept, value type lost). Needs `map<K,V>` (0.2.4).
- **A8 — nullable on a refined primitive**: `nullable:true` → `T | null` lowers for
  plain/ref/array/object bases (recovered), but the forward cannot lower a
  refined-scalar union arm (`string { maxLength:255 } | null`); refinement kept,
  `| null` dropped on those fields.

Resolved while reaching 95/101 (were in the earlier flat-induction gap report): A1
literal path (now in `/// openapi.path`), A4 open-vs-closed records (omitted
`additionalProperties` now emits an open record), A2/A7 array count bounds (now a
trailing `[T] { minItems, maxItems }` block), inline enums (now `"a" | "b"`).
