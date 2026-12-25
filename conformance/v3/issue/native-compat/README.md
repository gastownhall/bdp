# Native Issue operand evidence

This offline check covers a subset of [CLI native parity](../../../../specs/src/bdp-cli.lumen.md#cli-native-issue-parity-preserve-native-issue-and-dependency-commands)
for [#1267](https://github.com/gastownhall/bdp/issues/1267). It does not run clients.

## What can be compared today?

The native reference is Beads [c9d5848a9](https://github.com/gascity/beads/tree/c9d5848a9f844883f269ec59442bb95a0fdc5311).
The [Issue operations](../../../../specs/src/packages/issue/rc7/operations.lumen.md)
have these limitations at BDP 1c7028fb.

| Native input | Evidence required | Declaration boundary |
| --- | --- | --- |
| [dep cycles --include-tracks](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/dep.go#L1861) | Compare the same mixed tracks and blocks cycle with and without the flag | The cycles operation has zero parameters. Dropping the flag changes the answer. |
| [dep relate and unrelate](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/relate.go#L17-L49) | Check both directions and unchanged readiness | Neither verb is declared here. Two generic writes cannot establish a single projected action. |
| dep A --blocks B, dep add B A, dep rm B A | Compare the dependent, blocker and readiness on each side | The source is B. The ordered add and remove slots alone do not establish alias support. |
| [close A B](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/close.go#L203-L211) | Observe a single store commit, including a case where only A succeeds | A single Issue target cannot carry a multi-ID action. A batch may skip a refused Issue. |
| close with stale guard | Compare exit, result and unchanged state | Selecting a revision and guarding a write are different operations. |

## Replay

From the repository root run the following.

```sh
node scripts/run-test-route.mjs artifact conformance/v3/issue/native-compat/test_operands.py
python3 -B conformance/v3/issue/native-compat/operands.py captures.json
```

The first command uses synthetic data and deliberate mutations. The second
needs a separately collected JSON object. See [fixture()](test_operands.py)
for its shape and [CASES and REFS](operands.py) for exact arguments.
Keep binary hashes, service version, discovery, raw traffic, machine output,
commit evidence and any normalization rules with that object. Use only
disposable data. Review the raw evidence before crediting a match.

* For each CASES key run native and projected on equivalent fresh fixtures.
  Record argv after the executable, including the final JSON flag, numeric
  exit, parsed JSON and independent before and after snapshots. Each endpoint
  has status, ready and sorted outgoing [kind, target] edges. Keep any other
  fields needed to detect incorrect effects. Record commits as ordered groups
  of sorted changed owner IDs from durable evidence. Use open demo-a and
  demo-b with no other edges. Seed the indicated edges for removal and cycles.
  For partial, make only B ineligible. Substitute a real stale token on both
  clients and normalize it to stale. For cycles also record the returned
  cycle IDs, rotated to start at A and without a repeated final node.
* Derive expected_request from the selected binding and fixture **before**
  replay. Capture every application request after discovery as method,
  resolved ID and decoded arguments. Exclude independent verification reads.
  Mark an unsupported projection unavailable only with local failure, no
  dispatch and unchanged state. The checker exits nonzero for gaps.
* REFS are separate projected transport controls. Record ordered GET triples
  with decoded ID and revision, including null for current. A pinned delete
  and a reserved action ID must fail locally with usage exit 1. These cases
  compare transport and effects only. They give no native pin parity credit.

A match describes the supplied observations only. The checker cannot attest
their provenance, establish isolation during a transaction, or supply missing
bindings. Real paired captures and the implementation PR remain outstanding.
