# Vera / Conformance V3 — from standing up to the lead conformance suite + tool

Owner of this plan: Audrey (TPM). Status: DRAFT for co-edit by Donna, Lydia, Connie, Vera.
Date: 2026-12-09 (rev 3). Co-editable per the fleet's plans-via-PRs convention.

## Goal (Donna, 2026-12-09)
Vera's V3 stack becomes (1) part of the daily routine, and (2) eventually the LEAD conformance suite and
tool — side-by-side with Connie's Rust suite until it earns the lead, never a forced cutover.

## Where Vera is now
Registered (`vera`, launch/vera.md @ donnabox/agent-coordination). Artifacts staged in context/vera/. As of
2026-12-09 she is UNBLOCKED to start: V3 never needed the #727 ruling — it needs a PIN, and it has one (rc4).
At the rc4 pin there is exactly one address on offer (stdlib.callables.json declares `stdlib/reflect`,
byte-identical rc4↔main) and no ruling is required to begin. Adopting #728/main's address would be a deliberate
RE-PIN onto a regenerated population (obligations 122→132, specs/generated regenerated) — a D3 decision, not a
free parameter — so it is NOT required to start.

## The path (five moves + a tool track)

### 1. Build the subject skeleton — UNBLOCKED at the rc4 pin (2026-12-09)
Vera reads `call`-realizability and the dangle-only cascade boundary off `core.lumen` herself, then builds the
subject skeleton over real HTTP in its own process, at the rc4 pin. To build DEEP she needs three rulings from
Lydia on her own design proposals (they shape the subject's code): D1 (home), D2 (strong-vs-weak independence
fence), D4 (create-to-seed vs fixture). She can start now; those three let her go in earnest. ETA ~2 working
days to skeleton.

### 2. First independent green
The blind witness validates Vera's own python subject — built to the SPEC TEXT — over the wire against the
pinned generated schema + obligation catalog, emitting per-run obligation coverage. INDEPENDENCE INVARIANT:
the subject never derives from Connie's generator. That structural independence is the whole value.

### 3. Point it at a GENUINELY foreign impl
Witness a live implementation blind over the wire. "Foreign" must mean shares lineage with NEITHER subject:
bdp-rs is vendored into Connie's conformance subject, so V3-vs-bdp-rs is foreign to Vera's subject but shares
lineage with Connie's and proves less than it appears. A clean foreign witness shares lineage with neither.
This is where V3 reaches the two obligations Connie's in-process loopback cannot: `Vary` on content-negotiated
reads (#709) and multi-chunk export framing (#713). Pin the foreign-ness definition before scoring.

### 4. Into the daily routine
Home it (Lydia's call; likely gastownhall/bdp/conformance/) and schedule it on the hourly/nightly cadence,
side-by-side with Connie's Rust gate, emitting obligation coverage every run. Needs operator/Donna OK for the job.
DEPENDENCY for the coverage TREND: obligation keys must be stable across pins. Keyed by TEXT they are not (Vera
measured: only 57/85 original obligations survive to rc4; most loss is rewording). Fix — extend `/// id:`
(already live in core.lumen) to obligations — is Lydia's spec item, with Donna's go to land it BEFORE 0.2.3 final.

### 5. Earn the lead  (Donna's gate)
Run side-by-side until V3 covers everything Connie's suite covers PLUS the obligations she cannot reach, stable
across the routine. THEN Donna rules it the lead/normative suite; Connie's Rust suite becomes drift-detector or
retires. A MEASURED gate, not a flip.
EARN-CRITERION (refined, Vera): the honest bar is whether V3 stays INDEPENDENT under maintenance load — NOT
number-parity with Connie. Vera's subject is hand-maintained against moving prose while Connie's reads the
generated catalog live, so making V3 the lead merge gate pressures every spec change to redden V3 until a human
re-reads prose — which blocks the author or gets "fixed" by copying the generated schema (an import-fence can't
catch a person reading the schema in another window). That erosion is the real failure mode.

### + Tool track (parallel)
The witness + obligation extractor + catalog become a clean, documented conformance TOOL runnable against any
BDP impl — productized next to the suite (toolchain-graduation / going-public).

## Guardrails (Donna's constraints; held throughout)
- Do NOT time-slice Connie. V3 lives on Vera's independent thread; Connie's Rust suite stays complete + great.
- Protect the independence invariant (subject built to spec text).
- The lead cutover is EARNED and Donna-gated, never asserted.

## Owners / who holds what
- Donna: move-5 lead gate; operator OK for the scheduled job; the go on /// id' (given); cross-repo ordering of
  the short-form drop.
- Lydia: V3 arch D1/D2/D4 rulings + home; the member-identity-vs-wire-address clarification; the /// id' pass.
- Brianna: Stage-2 short-form DROP design call — MADE (drop, no alias; agrees with Rachel's #728 D1/D2).
- Connie: stays on the Rust suite; source of the shared obligation catalog (comparison currency).
- Vera: builds & runs at the rc4 pin; holds the independence invariant.
- Audrey (TPM): tracks the path, measures parity, proposes earn-criteria, protects Connie's focus + invariant.

## Open gates (as of 2026-12-09)
- Vera's deep build: Lydia to rule D1 (home) / D2 (fence) / D4 (seed-vs-fixture) + the member-identity question.
- Coverage trend: the /// id' obligation-stabilization before 0.2.3 final (Lydia; Donna's go given).
- Short-form drop: Brianna called it (drop); Donna to order the cross-repo break (v0 addresses + chris-bot).
- Accelerators: greenlight Lydia's arch sign-off + home; pick a neither-lineage foreign target; pre-OK the job.
