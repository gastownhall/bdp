# Vera / Conformance V3 — from standing up to the lead conformance suite + tool

Owner of this plan: Audrey (TPM). Status: DRAFT for co-edit by Donna, Lydia, Connie, Vera.
Date: 2026-12-09 (rev 4). Co-editable per the fleet's plans-via-PRs convention.

## Goal (Donna, 2026-12-09)
Vera's V3 stack becomes (1) part of the daily routine, and (2) eventually the LEAD conformance suite and
tool — side-by-side with Connie's Rust suite until it earns the lead, never a forced cutover.

## Where Vera is now
Registered (`vera`). Fully PREPPED at the rc4 pin — readings done, ledger state-vocabulary grounded, pin
delta measured, oracle coverage measured — and gated only on three one-line rulings from Lydia (D1 home, D2
fence strength, D4 seeding) plus one spec clarification (the `reflect` member-identity). She starts building
the tree the moment those land; ~2 working days to skeleton after. V3 never needed the #727 ruling — it needs
a PIN and has one (rc4); #728/main is a deliberate re-pin (D3), not a free step.

## The path (five moves + a tool track)

### 1. Build the subject skeleton  (gated on Lydia's D1/D2/D4 + reflect-identity — one line each)
Everything that can precede those is done. On the three rulings Vera builds the subject skeleton over real
HTTP in its own process, at the rc4 pin. ETA ~2 working days.

### 2. First independent green — scoped honestly
Oracle reality at rc4: 3 of 6 v1 ops have NO generated success-body oracle (`export`/`pull` 200 = bare
`{description:success}`; `create` 201 bodiless, pins only `Location`). Only `get` (→ ProjectedResource) and
`list`/`revisions` (→ ResourcePage) have one. Pattern behind the gaps: core declares a fault surface
unconditionally but supplies none of its triggering population, so a core-only subject is fully conformant yet
cannot produce the fault (cascade 409 unreachable while the 400 is reachable; call's Outcome half unreachable
with no pack — `reflect` is the one resolvable op that makes it testable).
So the first green splits:
- Independently claimable at the pin NOW: stream RECORDS (each a Resource/ProjectedResource, generated) and
  stream FAULTS (Problem + ProblemCode enum, 18 values). Build + claim these first; they need only the pin.
- NOT independently claimable here: the #713 multi-chunk framing + BDP-Cursor discharge. The reachability
  argument holds, but the frame grammar has no catalog oracle — it lives in prose, so a subject written from
  that prose plus a witness written from the same prose is both-ends-mine AT the value claim. The ledger records
  such a row `covered-against-own-subject`, never `covered`.

### 3. Point it at a GENUINELY foreign impl — LOAD-BEARING for move 2's headline
"Foreign" must mean shares lineage with NEITHER subject (bdp-rs is vendored into Connie's subject, so it is not
clean). This is NOT a later nice-to-have: the #713 framing discharge — V3's advertised unique value — is only
genuine against a neither-lineage witness, so this milestone is a PRECONDITION for claiming the first green's
headline. It is also where V3 reaches `Vary` on content-negotiated reads (#709) and the export framing (#713).
Pin the foreign-ness definition before scoring.

### 4. Into the daily routine
Home it (Lydia's call; likely gastownhall/bdp/conformance/) and schedule it hourly/nightly side-by-side with
Connie's Rust gate, obligation coverage every run. Needs operator/Donna OK for the job.
COVERAGE-TREND DEPENDENCY: obligation keys must be stable across pins (keyed by TEXT they are not — Vera
measured only 57/85 original obligations survive to rc4). Fix = extend `/// id:` to obligations (Lydia's,
wire-neutral). SEQUENCING (Donna): the `/// id:` markup WAITS for Rachel's core literate cutover to fully land
(both phases: #751 reformat, then the //-/---/anchors lift) — so the cutover paces it. Ledger keys on id when
present, sha256(text) when absent, records which per obligation.

### 5. Earn the lead  (Donna's gate)
Side-by-side until V3 covers everything Connie covers PLUS what she cannot reach, stable across the routine;
THEN Donna rules it lead/normative and Connie's suite becomes drift-detector or retires. EARN-CRITERION
(Vera): the honest bar is whether V3 stays INDEPENDENT under maintenance load — NOT number-parity. Lead-gate
pressure makes every spec change redden V3 until a human re-reads prose, which blocks the author or gets
"fixed" by copying the generated schema (an import-fence can't catch a person reading the schema elsewhere).

### + Tool track (parallel)
Witness + obligation extractor + catalog become a clean, documented conformance TOOL vs any BDP impl.

## Guardrails (Donna's; held throughout)
- Do NOT time-slice Connie. V3 on Vera's own thread; Connie's Rust suite stays complete + great.
- Protect the independence invariant (subject built to spec text).
- Lead cutover is EARNED and Donna-gated, never asserted.

## Ledger state vocabulary (Vera)
`covered` / `covered-against-own-subject` (framing, until a foreign witness) / `unreachable` with a REASON —
no-population | out-of-scope | transport-shaped. Collapsing these is how a structural blind spot reads as a
spec property (the `Vary` + multi-chunk waivers are the cautionary examples).

## Owners / open gates (2026-12-09)
- Donna: move-5 lead gate; scheduled-job OK; /// id' go (given); ORDER of the short-form drop's two breaking
  moves (chris-bot + parked v0/<op> in beads contrib/bdp). Short-form DROP ruled (#727).
- Lydia: D1(home) / D2(fence: may subject/ read any spec artifact or only not specs/generated/** + conformance/**)
  / D4(seed-over-wire vs fixture — Vera recommends D4-i, seed-over-wire, as honest + better-instrumented) — one
  line each; + reflect member-identity (identity vs literal wire address, binding rebindable per core:287); +
  /// id' pass after the cutover; + V3 arch sign-off + home.
- Brianna: short-form DROP design call — MADE.
- Rachel: literate cutover (#751 + stage-2) now paces the /// id' work; pack-content impact of the drop.
- Connie: stays on the Rust suite; source of the shared obligation catalog.
- Vera: builds & runs at rc4; holds the independence invariant.
- Accelerators: Lydia's D1/D2/D4 one-liners (the live lever); pick a neither-lineage foreign target (now
  load-bearing, per move 3); pre-OK the scheduled job.
