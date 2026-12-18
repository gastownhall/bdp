# Set 1 offline engineering build

This proof reads Protocol and the three source packages at BDP
`5baf4c29815150d8900724c72c9cb1458f3fd232`. It maps the package directory
to Model at publication, preserves the Package descriptor and imports
Model from Core. Stdlib predates manifests. Its explicit compatibility
profile imports Model and Core and binds lowercase resource to Core
Resource. The Stdlib blob is `dcd91ba76c4bb671ab4d974711527be0829661f7`.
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

- The manifest records ordered source hashes, engineering authorities,
  tooling and output hashes. These authorities are local fixture identities.
  No registry or installation is assumed. The Protocol source is copied.
- Each package has a Markdown snapshot and matching YAML. Front matter
  contains the contract projection. Use the original sources at the pin
  for behavioral requirements. The generated headings are a navigation aid.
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
to the root. See [Model member paths](../../specs/src/packages/package/member-paths.md)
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

## RC6 boundary

Set 1 includes the five Core operations and ten Stdlib root operations.
Keep `stdlib/graph`. The [stdlib-proposed draft](../../specs/src/packages/stdlib-proposed/stdlib-proposed.lumen.md)
owns the deferred relationship and alias operations. Do not read its
sources, emit its contracts or advertise its members in this build.
The nested addressing tests use synthetic declarations only.

Archived tooling at `b5527d73` reproduces the earlier 15-operation profile.
The experimental 21-operation snapshot at `e8dd2af1` is historical only.
