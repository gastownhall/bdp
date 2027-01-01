# Service conformance

Use the [native RC8.1.3 runner](../native813/README.md#service) for a
read-only capture against an independently launched loopback service.

## Selected discovery

For `0.2.3-rc.8.1.3`, run the following from the repository root with
Python 3.11 and the [service requirements](requirements.txt) installed.

```sh
python -B conformance/v3/service/witness/test_selected_discovery.py
```

The V3 service suite runs this check in CI. It reads the published
[discovery examples](../../../specs/src/protocol.lumen.md#discovery-version)
and the [capabilities example](../../../specs/src/protocol.lumen.md#s7-3)
against both generated bundles. The tests compare the root Markdown
and JSON values, check exact confirmation, and challenge malformed
or repeated selectors, unavailable versions and incorrect scope traits.

The [offline checks](witness/selected_discovery.py) cover explicit JSON selection
and a two-GET startup at a stable root. The first GET omits the selector.
Read only the discovery floor when the default differs. The second GET
selects RC8.1.3 explicitly and must confirm it in the header and descriptor.
This optional two-read path gives no evidence of application dispatch.
Malformed selectors (including nonempty invalid SemVer) require 400
`invalid-parameter` with retry `never`. A well-formed unavailable version
requires 406 `unsupported-version`. Supply the trusted mount independently. The
capabilities path is `/-/capabilities` under that mount and returns
the record directly. The tests make no network requests. They cannot
establish actual provider behavior, authentication or route coverage.

## Other service checks

[Install bdp-check](GET.md) only for frozen RC6 compatibility. Its
optional read Calls use the same frozen profile.

Use this directory to maintain V3 service cases. The default checks run
against fixtures and a Python loopback server. They need Git, Python 3.11
and a checkout with history. No product server, compiler, database or
credentials are needed for these checks.

For protected keyed writes, [grade current Call refusals](CALL.md) using a disposable provider adapter.

## Legacy 0.2.3 discovery

This witness expects the exact root version `0.2.3` and a `sys/capabilities`
resource. It uses the [frozen Set 1 schema](../frozen/c0/generated/set1/)
for that resource shape. It cannot qualify RC8 discovery at `/-/capabilities`.

Use an independent list of installed IDs visible to the anonymous caller. Obtain
these IDs from the fixture owner before checking a stable service. Deriving
the expected IDs from the two indexes would miss a server that always
returns empty arrays. From this directory with the dependencies below installed,
run the following example against a scope with two visible types and no
visible operations. Replace the IDs and final public URL with your own.

```sh
inventory=$(mktemp)
printf '%s\n' '{"types":["sys/a/Card","sys/b/Card"],"operations":[]}' > "$inventory"
python -m witness.discovery https://example.org/front/tenant/ "$inventory"
```

The checker sends six GETs plus one per expected member. It checks the
descriptor, capabilities, service backlinks and both required indexes
in JSON and JSONL. It compares complete representations by installed ID
regardless of order. It never sends a Call, follows a redirect or contacts
a URL supplied by a response. Exit 0 means this inventory matched, 1 means
a contradiction and 2 means incomplete evidence, including denied anonymous
access to protected reads. This check does not grade Markdown or grant
authenticated coverage. The installed RC6 checker retains its original rules.

Use the effective public mount, including any proxy prefix and the trailing
slash. A reverse proxy must preserve that URL in the descriptor links and
resource backlinks. A redirecting front door can direct clients to an
independently trusted tenant root. Run the check on that root. For aliases
or multiple public origins, check each address separately even when they
share a stable scope identity. Do not use that identity as a routing URL.
A front door without a stable identity omits `scope`. Clients reading older
descriptors should ignore `base` for routing. Update clients that require
it before serving the current closed descriptor without it.

### Legacy discovery formats and service links

The legacy `witness.discovery_media` command also expects `0.2.3` and
`sys/capabilities`. Run this opt-in check from the same directory after installing `requirements.txt`. Use a stable
anonymous view. Supply the complete visible IDs from an independent fixture or
deployment manifest. Keep both arrays even when one or both are empty.

```sh
python -m witness.discovery_media https://example.org/front/tenant/ "$inventory"
python -m witness.discovery_media https://example.org/front/tenant/ "$inventory" \
  --sample cards/42 --revision r7
python -m unittest witness.test_discovery_media
```

Use a visible resource for `--sample` and a known retained pin for
`--revision`. Omit the revision on unversioned stores. Run once per public
mount. Only anonymous GETs are sent. The checker never follows links or
redirects. It compares absent, explicit and wildcard Accept negotiation,
Vary, JSON and JSONL inventory membership against point reads, Markdown
links by installed ID, and a one-item List window. A successful point GET
must link to one distinct service root. The optional sample adds current,
selected and Markdown reads, plus whole and selected pinned JSON if requested.

For each Markdown index, match the rendered title to the visible
`memberName` from the installed member GET, preserving case. Use the
installed ID if the name is missing or blank. Each entry needs a short
description. Paraphrases and neutral fallback text are fine. A list item
can span paragraphs. A standalone paragraph can put its description on
either side of the title. If the checker cannot tell which description
belongs to which member, it reports incomplete evidence.

Exit 0 means the requested checks passed, 1 reports the first contradiction
and 2 indicates incomplete evidence. An unsuccessful pin request cannot
establish a backlink verdict. Check its status separately. This command
does not grade full schemas, prose accuracy, authorization or history.
Run the schema check above separately. The installed RC6 CLI is unchanged.

## Reproduce

From the root of a full public BDP clone, fetch the exact public RC6
source snapshot if it is absent. This also brings in the earlier Stdlib
source used in one regression test. Keep this checkout available because
the witnesses compare inputs to Git objects by commit.

```sh
git fetch origin 5ffb4b3988f983227403384d6caabd2306300be2
cd conformance/v3/service
tmp=$(mktemp -d)
python3.11 -m venv "$tmp/env"
. "$tmp/env/bin/activate"
python -m pip install -r requirements.txt
export V3_CORE_PROFILE=named
python -m unittest discover -s witness -t .
python -m witness.rc6_reads fixtures/rc6
```

Expect 91 unit tests and an offline report with 137 definitions, five
Core operations and four Stdlib reads. The report checks schema bindings
and the omitted, null and foreign scope argument variants. It does not
contact a provider. Missing Git objects are errors. For a standalone copy
set `V3_BDP_REPO` to a full BDP clone containing the pinned commits.

## What the cases mean

| Location | Purpose |
| --- | --- |
| [witness](witness/) | Independent request, observation and grading code |
| [subject](subject/) | Disposable loopback peer for earlier Core profiles |
| [fixtures/rc6](fixtures/rc6/manifest.json) | Prebuilt inputs from [the public RC6 build](https://github.com/gastownhall/bdp/tree/5ffb4b3988f983227403384d6caabd2306300be2/scripts/set1) |
| [fixtures/set1](fixtures/set1/) | Model binding pairs, read expectations and identity controls |
| [fixtures/rc6-plan](fixtures/rc6-plan/) | Earlier design inventory and candidate vectors, outside execution totals |
| [fixtures/stdlib](fixtures/stdlib/manifest.json) | Fourteen specification-derived cases for the earlier proposed package |
| [cases](cases/) and [vectors](vectors/) | Stateful scenarios and local input expansion |
| [fixtures/blocks](fixtures/blocks/) | Ordered evaluation and aggregation examples |
| [fixtures/regression](fixtures/regression/) | Reduced examples, expected IDs and synthetic failure shapes used by unit tests |

The RC6 snapshot is test data. Its manifest SHA-256 is
`625d161795a0df6bd477fd6c360784370a376945a246c17a545c9171cda77ec3`.
The build source is `5ffb4b39`. Its wire authorities retain `3cba332c`.
The reader verifies hashes of source, tooling and payloads independently.
Regeneration uses the upstream build instructions. Keep generated editions
byte-identical to their manifest. Do not edit them as specifications.

The named sequence profile and the historical 90-path inventory use
`334454a4`. The earlier candidate profile uses `5b19f782`. Their scores
cannot be combined with RC6. For additional harness checks run

```sh
python -m witness.sequence_ledger > "$tmp/ledger.json"
python check_sequence_mutations.py
python -m witness.test_ledger_guards
python -m witness.test_ratchet
```

The named ledger exercises 51 of 149 historical Core headings, leaving
98 uncovered. The mutation check deliberately changes isolated copies
of the peer and requires the sequence tests to catch all 32 mutations.
The repository's artifact shadow route also runs the individual test files.

## Optional local integrations

These commands **create, update and delete data** on disposable loopback
stores. Use only trusted local executables. They are separate from the
unit tests. Do not point them at a deployment. Run individually from this
directory with the environment above and absolute binary paths.

```sh
python -m witness.identity_matrix "$BDP" fixtures/rc6
python -m witness.beads_rc6 "$BD" fixtures/rc6
```

- The identity matrix needs the matching Rust executable pinned in
  [identity_matrix.py](witness/identity_matrix.py) and PostgreSQL tools
  including initdb and pg_ctl on PATH. Run as a non-root user. Each
  versioned store has 82 checks. Four additional in-process replay cases
  run on each of memory, filesystem and PostgreSQL. No restart is tested.
- The Beads replay needs a matching binary listed in
  [beads_rc6.py](witness/beads_rc6.py) and Dolt on PATH. Empty, five and
  nine-operation profiles are distinct. Discovery is GET-only. An empty
  type collection demonstrates framing only.
- Historical comparison tools, including run_rc6.py, require their own
  exact builds. No third-party executables are bundled. Missing builds
  leave live checks untested. Never substitute the latest release or
  weaken a digest check to obtain a pass.

Keep captured output outside the source tree. Review new case inputs
and expected values against a pinned public contract before observing
a provider. Keep open semantics and future rules out of pass totals.
