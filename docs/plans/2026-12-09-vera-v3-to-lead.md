# Vera / Conformance V3 — from standing up to the lead conformance suite + tool

Owner of this plan: Audrey (TPM). Status: DRAFT for co-edit by Donna, Lydia, Connie, Vera.
Date: 2026-12-09 (rev 2). Co-editable per the fleet's plans-via-PRs convention.

## Goal (Donna, 2026-12-09)
Vera's V3 stack becomes (1) part of the daily routine, and (2) eventually the LEAD conformance suite and
tool — side-by-side with Connie's Rust suite until it earns the lead, never a forced cutover.

## Where Vera is now
Registered (`vera`, launch/vera.md @ donnabox/agent-coordination). Artifacts staged in context/vera/ (D1-D7
proposal, read-surface contract = independence artifact, obligation extractor + RC4 output). As of 2026-12-09
the skeleton build is UNBLOCKED (see "Unblock" below).

## The path (five moves + a tool track)

### 1. Build the subject skeleton  (UNBLOCKED 2026-12-09)
Vera reads `call`-realizability and the dangle-only cascade boundary off `core.lumen` herself (not inherited
from the retired duplicate), then builds the subject skeleton over real HTTP in its own process, addressing
package ops via the landed canonical path. ETA ~2 working days.

### 2. First independent green
The blind witness validates Vera's own python subject — built to the SPEC TEXT — over the wire against the
pinned generated schema + obligation catalog, emitting per-run obligation coverage. INDEPENDENCE INVARIANT:
the subject never derives from Connie's generator. That structural independence is the whole value.

### 3. Point it at a GENUINELY foreign impl
Witness a live implementation blind over the wire. "Foreign" must mean shares lineage with NEITHER subject:
bdp-rs is vendored into Connie's conformance subject, so a V3-vs-bdp-rs run is foreign to Vera's subject but
shares lineage with Connie's and proves less than it appears. A clean foreign witness shares lineage with
neither. This is where V3 reaches the two obligations Connie's in-process loopback cannot: `Vary` on
content-negotiated reads (#709) and multi-chunk export framing (#713). Pin the foreign-ness definition into
the milestone before it is scored.

### 4. Into the daily routine
Home it (Lydia's call; likely gastownhall/bdp/conformance/) and schedule it on the hourly/nightly cadence,
side-by-side with Connie's Rust gate, emitting obligation coverage every run. Needs operator/Donna OK to
stand up the scheduled job.
DEPENDENCY for the coverage TREND: the obligation key must be stable across pins. Keyed by TEXT it is not
(Vera measured: only 57/85 original obligations survive to rc4; most loss is rewording), which makes the
trend read as false regressions. Fix — extend `/// id:` (already live in core.lumen) to obligations — is
Lydia's spec item, with Donna's go to land it BEFORE 0.2.3 final (cheap now, costly later).

### 5. Earn the lead  (Donna's gate)
Run side-by-side until V3 demonstrably covers everything Connie's suite covers PLUS the obligations she
cannot reach, and holds stable across the routine. THEN Donna rules it the lead/normative suite; Connie's
Rust suite becomes the drift-detector/secondary or retires. A MEASURED gate, not a flip.
EARN-CRITERION (refined, Vera): the honest bar is whether V3 stays INDEPENDENT under maintenance load — NOT
whether its coverage numbers match Connie's. Vera's subject is hand-maintained against moving prose while
Connie's reads the generated catalog live, so making V3 the lead merge gate creates pressure for every spec
change to redden V3 until a human re-reads prose — which either blocks the spec author or gets "fixed" by
someone copying the generated schema (an import-fence cannot catch a person reading the schema in another
window). That erosion is the real failure mode; the earn-criteria must measure independence-under-load.

### + Tool track (parallel)
The witness + obligation extractor + catalog become a clean, documented conformance TOOL runnable against any
BDP impl — productized next to the suite (fits the toolchain-graduation / going-public direction).

## Guardrails (Donna's constraints; held throughout)
- Do NOT time-slice Connie. V3 lives entirely on Vera's independent thread; Connie's Rust suite stays
  complete and great through the 14th and beyond.
- Protect the independence invariant (subject built to spec text).
- The lead cutover is EARNED and Donna-gated, never asserted.

## Owners / who holds what
- Donna: the move-5 lead gate; operator OK for the scheduled job; the go on the /// id: pass (given) and the
  cross-repo ordering of the short-form drop.
- Lydia: V3 arch sign-off + home; the /// id: obligation-stabilization (before final); canonical address (landed, #728).
- Brianna: the Stage-2 short-form DROP design call (stdlib/<op>).
- Connie: stays on the Rust suite; source of the shared obligation catalog (the comparison currency).
- Vera: builds & runs; holds the independence invariant.
- Audrey (TPM): tracks the path, measures parity, proposes earn-criteria, protects Connie's focus + invariant.

## What would unblock / accelerate (as of 2026-12-09)
- UNBLOCK — CLEARED for the skeleton. The canonical address Vera's witness needs is LANDED + STABLE: #728
  (path-from-root, /sys/packages/<binding>/<name>), holding on RC5 main after #749, and it will NOT move
  under the open short-form question (Lydia, verified). A skeleton addressing package ops via that path is
  unblocked TODAY. The ONLY piece that waits is a conditional branch asserting the ABSENCE of the old
  stdlib/<op> short-form — which waits on the short-form DROP (Brianna's design pen + Donna's cross-repo
  ordering), not on any wire ruling. Vera builds now; that one branch stays pending.
- ACCELERATE: (a) greenlight Lydia's V3 arch sign-off + home so move 4 isn't a later wait; (b) pick Vera's
  first foreign-impl target (neither-lineage, per move 3); (c) pre-OK the scheduled daily V3 run so there's
  no pause at skeleton-ready (~2 working days).
