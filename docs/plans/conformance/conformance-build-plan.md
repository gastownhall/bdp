# BDP Conformance — Staged Build Plan

**Status:** Draft — *informational, post-ratification.* This plan sequences the build of the apparatus proposed in [`conformance-architecture.md`](../../design/conformance-architecture.md). It changes no design decision; it only orders them into milestones with explicit entrance/exit criteria. **No milestone starts until the proposal is ratified** (the proposal's own standing rule).

**Companion.** A sibling staged plan for the Lumen conformance effort sequences on its own track; the two are coherent, not interleaved. Milestone numbers here are `bdp-conformance-dev0 … dev5`; the Lumen plan's `lumen-0.3.0-dev0 …` form an independent track with different per-milestone meaning, so qualify them when co-spoken.

---

## Gating, up front

- **dev0 cannot start until the proposal is ratified** — which is itself gated on circulating the proposal to Brian, folding his product-side input, then broader review. Ratification is the entrance gate to the whole plan.
- **dev4 (packs) is gated on a core-wire ruling** still open: whether a non-primitive op may declare its own outcome status (problem-code / `201` / `202`), and the Problem-vs-Reply outcome taxonomy for core's own `call`-409 (proposal §7/§10). This is the core fault/outcome owner's call, under the RC core-wire freeze — it must land before the first fault-bearing pack, not before dev0.
- **The v0.1 estate retirement** (TS estate, the current Rust suite) is a *separate, independent* effort that neither gates nor is gated by this plan; align at teardown so anchors and the old conformance document are removed cleanly.

## The ordering rationale

The sequence is forced by the proposal's own epistemics, not by convenience:

1. **Fidelity first** (§2): the generated catalog is the yardstick every downstream verdict inherits, so an unproven generator makes every later green meaningless. Nothing is witnessed against an unproven catalog.
2. **Realizability before independence** (§6): a naive in-repo witness (T0) shows the corpus is *achievable* — but only self-agreement.
3. **Independence closes the core gap** (§7, ruling #7): core's independence gap is the *widest*, and only a corpus-blind cleanroom (T2) closes it. **The core phase completes on a passing core-T2, not on core-T0-green.**
4. **Realism and packs ride on a de-tainted substrate** (§10): engineering realism (T1), the published interface, packs, and client conformance all come *after* core is independently witnessed.

---

## Milestone spine

| Milestone | Goal (one line) | Closes |
|---|---|---|
| **dev0** | Catalog generator fidelity + static self-consistency (a1) | the yardstick is trustworthy |
| **dev1** | Core T0 witness + runner + realizability (a2) + subject seam (b) | the core corpus is achievable |
| **dev2** | Core independence: a corpus-blind cleanroom (T2) | **core phase complete** (ruling #7) |
| **dev3** | Engineering realism (T1) + published release interface + gateway subject | verdicts are reproducible & pinnable |
| **dev4** | Pack loader + first fault-bearing pack (issue) + pack hardening | the extension model works |
| **dev5** | Client conformance (phase 2) + cleanroom fleet breadth | clients validated; decorrelation grows |

dev0→dev2 are strictly sequential (each witnesses against the prior). dev3 and dev5 can overlap once dev2 is green; dev4 waits on dev3 **and** the core-wire ruling above.

---

## dev0 — Catalog fidelity + self-consistency

**Entrance:** proposal ratified; the three executables' repo home decided.

**Scope:** the catalog generator emits the normative trio (OpenAPI + JSON Schema + normative markdown) from `core.lumen`, drift-gated; first-class **fidelity tests** — golden Lumen→catalog fragments across all three outputs, outputs validated against the OpenAPI / JSON-Schema meta-schemas, property/round-trip coverage of the constructs most easily mis-lowered, and the verbatim one-block-to-one-block completeness check. Known lowering gaps closed and locked (`rel<F,T>` drop; union `is`-base emitted unlowered). The standing syntactic two-sided witness kept and scoped per §3.1 (it witnesses the operation/fault-status enumeration today). The gate's **declaration→obligation cross-check** lands here (mechanical: every declared op/fault/transition maps to ≥1 obligation or is marked obligation-free).

**Exit:** generator fidelity green across all three outputs; a1 self-consistency gate green with no subject; declaration→obligation cross-check green; the known lowering gaps closed with locking tests. No witness implementation yet.

## dev1 — Core T0 witness + runner + realizability

**Entrance:** dev0 exit green (you cannot witness against an unproven catalog).

**Scope:** a naive, wire-only Python core witness built **from the catalog**, fully severed from the reference implementation; the runner `conform <url>`; the spec-owned core case corpus, authored from the catalog with clause-citation derivation traces and the no-snapshot provenance lint. The witness keeps the observable concurrency *semantics* (atomic conditional writes, revision guards) while stripping the concurrency *machinery*. The semantic-surface (Lumen→markdown) obligation enumerator is added alongside the source one, with a set-equality two-sided witness. The **mutation harness** is mechanized per sub-obligation against T0.

**Exit:** T0 passes the whole core corpus (realizability); the runner validates T0 and a foreign stub through the *identical* path with no branch on subject identity (subject-agnostic invariant green); the semantic two-sided witness green; every core sub-obligation has ≥1 caught mutant; provenance lint green. Genuine-race behavior is explicitly **not** in scope here — it is dev3 (T1).

## dev2 — Core independence (the core-phase gate)

**Entrance:** dev1 exit green.

**Scope:** a **corpus-blind, second-language cleanroom** core implementation — its author reads the catalog + a generic architecture note only, never the corpus. The runner replays the core corpus against T2 as an ordinary subject. Every divergence is dispositioned before fixing (spec-ambiguity / corpus-bug / impl-bug / harness-bug) and each implementer's and corpus author's **initial independent reading is archived immutably** before any convergence.

**Exit — this declares the CORE PHASE complete (ruling #7):** core-T2 passes the core corpus with every divergence dispositioned and fixed on the right artifact; initial independent readings archived. A `spec-ambiguity` disposition is **not** self-resolved by the cleanroom or corpus author — it routes to the spec owner (→ Donna for a ruling), and the fix lands only after the ruling, so a genuine spec hole cannot be silently patched on the corpus. If T2 cost forces a slip, the claim is downgraded honestly ("core phase proves realizability only; independence to follow") rather than declaring the phase done on T0-green.

## dev3 — Engineering realism, published interface, gateway subject

**Entrance:** dev2 exit green (core independently witnessed).

**Scope:** the reference implementation's backends wired as **T1** subjects over the runner, exercising genuine-concurrency behavior T0 cannot reach (racing writers, revision guards under contention) and restart-persistence. The **release manifest + compatibility policy** stood up — a manifest binding content identities of the catalog, corpus, coverage/obligation list, and runner + assertion-library versions, with semver-style additive-vs-breaking classification and stale-pin detection. The catalog's content-identity **is** the existing core-only `BDP_SPEC_REVISION` stamp (`canonical-spec-revision.mjs`, invariant across pack moves) — optionally a superset also pinning corpus + runner + assertion-lib — never a second competing revision scheme. The **subject execution contract** implemented: capabilities from the subject's discovery surface; base URL / auth / seeding / inter-case reset in a runner-side config, with a config fallback for subjects lacking discovery. At least one **gateway-fronted** subject validated (contract-conformance scope, with the T1 caveat for its consistency/concurrency behavior).

**Exit:** T1 backends green over the wire including concurrency races; a tagged release emits a manifest; a downstream consumer can pin a release and validate against it; ≥1 gateway subject validated through the subject-agnostic seam.

## dev4 — Packs: loader + first fault-bearing pack

**Entrance:** dev3 exit green **and** the core-wire ruling on pack outcomes + the Problem-vs-Reply taxonomy landed (tracked at `gastownhall/bdp#638`).

**Scope:** the Python pack loader and the language-neutral declared pack contract; the first real pack (issue) authored under the §8 independence discipline — independent implementer (bodies from the rendered markdown, blind to the corpus) and a blind corpus. Per-loaded-catalog obligation/fault denominator. The sub-obligation authoring contract applied at the pack **hardening gate** (ratchet, not tax). The Problem-vs-Reply outcome identity live in the gate.

**Exit:** the issue pack passes under T0 and a corpus-blind T2 with independent implementer and corpus; per-pack denominator green; the pack is declared *stable* only after the decorrelated reader (T2) agrees.

## dev5 — Client conformance + fleet breadth

**Entrance:** dev2 green (core stable); can overlap dev3/dev4.

**Scope:** a **controllable scripted wire-peer** for client conformance — asserting the client's outgoing requests against the catalog and serving scripted incoming sequences (faults, a revision carried forward, an ordered changefeed, a retire→410). The static spec-derived mock kept as the shape-only floor. A **diverse cleanroom fleet** (more languages / guidance variants) grown for decorrelation. The success-criterion metrics X (hours) and Y (dollars) baselined on the first cleanroom build and put on a re-measure cadence.

**Exit:** ≥1 subject client validated against the scripted peer; a fleet of ≥2 decorrelated cleanrooms; X/Y baselined with a trend cadence.

---

## Cross-cutting (continuous, not a milestone)

- **Finish the sever (~5%):** re-express or rehome the gate guards that read subject *source* for HTTP-binding assertions, onto the catalog/wire. Lands opportunistically across dev0–dev3; tracked from the proposal's §10.
- **v0.1 estate retirement alignment:** confirm the new design inherits none of the estate's unverified fixture corpuses; align anchor/document removal at the estate teardown.
- **Divergence ledger:** the §8 disposition records and archived initial readings accumulate from dev2 onward and are themselves part of the independence evidence.
