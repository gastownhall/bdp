# Data-only transfer, #1434

[Ruling](https://github.com/gastownhall/bdp/issues/1434#issuecomment-8162796590).
Use Python 3.11 from conformance/v3/recovery.

```sh
python3.11 -B -m unittest -v test_data_only
python3.11 -B data_only.py
```

The JSON printed by the second command is an inventory of **test expectations**.
It is never a backup, capability document, manifest, HTTP request or reply.
The vectors are independent of the older service subject and frozen cases.
Do not assign any encoding, refusal code or transport binding from these names.

## Source and observations

Each fixture starts fresh. Retain independent inventory, installation, snapshot
and authorization evidence, original bytes and complete transport observations.
Compare the decoded batch with check() and successful import event sequences
with check_trace(). Never manufacture observations from expected values.
If the independent evidence is missing, hold the case. A boolean in a capture
summary alone cannot establish authorization, prior verification or no effects.

* ROLES gives the verified role of each current durable record. sys/audit is
  durable non-package system data in this fixture. The ordinary-looking descriptor
  and binding must be excluded. Never classify by spelling. If the store
  cannot represent the fixture, record the fixture gap. Intrinsics and
  ephemeral computed descriptors are not durable rows.
* DATA maps ID to observed source revision alias, authority, relative type
  and body. Compare whole typed source images, including metadata and source
  evidence where supplied. A declares Note and Audit. Note depends on B/Base.
  The x and y references are required, local and mutually satisfiable in the
  same prospective state. Do not interpret arbitrary JSON objects as references.
  Preserve revision evidence separately from destination pin allocation.
* The baseline includes all seven live records. Retained history additionally
  includes x1 and an old retired identity's live state and tombstone. Compare
  sorted membership only after checking replay order, transaction groups and
  current markers independently on the history route. The data-only trailer
  counts just the three emitted resources. The definitions-only fixture has
  no emitted resources and no required data types. Its file must still be
  recognizable as data-only. Count checks exclude both boundaries.
* Use one authorized source cut. CUT labels source, cursor and the advertised
  change position for this fixture. Change x and the installation between two
  Pages or segments. Require the original generation on both, with full
  reauthorization. Revoke access before the second in revoked. No more bytes
  or successful close are allowed. Unauthorized fixtures deny the export
  as a whole, even for zero data. No opening, counts or hidden details.
  The annotations case varies optional frame metadata without changing meaning.
  The files section grades independent export verification against known
  source truth. It does not assume an importer can detect every altered byte.

## Import branches

Use one original file per scenario. Detect the mode from normative opening
information, without a client-side switch. Never retry as whole scope.
Exercise preview and commit independently under fail, skip and replace.

* Matched has verified equivalent A and B dependencies, no conflicting data,
  and an unrelated live destination item. Empty has no incoming records.
  Repeat starts after successful matched commit. The fixture is versioned,
  atomic and unsegmented. Compare current-state tallies under Protocol §6.3.
  Repeat counts unchanged records as imported. The report field in the vectors
  is a projection of current counts and conflict positions only.
* Capture ordered independent verification and logical data-write observations.
  Each verified event requires evidence of a fresh destination comparison
  against trusted requirements for that identity. A write represents the first
  application of that record, including a tentative write. Do not use final
  rollback as evidence of preflight. No extra install, fetch, alias creation,
  reference rewrite, deletion of omitted rows or fallback is allowed.
  Compare complete before and after rows, protected state, pins, creation
  evidence, change feed and transaction records. Check no effects even for
  late failures. Ignore internal staging of transfer bytes as a resource write.
* Missing removes A, transitive-missing removes B, divergent retains a namesake
  with different verified content, and untrusted offers only self-assertions.
  Late-missing places Audit first and both B-dependent Notes last. Drift-after-preview
  removes B after a successful preview and before an independent commit.
  Revalidate on commit. Skip and replace cannot bypass dependency validation.
* Missing-required omits the required live target from both sides. Missing-pin
  and wrong-pin require a specific local retained state that is unavailable
  or divergent despite a matching current ID. Refuse these unsafe fixtures.
  A current head is never a substitute. Definition-in-data attempts to restore
  a prohibited definition. Contradictory-mode asserts incompatible modes.
  Metadata-only-requirements declares data-only without normative requirements.
  Optional annotations cannot repair that omission. Unsupported has no peer
  support for importing this mode. Check the Protocol status separately from these projections.

## File and preflight controls

Run `python3.11 -B -m unittest -v test_data_file` here. The fixture uses
the [Protocol](../../../specs/src/protocol.lumen.md#s6) opening and actual
UTF-8 JSONL segments. The test models trusted local inputs as an independent
installation table and schema-specific reference checks. Document strings
stand in for assembled package text. The semantic vector labels above
describe proofs, not the number of manifest entries. Two installations
cover the three type obligations. Check both aliases and document bytes.
A differing mount alone cannot invalidate the comparison.

## Shared examples

On a supporting source, `bdp export --data-only` requests
`GET /-/export?dataOnly=true`. A store with just one ad hoc Note and
no Changes offer can return this file.

```jsonl
{"kind":"data-export-begin","scope":"https://source.example/","cursor":"cut","requirements":[]}
{"id":{"id":"draft"},"type":"Note","body":{"text":"keep me"}}
{"kind":"export-end","count":1}
```

Preview and commit the original bytes using `POST /-/import?dryRun=true`
and `POST /-/import`. With admission enabled and draft absent, expect
one creation even if a package defines Note. Read back an absent authority.
With admission disabled require 501 for new admission and no writes.
Disabling new admission alone permits editing an existing ad hoc draft.

For declared data, `encode(fixture())` in test_data_file.py supplies the
complete example bytes. With installations() expect three creations.
Remove B or change its document and expect 409 with no writes even on
replace. Do not send data-only files to a legacy peer.

For segmented receipt stop after the first record. Require 202 with
receivedThrough 1 and acceptedThrough 0 for non-atomic commit. Omit
acceptedThrough for preview or atomic commit. Repeat with a late missing
dependency, unsafe reference, wrong count and interrupted final body.
Require zero writes across attempts. Repeat with exact advertised totals
and one over each total. Count a replayed receipt once. Require 422 for
excess file totals, distinct from 413 for a repartitionable request.

After successful verification inject failure applying y in audit, x, y.
Atomic commit leaves no changes. For a non-atomic provider publishing
the independent audit first, require acceptedThrough 1, imported 1 and
created 1. A provider staging everything may retain zero. Never retain
x without y. With x first, the only valid failed prefix is empty.
Preview predicts conflict outcomes without writing or reporting progress.

The offline controls exercise the fixture and observation checker only.
They cannot certify a service or CLI. The Set 1 source test additionally
checks both operation directions against in-memory compiled declarations.
