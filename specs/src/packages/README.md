# `specs/src/packages/` — the bd packages

Start with the [Protocol](../protocol.lumen.md) for resource state and HTTP.
The working drafts below use a manifest and a list of source files.
The [current Core](../core/core.lumen.md) remains the release input until
the package-aware build replaces the single-file generator.

| Working draft | Manifest | Additional source |
|---|---|---|
| Model | [Type system and reflection](model/model.lumen.md) | [Shared values](model/values.lumen.md) · [Expressions](model/expressions.lumen.md) · [Distribution](model/distribution.lumen.md) |
| Core | [Data model and five operations](core/core.lumen.md) | [Wire formats](core/wire.lumen.md) |
| operation | [Expressions and ordered blocks](operation/operation.lumen.md) | [Executable examples](operation/examples.lumen.md) |
| beads-common | [Beads Common](beads-common/beads-common.lumen.md) | [Analysis](beads-common/analysis.lumen.md) |
| stdlib-proposed | [Deferred operations](stdlib-proposed/stdlib-proposed.lumen.md) | [Relationships](stdlib-proposed/relationship.lumen.md) and [aliases](stdlib-proposed/alias.lumen.md), excluded from all builds |

## Existing sources

| package | source | plain `.lumen` (generated) | notes |
|---|---|---|---|
| proposed | `proposed/proposed.lumen.md` | `specs/generated/packages/proposed.lumen` | Temporary draft of operations for stdlib, issue, memory and ops. |
| issue | `issue/issue.lumen.md` | `specs/generated/packages/issue.lumen` | |
| memory | `memory/memory.lumen.md` | `specs/generated/packages/memory.lumen` | |
| ops | `ops/ops.lumen.md` | `specs/generated/packages/ops.lumen` | |
| stdlib | `stdlib/stdlib.lumen.md` | `specs/generated/packages/stdlib.lumen` | `stdlib/CHANGELOG.md` beside it |
| batch | [Earlier proposal](batch/batch.lumen.md) | none | Historical receipts and transaction policy. The shared Block lives in operation. |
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
