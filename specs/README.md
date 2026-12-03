# BDP specification — `specs/`

The canonical BDP specification lives here: **[`src/`](src/)** holds the authoring sources, and **[`generated/`](generated/)** the references generated from them. See the [repository README](../README.md) for orientation, status, and build steps, and the [glossary](../CONTEXT.md) for terms.

**Read the generated references, not the `.lumen` sources** — the `.lumen` files are the authoring form.

## Canonical

- **[`generated/core.md`](generated/core.md)** — the generated Core reference; start here to implement. The JSON Schema bundle and the OpenAPI catalog sit beside it under [`generated/`](generated/).
- **[`src/bdp.md`](src/bdp.md)** — the authored protocol narrative: the model, the semantics, and the rules that span operations.
- **[`src/core/core.lumen`](src/core/core.lumen)** — the normative Core source the reference is generated from (authoring form).
- **[`src/packs/`](src/packs/)** — the standard packs: `stdlib`, `issue`, `memory`, `ops`.
- **[`src/CHANGELOG.md`](src/CHANGELOG.md)** — the Core spec delta log.
- **[`formats/`](formats/)** — the Markdown ↔ JSON Schema / OpenAPI conventions the generated documents follow.

Core works without the packs; a pack adds its stated responsibilities without changing Core identity or read meanings.

## History — not the source of truth

The earlier per-profile structure (`profiles/`, `types/`) has been consolidated into `src/` and relocated to [`../docs/history/`](../docs/history/). It is retained for history only and must not be read as current. (The live v0.2 Types draft remains at [`types.md`](types.md).)
