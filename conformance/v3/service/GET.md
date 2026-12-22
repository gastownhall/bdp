# Check a BDP provider from its public URL

`bdp-check` defaults to frozen RC6. It does not select a
profile from the response. A failure against RC6 alone cannot determine
validity under another profile. Check which contract the provider targets
before treating a failure as a provider defect.

## RC7 candidate 0 from this checkout

Use Python 3.11 or newer. Install this draft from the repository root.
The older RC6 preview archive below does not include this option.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install ./conformance/v3/service
bdp-check --profile c0 https://example.org/stores/blog/
```

Replace the example with a scope you have permission to read. Include the
entire mount. Append `--json` for individual checks, source pin, schema
digest and exit code. No credentials, redirects, Calls or writes are used.
Combining this profile with `--read-calls` is an invocation error.

The [C0 contract](https://github.com/gastownhall/bdp/blob/674abd7983e4d7d422cd6ab0d672c7c174ae4ec3/specs/src/protocol.lumen.md)
requires version `0.2.3-rc.7.0` and a mounted `links.serviceMeta` pointing
to `/-/capabilities`. The checker validates that direct record, resource
envelopes and descriptor bodies with the bundled Set 1 schema. Bring your
own visible types and operations. Empty discovery collections are valid.
No Issue, Memory, named operation, installer or expected roster is needed.

Under [Model member-address](https://github.com/gastownhall/bdp/blob/674abd7983e4d7d422cd6ab0d672c7c174ae4ec3/specs/src/packages/model/model.lumen.md#member-address),
whole installed type and operation descriptors must supply both
`body.packageAuthority` and `body.memberName` in discovery and sampled
point reads. The checker accepts custom package URIs and hierarchical names.
It never derives either field from an installed ID or the envelope authority.
A missing field is a failure even when the declaration schema allows omission.

If the service requires request metadata without a default, the checker
still samples the root, capabilities, Types and Operations, including
their initial pages. It marks List, individual resources and continuation
reads **untested** before sending them. It never guesses header values.
The service applies declared defaults, including false, zero, empty string
and permitted null, so those declarations alone do not block reads.

- Check JSON, wildcard and default negotiation, explicit Markdown on
  discovery, JSONL parity for collections, refusals and Vary. Markdown
  checks cover media and nonempty UTF-8 only.
- Check List order and an exclusive `after` bound in a window of at most
  two resources. Compare up to two current point reads per collection
  with their full entries, including service backlinks. IDs are encoded
  as data even when they contain a literal action fence.
- Request single-item JSON pages on List, Types and Operations. Check
  at most three pages each and retry the first continuation once.
  Only valid same-origin, same-mount `/-/pages/{token}` links are used.
  No redirect, service link, installation URI or arbitrary URL is fetched.
  A short page may still have a successor. An unfinished walk leaves
  remaining pages untested. Each response is limited to 2 MiB.

Run against a stable anonymous view. If values differ, repeat while the
scope is quiet before attributing drift to a provider defect. This sample
cannot establish visibility completeness, package authority closure,
custom body semantics, authorization or the safety of any Call.

A missing optional basis entry is **unsupported**. Advertised operations
outside the sample, denied anonymous reads and empty point samples are
**untested**. A missing mandatory collection is a **failure**. Exit 0 means
no observed failure, even when coverage is partial. Exit 1 means a mismatch.
Exit 2 means incomplete evidence or invalid invocation. Check the individual
rows before relying on the result.

## Frozen RC6

The RC6 check stops at the root for an unsupported wire version,
including RC7 candidate 0 (`0.2.3-rc.7.0`). The pinned preview below
predates that diagnostic.

Use Python 3.11 or newer. This preview installs from a pinned public
archive and includes the frozen RC6 JSON Schema and operation index. It needs no local
BDP checkout, compiler, database, provider binary or account.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install 'https://github.com/gastownhall/bdp/archive/62a1aa1f695251afce289d44e65460b5f85c5188.zip#subdirectory=conformance/v3/service'
```

Replace the example with your **scope root**, including its entire mount
path. Use the final HTTPS address for a remote service. A trailing slash
is optional.

```sh
bdp-check https://example.org/stores/blog/
```

By default the checker sends up to eight anonymous GET requests. It appends paths to
the supplied root, never follows redirects or advertised links, and sends
no Calls or writes. Keep credentials out of the URL. For CI, append
`--json` to emit the source pin, artifact digests, selected mode, individual results and exit
code. No response bodies are printed.

| Result | What to do |
| --- | --- |
| PASS | The named observation met the sampled requirements. |
| FAIL | Inspect the displayed route, media type and diagnostic. An error at `/0/body` concerns the first returned descriptor. |
| UNSUPPORTED | An optional collection is absent from the capabilities basis and returned a matching 501 Problem. The read sample also reports an absent Call capability or an excluded list predicate here. |
| UNTESTED | No member was available, access was denied or the check is outside this sample. |
| INCOMPLETE | Check the connection, TLS, rate limits and response size. Retry only when appropriate. |

Exit 0 means no failure was observed in the sample. Exit 1 indicates a
contract mismatch. Exit 2 indicates an invalid invocation or incomplete
run, including an eight-second socket timeout or a response over 2 MiB.
A 429 stops the run. A 3xx response is reported without following it.

## Scope

The [pinned Protocol](fixtures/rc6/protocol.lumen.md) and [schema](fixtures/rc6/set1.schema.json)
come from BDP `5ffb4b39`. The checker verifies both artifact digests before
contacting the service. A different advertised revision alone does not fail.

- `GET /` requires exactly `0.2.3` and a `links.serviceMeta` URL under the
  supplied mount. A prerelease such as `0.2.3-rc.7` fails the version check.
  The closed RC6 descriptor allows an optional `base` matching the root
  but rejects `authentication` and `metadata`. A minimal descriptor with
  only the version and link can match multiple profiles. Passing this
  check does not identify the provider's profile.
- `GET /sys/capabilities` checks the live envelope and capabilities, required
  show/list basis, selected scope and limit rules and the service backlink.
- `GET /-/list` samples the first window with a limit of two or a smaller
  advertised maximum. It checks live representations, ordering and duplicates.
- `GET /-/types` and `GET /-/operations` check advertised support, unique
  installed IDs and descriptor body shapes. Empty inventories are valid.
- All three collections are requested independently as JSON and JSONL.
  The checks include media type, collection framing and Vary: Accept.

## Core and Stdlib

The default GETs also check the Core show result for `sys/capabilities`
and compare visible declarations against the [nine RC6 operations](fixtures/rc6/operations.json).
The checker matches package authority including revision and member name,
checks parameter order and required flags, looks for a success declaration
and JSON support, and validates declared limits with available schemas.
Missing or ambiguous bindings are untested. These checks do not compare
the full parameter and result type definitions.

To exercise package behavior on a scope where you have permission to
send read Calls, opt in explicitly.

```sh
bdp-check https://example.org/stores/blog/ --read-calls
```

This adds up to five anonymous JSON POST requests under the supplied
mount, each to `sys/packages/{package}/{member}/-/call`. Discovery and
Core show always use GET. The checker requires an advertised Call basis,
a matching local installation at the conventional path and explicit
`safe: true`. Custom installation paths remain untested. A mismatched
service metadata URL blocks Calls. Missing trailing slashes can fail
Protocol checks independently of the package results.

| Operation | Check on the typed success value |
| --- | --- |
| Core list and Stdlib query | Match the exact ID `sys/capabilities` with limit 1 and require that resource. |
| Stdlib count | Require exactly one match for the same ID. |
| Stdlib search | Search for `bdp` with limit 1. Zero hits are valid. |
| Stdlib graph | Request depth 1 and require the capabilities root at depth 0. |

This sample does not prove inventory completeness, search relevance,
multi-page consistency, authorization, history or synchronization. It
never invokes create, update or delete. Their execution and effects
belong in the [disposable-store suite](README.md).

To test the installed command against disposable loopback fixtures, run
`BDP_CHECK_BIN="$(command -v bdp-check)" python test_provider.py` from
`conformance/v3/service` in the activated environment.
