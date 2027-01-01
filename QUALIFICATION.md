# How to qualify a BDP implementation

**Pin by commit before testing. Tag the implementation only after the exact
landed commit passes.** A protocol tag identifies the contract and its tests.
An implementation tag identifies a tested product revision. Neither publishes
a product release.

[RC8.1.3 results and open work](conformance/v3/qualification/rc8.1.3/) ·
[Build identities](conformance/v3/qualification/rc8.1.3/implementations.json) ·
[Client × service matrix](conformance/v3/qualification/rc8.1.3/matrix.tsv)

A client can pass every synthetic test and still fail against a real service.
Run the suite on each implementation independently, then pair every client
with every service. Keep these verdicts separate.

## 1. Freeze the contract and plan the run

The protocol maintainer includes positive and negative conformance cases in
the same PR as each behavior change. Review the affected client and service
cases, generated schemas and CI routing together. Reproduce the old failure
and the corrected behavior. Before stamping the protocol, verify the merged
tree, green main checks and the suite's own controls on that tree. Check that
the runner selects the intended wire version and the fixtures use that
version's declarations. If the tests lag, hold the stamp.

The run owner records the protocol tag object, its peeled commit, tree and
wire version. For RC8.1.3, verify the checkout against the recorded commit
before running any commands from the suite.

```sh
(
  set -eu
  ref=refs/tags/bdp-core-0.2.3-rc.8.1.3
  commit=abb4eb5466f8e5155543e8ddb989fce7d3bf994f
  changes=$(git status --porcelain --untracked-files=all)
  test -z "$changes"
  test "$(git rev-parse --verify HEAD)" = "$commit"
  test "$(git rev-parse --verify "$ref")" = d83883aa64c2dce8db123fe917bf87da5642f270
  test "$(git rev-parse --verify "$ref^{commit}")" = "$commit"
  test "$(git rev-parse --verify "$ref^{tree}")" = d45c71dd0a5219b925bd04aee81bd7cbb9bead62
)
```

**Stop on any nonzero exit.** Correct the checkout before running controls. Record separate suite or supplemental
patch revisions explicitly. Keep the original inventory and results when a
checker changes. Report proposed errata separately until adopted.

### Required targets for the expanded RC8.1.3 run

| Role | Target | Matrix ID |
| --- | --- | --- |
| Client | Beads CLI | `bd` |
| Client | Native Rust reference CLI | `bdp` |
| Client | Rust reference client compiled to WebAssembly | `reference-wasm` |
| Client | Independent Quartz CLI | `quartz` |
| Service | Beads with Dolt | `beads-dolt` |
| Service | Rust with PostgreSQL | `rust-pg` |
| Service | Rust in-memory service compiled to native code | `native-inmem` |
| Service | Rust in-memory service compiled to WebAssembly | `wasm-inmem` |
| Service | Independent unversioned Cedar | `cedar` |
| Service | Independent versioned Indigo | `indigo` |

Schedule **4 clients × 6 services × 2 mounts = 48 combinations**.
Use both `/` and `/v-bdp/` for every pair, including pairs within one
implementation. Every additional client adds 12 combinations at this size.
Every additional service adds eight. Keep earlier, smaller runs intact.

## 2. Pin and build the candidates

Each implementation owner supplies one full source commit for all roles in
their repository. Record the repository, tree, build commands, toolchain,
target triple, features, lockfiles, runtime versions and SHA-256 of every
binary, provisioning tool, fixture and adapter. Record the public base,
mount, stable example ID, capabilities, limits and reset behavior for each
service. Use an immutable source archive and manifest for a reference peer
without a repository. A patch on a base commit can document an experiment.
It cannot earn a tag on the base commit.

Use the same executable for client and server roles shipped together.
Record separate artifacts for different compilation targets. Verify the
hashes before launch. Run the candidate checks below before merge. After
review and green PR checks, land the changes, verify main or the designated
integration branch and its CI, then build and repeat qualification against
the exact landed commits. Never transfer a candidate score to a merge SHA.

### Native and WebAssembly boundaries

For BDP-RS, build the native CLI with
`cargo build --locked -p bdp-cli --bin bdp --example provision`.
For the browser build, install the pinned toolchain's
`wasm32-unknown-unknown` target, run `bash web/build.sh`,
`npm ci --prefix web --ignore-scripts` and `bash web/check.sh` in BDP-RS.
Record the module, JavaScript host, browser version and entry points.
These build checks establish readiness only.

- Drive the Wasm client against an independently selected peer. Trace the
  module invocation and its outbound requests. A JavaScript-only fetch or
  a local session talking only to its bundled service cannot prove this.
- Drive each memory service from independent clients. Verify origin, mount,
  request and response bytes, repeated headers, status and reset behavior.
  Identify which component handles each request. Distinguish in-process
  calls, HTTP adapter tests and actual browser navigation.
- A host may transport bytes and expose process-like streams and exit
  status. It must not implement the behavior being graded, repair malformed
  output or silently fall back to another client or store. If it cannot
  expose a required behavior, mark the check blocked and identify the gap.

## 3. Run standalone conformance

From the pinned BDP checkout, use Python 3.11 with the
[client](conformance/v3/client/requirements.txt) and
[service](conformance/v3/service/requirements.txt) dependencies. Run the
suite controls first. For each client set `CLIENT` to the absolute executable
or reviewed host and `OUT` to a fresh parent directory.

```sh
python3.11 -B conformance/v3/native813/v2/controls.py
gate=conformance/v3/native813/v2/gate.py
python3.11 -B "$gate" client full "$CLIENT" "$OUT/full"
python3.11 -B "$gate" client stress "$CLIENT" "$OUT/stress"
```

Require exit zero, the correct build and version, exact case IDs on each
mount and all cases passing. Full has 1,328 cases. Stress includes those
cases and adds 570. Keep the inventory, replay inputs, report, streams and
per-mount observations. Exit 1 means discrepancies. Exit 2, incomplete
evidence or a missing case holds qualification. Reproduce and retain
supplemental regressions such as duplicate bindings on later pages,
explicit paths, help without dispatch and opaque revision pins.

For each service, provision fresh disposable instances. Capture discovery
before writes. For example, set `ROOT` and `MOUNTED` to the actual PostgreSQL
loopback bases ending in `/` and `/v-bdp/` respectively.

```sh
python3.11 -B "$gate" service PG "$ROOT" "$OUT/root.json"
python3.11 -B "$gate" service PG_M "$MOUNTED" "$OUT/mounted.json"
```

The [pinned runner](conformance/v3/native813/README.md) accepts PG, DOLT,
CEDAR and INDIGO with an optional `_M`. Require all eight reads per mount
and both schema checks. The memory targets need independently reviewed
driver support under their own identities. Never relabel them as PG.
Separately verify media negotiation, missing and tied Accept values,
refusals and paged inventories. Keep direct HTTP and browser evidence distinct.

## 4. Run the live matrix

The matrix owner starts isolated services and records the exact client and
service identities for every row. Use fresh state and a separate saved
context for each client, service and mount. Retain the original failure
before fixing setup or code.

1. Save the target once. Inspect scope, Types, Operations and Core help.
   Compare ordinary and explicit Core Show and List with direct reads.
   Check local connection status. Follow actual continuation links and
   check for missing or duplicate rows.
2. Exercise supported writes with distinct IDs. Capture state before and
   after Create, guarded edit and a stale edit. Verify the stale refusal
   leaves state unchanged. Compare current and pinned reads where offered.
3. Where supported, export with one client and import with another. Check
   truncated input, preview and commit separately. Compare actual effects
   with the reported counts. Label same-store and cross-store runs separately.
4. Restart the service at the same address. Repeat the nine read and status
   checks without reconnecting. Validate retained state or the documented
   memory reset. Record a database restart only if it actually occurred.
5. Stop owned processes and browser sessions, confirm shutdown and account
   for temporary stores. Preserve the evidence outside disposable state.

An independent reviewer reconciles commands, requests where captured,
responses, exit codes, saved identities, state snapshots, transaction
history and shutdown. Direct probes cannot establish a client's actual
wire traffic. Verify application dispatch counts from attributed traffic.

## 5. Decide, tag and publish

Record pass, fail, blocked or pending for every row. Mark an optional
operation inapplicable only with the capability evidence and reason.
A required combination stays visible even if the runner cannot drive it.
An expected refusal passes only with the expected status, output and
absence of unintended effects. Missing evidence, unexplained differences
or unresolved required failures block signoff.

For each failure, keep the smallest reproduction and decide whether the
contract, checker, implementation or setup needs repair. Add regression
coverage, review the fix, record new pins and rerun affected checks.
A changed implementation requires fresh standalone and paired evidence.
Reconcile every final row with the exact set of inputs before signing off.

After independent review clears the required checks, the authorized
maintainer creates an **annotated tag in each implementation repository**
on the tested landed SHA. For example, with `LANDED_SHA` set to that full SHA:

```sh
(
  set -eu
  tag=bdp-qualified-0.2.3-rc.8.1.3
  ref=refs/tags/$tag
  : "${LANDED_SHA:?Set the full tested commit ID}"
  test "$(git rev-parse --verify --end-of-options "$LANDED_SHA^{commit}")" = "$LANDED_SHA"
  git tag -a "$tag" "$LANDED_SHA" -m "Qualified against BDP abb4eb5466f8e5155543e8ddb989fce7d3bf994f"
  object=$(git rev-parse --verify "$ref^{tag}")
  test "$(git rev-parse --verify "$object^{commit}")" = "$LANDED_SHA"
  git push origin "$object:$ref"
  remote=$(git ls-remote --exit-code origin "$ref" "$ref^{}")
  expected=$(printf '%s\t%s\n%s\t%s^{}' "$object" "$ref" "$LANDED_SHA" "$ref")
  test "$remote" = "$expected"
  printf '%s\n' "$remote"
)
```

Stop on any failure and inspect both refs before proceeding. Record the
verified remote tag object and peeled commit. Never move a qualification tag. Use a new identifier for a later
qualification and retain the earlier record. Leave the protocol tag unchanged.

Publish a reviewed record under `conformance/v3/qualification/<version>/`:

- `README.md` summarizes the verdict, tested scope and exclusions.
- `implementations.json` identifies the protocol, suite, implementation
  commits, artifacts, build settings, tag objects and evidence digests.
- `matrix.tsv` records each client, service, mount, initial result, reopen
  result and disposition for each run.
- `DISCREPANCIES.md` links failures, fixes, outstanding decisions and retests.

Keep raw logs in controlled storage. Publish sanitized summaries and digests.
Exclude credentials, private endpoints, user data and machine-local paths.
