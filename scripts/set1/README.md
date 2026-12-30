# Set 1 offline engineering build

For the current public bundle and release procedure, see
[Public Set 1](PUBLIC.md). Consumers need no Lumen checkout.

## RC8 engineering snapshot

Use the [combined producer pin and dependencies](../../conformance/v3/COMBINED.md#reproduction-by-maintainers)
for both profiles. From the repository root run the following command
twice with distinct empty output directories and compare all bytes.

```sh
python3.11 scripts/run-lumen.py packages . OUT --profile set1 --expect ce66c0cd1d82730a415d8d2e128ace812940c2878c3813ce47bb4d7e6e574c26
diff -qr specs/generated/set1 OUT
```

Retain the historical profile identifier and authority namespace. Select
the Protocol by the exact descriptor version, never the URI prefix.

## RC7 working tree

Run `python3.11 -B scripts/set1/test_rc7.py` and
`python3.11 -B scripts/set1/rc7.py "$out/all"` with the Python dependencies
below and Lumen's `python` directory on `PYTHONPATH`. Use a fresh output path.
The three-package snapshot and the five-operation `check-writes.cjs` fixture
hash different input sets. Their engineering URIs are not interchangeable.
The latter checks `rc7-split.json`. Its downstream test supplies the frozen
`rel` declaration only to the temporary legacy bundle linker while Issue and
Memory migrate. Neither RC7 artifact declares that type.

### Beads 1.5 Memory snapshot

Use Python 3.11, PyYAML 6.0.5 and Lumen
`aa4f9a25e757c5e54079783f34af142636dd4501` for computed properties.
Install this repository's Node dependencies for the independent schema check.

```sh
export PYTHONPATH="$LUMEN/python"
python3.11 -B scripts/set1/rc7.py --memory "$out/first"
python3.11 -B scripts/set1/rc7.py --memory "$out/second"
diff -r "$out/first" "$out/second"
node scripts/set1/check-memory.cjs "$out/first"
```

Supply the printed manifest digest independently to the provider. Verify
each payload hash before use. The optional profile adds both Memory sources
to the manifest, preserving the three existing authorities. It excludes Issue
and uses no placeholder imports.

- Load `memory.yaml` with the other registry files. Its direct field
  declarations use the adapter spellings `ref<Memory>` and
  `set<ref<Constraint>>`. Use record selectors `title` and `body` and
  inherit them through `refines`.
- Validate stored bodies against `memory.Memory`, `memory.Policy`, etc.
  in `set1.schema.json`. Reject abstract construction in the registry.
  Read schemas allow optional computed values. The adapter bundle omits
  the non-asserting sequence marker. The package and operation index retain
  sequence item types and transfer offers.
- Verify and load `memory.members.json` separately for discovery and Calls.
  It contains the local unversioned Package, six BeadTypes and 19 Operations.
  Bind only supported handlers. Resolve each exact member key through
  `Package.members`. For example, `supersedeMemory` maps to
  `sys/packages/memory/supersede` in this installation. The compiler
  migrates reviewed legacy paths to that binding and rejects path drift.
  Use `operations.json` for argument, success and declared failure validators.

This profile handles the current Memory declarations and their two inferred
expression forms. The provider enforces target eligibility, successor
uniqueness, cycles, visibility and traversal budgets. Loading validators alone
does not install handlers or execute computed properties.

### Memory graph checks

Run `python3.11 -B scripts/set1/test_memory_graph.py` with the Memory build
dependencies. To check a complete, trusted array of local unversioned Memory
representations after body validation, run the following command.

```sh
python3.11 -B scripts/set1/check_memory_graph.py "$out/first" rows.json
```

The builder validates the four compact relationship declarations. The
checker verifies their installed family identities, endpoint membership,
duplicates and self-links. It checks succession and containment cycles
separately across concrete refinements. Mutual requirements are legal.
It cannot prove that a service
supplied a complete snapshot or serialized concurrent writes.

## Frozen RC6 replay

Use the `bdp-core-0.2.3-rc6` checkout for the remaining instructions.
The RC6 builder and lock reject RC7 inputs by design.

This proof reads Protocol and the three source packages with the RC6 wire authority
`3cba332cfb16603cc965bd49fcd5eb4846c8948c`. Core imports Model directly.
The Package descriptor describes installed bindings. Stdlib predates manifests. Its explicit compatibility
profile imports Model and Core and binds lowercase resource to Core
Resource.
Protocol stays outside packages. No generated catalogs or schemas are inputs.

## Reproduce

Use Python 3.11 with PyYAML 6.0.5, the BDP workspace Node dependencies
and a clean checkout of donnabox/lumen at
`93fb35fb78d0c81f3f586ecd5761d12ded5ec7c0`. Set LUMEN to its absolute
directory. From the BDP root run

```sh
set -eu
export PYTHONPATH="$LUMEN/python"
out=$(mktemp -d)
python3.11 -B scripts/set1/test_build.py -v
python3.11 -B scripts/set1/build.py "$out/first"
python3.11 -B scripts/set1/build.py "$out/second"
diff -ru "$out/first" "$out/second"
node scripts/set1/check.cjs "$out/first"
shasum -a 256 "$out/first/manifest.json"
```

The tests repeat the build from eight literate sources and the Model path companion. The builder
checks their hashes and the Lumen Python sources before emitting. When
changing inputs, review the pinned source list, digest, dependency profile
and authority revisions together. The manifest identifies tooling by hash.
Keep RC5.1 replay at its original tooling and authority pins.

## Reading the outputs

Open `model.package.md` for the complete vocabulary, expression and
distribution chapters. Its front matter and `model.yaml` carry the same
definitions. This replaces the standalone example publisher. The split
checker retains its original synthetic installation IDs, including the
local `package/Operation` path, for byte-for-byte fixture replay.


- The manifest records ordered source hashes, engineering authorities,
  tooling and output hashes. These authorities are local fixture identities.
  No registry or installation is assumed. The Protocol source is copied.
- Each package has a Markdown snapshot and matching YAML. Front matter
  contains the contract projection. Model, Core (including Wire) and Stdlib
  follow the [authoring guide](../../specs/authoring.md). Tables come from
  the bound declarations.
- The manifest identifies the reviewed source bytes separately from the
  wire authority. `rc6-wire.json` preserves Core declaration order and the
  hashes of seven Set 1 artifacts and three split fixtures. Relative to
  `73342150`, only the `QueryExpr` description in `stdlib.yaml` changed
  to remove a reference to the retired enumeration primitive (#988).
  Both builders check their outputs against those hashes. A change to the
  contract requires a new authority and a fresh comparison.
- The operation index points to distribution declarations and into
  set1.schema.json. It identifies GET for Core show and Call for the rest.
  Resolve actual IDs from installed bindings. The index cannot prove that
  a deployment supports an operation. Core list, update and delete each declare a limits type.
  Actual restrictions and limitsFor belong to a verified installation.
- closure.json gives specialized source dependencies, including inheritance
  and documentary ref arguments. schema-refs.json records emitted schema
  references after record flattening and argument erasure. For each role
  (arguments, success or limits), Closure and SchemaClosure include the
  role root. A schema reference outside the source closure fails the build.
- Stdlib's CLI mount lives on the package. Command and flag annotations
  live on declarations as $metadata under extern.cli. A default permits
  omission. No validator inserts defaults. Legacy produces becomes
  responseFormat. Model LocalNode retains isType, Core uses is-type.

## Bounds and migration

This is a producer for a fixed input profile. Vera's independent reader
grades publication and resolution. Installation, atomic rollback, reflective
IDs and provider effects need separate evidence.

Operations may use nested modules. This projection restricts type declarations
to the root. See [Model member paths](../../specs/src/packages/model/model.lumen.md#nested-member-addresses)
for the Set 1 rule included in the generated Model reading edition.
Run `python3.11 -B scripts/set1/example.py` with the same environment for
a synthetic archive module and an unrelated settings binding. The example uses minimal signatures to test names alone.
The relative member name is a single token under members in a JSON Pointer.
The declaration pointer instead walks separate module objects.
No CLI name participates in lookup. An explicit bdp.path must match the
package-qualified path exactly. Bindings supply the actual local IDs.

Schema keys with
double underscores identify internal specializations and are never IDs.
Retain recursive references through a field or array. Reject alias and
union cycles without such a transition. Type arguments must be named,
fully bound and match the arity of an explicitly supported constructor.
The projection memoizes concrete applications, checks for name collisions
and rejects expanding specializations. Unused generic templates stay in
the distribution. The validator covers the known union arms of the pin.
Open future arms, format validation, behavioral constraints, access control
and arbitrary refinement compatibility are outside the schema check.
The bridge encodes generic parents as refines plus arguments. This remains
a draft convention.

## RC7 backup bindings

The joined draft adds Core export and import to the nine RC6 operations.
Use `rc7.py` for the sequence declarations, item schemas and binding-specific
formats. Core list uses Call. The backup members use the Protocol file endpoints.
The older Basis and split review checks materialize finite sequences as arrays
for their legacy callable reader. Those arrays describe collected values only.

## RC6 boundary

Set 1 includes the five Core operations and four Stdlib operations
(`query`, `search`, `graph`, `count`). Beads Common owns `duplicates`,
`similar`, `stale` and `lint` outside this build. Clients dispatch each
deletion to its remote via Core delete. Discovery uses Protocol
`GET /-/types` and `GET /-/operations`.
Keep `stdlib/graph`. The [stdlib-proposed draft](../../specs/src/packages/stdlib-proposed/stdlib-proposed.lumen.md)
owns the deferred relationship and alias operations. Do not read its
sources, emit its contracts or advertise its members in this build.
The nested addressing tests use synthetic declarations only.

Archived tooling at `b5527d73` reproduces the earlier 15-operation profile.
The experimental 21-operation snapshot at `e8dd2af1` is historical only.

## Beads compatibility checks

Run `python3.11 -B scripts/set1/test_beads_common.py -v` separately in a
full checkout. It compares the four moved reads and their three result types
with the pre-RC6 contract after qualifying imports. It also binds the
three product workflows and their two error types with an explicit Issue
import and checks they left the Issue exports. It checks module binding
only. Lumen at the pinned revision rejects hyphenated manifest names.

The RC4 Rust reflection checks use the Stdlib source and generated catalog
from `7b0c7c0734efa3ad80bbf2b96a44ee873c0a245c` in
`conformance/gate/tests/fixtures/pre-rc6`. They cover the old provider.
RC6 discovery needs separate live evidence for both Protocol collections.

## CLI hint review

Run `python3.11 -B scripts/set1/test_cli_hints.py` for the isolated flag
and array cases. To audit a compiled RC7 snapshot, run
`python3.11 -B scripts/set1/cli_hints.py "$out/all"/*.yaml`. This reports
all reserved spellings and exits nonzero on any conflict. It reads the
universal flag table in the [CLI specification](../../specs/src/bdp-cli.lumen.md).

The auditor is opt-in. Projected reads bind the selector through
`--include`, `--omit` and `--expand`. Reserve `--select` against reuse. Core update/delete bind `--if-revision` to the Call
argument `ifRevision`. These bindings preserve existing parameter order
and omission. A matching spelling alone cannot establish equivalent meaning.
