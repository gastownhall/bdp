# Check a BDP provider from its public URL

Use Python 3.11 or newer. This preview installs from a pinned public
archive and includes the frozen RC6 JSON Schema. It needs no local
BDP checkout, compiler, database, provider binary or account.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install 'https://github.com/gastownhall/bdp/archive/cbfe85e3cdcabc5b065b1951b4c243ae56540c97.zip#subdirectory=conformance/v3/service'
```

Replace the example with your **scope root**, including its entire mount
path. Use the final HTTPS address for a remote service. A trailing slash
is optional.

```sh
bdp-check https://example.org/stores/blog/
```

The checker sends up to eight anonymous GET requests. It appends paths to
the supplied root, never follows redirects or advertised links, and sends
no Calls or writes. Keep credentials out of the URL. For CI, append
`--json` to emit the source pin, schema digest, individual results and exit
code. No response bodies are printed.

| Result | What to do |
| --- | --- |
| PASS | The named observation met the sampled requirements. |
| FAIL | Inspect the displayed route, media type and diagnostic. An error at `/0/body` concerns the first returned descriptor. |
| UNSUPPORTED | An optional collection is absent from the capabilities basis and returned a matching 501 Problem. No implementation is required. |
| UNTESTED | No member was available, access was denied or the check is outside this sample. |
| INCOMPLETE | Check the connection, TLS, rate limits and response size. Retry only when appropriate. |

Exit 0 means no failure was observed in the sample. Exit 1 indicates a
contract mismatch. Exit 2 indicates an invalid invocation or incomplete
run, including an eight-second socket timeout or a response over 2 MiB.
A 429 stops the run. A 3xx response is reported without following it.

## Scope

The [pinned Protocol](fixtures/rc6/protocol.lumen.md) and [schema](fixtures/rc6/set1.schema.json)
come from BDP `5ffb4b39`. The checker verifies the schema digest before
contacting the service. A different advertised revision alone does not fail.

- `GET /` checks the descriptor, version 0.2.3, optional base and service metadata link.
- `GET /sys/capabilities` checks the live envelope and capabilities, required
  show/list basis, selected scope and limit rules and the service backlink.
- `GET /-/list` samples the first window with a limit of two or a smaller
  advertised maximum. It checks live representations, ordering and duplicates.
- `GET /-/types` and `GET /-/operations` check advertised support, unique
  installed IDs and descriptor body shapes. Empty inventories are valid.
- All three collections are requested independently as JSON and JSONL.
  The checks include media type, collection framing and Vary: Accept.

This is a first read-only diagnostic. It does not compare changing reads
across requests, prove complete inventories, resolve package bindings,
exercise individual members, walk all pages, or qualify authentication,
history, synchronization, application behavior or writes. A provider's
custom extensions may need additional package-specific checks.

To test the installed command against disposable loopback fixtures, run
`BDP_CHECK_BIN="$(command -v bdp-check)" python test_provider.py` from
`conformance/v3/service` in the activated environment.
