# BDP specification — `specs/`

**Nothing outside this `specs/` directory is normative.** `specs/` is the fence for what BDP *is* — all of its syntax and semantics.

The normative specification is the generated output under **[`generated/`](generated/)**. It is deterministically generated from the authoring sources under `src/`, and CI fails on any drift. Read and cite the generated specification; the `src/` sources are the authoring form and are not read directly — to change the spec, edit the source and regenerate.

## The normative specification — `generated/`

- **[`generated/bdp.md`](generated/bdp.md)** — the protocol narrative: the model, the semantics, and the rules that span operations. Start here.
- **[`generated/core.md`](generated/core.md)** — the Core reference: the type system, the fixed primitives, and each operation's HTTP mapping, schema, and status codes. The JSON Schema bundle and the OpenAPI catalog sit beside it under [`generated/`](generated/).
- **[`generated/callables/`](generated/callables/)** — the callable catalogs for the standard packs (`stdlib`, `issue`, `memory`, `ops`), each an optional capability a service may advertise on top of Core.

/// OPEN (Donna): rename `src/packs` → `profiles` and adopt that terminology — a repo-wide wave, needs your go + coordination; left pending.

## Guidance — `guidance/`

[`guidance/`](guidance/) holds non-normative guidance notes. A note explains how to build on BDP in an area Core deliberately leaves to the deployment; it binds nobody. It is not part of the normative specification under `generated/`, and nothing in it qualifies a conformance result. Each note states in its own header which of its statements merely restate a rule already in force, which are proposals not yet landed, and which are advice.

## Changing the spec

The specification is authored under `src/` and regenerated into `generated/`. [`formats/`](formats/) holds the Markdown ↔ JSON Schema / OpenAPI conventions the generated documents follow. A hand-edit to anything under `generated/` fails CI; edit the source and regenerate.
