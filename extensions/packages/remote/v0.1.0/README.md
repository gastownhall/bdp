# remote 0.1.0 (draft)

[Source](src/remote.lumen.md) · [Manifest](manifest.json) · [Pilot cases](conformance/index.json)

[Projected CLI appendix](generated/cli.md) · [Client examples](src/cli.md)

## Credential helper v1

See the [normative binding and provenance](src/remote.lumen.md#credential-helpers).
The command remains `bd remote login work --provider company` or its
`bdp` equivalent. No separate authentication command group is required.

The offline checker scores 20 local message cases and the digest-pinned
[83 upstream examples](conformance/credhelper/README.md) independently
from the remote CLI counts. CI requires neither client binary. To compare its decisions with the proposed Beads
[#8839 fixtures](https://github.com/gastownhall/beads/tree/fac8f9107897d8bd51cd23bc1197f2767b5c70a8/internal/creds/testdata/credhelper),
supply the directory from commit `fac8f9107897d8bd51cd23bc1197f2767b5c70a8`.
The direct exercise uses Python 3.11+ on Unix and creates its own
disposable loopback identities. It runs a get-only helper and a helper
supporting explicit login and logout, without a live identity or prompt.

```sh
python3 scripts/check-credential-helper.py --fixtures /absolute/path/to/internal/creds/testdata/credhelper
python3 scripts/check-credential-helper.py --exercise
```

These checks cover message examples and action selection. They do not
certify client behavior, real consent, concurrent refresh, timeout handling
or OAuth discovery. Never reuse a score from another provider protocol.

## Shared client regressions

On Unix, pass one or both absolute paths to trusted development binaries.
Each case starts with a disposable home. No live issuer or database is needed.

```sh
python3 scripts/check-remote-accounts.py --bd /absolute/path/to/bd --bdp /absolute/path/to/bdp
python3 scripts/check-remote-accounts.py --bdp /absolute/path/to/bdp --only login --only logout --only whoami
```

The same recording helper checks bd with v0 and BDP, and bdp with BDP.
The canonical spelling probe rejects login locally before verification.
The helper keeps synthetic session state and deliberately damages it on a
second mutating login. Cases check selection, safe reuse across provider
IDs, configuration conflicts, failed replacements, shared and repeated
logout, environment filtering, stderr bounds and malformed negotiation.
The cancellation probes interrupt the second helper in a three-row command
with SIGINT and check the last registration and its continued access.
These process tests use no terminal and simulate no human input.

Loopback read probes require the exact five-second replacement on retry,
the refused-token hash, challenge filtering and no additional get. They
also check identical-token refusal, a second 401 and 403. They do not
grade concurrent callers, write idempotency or real issuer behavior.
The runner returns nonzero on any failed scenario. Report the binary
digests alongside the case verdicts. Never transfer these results to
other client revisions.

## Executable bd profile

From the repository root with Python 3.11 or later, supply a trusted bd executable
by absolute path. The offline CI checker never launches a client.

```sh
python3 scripts/check-remote-cli.py --binary /absolute/path/to/bd
```

The runner checks the corpus and generated files first. It prints the binary
SHA-256 and a verdict for every remote case. It invokes the supplied executable
directly with a fixed command vocabulary, empty stdin, a fresh home and
workspace per case, a restricted environment and a disposable loopback v0
service. The environment bearer fixture uses only a synthetic value. This
isolates test state but does not sandbox a hostile executable.

The `bd-v0-loopback` cases pair an ordered array of symbolic actions with
expected observations. The adapter owns every argument, destination and
fixture. `ok` checks exit success. `json` checks the specified fields, exact
array lengths and order. A null expectation requires an absent field.
`$url` and `$root` denote the fixture endpoint and workspace. `$message`
requires nonempty text. The providers check selects the bearer row. This
profile expects the linked bearer environment and provisioning methods.

The service rejects stale Bd-Project-Id requests before serving an issue.
The guard case also accepts rechecking context and stopping before the read.
The race case removes the registration with a second client while verification
is in flight. The replacement case rejects a second synthetic login and requires the prior
credential on the next protected read. The partial case signs out a bound name and an unbound alias
at the same URL and checks the ordered success and error rows.

Exit 1 indicates a failed check. Exit 2 indicates invalid invocation or no
executable coverage. Exit 0 means all executed checks passed. Prose-only
scenarios report UNSUPPORTED separately and confer no coverage. These include
cooperative cancellation of a pending multi-target flow, issuer discovery
and provider-specific identity evidence. No BDP scope or cross-client
qualification follows from this v0 profile.

## Qualified client probes

These optional Unix checks use separate temporary homes. Supply absolute
paths to trusted native clients. No binary comes from a case file.

```sh
python3 scripts/check-qualified-cli.py --bd /absolute/path/to/bd
python3 scripts/check-qualified-cli.py --bd /absolute/path/to/bd --revisioned
python3 scripts/check-qualified-cli.py --bdp /absolute/path/to/bdp
python3 scripts/check-qualified-cli.py --bdp /absolute/path/to/bdp --references
python3 scripts/check-qualified-cli.py --bd /absolute/path/to/bd --helpers
python3 scripts/check-qualified-cli.py --bd /absolute/path/to/bd --revisioned --helpers
python3 scripts/check-qualified-cli.py --bdp /absolute/path/to/bdp --helpers
```

The bd checks exercise ordered v0 reads and write preflight against a
disposable HTTP service, then pinned BDP Get and guarded delete against
a revisioned fixture. The bdp check starts isolated file-backed child
services and observes update and delete effects on overlapping IDs.

The default bd checks also exercise built-in bearer selection. The
`--helpers` checks use trusted personal mappings in a disposable home
for both clients. Two accounts at the same URL must return west, east,
east and west for a mixed read with duplicates. A conflicting explicit
write must report a target conflict without sending a mutation. A second
mount uses the same account name with a different credential. Rejected
and malformed replacements must leave the prior account usable. Logout
must isolate the other account and mount. These fixture adapters assume
the corresponding product catalog format. Use a Unix host with Python 3.11+.

The reflected probe records the actual operation arguments on a loopback
service. It checks positional, flag and repeated reference binding, literal
strings, local-only and pinned constraints, unknown aliases and ambiguous
grammar. It checks that the destination stays fixed and no lookup reaches
the referenced endpoint during argument binding. Registration-time discovery
is reported separately. These profiles do not establish client parity or
production service conformance. Exit 1 identifies a failed check.

## Shared offline subset

For comparable registration and user fallback checks, run each client
separately with `python3 scripts/check-remote-cli.py --offline-only --binary /absolute/path/to/client`.
This profile uses the same declarative observations for both clients.
It excludes directory setup, provider-dependent actions and service calls,
reporting each excluded case as unsupported for this profile. A loopback
listener records unintended discovery. The results do not replace the
v0, provider or qualified-routing checks above.
