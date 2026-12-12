# `specs/src/packages/` — the bd packages

Each package is authored here, and only here, as one literate `.lumen.md`. The prose explains
it; the ` ```lumen! ` fences hold the declarations the generators read.

| package | source | plain `.lumen` (generated) | notes |
|---|---|---|---|
| issue | `issue/issue.lumen.md` | `specs/generated/packages/issue.lumen` | |
| memory | `memory/memory.lumen.md` | `specs/generated/packages/memory.lumen` | |
| ops | `ops/ops.lumen.md` | `specs/generated/packages/ops.lumen` | |
| stdlib | `stdlib/stdlib.lumen.md` | `specs/generated/packages/stdlib.lumen` | `stdlib/CHANGELOG.md` beside it |
| batch | `batch/batch.lumen.md` | none yet | **in development**, the replacement for `stdlib/batch`, a peer of `stdlib`: plain `lumen` blocks, excluded from the generators (`scripts/pack_sources.py`) until they become `lumen!` |
| query | `query/query.lumen.md` | none | **in development**, the redesign of `stdlib`'s `QueryExpr`, a peer of `stdlib`: plain `lumen` blocks, excluded from the generators (`scripts/pack_sources.py`), folded into `stdlib` when done |
| asbuilt | `asbuilt/asbuilt.lumen.md` | `specs/generated/packages/asbuilt.lumen` | **generated, read-only**: written by `scripts/openapi-to-lumen-v0.py` from the beads v0 OpenAPI; checked by `scripts/v0-bridge-check.py` and `scripts/asbuilt-roundtrip.py` |

**The plain `.lumen` form.** Each package is also committed in the older plain-`.lumen` form
(`///` attribute lines) under `specs/generated/packages/`, for anyone who generates from that
form. `scripts/check-generated.py` regenerates those files and fails CI if a committed one
differs. Never edit them by hand.

**House style.** Attributes follow the 2026-12-10 rulings:
- `---key: value`;
- `---requirement:`;
- `|` paragraphs;
- `---` … `---` blocks;
- a `---:` description of at most 120 characters, with the full text in the prose.

`python3 scripts/lumen_attr_style.py <file>` applies the style; `scripts/check-description-length.py`
enforces the length.

The plain-`.lumen` sources that used to live in `specs/src/packs/` were retired on 2026-12-10;
they had been stale since 2026-12-07.
