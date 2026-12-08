# `specs/src/packages/` — the bd packages as literate `.lumen.md`

The five bd **packages** (terminology per Donna/chris — formerly "packs") in the one
literate `.lumen.md` format. This tree is **additive and non-destructive**: the old
`specs/src/packs/` plain-`.lumen` sources are untouched and remain canonical until a
separate cutover decision. `core.lumen`/core are not involved.

| package | `.lumen.md` | origin | status |
|---|---|---|---|
| **asbuilt** | `asbuilt/asbuilt.lumen.md` | byte-identical copy of the verified induction `docs/reverse-translator/bridge/generated-v0/v0.lumen.md` | **FIXED / READ-ONLY** |
| issue | `issue/issue.lumen.md` | `specs/src/packs/issue/issue.lumen` (hand-authored) | format landing |
| memory | `memory/memory.lumen.md` | `specs/src/packs/memory/memory.lumen` | format landing |
| stdlib | `stdlib/stdlib.lumen.md` | `specs/src/packs/stdlib/stdlib.lumen` | format landing |
| ops | `ops/ops.lumen.md` | `specs/src/packs/ops/ops.lumen` | format landing |

## Faithfulness invariant (proven per package)

For the four converted packages the conversion is a **format landing only** — every
declaration, field and comment is preserved verbatim in a single `lumen!` fence, so
`extract(<name>.lumen.md)` reproduces the current `.lumen` content byte-for-byte.
Nothing was added, removed, renamed or re-described; package semantics belong to the
author (Shelly) and design (Brianna), not to this landing.

Run the drift check:

```bash
for n in issue memory stdlib ops; do
  python3 scripts/lumen-md-extract.py specs/src/packages/$n/$n.lumen.md /tmp/$n.lumen
  diff specs/src/packs/$n/$n.lumen /tmp/$n.lumen   # see note on the header below
done
```

Measured result (this branch): for every package the **content is byte-identical** —
the only difference is the 3-line generated-header banner that `lumen-md-extract.py`
prepends to *every* extraction by design (the `.lumen` is a derived artifact). With
that banner excluded the diff is empty:

```
[issue]  content-diff (header-excluded) = 0 lines  -> BYTE-IDENTICAL
[memory] content-diff (header-excluded) = 0 lines  -> BYTE-IDENTICAL
[stdlib] content-diff (header-excluded) = 0 lines  -> BYTE-IDENTICAL
[ops]    content-diff (header-excluded) = 0 lines  -> BYTE-IDENTICAL
```

asbuilt is proven the same way and additionally stays byte-identical to the already
round-trip-verified induction: `extract(asbuilt.lumen.md)` equals the committed
`v0.lumen` byte-for-byte (see `docs/reverse-translator/asbuilt-roundtrip-verification.md`).

## Surfaced (not papered over)

1. **The extract banner is the only diff.** `lumen-md-extract.py` prepends a
   `// GENERATED — do not edit. Derived from <source>.lumen.md …` banner to every
   extraction by design (the `.lumen` is a derived artifact), which the hand-authored
   sources have no counterpart for — so a raw `diff` shows exactly those 3 added lines
   while the declarations are byte-identical. **Fixed (landed):** the banner now names
   the actual source basename it was extracted from (`issue.lumen.md`, `memory.lumen.md`,
   `stdlib.lumen.md`, `ops.lumen.md`; `asbuilt.lumen.md`; `v0.lumen.md` for the v0
   induction), so the provenance line is true per package. `v0.lumen`'s derived output
   is unchanged byte-for-byte (its basename is already `v0.lumen.md`), so the v0 bridge
   gate stays green.
2. **`stdlib` has a sibling `CHANGELOG.md`** in `specs/src/packs/stdlib/`. It is not a
   `.lumen` and is outside this format landing; left in place.
3. **Literate richness is deliberately minimal.** Each converted `.lumen.md` wraps its
   source in one verbatim fence rather than lifting the inline `//` comments into
   markdown prose. Promoting comments to prose would move content out of the fence and
   risk altering semantics — an authoring/design pass for Shelly and Brianna, not a
   format landing.
