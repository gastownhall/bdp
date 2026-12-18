# Pending behavioral review

These 52 historical test files remain inputs to the [Rust subsumption ledger](../../conformance/gate/src/subsumption.rs). The ledger still compares the exact set of files in both directions. Four retained-v0.1 suites are marked dropped. The other 48 remain pending. Deleting a server does not port its tests.

There is no buildable server in this directory. Routine CI checks the inventory. It does **not** execute these cases or count them toward v0.2 coverage.

## Replay for review

From a clean checkout with Git history, Node 24.22.1 and pnpm 11.20.0, run one file or the entire suite.

```sh
bash scripts/replay-bdptest.sh canonical-reference.test.ts
bash scripts/replay-bdptest.sh
```

The script checks out the [last pre-removal harness](https://github.com/gastownhall/bdp/tree/f08e13b474abb4eeb5da9989e4cec24809aa7ae3/apps/bdptest) into a temporary repository, verifies the remaining cases match it, installs its locked dependencies and builds it. It needs package access and permission to start local listeners. Historical results apply only to that revision.

## What still needs comparison

| Historical cases | Review against the current specification |
|---|---|
| Canonical, discovery and development | Capabilities, route availability, negotiation and refusal behavior |
| Installed references, schema, aliases and wildcard reads | Identity, revision reads, fixtures and installed descriptors |
| Read/update matrix, historical updates, provenance | Visibility, guarded mutations, history and caller attribution |
| Batch and transactional cases | Atomicity where promised, retry identity, failure envelopes and change visibility |

Use the v0.2 specification to author new expectations independently. Document each decision in the Rust ledger. Do not infer a v0.2 obligation from an old status code or a removed transport. Keep pending cases until the ledger owners settle their disposition.
