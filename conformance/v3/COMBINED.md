# RC8 Protocol review build

Use a single trusted checkout for the [combined directory](../../specs/generated/combined/),
[identity index](combined-identities.json) and [verification gate](combined_gate.py).
This is an engineering snapshot. It neither installs packages nor qualifies providers.

The consolidated RC8 successor uses the exact Protocol version
`0.2.3-rc.8.1.3` and uses the mounted `/-/capabilities` route. Model,
Core and Stdlib are shared with [Set 1](../../scripts/set1/PUBLIC.md).
Annotation, Issue and Memory add the domain declarations. Beads OSS
is a separate product distribution outside this build.

Report the exact wire version, source commit and generated manifest
and identity index digests exercised. Keep evidence for `rc8-kernel`
and `rc8-core` under their original `0.2.3-rc.8` contract.

The draft adds optional metadata on both export boundaries. Omit these
fields for older readers with closed schemas. The wire version alone
does not establish support. Candidate 0 replay uses its original
[inputs](frozen/c0/) from the tagged commit `674abd79`, including every
source document that differs here. Keep C0 and C1 pins unchanged.
Use each candidate’s exact source commit, manifest and authority map
together. The moving branch previously advertised the C0 version after
the export change. Use the frozen C0 commit for C0 interoperability.
A strict reader of either frozen candidate can reject annotated exports.

The producer includes the Protocol source digest in the shared Set 1
inputs and every domain closure. Changing even the root version text
therefore changes all six authority URIs. The engineering prefix
`urn:bdp:rc7:` and declaration versions are independent of the wire
version. Compare whole URIs. Never rewrite prefixes, substitute a new
authority for a stored reference or infer installation from this bundle.

Compared with the initial draft at `90bc586a`, Annotation owns
`addComment` with a generic target. Issue exposes
`listBlockingDependencies` under the existing CLI spelling.
The three [Beads Common workflows](../../specs/src/packages/beads-common/issue-workflows.lumen.md)
are separate source declarations. This bundle does not supply their installation.
Use this index for the 96 domain members and this catalog for the 64 operations.
Keep historical Issue replays on their original names and authorities.

## Verify from the repository root

Use Python 3.11 in a clean environment. No compiler, database or provider is needed.

```sh
python -m pip install -r conformance/v3/service/requirements.txt
python -B conformance/v3/set1_gate.py
python -B conformance/v3/combined_gate.py
```

Copy all 15 files together. Before consumption verify the manifest against
the digest in the trusted identity index, then each payload against the
manifest. The candidate manifest SHA-256 is
`7bc488d0c084f4b3658027e5c4de85beb14881f9ba12f62b915a809e38359909`.
Keep the historical qualification index and its original evidence separate.

Use the six YAML declarations and the operation catalog for signatures
and preferred bindings. For RC8, determine GET Call eligibility from
the resolved safe declaration and supplied inputs under [Protocol §5](../../specs/src/protocol.lumen.md#s5-2).
The catalog gives one transport per member. Core Show's GET describes
direct Show, with its own offers. Both installed Show and List also
support ordinary Call. Export and Import retain their backup routes.
Types, Operations, Revisions and Changes use fixed GET routes. Invoke
describes target dispatch and has no independent route or media offers. The combined schema describes materialized values.
Seven standalone sequence hints are absent there. All shared operation
entries agree. The three member files describe reference installations.
Use the actual service's discovery results for installed addresses.
Each reference installation contains one Package and one PackageDefinition
in addition to the members. The gate validates 102 bodies and all 99
links, reconstructs each document from its declaration and prose, and
checks inherited fields, roles and 53 direct Link positions. Named references
retain their declaration identity instead of repeating the target's body.
The Types array includes the 26 RelationshipType members, including
abstract parents. Use the `--graph-types` option with `issue/identities.py`
for either this index or this bundle. Omit it for historical inputs.
It cannot verify who installed a package on a server. Test the provenance
of the installed Package separately. The three documents use unversioned,
content-addressed fixture IDs. Deployed IDs can differ.

For finite safe Call sequences, derive bounded delivery independently of
the catalog's unpaged offers. A sequence of items and an array value have
different delivery contracts. See [Pages](../../specs/src/protocol.lumen.md#pages).

## Reproduction by maintainers

Lumen `00bf5dfc9d3d875123e6a6b5e7a62fcf76c97ac5` produced both native Model
profiles twice with identical bytes. The wire selector is RC8.1.3.
The prior RC8.1.2 profiles used `ff7ab921e26d59aeee419043671571974559e9ab`.
The RC8.1.1 build used
`27817b71d920fd6740f9f8e9405aa40fe2bb46d6`. The original RC8.1 build used
`e912b1ed51b13911a18925e62bf26e85b9af2837`.
The [RC8.1.3 engineering pin](../../scripts/lumen-toolchain/pin.json) reproduces
all 23 files in both profiles byte for byte. This snapshot has no release tag.

Regeneration needs Python 3.11, PyYAML 6.0.5, jsonschema 4.25.1 and access to
the pinned compiler. The compiler is external. Choose **one** input below.
An archive needs no Lumen checkout. Maintainers can produce it with
`python3.11 scripts/package-python.py /tmp/producer.zip` in the pinned Lumen checkout.

```sh
export LUMEN_ARCHIVE=/tmp/producer.zip
# Alternatively, set only LUMEN_CHECKOUT to the path of the pinned checkout.
python3.11 scripts/run-lumen.py check
python3.11 scripts/run-lumen.py packages . OUT --profile combined --expect 7bc488d0c084f4b3658027e5c4de85beb14881f9ba12f62b915a809e38359909
diff -qr specs/generated/combined OUT
```

The runner verifies the exact ZIP digest and embedded commit, then runs
the unpacked compiler in isolation. Use `python3.11 scripts/run-lumen.py openapi --help`
for the HTTP backend. To refresh the pin, use a clean reviewed Lumen checkout
and its completed upstream Python workflow run. With GitHub CLI access run
`python3.11 scripts/lumen-toolchain/refresh.py /path/to/lumen RUN_ID`,
then repeat the checks above against the new input. The refresh updates only
the receipt. Public contract checks continue to use committed outputs.

When inputs change, review the new authority closure, member names,
schema and relationship targets before updating the index and digest.
Never carry historical provider scores onto a replacement snapshot.

### Native dictionary compatibility

The dictionary examples in [Model checks](model_schema_examples.py) cover a
string map, a map of maps and a Boolean field alongside extra string values.
The public Model suites validate the native descriptors against each profile
and compare native and JSON Schema decisions on the same values. The
maintainer `scripts/run-lumen.py check` command also compiles the declarations
in memory with each bundle's Model, compares both the installed body and
signature with those descriptors, and runs the producer's native validator.
These fixtures do not sample a live installation.

A legacy reader that knows only `Record.open` cannot enforce a typed
remainder. Translating it to open admits invalid values and translating it
to closed rejects valid keys. Use a reader for the negotiated contract or
refuse the unsupported schema. When migrating older declarations, closed
maps to omission and open to `Any`. A legacy `JsonType` needs a lossless
translation or explicit refusal. Keep RC8.1.2 fixtures on their original
contract.
