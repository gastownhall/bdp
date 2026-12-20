# Projected CLI conformance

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

The two unit test files are also registered in the repository’s artifact shadow route. With the same virtual environment active, run them from the repository root using the pinned Node version.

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
