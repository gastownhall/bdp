# Package and Core integration review

This is a build experiment for #968 over #951. It does not change the
published generator, install a package or select a release. The product
ownership proposal below is separate from the protocol contract.

## Reproduce from the repository root

Use the repository's pinned Node and pnpm versions, installed workspace
dependencies and Python 3. Supply a fresh output directory for each run.

```sh
set -eu
out=$(mktemp -d)
node docs/design/basis/check.cjs
node specs/src/packages/package/check-writes.cjs --downstream --emit "$out/first"
node specs/src/packages/package/check-writes.cjs --emit "$out/second"
diff -ru "$out/first" "$out/second"
python3 -B scripts/check-generated.py
```

The optional `--downstream` check runs the existing six-bundle generator
in a private directory with the split declarations in place of the old
Core input. It checks that Issue's Gate.timeout links to the shared
Duration with its published schema and compiles every definition. The
combined bundle still uses the historical filename `core.schema.json`.
This check covers schema linkage. It does not validate operation-only
parameters or exercise providers.

For this provisional combined schema build, read Package before Core.
Within each package the extraction order matches the Basis checker.
Read the listed files in order, then the manifest's declarations.

1. Package uses values, expressions, distribution and package.
2. Core uses wire and core, importing Package. Protocol supplies the HTTP
   requirements and has no declaration fences.

This order describes the combined generation input only. Lumen's package
loader binds the manifest and listed sources together. The probe accepts
the current two manifest shapes and rejects changes it cannot interpret.

| Output | Use |
| --- | --- |
| `manifest.json` | Ordered source paths and SHA-256 hashes of the sources and both generated artifacts |
| `operations.json` | Five logical operation paths with ordered input descriptors, return spellings and pointers into the schema |
| `split.schema.json` | JSON Schema 2020-12 definitions for the combined vocabulary and five input and success pairs |

Validate the outer Request separately. Validate its arguments and the
successful result against the referenced definitions in the schema file.
An operation path here is a lookup key. Resolve the installed operation ID
before sending a request. No installation authority or deployment revision
is invented by this offline experiment.

The probe narrows update and delete targets to unpinned references, checks
metadata replacement against Metadata and accepts only supported edit
commands. The shared Edit decoder stays open. This is a targeted projection.
General generic specialization, runtime authorization, complete reflection
and per-provider capabilities still require independent checks. The operation
index cannot replace whole served descriptors.

## Before switching generation

- Keep the RC6 pipeline pinned independently. The released generator
  excludes these drafts. A green drift check proves the existing output
  stayed stable. It does not qualify the new protocol.
- Reconcile Stdlib references and plural receipts with the singular Core
  operations. Check spelling and ownership of `resource`, `MissingRef` and
  `DeleteOutcome` against the selected Stdlib pin. Regenerate the complete
  dependency set and reject unresolved references or ambiguous ownership.
- Compare served descriptors, including authority, metadata, defaults,
  argument order and effective registrations, with the selected whole
  catalog. Exercise hidden members, old bindings, named calls and rollback.
- Exercise both connect and serve against the same immutable build. Include
  explicit preview and commit, separate cascade consent, omitted and null
  authority, independent edits and mixed plural outcomes. Require independent
  client conformance and host coverage before proposing a release.

## Product operations in Beads — proposal only

BDP would own Protocol, Package, Core, shared operations, the distribution
contract and shared generator compatibility tests. Beads would own its
product declarations, CLI hints, Go handlers, product validation and the
connect and serve integration tests. No operation moves in this change.

A Beads build would consume a pinned generator and an offline manifest
identifying each dependency by immutable authority and revision, with
hashes for every transitive schema. Verify those hashes before combining
local and shared declarations. Generate whole descriptors and validators
from the same inputs. Reject overlapping operation ownership, path or CLI
alias collisions and generated drift. Account for old paths explicitly
in the compatibility plan. Neither implicit shadowing nor regeneration
from a moving network dependency is acceptable.
