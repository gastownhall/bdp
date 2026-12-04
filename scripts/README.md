# `scripts/` — specification generators and gates

Build-time tooling for the BDP specification. **Nothing here is normative**; it produces and checks the artifacts under [`../specs/generated/`](../specs/generated/) from the `.lumen` sources under [`../specs/src/`](../specs/src/).

- **Generators** (`.lumen` → generated artifacts): `lumen-to-markdown.py` (the Core reference), `lumen-to-openapi.py`, `lumen-to-jsonschema.py`, `lumen-to-callables.py`, `lumen-to-referential-integrity.py`, `generate-schema-bundles.py`, and `generate-bdp-narrative.py` (resolves the narrative's wikilinks to the generated reference). Edit the `.lumen` source and regenerate; never hand-edit the output.
- **Gates / checks**: `check-generated.py` regenerates every `specs/generated/` artifact and fails on drift, hand-edits, unresolved `$ref`s, or a schema bundle that will not compile (the compilability pass is `compile-generated-schemas.mjs`, which uses `ajv` from [`../package.json`](../package.json)); `check-spec-editorial.py` (with `check-spec-editorial-test.py`) enforces editorial conventions and checks canonical documents, local links, and JSON examples.

Run the gates with `python3` directly (e.g. `python3 scripts/check-generated.py`) or via the convenience scripts in [`../package.json`](../package.json) (`pnpm check:generated`, `pnpm check:editorial`).

> The v0.1 TypeScript implementation estate — the per-package test harnesses, CI selection scripts, smoke tests, and provider kits that used to live here — was retired in #422.
