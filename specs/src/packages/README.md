# `specs/src/packages/` — the bd packages

Start with the [Protocol](../protocol.lumen.md) for resource state and HTTP.
The working drafts below use a manifest and a list of source files.
Use the Core manifest below. The [RC6 tag](https://github.com/gastownhall/bdp/tree/bdp-core-0.2.3-rc6)
retains the previous generator inputs.

| Working draft | Manifest | Additional source |
|---|---|---|
| Model | [Type system and reflection](model/model.lumen.md) | [Shared values](model/values.lumen.md) · [Expressions](model/expressions.lumen.md) · [Distribution](model/distribution.lumen.md) |
| Core | [Data model and five operations](core/core.lumen.md) | [Wire formats](core/wire.lumen.md) |
| Stdlib | [Query, search, graph and count](stdlib/stdlib.lumen.md) | |
| Annotation (RC7) | [Labels and comments](annotation/rc7/annotation.lumen.md) | |
| Issue (RC7) | [Issues and dependency values](issue/rc7/issue.lumen.md) | [Issue operations](issue/rc7/operations.lumen.md) |
| Memory (RC7) | [Memories and constraints](memory/rc7/memory.lumen.md) | [Memory operations](memory/rc7/operations.lumen.md) |
| Registration | [Optional binding administration](registration/registration.lumen.md) | [Package evolution design](../../../docs/design/BDP-package-evolution.md) |
| operation | [Expressions and ordered blocks](operation/operation.lumen.md) | [Executable examples](operation/examples.lumen.md) |
| beads-common | [Beads Common](beads-common/beads-common.lumen.md) | [Analysis](beads-common/analysis.lumen.md) · [Journal](beads-common/journal.lumen.md) · [Issue workflows](beads-common/issue-workflows.lumen.md) |
| stdlib-proposed | [Deferred operations](stdlib-proposed/stdlib-proposed.lumen.md) | [Relationships](stdlib-proposed/relationship.lumen.md) and [aliases](stdlib-proposed/alias.lumen.md), excluded from all builds |

## Existing sources

| package | source | plain `.lumen` (generated) | notes |
|---|---|---|---|
| **proposed (superseded)** | [Historical catalog](proposed/proposed.lumen.md) | `specs/generated/packages/proposed.lumen` | Historical generator input only. Use Issue, Memory, Annotation, Core, Stdlib and Beads Common above. |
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


## BDP Common Packages candidates

Annotation, Issue and Memory version independently. The nested `rc7/` manifests are
draft replacements. Load each instead of its older single-file source.
Do not install overlapping operations from Proposed. The release generator
continues to read the older files. See the [candidate checks](../../../scripts/domains/README.md)
for the Annotation dependency and executable examples.
