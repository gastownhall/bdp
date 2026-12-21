# Issue conformance for the RC7 draft

This is a black-box suite for [Issue](../../../specs/src/packages/issue/rc7/issue.lumen.md)
and its [operations](../../../specs/src/packages/issue/rc7/operations.lumen.md).
The suite targets the nested owner-value package at `0.1.0-draft.1`. Its
expectations are independent of Beads. Native product tests supply coverage ideas.
No Proposed operations, installed provider or product checkout are needed in CI.

The [current combined draft](../COMBINED.md) has 21 Issue operations.
The original 25-path corpus below remains a historical replay. Four
operations moved to other owners and one read changed name. Use the
matching checkout for older live providers and captures. Do not submit
old requests against the new members or transfer their grades. The
opt-in candidate admission check uses the current combined identity index.

## Export the RC7 candidate 0 selection

From the BDP root, use Python 3.11 with the [V3 dependencies](../README.md).

```sh
python3 conformance/v3/issue/candidate_cases.py > candidate-cases.json
python3 conformance/v3/issue/candidate_cases.py --inputs > candidate-inputs.json
```

Both exports verify the reviewed sources, installed member definitions and
case digests offline. The first includes expectations. The second strips
them for independent execution. Neither command contacts a provider.

The five arrays under `suites` contain 417 distinct scenarios across
default (351), binding (12), dependency inputs (35), Core edits (12) and
queue views (7). Of those, 407 retain the original requests. Nine use
`issue/listBlockingDependencies` and one calls `annotation/comment` with
`target`. Case IDs stay stable. The historical runner below remains unchanged.

`separateProduct` maps the other 13 historical IDs to Beads Common paths
for routing only. Ten cover metadata comparison, two cover advancement
and one covers sweep preview. They require a separate product installation
and have no execution verdict here.

## Run one candidate 0 suite on disposable PostgreSQL

Use Python 3.11 with the V3 dependencies, PostgreSQL 17 tools on PATH and a
trusted local RC7 executable in `BDP_BINARY`. Run from the repository root.
The opt-in runner creates a temporary cluster and writes only to fresh
databases. It accepts no remote URL. Choose a new capture filename.

```sh
python3.11 conformance/v3/issue/candidate_pg.py --suite views --pg "$BDP_BINARY" --save views.json
python3.11 conformance/v3/issue/candidate_pg.py --suite views --grade views.json
```

Select `default`, `binding`, `dep`, `edit` and `views` separately to cover
the 417-case inventory. The four `lookup` controls are additional.
Check the reported skips, including clock, service-default and unversioned
fixtures, before interpreting any passing count. The CLI exits nonzero
for failed or inconclusive cases, contract gaps or invalid evidence.

Under Protocol [call-stream-retry](../../../specs/src/protocol.lumen.md#s5-8),
an unsupported caller key can produce a legitimate 501 before dispatch.
The `candidate-0-safe-reads-v1` profile checks discovery and exact member
GETs on each store before writes. It omits automatic keys only for reviewed
reads with explicit `safe: true` and absent or false `idempotency`.
Explicit scenario keys and writes stay keyed, including parallel attempts.
It never retries a refusal without a key. The capture records the provider
digest, discovery, suite, source hashes and per-case key plan in Call order
(including each parallel branch). Replay checks those decisions against
the saved descriptors without contacting a service. Keep results separate
from the historical keyed profile and the 13 product routes.

## Run from the BDP root with Python 3.11

```sh
python3 conformance/v3/ci.py issue
python3 conformance/v3/issue/run.py
python3 conformance/v3/issue/run.py --export > issue-cases.json
python3 conformance/v3/issue/run.py --inputs > issue-inputs.json
```

The offline controls exercise the grader and check that all twelve Issue requirement
IDs, 19 dependency kinds and 25 Issue operation paths are represented.
The inventory checks seven source digests (Protocol, Issue, its operations,
Annotation, Core, wire and Stdlib), named arguments and required
parameters against the pinned signatures. It doesn't perform full Lumen type
checking. A changed specification requires review before changing the lock.
The 361 scenarios have 2,779 requests including Core setup, GET readbacks
and both sides of each race. These counts describe authored coverage.

## Run the three graph cases on disposable Beads

Use the [disposable setup](#run-the-beads-subset-on-disposable-stores) below.
The default Beads run still skips these cases. To opt in, run both commands
from the BDP root with a new capture path.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --graph --bd "$BD_BINARY" --save "$scratch/graph.json"
python3.11 conformance/v3/issue/run.py --graph --grade "$scratch/graph.json"
```

Before creating Tasks, the runner resolves Stdlib graph, Core create and
Issue addDependency by authority and member name. It checks the local IDs,
Model Operation identities and complete descriptor GETs against discovery.
Replay repeats those checks from the capture. No fixed catalog size is needed.

Expect `graph-all`, `graph-parent` and `graph-reverse` to pass and 358 other
cases to be explicitly excluded. Exit 2 denotes partial coverage. If an
operation is missing, inspect the three skip reasons for the unavailable
paths. No fixture writes run in that case. Conflicting discovery, unequal
GETs and failed scenarios exit 1. The three cases compare depth, endpoints,
occurrence pointers, declared paths and stable reads. For example,
`/dependencies/0/target` has type `dependencies/target` even when the
dependency kind is `blocks`. These requests omit selectors, so nodes must
omit `representation` entirely. They do not qualify selector support.

## Check Label retirement and re-add on a versioned store

This separate [Annotation](../../../specs/src/packages/annotation/rc7/annotation.lumen.md)
check covers the single-writer behavior in `label-key-upsert`,
`label-remove-absent` and `label-new-application`. Use the PostgreSQL
prerequisites below with the reviewed combined authorities, one visible
binding each for Core create and Annotation addLabels and removeLabels,
and permission to create a Task. The runner provisions a disposable store
and resolves operation IDs from discovery. Use a fresh capture path.
The capture includes the complete operation inventory and all test responses.

```sh
V3_CORE_PROFILE=named python3.11 conformance/v3/issue/label_lifecycle.py --pg "$BDP" --save labels.json
python3.11 conformance/v3/issue/label_lifecycle.py --grade labels.json
```

Both runs must exit zero. Expect four applications, two live and two
retired with readable historic pins. The runner exercises `area/cli`
and the literal name `area%2Fcli` on one Task. Each repeat add must
return the existing application, each repeat removal must return an
empty list, and the Task revision must stay fixed as its labels change.
Offline grading checks the recorded requests in order, including the
old pinned reads. Independently verify the provider digest before using
a capture as evidence.

The check requires retained history. It gives no credit for concurrent
writers, visibility across callers, import, the change feed or computed
fields on historical Task reads. It leaves the main matrix unchanged.

### Unversioned Beads with reusable IDs

Use the [disposable Beads setup](#run-the-beads-subset-on-disposable-stores)
below with the same three operations installed. The runner checks that the
scope advertises unversioned storage and reusable IDs before creating a Task.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/label_lifecycle.py --bd "$BD_BINARY" --save "$scratch/labels.json"
python3.11 conformance/v3/issue/label_lifecycle.py --grade "$scratch/labels.json"
```

The separate `label-lifecycle-reusable-v1` profile expects 404 for a
removed application. Even on this store, re-adding a label must allocate
a fresh ID. Expect four applications, two live and `retained: null`.
There is no pin or revision evidence in this profile. The grader rejects
swapping the two capture formats.

## Check candidate 0 POST query controls

This opt-in suite **creates, updates and deletes Tasks**. Use a fresh
disposable store launched by the runner. Supply a local executable only.
Install the [service requirements](../service/requirements.txt) first.
For Beads use a candidate 0 built-in bundle or set both Issue snapshot
variables below to the reviewed combined directory and its manifest digest.
Each capture requires a new file.

```sh
python3.11 -B conformance/v3/issue/candidate_admission.py --export
python3.11 -B conformance/v3/issue/candidate_admission.py --pg "$BDP" --save pg-c0.json
python3.11 -B conformance/v3/issue/candidate_admission.py --bd "$BD" --save bd-c0.json
python3.11 -B conformance/v3/issue/candidate_admission.py --grade pg-c0.json
python3.11 -B conformance/v3/issue/candidate_admission.py --grade bd-c0.json
```

Discovery requires the exact Protocol version `0.2.3-rc.7.0`, an absolute
`links.serviceMeta` at this mount and a direct JSON Capabilities record.
The runner reads fixed paths on its own loopback server. A version mismatch
stops before capabilities discovery. The preflight checks the three atomic
Core writes against the [reviewed authorities](../COMBINED.md), inventory
and point GETs. It assumes an installed Issue Task fixture. Replay verifies
the same discovery and inputs without contacting a service.

Each write gets one plain success control and five refusal cases. Protocol
`browser-format` and `page-transfer` require bare 400 for POST `format=json`
and for `pageSize` on these scalar writes, including zero and repeated
sizes. A text/plain body with pageSize must get bare 415 first. Check the
whole target after each attempt and the prior live pin where available.
A refusal never triggers a second write. These cases give no credit for
positive page delivery, full installation or the separate historical suite.

## Check candidate 0 typed upserts

This opt-in suite **creates, updates and retires synthetic Tasks and Memories**
on fresh disposable stores. Supply a local executable only. Install the
[service dependencies](../service/requirements.txt). Use PostgreSQL 17 tools
or Dolt on PATH as appropriate. From the repository root run the command for
your provider and use a new capture file.

```sh
check=conformance/v3/issue/candidate_upsert.py
python3.11 -B "$check" --export
python3.11 -B "$check" --pg "$BDP" --save pg-upsert.json
V3_ISSUE_SNAPSHOT="$PWD/specs/generated/combined" \
V3_ISSUE_SHA256="$(shasum -a 256 specs/generated/combined/manifest.json | cut -d' ' -f1)" \
python3.11 -B "$check" --bd "$BD" --save bd-upsert.json
python3.11 -B "$check" --grade pg-upsert.json
python3.11 -B "$check" --grade bd-upsert.json
```

Beads requires directory snapshot support. Both adapters require the
candidate 0 bootstrap, types and operations inventories, the two fixture
types at their standard installed addresses, and verified Core write
descriptors and limits. Discovery failure stops before the first fixture
write. Replay requires the same evidence and checks every recorded request.
The PostgreSQL adapter supplies a fresh key per write. Both adapters assert
a fixture principal. This does not test authentication.

The 52 [Core upsert](../../../specs/src/packages/core/core.lumen.md#write-upsert)
cases cover live, missing and retired IDs. They compare successful receipts
with independent GETs, check refusals for state changes and send explicit
`dryRun: false` for fixture retirement. Reusable unversioned IDs require 404
after retirement. Permanent versioned IDs require 410, the original live
pin and a revival linked to its tombstone. Scores stay separate from the
default suites. This lane does not test concurrent writers or CLI defaults.

## Check Core write admission

This opt-in check **creates, edits and deletes Tasks** on disposable stores
only. Use the same executable setup as the Issue checks below. Never pass a
service URL. Run the command for your provider and save to a new file.

```sh
python3.11 -B conformance/v3/issue/write_admission.py --export
python3.11 -B conformance/v3/issue/write_admission.py --pg "$BDP" --save pg-admission.json
python3.11 -B conformance/v3/issue/write_admission.py --bd "$BD" --save bd-admission.json
python3.11 -B conformance/v3/issue/write_admission.py --grade pg-admission.json
python3.11 -B conformance/v3/issue/write_admission.py --grade bd-admission.json
```

The check requires all three atomic Core writes, exact Task creation and
either reusable unversioned IDs or permanent versioned IDs. It verifies
the installed operation identities, point reads and parameter names before
fixture writes and again on replay. Discovery conflicts stop the run.

For each operation, test ten media combinations under Protocol §3.2,
`call-format-selection` and Model `signature-transfer`. Missing or unsupported
request media takes precedence over an unacceptable response format.
Require bare 415 or 406 as applicable and unchanged whole reads, including
the earlier live revision on versioned stores. After an unchanged refusal,
submit the same body with valid JSON headers and verify the effect. A changed
target stops that case before a second write. The 30 cases run separately
from the default corpus. Inspect the report and exit status. Captures include
provider data and should stay private.

## Race two guarded deletes after preview

This opt-in case **creates, deletes and tries to recreate a Task**. Use
only the disposable executable setup below. Run from the repository root
with a new output file for each capture. Keep provider data private.

```sh
python3.11 -B conformance/v3/issue/cascade.py --export
python3.11 -B conformance/v3/issue/cascade.py --pg "$BDP" --save pg-cascade.json
python3.11 -B conformance/v3/issue/cascade.py --bd "$BD" --save bd-cascade.json
python3.11 -B conformance/v3/issue/cascade.py --grade pg-cascade.json
python3.11 -B conformance/v3/issue/cascade.py --grade bd-cascade.json
```

The case verifies installed operations and guard support before writing.
A missing operation or disabled guard skips this case (exit 2). Conflicting
discovery or a failed check exits nonzero. Replay repeats discovery checks
against the recorded inventory and point reads.

[Annotation retirement](../../../specs/src/packages/annotation/rc7/annotation.lumen.md#annotation-retirement)
defines the cascade. Preview the Task and one Label, refuse execution
without consent and verify both whole reads after each attempt. Add a
second Label. Two clients start deletes with explicit consent from the
same observed state. Require one winner, all three IDs once in any order
and no surviving applications. This checks observable effects. It cannot
prove transaction overlap and grants no Issue containment coverage.

* Permanent versioned IDs use the initial Task revision and distinct request
  keys. Verify each tombstone by its returned pin and refuse exact re-creation.
* Reusable unversioned IDs use a title precondition. Verify absence and
  re-create the Task with no old Labels. This provides no revision evidence.

The case runs separately from the default corpus and the reusable-ID suite.

## Check an Issue release after a handoff

This opt-in sequence **creates a Task and changes its claim**. Use the
disposable executable setup below with the reviewed combined snapshot and
a fresh output file. The fixture requires explicit principal assertions for
Alice and Bob. Reads use the same anonymous view throughout.

```sh
python3.11 -B conformance/v3/issue/release_guard.py --export
python3.11 -B conformance/v3/issue/release_guard.py --pg "$BDP" --save pg-release.json
python3.11 -B conformance/v3/issue/release_guard.py --bd "$BD" --save bd-release.json
python3.11 -B conformance/v3/issue/release_guard.py --grade pg-release.json
python3.11 -B conformance/v3/issue/release_guard.py --grade bd-release.json
```

Alice claims and releases the Task, then Bob claims it. Run all three
checks together on that same live Task under Issue `releaseIssue`,
`issue-claim-transitions` and Protocol `call-atomic-guard`.

| Caller | ifAssignee | Expected result |
|---|---|---|
| Alice | Bob | 409 declared failure `not-owner` |
| Bob | Alice | 412 Reply fault `precondition-failed` |
| Bob | Bob | 200 success with assignment and lease cleared |

Compare the complete GET with Bob's claimed snapshot after each refusal,
including the revision when present. Compare every success receipt with
the immediate GET. Stop before further writes if setup fails or a refusal
changes the snapshot. The fixture sends no idempotency keys and makes no
claim about authentication, force, expiry or the order of two failing checks.

Discovery verifies installed identities, point reads and parameter names
before writes and again on replay. Missing operations skip the sequence.
The command exits 0 on pass, 1 on failure and 2 on skip. Keep captures private.

## Check computed Issue guards with disposable stores

This opt-in profile creates 13 independent groups of three Tasks. One case
**attempts a real delete** under a false guard. Use the disposable executable
setup below with the reviewed combined snapshot. Neither adapter accepts a
running service URL.

```sh
python3.11 -B conformance/v3/issue/computed_guards.py --export
python3.11 -B conformance/v3/issue/computed_guards.py --pg "$BDP" --save pg-guards.json
python3.11 -B conformance/v3/issue/computed_guards.py --bd "$BD" --save bd-guards.json
python3.11 -B conformance/v3/issue/computed_guards.py --grade pg-guards.json
python3.11 -B conformance/v3/issue/computed_guards.py --grade bd-guards.json
```

Before setup and on replay, verify unique installed Core create, update,
delete and Issue addDependency identities, whole descriptor GET parity,
the named inputs used and the 0.2.3 guard limits. Missing operations and
explicitly disabled guards skip their dependent cases. Conflicting
discovery evidence stops the check. A missing precondition restriction
in a verified contract permits the guard.

Each Task under test has two open blockers. Check the Task identity,
direct blockers, count, blocked and ready values and both inverse edges
before the guarded request. Compare stored priority as a positive control.
Under Core `core-list-selection`, `write-atomic` and `write-preview`,
a matching computed predicate must permit the otherwise valid update
or preview. A wrong count or a test for a missing count must produce a
412 `precondition-failed` Reply fault. Every preview and refusal must
preserve all three complete GETs, including revisions when present.
These checks use the default workflow without a privileged actor.

Reports are separate from the default corpus and historical grades.
Exit 0 means every case passed, 1 indicates failure and 2 indicates
skips without failures. A setup failure cannot earn refusal credit.

## Check a qualified type against the installed Memory vocabulary

The [Model lookup rule](../../../specs/src/packages/model/model.lumen.md#type-lookup-resolve-shorthand-once)
requires one visible definition. Use the pinned combined profile and the
same disposable launch prerequisites as the Issue runs below. Confirm the
installed Memory and Constraint identities separately with
[the reviewed index](../qualification/README.md#check-current-discovery-without-the-compiler).
These four cases exercise lookup behavior only. They cannot qualify package
installation or authority migration.

```sh
python3.11 -B conformance/v3/issue/type_lookup.py --export
python3.11 -B conformance/v3/issue/type_lookup.py --pg "$BDP" --save pg-pairs.json
python3.11 -B conformance/v3/issue/type_lookup.py --bd "$BD" --save bd-pairs.json
python3.11 -B conformance/v3/issue/type_lookup.py --grade pg-pairs.json
```

Run independently. Each case seeds one Memory in a fresh store. Core list,
Stdlib query and count, and a Core update guard use the same pinned authority
with three relative names.

| Name | Read result | Guard result |
| --- | --- | --- |
| MemoryX, absent from this package | 400 invalid-parameter | 400 invalid-parameter |
| Constraint, known and inapplicable | Empty or zero | 412 precondition-failed |
| Memory, exact | One match | Successful edit |

The unresolved pair is a well-formed TypeRef. The report records its
envelope separately because resolution can fail before dispatch (bare
Problem) or during execution (Reply fault). Every unsuccessful edit and
every read must preserve the full GET. Exit 1 means a failed case.
Exit 2 reports a partial selection without failures, for example missing
Stdlib operations on the Beads adapter. The 361-case grade is independent.

### Check Issue reclaim lookup

Use `--reclaim` for a separate six-case corpus. The default Memory
commands above retain their original corpus and reports. Confirm Task
and Bug in the same reviewed installation before interpreting this run.

```sh
python3.11 -B conformance/v3/issue/type_lookup.py --reclaim --export
python3.11 -B conformance/v3/issue/type_lookup.py --reclaim --pg "$BDP" --save pg-reclaim.json
python3.11 -B conformance/v3/issue/type_lookup.py --reclaim --bd "$BD" --save bd-reclaim.json
python3.11 -B conformance/v3/issue/type_lookup.py --reclaim --grade pg-reclaim.json
```

Each case runs on a fresh disposable store, either empty or holding one
newly claimed Task. The held cases need Core create and Issue claim with
the fixture principal `urn:demo:alice`. The actor is asserted by the test.
Use leases long enough for three immediate reclaim requests and readbacks.

The [reclaim filter](../../../specs/src/packages/issue/rc7/operations.lumen.md#reclaimissues)
uses an exact type predicate directly, after an ID comparison that matches
nothing, or under `not`. In each context the same scalar Issue authority
must work for Task and Bug, returning empty arrays. TaskX must give
400 `invalid-parameter`. All three checks and their readbacks must pass
together. A uniform rejection fails the case even if the recorded
`unresolvedPair` status is 400. The report records the refusal envelope
without requiring a specific resolution phase.

The empty cases recheck absence of the fixture ID. The held cases compare
the entire Task after every request, including lease and any revision.
The suite does not exercise expiration, actual recovery, or authentication.

## Check Issue queue views

Run the seven scenarios on separate empty stores using the provider setup
below. Each live command creates a fresh fixture per scenario. Keep the
captures separate from the default suite and the older `--bd-queues` selection.

```sh
python3.11 -B conformance/v3/issue/run.py --queue-views --export
python3.11 -B conformance/v3/issue/run.py --queue-views --bd "$BD" --save bd-views.json
python3.11 -B conformance/v3/issue/run.py --queue-views --pg "$BDP" --save pg-views.json
python3.11 -B conformance/v3/issue/run.py --queue-views --grade bd-views.json
```

This fixed profile assumes a unique visible `Bug`, mounted at
`sys/packages/issue/Bug`, and no `BugX`. Verify these prerequisites in the
[installation inventory](../qualification/README.md) before interpreting
the results. The cases distinguish the short name from the descriptor ID,
check `Issue` ancestry and require refusal of unresolved filters even on
an empty store. They compare ready counts with unbounded membership,
combine assignment and type filters before limiting, distinguish inherited
blocking from direct annotations and recheck the queues after unlinking.
Returned Issue rows must include the expected `ready` or `isBlocked` value.
A missing set member can mean a matching ID with a missing computed field.
No claim about tie order, claim-next or arbitrary installation paths follows.

## Exercise Core edits on Issue resources

The separate `--core-edits` selection uses Issue Tasks as the common
writable type. Use the disposable provider prerequisites below, then run
each command independently.

```sh
python3.11 -B conformance/v3/issue/run.py --core-edits --export
python3.11 -B conformance/v3/issue/run.py --core-edits --bd "$BD" --save bd-edits.json
python3.11 -B conformance/v3/issue/run.py --core-edits --pg "$BDP" --save pg-edits.json
python3.11 -B conformance/v3/issue/run.py --core-edits --grade pg-edits.json
```

These 12 cases and 83 steps translate single-resource observations from
Beads BatchApply, LifecycleUpdate, ExpectedRevision and IssueOperations.
They check [Core write-edit](../../../specs/src/packages/core/core.lumen.md#write-edit-apply-independent-edits)
and [write-atomic](../../../specs/src/packages/core/core.lumen.md#write-atomic-commit-the-complete-operation-together).
They make no claim about native batch transactions, history tables or flags.

- Merge, replace and JSON Patch distinguish null, empty strings, numeric
  zero and omission. Read both the successful result and the stored record.
- A failed second patch operation on either the body or metadata must
  preserve the whole resource. Remove only the bad operation and require
  the combined edit to succeed.
- A false condition must refuse even a same-value edit. An absent target
  must return resource-not-found before a false condition is considered.
  Compare with an existing longer ID on update, preview and delete.
- Three versioned cases save real revisions, change the resource, and
  retry same-value edits. A stale revision wins over a false predicate.
  A valid no-op must preserve the current revision. The unversioned Beads
  adapter skips these cases and exits 2.

The result counts are independent of the main inventory. A passing
selection does not establish whole-provider conformance.

## Exercise dependency inputs and exact IDs

The independent `--dependency-inputs` selection has 35 scenarios and
374 steps. It uses the same disposable provider prerequisites below.
Each invocation starts a fresh store. The global cycle check runs first.
Subsequent scenarios have disjoint IDs.

```sh
python3.11 -B conformance/v3/issue/run.py --dependency-inputs --export
python3.11 -B conformance/v3/issue/run.py --dependency-inputs --bd "$BD" --save bd-deps.json
python3.11 -B conformance/v3/issue/run.py --dependency-inputs --pg "$BDP" --save pg-deps.json
python3.11 -B conformance/v3/issue/run.py --dependency-inputs --grade bd-deps.json
```

Thirty cases each change one argument on one of the seven
[dependency operations](../../../specs/src/packages/issue/rc7/operations.lumen.md#adddependency).
[Protocol call-input](../../../specs/src/protocol.lumen.md#call-input-bind-the-request)
requires a bare 400 invalid-parameter before dispatch. Compare both
endpoints before and after refusal and require the valid Call to succeed.
The Issue dependency type vocabulary is closed. An unknown spelling cannot
silently produce an empty list, even if a native workspace supports extra types.

The other five cases use existing IDs with a common prefix. A missing
source that is a strict prefix of a live Issue must fail with
resource-not-found and preserve the longer ID and target. Four reads
distinguish two live anchors with different outgoing targets and counts.
These translate parts of the Beads DependencyEditor, EdgeReader, GraphCounter,
Relations and TreeWalker contracts. The native multi-item transaction,
case-folding and whitespace behavior are outside this selection.

The 361-case suite and 15 binding cases retain their original digests.
Do not add these 35 results to those denominators.

## Exercise Issue argument binding separately

The optional `--bindings` corpus exercises Protocol
[call-input](../../../specs/src/protocol.lumen.md#call-input-bind-the-request)
against five [Issue signatures](../../../specs/src/packages/issue/rc7/operations.lumen.md).
It has its own digest, 15 cases and 96 steps. Existing captures keep their
original denominator. Use the disposable provider prerequisites below.

```sh
python3.11 -B conformance/v3/issue/run.py --bindings --export > bindings.json
python3.11 -B conformance/v3/issue/run.py --bindings --pg-extended "$BDP" --save pg-binding.json
python3.11 -B conformance/v3/issue/run.py --bindings --bd-queues "$BD" --save bd-binding.json
python3.11 -B conformance/v3/issue/run.py --bindings --grade bd-binding.json
```

Run each independently. PostgreSQL starts a fresh database per case. The
Beads queue profile selects only three ready-count cases on separate stores.
The other twelve are explicitly skipped in that selection. Exit 2 means incomplete coverage
when no case fails. A partial selection cannot qualify all five operations.

Each case requires a bare 400 invalid-parameter, unchanged full GET and a
successful invocation of the same operation. The controls catch blanket
rejection. A list limit or assignee cannot be carried over to ready-count.
Claim-next only accepts type. Release has no force parameter. For metadata
compare-and-set, a stored null is present and omission of the required
value cannot delete it. A subsequent swap expecting null must still work.
Treat a missing operation, setup error or failed positive control separately
when diagnosing a failing sequence.

## Exercise metadata compare-and-set on a dedicated Beads store

```sh
python3.11 -B conformance/v3/issue/run.py --bd-cas "$BD" --save bd-cas.json
python3.11 -B conformance/v3/issue/run.py --bindings --bd-cas "$BD" --save bd-cas-binding.json
```

Use the same disposable setup as the queue profile. Each command runs in
a fresh store. The first selects seven cases from the original inventory.
The second selects three missing-argument cases from the separate binding
supplement. Each case creates a distinct Task. Only exact-ID reads, setup
creates and metadata compare-and-set are selected. No clock control or
multiple principals are required. Missing operations remain skipped. The
partial profile exits 2 if all selected cases pass. Keep both reports
separate from the queue and default profiles.

## Compare write results with the next GET

```sh
python3.11 -B conformance/v3/issue/write_reads.py capture.json > write-report.json
```

Run independently of both other grades. This offline diagnostic compares
successful Core create and update, Issue dependency edits, metadata CAS and
selected workflow results with an immediately adjacent current GET by the
same caller on a quiet store. The fixture identifies the target, including
the expected claim-next winner. A wrong ID on both sides still fails.
Parallel steps, historical reads and replayed writes cannot establish this
comparison. Counts for different callers, replays and skipped cases describe
candidate pairs across the entire corpus. Refusals get no success credit.

Differences use JSON pointers relative to the returned representation.
Declared Issue sets ignore order and retain multiplicity. Other arrays keep
their order. Review differences in timing, visibility and encoding before
assigning defects. Matching omissions can pass this comparison and fail the
whole-read check below. Exit 1 reports differences, exit 2 reports empty or
interrupted comparisons without differences, and exit 0 covers checked pairs
only. The case and one-based step identify the write.

## Compare dependency source revisions with the observed owner

Run one command for the known revision model of a quiet disposable store.
The script checks that choice against captured capabilities when available.

```sh
python3.11 -B conformance/v3/issue/entry_pins.py pg.json --model versioned
python3.11 -B conformance/v3/issue/entry_pins.py bd.json --model unversioned
```

[Issue dependency reads](../../../specs/src/packages/issue/rc7/issue.lumen.md#issue-dependency-reads-preserve-direction-and-identity)
require each source to identify the observed owner. For each successful
edge list or blocking annotation expected by the fixture, check the entries
against the fixture first. Then compare the source revision with the same
caller's preceding current GET or immediate Core update result. Read-only
ready, ready-count and blocked calls preserve a GET observation. A write
between the GET and the read invalidates it. A missing owner observation
excludes the read from success counts. The checker still verifies revision
presence or omission for every entry and compares all available owner
revisions, regardless of response order. Unversioned
entries must omit the revision entirely. A response validator cannot
substitute for a stored revision.

The unit of success is an entry. Failures and exclusions count reads.
An expected empty list supplies no revision evidence. Exit 1 identifies a
failed read by case and one-based step. Exit 2 indicates missing coverage
or no entries checked. Exit 0 covers these comparisons only. Run the
ordinary scenario and whole-read checks separately. This audit does not
alter their results.

### Candidate 0 owner revisions

Use the opt-in audit with an unmodified [candidate PG capture](candidate_pg.py).
Choose the same suite used to record it, one of `default`, `dep` or `views`.

```sh
python3.11 -B conformance/v3/issue/entry_pins.py views.json --candidate views --model versioned
```

This checks the recorded PG discovery and key plan before comparing owners.
Candidate 0 audits `issue/dep/edges` and `issue/listBlockingDependencies`.
The latter can also intervene between a GET and a read by the same caller.
The historical command continues to use `issue/blocking-annotations`.

Other recorders may supply a revision-only JSON object. Include the
`issue-v1` fields `format`, `corpus` (the candidate suite digest), `specHashes`
(the combined index's sources), `providerSha256`, `observations` and `skipped`.
Include `suite`, `candidateIndex` (SHA-256 of the combined identities index),
`service` and `capabilities`. The last two are HTTP observations with
`status`, `media` and `body` from the service root and `-/capabilities`.
Use one provider and revision model throughout. Pass `--model unversioned`
for a store without revisions. This form checks owner evidence only.
It cannot establish the producer's key policy or qualify a provider.

## Check whole Issue reads from a saved capture

Scenario expectations often inspect only the fields touched by a particular
operation. Keep the original grade and run this additional check offline.

```sh
python3.11 -B conformance/v3/issue/run.py --grade capture.json > scenario-report.json
python3.11 -B conformance/v3/issue/whole_reads.py capture.json > read-report.json
```

Run the commands independently so a failing first grade cannot suppress the
second report. Both accept the unchanged JSON saved by the Issue runner.
The second checks current, unselected GETs of Issues created by exact ID in
the fixture. It checks the resource ID, the exact type and authority from
the [public index](../qualification/identities.json), required top-level
body fields and their JSON types, including inherited and rollup fields.
It compares updatedAt to committedAt when recorded, preserving fractional
precision. Missing required fields remain visible even when no trustworthy
actor or clock is available. The check never infers either from the caller.

Each error identifies a case, one-based step and field. Unexpected statuses
are reported separately from malformed successful reads. Exit 1 means at
least one status or representation failed. Exit 2 means no eligible reads
or an incomplete selection without an observed failure. Exit 0 applies
only to the selected reads. Check skippedCases, outsideProfile and
notReached before using results. A wrong source or capture pin invalidates
the run. This check does not grade selectors, historical reads, element
schemas, actor authenticity, complete package installation or Call replies.

## Closure, title length and revision support

The close cases supply a valid timestamp. Check a closed create and an
unblocked edit before testing a direct blocker, open child and foreign
claim. Require a timestamp in both the success and stored representation.
The stored value must agree with the response. A handler can set the
timestamp itself. Refusal checks reread both endpoints. A blanket refusal
of the unblocked edit renders the dependent negative results inconclusive.

Use 255 and 256 repetitions of characters that take two, three and four
UTF-8 bytes. Inspect create and edit independently. A rejected create
must leave the ID absent and a rejected edit must leave the prior
representation intact.

For a scope advertising unversioned storage, send a syntactically valid
revision token to update, delete preview and delete. Require a bare 501
`capability-not-supported` and identical readbacks. These are negative
controls for unsupported guards. The versioned cases always use an actual
revision from the same store.

## Single-field controls

The native lifecycle tests write many scalar fields together. The
[portable cases](harvest.py) isolate 19 edits and add ten create controls
to the existing creation coverage. In particular, priority 0, pinned
false and pinned true each have their own IDs and readbacks. The title,
owner and assignee boundaries include multi-byte Unicode. Six invalid
edits also attempt to change a valid sibling. A refusal must preserve
the entire pre-edit GET. A valid sibling control must pass before the
negative test can earn credit. Native-only fields and history assertions
remain outside the portable claim.

## Concurrent edits and transfer of ownership

Eight further cases exercise two edits against the same revision, two
competing claims, a previous holder attempting heartbeat, release and
claim after a transfer, and current versus stale writes following a claim.
The race requests start at a barrier on separate HTTP connections with
distinct keys. This creates contention without assuming server scheduling.
Both edits use the same observed revision. Check a single success, a typed
refusal, both edited fields and the winning revision on independent GET.
The claim race needs two distinct actors with the fixture identities
`urn:demo:alice` and `urn:demo:bob`. Check the lease and the actual winner.
For sequential claims, the receipt and any immediate current GET of the
same Issue must name the exact fixture principal. After Alice releases and
Bob claims, a refusal that preserves Alice as holder cannot pass.
Demo identity mapping supplies no authentication evidence.

## Harvest at BDP 24c63433

The [new cases](harvest.py) add 52 Issue scenarios and 19 independent
Core and Protocol scenarios. The original 210 scenarios and the membership
of the 57-case pilot are preserved. Use Git history for the earlier lock.

| Requirement or behavior | What can falsify it |
| --- | --- |
| issue-dependency-family | Each of the 19 concrete kinds shares a source with another edge. A retype must leave all three resources unchanged. Check exact filtered edges, list, count and survival of the sibling after removal. Reject both abstract kinds. |
| issue-dependency-lookup | A mixed scheduling cycle must fail. A directional Related return link succeeds. Remove the compact parent and the set entry by pair. |
| issue-scheduling-cycle | Build a diamond with two paths to a shared leaf, add a predecessor, then reject a return edge on that same graph. Recheck all five owners. |
| issue-dependency-reads | Follow soft loops at three depths. Emit a shared target only at minimum distance. Check outgoing counts and read-only effects across all endpoints. |
| issue-blocked-by | Compare direct annotations and inherited blocking before and after closing a blocker, with a nonblocking sibling. |
| issue-parent-slot | Compare the depth-one node and pointer sets for all outgoing, parent-only and reverse parent graph reads. |
| issue-close-transition and issue-claim-transitions | Try bypassing the workflow through Core. Check refusal rollback, lease cleanup, heartbeat after release or close, reopening and a new claim. |
| issue-ready-view | An assigned open issue can count as ready even when claim-next has no candidate. Then add one eligible issue. |
| issue-retirement | Check refusal on linked preview and commit, including nonblocking edges and cascade requests. Relink between preview and commit, then unlink to retire. |
| Core and Protocol | Use ordinary notes for shallow merge, replace, ordered JSON Patch, metadata rollback, stale guards, upsert, filter and sort before limit, and keyed replay after another edit. |

Both live runners require `lsof` on PATH. They check ownership of each
loopback listener before handing the port to the driver. Missing ownership
evidence aborts setup. Stop with Ctrl-C or SIGTERM to unwind child contexts.

### Replay the harvest on PostgreSQL

Use the service dependencies below, PostgreSQL 17 tools on PATH and a
trusted RC7 Rust executable. The launcher creates a temporary Unix socket
cluster with TCP disabled and a loopback HTTP server. Run as a non-root user.

```sh
V3_CORE_PROFILE=named .venv-issue/bin/python conformance/v3/issue/run.py \
  --pg "$BDP_BINARY" --save pg-capture.json > pg-report.json
python3 conformance/v3/issue/run.py --grade pg-capture.json
```

The first case needs an empty inventory. Later cases use disjoint IDs in
the same store. The profile includes all 148 harvest cases and the same 57 dependency
scenarios used in Beads CI. The remaining 156 scenarios are explicitly
outside this profile. To check only those 57 HTTP results against the
original locked IDs, run the following command with the tested binary digest.
This check does not award CLI credit or replace the full report.

```sh
python3 conformance/v3/issue/checkpoint.py --http-only --capture pg-capture.json --sha256 "$BDP_SHA256"
```

The adapter sends demo principals as provenance. This exercises the demo
actor mapping and provides no authentication evidence. Each Call gets a
fresh key unless a case reuses its local `key` label. Match the saved logical
Reply on replay and read back the later state. This covers in-process retry
only. Captures retain the installed update descriptor for diagnosing drift.

### Extend the PostgreSQL run

Use the same environment as the PG profile above, with `createdb` also
on PATH. The extended profile runs the 205 base cases first. It then
uses a separate database for point reads and writes with disjoint fixture
IDs. Each additional list, readiness, global aggregate or sweep scenario
gets its own database, service and verified loopback listener. All 44
databases live inside one disposable socket-only cluster.

```sh
python3 conformance/v3/issue/run.py --pg-extended "$BDP_BINARY" \
  --save pg-extended.json > pg-report.json
python3 conformance/v3/issue/run.py --grade pg-extended.json
```

All 353 executed cases use the same fixture identity mapping. For example,
actor `alice` maps to `urn:demo:alice`. Arbitrary assigned strings in
filter fixtures remain literal data. The test for a pinned read uses the observed version
as the Protocol `revision` query parameter. Three clock cases, three unversioned refusals and two cases requiring
the absence of service defaults remain explicit skips.
A comment result shape alone gives no attribution or authorization credit.

## Run the Beads subset on disposable stores

Use a full BDP checkout, Dolt on PATH and a trusted executable built with
the builtin RC7 snapshot. The launcher creates private HOME, SQL, service
and client directories, binds both servers to loopback and removes them on
exit. It performs writes and accepts **no existing server URL**. Choose a
scratch directory outside the system temporary tree for Beads initialization.

```sh
python3 -m venv .venv-issue
.venv-issue/bin/python -m pip install -r conformance/v3/service/requirements.txt
scratch=$(mktemp -d "$HOME/issue-v3.XXXXXX")
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --bd "$BD_BINARY" --save "$scratch/capture.json" \
  > "$scratch/report.json" 2> "$scratch/launch.log"
python3 conformance/v3/issue/run.py --grade "$scratch/capture.json"
```

Set `BD_BINARY` to an absolute file path. The adapter uses a new demo workspace,
Core writes, generic snapshot `builtin:rc7` and mode `provision`. It checks
GET `/-/operations` for canonical installed IDs under `sys/packages/`.
When that inventory includes Core update and the suite includes upsert
cases, the adapter saves the point GET as `updateDescriptor`. Inspect
`contractGaps` for an unreadable descriptor or a missing `ifAbsent`
parameter. This read runs even when the store cannot host the generic
write fixture. It grants no execution credit for skipped guards. Older
captures without this GET cannot establish signature support.

For an external engineering snapshot, export both `V3_ISSUE_SNAPSHOT`
(the directory containing manifest.json) and `V3_ISSUE_SHA256` (the
manifest digest) before both runs. This enables the generic index on the
server. The paired and HTTP captures must agree on the snapshot.
Cases share one initially empty store with disjoint IDs. The three revision
refusal cases require an unversioned scope in GET sys/capabilities. Only the scheduling
cycle reads are global and expect no surviving scheduling cycles. Workflow
cases need isolated inventories and actor fixtures and are excluded by this
adapter even if advertised. The use of a barrier synchronizes two client
starts without proving server-side overlap. No retries are issued.

### Issue retirement on a reusable-ID store

Use the same Beads setup on a fresh disposable workspace. This opt-in
profile requires Core create and delete and Issue dependency add and remove.
Both launch and replay require GET `sys/capabilities` to report
`revisionModel: unversioned` and `idModel: reusable`. The live adapter checks
before the first write.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --reusable-retirement --bd "$BD_BINARY" \
  --save "$scratch/retirement.json" > "$scratch/retirement-report.json"
python3 conformance/v3/issue/run.py --reusable-retirement \
  --grade "$scratch/retirement.json"
```

The ten [Issue retirement](../../../specs/src/packages/issue/rc7/issue.lumen.md#issue-retirement-preserve-surviving-owners)
cases reuse the original IDs and requests. Linked refusals must preserve both
endpoints, even with cascade consent. After unlinking, successful previews
and commits must identify only the unpinned target. A final GET must return
404 on this profile. The [permanent-ID](../../../specs/src/protocol.lumen.md#s2-1)
cases retain 410 and their original corpus digest. Keep separate reports.
These checks do not exercise ID reuse after deletion or retained history.

### Queue reads on isolated Beads workspaces

Use the same executable, scratch directory and snapshot variables as above.
The following command creates a fresh disposable Dolt workspace and a
new service for each of 12 cases. It can take several minutes.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --bd-queues "$BD_BINARY" \
  --save "$scratch/queues.json" > "$scratch/queue-report.json"
```

This profile requires Core create and, for graph cases, dependency add.
It checks whole GETs and anonymous ready, ready-count, blocked and
blocking-annotations Calls. It compares the operation inventory and
snapshot digest across launches. Missing operations remain explicit skips.
Claim, force, clock and authorization tests stay out. The report shares
the full inventory with `--bd`. Never add their denominators.

### Issue workflows with explicit actors

Use the disposable Beads setup above with a service that accepts fixture
principals from Call provenance. Each Call asserts its step's exact
`urn:demo:alice` or `urn:demo:bob` identity, including both competing
claims. GETs remain anonymous. This checks workflow behavior under asserted
identities. It cannot establish authentication or trusted commit authorship.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --bd-workflows "$BD_BINARY" \
  --save "$scratch/workflows.json" > "$scratch/workflows-report.json"
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/run.py --bd-workflows "$BD_BINARY" --bindings \
  --save "$scratch/workflow-inputs.json" > "$scratch/workflow-inputs-report.json"
python3 conformance/v3/issue/run.py --grade "$scratch/workflows.json"
python3 conformance/v3/issue/run.py --bindings --grade "$scratch/workflow-inputs.json"
```

Run each command separately. Expect exit 2 on a partial pass. The first
selects 50 of 361 scenarios, including unclaim, defer, heartbeat after
lease termination, competing claims and close guards. The second selects
nine of 15 argument cases. Each scenario requires every operation it uses
in GET `/-/operations`. Missing Calls skip the entire scenario before
setup. Changed operation inventories or snapshot digests invalidate a run.

The 36 local cases use disjoint IDs in one new workspace. Each of the
14 other cases and each argument probe gets its own empty workspace.
Allow several minutes for provisioning. `closed-free` repeats a default
positive control needed to interpret `closed-owner`. Count it once when
combining passing IDs across profiles on the same build and snapshot.

Keep the anonymous queue and metadata selections separate. Authorized
force-close, clock changes, revision and keyed replay fixtures stay out.
The invalid `force` argument to unclaim is a refusal probe. The claim race
synchronizes client starts and cannot prove server overlap.

### Interpreting reports

A report exits 1 for failed expectations, 2 for incomplete coverage alone
and 0 for a complete pass. Invalid input or setup also exits nonzero.
Captures are exclusive-create files. Keep captures and logs local.
`passedCases` gives individual results. A passing path means at least one
passing scenario used it. Missing operations, unsupported fixture
requirements and failing valid controls never contribute passing cases.

## Replay another implementation

Give the adapter only the `--inputs` document. Run each scenario on a fresh
disposable fixture. Use an empty visible inventory, the default workflow
and the named local principals with permission for each requested action.
Use a controlled clock between 2000 and 2099. Use a versioned fixture when
requested. Only run `no-service-defaults` when the provider has no creation
defaults. The two omitted fields can otherwise be populated at creation.

* Send each `op` via the installed path with the given named arguments.
  For `get` read the resource directly. Preserve array order and JSON types.
  Use the authenticated `actor` for workflow steps. Never infer identity
  from caller metadata. Use one stable principal for the anonymous graph profile.
* Save the GET representation under `save`. Substitute `{"$rev":"label"}`
  with that representation's actual `id.rev`. A `revision` label selects a
  pinned GET. A clock instruction advances within the lease or beyond expiry
  before the indicated request. Run `parallel` requests concurrently and
  retain responses in input order.
* Copy `format`, `specHashes` and `corpus` to the capture. Include
  `providerSha256` if known. Map each case ID exactly once in either
  `observations` to an ordered array of responses or `skipped` to a nonempty
  array of reasons. Each response is an object with integer `status`, base
  media type `media` and parsed JSON `body`. Parallel responses are one
  nested array. Replay with `run.py --grade capture.json`. The grader trusts
  the adapter for fixture, request and timing evidence.
* Objects match the specified fields. Lists are ordered unless marked as
  sets or breadth-first layers. A saved unchanged read compares the entire
  representation including metadata. Named domain failures are distinct
  from faults and bare Problems. Unspecified validation refusals check
  rejection and state without imposing a particular error code. The
  dedicated Protocol suite owns detailed wire compliance.

## Product comparison

The [crosswalk](crosswalk.py) is indexed by one-based rows in the exact
Beads served corpus at `bbe457ac0e4d8b7bf998ef2ee963556ae6760cbd`.
The following optional check verifies its digest and prints every original
ID with one primary scenario or disposition.

```sh
python3 conformance/v3/issue/run.py --compare-beads \
  "$BEADS_ROOT/backend/http/corpus/testdata/corpus.yaml"
```

| Product rows | Interpretation |
| ---: | --- |
| 48 | A portable scenario exercises the central behavior |
| 65 | Partial overlap, such as one filter, one item of a batch or a related guard |
| 2 | Gaps for creation-time filtering and session cleanup |
| 41 | Outside Issue, including wisps, orchestration, other packages, SQL and administration |

This maps intent only. Multiple rows can share a scenario. It gives no
credit for CLI formatting, flag parsing, native routing or transport counts.
The denominator covers the served corpus alone. Additional cases draw on
the backend contract suites in `backend/conformance` and the claim, heartbeat,
metadata CAS and close-guard tests in `internal/httpapi`.

| Product family | Portable witnesses and differences |
| --- | --- |
| Lifecycle create and update | Subtypes, field boundaries, readonly fields, omitted inputs, atomic refusal, guards, parent edits and filters |
| Dependency editor and tree walker | Direction, all kinds, repeats, thread and metadata preservation, conflicting pairs, diamond depth, mixed cycles and opposing writes. The package rejects foreign targets, unknown kinds and absent removals even where a native test allows them. |
| Blocked lister, blocking annotator and ready counter | Direct versus inherited blockers, child gates, deferred parent, filters and count agreement. Empty claim-next expects the declared none-ready failure. |
| Close and reopen | Force, ownership, blockers, children and readback. Repeated close expects already-closed even where native close is idempotent. |
| Claims, heartbeat and reclaim | Two principals, release, non-holder refusal, expiry and renewal |
| Metadata CAS | Absent, null, false, zero, empty string, arrays, objects and sibling preservation. The package requires a value. Key removal is a separate Core edit. |
| Sweep, comments, context, stats and advance | Preview or shape controls and negative paths. Positive molecule progression, imported cycles, authorization boundaries and full application output remain open. |

### Backend contract inventory

```sh
python3 conformance/v3/issue/run.py --compare-backend "$BEADS_ROOT"
```

Use Beads OSS `d021f43ba033056bf87a02768f85747f418f96b8`. The command
checks the [file set and exact contents](backend-sources.sha256) of all
51 `backend/conformance/*_contract.go` files. It reads these files without
executing Go. Separately it checks the [761 names and routes](backend.tsv)
and [scenario links](backend-links.tsv). Changes inside a function, moves
between routes and swaps of otherwise valid scenario IDs require review.
Helpers outside those files are outside this check.

`comparison.portable.leads` maps 238 functions to 151 distinct scenarios
across five profiles. The other 523 functions remain in
`comparison.portable.unmapped`. The original `comparison.leads` and
`comparison.unmapped` fields retain their 89 and 672 entries respectively.
For example, `RunBlockingAnnotatorReportsTheInboundDirection` links to
`annotate-blocks` in the default export and `view-inherited` in the
`--queue-views` export. Use the profile name as a flag except for default.

```sh
python3 conformance/v3/issue/run.py --export
python3 conformance/v3/issue/run.py --queue-views --export
```

Each link identifies a related portable test. No link earns parity credit.
For example, the disjoint-column concurrency test
inspired race-disjoint. Its oracle is the Core write-atomic rule.
The Go close/reopen test keeps the holder. The Issue default workflow
clears the assignment on reopen, so lease-end-close checks the latter.
The Go tree walker rejects zero depth and excludes RelatesTo. Issue returns
the root at depth zero and traverses effective outgoing dependencies.
The native editor permits unlisted kinds and foreign repository targets.
Issue requires a concrete kind and a current local target. Native removal
of an absent pair succeeds. Issue requires resource-not-found. For all
19 kinds repeat the add with unchanged values, compare both whole GETs,
remove once, then require refusal and unchanged GETs on a fresh second
remove. The parent uses the compact slot without a payload.
The diamond setup uses individual Calls and makes no batch atomicity claim.

Every row has one primary review route. Read the Go function before
translating a lead. Extract public effects and refusals using the pinned BDP
contract. Leave any additional Go-only expectations in native CI. A route
is a first-pass classification by test intent, not a verdict or a count of
independent requirements. The linked functions include 203 Issue and 35 Core rows.

| Route | Functions | What to review |
| --- | ---: | --- |
| issue | 321 | Workflow, fields, filters, claims, dependencies, retirement and metadata |
| core | 62 | Exact identity, optimistic writes, atomic guards, revisions and readback |
| stdlib | 30 | Predicate, ordering and aggregation semantics |
| protocol | 28 | Change observation, import and historical visibility if advertised |
| annotation | 20 | Comment and label behavior under the installed package |
| memory | 20 | Named content and lookup. Avoid assuming native key derivation |
| batch | 49 | Multiple items or local references. No transaction promise from separate Calls |
| storage | 77 | Local history, counters, tables, journals and hooks |
| plane | 69 | Wisp or tier-specific behavior |
| workspace | 48 | Bootstrap, vocabulary, configuration and migration |
| api | 22 | Go request ownership and diagnostic text |
| native | 15 | Application features including templates and orchestration |

The last six groups stay in Beads tests unless a public contract supplies
an equivalent obligation. A cross-cutting case can still suggest portable
controls. For example, test atomic rejection of a single guarded write even
when a batch rollback guarantee has no public equivalent.

### Disposable compatibility checks at 24c63433

Corpus `53f2c33ddece6547150f14289a0ddd4dcbdc630ee62a7c8eca9e0fc0c5f5f3b3`.
The engineering providers predate the source lock. These runs cannot
establish matching package authorities or release qualification.

| Provider | Passed | Failed | Inconclusive | Outside profile or skipped |
| --- | ---: | ---: | ---: | ---: |
| Rust PostgreSQL a87575aea2 | 124 | 2 | 2 | 153 |
| Beads f549d38c8 | 142 | 29 | 2 | 108 |

Rust executable SHA-256
`9cd65ec21c130b92b5bef10e6dfe10dd6eea45cca2633990daffb58e38bc29f0`.
All 57 dependency pilot scenarios, 52 additional Issue scenarios and 15 of 19 Core and replay scenarios passed.
The installed Core update descriptor at authority revision `3cba332c`
omitted ifAbsent. Both valid uses got bare 400. Neither incompatible
argument refusal earns credit until a valid use passes.

Beads executable SHA-256
`89c83a55f26235ae88a544368dce8b3ba10203d92ea8483ae05efce55c678621`,
snapshot manifest SHA-256
`f27d1acf5151c07f20b980aaf010effaefd7ed94bd05bd03fd3f6c6f879d4d48`.
All 30 newly applicable dependency cases passed, as did the original
57-case dependency pilot and both five-case passes. Failures outside
the pilot include field and subtype refusals, updatedAt filtering and a
503 for an oversized title. The estimate and owner probes still lack
passing positive controls. No Issue workflow or retirement credit.

### First disposable Beads run

BDP source `4e5be574`, Beads source above, executable SHA-256
`b125c40cbf3400c9ea64475262c30236ad5418cf988a3a5cf164627db9c4b383`.
The snapshot installed the seven dependency operations. All 54 graph
scenarios and three extra dependency checks passed. Across 773 HTTP
observations, 112 scenarios passed, 29 failed, two were inconclusive and
67 were skipped. Four failed subtype-specific cases also failed the basic
create control for their type. This is a partial
implementation comparison. It does not establish release readiness.

Five subtype creates failed for Event, Gate, Message, Milestone and Molecule.
Other failures include unsupported fields, compound writes, status and
metadata edits, and filters. Filtering on computed updatedAt returned no
matches. A 255-character title succeeded. A 256-character title produced
HTTP 503 and no stored issue. Negative owner-length and estimate results
remain inconclusive because their valid controls failed. The other 18 Issue
operations still need a capable provider and fixture adapter.

## Paired HTTP and CLI pilot

With the same setup as the disposable run, execute five existing success
scenarios on two independently initialized stores.

```sh
TMPDIR="$scratch" V3_CORE_PROFILE=named .venv-issue/bin/python \
  conformance/v3/issue/paired.py --bd "$BD_BINARY"
```

Each scenario appears under both `http` and `cli` with an array of errors.
An empty array means that pass met its expectations. The first run at the
executable digest above passed all five in both modes. There were 49 steps
per pass covering all seven dependency operations and nine independent HTTP
readbacks in the CLI pass. This uses `bd package` and JSON output. It makes
no claim about native commands, other clients, exact wire routing, negative
paths or concurrency. See the [plan](../PLAN.md) for expansion.

## Milestone checkpoint

From the repository root, run `python3 conformance/v3/issue/checkpoint.py`
for the authored inventory. BDP CI prints this offline summary. The
[plan](../PLAN.md) gives the next handoff and exit criteria.

For the proposed Beads CI job, use the same disposable setup as above,
a fresh scratch directory per build and a trusted, pinned V3 checkout.
Keep the existing full HTTP report and its exit code. A failed expectation
in the broader corpus exits 1. The separate pilot checks exact named cases.

```sh
set -eu
export TMPDIR="$scratch" V3_CORE_PROFILE=named
python=.venv-issue/bin/python
suite=conformance/v3/issue
sha=$("$python" -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$BD_BINARY")
report_exit=0
"$python" "$suite/run.py" --bd "$BD_BINARY" --save "$scratch/capture.json" > "$scratch/full.json" || report_exit=$?
echo "Full Issue report exit $report_exit"
test -s "$scratch/full.json"
"$python" "$suite/paired.py" --bd "$BD_BINARY" > "$scratch/pair.json"
"$python" "$suite/checkpoint.py" --capture "$scratch/capture.json" --pair "$scratch/pair.json" --sha256 "$sha"
```

Use the reports from this job only. The checker verifies the corpus, binary
digest, HTTP observations and paired result membership. It trusts the paired
runner for its CLI evidence. Record both source commits in CI. Keep raw
captures private. Publish sanitized summaries even when a job fails.
