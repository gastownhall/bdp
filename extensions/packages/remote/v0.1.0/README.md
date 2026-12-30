# remote 0.1.0 (draft)

[Source](src/remote.lumen.md) · [Manifest](manifest.json) · [Pilot cases](conformance/index.json)

[Projected CLI appendix](generated/cli.md) · [Client examples](src/cli.md)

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
is in flight. The partial case signs out a bound name and an unbound alias
at the same URL and checks the ordered success and error rows.

Exit 1 indicates a failed check. Exit 2 indicates invalid invocation or no
executable coverage. Exit 0 means all executed checks passed. Prose-only
scenarios report UNSUPPORTED separately and confer no coverage. These include
cooperative cancellation of a pending multi-target flow, issuer discovery
and provider-specific identity evidence. No BDP scope or cross-client
qualification follows from this v0 profile.
