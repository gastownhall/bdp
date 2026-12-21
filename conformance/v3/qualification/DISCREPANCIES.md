# RC7 discrepancy register

Keep each ID stable. Retain the old verdict when a new build changes it.
Use the [pins and acceptance checklist](README.md) and [case index](results.json).
Do not resolve a disagreement by changing an expected answer to the observed
one. Reconcile open questions with the specification owners after the pass.

## Live Issue and Core cases

Every failed or inconclusive case in the index names one primary finding.
An implementation gap here is relative to the target source. It may result
from running an older installation. Retest on matching packages.

| ID | Class and owner | Reproduction and closure test |
| --- | --- | --- |
| B1 | Implementation, Beads | Basic types, fields and edits fault 400. Use the named positive setup and check create, edit and GET independently before scoring dependent probes. |
| B2 | Implementation, Beads | Filtering by updatedAt after 2000 loses rows. Compare returned IDs with independent reads of all three seeded Issues. |
| B3 | Implementation, Beads | Title length 256 gives 503. Require domain validation and absent GET, keeping the 255 control. |
| B4 | Inconclusive due to B1, Beads | Restore passing owner boundary and zero estimate controls, then replay the invalid inputs. |
| P1 | Implementation, Rust | A generic close succeeds despite direct blockers, open children or another holder. Assignment and defer edits also bypass another holder. Require refusal and unchanged whole GET including revision. |
| P2 | Implementation, Rust | Typed cycle, conflict, self, parent, heartbeat and none-ready errors arrive as bare 400. Require the specified failure arm and status. The race produced 200 and 400, not two committed adds. Recheck one winner and each stored owner. |
| P3 | Implementation, Rust | Parent and target traversals lose nodes. Compare both directions and exact occurrence pointers at depth one. |
| P4 | Implementation, Rust | Deferral leaves heartbeat. Require atomic release of all lease fields and a fresh read. |
| P5 | Implementation, Rust | Linked preview and commit report invalid-parameter. Require referential-integrity, unchanged endpoints, then successful retirement after unlink. |
| P6 | Implementation, Rust | The installed update signature lacks ifAbsent. Require a successful fresh allocation and live 412 before credit for incompatible flag refusals. |

## Storage and Model

Use a fresh store for each run. Core operations use named arguments over
POST at the installed operation followed by /-/call. Read stored state with
independent GETs. Keep SQL and native CLI observations outside protocol grades.

- **M1 · implementation, Rust.** GET /-/types reported memory/Policy,
  memory/Constraint and memory/Memory with legacy object authorities. Create
  memory/policy at declared, then use each advertised TypeRef in an is-type
  condition with match is-a. Compare Core list, Stdlib query and count and a
  guarded update. The first three missed it and the write gave 412. Lowercase
  controls matched. Creating by descriptor ID stored an informal name.
  Require exact declared names and defining URIs, both descriptor spellings,
  wrong-authority refusal and unchanged reads.
- **M2 · implementation, Beads.** GET /-/types was empty and point reads of
  sys/packages/memory/Memory, Policy and Constraint gave 404. Creating by the
  Memory member ID resolved a declared type. Verify installation visibility,
  capability declaration, inventory and descriptor GETs together. Query and
  count were unavailable on this profile. Do not infer those results from list.
- **M3 · implementation, both.** Create policy/build with title Migration policy,
  body containing one Markdown line and status ratified. GET with Accept
  text/markdown emits a heading but no title field in front matter. Require
  the visible title once in front matter, escaped heading and verbatim body.
  Check hidden selectors separately.
- **M4 · implementation, both.** A Memory references element with scope
  https://example.invalid/s/, ID target and revision r3 gave 405 on Beads
  and 400 on PostgreSQL. Retest ordinary ResourceRef preservation separately
  from managed local relationship targets. Neither response proves storage.
- **M5 · implementation, Rust.** GET at the original
  revision after a body edit and independent metadata edit preserved stored
  content on PostgreSQL but omitted current, isSuperseded and supersedes.
  The isolated policy/build case on the private replacement reproduced all
  three omissions. Under [core-computed-properties](../../../specs/src/packages/core/core.lumen.md#core-computed-properties-separate-computed-values-from-stored-state)
  and Memory `memory-current`, require the original revision and body plus
  current naming policy/build, isSuperseded false and supersedes [] in the
  full JSON representation. Mixed-time graph resolution remains separate.
  Beads is unversioned here. A current GET cannot substitute for a pinned one.
- **M6 · implementation boundary, Beads.** A pre-existing task prevents
  provisioning. In the reserved workspace native list, ready, count and
  private-key removal were fenced. A Core-created task remained unchanged
  across Memory edits. Named remote recall, show, list and dep count worked.
  Test native workflows and protected writes in an approved coexistence
  configuration before claiming that gate.
- **T1 · test defect, V3, corrected.** The initial exploratory probe used
  an absent authority when Beads returned an empty type inventory. Replayed
  with the installed Memory operation's packageAuthority and verified the
  explicit pair and descriptor ID. This diagnostic does not replace a trusted
  manifest for release. Keep the M2 finding independent.
- **T2 · test defect, V3.** Early runner startup could leave a detached
  PostgreSQL process or connect to another listener. See [#1050](https://github.com/gastownhall/bdp/pull/1050).
  Require child ownership, cancellation and repeated disposable runs.

### Storage controls

On Beads, read only the disposable issues table. Inspect the native key,
issue_type, title, description, status and metadata. Require the private
$bdp map to carry policy/build, Memory and the exact authority. Confirm
column, missing and overflow title states using a normal title, an omitted
title and 65,536 ASCII characters. Compare title and Markdown body by GET.
Both providers preserved an empty body and the integer 9007199254740993
in public metadata across edits. Neither accepted null title, null body
or empty title. A nullable declared property still needs a separate fixture.
Neither public JSON nor the Markdown or named remote results inspected
exposed $bdp. This is a bounded observation.

### Retest log

- **M1, partial.** On a separate 690fc1c5 build with only the Memory patch
  (SHA-256 `1cf4d1b14a34719e6c500977dced664d1045f930f3681c1ce371a1ceeb18de94`),
  the same fixture yielded identical list and query ID sets and counts of
  1 Policy, 1 Constraint and 7 Memories. All three positive updates succeeded.
  Both descriptor spellings resolved to memory/Memory. Wrong-authority delete
  preview and commit each returned 412 with unchanged GET. The old authority
  encoding and M4 remained. This does not overwrite the main-build verdict.

### Replacement builds on the 281-case inventory

Three fresh arm64 runs per binary at BDP `3b807243` produced byte-identical
graded reports per provider. See the [matrix](README.md) for exact pins.
The following deltas apply to [results.json](results.json) by scenario ID.
The original runs remain unchanged. The later Annotation source lock is
outside this comparison.

- **Beads 4701d9cc.** Only `invalid-title-size` changed to pass (B3).
  A 256-character Task title gave a 400 invalid-parameter fault and GET 404.
  B1, B2 and both inconclusive cases remain. For M2, capabilities advertised
  types. All 23 type inventory entries exactly matched their point GETs.
  The 14 Issue, six Memory and three Annotation descriptors used the snapshot
  authority URIs. This resolves the observed empty inventory and point reads
  on this snapshot only. Query and count still returned 404. Named remote
  recall, show, list and dependency count succeeded. Native create, list,
  ready, count and unset were refused in the reserved workspace. SQL showed
  seven generic records and one Task. The refused unset left the observed
  SQL rows intact and the Task GET was unchanged after Memory edits.
  This says nothing about coexistence in a preexisting native workspace.
- **PostgreSQL private comparison.** All 52 failures under P1 through P5
  became passes. P6 remains. `core-absent-fresh` and `core-absent-live`
  failed and their two dependent negatives remain inconclusive. The current
  update descriptor lacks ifAbsent. M1 exact positive guards passed with
  list, query and count cardinalities 1, 1 and 7. A mismatched authority
  yielded 412 on preview and commit, each with unchanged GET. This evidence
  applies to the patched binary only. Historical reads, authority updates
  and scoped pins still need independent proof.

- **T3 · test defect, V3, corrected.** The first extended PostgreSQL run
  supplied a bare actor name as the provenance principal. This gave 400
  before dispatch and a missing setup resource. The replacement uses the
  same fixture URI mapping as the base profile. Keep the expected assignee
  and release guard bound to the actual fixture identity. Never grade
  refusals caused by invalid fixture identities as domain behavior.
- **M3 · retest.** The private Rust replacement included the visible title
  once in the front matter and once as the heading with the verbatim body.
  This closes the ASCII example only. Beads 4701d9cc still omitted the title
  in front matter. Keep escaping and hidden-field checks open on both.
- **M7 · implementation, Beads.** On the same standalone Memory fixture
  as M5, the unselected current JSON GET returned current but omitted
  isSuperseded and supersedes immediately after create and after edits.
  Require false and [] respectively in both responses on matching packages.

## Extended profile

The [case index](extended.json) retains each failed expectation. Apply these
classifications to the named cases before drawing conclusions about a provider.
The PostgreSQL comparison uses an older package implementation.

| ID | Class and owner | Reproduction and retest |
| --- | --- | --- |
| P7 | Implementation integration, Rust | All 13 concrete Issue type probes create successfully. GET returns lowercase paths such as issue/task. Verify the stored identity against the actual installed case-sensitive member and defining URI. Never accept a case-folded match. Revisit the literal spelling assertion for a verified alternative binding. |
| P8 | Implementation, Rust | Core create accepted and persisted owner and assignee of length 256 and estimatedMinutes of -1. Require rejection, GET 404 and intact 255 and zero positive controls. |
| P9 | Implementation or unresolved type naming, Rust and Issue maintainers | Compare type equality for Epic, ready type, exclusion, combined filters, limit and blocked type against direct GETs. Verify alternate spelling and installed identities separately before deciding whether the type filter or fixture is wrong. |
| P10 | Missing implementation, Rust | No installed advance, comment or sweepIssues. Four Calls returned 404. Require installation, then grade the declared success or domain refusal and effects. No dispatch or attribution credit. |
| B2 | Implementation, both | Newly created Issues omit computed body.updatedAt. Require current revision provenance.committedAt and all three fixture IDs for the updated-after-2000 filter. |
| T4 | Fixture limitation, V3 | Direct blocker, open child and foreign claim each produced the expected ordinary close refusal and unchanged GET. The requested force override then failed with 400 force requires authorization. The provider owner confirms there is no authorized fixture. Require an explicitly authorized principal before assigning provider failure or success to the override. |
| T5 | Fixture limitation, V3 | The private Core list descriptor offers compare, missing and is-type. The matches probe returned 400 unsupported condition. Score successful substring selection only on a provider with that capability. Grade the refusal separately against the limits contract. |

For B1 the 32 additional single-field probes on Beads 4701d9cc separate
priority zero from pinned false. Create and edit each accepted priority 0,
description and a 255-character title. Both refused pinned true and false,
estimatedMinutes 0 and 1, owner, notes, sourceSystem, design, acceptanceCriteria,
specId, externalRef and dueAt. Creating in_progress succeeded and updating
to it failed. Each probe started with an independent Task ID. These
diagnostics do not increase the portable scenario count.

**M5 replacement check.** Rust private comparison plus a historical read
patch, SHA-256 `3211723c4906cf8b1e532c4ff2dfd38ea2fbc9176f8f0c6f1d6da1725a675856`,
passed the isolated case. After successful body and metadata edits the
head revision had changed. GET on the original revision exactly matched the
original whole representation, including all three computed properties.
This does not settle the mixed-time graph interpretation. Retest on the
integrated binary. No score change to the 289 cases.

## Scalar and queue retests

- **P8 · Rust.** On private 3211723c, three update probes newly failed.
  Merge title and owner or assignee length 256 or estimatedMinutes -1.
  Each gave 200 and persisted the sibling title. Require complete rollback
  as with the invalid status, priority and title controls. All 32 other
  additions passed.
- **B1 · Beads.** On 4701d9cc, 24 of the 35 additions failed, seven passed
  and four were inconclusive. Valid estimate, owner, status or Unicode
  title edit controls failed, so the associated negative cases earn no
  credit. Retest both writes and independent GETs after the adapter expands.
- **B5 · Beads.** On 581e5571, 255 ASCII title characters succeeded.
  255 copies of λ, 語 or 🙂 were refused. Shorter controls at 128, 86 and
  64 respectively succeeded. Require 255 characters to round trip on
  create and update and 256 to be refused without effects.
- **B6 · Beads.** On 581e5571 the five blocked cases for blocks,
  conditional-blocks, related, relates-to and tracks all failed on the two
  endpoint GETs. Source blockedBy and target dependents were missing.
  Require all computed fields on whole representations, including empty
  collections. The four queue Calls matched. The remaining seven cases
  passed. Confirm both Calls and endpoint views on a replacement.
- **M7 · Beads retest.** On 581e5571 a standalone Memory returned
  current naming policy/build, isSuperseded false and supersedes [] on GET
  before and after edits and on named remote list. No historical credit.

## Focused close and revision checks under the new Issue lock

BDP `58d2eee6` includes the done-state timestamp requirement. Do not
replace earlier grades. On disposable stores under the same Issue lock,
the following independent observations preceded the 342-case integration.

- Rust private `3211723c` supplied a timestamp for closed creation and an
  unblocked transition when omitted. It preserved an explicit timestamp.
  Direct blockers, open children and another claimant each prevented the
  generic close with and without a supplied timestamp. Both full endpoint
  GETs stayed unchanged on each refusal.
- Beads `581e5571` refused closed creation and free transitions in both
  forms. Blocker and open-child cases refused without mutation. With
  neither free transition available, these refusals cannot establish guard
  enforcement. No foreign-holder fixture was available.
- Beads `581e5571` advertised an unversioned scope. Sending a revision guard
  on update, delete preview and delete produced three bare 501 Problems
  with capability-not-supported and unchanged full GETs. No versioned credit.

The new corpus `f2f5adbfc7ddc7c621b1f1d216a77ac893264c796d53d684eb1b88c64987ad79`
adds five explicit close cases, ten Unicode boundaries and three unsupported
guard cases. A focused run on private Rust
`441b83e079cf3253ae485fc16b4de96c2e220d522ea1f7ee4f77015929beaa7e`
passed all five explicit close cases. Beads
`327cb55ca9ec574cac4be25211c8d1997bfceb28df6b04c66fc18425e802aea5`
repeated the three 501 results. The latter still refused the positive close
controls. Its two negative examples were inconclusive and the owner case
had no fixture. Both providers passed all eight three- and four-byte
title boundary cases. The two-byte negatives need their existing positive
controls in the same run before credit.

## Whole Issue reads

Use the [361-case comparison](README.md#361-case-engineering-comparison).
Keep the following observations independent of partial scenario scores.
The whole-read checker covers the GET response shape. It does not check
the adjacent write results or Memory.

| ID | Class and owner | Reproduction and closure test |
| --- | --- | --- |
| W1 | Implementation, both | On type-task step 2 require visible labels and comments arrays even when empty. Both were missing on every audited Issue GET. |
| W2 | Implementation, Rust | All 999 reads had a recorded commit time and omitted updatedAt. Require the same instant and check the filter separately (B2). |
| W3 | Spec question, Issue | Both providers omitted required createdBy. Beads also omitted updatedAt without a recorded time. Preserve these omissions. Determine behavior when evidence is unavailable without inventing an actor or time. |
| W4 | Implementation, Beads | type-epic step 2 also lacked totalChildren, closedChildren and closeable. Verify the empty Epic and a changed child set. |
| W5 | Implementation, Beads | In a separate Memory probe on 9fb51a2e, create an isolated Policy. Its whole GET must include inherited requiredBy and subrequirements. Both were missing. Verify both empty collections before and after an unrelated edit. |
| W6 | Conformance scope, V3 | Partial matches can miss W1–W4. Run the supplementary audit on the same capture. No success inference for selectors, element constraints or historical reads. |
| W7 | Implementation, Beads | Compare kind-blocks step 3 with step 4. The add result contained the stored dependency but omitted blockedBy and isBlocked even though GET returned the blocker and true. Require the resulting service-managed representation. |

For W7, all 207 successful same-ID write results immediately followed by
a current GET on Beads 9fb51a2e lacked blockedBy, blockedByCount, blocks,
children, dependents, isBlocked and ready. The GETs included all seven.
The observations covered 42 creates, 13 updates, 91 dependency additions
and 61 removals. Exclude historical replays and intervening changes from
current-state comparisons. In particular core-retry deliberately returns
an earlier outcome after a later edit.

## Replacement build findings

Retain the [separate selections](rc7-361.tsv). The spec remains the
oracle. A passing comparison cannot establish a field that both sides omit.

### Beads 67597b03 and 35bcddd6

The Beads adapter owner should replay each row on a fresh store. The last
five unexpected 404 reads on each build follow the four failed creates
below. They are not independent lookup defects.

| ID | Classification | Reproduction and required result |
| --- | --- | --- |
| B7 | Implementation | closed-blocks and closed-child step 6 both gave 503 temporarily-unavailable. Reject the generic close as a domain constraint. Preserve both full GETs including the attempted title change. State preservation already passes. |
| B8 | Implementation | scalar-edit-source step 2 refused a merge of sourceSystem to tracker with 400. Require successful edit and readback, paired with the passing create. |
| B9 | Implementation | special-sender, special-timer, special-event and special-molecule refuse their declared bodies on create with 400. Require the exact field round trips in the exported scenarios. Base type creation is insufficient. |
| W8 | Implementation | type-milestone step 2 lacks closeable. Require the computed boolean on the full GET. Preserve the independent passing Epic controls. |

B2 still reproduced on 67597b03. The same filtered list returned the
three expected IDs on 35bcddd6. W1, W4 and W7 passed their tested
comparisons. The first build emitted an empty createdBy on 691 whole
reads. Its replacement emitted the configured anonymous actor on all 691.
Neither is proof of authenticated attribution. In a separate 50-Issue
fixture on 35bcddd6 all 50 list rows matched GET, with 55 matching writes
including Memory create and edit. No native coexistence or history credit.

### PostgreSQL d9629977

- **P6 and B2** passed the original scenarios. W1 and W2 now pass. W3
  remains open on all 999 whole Issue reads, each missing createdBy.
  The Issue and provider owners need to settle missing evidence. Require
  a recorded source for attribution and never manufacture an identity.
- **P10** still affects advance-empty, advance-ordinary and sweep-preview.
  Require installed operations and the specified outcomes.
- **T4 and T5** retain raw failures. The three close cases require
  authorized force. list-substring step 4 requests matches using substring.
  The installed Core list advertises compare, is-type and missing only.
  Its refusal is consistent with this limit. Rerun on a profile advertising
  matches before grading support.
- **T6 · fixture.** The anonymous comment case lacked a configured actor.
  On a fresh store with a trusted test actor, creation, point GET, repeat
  projection and refusal of a different author with unchanged projection
  passed. This result cannot supply anonymous attribution or a default pass.

### #991 and #997

Beads 35bcddd6 matched 53 of 73 reviewed Common members and all 58
advertised point reads. PostgreSQL d9629977 matched 71 of 73 and all 87
point reads. Neither result verifies the installed Package maps, arbitrary
installation, migration, conflicting definitions or rollback.

**P11 · PostgreSQL implementation.** With the pinned Memory authority,
[the lookup regression](https://github.com/gastownhall/bdp/pull/1085)
on d9629977 treated unknown MemoryX as a nonmatch. List and query returned
empty success, count returned zero and a guarded update returned 412.
Require 400 invalid-parameter with unchanged GET. A known Constraint
nonmatch must keep the empty results and 412. Exact Memory must match.
All four cases passed on the isolated replacement
`5056de08d550bfceb46d5028fe2e6bdad061e81c790b8232f110825e915e9cb3`.
Only the focused comparison ran there. Beads 35bcddd6 passed both
Core cases. Stdlib query and count were uninstalled.

**T7 · conformance correction.** The original lookup probe demanded a bare
Problem for an unresolved but well-formed TypeRef. Model requires unique
resolution without specifying the dispatch phase. Preserve the original
captures. Regrading the same inputs accepts either a pre-dispatch Problem
or an execution fault with the correct status and code. Beads returned
Reply faults and the PostgreSQL replacement returned bare Problems.
Unknown argument names still require a bare Problem before dispatch.

## Beads 83fec9ee and PostgreSQL upgrade retests

**B7, B8, B9 and W8 passed on Beads 83fec9ee.** The default selection
retained 237 passes and gained closed-blocks, closed-child,
scalar-edit-source and four special-field creates. The Milestone whole
read included closeable. These checks make no claim about ephemeral
Message or Event storage, attribution of anonymous writes or untested
workflow operations. Keep the older grades in the [matrix](rc7-361.tsv).

**W5 passed on this Beads build.** Create a Policy named declared, then
merge an unrelated body change. Check the empty requiredBy and
subrequirements arrays on the result, immediate whole GET and Core list.
Create two Requirements named depends and child. Run memory/requires
with dependent depends and dependency declared, then memory/subrequirement
with `{"parent":{"id":"declared"},"child":{"id":"child"}}`. Repeat the Policy edit and reads.
The arrays contained only depends and child respectively. Compare entire
references, including scope and revision if present.

**W9 · Beads implementation, open on 83fec9ee.** Check the other endpoint
during the same sequence. Both Memory operations return a representation
of the changed Constraint on success. After each Call, before any other
write, GET the returned Requirement ID. The stored links were correct.
Both success bodies omitted current, isSuperseded, supersedes, requiredBy
and subrequirements. Each immediate GET included a self reference,
false and three empty arrays respectively. Require the full successful
representation to match the immediate GET in this isolated fixture.
These two findings are independent of the Policy inverse reads and the
Issue case totals.

**P12 · PostgreSQL implementation, focused fix verified.** With the same
combined authorities and a disposable versioned store, create memory/Policy
at exact ID `old` with `{"body":"test"}` and metadata `{"flag":false,"level":0}`.
Retain the first pin, merge `{"body":"after"}` and retain the second pin. Stop the original server and start the
candidate on the same database. Repeat after a second restart.

- Seed binary SHA-256 was
  `263afb09115634386d439061c1d4836da1144dc07dc7e203cd4a5f64a359a7c5`.
  It stored a legacy URI object without rev and the name memory/Policy.
- On the P11 replacement above, GET changed the authority to a scalar
  URI but kept memory/Policy. Explicit Policy lookup missed the row in
  list, query and count. Guarded delete preview returned 412.
- On `7450a02030eeb1bb95a78aaaa11edf52be0e2688de27f9744c9881a1030819b0`,
  both pins and the current GET used the exact scalar URI and relative
  name Policy. Both saved representations retained their other fields.
  Exact Policy and is-a Constraint and Memory each matched the one row
  and allowed preview. Exact Memory matched no rows and refused preview
  with 412. All previews preserved state.

This checks one unambiguous legacy mapping. Migration of other bindings,
rev-bearing objects, incompatible installation and rollback remain open.

### W9 retest on Beads c23b4938

Both original Requirement updates returned the five computed fields
and matched their immediate GETs in full. Empty and populated Policy
inverses still passed. On a second disposable store, compare each
successful result immediately with a whole GET of the changed record.
All six matched for requires, repeat requires, subrequirement, reference,
subject-to and supersede. Repeating requires preserved one dependency.
The governed Memory retained the earlier reference and its constraint
after supersession. The successor named the original Memory in supersedes.
This resolves W9 for these local endpoints on the
[replacement binary](README.md#core-edit-supplement). Foreign endpoint
support, migration and public installation remain separate.

### W10 queue representations on Beads c23b4938

Implementation defect assigned to the Beads adapter owner. Reproduce with
[`--queue-views`](../issue/README.md#check-issue-queue-views) on the
ffd5072a profile. In `view-short` step 7 all three IDs match, but the Issue
representations omit `body.ready` despite the preceding GETs. In
`view-inherited` step 11 both the direct and inherited blocked rows omit
`body.isBlocked`. Require the computed booleans on every applicable row
and preserve the exact membership, counts, refusals and unchanged GETs.

Both captures used the isolated pilot and reproduced byte-identical reports
with the public grader. Each executed 121 steps across seven scenarios,
without skips or inconclusive cases. Corpus SHA-256
`368601521b1161234519a0a22bd8dfcca3e6f712aee9b46ee103a873bab52461`.
These results are separate from the 361-case matrix.

| Build | Passed | Failed | Report SHA-256 |
| --- | ---: | ---: | --- |
| Beads c23b4938 | 1 | 6 | `bfde4740db671dfa014f8950258eeb803541512f183731e233b823058b169fc5` |
| PostgreSQL d9629977 | 7 | 0 | `40278cdb614b3f229ef0aedeb93783aea939ffebb080d422d543bd5cea982e34` |

Only `view-missing-empty` passed on Beads. Separately comparing sorted IDs
including multiplicity found exact membership on all 32 successful list
Calls per provider. Beads omitted the field in 29 of 29 ready rows and
8 of 8 blocked rows. PostgreSQL included it in all 37.
