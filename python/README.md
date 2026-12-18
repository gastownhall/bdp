# Python BDP client

This preview provides a synchronous JSON client and a reflected CLI for
trusted, anonymous BDP 0.2.3 scopes. Python 3.11 or newer is required.
The installed client uses only the Python standard library.

From the repository root, install into an activated virtual environment.

```sh
python -m pip install ./python
export BDP_SCOPE=https://example.org/stores/demo/
bdp-python --help
bdp-python show sys/capabilities
bdp-python list --limit 1 --json
bdp-python count
```

Replace the URL with the scope root, including its mount. Core and Stdlib
commands appear directly at the CLI root. For example, the descriptor for
`show` stays at `sys/packages/core/show`, and `show ID` reads `GET /ID`.
`count` sends a Call to the installed Stdlib count ID. Use
`bdp-python reflected --help` for other packages, advertised aliases
and legacy scopes.

Commands can mutate data. Check command help first. Only use a service you
trust to define options, defaults and file or piped input sources.

## Library

```python
import os
from bdp import Client, ProtocolError, Settlement

client = Client(os.environ["BDP_SCOPE"])
print(client.discover())
print(client.show("sys/capabilities"))
for operation in client.operations():
    print(operation["id"]["id"])
```

Use `client.types()` for type discovery and
`client.call(local_operation_id, arguments)` for a named Call. Supply
`key=` only when the operation supports idempotency. The client never
retries automatically. Successful Calls return the value, including
false or null. Catch `Settlement` for a Problem or non-success Outcome
and inspect `.status` and `.body`. Transport and framing errors raise
`ProtocolError`. The CLI emits JSON, including the Outcome for cancellation.

The client stays on the supplied origin and does not follow redirects.
It supports local resource IDs, a ten-second default socket timeout and
JSON responses up to 16 MiB. Authentication, streaming, full schema
validation, remote references and native application commands are outside
this preview.

## Conformance

Use a full clone with historical BDP commit `334454a4` available. From the
repository root, after installation, run the same checks as CI.

```sh
python -m pip install -r conformance/v3/client/requirements.txt
python -m unittest discover -s python -v
bash python/check.sh
```

The mounted tests cover the current GET discovery profile. Core show
uses intrinsic GET. Other projected operations use their installed IDs.
Scopes advertising the earlier `core` capabilities profile use the
legacy Stdlib reflect Call instead.

The [independent client suite](../conformance/v3/client/README.md) uses
that frozen legacy profile. The script packages the client as a Python
zip application so the suite hashes the code it actually runs. The
`--bdp` adapter selects the reflected CLI syntax. The three jobs exercise
12 synthetic cases, 357 projection cases and 459 value and HTTP cases.
The script prints the evidence directory and runs the trace gate even
after a failed probe. This comparison does not certify a live provider or
the complete current protocol.
