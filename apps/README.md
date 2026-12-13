# `apps/` — runnable BDP applications

TypeScript workspace apps built on the BDP packages in [`../packages/`](../packages/). Each has its own CLI entry point and is built and tested from the repository root (`pnpm install --frozen-lockfile`, then `pnpm test`).

- **[`bdp/`](bdp/)** (`@bdp/bdp`) — the BDP command-line client. The `bdp` command surface is described (wire-neutrally) in [`../specs/src/bdp-cli.lumen.md`](../specs/src/bdp-cli.lumen.md); the `canonical-*` sources drive that surface as a client over the protocol.
- **[`bdptest/`](bdptest/)** (`@bdp/bdptest`) — the development and conformance test harness: it stands up a reference service and runs the installed-vs-development contract, discovery, and read/update suites against it. The core conformance gate reads `apps/bdptest` as one of its inputs, so changes here can move the gate.

**Nothing in `apps/` is normative.** These are implementations; the specification lives under [`../specs/`](../specs/README.md). File discrepancies between an app and the spec as issues in this repo.
