# BDP Conformance Architecture — Decision Proposal

**Status:** Draft for review — *not ratified.* Circulate for review, then a review council, before any implementation.

**Scope:** Where BDP's conformance machinery, reference witness, and test corpus live, and how we validate (a) that the spec is sound, (b) a subject service, (c) a subject client.

**Companion effort (forthcoming).** A sibling conformance plan for Lumen — the specification language these catalogs are generated from — is being drafted separately on the same independence principles. It is tracked on its own and does not gate this one; the two are deliberately coherent, not identical.

---

## 1. Problem

Today the spec repo (`gastownhall/bdp`) carries a conformance apparatus whose subject is a **vendored copy of the reference implementation's crates** (`donnabox/bdp-rs`). That creates three difficulties:

- **Two "conformance" trees** (a Rust one in the spec repo, a legacy one in the retiring v0.1 estate) that confuse readers about which is authoritative.
- **One implementation wearing three hats** — it is simultaneously the *subject* under test, the *reference/oracle* the suite trusts, and (likely) the *source of the corpus's expected values*. When all three are one codebase, a green suite means only that the implementation agrees with itself.
- **No clear answer** to where the protocol types and wire binding should originate, or how to validate a client as opposed to a server.

## 2. The taint we are removing

"The suite is green" has been carrying more weight than it earns:

- The **subject** is the reference implementation (vendored).
- The **reference service / oracle** is built on the same vendored crates — so the thing meant to witness correctness cannot catch a bug it shares with the subject.
- The **corpus's expected values** have unverified provenance; if they were captured from the implementation's output rather than authored from the spec, every quirk of the implementation is enshrined as "correct."

This is not hypothetical: there is at least one recorded case where the implementation's own client and server agreed on a wire shape that was *not* the spec's, and only an outside reader caught it.

### The normative specification catalog

Everything downstream derives not from "the spec" loosely, but from a specific generated trio:

- **OpenAPI** and **JSON Schema** — the *syntactic* contract (shapes, routes, status codes, fault envelopes).
- **The normative markdown** (`<spec>.md`) — the *semantic* contract (the normative requirements: state transitions, revision rules, ordering, idempotency, retirement). OpenAPI and JSON Schema cannot carry these.

`core.lumen` (and each pack's Lumen) is the single **source**; the generator emits the catalog from it. **The generated catalog is normative** — if it ever disagrees with the Lumen source, that is a *generator / tool bug*, not a spec ambiguity. Witnesses, implementers, and corpus authors all derive from the catalog.

That principle lands slightly differently on each half. The **syntactic** artifacts (OpenAPI / JSON Schema) are *derived* from the declarations, so a disagreement is a **lowering** bug. The **semantic** markdown *renders* the human-authored normative prose, so a disagreement there is a **rendering** bug — the normative content itself is authored, and if the prose is wrong or ambiguous that is a *spec* bug, caught by review rather than by the generator. Either way, the generated catalog is what everything downstream reads.

The single firebreak is therefore the **catalog generator** itself. Its fidelity — lowering for the schemas (Lumen → OpenAPI/JSON Schema) *and* rendering for the semantics (Lumen → normative markdown) — is unproven, and if any lowering was ever tuned to match the implementation's wire rather than derived from the Lumen, even "spec-derived" is a fiction. **Proving generator fidelity is the highest-leverage de-tainting step:** it is the yardstick every downstream verdict inherits.

## 3. Decision — the spec repo owns the conformance machinery

The spec repo owns three executables plus a data corpus, and **none of them links the reference implementation or any implementation-side trait.** They speak only the wire (HTTP/JSON) and the generated catalog:

1. **Catalog generator** — `core.lumen` (+ pack declarations) → the normative catalog: **OpenAPI + JSON Schema + normative markdown**, drift-gated. Load-bearing: it is the yardstick for every verdict, so it ships with first-class **fidelity tests** (golden Lumen→catalog fragments across all three outputs; schemas validated against the OpenAPI / JSON-Schema meta-schemas; property/round-trip coverage of the constructs most easily mis-lowered; and a completeness check that every authored normative block renders to exactly one block, verbatim — a mechanical property. *Unambiguity* is a separate review/council property a renderer cannot verify, and a green fidelity test is never evidence of it). One half of this already exists on the current gate: a standing two-sided witness checks that the **operation and fault-status enumeration** read from the generated OpenAPI equals an independent re-derivation of it from the Lumen lowering, with no code shared with the generator — so **that enumeration's fidelity is witnessed today**. It does *not* yet witness the remaining syntactic surface — routes, methods, parameter and header shapes, and body / result JSON-Schema content — nor is the re-deriving author guaranteed **wire-blind**; closing both is part of the greenfield work below. The greenfield half is **semantic-surface (Lumen → markdown) fidelity**, which is also what gates the obligation dimension below.
2. **Gate** — reads the generated catalog to compute the coverage *denominator* and checks the corpus covers it, along two dimensions. The **fault surface** — keyed on (operation, status, **problem-code**), not (operation, status) alone, since one status carries distinct faults (a single `400` may be `invalid-parameter` or `capability-not-supported`) and core already maintains a problem-code registry for exactly this — proves a row is *covered*. The **obligation surface** (every normative requirement) must both **enumerate from the catalog** (per *loaded* catalog once packs carry obligations — see §7 / §10) and **bind each obligation to an executed case** that fires its trigger — because enumeration alone counts *shape*, not *reach*: a counted obligation can read "covered" by a case that never exercises it. The binding has teeth only if the bound case is **falsifiable**: against a witness mutated to violate the obligation, the bound case must go red. Firing a trigger is not enough — a case can fire it and still assert nothing that would fail if the obligation were violated (an assertion on the wrong side, or an arm that cannot execute, is honest by accident). (On the current gate the obligation surface enumerates from the Lumen *source* as a stand-in; moving it to read the normative markdown is blocked on that generator existing and being fidelity-proven. When the markdown enumerator is added it must **not** retire the source one: keep both, assert the two sets identical with no shared code — the exact mirror of the syntactic two-sided witness — or a rendering drop silently shrinks the denominator, which reads as "nothing left to cover." The count stays an **exact pin, not a floor**; a floor is exactly the shape that survives the change it exists to report.) Static; no subject.
3. **Runner** (`conform <url>`) — replays the spec-owned case corpus against a target over HTTP and validates each response against the *live* JSON Schema plus the case's behavioral assertion. One tool validates any subject service, and is also the engine of realizability checking.

Plus the **case corpus**: spec-owned data, easy to read, analyze, and contribute to.

**The catalog and coverage list are a published interface.** The normative catalog (OpenAPI + JSON Schema + normative markdown) and the gate's coverage / obligation list are **versioned, pinnable, consumable artifacts** — the project's published conformance interface, not internal build scratch. A downstream pipeline consumes them and **pins them at a release tag** (never a moving branch), then validates against that pin; this is what lets an external effort build on our verdicts without re-deriving them, and it is the single surface across which separately-owned conformance efforts stay coherent. Pinning rather than tracking head is the discipline on **both** sides of that interface.

**Buy vs build.** Reuse off-the-shelf tooling for the generic layer — an OpenAPI self-validity linter (for a1 below), and a property-based contract fuzzer pointed at a URL for schema/shape conformance and free fuzz coverage. Build ourselves only what is BDP-specific: the case corpus, the behavioral/semantic assertions (revisions, retire→410, idempotency, changefeed ordering, capability gating — none of which is expressible in plain OpenAPI), and the generator's Lumen→catalog fidelity. **Generic contract tools validate the *contract*; they never validate BDP *semantics.***

**Capability gating and skips.** A subject advertises which operations it implements; an operation it declines by that advertisement is **allowed-unsupported** — counted as a skip, never a conformance failure (a backend that cannot, say, do conditional writes is conformant, not broken). *Allowed-unsupported* and *skipped* name the same state; we fix the term once so every consumer of the coverage list reads it identically. A silent skip is how coverage quietly rots, so the gate tracks the **skip delta** against the catalog denominator — a rise in skips is reported, never absorbed — and a declined operation must be a **typed, advertised** refusal, not an arbitrary error.

## 4. The reference witness

Realizability — *can the spec actually be satisfied?* — cannot be shown from artifacts derived from the spec. It needs a **witness**: one behaving implementation that passes the whole corpus. The witness:

- is a **separate, naive, wire-only server written in the spec repo**, implemented **from the normative catalog** (the OpenAPI + JSON Schema + normative markdown defined above) — never from the corpus's answers, which would be circular, and never from an existing implementation;
- is **fully severed** from the reference implementation — no shared types, no shared trait, no vendoring in either direction, no bridging shim. The two repos touch at exactly three surfaces: the **spec**, the **wire**, and the **corpus**;
- is **bare-bones**: strip all *engineering* (durability, performance, the concurrency *machinery* of parallelism and locking-for-throughput, storage-polymorphism, event-sourcing-as-architecture) but keep the *semantics* **complete** — every operation, fault, and state transition, **including the observable concurrency *semantics*** such as atomic conditional writes and revision guards (a witness may serialize every commit internally and still implement the conditional-write contract). What a serial witness **cannot** reach is behavior that manifests only under genuine concurrency — racing writers contending for one revision — and that is **T1's** job (§5), not a gap in T0's semantics. A partial or stateless fixture can neither witness realizability nor catch an unachievable corpus case;
- is written in the **same language as the generator** (Python), so the spec repo builds no second toolchain.

"Black box" is a property of the **runner's seam** — the runner validates this in-repo witness over the wire, exactly as it validates a foreign server, never by reaching into its internals — *not* a statement about where source lives. That is what keeps the runner able to validate a non-Python, third-party subject unchanged. This is a **tested invariant, not a courtesy**: a standing check exercises the in-repo witness and a foreign subject through the *identical* runner path, with no branch on subject identity, so subject-agnosticism is witnessed by construction rather than asserted of the runner's source.

## 5. Three-tier witness

Independence and cadence trade off; use a tier for each job rather than choosing once:

| Tier | What | Cadence | Independence |
|---|---|---|---|
| **T0** | naive in-repo witness (from the spec) | CI / per-PR | not taint-free (same authors) |
| **T1** | the reference implementation's backends, over the wire | CI or nightly | none (co-developed) — value is engineering realism |
| **T2** | a cleanroom implementation in a second language (e.g. Go), built only from spec + corpus + a *generic* architecture note | nightly breadth | taint-free |

**Why T1 can never become T2.** Cleanroom-ness is a property of *authoring history*, not of code. The reference implementation was co-developed with the spec — its reading is causally entangled with the choices the spec records — so it cannot be an independent reading, and no amount of editing recovers that. Fresh independence comes only from fresh authorship that saw nothing but the catalog and corpus. That argues for one or more **sister cleanroom repos**, and a *diverse* fleet is strictly stronger: different languages and different guidance **decorrelate** the implementers' shared blind spots, so agreement across the fleet is real evidence of unambiguity and divergence localizes it. The fleet is affordable precisely because implementations are disposable (see the success criterion): start with one, add languages and guidance variants as the spec matures. T1's distinct value is not independence but **engineering realism** — real storage, concurrency, and durability exercise wire behaviors a naive T0 cannot, such as concurrent revision-guard races; the table names the instrument accordingly.

T0 witnesses *realizability* every commit; T2 witnesses *independent readability* — a cleanroom implementation passing means the spec is readable by someone who was not in the room. One cleanroom passing is evidence *toward* ambiguity-freedom, not a proof of it: only **convergence across a diverse fleet** (with any divergence localizing the ambiguity) builds that evidence, which is why the fleet — not a single cleanroom — is the ambiguity instrument. **Caveat for T2:** keep the architecture note to *what BDP is*, never *how to build it* — an over-specified note re-imports the authors' mental model and forfeits the independence it was built to buy.

**Success criterion.** The operational test that this whole design is working: a competent agent can build a *fresh, passing* implementation from the spec and corpus **alone** in **O(X hours)** with a reasonable token budget (**O(Y dollars)**). X and Y are **tracked metrics, not fixed targets**: baseline both on the first cleanroom build, re-measure on a regular cadence, and watch the *trend* — a rising X or Y is an early warning that spec quality is slipping. Y (cost) is the harder of the two to quantify and needs a defined measure, but dollars are the most *visceral* reading of how hard the spec is to build against, so it is worth pinning down.

Cheap cleanroom-buildability is both the goal and a standing regression test on spec quality — and it is why implementations here are deliberately **disposable**: when regeneration is this cheap, you preserve the spec's *buildability*, not any given implementation. (This is the standard the retiring v0.1 implementations are measured against, and why letting them go costs nothing.)

## 6. Validating the spec, a service, and a client

- **(a1) Self-consistency** — generator + gate, static, no subject.
- **(a2) Realizability** — run the runner against the T0 witness; green demonstrates the corpus is **achievable** (some implementation can satisfy every case exercised) — evidence the spec is satisfiable *to the extent the corpus reaches it*, never a blanket satisfiability proof. It does **not** prove the corpus *correct*: against a T0 that shares a reading with the corpus, a case encoding a shared misreading still passes against a witness encoding the same misreading. Corpus *correctness* is witnessed by review and by **T2 divergence**, never by T0-green — the taint this document purges must not survive in its own success claim. So **(a) genuinely needs the (b) machinery**, pointed at our own witness.
- **(b) A subject service** — the runner pointed at its URL; no reference needed (the subject *is* the service). The subject may be a native server or a **gateway** that fronts some other store by translating our wire onto it; over the wire the runner cannot tell the two apart, and must not — a gateway-fronted subject is just another URL, and validating one is the same act, through the same subject-agnostic seam (§4), as validating any foreign server. A real integration gateway is therefore a first-class conformance subject, not a special case. **Caveat — what a wire replay does and does not witness.** A corpus replayed over the wire witnesses only *contract conformance*: that the subject's responses match the catalog for the cases exercised. It does **not** witness the consistency and concurrency behavior where a gateway most often fails — a racing writer, a revision guard under contention, a translation correct in isolation but not under load — which need a **T1-class** exercise against the fronted store, not a static replay. A bare URL also under-defines the subject: reproducing a verdict needs the subject's advertised capabilities and whatever state or fixtures its cases assume. Pinning down that **subject execution contract** is open design work.
- **(c) A subject client** — **phase 2.** A client has no uniform surface, so it needs a spec-derived mock service (canned, schema-correct responses) plus language-specific client scenarios. This is exactly where an OpenAPI-derived *static* service belongs: it cannot witness realizability (no state machine to be caught in a contradiction), but it is the ideal stable surface to exercise a client against.

## 7. Core vs packs — a hard distinction

**`core.lumen` is authored in the same Lumen as any pack — but it is special in *what* it declares.** It is the only spec that defines the actual HTTP/JSON protocol itself: the fixed JSON envelopes, the fault model, and the **primitive operations**. It is the **substrate.** The difference from a pack is not *how* it is authored but what its declarations mean for the wire: a pack's operations project onto the wire **mechanically** (its schemas drop into core's fixed envelopes), whereas core's **primitive** operations are exactly the ones whose HTTP projection is **not** mechanical — and that projection *is* a large part of both the spec and what conformance must check.

Core is therefore a **pseudo-pack**: uniform at the *declaration / catalog* layer (the generator, gate, and runner read its types and operations the same way they read any pack's), but special at the *projection and implementation* layer, because it *is* the machinery. In the witness, core is **hand-written protocol code**, not generated-scaffolding-plus-filled-bodies.

Every **other pack** contributes **only JSON Schema for Body / Parameter / Result / Event values — zero HTTP specifics** — riding inside core's fixed envelopes over core's fixed protocol. A pack never touches routing, status codes, or envelopes.

**Open — do packs declare problem-codes?** A pack adds no new routes, methods, status codes, or envelope members. What is *unsettled* is whether a pack operation may declare its own **problem-codes** — pack-specific fault semantics *inside* core's fixed status and envelope. If it may, "zero HTTP specifics" refines to "zero new routes / methods / status-codes / envelope-members; a pack MAY declare the problem-codes its operations raise," and the gate's obligation/fault denominator becomes **per-loaded-catalog** (core + each pack), not core-only — which changes what the gate measures. Logged as an open item in §10.

**Runtime reflection is not core.** Discovery of the available types, operations, and channels — a *runtime* catalog a client can query — is not a core primitive; it is one of the first stdlib packs, riding on core's envelopes like any other. (The word *catalog* elsewhere in this document means the build-time **normative catalog** of §2 — a different thing from a runtime discovery surface.) Reflection is the clean worked example of the split: it adds schemas and handlers, not a single new HTTP primitive or envelope.

**Consequence:** the pack-authoring pipeline in §8 applies to **packs, not to core**. Core's implementation is a reference of the protocol itself; it is de-tainted by the *independence instruments that apply to it* — a **blind corpus** and a **cleanroom second implementation (T2)** — but **not** by an independent body-writer: core has no generated scaffolding for one to fill (its witness is hand-written protocol code, above), so core-T0 is same-mind, as the gap named below spells out. Nor is it de-tainted by the generate-and-fill mechanics, which assume a declarative data-shape surface that core does not have.

**Core's independence gap is the largest, and only T2 closes it.** Because core's T0 witness is hand-written protocol code — typically by the same mind that authored core's prose — core-T0 is self-agreement end to end: one reading of the spec, confirmed by that same reading's code. For core specifically, T0 proves only that the protocol code runs and the corpus is internally satisfiable; it witnesses neither core's unambiguity nor its agreement with an *independent* reading. That is **T2's exclusive job for core** — so the independence gap is widest exactly at the substrate every pack rides on. (A pack's T0 is milder: its body is written from the rendered markdown against generated scaffolding, one remove from the prose author.)

## 8. Pack authoring and the independence discipline

Roles are split so that independence is manufactured at authoring time:

- **Spec author** writes: the declarations (syntax) and normative blocks (semantics), plus a **blind baseline corpus** — expected behavior derived from the spec/intent, never snapshotted from any implementation's output.
- **Build machinery** generates: the normative catalog — OpenAPI + JSON Schema + the normative markdown (where the semantics live) — and the Python *support code* (DTOs, operation signatures, fault enums, channel plumbing — the handler surface). Everything derivable is generated.
- **An independent implementer** writes: only the Python handler **bodies** (operation logic and channel emission), against the generated scaffolding, from the normative markdown — and **blind to the corpus** (implement from the spec, not to the test).

For non-trivial packs (e.g. issue), the spec will not be complete enough to *fully* generate the bodies, and that is expected: the spec fixes **observable behavior**, not implementation. Scaffolding is generated; the bodies carry genuine implementation freedom below the observable contract, and the corpus is what pins that contract. Full code-generation is a north star, not a precondition.

**Blindness is symmetric** — the corpus author is blind to any implementation; the implementer is blind to the corpus. That symmetry is what makes each a genuine check on the other.

**The semantic roles read only the catalog.** Implementers and corpus authors derive behavior from the normative catalog — never from an existing implementation (ours, a foreign subject's, or a **downstream consumer's** — a product that pins and builds on our catalog is still an implementation, and its reading of the spec is not a source for ours), and never from design discussion *about* the spec (including the conversation that produced this document). Inspecting or reverse-engineering an implementation — to learn how to bind a wire, or how a downstream consumer uses the catalog — is legitimate **interop and design intel**; it tells us what to build and how to bind, and it is **never** a semantic source for the catalog or the corpus. Routing implementation-derived behavior into either re-imports exactly the readings the independence discipline exists to exclude, and it does so whichever implementation it came from — a downstream consumer's included. Design discussion is the rulebook for *how* the harness is built, not what the spec *means*. The builders of the *machinery* (generator, gate, runner, loader) may read this document freely — it is spec-agnostic plumbing.

**Optional two-corpus hardening.** A second, independently-authored corpus can run alongside the spec author's. A test is a real cross-check only when the corpus author differs from the implementer. Each instrument catches a distinct failure class:

- two blind corpuses disagreeing → **spec ambiguity** (two honest readers diverge);
- a behaving implementation passing a corpus → **realizability** and corpus-achievability;
- a cleanroom second implementation → **cleanroom-readability**.

Run them and iterate to agreement; every divergence found is a spec defect fixed.

**Is the corpus part of the spec?** Yes — but *earned, not declared.* It is normative in that conformance is defined against it, yet subordinate to the prose as the *rule*: if corpus and prose disagree, the prose wins and one of them has a bug. The dual-blind, iterate-to-agreement process is what *earns* the corpus its normative standing; declaring it normative by fiat merely blesses one reading.

**Ratchet, not tax.** Early, fast development runs on one corpus and one implementation. The dual-blind-corpus + independent-implementer rigor is the **hardening gate** applied before a pack (or profile) is declared stable.

## 9. Relationship to the v0.1 estate retirement

This apparatus is the **successor to both of today's conformance estates**, not just one. The dead **v0.1 estate** is removed outright. The **current Rust-based suite** (the vendored-subject apparatus of §1–§2) is superseded too: its tainted structure — one implementation as subject, oracle, and corpus source — is exactly what this design dismantles, even as a few of its instruments that already point the right way (the independent two-sided witness on the current gate, §3.1) carry forward into it. Both of today's estates become stale legacy once the new system has proven itself out; neither is permanent. The v0.1 retirement is a **separate, independent** effort that does not gate this design, nor vice versa; when implementation begins, align with that teardown so the old conformance document and its anchors are removed cleanly.

**The retiring TypeScript in-memory implementation.** Let it retire with the estate. It is a v0.1 implementation, coupled to the code being removed, and it is preserved in git history — so nothing is lost by deleting it now. It is *not* a candidate for the T0 witness (Python is chosen for toolchain unity with the generator), and it must *not* be ported into T0: copying an existing implementation would import both its v0.1 assumptions and whatever taint its history carries, and would break T0's from-spec independence. Its one potential value is as an additional *independent subject* at T1/T2 — but a v0.1 implementation of unverified independence is a weaker instrument than a fresh second-language cleanroom. Revive it only if a quick check shows it was genuinely cleanroom-authored from the spec *and* is cheap to bring to current wire; otherwise let it go and recover from history only if that case firms up.

## 10. Open items and sequencing

**Resolved:** generic-vs-per-pack (per-pack domain code); source-vs-binary witness (source, co-located, severed); witness language (Python); the generated catalog is normative (a disagreement with the Lumen source is a tool bug).

**Still open:**

- **The Python Pack Loader** — the fixture's mechanism for loading a pack's handler (what it receives, what it returns, how it emits channel events and raises faults). Distinct from the **pack's language-neutral declared contract** (the ops, channels, schemas, and semantics a pack exposes): the declared contract is the ecosystem's extension model — every implementation reads it and provides *its own* loader. Both can be designed against the first real pack.
- **The taint, located.** For the current Rust suite the sharpest form is already *resolved*: there is no snapshot/golden pipeline, and the expected values are hand-authored from the spec (each citing its normative clause), so corpus provenance is "authored, not snapshotted" — no effort needed there. The real open taint is **subject identity**: the only subject is the reference implementation, with no foreign subject, so a green case proves only that *that* implementation satisfies a spec-reader's assertion. The remedy is subject-independence — a foreign/cleanroom subject under the same runner (T2) — not re-authoring goldens that do not exist. Separately, confirm the new design **inherits none** of the retiring v0.1 estate's unverified fixture corpuses.
- **Finish the sever (it is ~95%, not 100%).** A structural slice of the current gate reads the *implementation's* source to make assertions about the HTTP binding. Under the severed architecture those guards must be re-expressed against the catalog/wire or rehomed out of the gate. A concrete live instance: the gate's anchor-citation resolver requires source comments in the subject/gate to cite valid spec anchors — the gate asserting over subject *source*. Short-term those citations repoint to the catalog's relocated anchors; the severed end-state moves such assertions out of subject source entirely — to catalog/wire, or out of the gate.
- **Do packs declare problem-codes?** (§7) If yes, the gate's obligation/fault enumeration spans core + each loaded pack's catalog, not core alone, and the fault surface's problem-code dimension (§3.2) is per-pack. This fixes the denominator's *scope*; settle before the first fault-bearing pack.
- **Phasing** — core witness first; prove the whole de-tainting loop end-to-end; then add pull/push, import/export-with-history, and pack loading as the surface stabilizes.

**Build nothing until this is reviewed and ratified.**
