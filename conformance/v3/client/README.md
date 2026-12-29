# Projected CLI conformance

For RC8 use the [CLI exit matrix](EXITS.md) and the [Core capture check](#offline-core-cli-observations).
For RC8.1.2 see the [CLI vectors](PLAYTEST_812.md) and
[human Delete preview checks](DELETE_PREVIEW.md).

## Reflected CLI product gate

For RC8.1.2 and later, require this check alongside the Core matrix for
each candidate pair. Run from this directory with Python 3.11 and
`requirements.txt` installed. Keep the four disposable services running.

```sh
python3.11 -B -m witness.reflected --bd "$KIT/bin/bd" --bdp "$KIT/bin/bdp" \
  --expect "$KIT/domain-plan.json" --ready "$SESSION/ready.1" --out "$SESSION/reflected"
```

The ready file maps `PG`, `PG_M`, `DOLT` and `DOLT_M` to distinct
`http://127.0.0.1:PORT/` URLs. The two `_M` URLs end in `/v-bdp/`.
Use a new output directory for each run. Retain all eight JSON reports.

* Each binary connects to a disposable peer on each mount. A randomized
  package tests help at each depth, a default nested command, an override,
  aliases, hidden commands, missing arguments and an unresolved command.
  A second inventory omits all resolved paths. The client must discover
  ordinary Package records, follow a renamed binding to the same opaque
  target, and reject mismatched authority, definition pin or member ID.
  No authored hints are needed on the nested operation or its package.
  The sibling command uses nested arrays, a named query type and a
  collection of records. Its help must include the parameter descriptions
  even if a client cannot yet execute that signature.
  The 41 observations per mount also require a successful structured search.
  An ordinary Package supplies the command name without CLI metadata.
  Invoke `search --text ATL` and repeat with a numeric `--limit 5` and
  explicit JSON. Each must send one Call with exactly the supplied arguments
  using POST or an eligible safe GET (form fields or one `bdp-args`).
  Preserve the whole JSON Reply on POST or Outcome on GET, including
  nested hits, scores, snippets and the boolean continuation indicator.
  Help and missing text must send no Call.
  This peer runs locally and requires no public archive or credentials.
  Conflicting placements for one Operation at the same revision must
  suppress both spellings while independent siblings remain listed and callable.
  Two packages then claim one absolute alias in both discovery orders.
  The ambiguous spelling must disappear while the qualified command works.
  The peer then changes the binding and installed ID without reconnecting.
  A successful command must reach the advertised Operation ID exactly once.
* Each live provider must expose a visible non-Core operation. The check
  compares the index with whole reads and the independent plan. When
  resolved paths are absent it derives them from the ordinary Package
  binding, relative member name and any authored hints. This does
  not prove an end-to-end domain Call against that provider.

Supply an independently prepared installation plan, never a copy of the
service response. Under each ready-file role key, map every domain command
Operation ID (including hidden commands) to its authority, member, original
hints and ordered placements. For example, one such entry is

```json
{
  "actions/42": {
    "authority": "urn:example:survey:1",
    "member": "notes/audit/asOf",
    "hints": {},
    "paths": [{"words": ["survey", "notes", "audit", "as-of"], "outside": false}]
  }
}
```

Omitting `--expect` still runs client checks and provider diagnostics.
A provider without an independent plan cannot pass.

Exit 1 means failure. Exit 2 means incomplete coverage when no failure
was detected. Only zero passes. Core-only stores block qualification.
Repository CI runs harness controls without candidate products. Keep the
protocol pin test current when advancing the peer to a new wire version.

## RC6 profile

This opt-in test harness runs public CLI binaries against disposable HTTP peers on loopback. It tests the frozen named Call profile at BDP commit `334454a4fbece71f7b3c6ec14532acecd91de4b7`. It reads that commit with `git show`. The working tree can be at another revision. A shallow clone must include the pinned commit.

## Run

Use Python 3.11, Git and a trusted executable for either client. Run from this directory. In a standalone copy, export `V3_BDP_REPO` with the absolute path of a BDP checkout that contains the commit.

```sh
tmp=$(mktemp -d)
python3.11 -m venv "$tmp/env"
. "$tmp/env/bin/activate"
python -m pip install -r requirements.txt
python -m unittest discover
```

The frozen suite’s two unit test files are also registered in the repository’s artifact shadow route. With the same virtual environment active, run them from the repository root using the pinned Node version.

```sh
node scripts/run-test-route.mjs artifact conformance/v3/client/witness/test_cli_package.py conformance/v3/client/witness/test_client_suite.py
```

Set `BD` and `BDP` to absolute paths of the executables to check. Omit either option to run just one client. Use a new output path for every run.

```sh
python -m witness.client_suite --bd "$BD" --bdp "$BDP" --out "$tmp/run"
python -m witness.client_gate "$tmp/run"
```

Each command gets a fresh client directory, home, loopback peer and event file. The Go client connects before each command. Allow several minutes for the full run. Peer diagnostics go to the job log separately from HTTP events.

The suite saves a JSON trace and a log per job, then writes `report.json`. It continues independent jobs after a failure. The gate checks trace hashes, case IDs, binary consistency and recorded verdicts against the same suite. Run it even if the suite reports failures.

Both commands use exit 0 for a passing run, 1 for observed discrepancies, and 2 for invalid or incomplete evidence. Treat other abnormal termination as infrastructure failure. Preserve the full output directory. To compare builds with the same suite and profile, add `--compare "$tmp/run/report.json"` to a new suite invocation. Each selected job must have the same inventory as its baseline. Compare verdicts by case ID, since diagnostics can include ephemeral ports.

## Coverage

| Surface | Unfamiliar packages | Projection | JSON values and HTTP | Total |
| --- | ---: | ---: | ---: | ---: |
| bd package | 12 | 349 | 459 | 820 |
| bd reflected | — | 357 | 459 | 816 |
| bdp reflected | 12 | 357 | 459 | 828 |

The 2,464 checks overlap. One defaulting bug can fail several cases. A run does not establish that a provider implements these operations.

* **Unfamiliar packages** exercise discovery, help, missing arguments and omitted versus explicit booleans on two synthetic declarations.
* **Projection** checks the exact Call target and named arguments, help, unknown flags, missing required inputs, root aliases, sources, scope encodings, ordered IDs and preview defaults. Each Go surface uses a disposable home and `bd connect`. Only `bd reflected` enables `BD_EXPERIMENTAL_PROPOSED`. The clients never contact a product server during these tests.
* **JSON values** cover 90 generated successes and 356 optional-input cases. The latter exercise 276 individual optional parameters, with both values of 80 booleans. These examples check structural behavior. They do not model application state.
* **HTTP** includes 13 cases for declared failure, fault, cancellation, unknown outcome, gateway and transport failures, pre-dispatch refusal and malformed envelopes. For settled calls the runner checks exit status and the Problem or Outcome body under section 10 of the pinned CLI specification. The JSON profile accepts a complete document on either output channel, including a Reply wrapping the Outcome. It checks for extra dispatches and changed retry keys.

## Contract boundary

The lock covers the public callable index, source, OpenAPI document and six offline schema bundles. The runner checks their hashes, resolves references locally, and verifies the type binding digest. It reconstructs normalized descriptors for projection, simplifying generic references and scalar constraints. The harness does not import a client or service implementation. The pinned profile retains required local scope as explicit null.

A well-formed success envelope carrying a value outside its declared type is outside the verdict. This change leaves open whether clients should reject, preserve or otherwise handle that response. It adds no runtime schema fetching. Streaming, authentication, native application commands, production descriptor generation and live provider interoperability are separate concerns.

## Focused usage checks

From this directory run each applicable command with a trusted absolute executable path.
These Python 3.11 checks use the standard library and run separately from frozen scoring.

```sh
python -m witness.usage bd-package "$BD"
python -m witness.usage bd-asbuilt "$BD"
python -m witness.usage bdp-reflected "$BDP"
python -m witness.usage bdp-asbuilt "$BDP"
python -m witness.usage bdp-direct "$BDP"
```

Each profile uses a disposable home and loopback fixture. The two asbuilt profiles
serve legacy reflection. Use the package and reflected profiles for HTTP discovery.
The peer grants a synthetic integer operation and returns a distinctive result.
The first invocation must succeed and call it exactly once. A failed control
blocks the profile. Each unknown command, unknown flag, missing value, extra
argument and invalid value must then exit 1 with zero invocations and no JSON
Problem. The direct profile also checks malformed filters, selectors and Call
arguments. The report separates discovery traffic (including legacy reflection)
from attempted operations and excludes initial Go connection setup. It checks
usage behavior only, independent of provider authorization and argument encoding.

## Offline Core CLI observations

Use this separate, opt-in check for [revision guards](https://github.com/gastownhall/bdp/issues/1146),
[Show operands](https://github.com/gastownhall/bdp/issues/1151) and
[Delete preview](https://github.com/gastownhall/bdp/issues/1154).
It reads one normalized JSON file per client build, provider build and mount.
It never runs the commands or contacts a service. From this directory with Python 3.11:

```sh
python -m witness.core_evidence --example > example.json
python -m witness.core_evidence --check example.json
python -m unittest witness.test_core_evidence
```

The example shows the complete 22-case format with synthetic answers. For
a real run, build a **new** file from observations. Keep the raw captures
for review. Check each client and provider pairing at root and on a mount
separately. Source labels are self-reported. Exit 0 indicates consistency
within the supplied file only. Exit 2 indicates invalid or inconsistent
evidence. Neither the example nor a passing file establishes coverage.

* Set `source` to `captured` for actual observations. Identify builds in
  `client` and `provider`. Use `mount` of `""` or e.g. `"/demo"`. Copy
  `paths` relative to that mount and the illustrated `hints` subset from
  installed descriptors. Use simple path segments and a direct GET binding
  for Show. Install an unrelated echo operation whose target is a string.
* Give `pins` two distinct readable revisions of `item`. Reserve `absent`
  for an unavailable revision, `missing` for an unknown ID and `retired`
  for a retired permanent ID. Supply the actual `argv` from the projected
  verb onward, excluding global output options. Keep the example's token
  spelling and compact JSON. Record the process `exit` and the indicated
  fields from each CLI result in `emitted`, in order, including Problems.
  Mixed Show's aggregate exit is reported for review. Individual 404 and
  410 commands must exit 4.
* Record **all** application `requests` in order, including retries and
  unexpected reads. Exclude discovery, setup and independent state probes.
  Include method, mounted path with query and HTTP status. Encode the
  revision query value with percent escapes as in the example. For Calls
  record all If-Match values in `ifMatch` and the complete `arguments`.
  Normalize absent and null scope within a local target reference to
  absent. Reject a top-level `arguments.scope`. Normalize omitted cascade and
  explicit false to absent. Reject duplicate keys before conversion.
* **Use fresh, disposable versioned fixtures for every write.** Give
  `item` no dependents and a body containing only the initial title.
  Record the earlier `previousRev` and independently read `before` and
  `after` with ID, current GET status, stored revision and body. After a
  committed deletion use the current 410 plus the tombstone revision and
  null body from history. A 410 alone cannot supply that revision.

This narrow fixture leaves other routes, remote names, array conversion,
cascade consent, direct Call defaults and full response validation outside
the check. It leaves the frozen suite and its scores unchanged.

### Offline RC8 delivery contrasts

From this directory run `python3.11 -B -m unittest witness.test_delivery`.
This uses normalized observations and destructive mutations only. No server,
client process or terminal is started. Apply the same expectations independently
to bd on its BDP route and bdp. Neither implementation earns credit here.

* [CLI §8](../../../specs/src/bdp-cli.lumen.md#8-errors-exit-status-outcome-rendering)
  and [the existing exit matrix](EXITS.md) supply the BDP statuses, bare
  Problems, dispatched outcomes and lost reply. Keep the [native close and
  missing-update cases](https://github.com/gastownhall/beads/blob/d021f43ba033056bf87a02768f85747f418f96b8/cmd/bd/protocol/exit_codes_test.go)
  and [native guard-only status](https://github.com/gastownhall/beads/blob/d021f43ba033056bf87a02768f85747f418f96b8/cmd/bd/update.go#L973-L988)
  on their own route. Status alone establishes no effect.
* Use the Core fixture above with positional hints removed. Keep named
  flags. The unrelated echo target remains flag-only. Include all application
  attempts. Mixed Show aggregation stays ungraded. Reuse the existing
  repeated guard checks with their before and after reads.
* The additional Delete rows use independent versioned fixtures. In the
  two dependent cases a registered policy adds child. The caller can
  delete both but supplied no cascade consent. Record allocated revisions
  and resource change events separately from invocation frames. The direct
  HTTP omission control has no argv or process status.
* For output delivery use the unsafe rename operation from the exit
  matrix with tracing enabled, and a direct GET of item. Record argv
  after scope selection, terminal attachment, exact application attempts,
  projected enter and leave fields, exit, delivery mode and both output
  channels as bytes. The fixed Show response has body "v" and no pin.
  JSON remains machine output on terminals. A requested Markdown Call
  can [settle as a JSON failure](../../../specs/src/protocol.lumen.md#call-format-selection).
  Do not synthesize frames from the request. Missing trace access blocks
  that comparison. Retired option usage produces no application traffic.
  These examples do not grade native presentation or the frozen suite.
