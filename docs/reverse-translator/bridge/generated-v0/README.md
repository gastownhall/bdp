# generated-v0 — the beads v0 HTTP surface as Lumen

Mechanically induced from the vendored beads v0 OpenAPI by the OpenAPI→Lumen
translator. This is the **S10 cross-check** output for the v0 bridge
([donnabox/bdp-rs `docs/bridge/06-openapi-to-lumen-brief.md`](../06-openapi-to-lumen-brief.md));
it is **off the hello-world critical path** (`rust:v0` v1 reads the OpenAPI directly,
donnabox/bdp-rs#33).

## Provenance

| | |
|---|---|
| **Spec** | `gastownhall/beads` @ `c9d5848a9`, `internal/httpapi/spec/openapi.v0.yaml` |
| **Spec sha256** | `f0619771a3157cccf9fd032f58bff5b594f7428535ae4763b47eaf2878e445b2` (`f0619771`) |
| **Spec shape** | OpenAPI 3.0.3, "bd serve HTTP API", 46 operations / 101 component schemas / 40 paths |
| **Translator** | `gastownhall/bdp` @ branch `rachel/openapi-to-lumen`, `scripts/openapi-to-lumen-v0.py` |
| **Lumen syntax** | 0.2.3 inside the fences (the declaration language the team reads today) |

## Files

| file | role |
|---|---|
| [`v0.lumen.md`](v0.lumen.md) | **source of truth** — primordial literate Lumen: markdown prose + `lumen!` fences. Renders in any markdown preview; the prose carries the field-level descriptions 0.2.3 attributes cannot. Edit here. |
| [`v0.lumen`](v0.lumen) | **derived** — the 0.2.3 declarations, `extract(v0.lumen.md)`. What `rust:v0` consumes. **Never hand-edit**; regenerate with `scripts/lumen-md-extract.py` and the drift check. |
| [`oracle-diff.md`](oracle-diff.md) | disposition of every difference vs the hand-written oracle `../induced-v0/`. |

## The two artifacts and the invariant

One induction, rendered to the literate `.lumen.md`; the plain `.lumen` is a pure
extraction of its `lumen!` fences (a cfront-style front-end — no new grammar). The
canonical trio (md / openapi / jsonschema) is generated from `.lumen.md` directly;
the plain `.lumen` is a **team-compat courtesy** for readers of raw Lumen and is not
on the normative pipeline. The invariant holds by construction and is a drift check:

```
v0.lumen  ==  extract(the ```lumen!``` fences of v0.lumen.md, in document order)
```

```bash
python3 scripts/lumen-md-extract.py --check docs/reverse-translator/bridge/generated-v0/v0.lumen.md \
                                            docs/reverse-translator/bridge/generated-v0/v0.lumen
```

The `lumen!` fence marker and prose-forward `.lumen.md` mode are the documented
literate Lumen model (`donnabox/lumen docs/spec/.../literate.md`); this is its first
real exercise.

## Shape (consumer brief 06)

- one Lumen **type** per component schema, named verbatim;
- one **`fn`** per `operationId` (verbatim) in the `v0` namespace → BDP op path
  `v0/<operationId>`; params = path+query+header (components.parameters `$ref`s
  resolved) + request-body members, spec names/types, required/optional;
- **success** = the 200 schema; **failure** = the union of ONLY that op's 409
  `x-bd-codes` (the rust:v0 contract) drawn from a shared code registry;
- the **HTTP binding** (method, path template, per-param location + wire name, full
  code→status map, streaming flag, method-derived kind) in a `/// openapi` metadata
  block, so a consumer can rebuild the request without the OpenAPI.

Callables are emitted `fn` with the method-derived kind (`fn`/`command`/`idempotent
command`) carried in `/// openapi.kind`; `watchEvents` is `source<EventRecord>`,
marked `callableViaCall = false`.

## Fidelity (done-criteria 1–3)

1. **Parses / byte-stable.** Deterministic: identical input → byte-identical output.
   NOTE: the reference `lumen parse` binary is a thin **subset** and cannot parse the
   authoritative spec corpus itself (it rejects `macro`, `intrinsic`, field defaults
   `x: T = v`, and `#`-range refinements), so it is **not** the 0.2.3 conformance
   oracle. The fidelity gate is the forward lower-back below, not `lumen parse`.
2. **Operation set = 46**, exactly the spec's `operationId`s, none missing/renamed.
3. **Types lower back to the spec schemas: 95 / 101 exact**, after normalizing the
   convention/encoding differences (descriptions, `format`, `$ref` target vs path,
   `const x` ≡ `enum [x]`, omitted `additionalProperties` ≡ open, `oneOf[T,null]` ≡
   `nullable`). The entire residual is two documented, enumerated Lumen model gaps —
   **not** translator defects:

   | gap | schemas | why |
   |---|---|---|
   | **A5** typed map | ApplyBatchResponse, ApplyCreateItem, ApplyMetadataPatch, IssueCount | `additionalProperties:<schema>` has no 0.2.3 surface; emitted as an open `{ ...: any }` (openness kept, value type lost). Needs `map<K,V>` — tracked for 0.2.4. |
   | **A8** nullable on a refined primitive | ApplyPatchBody, IssuePatchBody | `nullable:true` maps to `T \| null` and lowers for plain/ref/array/object bases (EventRecord's nullable object is recovered), but the forward cannot lower a refined-scalar union arm (`string { maxLength:255 } \| null`); the refinement is kept and `\| null` dropped on those fields. |

   ```bash
   python3 scripts/lumen-to-jsonschema.py .../v0.lumen /tmp/lowered.json
   python3 scripts/v0-schema-diff.py /tmp/lowered.json .../vendor/openapi.v0.json
   ```

## Oracle diff (done-criterion 4)

Every difference vs the independent hand-written oracle `../induced-v0/` is
dispositioned in [`oracle-diff.md`](oracle-diff.md). Summary: **zero translator
bugs** — all differences are the brief-acknowledged hand-set gaps (5 ops), the
hand-set's deliberate memory-op renames (4) and request-body inlining (4), the
oracle's idealized newtypes (9), and primitive spelling (`boolean`/`int` vs
`bool`/`integer`). The hand set was **not** edited to shrink the diff.
