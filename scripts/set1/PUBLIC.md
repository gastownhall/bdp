# Public Set 1 for BDP 0.2.3

Every release starting with 0.2.3 must include a self-contained Set 1
bundle. The current [bundle](../../specs/generated/set1/) is a working
snapshot. Its engineering authorities identify this contract, without
assigning a release or installing any operations.

## Consume without a compiler

Copy the entire eight-file directory and the standalone
[consumer](../../conformance/v3/public_set1.py) to an empty directory.
Obtain the expected [manifest SHA-256](../../conformance/v3/set1.sha256)
from an independently trusted revision of the same release. Do not compute
the expected value from the download. A digest checks integrity and does
not establish who published a release.

With Python 3.11, run these commands in that directory with the trusted
digest in `set1.sha256`. After dependency installation the check is offline.

```sh
python3.11 -m venv env
env/bin/python -m pip install 'jsonschema[format-nongpl]==4.25.1'
env/bin/python -I public_set1.py set1 "$(cat set1.sha256)"
```

The consumer checks the manifest before reading its payloads, then
checks every payload before validating examples. It needs no Git history,
compiler, private repository, running service or generated compatibility
artifacts.

- [set1.schema.json](../../specs/generated/set1/set1.schema.json) uses JSON
  Schema 2020-12. Resolve each fragment against this entire document so
  nested references keep their root. The document is a definitions bundle.
  Select an operation slot before validating a value.
- [operations.json](../../specs/generated/set1/operations.json) maps logical
  names such as `stdlib/query` to declaration pointers, package authorities,
  transport and format offers. Use `arguments` and `success` for logical
  values, `limits` for installed restrictions and `requestItem` or
  `responseItem` for individual sequence entries where present. For Call,
  resolve the member through the installed binding. Never infer a URL
  from the logical name.
- The three YAML files supply the package declarations. `closure.json`
  and `schema-refs.json` enumerate direct source and schema dependencies.
  The manifest binds source hashes, authorities and all seven payloads.

Core list and Stdlib query return finite results without a filtered
continuation. Protocol [export](../../specs/src/protocol.lumen.md#s6-2)
always covers the whole scope. Advertised segmentation resumes only the
original snapshot. The schema checks logical values, not HTTP controls,
stream ordering, visibility or transaction semantics.

## Release gate

Run `python -B conformance/v3/set1_gate.py` from the repository root
with [service dependencies](../../conformance/v3/service/requirements.txt).
CI requires this step in the V3 job, including on release branches.
The gate verifies source and package identities and independently rebuilds
the four JSON files from public YAML. It runs conformance against a fresh
copy of the distributed bytes. It rejects missing files, changed hashes,
stale sources and divergent schemas or bindings. The RC6 provider checker
and frozen replay suites keep their own contracts.

For a source change, maintainers use the [pinned builder](README.md)
without `--memory` twice in fresh directories. Compare outputs byte for
byte, inspect the changes against the previous bundle and replace the
eight files together. Record the reviewed manifest digest in
`conformance/v3/set1.sha256`. Update operation vectors for any new surface.
Re-run the gate and generated checks. A source digest detects stale inputs.
Review of the Lumen-to-YAML lowering still requires producer reproduction.

Before publishing, run the standalone check on the actual candidate files
using the reviewed pin. Include those exact bytes and distribute the pin
through the trusted release channel. Block publication on any difference
or failed gate. This repository has no automated release publisher.
