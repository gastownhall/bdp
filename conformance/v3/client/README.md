# Black-box CLI conformance

Give the harness one trusted executable. It starts disposable loopback HTTP
peers, creates temporary homes and working directories, invokes ordinary CLI
commands and checks their traffic and JSON. No product service, database,
repository history, login, shell evaluation or permanent configuration is
required. Use a disposable runner. A private environment is not a sandbox
for an untrusted executable.

## Contract inputs

The RC8.1.3 peer derives its catalog from the current Model and Core
sources and the combined generated bundle. Run from a complete checkout
with both specs/src and specs/generated. See the [pinned native
profiles](../native813/README.md) for full and stress receipts and the
separate read-only service check.

Keep the historical inline schema inputs in fixtures/rc812 intact.
To reproduce the previous runner use a separate checkout of
`9af6d0f3401aaebd2665357107cd6aed889e918d`. Changing the version selector
alone cannot restore that catalog.

## Run from the repository root

Use Python 3.11 or later. Make sure that the virtual environment provides
`python3` on PATH.

```sh
python3.11 -m venv /tmp/cli-witness
. /tmp/cli-witness/bin/activate
python -m pip install -r conformance/v3/client/requirements.txt
./bdp-conformance client --seed 812 --inventory > expected.json
./bdp-conformance client --seed 812 --executable "$CLIENT" --output run
./bdp-conformance client --executable "$CLIENT" --replay run/replay.json --output rerun
```

Set CLIENT to an absolute path to bd or bdp. Each output path must be fresh.
Omit the seed for a new sample. Replay repeats both mounts and setup,
including prior stateful commands. Ports, temporary paths and correlation
IDs vary. Compare by case ID. The default full profile uses one seed.
`--profile quick` is diagnostic. The `stress` profile adds boundary cases and
`exhaustive` repeats stress with three consecutive seeds. This is bounded
sampling. The shared product gate stays on the original full profile.

```sh
./bdp-conformance client --seed 812 --profile stress --executable "$CLIENT" --output pressure
```

Stress reads each generated operation path and parameter declaration.
Seed 812 schedules 1,898 observations. The generated peer has 28 operations.
Command help runs at every depth. A six-parameter operation exercises
all 16 subsets of its four optional parameters, including explicit false,
zero, empty text and quoted CSV.
It enumerates derived long options, explicit names, aliases, short options
and file sources. For each it schedules a positive control and a malformed
invocation using the same spelling on that command. A missing positive
fixture stops generation. An unsuccessful positive blocks credit for a
refusal. The final positional rest parameter has no option.

Stress includes typed input and returned value boundaries, positional and
named inputs, aliases, CSV and file sources, explicit targets, duplicate
guards, conflicting preview switches and repeated patch operands. For
single-valued controls the safety expectation is refusal before application
traffic. Repeated cascade in particular is a conservative stress expectation.
The data-only cases use an empty data set and a deliberately noncanonical
JSONL file via file and stdin, including a missing trailer. They compare original upload bytes, query parameters, media,
export records and zero-count reports. The 8.1.1 Core signature has no
dataOnly operand, so these cases are explicitly blocked there.

The first selected BDP-Version chooses the wire token for the peer.
The minimum is `0.2.3-rc.8.1.1`. A request without an initial selection
gets the default (`--default-version`, initially `0.2.3-rc.8.1.3`).
The peer confirms the selected version consistently. The suite does not
inspect the executable's release number. It measures current CLI behavior
even on an older compatible wire, so newer CLI features can fail there.
8.1.1 uses its own public Model and Core authorities and 26 point records.
Later numeric RC triples use the current generated fixture. A pass covers
only the tested contracts, never future additions. Only use
`--expect-version` to demand a specific wire token in a pinned job.

## Diagnose one observation

```sh
./bdp-conformance client --seed 812 --case 0-mounted/reflection.auto-search --executable "$CLIENT"
./bdp-conformance client --executable "$CLIENT" --replay run/failures/0-mounted-reflection.auto-search.json
```

Use a scheduled ID from the inventory. The runner rebuilds the fixture and
required setup or positive controls in fresh directories. The report grades
the requested ID only. The supplied executable is always explicit. Recorded
argv, binary paths and shell snippets in evidence never execute on replay.
Keep the complete original run for failures dependent on earlier commands.

* `summary.txt` groups outcomes by family and lists individual retest commands.
* `requirements.json` tracks CLI source ranges, named clauses, options and
  limitations. Source changes require review of this ledger.
* `coverage.json` links related observations to each range. A passing example
  alone cannot establish the entire range. See [coverage limits](COVERAGE.md).
* `flags.json` indexes long option spellings in recorded argument vectors and
  lists cited spellings absent from those vectors. Operands can look like flags.
  Blocked rows may describe planned arguments only. `sites` pairs the
  generated operand checks by command, target, parameter and spelling.
  `refusalOnly` explains forbidden projected or retired options.
* `failures/` and `discrepancies.json` retain the seed, evidence references
  where observed, applicable source ranges and reasons for investigation.

## Product CI

```sh
python conformance/v3/client/product_ci.py --executable "$CLIENT" --output run-ci
```

The shared adoption job deliberately requires the current 8.1.3 wire and
seed 812. It independently asks for the expected IDs before the run,
checks both versions, the executable digest before and after, exact
results and per-command observations. Archive the entire output directory
even on failure. The general runner above keeps the version floor.

The run returns 0 for all scheduled cases passing, 1 for discrepancies
and 2 for incomplete or invalid evidence without an observed failure.
Treat any other exit, absent report or missing ID as a failed gate.
`inventory.json` identifies the expected cases. `report.json` contains the
binary digest, selected versions, seed, profile, counts and result map.
`discrepancies.json` indexes failures and blockers. Each mount contains
observations with argv, requests, exit, stdout, stderr and errors. Core
commands also record before, after and effect IDs. Missing prerequisite
evidence is blocked. A passing harness control establishes no product grade.

## Full profile contract

The seed determines the transient argument lists, installed names, operation
addresses, argument names, preview token and expected data. Each invocation
runs without a shell. The peer serves Operations, Types, Packages, point
reads and application routes. The oracle builds its expected cases before
observing the client. It compares request counts, mount, verb, target,
operands, typed JSON, status, process exit and rendered result. Read
responses are programmed examples. The peer applies the tested edits and
guards to disposable state. The product supplies no expected answers.

| [CLI contract](../../../specs/src/bdp-cli.lumen.md) | Cases per mount | Observations |
| --- | ---: | --- |
| §§1, 7 | 19 | Connect, local status, malformed forms in separate workspaces, preservation, scope, indexes, clear and Core bootstrap |
| §§2–4, 6, 8 | 229 | Generated operations, flags, help, references, repeated CSV, nested values, literal addresses, caller controls, invalid input, faults, cancellation and damaged responses |
| §§3, 5, 6 | 375 | Seven ordered reads and guarded writes, 274 playtest cases, 70 modifier cases and 24 matched controls |
| §§3, 6, 7 | 41 | Reflected paths, aliases, rebinding, collisions, structured search, GET and POST |
| Total | 664 | Root and /v-bdp/ give 1,328 scheduled IDs |

An unavailable explicit Core List on an intrinsic-only peer uses both a
working intrinsic List there and an installed Core List elsewhere as
controls. Disabled List selection leaves Show independent. Refusal checks
reject application traffic, missing conflicting names where required and
structured settlements on usage errors. A failed prerequisite edit blocks
its dependent writes.

The scope is synthetic executable behavior. Service persistence, authorized
data visibility, browser behavior, presentation layout, Markdown and live
feeds need separate evidence. The suite does not yet exhaust every hint,
service-defined flag, stream or transfer mode. See [scope and gaps](COVERAGE.md).
The former frozen RC6 client gate, adapters and lock are retired. They
remain reproducible from BDP commit `01e9dd4fc` with its historical checkout.
Service-side compatibility suites and archived scores remain separate.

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
the check. Historical scores stay unchanged.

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
  These examples do not grade native presentation or historical compatibility.

## Saved Show and List regression

From this directory run `python3.11 -B -m witness.intrinsic_reads /absolute/path/to/bdp`.
Use the same Python dependencies and disposable environment as above.
This separate intrinsic regression checks the ordinary saved client against
a synthetic HTTP peer on both mounts. It leaves the fixed product CI
inventory unchanged.

Each mount exercises Show and List with limits one and zero. Empty and
asymmetric inventories expose no matching installed member. A second
profile supplies the full catalog in pages. Compare CLI output to a direct
GET, including a distinct metadata integer, signed nested integers and adjacent
values beyond binary64 precision. The asymmetric List returns one of two
rows at limit one and both rows at limit zero. The installed List POST comparison unwraps the successful Reply.
Check refusal on a duplicate binding in the final page, interrupted discovery,
an incompatible signature and a denied read. Count application requests
separately from discovery and reject fallback.

These 42 cases exercise a Page-capable client using direct Show and either
direct List or installed List POST. They do not qualify alternate route
choices, RC8.1.3 or a deployed provider. Run the grader controls separately
with `python3.11 -B -m unittest witness.test_intrinsic_reads`.

## Historical Core operand probe

From this directory run a trusted executable against the matching historical
inline-schema peer. Pass a fresh output directory per run.

```sh
python3 -B -m witness.operand_probe /absolute/path/bd 0.2.3-rc.8.1.1 /tmp/bd-operands
python3 -B -m witness.operand_probe /absolute/path/bdp 0.2.3-rc.8.1.2 /tmp/bdp-operands
```

Each mount uses a fresh connection. Its report records the executable digest,
bootstrap and 27 commands. Every command starts with fresh synthetic data.
Check the named and positional operands, repeated guards in both orders,
stale refusal, preview, explicit commit and missing cascade consent. Mixed
Show compares the ordered JSON values and requests, including the repeated
pin and individual misses. Record the aggregate exit without prescribing a
specific number. A failed connection blocks the remaining commands. A failing
positive control prevents claiming the corresponding negative in isolation.
Any discrepancy fails the run.

The fixtures retain their declared parameter hints and historical 410 code.
These observations cannot establish hint-free projection, native RC8.1.3
schemas, provider persistence or the behavior of a real service. This
opt-in run leaves the product CI inventory unchanged.
