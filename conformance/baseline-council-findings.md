# BDP baseline review-council sweep — findings

A one-time, broad baseline audit of the BDP spec + conformance tree, run with a
three-model review council (Claude native + Codex + Gemini/agy reviewing the same
content in parallel, then synthesised). The point of a *baseline* sweep is to surface
accumulated spec debt that per-PR review — which only ever sees the diff — can never
catch.

- Surface, don't fix. The only writes from this sweep are filed `gastownhall/bdp`
  issues and this document. No spec or wire edits; fixes go through the governed path
  (spec + conformance coverage in one PR).
- Core WIRE is frozen at 0.2.3-rc1; wire-class findings are recorded against 0.2.4 / a
  ruling, not changed here.
- Classification per finding: `spec-clarity` / `inconsistency` / `coverage-gap` / `wire`.
- Owner-signed (the fleet shares one GitHub account — no "attested"/"reviewed-by"
  claims, no people named in anything public).

Base: `council/baseline-sweep` off `main` @ `6e3de3dd`.

---

## Slice 1 (calibration) — `core.lumen` delete / `rep` / `type` region

Scope read: `rep<T>` + kind markers (`Bead`/`Content`) + `PathString`/`Authority` +
`rel<F,T>` referential integrity (§186–365), and the write primitives
`create`/`put`/`patch`/`delete` + tombstone + RI disposition (§1099–1216), against
`specs/AGENTS.md`. This was the designated hot-spot (the live `rep.type`
PathString-vs-struct divergence, `rel` cascade, authoring-only RI disposition).

Council outcome: **high signal, low noise.** All three reviewers independently agreed
on the top 3; Codex and Gemini each surfaced *distinct* real gaps the other missed
(the non-correlated-witness value). The noise that did appear was traceable almost
entirely to one cause — see "Slicing lesson" below.

### Findings (deduped across the three reviewers)

Status key: **DUP** = already tracked; **NEW** = fileable; **DISCARD** = noise/not real;
**ARTIFACT** = false positive caused by the slicing method, not a real defect.

1. **RI structural/soft model contradicts base `delete`** — `inconsistency` + `coverage-gap`
   — §362 (`rel`) vs §1178/§1183 (`delete`). "A relationship never outlives a structural
   endpoint" (reads as base) vs "delete touches exactly one resource" + RI enforcement
   "advertised, not base"; `DeleteCaps`/`ScopeCapabilities` carry no cascade/restrict
   flag; no restriction status/code declared. **3-way agreement.**
   **DUP → #499** (itself from external review **#464 §2**). Do not re-file.

2. **Unversioned/reusable `delete` has no producible `RevResult.rev`** — `wire`
   — §1178 (tombstone revision "relaxes under `unversioned`") + §1741 ("`rev` absent
   everywhere" under unversioned) vs `delete -> Rev` / `RevResult = { rev: Rev }` (rev
   required) + ETag mirror + "returns the same tombstone `Rev`" on retry. A `reusable`
   (⇒ unversioned) scope keeps no tombstone, yet must return idempotent success. No
   defined success body/status/ETag for delete (nor the `-> pinned<any>` write returns)
   under unversioned/reusable. **3-way agreement.** **NEW.**

3. **`get<T> -> rep<T>` contradicts tombstone `rep<any>` (`body: null`)** — `wire` /
   `inconsistency` — §205 ("`get`'s effective return is `rep<T>` OR a tombstone
   `rep<any>`") vs §159–170 signature `-> rep<T>` + "returns a `rep<T>`". A typed
   validator rejects a tombstone body:null. Also: `selector` projection of a tombstone
   is undefined. **3-way agreement.** **NEW.**

4. **`create` refuses a "used and retired" id unconditionally, but `reusable` reuse
   succeeds** — `inconsistency` — §1102 ("An id … used and retired … is refused with
   `identity-taken`") vs §1745 (`reusable`: "a later `create` at that id succeeds").
   create→delete→create at one id has contradictory expected results under `reusable`;
   §1102 needs to be qualified by `idModel`. (Codex.) **NEW.**

5. **`isType` filter matches `type.id`, but `rep.type` is a flat `PathString`** —
   `inconsistency` — §1319/§1340 (`isType` "matches against the type-path (`type.id`)")
   vs §212 (`type: PathString`, a string with no `.id`). §1321 makes a filter on an
   absent sub-member a silent NO-MATCH, so `isType` is quietly unsatisfiable as written.
   This is the `rep.type` PathString-vs-struct residue surfacing *inside* core.lumen
   (not just spec-vs-impl). (Codex; corroborated by Gemini G9.) **NEW.**

6. **Authorization-hiding rule can't compose with `put`-creates and `reusable` `delete`**
   — `inconsistency` (security-adjacent) — §163 ("a resource outside the caller's
   authorization view is reported exactly as a missing one … on every operation"). `put`
   has no 404 (put creates), so a hidden resource treated as missing is created/overwritten
   or revealed via 409; `reusable` `delete` returns 200 on a missing id, so hiding means
   deleting-or-lying; a hidden *retired* resource is 410 vs 404 for missing. Needs an
   explicit per-op reconciliation. (Gemini G7.) **NEW.**

7. **`Content` resource write path is undefined** — `wire` / `spec-clarity` — §236
   (`Content` = raw bytes/text) + §254 (IANA authority) vs `create`/`put` scoped to
   "Bead", `authority?: PackageRef` (cannot name a registry/IANA), body only
   `application/json`/`WriteBody`; the in-spec `>DB?` note at §1122 is open; no bytes
   encoding, no `patch`-on-Content rule. (Gemini G3; the open `>DB?` acknowledges part.)
   **NEW** (resolve the open note + the deeper authority/encoding gap).

8. **`unique` relationship id derivation is not portable** — `spec-clarity` — §363:
   "`unique rel` … derives its id deterministically, so the same logical relationship
   resolves to one id in every replica", with no canonicalization: does endpoint `rev`
   participate? absent vs explicit local scope equal? does the concrete-type key include
   authority + authority rev? for `symmetric`, are A→B and B→A one key? No portable
   derivation; `symmetric`/`reflexive`/`acyclic` violation statuses undefined. Related to
   **#464 §3** (pack key) but distinct (cross-replica id determinism). (Codex #9 + Gemini
   G8.) **NEW** (cross-ref #464 §3).

9. **`Authority` "frozen at inception" vs patchable/floating authority** — `spec-clarity`
   — §253 ("the type a resource was born against is frozen at inception") vs §1156 (patch
   writes `/type`, `/authority`) + `Authority = ResourceRef` (rev optional) + §254
   ("caller-supplied … accepted as given"). Unclear: per-resource immutability vs
   per-revision binding; whether a floating/unknown supplied authority is accepted,
   rejected, or auto-pinned. (Codex #5 + Gemini G9.3.) **NEW.**

10. **`patch` read-only protection: ancestor/descendant effects + fault status undefined**
    — `spec-clarity` — §1156–1157 fault a path that *names* a protected member, but don't
    cover `replace` of `/body` that *contains* a `serviceManaged` property, moving an
    ancestor, or touching `/provenance/message`; and the fault's HTTP status/Problem code
    is not named (openapi lists [400,404,410,412,415] but doesn't pin which the read-only
    violation uses). Also no explicit `patch` no-op (empty/`test`-only) → 200/no-revision
    rule. (Codex #8 + Gemini G12.2.) **NEW.**

11. **Idempotent `create` replay window is unobservable** — `coverage-gap` — §1103
    (replay mandatory only "within a scope-defined replay window") + `CreateCaps` carries
    only an enablement bool, no minimum duration / observable expiry. No portable timed
    replay case can prove a duplicate fell inside the mandatory interval. (Codex #10.)
    **NEW.**

12. **Core writes carry no `provenance` caller inputs; "absent role" rule unprovable** —
    `coverage-gap` — §271–301: `writer-supplied` basis, `provenance.message`/`metadata`
    exist, but no `create`/`put`/`patch`/`delete` parameter carries them (patch forbids
    `/provenance`); "A service MUST NOT invent a principal to fill an absent role" has no
    observable witness. Either specify how these are supplied (or state only `import`
    does), and restate the MUST as an observable condition. (Gemini G10.) **NEW.**

13. **Per-resource `Ephemeral` `StorageClass` has no setter** — `coverage-gap` — §316–317
    ("a `Durable` scope MAY hold individual `Ephemeral` resources"; export excludes
    `Ephemeral`) vs no `storageClass` parameter on `create`/`put`, `patch` forbids
    `/storageClass`. A conformance suite cannot create an `Ephemeral` resource to verify
    export exclusion. Either add a setter or state it is server/type-determined (and how).
    (Gemini G11.) **NEW.**

#### Discarded / artifacts (recorded so they are not re-surfaced)

- **ARTIFACT — Gemini G4 (`WriteBody` shared-schema conflict) and G5.4 (`get` select vs
  include/omit/expand mapping):** resolved by `WriteBody` §1288 and `selector` §1256,
  which sit *outside* the 1099–1216 line-window given to the snapshot-only reviewer.
  §1288 already states create *refuses* id/provenance/createdAt/storageClass/retired and
  put *ignores* them (URL-authoritative id); §1256 already lowers `selector` to the four
  query params. These are the slicing method's false positives, not spec defects. (One
  residue is real and folded into finding 9's family: `rep` labels only `retired`
  SERVICE-MANAGED, leaving id/createdAt/provenance/storageClass's service-set status to
  be inferred from `patch`/`WriteBody` — a low-severity consistency nit, not filed.)
- **DISCARD — Gemini "413/414 missing from `delete`/`put` openapi":** intentional by
  design. Appendix D.9 / §2169: `request-too-large` (413) is CLIENT-REACTIVE, never
  origin-declared. Not a defect.
- **DISCARD — "`bodyFormSpill` has no carrier":** my own first-pass hypothesis, refuted —
  `ScopeCapabilities.bodyFormSpill` (§1730) and `Envelope`'s §1304 cite it. Fine.
- **Partially real — Gemini G5 (openapi annotations vs signatures):** mixed. REAL sub-parts:
  `create.openapi.success` omits a response `schema` (asymmetric with `put`);
  `patch.openapi.request` omits `schema = "JsonPatch"`; the optional spill POST routes are
  not openapi-annotated at all (outside the gate's derived surface). These are minor and
  are folded for the §2003 Appendix-D slice rather than filed from calibration.

### Slicing lesson (the tuning that matters before the wide sweep)

Line-range snapshots **break `[[core.lumen#X]]` cross-reference resolution**: a reviewer
given only lines 1099–1216 flags `WriteBody`, `selector`, `listCondition` references as
"under-specified" because their defining sections were cut out. Codex avoided most of
this because it had the file **on disk** and `sed`'d other ranges on its own (e.g. it
correctly read `listCondition` §1319 to land finding 5); Gemini, given only the snapshot,
could not. Also Gemini's headless harness auto-denies file-read tools, and `--print`
does not ingest stdin — so Gemini must be fed the material **in the prompt argument**.

**Fix for the wide sweep:** give the external reviewers the **whole relevant file**
(core.lumen is one 2287-line file; each pack is one file) and name the focus region,
rather than a line-window snapshot. This resolves cross-references and removes the
artifact class above, at the cost of a larger prompt (~120 KB for core.lumen, acceptable).

---

## Slice 2 — `core.lumen` (rest): reads, streams, discovery, problem, call

3-model council, whole-file to each reviewer (the calibration slicing fix). Raw:
`council-raw/core-rest-{codex,gemini}.md`. ~30 distinct findings; the sharpest:

Status key as Slice 1. Dedup targets: **#452** (op answers undeclared status), **#455**
(codes with no status home), **#451** (format honored nowhere), **#498** (ListCaps.sort
no carrier), **#454** (subject doesn't emit rep<T> envelope).

- **`call` declares no fault surface** — `wire`/`coverage-gap` — §927: `call.openapi.responses`
  = [200,201,202,409] with **no Problem/4xx** entries, yet §925 mandates pre-dispatch
  `Problem` faults (unresolvable op / malformed / unauthorized / idempotency-mismatch) and
  `CallCaps.async:false` requires 400. The gate's denominator (derived from these
  annotations) therefore has zero fault rows for `call`. **3-way (codex+gemini+native).**
  **NEW** (concrete instance beyond #452).
- **Open unions lower to a closed `oneOf`** — `wire`/`inconsistency` — §859/§306
  (`Outcome`, `IdentityBasis`) are declared-open ("a reader MUST tolerate an unrecognized
  arm"), but Appendix C lowers them to an enumerated `oneOf`; an unknown discriminator
  matches no arm, so the generated schema rejects exactly what the normative contract says
  readers must accept. (codex #19; gemini corroborates on `ChangeEvent` DU tag.) **NEW.**
- **`/sys/capabilities` shape: `## Capabilities` type vs the §3 discovery prose disagree**
  — `inconsistency` — the `## Capabilities` bead (`{core, scope, packs?:map}`) vs the §3
  prose block's `{scope, base, repModel, defaultType?, capabilities, packs[]}`; `base`,
  `defaultType`, and the `cli.*`/`edgeFlags` hints are named in prose but no type defines
  them. A client can't parse the top-level `/sys/capabilities` JSON without guessing which
  half is authoritative. (gemini Critical.) **NEW — verify the prose block is current, not
  a stale design sketch.**
- **`ResourcePage.items: [Resource]` rejects projected/ids-only items** — `wire` — a
  `selector`/`revisions` ids-only read returns items lacking `body`, which don't inhabit
  `Resource`; no projected-resource schema. (codex #14.) Related to **#454** but distinct
  (projection vs subject-envelope). **NEW.**
- **Channel `source`/`sink` require `null` push/pullSchema, but `BeadSchema` has no null
  arm** — `wire` — §564; optionality is omission, not JSON null. (codex #15.) **NEW.**
- **Streaming resume is unbuildable on `jsonl`** — `wire` — the one-`Cursor`-spans-all
  promise (§6) has no cursor carrier in `jsonl` (`Page.cursor` is page-only; SSE uses event
  ids). (codex #4; gemini #9.) **NEW.**
- **Limited `export` has no continuation cursor** — `wire` — `export` honors `limit`/`after`
  but no record carries a next-position cursor (`ExportBegin.cursor` is the changefeed cut);
  framing of a bounded prefix undefined. (codex #3.) **NEW.**
- **`Request.provenance`/`Request.async` wire-binding conflicts** — `inconsistency` —
  `Request.provenance: Provenance` requires server-only `inception`/`committedAt`/`basis`
  the caller "never" supplies (schema unsatisfiable); context fields sit in both the JSON
  body and the `BDP-*` headers "never in body" (Appendix C/D). (codex #6,#7,#8.) **NEW.**
- **`ProblemCode` homes** — `coverage-gap`/`wire` — `Alias.invalid-target` not in the closed
  register + no status; `push`/`cancel` declare 409 with no code; `capability-not-supported`
  (405) omitted from list/revisions/export/import/call/cancel annotations. (codex #9,#10;
  gemini.) Overlaps **#455/#452** — classify as **KNOWN-FAMILY**, extend those threads.
- **`ListCaps.sort` no wire carrier** — `coverage-gap` — **DUP → #498.** (codex #17;
  gemini #12.) 3-way confirmation of a known item.
- Several `spec-clarity` items (channel descriptor vs contents share `GET /{channel}`;
  `Retention` units/compaction key; `ImportStrategy.allowStale` ordering undefined;
  `snapshot<T>` has no type decl/lowering; request-context max advertised in D.5/E but no
  capability field — the last self-acknowledged at §2171). **NEW (hold for consolidation).**

## Slice 3 — `bdp.md` (narrative vs authoritative `core.lumen`)

The most **rotted** slice (expected: narrative drifts as the source evolves). All are
"authoritative source wins → fix `bdp.md`". Raw: `council-raw/bdpmd-gemini.md` (+ native).
These share one fix-owner/file/action, so they are ONE consolidated issue candidate:

- **§2–§3 predate the `rep<T>` envelope refactor** — `inconsistency`/rotted — §2 writes
  beads as `type X is Resource { fields }` and calls the body/envelope split "the firewall",
  but core.lumen uses `is Bead` and §196 states **"There is no firewall rule"**; §3 says
  "there is no separate representation type" and "`get` resolves a `ref<T>` to a `T`", but
  core.lumen has `rep<T>` as the envelope and `get -> rep<T>`. **NEW (native Claude; the
  externals only partially caught this).**
- **§4 "the relationship `type` is not part of the key"** contradicts core.lumen §363
  **"The natural key is (concrete `type`, `source`, `target`)"** — `inconsistency`. Clean,
  verifiable. (gemini #4 + native.) **NEW.** (Same theme as #464 §3, narrative side.)
- **§8/§12 "the id is never reused"** states the versioned/permanent model as universal,
  contradicting §1's own split and the `reusable` IdModel — `inconsistency`. (gemini #1 +
  native.) **NEW.**
- **§6 "a snapshot offers JSON and JSONL"** vs core.lumen `list`/`revisions` "page only;
  jsonl faults 400" (and §10's export-is-JSONL-only) — `inconsistency`. (gemini #6 +
  native.) **NEW.** (Related to #451.)
- **Broken cross-refs**: §40 links `#11-conformance` (it is §12); §363 cites "(§6)" for
  call/cause/transaction (they are §7) — trivially verifiable. (gemini #7.) **NEW.**
- **Shape duplication violating AGENTS.md** (bdp.md must not restate shapes): §2 restates
  Resource fields; `rev` vs `revision` drift; `Reply`/`Result` used interchangeably.
  (gemini #11.) **NEW.**
- Capability-floor conflict §11 vs §12 (`GET /` + `/bdp/openapi` in §11's floor, absent in
  §12); `purge` referenced in §4 but in no primitive list. (gemini #2.) **NEW.**

## Slice 4 — packs (`issue` / `stdlib` / `ops` / `memory`)

The **loosest** tier by design (GOVERNANCE.md: "the packs stay looser by design"). High
volume (~25 distinct). Raw: `council-raw/packs-{codex,gemini}.md`. These are candidates for
a **consolidated per-pack tracking issue** rather than ~25 discrete issues — flagged for the
granularity ruling. The structural ones:

- **`issue.lumen §2.A` lowers `query`/`count`/`get-many` to non-existent Core primitives**
  — `inconsistency` (pack-vs-core) — Core `list` is flat-conjunction only, has no `:count`,
  Core has no `batch`; these belong to `stdlib/*`. (gemini #2.) **NEW, Critical.**
- **`issue` vs `stdlib` disagree on `Label`/`Comment` vs `IssueLabel`/`IssueComment`** (field
  `issue` vs `target`) — `inconsistency` — `stdlib` normatively claims `issue` resolves
  against its `Annotation` types; `issue` declares its own. (gemini #3.) **NEW, Critical.**
- **`memory.lumen` owned-Link writes claim to revise `source` with no stored source field**
  — `inconsistency` (pack-vs-core revision rule) — contradicts "revision changes exactly
  when state changes"; Core `delete` has no `ifSourceRevision`. (gemini #1.) **NEW, Critical.**
- **Pack `Problem` codes have no HTTP status homes** — `wire` — `stdlib` (8–9 codes) and
  `ops` (`config-key-protected`, `read-only`, purge-non-terminal) declare no statuses.
  (gemini #4; codex.) **NEW** (pack-level analogue of #455).
- **`unique` rel key / lifecycle / lease / ownership under-specification** — lease TTLs,
  `status` transitions, `SubjectTo` ownership declaration mechanism, `Duration` wire form +
  inverted pack dependency, `Label` natural-key with no Core mechanism — `spec-clarity`/
  `coverage-gap`, pervasive. (gemini #5–14, #19–23; codex.) **NEW (consolidate).**
- Field-bound/pagination gaps across all four packs (title/body/status maxLength; unbounded
  list reads). (gemini #23.) Related to #464 §4 (title bound). **NEW (consolidate).**

## Slice 5 — conformance (gate + GOVERNANCE.md)

The **highest-value** slice for governance: it surfaces **coverage-PROOF** defects — gaps in
what a green gate actually proves — that per-PR diff review structurally cannot see (they are
not in any diff; they are in the gate's own epistemics). GOVERNANCE.md is strikingly honest
and self-documents several, so dedup against its admissions. Codex had disk access to
`lib.rs`/`gate.rs`/`server.rs` and **verified** the following at line level; Gemini reasoned
from the doc + the smaller modules. Raw: `council-raw/conf-{codex,gemini}.md`.

Status: **KNOWN-GOV** = GOVERNANCE.md self-admits; **NEW** = not admitted.

- **The ProblemCode "wire-home" check is tautological** — `coverage-gap` — `orphan_codes()`
  (lib.rs:1088) strips D.9 then searches the rest of the source for each code's text, but the
  authoritative `type ProblemCode` enum (core.lumen §876, outside D.9) contains every code —
  so each code is its own evidence. Removing every producing condition/op/status for a code
  still passes `every_problem_code_has_a_wire_home`. (codex #5, disk-verified.) **NEW —
  highest-value; a green check that proves nothing.**
- **Behavioural registrations pass with no execution/assertion check** — `coverage-gap` —
  behavioural evidence passes if nonempty and lacks `#`/`waiv` (lib.rs:2133); removing a
  behavioural case's `record(...)` leaves its obligation registered, green, including under
  strict. (codex #1, disk-verified.) **NEW.**
- **Waivers count toward "backlog zero"; weak waiver validation** — `coverage-gap` — strict
  readiness counts only `unregistered`; the 16 waivers count as registered; registering the
  remaining obligations as waived would reach zero backlog with no assertions. Waiver
  validation checks only for `#`, not a real issue id or a skipped test (lib.rs:603). (codex
  #4, disk-verified.) **NEW — directly bears on STRICT-flip readiness.**
- **Surface-bearing obligations checked for row-existence, not reachability/fit** —
  `coverage-gap` — `every_surface_bearing_registration_names_real_rows` verifies cited rows
  exist in `denominator()`, not that the trigger reaches the op or that the case tests *that*
  obligation. The `after`/`from` registration cites `list`/`revisions/400` though those
  params exist only on `pull`; codex confirms server.rs:489 reads `after`, hardcodes
  `from:None`, and **does not reject both** — the guarantee is violated by the subject and
  uncaught. (gemini #1; codex #2.) **KNOWN-GOV (§6 admits the after/from case) + NEW
  (generalized + subject-violation).**
- **HTTP handlers can answer undeclared statuses invisibly** — `wire` — the http-layer
  scanner parses only literal `problem_body(<status>,<code>)` calls, so refusals via
  `from_error`/`unadvertised()`/variable-status helpers are invisible; `501`/`500` are
  off-surface; no check validates emitted `(op,status)` against `denominator()`. The
  denominator has no 401/403/429, no patch/405. (gemini #3; codex #6.) Overlaps **#452/#455**;
  the literal-scanner blind spot is **NEW**.
- **`create/put/patch` 422 rows "covered" by a path that violates D.8's 422 rule** —
  `inconsistency` — the 3 rows are claimed solely by asserting (422, limit-exceeded) on
  advertised-false boolean flags, which D.8 says is not a shrink-to-fix 422; real
  limit-exceeded enforcement is untested while 48/51 counts them covered. (gemini #4.) **NEW
  — coverage theatre inflating the published number.**
- **GOVERNANCE.md §6 is itself stale** — `inconsistency` (doc-vs-code) — §6 describes a
  `pending <= 12` mechanism; the implemented gate uses an exact pending-set assertion
  (lib.rs). Gemini (doc-only) flagged `pending<=12` as a live hole; codex (disk) found it no
  longer exists — the real defect is the **doc is stale**. (codex #8; resolves gemini #2.)
  **NEW.** (Calibration note: disk-access reviewer corrected a doc-only over-read — same
  lesson as Slice-1 slicing.)
- **Reverse-grounding claim unimplemented** — `inconsistency` — Part I L31 says one ledger
  catches "a declared wire fault with no normative line"; §7 L159 admits #438 added
  `patch/400`+`delete/400` with no `/// normative:` lines and "the two are independent". No
  reverse check exists. (codex #7; gemini #9.) **NEW** (Part I vs Part II self-contradiction).
- Normative rules outside `/// normative:` (D.8 prose; unconcatenated continuation lines)
  escape extraction. (gemini #5.) **KNOWN-GOV (§7 admits the #438 case) + NEW (continuation).**

---

## Cross-cutting: dedup against the existing tracker

Already-filed issues the sweep re-derived (strong corroboration, do NOT re-file): **#499**
(RI cascade vs touches-one-resource), **#498** (ListCaps.sort no carrier), **#455** (codes
with no status home), **#452** (op answers undeclared status), **#451** (format honored
nowhere), **#454** (subject doesn't emit rep<T> envelope), **#464** (omnibus external review:
versioned+reusable, rel key, endpoint delete, title bound). Several conformance findings are
**self-acknowledged in GOVERNANCE.md** (after/from author-asserted evidence; #434's stale
registrations; params-blind drift gate). The council's *marginal* new yield sits in: the
tombstone/retirement/id-reuse cluster (Slice 1), the wire-surface gaps on `call`/open-unions/
streaming (Slice 2), the `bdp.md` rot (Slice 3), the pack pack-vs-core contradictions
(Slice 4), and — highest value — the **gate's own coverage-theatre** (Slice 5: tautological
wire-home check, behavioural-without-execution, waivers-toward-zero).

## Calibration verdict — is a per-PR review-council mandate worth its cost?

**Finding quality.** The sweep is decisively productive: ~60+ distinct real findings, high
signal, low noise. Three-model agreement made the hottest items high-confidence; cross-model
complementarity was real and matched the thesis — Gemini uniquely caught the Content-write
path and provenance-input gaps, **Codex (disk access)** uniquely verified the gate-code
theatre *and corrected Gemini's doc-only over-reads*, and native Claude caught the `rep<T>`/
firewall rot. Noise was low and traceable to two fixable causes: line-window snapshots that
cut `[[...]]` cross-refs (fixed mid-sweep by whole-file review), and doc-only reasoning that a
disk-access reviewer corrects.

**But the council is the wrong tool for most of what it found.** Two classes dominate:
1. *Debt already tracked or self-documented* — a large fraction re-derives #464/#499/#498/
   #455/#452/#451 or GOVERNANCE.md's own admissions. A per-PR council would re-pay to
   rediscover this every PR.
2. *Coverage-proof defects* (the gate's tautological checks, registration-without-execution,
   waivers-toward-zero) — these are **not in any diff**, so per-PR diff review *structurally
   cannot* see them. They need exactly what was just run: a **one-time baseline sweep** plus
   **gate-code hardening**, not a per-PR gate.

**Recommendation (for the governance decision).**
- Do **not** mandate a per-PR review-council on every PR. Its per-PR yield would be largely
  redundant with the already-adopted interlock (spec+coverage in one PR), the independent
  conformance-author requirement, and the spec-author audit.
- **Do** run the council *selectively*, triggered only on PRs that touch `/// normative:`
  lines or `problem = [...]` arrays — the reading-ambiguity surface the surface-keyed gate
  *admits* it cannot see (GOVERNANCE.md Part I). That is a small fraction of PRs and is where
  a non-correlated multi-model read earns its cost.
- **Highest ROI is not the council at all**: fix the gate's own epistemics so a green run
  means something — make the problem-code wire-home check non-tautological (bind code →
  producing op/status/case), bind behavioural registrations to an executed asserting case,
  and count waivers (and `pending`) against strict-readiness. Reconcile GOVERNANCE.md Part I
  vs Part II (the three-state model vs registered/backlog/pending; the stale §6) and bring
  its prose back in sync with `lib.rs`. These do more for conformance integrity than any
  volume of per-PR review, because they repair the instrument everything else trusts.

Net: the one-time baseline sweep was worth it (it is the only thing that could surface the
coverage-proof class). A standing per-PR council is worth it **only** scoped to normative/
fault-surface PRs — and even then it is second to hardening the gate it would otherwise be
compensating for.

---

## Filing disposition (per the joint-triage ruling)

Autonomous filing kept conservative: discrete issues filed **only** for net-new
Critical/High *contradictions*, deduped against the open tracker first. Gaps,
clarity items, and anything needing a design ruling are **held** in this document for
owner + spec-owner joint triage. The **NET-NEW vs CORROBORATES-EXISTING** tag below is
the marginal-yield calibration the ruling asked for.

### Filed — net-new Critical/High contradictions (9)

| # | Finding | Class | Sev | Tag |
|---|---------|-------|-----|-----|
| [#519] | `isType` matches `type.id` but `rep.type` is a flat `PathString` (Slice 1 f5) | inconsistency | High | NET-NEW |
| [#520] | `create` refuses used-and-retired id vs `reusable` reuse (Slice 1 f4) | inconsistency | High | NET-NEW (cross-ref #464) |
| [#521] | auth-hiding "report as missing" can't compose with put-creates / reusable delete (Slice 1 f6) | inconsistency | High | NET-NEW |
| [#522] | `call` declares no fault surface → zero gate fault rows (Slice 2) | wire/coverage-gap | High | NET-NEW (instance of #452) |
| [#523] | declared-open unions lower to a closed `oneOf` (Slice 2) | wire/inconsistency | High | NET-NEW |
| [#524] | `## Capabilities` type vs §3 discovery prose (Slice 2) | inconsistency | Critical | NET-NEW |
| [#525] | `bdp.md` narrative rot vs `core.lumen`, consolidated (Slice 3) | inconsistency/docs | High | NET-NEW |
| [#526] | `IssueLabel`/`IssueComment` (Bead) vs stdlib `Label`/`Comment` (Annotation) (Slice 4) | inconsistency | Critical | NET-NEW |
| [#527] | GOVERNANCE.md Part I report-only vs always-blocking extraction + stale §6 (Slice 5) | inconsistency/docs | High | NET-NEW |

[#519]: https://github.com/gastownhall/bdp/issues/519
[#520]: https://github.com/gastownhall/bdp/issues/520
[#521]: https://github.com/gastownhall/bdp/issues/521
[#522]: https://github.com/gastownhall/bdp/issues/522
[#523]: https://github.com/gastownhall/bdp/issues/523
[#524]: https://github.com/gastownhall/bdp/issues/524
[#525]: https://github.com/gastownhall/bdp/issues/525
[#526]: https://github.com/gastownhall/bdp/issues/526
[#527]: https://github.com/gastownhall/bdp/issues/527

### Corroboration — reproductions of an already-filed issue (comment, not re-file)

- **Slice 1 f1** (RI structural/soft model vs base `delete`) — CORROBORATES-EXISTING
  **#499** (itself from #464 §2). One-line corroboration comment posted on #499; 3-way
  agreement, one of the highest-confidence items. Not re-filed.

### Held for joint triage (not filed autonomously)

- **Delete-return shape (Slice 1 f2, f3)** — unversioned/reusable `delete` has no producible
  `RevResult.rev`; `get -> rep<T>` vs tombstone `rep<any>`. Both sit in the **active edit
  region of #515 / #517** (bare-`Rev` reaim off `delete` onto `DeleteResult`/a pure callable).
  Filing against soon-stale code would churn. **Flag to the #515 owner** to fold into that work.
- **Gate coverage-PROOF trio (Slice 5)** — the tautological ProblemCode wire-home check
  (`orphan_codes()`), behavioural registrations that pass with no execution/assertion, and
  waivers counting toward "backlog zero." Highest-value findings in the sweep, **disk-verified
  by Codex at line level**, but they are conformance-infra design decisions (what a green gate
  should *prove*) → joint triage, not an autonomous file. (The GOVERNANCE.md *documentation*
  contradiction was separable and is filed as #527; the epistemics are not.)
- **Pack ownership-revises-source (Slice 4, reframed)** — the issue and memory packs lean on
  "an owned relationship's write revises its source" (the `ifSourceRevision` guard), a
  semantics **Core does not define**. The original "revises source with no source field"
  framing was a false positive (the rel *has* a structural `source`); the real finding is a
  **missing Core rule** needing a ruling. → joint triage / Core ruling.

### Verification corrections (council Criticals that did not survive source-check)

Recorded so the marginal-yield picture is honest — spot-verifying the three Slice-4 "Critical"
council findings against source demoted/reframed two of three:

- **issue §2.A "lowers to non-existent Core primitives" — DEMOTED to nit.** The targets exist:
  `count` is a corelib capability (core.lumen §73), and `batch`/`query` are the stdlib `apply`/
  `eval` pack primitives (§1687). The only residue is §2.A's loose header "→ core primitives"
  for what are corelib/stdlib (not Core-base) capabilities. Not filed.
- **memory owned-Link "revises source with no source field" — REFRAMED** (see Held above): the
  false "no source field" half is discarded; the real under-specification is held for a ruling.
- **`IssueLabel`/stdlib — CONFIRMED** net-new and filed as #526.

### Themed medium cluster — proposed shape, HELD for joint triage

Per the ruling, the medium coverage-gap / clarity findings are **not** filed individually.
They group into coherent themed issues; proposed shapes below, filing deferred to joint triage:

1. **Core write provenance & storage inputs have no caller carrier** (Slice 1 f12, f13; Slice 2
   `Request.provenance`) — `coverage-gap`. `writer-supplied` basis, `provenance.message/metadata`,
   per-resource `Ephemeral` `StorageClass`, and the "MUST NOT invent a principal" rule have no
   `create`/`put`/`patch` parameter and no observable witness. One issue: "specify how (or state
   only `import`) these are supplied, and restate the MUSTs as observable conditions."
2. **`Content` resource + non-JSON body path is undefined** (Slice 1 f7) — `wire`/`spec-clarity`.
   Resolve the open `>DB?` note (§1122) plus the authority/encoding gap (`authority` can't name
   IANA; no bytes encoding; no patch-on-Content rule).
3. **`unique rel` id derivation is not portable; graph-violation statuses undefined** (Slice 1 f8;
   Slice 4) — `spec-clarity`. Canonicalization (endpoint rev? absent-vs-explicit scope? symmetric
   A→B≡B→A?) and `symmetric`/`reflexive`/`acyclic` violation faults. Cross-ref #464 §3.
4. **`patch` read-only protection: ancestor/descendant effects, no-op rule, fault status** (Slice 1
   f10, f11; `Authority` frozen-vs-patchable f9) — `spec-clarity`. Includes §253 "frozen at
   inception" vs §1156 `patch` writing `/type`,`/authority` (a genuine contradiction whose
   intended model — per-resource immutability vs per-revision binding — needs a ruling).
5. **Streaming/export continuation is unbuildable on `jsonl`** (Slice 2) — `wire`. One-`Cursor`-
   spans-all promise with no `jsonl` cursor carrier; limited `export` has no next-position cursor;
   `ResourcePage.items:[Resource]` rejects projected/ids-only items; channel `source`/`sink` null
   push/pullSchema with no null arm.
6. **Pack-level status homes & bounds** (Slice 4) — `wire`/`coverage-gap`, pack analogue of #455.
   stdlib/ops Problem codes with no HTTP status; field maxLength / unbounded list reads across all
   four packs. Cross-ref #455, #464 §4.
7. **ProblemCode home extensions** (Slice 2) — `coverage-gap`, extends #455/#452. `Alias.invalid-target`
   not in the closed register; `push`/`cancel` 409 with no code; `capability-not-supported` (405)
   omitted from several op annotations. Fold into #455/#452 rather than a new thread.

### Calibration data point (for the per-PR-council decision)

The verification pass above is itself evidence for the verdict: even among council findings tagged
**Critical**, source-check demoted or reframed 2 of 3 in the pack slice — the signal is high but
**not self-certifying**; it requires a source-grounded reviewer (disk access) and a verification
step before filing. A per-PR council without that discipline would file the false "non-existent
primitives" / "no source field" framings. This reinforces the recommendation: scope the council to
normative/fault-surface PRs, keep a disk-access reviewer in the matrix, and never file a council
Critical without an apply-measure-revert source check.

---

## Round 2 — refined ruling applied (now filed)

The spec owner's refined ruling separated a *materialization* (fix direction clear, authoritative
side known) from a *ruling* (a genuine decision for the governance owner), and **expanded** the
file-now set to include the gate-epistemics findings (previously held) and per-pack trackers.

**Filed now — gate coverage-proof (discrete, routed to the conformance suite):**
- [#529] tautological ProblemCode wire-home check · [#530] behavioural registrations pass with no
  execution · [#531] waivers count toward backlog-zero + weak validation · [#532] surface-bearing
  rows checked for existence not reachability (+ subject hardcodes `from:None`) · [#533] 422 rows
  "covered" via advertised-false booleans (violates D.8).

**Filed now — per-pack consolidated trackers (packs looser by design):**
- [#534] pack-issue · [#535] pack-stdlib · [#536] pack-ops · [#537] pack-memory (the owned-rel
  revises-source item inside #537 is flagged **needs a Core ruling**, no fix asserted).

**Guardrail adjustments to the round-1 issues:**
- [#523] (open unions → closed `oneOf`): relabeled `wire-change` → `area:tooling` — core.lumen
  already declares the unions open, so the defect is the **schema generator**, not the wire.
- [#519] (`isType` vs `rep.type`): commented to route into the **pending `rep.type` ruling**; it is
  the rep.type residue, resolved with that decision, not as an independent drift fix.
- [#521] (auth-hiding composition): commented **needs a ruling** (security-adjacent design question);
  no fix direction asserted.
- [#524] (`## Capabilities` vs §3 prose): commented — the **type is authoritative** per AGENTS.md, so
  this is a **drift fix** (correct the prose to the type), not a ruling.

**Routed to the governance owner's ruling batch (not drift fixes):** #519 (rep.type residue),
#521 (auth-hiding), and the owned-rel revises-source item in #537.
**Confirm-on-thread, not re-filed:** GOVERNANCE.md self-admissions (after/from, #434 stale,
params-blind) — only the net-new generalized/subject parts were filed (#532).
**Still held for joint triage:** the Medium/speculative cluster items not promoted to pack trackers
(core write-provenance carriers, `Content` write path, streaming/export continuation) — stay in this
doc for owner + spec-owner.

[#529]: https://github.com/gastownhall/bdp/issues/529
[#530]: https://github.com/gastownhall/bdp/issues/530
[#531]: https://github.com/gastownhall/bdp/issues/531
[#532]: https://github.com/gastownhall/bdp/issues/532
[#533]: https://github.com/gastownhall/bdp/issues/533
[#534]: https://github.com/gastownhall/bdp/issues/534
[#535]: https://github.com/gastownhall/bdp/issues/535
[#536]: https://github.com/gastownhall/bdp/issues/536
[#537]: https://github.com/gastownhall/bdp/issues/537
