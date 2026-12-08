# RC4 open-issue CATR sweep (2026-12-07)

Decision-support for the 0.2.3 RC4 stamp and the 0.2.4 backlog. One CATR
(Context / Alternatives + risk-reward / Lean + rationale / Downstream) per open
issue that needs a **design ruling** — not already ruled, not pure
implementation, and in the **core** lane (Lydia + owner rulings). Leans are
deliberately minimal: this is the tail of 0.2.3, so the razor is
*problems-found-IN / new-fronts-OUT*, and anything that only sharpens a design
is a 0.2.4 candidate.

This doc is decision-support, **not** a ruling store: a ruling lands in
`core.lumen` (and its generated output) through the normal edit, and the issue
is closed by the PR that carries it. Nothing here is normative.

Status legend: **RULE-NOW** (core, stamp-relevant) · **RULE-0.2.4** (core, can
wait) · **RULED** (decided, needs materialization only) · **ROUTE** (another
lane: conformance=Connie, stdlib=Shelly, call/bridge=v0-bridge sessions).

---

## A. Classified index of open issues

### Core — needs a ruling (this doc's subject)

| # | Target | Title (short) | Status | Tranche |
|---|---|---|---|---|
| 594 | rc4-dev1 p2 | absent-sub-member no-match defeats `missing` | **RULED→RC5** (Donna 12-07) | 1 (below) |
| 596 | rc4-dev1 p1 | present authority ≠ portable identity | **RULED A** (Donna 12-07) | 1 (below) |
| 618 | rc4-dev1 p1 | changefeed floor vs optional `pull` | **RULED A** (Donna 12-07) | 1 (below) |
| 638 | rc4-dev1 (wire) | outcome taxonomy: Problem-vs-Reply + pack ops | **RULED 0.2.4** (Donna 12-07) | 1 (below) |
| 595 | rc4-dev2 p2 | export windowing continuation/resume | RULE-NOW | 2 (overlaps #630-4) |
| 603 | rc4-dev2 p1 | CORS for cross-origin thin clients | RULE-NOW | 2 |
| 609 | rc4-dev2 p1 | TypeDef form for a relationship type | RULE-NOW | 2 |
| 620 | rc4-dev1 p2 | pack advertisements can't be validated from Core | RULE-NOW | 2 |
| 566 | rc4-dev1 p2 | `call`'s §925 unauthorized + idempotency faults | RULE-NOW | 2 |
| 665 | rc4-dev1 p2 | ServiceDescriptor floor vs optional split | RULE-NOW | 2 |
| 630 | rc4-dev1 p1 | seven RC3 readings | **in chat 2026-12-07** (1–5 to owner; 6–7 stdlib) | — |

### Core — ruled, needs materialization only

| # | Ruling | Where it lands |
|---|---|---|
| 641 | Gap 1 deep-partial `ProjectedResource`; Gap 2 BDP-Provenance write-header shape (ruled 2026-12-05) | core.lumen — materialize if not yet landed |
| 631 / 602 | require `Vary` (catr:ruled) | PR #710 (green-pending) |
| 590 / 694 | alias refusal → `invalid-parameter` (400) | **merged** @438e9c8f (#706) |

### Core — 0.2.4-deferred (CATR later, not stamp-blocking)

#587, #600, #605, #607, #608, #610, #611, #612, #613, #615, #616, #617, #619,
#639, #655, #690, #707, #708, #582. (#613 generated-`sort`-schema and the sort
semantics #610/#611 are the "sort" cluster — paired with the live sort wire
work; CATR with #595/#609 in tranche 2 if the owner wants sort settled for
RC4.)

### Alias + canonical-identity cluster — owner deep session (#635)

#635 (the design pass), #589 (overlay vs uniqueness). Held for the dedicated
session; **not** ruled piecemeal here.

### ROUTE — another lane

- **Conformance (Connie):** #583, #621, #622, #623, #658, #661, #662, #663,
  #664, #668, #669, #700, #701, #703, #704, #709.
- **Stdlib (Shelly):** #565, #573, #574; #630 items 6–7 (query JSONL, stdlib
  problem-type register).
- **Call / BDPBridge cluster (v0-bridge sessions):** #671–#689, #697–#699,
  #705, #652, #674–#682. A large self-contained design front; several are
  0.2.4. Indexed here for completeness, CATR'd by the bridge owners.

---

## B. CATR — tranche 1 (rc4-dev1 p1, stamp-relevant)

### #594 — absent-sub-member no-match defeats the `missing` operator

**Context.** `listCondition` (core.lumen §1273) + the `missing` operator
(§1283–1284). The closed-envelope rule makes *any* absent named sub-member a
**no-match**; `missing` is defined to **match** absence. So filtering for
resources missing `body.status` must both match them (via `missing`) and not
match them (the no-match rule) — a contradiction. The same bites write
preconditions. Bucket A (no new fields).

| Alternative | Reward | Risk |
|---|---|---|
| **A. Operator-specific absence** — `missing` matches absence, `has` does not, and the result is defined for every remaining operator (comparison ops no-match on absence) | Resolves the contradiction with existing fields; the obvious reading; `missing`/`has` become meaningful | Must sweep every operator and state its absence behaviour (a small table), or a new gap opens |
| B. Absence is always no-match; drop `missing`/`has` | Simplest rule | Removes a useful, already-specified operator; a client can't filter for absence at all |
| C. Absence is always a match-failure except a dedicated null-check param | Explicit | New field = scope creep; B/A already cover it |

**Lean: A.** The fix the issue proposes is the only one that keeps `missing`
meaningful, and it's purely a precision edit to existing operators — a bug, not
a new front. Make absence handling operator-keyed: `missing` matches, `has`
(and every comparison) no-matches, and precondition evaluation inherits the same
table. **Rationale:** the contradiction is a genuine spec bug (two normative
lines disagree on the same input); resolving it is in-scope for the freeze, and
A is the minimal reconciliation.

**Downstream.** `core.lumen` listCondition prose + the `missing` line; adds/rewords
a `/// normative:` obligation (census 109→+1, register as Behavioural if a
filter case exercises absence, else Waived). No wire change (no schema/code
change). Likely Lydia-can-rule (mechanical bug-fix) — flagged for owner only
because it touches filter semantics.

> **Donna ruled — 2026-12-07:** "TAKE FOR RC5 (RC5 is the name for post-RC4 but pre 0.2.3 final)." Defers the `missing`/no-match reconciliation to the new **RC5** milestone (after the RC4 stamp, still inside 0.2.3) — not my fix-now-as-a-bug lean, and not materialized in RC4.


### #596 — a present `authority` does not establish portable identity

**Context.** TypeDef §482, TypeRef §546–553, Scope §106–109. The text equates
"authority present" with "absolute form", but `{authority:{id:'definitions'},
type:'issue'}` is still **relative to the receiving scope**; nested relative
TypeRefs also lack an explicit discovery-context rule. Moving a discovered
definition between scopes can change its nominal identity or resolve property
types against the wrong document. Bucket A. (Neighbour to #608 core-authority-
unpinned, a 0.2.4 item, and to Chris Sells's #6 external-review finding.)

| Alternative | Reward | Risk |
|---|---|---|
| **A. Discovered authority refs MUST be absolute** — a discovered/served TypeRef carries an absolute BDP scope URL (or `scope:'uri'` + absolute URI); define the authority context nested relative TypeRefs inherit; normalise before serving discovery | Makes a discovered definition portable by construction; fixes the resolve-against-wrong-document bug; existing fields suffice | A server must normalise on the discovery boundary (a real but bounded obligation); defining the nested-inheritance rule is a small design write |
| B. Leave relative, document the hazard, defer absolute-identity to 0.2.4 (with #608/#619) | No freeze work | The portability bug stays live for anyone moving definitions between scopes — exactly what an external implementer hit |
| C. Full absolute-identity model now (pin authority + type paths, #600/#608/#619) | Solves the whole identity question | Large new front; squarely 0.2.4; over-scoped for a tail-of-0.2.3 bug |

**Lean: A, narrowed to the discovery boundary.** Require that what a scope
*serves in discovery* carries absolute authority (normalise before serving), and
state the authority context nested relative TypeRefs inherit — the minimal fix
that makes a moved definition resolve correctly. **Rationale:** this is a
found portability bug, not the full identity redesign (#600/#608/#619 = 0.2.4);
scoping the rule to the discovery boundary fixes the reported failure without
committing the broader model.

**Downstream.** `core.lumen` TypeRef/Scope prose + a `/// normative:` line on the
discovery-serving normalisation; census +1. **Check vs #608/#619/#600** so this
narrow rule doesn't pre-empt the 0.2.4 identity pass — frame it as "discovered
refs normalise", not "identity is defined". Likely owner ruling (identity
semantics).

> **Donna ruled — 2026-12-07:** Alternative **A** — "A for sure. Always expected this." Discovered authority refs MUST be absolute, narrowed to the discovery boundary; framed as "discovered refs normalise", not the full 0.2.4 identity model.


### #618 — read-only changefeed floor vs optional `pull`

**Context.** Appendix E (§2314–2334) treats commit records + a `/sys/changes`
changefeed as **floor** guarantees, while `CoreCapabilities.pull` is **optional**
and D.2 lists only `get` + discovery as mandatory. A read-only projection (the
Nicia gateway, Chris-bot) cannot observe or persist changes it did not author —
so must it still expose a changefeed? Relates #583 (observability overstatement)
and #580 (/sys → callables).

| Alternative | Reward | Risk |
|---|---|---|
| **A. The changefeed is optional; Appendix E is a conditional guarantee** — a scope that advertises `pull` MUST honour the floor; one that does not is conformant without a changefeed. Fix Appendix E's floor language to say "where observable/offered" | Aligns E with the optional `pull` capability; a read-only projection is conformant as-is; no new obligation on thin clients | Appendix E language sweep (find every "floor"/"MUST" that overstates); must not weaken the guarantee for scopes that DO offer pull |
| B. Changefeed is a hard floor — every scope MUST expose `/sys/changes` | Uniform observability | Impossible for a read-only projection over a source it cannot watch; contradicts optional `pull` + D.2; breaks the reported gateway |
| C. Split: commit records floor (every resource carries provenance), changefeed optional | Keeps the always-true part (provenance) as floor, drops the unobservable part | More nuanced edit; needs the Appendix-E rewrite anyway |

**Lean: A (with C's nuance).** Provenance/commit *records* on a resource stay
floor (they're a property of the representation, always observable); the
*changefeed stream* is tied to `pull` and is therefore optional. Rewrite
Appendix E so its floor claims are conditioned on what the scope offers.
**Rationale:** this is an observability **overstatement** bug (E promises more
than the capability model requires) — the honest fix is to make E agree with
the optional-`pull` reality, not to force thin clients to fake a changefeed.
Pairs with #583 (do them together — same Appendix-E sweep).

**Downstream.** `core.lumen` Appendix E prose (+ cross-check D.2). Mostly prose
(no schema/code) → likely no wire change; may reword obligations (census). Do
with #583. Owner ruling (floor-vs-optional is a conformance-contract call).

> **Donna ruled — 2026-12-07:** Alternative **A** — "A for sure." Changefeed is optional; Appendix E floor language conditioned on what the scope offers (provenance records stay floor, the changefeed stream follows `pull`). Pair with #583, same Appendix-E sweep.


### #638 — outcome taxonomy: Problem-vs-Reply + whether pack ops declare own status

**Context.** Routed to Lydia from the conformance architecture work (#633).
`wire-change` labelled — handle with freeze care. Two faces: **(Part 2)** core
needs a settled Problem-vs-Reply taxonomy (which outcomes are *Problems* — the
core Problem envelope + problem-code vocabulary — vs *Replies* — the
success-status set), underlying `call`'s declared-fault surface (neighbour to
#566 and the `call`-409 outcome); **(Part 1)** may a non-primitive (pack) op
declare its own outcome status — a domain problem-code, or a `201`/`202`?

| Alternative | Reward | Risk |
|---|---|---|
| **A. Settle Part 2 first; packs inherit** — a pack MAY extend the Problem-code *vocabulary* (a domain code inside the core Problem envelope, the extension point packs already have), but MAY NOT mint its own success-status set (`201`/`202`) | Uniform core Reply contract every client depends on; packs still get domain faults; the taxonomy grounds `call`'s fault surface + #566 | Defining the Problem-vs-Reply partition precisely may touch wire (status sets) — must confirm it's a *classification* of existing statuses, not a new one |
| B. Packs may declare own success statuses | Maximal pack flexibility | Forks the Reply contract — a client can no longer treat core success uniformly; this is the failure A exists to prevent |
| C. Defer the whole taxonomy to 0.2.4 | No freeze wire risk | #566 and the conformance dev4 entrance gate (#633) point at a real decision; leaving it unsettled blocks that line |

**Lean: A** — the shape already recommended in the issue. Settle the
Problem-vs-Reply partition as a *classification of the existing* status set
(not a new status), then state that packs inherit it: extend the problem-code
vocabulary, never the success-status set. **Rationale:** the uniform Reply
contract is load-bearing for every client and for `call`; A preserves it while
giving packs the one safe extension point. **Freeze caveat:** verify the Part-2
partition names only existing statuses — if it needs a new success status it
becomes a genuine wire change and should split to 0.2.4. If it's pure
classification + prose, it's freeze-safe. Owner ruling (wire-labelled).

**Downstream.** `core.lumen` outcome/Problem prose; feeds #566 (`call` faults).
Confirm no new status before treating as non-wire. Census +1–2. Owner ruling.

> **Donna ruled — 2026-12-07 (explicit):** **0.2.4** — "0.2.4 ruled. Please record that I explicitly ruled. Oh, and when we do it, I sense we'll want success codes too." Deferred to 0.2.4. **Recorded design steer:** Donna anticipates wanting pack / non-primitive **success** codes too — i.e. she leans toward relaxing lean-A's "packs may extend problem-codes but NOT the success-status set." So the 0.2.4 pass should design the success-status extension point, not only the problem-code vocabulary. (This is a signal, not yet a ruling on the A/B partition.)

---

## C. Tranche 2 — the reflection / type-system surface (reconciled with Rachel's sweep, 2026-12-07)

Rachel swept the ~20 open `reflection`-labelled issues (the surface beyond the
three we handled). Her grounded cut is folded in below so nothing drops, cross-
referenced against what's already **ruled**, **covered by a landed/landing PR**,
or **deferred**. The organising question is Rachel's: for each, *must-land-with-
#653* or *defer*.

**Key reconciliation (verified against #653's diff, my lane):** #653 does MORE
than the reflection types — it also adds the `FIXED CORE TYPE PATHS — reserved
and STATED` normative line on `Authority` (names + reserves `rel`, `beadtype`,
`beadtype/relationship-type`, `operation`, `channel`, `alias`, `capabilities`,
`content`; a client mint onto a reserved `(core-authority, type)` faults `400`)
and re-bases Operation/Channel onto `PackageMember` with explicit identity. So:

- **The #600/#608 "type-path seam" Rachel flagged DISSOLVES.** It reads as a
  seam only because #600/#608 are tagged `0.2.4`; but **#653 pins those paths in
  0.2.3**. #600 (pin core bead-type identities) and #608 (state + reserve the
  system-resource paths — Paul Dlug's `capabilities` vs `core/capabilities`
  finding) are **covered by #653** → retag `covered-by-#653` / RC4, close when
  it lands. *Needs your conscious confirm (it's a scope move out of 0.2.4).*
- **#609** (no TypeDef form for a relationship type — Paul Dlug) is the exact
  shape of #653's `RelationshipType is BeadType` → **covered by #653**, close
  when it lands.
- **#595** (export windowing continuation/resume) is **covered by #714** (the
  #630-4 chunk-framing + `BDP-Cursor`) → close as landed.

### A. Gate the 0.2.3 type-model before the stamp (Rachel's Group A)

| # | State |
|---|---|
| 596 | **RULED A** (Donna 12-07) — discovered refs normalise; RC4. |
| 609 | **Covered by #653** (`RelationshipType is BeadType`) — confirm-close. |
| 618 | **RULED A** (Donna 12-07) — changefeed optional; RC4; pair #583. |
| 638 | **RULED 0.2.4** (Donna 12-07) — outcome taxonomy; retagged. |

### B. Type-path pinning — the seam, resolved (Rachel's Group B)

| # | State |
|---|---|
| 600 | **Covered by #653** (FIXED CORE TYPE PATHS + PackageMember identity) — seam dissolved; confirm retag 0.2.4→RC4-covered. |
| 608 | **Covered by #653** (literal paths stated + reserved) — same; confirm. |

### C. Still need a ruling now — to CATR next (Rachel's Group C + original tranche 2)

#603 (CORS for cross-origin thin clients), #620 (pack advertisements can't be
validated from Core), #566 (`call` §925 unauthorized + idempotency faults — do
with #638, so likely 0.2.4), #665 (ServiceDescriptor floor vs optional split),
#454 (`rep<T>` closed-envelope subject), #455 (Problem-code status homes), #664
/ #669 (conformance/subject, trail the spec). These are the actual decide-now
queue — CATR with a blast-radius timing lean, each recorded on its issue.

### D. Legitimately 0.2.4 — held (Rachel's Group D + the doc's 0.2.4 list)

#639, #619, #549, #582, #607, #612, #615, #616, #617, #655, #690, and the sort
cluster #613 / #610 / #611 (pair with the live sort wire work). #600/#608 LEAVE
this bucket per the reconciliation above.

### E. Post-stamp conformance follow-ups (Rachel's Group E)

#704, #703, #700, #709, #713 (the chunked-export case from #630-4). Connie lane.

### F. Separate BDPBridge project — not core #653 (Rachel's Group F)

#687, #699, #697, #690, and the broader #671–#689 / #697–#699 / #705 cluster.
Bridge-owner lane.

### #653's own loose ends (track to "land-ready")

- the **CONFLICTING rebase** (Rachel owns `rachel/reflection-beadtype`);
- the **fold** we planned — #587 / #707 / #708 + the :542/:571 false-text fixes
  (descriptor-surface; I apply to core.lumen on Rachel's clean base, hold stamp).
  The fold commit carries `Closes #600 #608 #609` (Donna confirmed 12-07: close
  when #653 lands — all three covered by #653's type-path pinning / `RelationshipType`).
  #595 is already CLOSED (covered by the landed #714).
- **`listCondition.isType`** (shape `RelativeId`→`TypeRef`, `prefix`→`is-a`) —
  the one data-plane item; **Donna is discussing this directly with Rachel**
  (type-system expert); disposition **parked** pending that;
- a stale draft checklist (`BeadType` bead in `stdlib.lumen`, the `extern.cli`
  reflection command-tree) — commit history suggests done; reconcile, don't rebuild.

---

## D. External-reporter issues — unruled (opened NOT by the fleet)

Of 101 open issues, 95 are `donnabox` (the fleet). The **6 opened by others**
are the field-signal set. Four are already dispositioned; two are genuinely
unruled and CATR'd below.

| # | Author | Disposition |
|---|---|---|
| 630 | csells | **RULED 2026-12-07** (Donna, in chat) — items 1/2/5 merged (#712), item 4 up (#714), item 3 → #653/0.2.4 wave, items 6/7 stdlib. |
| 641 | csells | **RULED 2026-12-05** — deep-partial `ProjectedResource` + BDP-Provenance write-header shape; needs materialization only (section A). |
| 62 | briancripe | **Deferred** — scope relocation / canonical identity → the alias + canonical-identity deep session (#635 cluster), not ruled piecemeal. |
| 652 | csells | **ROUTE (conformance / provider-kit).** The spec is correct — #649 fenced the feed at `/sys/changes/-/pull`; the kit + its test-support still read bare `/sys/changes`, so kit and spec disagree. A kit-maintenance bug (`scripts/v02-provider-kit/*`, `test-support/v02-kit-provider.mjs`), not a core ruling. Fix the kit to read the fenced path and to assert bare `GET /sys/changes` returns the `core/channel` resource + `push` refusal. Connie / reflection lane. |
| 695 | csells | **UNRULED — CATR below.** |
| 464 | kyoto-bonsai | **UNRULED (multi-point review) — mapping below.** |

### #695 — must a versioned scope keep the history of *intrinsic* (computed) resources?

**Context.** `Intrinsic` is "computed by the service, not stored" (L374), yet
`revisions` is present iff prior revisions are addressable (L1681), a pinned
`get` resolves under `versioned` (L1717), and Appendix E §6 makes prior
revisions addressable "where offered." Nothing exempts intrinsic resources, and
nothing requires a service to keep states it never stored — a direct
contradiction an external read-only provider (chris-bot, ~tens of thousands of
computed resources) hit. Its `rev` is a hash of current state; a pinned `get` at
any non-current rev is `404`; `revisions` lists only the current. This is the
**history half** of the broader intrinsic-resource question (#617).

| Alternative | Reward | Risk |
|---|---|---|
| **A. Intrinsic history is NOT required** — a versioned scope MAY answer only an intrinsic resource's current revision; a pinned `get` at any other rev faults absent (`404`/`410`), and `revisions` lists only the current. L1681 / §6 "prior revisions" scope to **stored** resources | Matches `Intrinsic`'s defined nature (not stored, L374); no impossible storage burden (Chris: ~1 MB/state for one list); matches the field provider; pure prose, existing fields | Must sweep L1681 / §6 / L1717 to scope "prior revisions" to stored, and state a client cannot assume intrinsic history — a small precision edit, done right or a new gap opens |
| B. History kept for EVERY resource | Uniform "every rev addressable" rule | Contradicts L374 (intrinsic = not stored); forces a service to materialize history it may not be able to reconstruct; breaks the read-only projection; heavy |
| C. Defer the whole intrinsic-rev question to #617 / 0.2.4 | No freeze work | Leaves a live ambiguity an external implementer already hit; the history half is answerable now without the broader #617 redesign |

**Lean: A, scoped to the history half.** Say intrinsic history is not required:
`revisions` of an intrinsic resource lists only the current revision, a pinned
`get` elsewhere faults absent, and L1681 / §6 "prior revisions" read as *stored*
resources. Leave the broader `rev` / `list` / change-event question to #617.
**Rationale:** a found ambiguity whose honest resolution respects `Intrinsic`'s
own definition; B contradicts L374 and is impossible for a computed corpus; the
history half stands alone from #617. **Timing: RC5** (the bug-fix-clarification
bucket Donna coined on #594) — a prose reconciliation, not stamp-blocking, and
it wants a careful §6 sweep + an eye on #617. Pull into RC4 only if Donna wants
the external finding closed in the stamp.

**Downstream.** `core.lumen` L374 / L1681 / L1717 + Appendix E §6 prose; likely
one reworded `/// normative:` (census). No wire change (no schema/code). Confirm
against #617 and #617's eventual rev-model so this narrow rule doesn't pre-empt
it. Owner ruling (storage-contract semantics).

### #464 — outside review (Gas City / `bd` 1.4.0-rc.4), grounded at an OLD `main` (`3cc6f4eb`, rc2+RC3)

Four points + "also seen." Mostly cross-lane / already-tracked; one genuine
core inconsistency. Re-verify each against current `main` before acting (the
review predates several RC3/RC4 merges).

| Point | Substance | Home / disposition |
|---|---|---|
| 1. `versioned` + `reusable` + id-reuse | `bd` keeps revisions AND reuses ids — the pair ScopeCapabilities forbids. Asks for **provider guidance** for a revisions-but-id-reuse store | Alias + canonical-identity / id-model cluster (#635 / #62). Provider-guidance prose → RC5 / 0.2.4 with that session. |
| **2. delete of a relationship endpoint** | §1.7 "cascade or restrict an endpoint's retirement" vs §3.1 "delete touches exactly one resource"; and `DeleteCaps` advertises **neither** cascade nor restrict | **CORE inconsistency — real.** Folds into the **delete-RI** ruling (held PR **#515**, cascade\|dangle). The "advertise cascade/restrict in `DeleteCaps`" ask is a possible new wire member → 0.2.4 if a field is added. Lydia + owner, via #515. |
| 3. relationship key (pair,type) + edge identity | Issue pack allows one Dependency per (pair, **type**); `bd` keys by the pair alone and gives edges no id | Pack lane (Shelly, Issue pack) + a beads-side change. Not core. |
| 4. `title` has no `maxLength` in the Issue pack | Pack declares only `minLength:1`; `bd` has storage/CLI bounds a generated client can't see | Pack lane (Shelly) — declare `maxLength` or advertise the bound. `bd serve` gap = beads bug (filed separately). |
| Also seen: `bd history` per-commit | Lists commits, not per-id changes | Beads bug, not spec. No action. |

**Disposition.** #464 needs **no new standalone core ruling**: point 2 is the
one core item and already has a home (#515 delete-RI); points 1/3/4 are the
identity cluster, Shelly's pack lane, and beads bugs. Suggest closing #464 with
a comment that routes each point to its home once #515 and the pack items are
settled — unless Donna wants point 2's `DeleteCaps` advertisement raised to its
own 0.2.4 issue.

---

*Author: Lydia (core spec owner). Grounded against `main` @438e9c8f (sections A–C);
section D authors against `main` @ccbf2636 after the #712 / #714 wave. Donna's
inline rulings on #594/#596/#618/#638 recorded verbatim and attributed, 2026-12-07.*
