# Core migration inventory

Snapshot of [published Core at 334454a4](https://github.com/gastownhall/bdp/blob/334454a4/specs/src/core/core.lumen.md).
Section references point to [Basis](../../../specs/src/core/basis.lumen.md).
The [Core package](core-package.lumen.md) and the query destination are proposals.
Use [review cases](review.md) for decisions and cross-cutting tests.

## Operations

| Published primitive | Candidate destination | CLI impact |
|---|---|---|
| show | §4.2 | `show` also handles multiple refs and projections |
| changes | §4.5 | Direct root feed. Keep package event commands distinct |
| call | §5 | Dispatch an installed operation with named arguments |
| create | Core create | `create` routes through the effective owner |
| put | Core update, replace arm | `update` needs full-state input to express replacement |
| patch | Core update, patch arm | `update` field edits cover a subset |
| delete | Core delete | `delete` defaults to preview at the CLI |
| enumerate | Query package candidate | `list` and `query` retain rich selection. Basis list is live |
| revisions | §4.4 | `history` needs stable continuation for one ID |
| export | §6.2 | Whole backup differs from exporting selected rows |
| import | §6.3 provisional | Keep restore distinct from domain import |

New reads are discovery, live list, types and operations. Package enumeration
waits for a package resource. Hold #945 until the split settles. Revisit
request context limits in Basis and field capabilities with query.

## Type disposition

Shared names indicate a destination only. Recheck shapes at generation,
especially Request, capabilities, Cursor, export and import.

**Basis retains these 76 names**

`AbsoluteHttpUrl`, `AbsoluteUri`, `Alias`, `AliasCaps`, `Authority`, `BdpScope`, `Bead`, `BeadSchema`, `BeadType`, `CallEnter`, `CallerPrincipal`, `CallerProvenance`, `CallId`, `CallLeave`, `Capabilities`, `Cause`, `ChangeContent`, `ChangeEnvelope`, `ChangeEvent`, `Content`, `Created`, `Cursor`, `Deleted`, `ExportBegin`, `ExportEnd`, `ExportRecord`, `IdempotencyKey`, `IdentityBasis`, `IdModel`, `ImportConflict`, `ImportReport`, `integer`, `JsonPatch`, `JsonPatchOp`, `JsonSchemaSource`, `LocalName`, `Markdown`, `Metadata`, `Operation`, `Ordinal`, `Outcome`, `OutputFormat`, `PackageMember`, `ParameterDeclaration`, `PathString`, `pinned`, `Principal`, `Problem`, `ProblemCode`, `Provenance`, `ref`, `rel`, `RelationshipType`, `rep`, `Reply`, `Request`, `Resource`, `ResourceChange`, `ResourceId`, `ResourceRef`, `Result`, `Rev`, `RevisionModel`, `Scope`, `ScopeCapabilities`, `SemVer`, `ServiceDescriptor`, `ServiceLinks`, `Signature`, `StorageClass`, `SupportedVersion`, `Timestamp`, `Transaction`, `TypeRef`, `unpinned`, `Updated`

**Core inputs and receipts to reconcile**

`DeleteResult`, `RequestedId`, `RevResult`, `WriteBody`

**Shared selection vocabulary needed before retiring enumerate**

`ConditionKind`, `Envelope`, `FieldPath`, `Filter`, `JsonPointer`, `listCondition`, `ProjectedResource`, `RelativeId`, `selector`, `SortKey`

**Replace with bare windows and history links**

`ResourcePage`

**Reconcile with ImportPolicy and file restore under #944**

`ImportAck`, `ImportId`, `ImportResult`, `ImportStrategy`

**Decide scalar ownership**

`Digest`, `Duration`

**Split between BasisCapabilities, ReadLimits and package features**

`CallCaps`, `ChangesCaps`, `CoreCapabilities`, `CreateCaps`, `DeleteCaps`, `EnumerateCaps`, `ExportCaps`, `ImportCaps`, `PatchCaps`, `PutCaps`, `RevisionsCaps`, `ShowCaps`

**New Basis names**

`BasisCapabilities`, `ImportPolicy`, `ReadLimits`

## Requirement ledger

Each row joins the exact normative text to the published
[requirements ledger](../../../conformance/requirements.tsv) or
[gate registration](../../../conformance/gate/src/lib.rs) by FNV-1a.
A test name, waiver or schema entry records existing evidence only.
The destination and check describe migration work. A section number
alone does not establish that the full obligation survived.

5 Behavioural · 17 Waived · 32 needs · 38 partial · 13 schema · 40 tested · 4 untestable

| Core requirement | Destination | Check or gap | Existing evidence |
|---|---|---|---|
| `scope-three-forms` | §1.1 | Exercise all three scope forms, including non-HTTP scopes. | schema |
| `rev-opaque` | §1.3 | Immutable pins. Add exact numeric equality and event count checks. | Waived · gastownhall/bdp#430 item 1 |
| `rev-changes-with-state` | §1.3 | Immutable pins. Add exact numeric equality and event count checks. | Behavioural · a_no_change_write_is_a_no_op |
| `rev-unchanged-by-json-equality` | §1.3 | Immutable pins. Add exact numeric equality and event count checks. | tested · core.put.round-trip, a_no_change_write_is_a_no_op, core.put.no-change-json-equality |
| `digest-is-rev` | Open | Decide whether Digest survives as a named Rev alias. | schema |
| `show-safe-no-declared-failure` | §4.2 | Test hidden IDs, unversioned pins and tombstones. | partial · core.safe-reads, core.projection |
| `show-hidden-reads-as-missing` | §4.2 | Test hidden IDs, unversioned pins and tombstones. | untestable · needs a second identity the kit does not have |
| `show-pinned-read-needs-versioned` | §4.2 | Test hidden IDs, unversioned pins and tombstones. | needs · pinned read on an unversioned scope |
| `show-selector-unsupported-faults` | Move to query | No selectors on show. Reject stray controls before lookup. | tested · a_selector_on_get_is_refused_400_invalid_parameter |
| `show-selector-refusal-before-lookup` | Move to query | No selectors on show. Reject stray controls before lookup. | needs · selector refusal on a missing id (#622): kit core.absence still expects 404 |
| `pinned-local-or-digest` | §1.4 | Check omitted, null and pinned rev separately in every input position. | schema |
| `unpinned-rev-forbidden` | §1.4 | Check omitted, null and pinned rev separately in every input position. | Waived · gastownhall/bdp#639 |
| `unpinned-positions` | §1.4 | Check omitted, null and pinned rev separately in every input position. | partial · core.discovery.call · a rev sent in a body is never tried |
| `rep-closed-envelope` | §1.2–4 | Check closed reps, large integers, service fields and retired body. | tested · core.representations, the_get_200_body_conforms_to_the_resource_schema |
| `rep-non-settable-members` | §1.2–4 | Check closed reps, large integers, service fields and retired body. | tested · core.create.closed, core.put.round-trip, core.patch.read-only |
| `rep-round-trip-fidelity` | §1.2–4 | Check closed reps, large integers, service fields and retired body. | tested · core.put.round-trip, core.put.exact-scalars |
| `rep-tombstone-untyped` | §1.2–4 | Check closed reps, large integers, service fields and retired body. | tested · core.delete.tombstone, core.versions.pinned |
| `projected-resource-partial-members` | Move to query | Keep partial results distinct from full reps. | partial · core.projection · nested partial members untested |
| `path-string-reserved-roots` | §§1.1, 3.1 + Core | Check restricted segments, reserved roots and writes through Call. | needs · package mounting under sys/packages |
| `path-string-reserved-writes-refused` | §§1.1, 3.1 + Core | Check restricted segments, reserved roots and writes through Call. | partial · core.write.reserved-roots, a_write_under_a_reserved_root_is_refused_400_invalid_parameter · import's per-record refusal of an unsanctioned reserved-root record untested (group 4 import PR) |
| `path-string-action-fence` | §§1.1, 3.1 + Core | Check restricted segments, reserved roots and writes through Call. | needs · the /-/ fence on the raw path |
| `authority-pin-freezes-type` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | needs · a pinned authority stays frozen |
| `authority-follows-revision-model` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | needs · authority on an unversioned scope |
| `authority-server-resolved` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | partial · a_create_preserves_the_package_authority · server resolution of an absent authority untested |
| `authority-core-authority-value` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | needs · the Core authority value |
| `authority-reserved-core-types` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | needs · the fixed Core type paths |
| `authority-ad-hoc-never-core-subtype` | §2.1 + Core | Port authority resolution and reserved type protections explicitly. | needs · an ad-hoc type is never a Core subtype |
| `provenance-data-not-evidence` | §§1.6, 5.3 | Separate evidence, attribution and closed caller input. | partial · core.provenance · multi-revision requests untested |
| `principal-display-name-not-identity` | §§1.6, 5.3 | Separate evidence, attribution and closed caller input. | Waived · gastownhall/bdp#430 item 2 |
| `identity-basis-open-union` | §§1.6, 5.3 | Separate evidence, attribution and closed caller input. | schema |
| `caller-provenance-closed-input` | §§1.6, 5.3 | Separate evidence, attribution and closed caller input. | tested · core.call.provenance |
| `storage-class-export-durable-only` | §1.5 | Check durable export, validators and intrinsic history. | Waived · gastownhall/bdp#430 item 3 |
| `storage-class-intrinsic-validator-rev` | §1.5 | Check durable export, validators and intrinsic history. | tested · core.rev.intrinsic, an_intrinsic_resource_is_not_pinnable |
| `storage-class-intrinsic-wire-answers` | §1.5 | Check durable export, validators and intrinsic history. | Waived · gastownhall/bdp#695 |
| `storage-class-revisions-scope-wide` | §1.5 | Check durable export, validators and intrinsic history. | partial · core.discovery.versioned, core.rev.every-resource · versioned scopes only |
| `timestamp-rfc3339` | §1.6 | Check timestamp lexical profile. | Waived · gastownhall/bdp#430 item 4 |
| `duration-iso8601` | Open | Relocate Duration with its consumers. | schema |
| `integer-no-magnitude-bound` | §3.3 | Exercise large numbers and refuse lossy conversions. | tested · core.put.exact-scalars, core.filter.eq-large-integer |
| `integer-no-exact-decimal` | §3.3 | Exercise large numbers and refuse lossy conversions. | untestable · in 0.2.3 packages are fixed by service configuration at start; no wire install to probe (#888) |
| `rel-relationship-is-resource` | §§1.7, 2.4 + Core | Race natural-key insertion with deletion and type change. | needs · creating a relationship leaves its endpoints' revisions alone |
| `rel-referential-integrity-disposition` | §§1.7, 2.4 + Core | Race natural-key insertion with deletion and type change. | partial · delete_restricted_by_dependent_409, delete_cascade_reaps_dependents, delete_with_dangle_dependent_succeeds · our server only |
| `rel-unique-natural-key` | §§1.7, 2.4 + Core | Race natural-key insertion with deletion and type change. | needs · unique relationships derive one id |
| `alias-stored-bead` | §1.8 + Core | Port alias reservation, resolution and collision cases. | partial · core.alias.bind, core.transaction.shared · aliases in export untested |
| `alias-name-is-id` | §1.8 + Core | Port alias reservation, resolution and collision cases. | needs · alias names containing slashes, whole-id match |
| `alias-overlay-resolves-target` | §1.8 + Core | Port alias reservation, resolution and collision cases. | tested · core.alias.resolve |
| `alias-single-hop` | §1.8 + Core | Port alias reservation, resolution and collision cases. | tested · core.alias.single-hop, core.alias.resolve |
| `alias-name-uniqueness` | §1.8 + Core | Port alias reservation, resolution and collision cases. | tested · core.alias.unique |
| `bead-schema-wire-form` | §2.5 | Check optional vs nullable and pinned external schemas. | schema |
| `bead-schema-closed-union` | §2.5 | Check optional vs nullable and pinned external schemas. | schema |
| `bead-schema-optional-not-nullable` | §2.5 | Check optional vs nullable and pinned external schemas. | schema |
| `json-schema-source-pinned-resolution` | §2.5 | Check optional vs nullable and pinned external schemas. | untestable · the server's outbound fetches are not visible to a client |
| `type-ref-absolute-form` | §2.1 | Round-trip absolute references across bindings. | schema |
| `type-ref-served-absolute` | §2.1 | Round-trip absolute references across bindings. | needs · served type references are absolute |
| `type-ref-filter-served-form` | Move to query | Compare served TypeRef values. | needs · filtering on authority compares the served form |
| `package-member-about-single-place` | §2.6 | Test one namespace, local names and package authority. | needs · a description is served verbatim from about |
| `package-member-abstract` | §2.6 | Test one namespace, local names and package authority. | partial · reflect_declares_and_serves_its_members |
| `package-member-identity-not-ref` | §2.6 | Test one namespace, local names and package authority. | schema |
| `package-member-one-namespace` | §2.6 | Test one namespace, local names and package authority. | needs · one name namespace per authority |
| `bead-type-single-refinement` | §§2.3–4 | Test inheritance and endpoint constraints. | needs · supertypes computed from refines |
| `bead-type-relationship-descriptor` | §§2.3–4 | Test inheritance and endpoint constraints. | needs · relationship types get a relationship descriptor |
| `relationship-type-inherited-modifiers` | §§2.3–4 | Test inheritance and endpoint constraints. | needs · relationship fields inherit and narrow |
| `cursor-carries-selection` | Split | Bind history cursor to traversal. Move selection to query. | tested · core.export.resume-keeps-selection, core.export.resume-keeps-projection, core.export.resume-keeps-revisions, core.export.resume-differing-selection |
| `changes-position` | §4.5 | Resume from ordinal at root, verify delivery on both transports. | partial · core.feed.resume, changes_and_negotiation · retention exercised on a controlled subject |
| `changes-delivery` | §4.5 | Resume from ordinal at root, verify delivery on both transports. | partial · core.feed.jsonl, core.feed.negotiation, core.feed.sse · interrupt and resume at the last complete event still needs an external probe |
| `transport-vary-header` | §3.2 | Check Accept and Vary on each negotiated response. | Waived · gastownhall/bdp#709 |
| `read-request-floor-controls-honored` | Split | Test limits per intrinsic and reject unsupported controls. | Waived · gastownhall/bdp#430 item 14 |
| `operation-effect-markers` | §2.7 | Read installed signatures and check effect markers. | needs · effect markers are consistent |
| `operation-is-resource` | §2.7 | Read installed signatures and check effect markers. | partial · reflect_declares_and_serves_its_members |
| `reply-outcome-from-signature` | §5.4 | Branch on envelope then tagged outcome including unknown arms. | schema |
| `outcome-open-non-domain-arms` | §5.4 | Branch on envelope then tagged outcome including unknown arms. | schema |
| `outcome-present-means-settled` | §5.4 | Branch on envelope then tagged outcome including unknown arms. | schema |
| `outcome-internally-tagged` | §5.4 | Branch on envelope then tagged outcome including unknown arms. | partial · call_success, call_declared_failure_409 · fault and canceled arms untested |
| `problem-rfc9457-members` | §§3.6, 5.4 | Distinguish bare Problem and settled fault with same status. | tested · core.problems, every_emittable_problem_code_is_registered |
| `problem-fault-out-of-band` | §§3.6, 5.4 | Distinguish bare Problem and settled fault with same status. | tested · core.problems |
| `problem-http-status-governs` | §§3.6, 5.4 | Distinguish bare Problem and settled fault with same status. | tested · core.problems |
| `call-named-arguments` | §§5.2–4 | Reject positional or duplicate inputs, verify dispatch boundary. | tested · call_named_arguments, reflect_round_trips_through_call |
| `call-dispatch-rule` | §§5.2–4 | Reject positional or duplicate inputs, verify dispatch boundary. | partial · call_unresolvable_operation_never_ran, call_malformed_request_400 · our server only |
| `call-addressed-by-path` | §§5.2–4 | Reject positional or duplicate inputs, verify dispatch boundary. | partial · reflect_round_trips_through_call |
| `call-success-always-200` | §§5.2–4 | Reject positional or duplicate inputs, verify dispatch boundary. | partial · call_success · an operation that creates still answers 200 |
| `call-credential-terminates` | §§5.2–4 | Reject positional or duplicate inputs, verify dispatch boundary. | untestable · the server's upstream credentials are not visible to a client |
| `call-sequence-signature` | §§5.5, 5.8 | Exercise late failure, truncation and changed Accept on retry. | partial · stdlib.query-jsonl · query exercises array success and discovery |
| `call-format-selection` | §§5.5, 5.8 | Exercise late failure, truncation and changed Accept on retry. | partial · changes_and_negotiation, stdlib.query-jsonl · weighted negotiation exercised separately by call-stream.node-test.mjs |
| `call-stream-settlement` | §§5.5, 5.8 | Exercise late failure, truncation and changed Accept on retry. | partial · stdlib.query-jsonl · late failure, truncation and SSE require the separate call-stream fixture |
| `call-stream-retry` | §§5.5, 5.8 | Exercise late failure, truncation and changed Accept on retry. | needs · call-stream-retry |
| `create-closed-input` | Core create | Port allocation and key replay to Request. | tested · core.create.closed, core.create.requested-id, core.delete.permanent, core.alias.unique |
| `create-idempotency-key` | Core create | Port allocation and key replay to Request. | tested · core.create.idempotency |
| `put-full-state-replace` | Core update | Use replace arm. Move guards to named inputs and check no-op. | Waived · gastownhall/bdp#430 item 7 |
| `put-no-change-no-revision` | Core update | Use replace arm. Move guards to named inputs and check no-op. | Behavioural · a_no_change_write_is_a_no_op |
| `put-closed-input` | Core update | Use replace arm. Move guards to named inputs and check no-op. | tested · core.put.closed, core.put.round-trip |
| `put-guards-on-request-line` | Core update | Use replace arm. Move guards to named inputs and check no-op. | tested · core.guard.if-match, core.guard.if-none-match, core.guard.precondition |
| `put-revive` | Open #956 | Do not infer revival from upsert. | tested · core.put.revive |
| `patch-test-failure-precondition` | Core update | Test atomic patch failure and protected paths. | tested · core.patch.test-op |
| `patch-non-settable-protected` | Core update | Test atomic patch failure and protected paths. | Waived · gastownhall/bdp#593 (ancestor / resulting-representation tightening); gastownhall/bdp#430 item 8 |
| `delete-result-wire-body` | Core delete | Change bare receipt to Reply. Decide legacy Rev wrapping. | Behavioural · a_bare_rev_return_is_a_self_describing_object |
| `delete-not-erasure` | Core delete | Retain repeat semantics, check reused IDs and absent targets. | tested · core.delete.tombstone |
| `delete-id-reuse-by-id-model` | Core delete | Retain repeat semantics, check reused IDs and absent targets. | tested · core.delete.permanent |
| `delete-idempotent-existing-only` | Core delete | Retain repeat semantics, check reused IDs and absent targets. | tested · core.delete.tombstone, core.delete.guarded-idempotent, delete_never_existed_404 |
| `delete-idempotency-unconditional` | Core delete | Retain repeat semantics, check reused IDs and absent targets. | needs · delete on a reusable scope |
| `delete-retired-target-write-gone` | Core delete | Retain repeat semantics, check reused IDs and absent targets. | tested · core.delete.tombstone, put_tombstone_410, patch_tombstone_410 |
| `delete-dangle-references-dangle` | Core delete | Race link insertion, preview under restrict and verify dangles. | partial · delete_with_dangle_dependent_succeeds · our server only |
| `delete-cascade-reaps-or-restricts` | Core delete | Race link insertion, preview under restrict and verify dangles. | partial · delete_restricted_by_dependent_409, delete_cascade_reaps_dependents · the kit only checks that cascade can be declined |
| `delete-dry-run-preview` | Core delete | Race link insertion, preview under restrict and verify dangles. | partial · core.delete.dry-run, delete_dry_run_previews_without_committing · would-delete list untested |
| `enumerate-continuation` | Move to query | Preserve filtering and projection. Live list cannot replace these tests. | partial · core.enumerate.continuation, every_read_returns_a_page_and_a_walk_terminates · cross-caller cursor replay needs a second identity |
| `enumerate-current-members` | Move to query | Preserve filtering and projection. Live list cannot replace these tests. | partial · core.inventory · that deleted resources are left out is untested |
| `enumerate-computed-members-filterable` | Move to query | Preserve filtering and projection. Live list cannot replace these tests. | needs · filter and sort on computed members |
| `enumerate-select-unsupported-faults` | Move to query | Preserve filtering and projection. Live list cannot replace these tests. | needs · select refused where not advertised, on enumerate |
| `revisions-continuation` | §4.4 | Check stable traversal, Link continuation and expiry. | partial · core.versions.window, every_read_returns_a_page_and_a_walk_terminates · cross-caller cursor replay needs a second identity |
| `selector-query-encoding` | Move to query | Replace query spill with typed arguments. Verify expansion scope. | partial · core.projection · ?include= and ?omit= (with and without the leading /) exercised; ?expand= untested |
| `selector-combine-rules` | Move to query | Replace query spill with typed arguments. Verify expansion scope. | needs · include and omit combined |
| `selector-expand-name-by-scope` | Move to query | Replace query spill with typed arguments. Verify expansion scope. | needs · unknown expand name is refused |
| `envelope-body-form-spill` | Move to query | Replace query spill with typed arguments. Verify expansion scope. | needs · guard carried in the body envelope |
| `list-condition-field-path-array` | Move to query | Carry all comparison, missing-value and order cases. | partial · core.guard.precondition, core.enumerate-filter |
| `list-condition-absence-operator-keyed` | Move to query | Carry all comparison, missing-value and order cases. | partial · core.guard.precondition · unknown and empty roots |
| `list-condition-not-matches-absence` | Move to query | Carry all comparison, missing-value and order cases. | needs · the not condition |
| `list-condition-internally-tagged` | Move to query | Carry all comparison, missing-value and order cases. | partial · core.enumerate-filter |
| `list-condition-sort-query-json` | Move to query | Carry all comparison, missing-value and order cases. | needs · sort query-string encoding (#901): no kit check yet |
| `list-condition-json-type-comparison` | Move to query | Carry all comparison, missing-value and order cases. | partial · core.sorting, enumerate_sort_is_honored_and_a_bad_field_is_refused · typed ordering untested |
| `sort-key-missing-sorts-first` | Move to query | Carry all comparison, missing-value and order cases. | Behavioural · enumerate_sort_is_honored_and_a_bad_field_is_refused (was list_sort_…; the evidence carries over because `sort` moved to `enumerate` unchanged) |
| `change-event-one-per-resource-commit` | §§4.5, 5.9 | Count durable events separately from unsafe frames. | tested · core.feed.every-write, core.cause, core.reply.transaction |
| `change-event-call-frames-unsafe-only` | §§4.5, 5.9 | Count durable events separately from unsafe frames. | needs · call frames on the changefeed |
| `export-change-position` | §6.4 | Verify snapshot handoff to changes without gaps. | partial · core.export.current, export_is_jsonl_framed · scope-wide cut of a filtered multi-chunk backup still needs coverage |
| `export-begin-filtered-projected-flags` | Retire for full backup | Move partial exports to a separate query contract. | tested · core.export.current, core.import.round-trip |
| `export-end-required` | §6.1 | Validate end marker and record count. | Waived · gastownhall/bdp#430 item 9 |
| `export-end-count-checked` | §6.1 | Validate end marker and record count. | Waived · gastownhall/bdp#430 item 15 |
| `export-honors-after-and-limit` | Retire for full backup | Test interrupted one-shot transfer. | tested · core.export.revisions, export_refuses_projection_parameters_400 |
| `export-history-unfiltered` | §6.2 | Check full history independently of list. | tested · core.export.revisions, core.export.current |
| `export-select-advertised` | Move to query | Keep projected data out of restore. | needs · export select refused where not advertised |
| `export-chunk-framing` | §6.2 | Replace chunk continuation tests with stream completeness. | Behavioural · export_rejects_an_ordinal_resume_400 also verifies frame placement and whole-stream count across a BDP-Cursor cut |
| `import-conflict-keyed-by-ordinal` | §6.3 | Port conflict, identity, partial-input and absence checks. | partial · core.import.retired-target · two failures at one id untested |
| `import-bulk-write` | §6.3 | Port conflict, identity, partial-input and absence checks. | Waived · gastownhall/bdp#430 item 10 |
| `import-refuses-projected` | §6.3 | Port conflict, identity, partial-input and absence checks. | tested · core.import.round-trip |
| `import-never-deletes-absent` | §6.3 | Port conflict, identity, partial-input and absence checks. | tested · core.import.leaves-others |
| `import-resumable-ordinals` | Open #944 | Resumable ordinal protocol has no direct replacement. | Waived · gastownhall/bdp#430 item 11 |
| `import-retired-target-conflicted` | §6.3 + #956 | Resolve retirement and revival before replacement. | Waived · PARTIAL,  kept Waived. gastownhall/bdp#430 item 12 for the whole line. gastownhall/bdp#452 ruled the retired-target arm -- a non-tombstone record onto a RETIRED id is one `Conflicted` result,  never a request-level `410` -- and that arm is now behaviourally exercised by import_retired_target_is_per_record_conflicted (id_model=Permanent only; it retires an id,  confirms it reads back Erased,  imports a live record onto it,  and asserts a client 200 not a 410,  a `conflicted` result whose `reason` names the erased target,  the load CONTINUED past the conflict (an `accepted` arm plus the live record reads back),  and tallies.conflicts records the id). NOT flipped to Behavioural because the line is five clauses and the case reaches `one-and-a-half: acceptedThrough-is-last-PROCESSED,  a Conflicted record COUNTS toward acceptedThrough so resume SKIPS it,  a dropped-and-resumed import CONVERGES to the same per-record fates,  a TOMBSTONE record is APPLIED by minting,  and apply-failure for causes OTHER than a retired target are all unexercised. A whole-line Behavioural is the half-true registration this ledger exists to stop; the residual stays #430 item 12 |
| `import-two-idempotencies` | Open #944 | Reassess chunk replay, flow control and caller recovery. | Waived · gastownhall/bdp#430 item 13 |
| `import-backpressure-not-error` | Open #944 | Reassess chunk replay, flow control and caller recovery. | Waived · gastownhall/bdp#430 item 16 |
| `import-caller-driven` | Open #944 | Reassess chunk replay, flow control and caller recovery. | partial · core.import.chunked · a bounded window with a deferred tail is untested |
| `import-tombstone-record-minted` | Open #944 | Decide preservation vs minting of tombstone history. | tested · core.import.chunked, core.import.tombstone |
| `service-descriptor-floor-routes` | §4.1 | Check minimum links, about and optional discovery. | tested · core.discovery |
| `service-links-relations` | §4.1 | Check minimum links, about and optional discovery. | partial · core.discovery, core.descriptors, stdlib.query-jsonl · JSON OpenAPI and sampled declarations only |
| `capabilities-presence-means-support` | §7 | Split intrinsic support from installed package promises. | tested · core.unoffered |
| `capabilities-served-as-rep` | §7 | Split intrinsic support from installed package promises. | tested · core.discovery, the_capabilities_read_conforms_to_the_resource_schema |
| `core-capabilities-govern-behaviour` | §7 | Split intrinsic support from installed package promises. | partial · core.discovery.writes · checked for some capabilities, not all |
| `scope-capabilities-versioned-requires-permanent` | §7.2 | Check declared models and reject reusable versioned scopes. | tested · core.discovery.permanent |
| `revision-model-versioned-or-unversioned` | §7.2 | Check declared models and reject reusable versioned scopes. | partial · core.discovery.versioned, core.versions.pinned · versioned scopes only |
| `id-model-permanent-or-reusable` | §7.2 | Check declared models and reject reusable versioned scopes. | tested · core.delete.permanent, core.put.revive |
| `id-model-declared-not-inferred` | §7.2 | Check declared models and reject reusable versioned scopes. | tested · core.delete.permanent |
| `id-model-reusable-delete-precondition` | Core delete | Advertise guard support on delete. Test identical reincarnations. | needs · a reusable scope offering delete advertises precondition |
| `condition-kind-kebab-wire` | Move to query | Preserve wire spellings in the query schema. | partial · core.enumerate-filter · not every spelling is sent |

## CLI inventory

Generated [proposed catalog](../../../specs/generated/callables/proposed.callables.json).
Paths here are catalog paths. Resolve the actual installation before calling.
The final column shows direct parameter and return references to departing
Core names. Transitive type resolution still needs a complete package build.
A dash indicates no direct reference.

| CLI spelling | Staged path | Departing names |
|---|---|---|
| show | `stdlib/show` | `selector` |
| list | `stdlib/list` | `ProjectedResource`, `selector`, `SortKey` |
| query | `stdlib/query` | `ProjectedResource`, `selector`, `SortKey` |
| count | `stdlib/count` | `FieldPath` |
| create | `stdlib/create` | `RequestedId` |
| update | `stdlib/update` | `FieldPath`, `Filter` |
| delete | `stdlib/delete` | `Filter` |
| search | `stdlib/search` | `ProjectedResource`, `SortKey` |
| stale | `stdlib/stale` | `ProjectedResource` |
| lint | `stdlib/lint` | — |
| graph | `stdlib/graph` | — |
| history | `stdlib/history` | `ProjectedResource` |
| versions | `stdlib/versions` | `ProjectedResource` |
| types | `stdlib/types` | — |
| comment | `stdlib/comment` | — |
| comments | `stdlib/comments` | — |
| tag | `stdlib/tag` | — |
| link | `stdlib/link` | — |
| children | `stdlib/children` | `ProjectedResource` |
| export | `stdlib/export` | — |
| import | `stdlib/import` | `ImportAck` |
| batch | `stdlib/batch` | — |
| relationships | `stdlib/relationships` | — |
| No CLI annotation | `stdlib/createGraph` | — |
| label add | `stdlib/label/add` | — |
| label remove | `stdlib/label/remove` | — |
| label list | `stdlib/label/list` | — |
| label list-all | `stdlib/label/listAll` | — |
| dep relate | `stdlib/dep/relate` | — |
| dep unrelate | `stdlib/dep/unrelate` | `DeleteResult` |
| kv get | `stdlib/kv/get` | — |
| kv set | `stdlib/kv/set` | — |
| kv clear | `stdlib/kv/clear` | `DeleteResult` |
| kv list | `stdlib/kv/list` | — |
| events tail | `stdlib/events/tail` | — |
| events export | `stdlib/events/export` | — |
| metadata compare-and-set | `stdlib/metadata/compareAndSet` | — |
| create-issue | `issue/create` | `RequestedId` |
| update-issue | `issue/update` | `Duration`, `FieldPath`, `Filter` |
| ready | `issue/ready` | `Duration`, `ProjectedResource`, `selector` |
| blocked | `issue/blocked` | — |
| status | `issue/status` | — |
| close | `issue/close` | — |
| reopen | `issue/reopen` | — |
| assign | `issue/assign` | — |
| priority | `issue/priority` | — |
| q | `issue/q` | — |
| note | `issue/note` | — |
| defer | `issue/defer` | — |
| undefer | `issue/undefer` | — |
| unclaim | `issue/unclaim` | — |
| heartbeat | `issue/heartbeat` | `Duration` |
| reclaim | `issue/reclaim` | `Duration` |
| promote | `issue/promote` | — |
| set-state | `issue/setState` | — |
| state | `issue/state` | — |
| purge | `issue/purge` | `Duration` |
| ready-count | `issue/readyCount` | — |
| epic status | `issue/epic/status` | — |
| dep add | `issue/dep/add` | — |
| dep remove | `issue/dep/remove` | `DeleteResult` |
| dep list | `issue/dep/list` | — |
| dep tree | `issue/dep/tree` | — |
| dep cycles | `issue/dep/cycles` | — |
| dep count | `issue/dep/count` | — |
| gate create | `issue/gate/create` | `Duration` |
| gate list | `issue/gate/list` | `ProjectedResource` |
| gate check | `issue/gate/check` | — |
| gate add-waiter | `issue/gate/addWaiter` | — |
| mol burn | `issue/mol/burn` | — |
| mol current | `issue/mol/current` | — |
| mol distill | `issue/mol/distill` | — |
| mol progress | `issue/mol/progress` | — |
| mol squash | `issue/mol/squash` | — |
| mol advance | `issue/mol/advance` | — |
| duplicates | `issue/duplicates` | — |
| find-duplicates | `issue/findDuplicates` | — |
| edit | `issue/edit` | — |
| recompute-blocked | `issue/recomputeBlocked` | — |
| orphans | `issue/orphans` | `ProjectedResource` |
| remember | `memory/remember` | — |
| forget | `memory/forget` | `DeleteResult` |
| memories | `memory/memories` | — |
| recall | `memory/recall` | — |
| prime | `memory/prime` | — |
| ping | `ops/ping` | — |
| config list | `ops/config/list` | — |
| config get | `ops/config/get` | — |
| config set | `ops/config/set` | — |
| config unset | `ops/config/unset` | — |
