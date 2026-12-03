# `packages/` — BDP TypeScript libraries

The `@bdp/*` workspace libraries that the apps in [`../apps/`](../apps/README.md) are built from. **Nothing here is normative** — these are implementation; the specification lives under [`../specs/`](../specs/README.md). File discrepancies between a package and the spec as issues in this repo.

Everything layers over `@bdp/protocol`, and the layering is machine-enforced by [`../scripts/check-dependency-boundaries.mjs`](../scripts/README.md):

- **`protocol/`** (`@bdp/protocol`) — the base layer; the shared wire/protocol types. No internal dependencies.
- **`config/`** (`@bdp/config`) — configuration, over `protocol`.
- **`client/`** (`@bdp/client`) — the protocol client, over `protocol`.
- **`server/`** (`@bdp/server`) — the service side, over `protocol`.
- **`conformance/`** (`@bdp/conformance`) — conformance primitives, over `protocol`.
- **`bd-domain/`** (`@bdp/bd-domain`) — domain layer, over `client` + `protocol`.
- **`adapter-in-memory/`** (`@bdp/adapter-in-memory`) — an in-memory service adapter, over `protocol` + `server`.

Built and tested from the repository root: `pnpm install --frozen-lockfile`, then `pnpm test`. Adding a cross-package dependency requires updating the boundary map in `check-dependency-boundaries.mjs`, or CI fails.
