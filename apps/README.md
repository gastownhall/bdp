# `apps/` — runnable BDP applications

- **[`bdptest/`](bdptest/)** (`@bdp/bdptest`) — the development and conformance test harness: it stands up a reference service and runs the installed-vs-development contract, discovery, and read/update suites against it. The Rust conformance gate under [`../conformance/`](../conformance/) walks `apps/bdptest/src` as its TypeScript subsumption ledger (see `conformance/gate/src/subsumption.rs`), so this tree is retained until that ledger is settled.

**Nothing in `apps/` is normative.** These are implementations; the specification lives under [`../specs/`](../specs/README.md). File discrepancies between an app and the spec as issues in this repo.

> The v0.1 TypeScript validation estate — the `bdp` CLI app and the `packages/*` workspace it was built on — was retired in #422. `bdptest/` is retained only as the source listing for the Rust conformance gate's subsumption ledger; its own retirement is sequenced with that gate.
