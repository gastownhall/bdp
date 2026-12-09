# Oracle diff — generated-v0 vs the hand-written `induced-v0/`

Done-criterion 4 of the brief: diff the mechanical induction against the independent
hand-written oracle (`../induced-v0/`, authored 2026-12-05), and give **every**
difference a disposition — a translator bug, a known gap in the hand set, or a
deliberate difference. The hand set was **not** edited to shrink the diff (that would
destroy it as an oracle).

Method: compare the two derivations at the level they can be compared — the set of
operations and the set of named types (the oracle is hand-authored per-area and
idealized; the induction is one flat mechanical file, so a byte diff is not
meaningful). Both derive the same 46-operation / 101-schema spec.

**Result: zero translator bugs.** Every difference is one of the four classes below.

## 1. Operations the induction has and the oracle lacks — KNOWN HAND-SET GAP (5)

`advanceMolecule`, `batchGetIssues`, `heartbeatIssue`, `listBlockedIssues`,
`reclaimIssues`.

The brief names exactly these as gaps in the hand set. The induction carries all 46
`operationId`s (done-criterion 2); the oracle carries 41. Disposition: **known gap in
the hand set**, expected, left as-is.

Their component types appear in the induction and not the oracle, for the same reason
(13 types): `AdvanceMoleculeRequest`, `AdvanceMoleculeResponse`, `BatchGetIssue`,
`BatchGetIssuesRequest`, `BatchGetIssuesResult`, `HeartbeatIssueRequest`,
`HeartbeatIssueResponse`, `ReclaimIssuesRequest`, `ReclaimIssuesResult`,
`ReclaimedLease`, `BlockedIssue`, `BlockedPage`, `Blocker`.

## 2. Memory operations — DELIBERATE (oracle rename) (4)

| spec `operationId` (induction) | oracle name |
|---|---|
| `forgetMemory` | `forget` |
| `getMemory` | `recall` |
| `rememberMemory` | `remember` |
| `listMemories` | `memories` |

The brief states the hand set "renames the four memory operations." The induction uses
the spec `operationId` **verbatim** (the brief's rule: *names come from the spec; a
choice the spec doesn't make is never filled in by taste*). The oracle applies an
editorial rename toward a CLI-shaped vocabulary. Disposition: **deliberate** — the
induction is correct by the no-editorial-judgement rule; the rename is the oracle's
idealization. (Same four as operations in §1's count, not additional ops.)

## 3. Request-body types the induction has and the oracle inlines — DELIBERATE (4)

`AddCommentRequest`, `AddDependenciesRequest`, `RememberRequest`,
`RemoveDependencyRequest`.

The brief requires **one type per component schema**; these are named component
schemas, so the induction emits them. The oracle instead inlines those bodies as the
operation's parameter list (e.g. `fn addComment(id, author, text)` rather than
`fn addComment(id, body: AddCommentRequest)`). Disposition: **deliberate** — both are
faithful; the induction follows the per-schema rule, the oracle chose flattened
signatures.

## 4. Types the oracle has and the induction lacks — DELIBERATE (idealized newtypes) (9)

`Actor`, `CommentRef`, `Dep`, `EventStream`, `IssueId`, `MemoryKey`, `Revision`,
`Seq`, `SettingKey`.

These are the oracle's hand-authored **idealized** types: refinement newtypes over a
primitive (`IssueId`, `Actor`, `Seq`, `Revision`, `SettingKey`, `MemoryKey`) and
structural enrichments (`CommentRef`, `Dep`, `EventStream`). The spec expresses these
positions with bare primitives (`id: string`, `seq: integer`), and the mechanical
induction is **flat** — it reconstructs only the OpenAPI-observable surface and does
not invent refinement chains or `is`-hierarchies (see `../../design-note.md`'s
recoverable-vs-lost ledger). Disposition: **deliberate** — this is exactly the
induced→enhance→idealize gap the method anticipates; closing it is the enhancement
stage, not a translator fix.

## 5. Primitive spelling — SPELLING, modulo attribute spelling

The oracle writes `boolean` and `int`; the induction writes `bool` and `integer` (the
spellings the forward `lumen-to-jsonschema` lowers). Both denote the same JSON Schema
type. Disposition: **spelling difference**, explicitly within the brief's "modulo
attribute spelling" allowance.

## Cross-check verdict

On the 41 operations and the shared types both derivations carry, they agree on
existence and structure (modulo the oracle's idealization in §4 and spelling in §5).
The two independent derivations of the same spec **corroborate** each other; the
induction additionally covers the 5 operations and 13 types the hand set has not yet
reached. No difference indicates a defect in the mechanical translator.
