# Specification tools and provider tests

Run from the repository root with Node 24.22.1, pnpm 11.20.0 and Python 3.

- Install dependencies with `pnpm install --frozen-lockfile`. Run `pnpm test` for the generator, Markdown and provider controls.
- `python3 -B scripts/check-generated.py` regenerates the projections from the literate sources and checks drift, reference resolution and Ajv schema compilation. `python3 -B scripts/check-spec-editorial.py` validates local links, anchors and JSON examples.
- Use [read-only](../docs/v02-read-only-provider-kit.md) or [read/write](../docs/v02-read-write-provider-kit.md) qualification for a running endpoint. The [Rust suite](../conformance/README.md) builds and checks a local reference subject.
- [Historical replay](../apps/bdptest/README.md) is a separate, on-demand operation.
