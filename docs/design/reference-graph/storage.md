# Constraints and the Beads OSS experiment

The [Beads OSS profile](beads-oss.md) and [implementation plan](beads-plan.md)
supersede these initial experiment notes for product work.

Companion to the [reference graph proposal](README.md). These are
candidate rules and acceptance tests. No migration is authorized here.

## Equality and keys

Store the complete reference in the body, including its original scope
and optional revision. Normalize absent and null scope to the owner's
local store for lookup. An explicit BDP scope identifies its own store.
The special URI scope identifies an absolute URI. Never match a foreign
ID by its local spelling.

| Use | Equality |
| --- | --- |
| Reference value, set membership, `unique` on refs | Address including pin |
| Structural key, self-link, cycle | Resolved scope and ID, ignoring pin |
| Reading a pinned target | Exact retained revision or failure |

A pin selects content. Retargeting a pin edits the referencing bead.
Editing a target never rewrites references. A unique connection A→B@17
precludes A→B@18 within the same key domain. Two non-unique connections
may retain both. A complete reference comparison still distinguishes them.

`unique(email)` and `unique(organization, employeeId)` are independent
keys on a bead type. Each key is enforced across instances of its
declaring type and all refinements within one store. Include the resolved
declaration identity in the key. Start with required scalar and reference
properties. Defer optional keys, collection-wide element uniqueness and
arbitrary key expressions. A set only constrains values within that set.
An array preserves order and repeated positions.

## Integrity at commit

A reference alone imposes no liveness or graph constraint. Enforce
declared constraints at every mutation entry point, including generic
edits, native adapters, imports and merges.

1. Bind property paths against the installed type. Resolve required
   endpoints and verify their types. Fail closed if guarantees cannot
   be checked. Initially limit strong integrity to current local targets.
2. Check declared self-link exclusions on endpoint identities. Equality
   of two pins on different revisions is irrelevant to this test.
   Acyclic implies no self-link. Ordinary references may point to self.
3. Enforce candidate keys in the database. Use collision-safe encodings.
   If symmetry is requested, canonicalize the pair for uniqueness and
   expose both directions for navigation.
4. For an acyclic path admitting A→B, reject if B can already reach A.
   Check the proposed final graph, excluding replaced and deleted edges.
   Initially admit only stored paths and statically analyzable inverse
   and forward compositions. Reject data-dependent integrity expressions
   outside that subset at installation.
5. Coordinate concurrent writes per constraint family. Force conflicting
   snapshots to retry the whole validation. Two branches can separately
   accept A→B and B→A. Validate merged state before exposing it.

The native ordered pair key applies across Dependency subtypes. Check
cycles across the **combined** Blocks, ConditionalBlocks and ParentChild
graph. WaitsFor also affects readiness but is outside that cycle check.
See the [native check](https://github.com/gastownhall/beads/blob/4c21ddec803fe9c9c36e23d4605b0eade98af753/internal/storage/issueops/dependencies.go#L583).

## When a target is retired

A proposed policy belongs to the stored reference property. An inverse
or computed projection creates no extra delete rule.

| Policy | Effect on the owner |
| --- | --- |
| `dangle` (default) | Keep the reference, including any pin |
| `restrict` | Refuse while a surviving owner names the target |
| `cascade` | Retire the owner |
| `detach` | Clear the optional property or remove matching collection entries |

Require a valid post-edit body. Reject detach on a required scalar.
Initially permit only dangle for foreign or pinned targets. A retained
pin continues to resolve exactly or fails. Never silently follow head.

For a Dependency with cascade on both endpoints, retiring Issue A
retires each incident Dependency. It leaves Issue B alive. Compute the
closure of incoming cascades to a fixed point, then check restrictions
from survivors and combine all detachments per survivor. Recheck keys,
authorization and revision guards before atomic commit. Dry run uses
the same planner and writes nothing. Refuse an unauthorized effect
without leaking the hidden owner.

## A bounded storage experiment

Keep the existing Issue identity, mutation paths and workspace format.
Preview 3's [graph store](https://github.com/donnabox/beads/blob/210f8dad21945af85746a0eac74e6187d54a3735/internal/storage/graphstore/schema.go)
allocated a separate catalog and revision history. Avoid a second writer
for either. Stop if ordinary commands require a separate graph mode.

- **Bodies.** Add nullable `bead_type`, `bead_authority` and `body` to
  issues and mirror the row shape on wisps. Existing Issues retain
  native fields. Generic durable beads own JSON bodies. Preserve metadata
  separately. Verify title and description projection, hashes, codecs,
  history, export and import. Keep generic rows out of implicit Issue
  workflows, counters, cleanup and scheduling.
- **History.** Extend version snapshots with the new fields. Use the
  existing `issue_versions(issue_id, revision)` lookup after validating
  token and epoch. Check history activation and retention. Preserve
  principals, inception and service commit evidence per revision.
  Native artifact provenance events are separate annotations.
- **Edges.** Maintain one current row per owner and concrete JSON Pointer,
  including array positions. Index resolved target scope and ID with
  optional pin for inverse lookup. Also index owner and declared property
  path for forward steps. A schema, never JSON shape alone, identifies
  refs. Rebuild and compare the index from bodies. Current reverse indexes
  alone cannot answer historical graph queries.
- **Compatibility.** A native dependency keeps its scheduling row.
  Route both writers through a single transaction, including blocked
  state and history. Compare native endpoint version behavior with the
  logical contract before adoption. Preserve native labels and their
  reverse index while deciding whether labels become revision-bearing
  properties. Treat Comments as independent beads. Only local unpinned
  targets can use a native comment shadow. A shadow cascade must not
  destroy an independent comment.

## Acceptance gates

Exercise parallel Memory References, two pins of one ID, the same ID
in two stores, a mixed-kind scheduling cycle, two writers closing a
cycle, a failed shadow write and a merge that violates a key. Require
identical state before and after each rejected transaction. Compare
plain Issue commands, scheduling, history and synchronization with
the unchanged product. Measure indexed forward, reverse and recursive
plans on embedded and server Dolt before choosing a physical schema.
