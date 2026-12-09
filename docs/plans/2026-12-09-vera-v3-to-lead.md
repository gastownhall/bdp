# Vera / Conformance V3 — from standing up to the lead conformance suite + tool

Owner of this plan: Audrey (TPM). Status: DRAFT for co-edit by Donna, Lydia, Connie, Vera.
Date: 2026-12-09. Co-editable per the fleet's plans-via-PRs convention.

## Goal (Donna, 2026-12-09)
Vera's V3 stack becomes (1) part of the daily routine, and (2) eventually the LEAD conformance suite and
tool — side-by-side with Connie's Rust suite until it earns the lead, never a forced cutover.

## Where Vera is now
Registered (`vera`, launch/vera.md @ donnabox/agent-coordination). Holding read-only; nothing built — by
design. Artifacts staged in context/vera/: the D1-D7 proposal, the read-surface contract (every clause cited
to its `##` declaration = the independence artifact), and an independent obligation extractor + its RC4
output. One gate stands in front of building: Lydia's formal #727 ruling, which waits on Donna's direct
`/sys/packages` confirm to Lydia.

## The path (five moves + a tool track)

### 1. Unblock & build  (gate: Donna's /sys/packages confirm -> Lydia's #727)
On the ruling, Vera reads `call`-realizability and the dangle-only cascade boundary off `core.lumen` herself
(not inherited from the retired duplicate), then builds the subject skeleton over real HTTP in its own
process. ETA ~2 working days to skeleton from the ruling.

### 2. First independent green
The blind witness validates Vera's own python subject — built to the SPEC TEXT — over the wire against the
pinned generated schema + obligation catalog, emitting per-run obligation coverage. INDEPENDENCE INVARIANT:
the subject never derives from Connie's generator. That structural independence is the whole value.

### 3. Point it at a real foreign impl
Witness a live implementation blind over the wire — candidate targets: bdp-rs, `bd serve`/`connect`, or
chris-bot. This is where V3 earns trust and reaches the two obligations Connie's in-process loopback cannot:
`Vary` on content-negotiated reads (#709) and multi-chunk export framing (#713).

### 4. Into the daily routine
Home it (Lydia's call; likely gastownhall/bdp/conformance/) and schedule it on the hourly/nightly cadence,
side-by-side with Connie's Rust gate, emitting obligation coverage every run. Needs operator/Donna OK to
stand up the scheduled job. Achievable without disturbing Connie.

### 5. Earn the lead  (Donna's gate)
Run side-by-side until V3 demonstrably covers everything Connie's suite covers PLUS the obligations she
cannot reach, and holds stable across the routine. THEN Donna rules it the lead/normative suite; Connie's
Rust suite becomes the drift-detector/secondary or retires. A MEASURED-PARITY gate, not a flip. Audrey
brings the earn-criteria: coverage-superset + a stability window, with the shared obligation catalog as the
comparison currency.

### + Tool track (parallel)
The witness + obligation extractor + catalog become a clean, documented conformance TOOL runnable against
any BDP impl — productized next to the suite (fits the toolchain-graduation / going-public direction).

## Guardrails (Donna's constraints; held throughout)
- Do NOT time-slice Connie. V3 lives entirely on Vera's independent thread; Connie's Rust suite stays
  complete and great through the 14th and beyond.
- Protect the independence invariant (subject built to spec text).
- The lead cutover is EARNED and Donna-gated, never asserted.

## Owners / who holds what
- Donna: the /sys/packages confirm (unblocks move 1); the move-5 lead gate; operator OK for the scheduled job.
- Lydia: #727 ruling; V3 arch sign-off + home location.
- Connie: stays on the Rust suite; source of the shared obligation catalog (the comparison currency).
- Vera: builds & runs; holds the independence invariant.
- Audrey (TPM): tracks the path, measures parity, proposes earn-criteria, protects Connie's focus + invariant.

## What would unblock / accelerate (as of 2026-12-09)
- UNBLOCK (the one gate): Donna's direct /sys/packages confirm to Lydia -> formal #727 ruling.
- ACCELERATE: (a) greenlight Lydia's V3 arch sign-off + home alongside #727 so move 4 isn't a second wait;
  (b) pick Vera's first foreign-impl target now so she builds aimed at it; (c) pre-OK the scheduled daily V3
  run so there's no pause when the skeleton is ready (~2 working days after the ruling).
