# `scripts/` — generation, gates, and test harnesses

Build-time tooling for the BDP specification and its reference implementation. **Nothing here is normative**; it produces and checks the artifacts under [`../specs/generated/`](../specs/generated/) and drives the test suites.

- **Generators** (`.lumen` → generated artifacts): `lumen-to-markdown.py` (the Core reference), `lumen-to-openapi.py`, `lumen-to-jsonschema.py`, `lumen-to-callables.py`, `lumen-to-referential-integrity.py`, `generate-schema-bundles.py`, and `generate-bdp-narrative.py` (resolves the narrative's wikilinks to the generated reference). Edit the `.lumen` source and regenerate; never hand-edit the output.
- **Gates / checks**: `check-generated.py` regenerates every `specs/generated/` artifact and fails on drift or hand-edits; `check-spec-editorial.py` enforces editorial conventions; `check-dependency-boundaries.mjs` enforces package layering; `canonical-spec-revision.mjs` computes the stamped Core spec revision.
- **Test harnesses**: the `canonical-*` suites, `bd-baseline.*` (baseline capture/verify), `smoke-*` (executable smoke tests), and `ci-impact-selection.*` / `ci-regression-groups.*` (CI test selection). Subdirectories: `perf/`, `test-support/`, `v02-provider-kit/`.

Run these through the package scripts in [`../package.json`](../package.json) (e.g. `pnpm test`) or directly with `python3` / `node`.
