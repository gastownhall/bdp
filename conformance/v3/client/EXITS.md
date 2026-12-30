# RC8 CLI exit matrix

Run this opt-in check of [CLI §8](../../../specs/src/bdp-cli.lumen.md#8-errors-exit-status-outcome-rendering)
with Python 3.11 and the standard library from `conformance/v3/client`.
The tests use a separate Python process as the CLI. To check a real
implementation, set `BDP` to a trusted executable that accepts the
direct `bdp call` syntax.

```sh
python3 -B -m unittest witness.test_rc8_exits
python3 -B -m witness.rc8_exits "$BDP" > exits.jsonl
```

The runner emits 15 cases at each of `/` and `/v-bdp/`.
Each line records one case with its mount and connection reads, the expected response, observed exit,
stdout, stderr, discovery reads, attempted operations and independent
verdicts for exit, output and requests. Inspect the captured output
before sharing it. The runner exits 0 for a pass, 1 for a discrepancy
after the positive control and 2 for a blocked or incomplete run.
An absent or incompatible binary cannot earn refusal credit.

## Cases

Every case starts with a fresh home, working directory and loopback
peer. The control must send one matching POST and report its success.
The other cases change only the response, except that usage passes
`--arg bad` in place of `--arg ifRevision=r7`. Usage must send no
operation. All other cases require exactly one attempt.

| Input or HTTP response | CLI exit | Machine result |
| --- | ---: | --- |
| 200 success | 0 | Returned value, success Outcome or Reply |
| Malformed argument | 1 | No Problem or settlement |
| 404 resource-not-found, 412 revision-mismatch, 422 limit-exceeded | 4 | Each tested as both a bare Problem and a dispatched fault |
| 501 capability-not-supported | 3 | Both a bare Problem and a dispatched fault |
| 502 upstream-failure | 5 | Dispatched fault |
| 409 declared failure | 4 | Failure with its declared error |
| 200 canceled | 0 | Canceled Outcome, tested with and without a reason |
| Peer closes after reading the write, before sending a status | 5 | No settlement and no repeat |

The peer distinguishes a bare `application/problem+json` refusal from
an `application/json` Reply under [Protocol §5.4](../../../specs/src/protocol.lumen.md#s5-4).
It supplies the same Problem in each pair. The interruption leaves
execution unknown. It establishes neither cancellation nor rollback.

## Profile boundaries

The runner first runs `connect <loopback-url>` in a fresh home. It requires
a successful root read at the exact mount and no application request
during setup. Failed setup blocks the run even for a usage case.
It then invokes `--output-format json call actions/rename --arg ifRevision=r7`
with pipes, no stdin and a 15-second timeout. It serves synthetic
`0.2.3-rc.8.1.2` discovery, capabilities, inventories and the operation
descriptor with the archived combined Model authority. Operations accepts
array JSON or a single JSON Page. Discovery during Call is recorded
separately from connection reads. The previous `--scope` invocation
failed before any HTTP request on Rust. That is a blocked control, never
evidence of a successful usage refusal.
The operation is unsafe and non-idempotent with no keyed retry support.
This small fixture accepts a Content-Length framed request up to 64 KiB,
a single `Accept: application/json`, `outputFormat: "json"`, the named
argument and no idempotency key. Other routes or request profiles need
a different peer. The fixture does not grade version negotiation,
validate every header or implement a package store.

CLI §8 leaves the choice of output channel open. This profile accepts
one complete UTF-8 JSON document on either channel. It compares decoded
values with unique object keys, allowing whitespace and key reordering.
A bare Problem may appear directly or inside a single `problem` field.
A dispatched result may appear as the complete Outcome or the exact
Reply, including correlation fields. A nested Problem alone loses the
fault arm. Plain diagnostics may accompany the result on the other
channel or appear on either channel for usage and interruption. The
check rejects additional JSON objects, arrays or standalone JSON lines.
Review prose diagnostics separately for unsupported claims about effects.

This exercise covers the shell behavior in [#1345](https://github.com/gastownhall/bdp/issues/1345).
It gives no provider, streaming, production client or Protocol-only
verdict. The [generated suite](README.md) and its scoring stay separate.
