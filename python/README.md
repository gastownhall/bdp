# Python BDP client

This preview provides a synchronous JSON client and a reflected CLI for
trusted, anonymous BDP 0.2.3 scopes. Python 3.11 or newer is required.
The installed client uses only the Python standard library.

From the repository root, install into an activated virtual environment.

```sh
python -m pip install ./python
export BDP_SCOPE=https://example.org/stores/demo/
bdp-python --help
bdp-python capabilities
bdp-python list --limit 1 --json
bdp-python count
```

Replace the URL with the scope root, including its mount. Core and Stdlib
commands appear directly at the CLI root. The wheel recognizes the exact
Core and Stdlib authority URIs in the [Set 1 manifest](../specs/generated/set1/manifest.json)
at build time. Legacy recognition uses complete scope, ID and revision
triples for RC6, RC5.1 Core and the v1 test peer. A matching name or
address alone cannot grant root command status.

`show ID` and `show --target ID` read `GET /ID` regardless of the
installed descriptor address. Use `ID@REV` to read a particular revision.
`count` sends a Call to the installed Stdlib count ID. Use
`bdp-python reflected --help` for other packages, advertised aliases
and legacy scopes.

On scopes using GET discovery, `bdp-python show a b@r7 a` sends one GET per
operand in order. This preview returns a JSON array for multiple operands,
keeping a 404 or 410 Problem in its original position and exiting 4 after
the remaining reads. Markdown results appear in order with blank lines
between them. A single operand keeps its original output shape. Use
`--target` only for a single operand. These reads do not share a snapshot.

On scopes using GET discovery, terminal output prefers service Markdown
and accepts JSON in the same request. Pipes, redirects, trailing `--json`
and legacy reflection default to JSON. An explicit `--output-mode` takes
precedence and requests just that format. The CLI keeps internal discovery
in JSON and never reissues a command to change the format. SDK methods
continue to default to JSON.

On scopes using GET discovery, each positional argument to an array
supplies one element. For example, `red,blue` stays one name. When the
operation declares an array flag, `--labels red,blue --labels green`
supplies three names in order. Use `--labels '"red,blue"'` for one name
containing a comma. Check the reflected command's help before reusing
arguments from a native CLI.

Commands can mutate data. Check command help first. Only use a service you
trust to define options, defaults and file or piped input sources.

## Library

```python
import os
from bdp import Client, ProtocolError, Settlement

client = Client(os.environ["BDP_SCOPE"])
print(client.discover())
print(client.bootstrap())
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
responses up to 16 MiB. Authentication, full schema validation, remote
references and native application commands are outside this preview.

## Experimental service metadata

This client also exercises the [RC7 draft](https://github.com/gastownhall/bdp/pull/1013)
at `722d28ee`. Try these commands against a scope that declares a string
`workspace` and offers Markdown for show.

```sh
bdp-python operations --request-metadata '{"workspace":"engineering"}'
bdp-python show issues/42@r7 --workspace engineering --output-mode markdown
```

The second command requires a declared `workspace` flag. Check command
help for the current scope. Built-ins take priority over operation
flags, which take priority over service flags. Use the raw JSON object
for keys without flags. Duplicate keys or multiple inputs for a key
are errors. Omitted defaults stay off the wire. Declared values travel
in GET headers and in both headers and the Call body. Undeclared keys
can travel in a Call body only.

Internal discovery sends no user flags. Explicit `discover`,
`capabilities`, `types` and `operations` requests send supplied values
and allow missing required metadata. Descriptor reads and Calls still
require it. The SDK loads declarations when you supply `metadata={}`
or another metadata object. Omit the keyword for direct low-level
requests. Call `client.bootstrap()` again after a change of identity
or declarations. Use a new client for each scope.

Use `mode="markdown"`, `mode="jsonl"` or `mode="sse"` for an explicit SDK
output preference. The CLI and SDK use only `Accept` and reject reserved
`outputMode` metadata, including case variants. A successful Markdown
Call returns text without a Reply envelope. JSON cancellation requires
HTTP 200 and a canceled Reply.

Inspect `client.last_metadata` and `client.last_reply` after settlement.
For direct `sequence` Calls on `0.2.3-rc.7.0` scopes, JSONL and SSE deliver
items immediately on the wire. Complete delivery without a marked error
succeeds even for zero items. In that case `last_reply` is `None`. A late
error retains the Reply without the transport marker. Earlier scopes use
the opening and final records with matching call ID and cause.
The client buffers the transfer
before returning the item list or raising `Settlement`. The CLI emits
the received stream after settlement. This preview does not deliver
items incrementally, validate their full declared types or support
record-embedded sequences, streaming inputs or open-ended feeds.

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
