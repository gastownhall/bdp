# V3 service metadata corpus

This opt-in RC7 experiment targets [BDP 722d28ee](https://github.com/gastownhall/bdp/tree/722d28ee481657aa153a4b4e9b8445c3d5042317/specs/src).
It leaves RC6 grading unchanged. Only Python 3.11 and the standard library
are needed. Run from `conformance/v3/metadata`. For a source ZIP of the
draft, also extract the [pinned spec archive](https://github.com/gastownhall/bdp/archive/722d28ee481657aa153a4b4e9b8445c3d5042317.zip)
and append `--spec-root /path/to/extracted-repository/specs/src` to each
command. This verifies all digests offline and never invokes Git.

```sh
python3 -B run.py --controls
python3 -B run.py > corpus.json
python3 -B run.py --lane service --inputs > service-inputs.json
```

The runner verifies four source digests and resolves the cited headings to
pinned line links. With no explicit directory, local files are used when
their hashes match. Otherwise the runner reads pinned Git objects.
For a shallow checkout, first run
`git fetch origin 722d28ee481657aa153a4b4e9b8445c3d5042317`. The
default export includes expectations. Use `--inputs` for independent adapters.
The corpus digest covers the ordered cases including expectations.
The controls exercise the grader with 144 synthetic observations and 520
deliberately damaged observations. These counts give no product credit.

| Lane | Cases | Evidence |
| --- | ---: | --- |
| client | 43 | Fresh CLI, captured discovery and target HTTP |
| session | 2 | Scope and account switches within a long-lived client |
| install | 18 | Acceptance or rejection before publication |
| service | 81 | Raw HTTP, effective inputs, handler and effect observations |

## Client

```sh
python3 -B run.py --client /absolute/path/to/cli --save fresh.json
python3 -B run.py --lane client --grade fresh.json
```

Pass a trusted executable accepting root commands with `BDP_SCOPE`. The
peer creates a fresh home and a loopback scope mounted at `/demo/`.
The direct bootstrap commands are `discover`, `capabilities`, `types` and
`operations`. These names are adapter conventions. Use a wrapper for
different command prefixes. The final GET matching the requested path
is the explicit target. All preceding inventory reads, even of the same
URL, must omit user metadata. The synthetic operation
named list exercises binding and returns integers. It is a test signature,
not a Core list result oracle. Show uses intrinsic GET. No live account
or credentials are needed. The binary hash covers the entry file only.
Record the source or installed package digest separately for script launchers.

An invalid-input refusal earns no credit if the corresponding positive
control fails. A CLI lacking all service flags would otherwise appear to
pass the refusal cases. Wire assertions cover decoded header values, exact
arguments and metadata, omission, and representation selection. Client
presentation and client-side terminal Reply validation are outside this lane.

## Python session check

From the repository root with Python 3.11, run
`python3 -B conformance/v3/metadata/run.py --lane session --adapter python/test_metadata_session.py`.
Each scenario exercises the Python command projector in one process.
The scope case uses two loopback services. The account case keeps the same
client and URL while the peer changes the caller-visible declarations.
This tests refresh and isolation without exercising login. Both cases
capture the new request metadata and count dispatches of the stale flag.

## Adapters and offline replay

```sh
python3 -B run.py --lane service --adapter /absolute/path/to/adapter --save run.json
python3 -B run.py --lane service --grade run.json
```

Each adapter process gets one JSON stimulus on stdin without expectations.
Write one observation as JSON to stdout and exit zero even for a product
refusal. A process failure or 30-second timeout stops the run. Use isolated
stores and synthetic data. Captures can include raw headers and bodies.
Never submit credentials. For existing captures, supply a JSON object with
the exported `source` and `corpus` hashes and `observations` keyed by
every case ID in the selected lane. Duplicate keys and missing or extra
cases invalidate replay. Exit 0 means the selected check passed, 1 means
mismatches and 2 indicates an incomplete run or invalid input.

- **install** returns `{"accepted":true}` only after successful installation.
  The fixture replaces each affected declaration or format list. Check
  publication separately from service runtime support.
- **session** starts in the first context, switches scope or account without
  restarting, then invokes the second command and attempts the stale flag.
  Capture the actual first and second request metadata objects, whether the
  new caller view was loaded, and the stale command disposition and dispatch
  count. For example, `{"first":{"workspaceId":"engineering"},"second":{"zone":"west"},"refreshed":true,"oldFlag":"reject","oldTargets":0}`.
- **service** starts a disposable fixture per case, holds state across its steps
  and returns one observation per step in order. Send the supplied body text
  byte for byte. Preserve header pairs separately, even when names match.
  Append paths to the scope root. An empty path requests discovery.
  Do not add Accept when absent. Use independent instrumentation for reads,
  handler entry, effective arguments, effective metadata and committed effects.
  Counts are deltas. Rejected requests and recovered retries must not invoke
  the handler. A fixture without instrumentation cannot claim these checks.
- **client** can also use an adapter. Return `events` in wire order, each
  with method, mount-relative path, header pairs and raw body string, plus
  the process `exit` and `help` text.

### Service fixture contract

Install a controlled Call at `actions/42` with the supplied declarations.
Use a counting handler with one effect on success and none on other
settlements. Its normal result is `[17,23]`. Use each step's `settle` to
select the final outcome. Domain failure carries `"declined"`, fault carries
a 400 Problem and JSON cancellation requires HTTP 200. The direct result
is `seq<integer>`. Derive offers from the signature. Honor only `Accept`
for output selection. Reject `outputMode` in metadata or a header mirror.
For streams send a success opening with null value, then both integers before
settlement. Supply `{"traceId":"t1","extra":{"sequence":[1,2]}}` as Reply
metadata through the fixture. Keep a completed keyed result available.
Apply `newDefaults` to the current declarations before a retry without
changing the installed identity. Set `authorized:false` to deny an
authenticated caller. Return the original Reply on recovery.

For GET provide the resource at `notes/a`, support Markdown projection and
return a declared traceId of `t1`. Compare each successful representation
with the fixture independently of its metadata headers. Expose the effective
read context after binding. All four bootstrap GETs (root, capabilities, types and
operations) accept missing required metadata while validating supplied
fields and applying defaults. Descriptor point reads still require it.

For `emptyReadOnly`, use an authorized read-only scope with no visible types
or operations. Omit the handler. Supply each raw JSON response in `body`.
Capabilities must advertise both indexes and both GETs must return `[]`.

Example adapter observation for one successful Call follows.

```json
[{
  "status": 200,
  "media": "application/json",
  "headers": [],
  "dispatch": 1,
  "effects": 1,
  "effective": {"workspaceId":"engineering","trace":true,"budget":10,"label":"label","tone":"red","nil":null},
  "arguments": {"limit":2},
  "body": "{\"callId\":\"c1\",\"cause\":\"c1\",\"metadata\":{\"traceId\":\"t1\",\"extra\":{\"sequence\":[1,2]}},\"outcome\":{\"kind\":\"success\",\"value\":[17,23]}}"
}]
```

Use the media type without parameters. On successful GET supply
`representationUnchanged` and raw header pairs. For JSONL and SSE pass the
raw UTF-8 text, preserving trailing newlines, and `complete` from the
transport. JSONL needs explicit completion. SSE needs a dispatched terminal
event. The service adapter owns transport capture. A bare Problem needs
status, media, body and zero dispatch and effect counts.

## Advisory cross-format replay

Protocol requires these semantics. The advisory switch keeps retention
fixture coverage separate from ordinary service checks.
Its results never enter the pinned 144 cases. Use the same switch for
export, adapter execution and replay.

```sh
python3 -B run.py --advisory-replay --controls
python3 -B run.py --advisory-replay --inputs > replay-inputs.json
python3 -B run.py --advisory-replay --adapter /absolute/path/to/adapter --save switched.json
python3 -B run.py --advisory-replay --grade switched.json
```

Every ordered pair of distinct formats from JSON, JSONL and SSE has two
scenarios. Complete the first keyed sequence with one effect. Before the
second request configure the fixture according to the step's `recovery`.

- With `full`, retain all items and the original Reply. Require the same
  call ID, cause, metadata and success with items 17 and 23 in order.
  JSON carries the array in the Reply. Streams deliver items separately
  and use a terminal null success value.
- With `unavailable`, retain the key and evidence of the effect but make
  the complete result unrecoverable. Require a bare HTTP 503
  `committed-result-unavailable` Problem before any new dispatch.

Neither retry may execute the operation or repeat the effect. The
12 synthetic controls reject 156 mutations. Live evidence requires a
fixture that can control result retention.

### Limits and open questions

Bootstrap waives only missing required keys. Other defaults still apply. The peer
uses literal `metadata["extern.cli"].flag` on service parameters and
leaves the existing operation parameter hints unchanged.

The replay supplement covers successful sequences. No cross-format
failure after partial output, seven-day durability, restart, replica,
overlap, authenticated identity, browser CORS, header-size boundary or
live provider qualification is implied.

## Reference tracing and retention exercise

Run the following from this directory with Python 3.11 and the service
test dependencies. The CI step uses only loopback peers in fresh child
processes and disposable SQLite databases. It has no external URL input.

```sh
python3 -m pip install -r ../service/requirements.txt
python3 -B retention.py
```

The exercise checks [Protocol §§5.8 and 5.9](../../../specs/src/protocol.lumen.md#s5-8)
against the current public Set 1 manifest. It verifies the Protocol and
wire source hashes and schema bytes, then validates the capabilities,
events, refusals and replies used by the scenarios. The advisory replay
case digest is checked separately. This leaves the frozen profiles and
their case counts unchanged.

- **#979** reads capabilities with tracing omitted, disabled and enabled.
  An observer captures the complete finite JSONL feed after each request
  and separately counts dispatches and committed revisions through a
  read-only database connection. An unchanged save, malformed input, a
  safe read, an update, a disconnect and a fault after commit yield
  exactly three updates. Tracing adds four pairs of correlated frames.
  The caller closes its TCP connection after the first JSONL item.
  The peer waits for EOF before committing. The next feed read must see
  that commit and its settlement when tracing is enabled. Recovering the
  result with the same key must leave the feed untouched.
- **#980** persists a client request and time before sending. It uses
  a second process against the same journal to replay after losing the
  stream tail. The replacement rejects fresh calls under the old signature.
  Revocation blocks the saved response. Changed arguments, operation or
  caller metadata conflict. An authorized retry recovers the same sequence,
  call, cause, transaction and metadata. Removing the result while keeping
  commit evidence requires a bare 503 `committed-result-unavailable`.
  Two simultaneous peers also exercise a pending invocation. A barrier
  holds the first after durable acceptance. Its retry returns a bare 503
  `outcome-unknown`. One run then completes the original request.
  Another kills that process before its first effect and retries against
  both the surviving peer and a new process. The observer must see one
  dispatch in each run, with one and zero effects respectively.
- **#1203** distinguishes these cases from known non-execution. A bare
  503 `temporarily-unavailable` permits a delayed retry with the same key.
  An unsupported key produces a bare 501 before dispatch. A separate
  unkeyed operation commits after its caller disconnects. The observer
  verifies the effect and the absence of any receipt without resubmitting.
- **Timing** uses injected seconds, with acceptance seven seconds after
  the client's first attempt. The test checks a 60-second client margin,
  clock uncertainty, a copy still in flight one second before the server
  deadline, and reconciliation after the binding is forgotten.
- **Cross-format recovery** reuses all 12 advisory cases and the independent
  grader above. Each retry runs on a replacement process. The exercise also
  checks the 156 synthetic negative controls.

This fixed test fixture uses one simulated principal, one shared local
journal and a controlled replacement signature. It demonstrates the
protocol behavior under those conditions. It does not qualify a product
provider, real credentials, seven elapsed days, multi-host storage or
recovery after loss of the journal itself.
