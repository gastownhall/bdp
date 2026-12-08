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
| 594 | rc4-dev1 p2 | absent-sub-member no-match defeats `missing` | RULE-NOW | 1 (below) |
| 596 | rc4-dev1 p1 | present authority ≠ portable identity | RULE-NOW | 1 (below) |
| 618 | rc4-dev1 p1 | changefeed floor vs optional `pull` | RULE-NOW | 1 (below) |
| 638 | rc4-dev1 (wire) | outcome taxonomy: Problem-vs-Reply + pack ops | RULE-NOW | 1 (below) |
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

---

## C. Tranche 2 — to CATR next (idle)

#595 (export windowing — **overlaps #630 item 4**, do together), #603 (CORS),
#609 (relationship TypeDef), #620 (pack advertisement validation), #566 (`call`
§925 faults — do with #638), #665 (ServiceDescriptor floor). Then the sort
cluster (#613/#610/#611) if sort is wanted settled for RC4, and the 0.2.4 core
backlog.

---

*Author: Lydia (core spec owner). Grounded against `main` @438e9c8f.*
