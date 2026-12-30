# `conformance/` — the BDP wire-level conformance gate (Rust)

For **RC8.1.2**, start with the [V3 coverage guide](v3/README.md).
The Rust gate below measures the repository's compatibility OpenAPI
against a local reference. Its Core source witness comes from frozen RC6.
It does not exercise the RC8.1.2 discovery contract against your service.

**Compatibility checks.** This directory is the Beads Protocol's lockstep merge
gate: a native-Rust, **wire-level, black-box** conformance suite whose cases run over HTTP against
one in-memory reference endpoint. Build and run all of it in one command:

```
cd conformance && cargo test -p bdp-gate -- --nocapture
```

Below: the layout, a short description of each part, and how to run it. The full grounding — how each
figure is produced and the rulings behind every disposition — is in the two appendices at the end of
this file; read those for the *why*, not to run the suite.

---

**Compatibility inputs** for core **v0.2.3** are read from `specs/generated/` in this working tree (merged
commits, never draft tips). Because the gate reads the spec tree directly, `git rev-parse HEAD` is
the only pin there is, and every count in this file is reproducible by running the gate — so prefer
running it to trusting the prose.

## Layout

```
conformance/
  Cargo.toml          # the gate workspace
  gate/               # the TIER-1 gate
    src/lib.rs        #   denominator(): the generated OpenAPI -> the coverage surface
                      #   (include_str! of ../../specs/generated/openapi/core.openapi.json, LIVE)
    tests/gate.rs     #   wire-level cases + coverage report (BDP_GATE_STRICT to block)
  reference/          # bdp-ref: the ONE green endpoint (InMemScope over HTTP), pin-agnostic
    src/main.rs       #   Server::new(InMemScope).with_public_base(base).serve(listener)
    tests/liveness.rs #   RemoteScope <-> Server over HTTP: a create -> get round-trip
  subject/            # the SUBJECT UNDER TEST — suite-internal, no external contract (see below)
```

The three directories directly under `conformance/`:

| directory | what it is for |
|---|---|
| **`gate/`** (`bdp-gate`) | The gate itself — the tier-1 wire-surface gate plus the tier-2 obligation ledger. It derives the coverage surface from the generated spec and drives the wire-level cases, and it is the crate CI runs to block a non-conforming merge. |
| **`reference/`** (`bdp-ref`) | The single green endpoint the cases run against — `Server(InMemScope)` served over HTTP — packaged so it can also be launched as a standalone service. Pin-agnostic: it serves whatever the in-memory scope implements. |
| **`subject/`** | The subject under test: four suite-internal crates (`bdp-primitives`, `bdp-jsonpatch`, `bdp-protocol`, `bdp-inmem`) the cases drive. Owned here, with no external contract or stability promise — detailed in the `subject/` section below. |

## What this is

A native Rust, wire-level, **black-box** conformance suite: cases run over HTTP against a single
in-memory reference endpoint. It is its own **self-contained** cargo workspace — one `cargo build`
/ `cargo test`, mainstream deps, no Node, DB, or network — so it stays green on `main`. The gate's
purpose: a spec change that alters a wire shape **with no covering case fails CI and cannot merge**
(`fail-if-no-coverage`).

## The two tiers, briefly

- **The tier-1 gate (`gate/`)** derives a coverage surface — every primitive operation plus each of
  its declared `>=400` fault statuses — **live** from the generated OpenAPI, and drives wire-level
  cases against the reference endpoint. A case that should pass but fails always fails the gate (a
  wire regression); a surface row no case covers is reported and, under `BDP_GATE_STRICT=1`, fails
  the gate. Full detail in the first appendix at the end of this file.
- **The tier-2 obligation ledger (`gate/src/lib.rs`)** covers what the wire cannot see: it enumerates
  every `/// normative:` obligation in `core.lumen` (most have no wire status) and resolves each to
  exactly one disposition — **surface-bearing**, **behavioural**, or **waived** — so nothing normative
  is silently uncovered. Report-only today; under strict, an unregistered obligation fails. Full
  detail in the second appendix at the end of this file.

## `subject/` — the subject under test

Four crates, **owned here**, which the cases drive:

- `bdp-primitives` — the `BdpScope` trait + wire types.
- `bdp-jsonpatch` — the RFC-6902 subset used by `patch`.
- `bdp-protocol` — the framework-free HTTP `Server` + the `RemoteScope` client (`impl BdpScope`).
- `bdp-inmem` — the in-memory scope the reference serves.

### No external contract

These crates are **suite-internal**. They are owned in `gastownhall/bdp` and they exist to be
measured by the cases next to them. There is **no semver, no published API, and no stability
promise**, and there is no upstream to track or re-vendor from — they change whenever a case needs
them to. `publish = false` enforces the mechanical half of that; this section is the half that
reaches a person before they depend on the wrong thing.

An implementation may copy them and then owns whatever churn follows. **Divergence from any
similarly-named crate elsewhere is expected, not a defect to reconcile.**

The directory was previously called `vendor/`, which was the wrong name: it implied these were
copies tracking an upstream. They are not.

### The subject is implemented from the spec, never from the cases

> The subject is implemented **from the spec, never from the cases**; the cases are derived **from the
> spec, never from the subject**. Two artifacts independently derived from the same normative text
> remain independent even when one hand writes both — the tautology only materialises when one is
> written by reading the other.

This matters more now than it used to. The subject is owned here, so the gate and the thing it
measures share one owner, and that erodes the property that makes a conformance suite worth running:
that something in the loop has **no authorship stake in the artifact it checks**. The rule above
preserves most of that independence under a single owner.

What makes it worth writing down rather than merely intending is that it turns a matter of care into
something **reviewable**. The question at review time is concrete:

> Does this subject change cite normative text, or does it cite a case?

A change justified by *"to make the case pass"* is the failure mode, and it is visible in a diff. So
is a correct change for a case-shaped reason — see the `415` check in `subject/bdp-protocol`, which
cites the media-type clause and flags the one sub-case the spec leaves ambiguous rather than settling
it by appeal to existing behaviour.

**Flagging beats resolving.** When the spec is genuinely ambiguous, the discipline does not tell you
which reading to take — it tells you to take one and *say so*. Record which reading, and why the other
is live, in the code. That is what makes a wrong choice correctable:

> The discipline's value isn't that it makes you right. It's that it makes you **legible when you are
> wrong.**

The `415` check is the worked example. Its first version exempted an absent `Content-Type` on the
narrower reading that the fault clause named only *"another media type"* — and flagged the ambiguity
rather than closing it by appeal to what the code already did. The spec then ruled present-or-fault,
against that reading, and the fix was one condition because the open question was already written down.
Had it instead said *"preserves existing behaviour"*, the gap would have sat there looking deliberate
and the ruling would have had nothing to land on.

This is a different claim from the independence principle above. That one is about **who** checks; this
one is about **why flagging beats resolving** when you cannot check.

**Two limits, so this isn't oversold:**

- It does **not** protect against the spec itself being wrong. That is what the independent
  `core.lumen` witness (`source_surface()`) and cross-lane probing are for. Someone reading only the
  discipline could conclude they are covered when they are not.
- The mechanism is cheap **only when the checker already exists for another reason**. A discipline
  that requires standing up a new checker for each artifact will not hold.

### Fixing the subject is in scope

When a case covers a row the subject does not implement correctly, **fixing the subject is part of
the work**, not a cross-repo request. Two consequences worth stating, because they cut against the
instinct to treat a green run as success:

- A spec change propagates to the subject **only as far as coverage reaches**. The gate grows with
  coverage; it does not hold the spec to implementation speed.
- `not_implemented` is an **`Ok` signal**, not an error (a 501 is converted to it client-side, since
  `RemoteScope` is itself a `BdpScope`). So a case that merely propagates errors passes against a
  subject that implements *nothing*. The harness refuses a `not_implemented` response for any row a
  case claims, rather than trusting each case to remember — see `record()` in `gate/tests/gate.rs`.

## Run

```
cargo test -p bdp-gate                   # denominator asserts + wire cases + anti-vacuity + report
cargo test -p bdp-gate implements_nothing # the anti-vacuity backstop on its own
cargo test -p bdp-gate -- --nocapture    # also print the covered/uncovered surface
BDP_GATE_STRICT=1 cargo test -p bdp-gate # fail-if-no-coverage (blocking)
cargo test -p bdp-ref                    # the liveness round-trip
cargo run  -p bdp-ref                    # serve the reference at 127.0.0.1:8787 (BDP_REF_ADDR)
node ../scripts/kit-against-subject.mjs  # the provider kit against the subject, as CI runs it
```

**Running the suite against an external endpoint is not yet wired.** The point of a conformance
suite is to judge *someone else's* server, and the cases are a black-box HTTP client that could do
exactly that — but today the harness always starts its own reference endpoint on loopback rather than
taking an address from you. Aiming it at an arbitrary `http://host:port` is real, worthwhile work,
with one wrinkle to design around: full coverage currently needs two reference subjects (a permissive
one and a restricted one, for the guard-refusal rows) plus a do-nothing subject for the anti-vacuity
check, so a single external endpoint yields only partial coverage until that is designed.

---

*The two appendices below are the detailed grounding — the history, the rulings, and how each figure
is produced. They are reference material, not part of the quickstart; read them for the why.*

## Appendix: the tier-1 gate (`gate/`) in detail

- **Denominator** — `bdp_gate::denominator()` parses the repo's generated v0.2.3 OpenAPI catalog, read
  **live** from `specs/generated/openapi/core.openapi.json`, into the tier-1 coverage surface: every
  primitive operation plus each of its declared `>=400` fault statuses. This file does not pin the
  surface's size — read it from `cargo test -p bdp-gate -- --nocapture`; the only enforced count is
  the assertion in `gate/src/lib.rs`, and prose copies of it have drifted repeatedly. Reading the
  surface live is what makes the gate *lockstep*: when the spec's
  wire surface moves, the denominator moves with it (and a unit test tripwires on the row count so the
  change gets reviewed). A frozen vendored copy would silently stop catching spec changes.
- **Generator witness** — `bdp_gate::source_surface()` derives the SAME surface independently, straight
  from the normative [RC6 Core](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md) `/// openapi =` annotations, and a unit test asserts the
  two agree. `check-generated.py` validates the generation pipeline from the source side; this validates
  it from the consumer side, in a different language, sharing no code — so agreement means the generator
  **invents no rows and drops none**, which neither side can establish alone. A divergence is a real
  signal: either `specs/generated/` is stale, or the lowering dropped or invented a response.
- **Two accepted annotation shapes** — anything counting this surface must read both. Most primitives use
  `problem = { status = [...] }` (shorthand for "these statuses return a `Problem`"); `call` alone uses
  the explicit `responses = [ { status = ..., schema = ... }, ... ]`, which is load-bearing rather than an
  inconsistency — its statuses carry distinct schemas. A counter that knows only the shorthand
  undercounts the surface by one.
- **`call/409` is the one `>=400` row that is NOT a `Problem`** — it responds `application/json` with a
  `Reply` (a declared domain failure; the caller branches on the arm), where every other fault row
  responds `application/problem+json`. A case covering it must assert a `Reply`; expecting a Problem
  there fails for the wrong reason and looks like a reference bug. A unit test tripwires on the
  exception, so a second non-Problem row cannot be quietly assumed Problem-shaped.
- **Cases** — `gate/tests/gate.rs` drives a `RemoteScope` against `Server(InMemScope)` over loopback
  HTTP. Each case records the `SurfaceId`s it covers (e.g. `op/get`, `op/get/fault/404`).
- **Two signals.** A case expected to pass that FAILS always fails the gate (a real wire-level
  regression). Uncovered denominator rows are reported and, under `BDP_GATE_STRICT=1`, fail the gate
  (`fail-if-no-coverage`) — kept non-blocking while tier-1 is filled in, flipped to blocking once the
  surface is covered.

## Appendix: the tier-2 obligation ledger (`gate/src/lib.rs`) in detail

Tier 1 measures the **wire surface**. It cannot see an obligation with no wire status, and most of
`core.lumen`'s obligations have none. Under the conformance-plumbing policy every `/// normative:`
line IS a conformance obligation, so the ledger enumerates them and makes each one resolve to exactly
one disposition:

| disposition | meaning | evidence it must carry |
|---|---|---|
| **surface-bearing** | the wire carries it; covering those tier-1 rows covers it | the rows, which must exist in `denominator()` |
| **behavioural** | a tier-2 case exercises it; no wire status to key on | the case |
| **waived** | not covered yet | a tracking issue |

**Surface-bearing evidence is AUTHOR-ASSERTED, not machine-checked — read the green accordingly.**
`every_surface_bearing_registration_names_real_rows` verifies that each cited row **exists in the
denominator**. It does not, and structurally cannot, verify that the obligation's trigger can
actually **reach** that op: `SurfaceId` is `Op | Fault` and carries no parameters, so the gate has
nothing to reason about reachability with.

That gap was not hypothetical. The `after`/`from` registration cited `op/list/fault/400` and
`op/revisions/fault/400`, but those parameters are declared only on `pull` — so for two of its three
rows the evidence named a trigger no client could send, and the test passed it. Corrected here to
cite `op/pull/fault/400` alone. Treat a passing ledger as "the rows are real", never as "the
obligation is reachable".

- **It pins each obligation's RESOLUTION, never the cardinality.** A count cannot be pinned coherently
  here: #428 takes the obligations from 67 to 79, so a ledger asserting 67 breaks when it lands and
  one asserting 79 cannot be built before it does. Pinning dispositions is correct from either side of
  that merge — verified by running it against both `origin/main` (67 obligations, 12 pending) and
  `refs/pull/428/head` (79, 12 registered, 0 pending). A new or reworded line surfaces as an
  **unregistered obligation naming the line**, which is an error a spec author can act on; a count
  mismatch is not.
- **Registered-ahead-of-the-spec is a real state, reported as `pending`.** That is what lets #428's
  twelve be registered before #428 merges, which is what its merge gate needs.
- **Report-only, staged exactly like tier-1.** The backlog is expected to be non-empty today, so an
  unregistered obligation prints; `BDP_GATE_STRICT=1` makes it fail. Read the current ledger from the
  gate — `cargo test -p bdp-gate --lib -- --nocapture` prints the obligation report; this file does
  not pin it.

  A hard-coded copy here once read "67 obligations, 1 registered, 66 backlog" — stale by two merges,
  and note the **backlog figure was accidentally still correct**, which is how a stale number passes
  for a current one. That is why this file defers to the gate rather than printing the number.
- **The parse is ANCHORED, and a test enforces that.** `core.lumen` documents its own annotation
  syntax *using that syntax*, so an unanchored `grep -c '/// normative:'` counts two lines that are
  not obligations and reports 87 where the answer is 85. That hazard has now hit this file four times
  (it previously gave 61 for 59, and 15 for 13) — and the fourth was an INDEPENDENT author, not the
  suite lead: #432's author reported 81 → 87 where the anchored parse gives 79 → 85. So it is a
  property of the file's shape rather than of one person's habits. `the_normative_parse_excludes_the_self_documentation`
  asserts those two lines never enter the set **and** that they still exist in the file, so the guard
  cannot rot into one that guards nothing. The weakened, unanchored implementation passes 11 of the
  12 lib tests and is caught only by that one — the vacuity check passes too, because 69 is a
  plausible count.
- **The 14 store-wide guarantees are NOT in the ledger.** They live in a plain `//` block, so
  `normative_surface()` cannot pick them up, and `EXPECTED_GUARANTEES` already checks them. One
  obligation, one checker: the ledger references an existing checker rather than re-counting it.
- **First pre-existing find.** The ledger immediately surfaced an obligation normative on `main` all
  along with no case and no waiver — *"a write that would leave the state unchanged mints no new
  revision"*, guarded for `delete` only (#412) and not on `put`/`patch`. Tracked separately in
  gastownhall/bdp#433, because it predates #428's cohort.

**Current coverage — every surface row covered, nothing uncovered.** The count itself is the gate's
to report, not this file's: read the composition from
`cargo test -p bdp-gate -- --nocapture`, which prints the covered set and any uncovered rows live. A
count written here is a second source of truth about a list the gate already holds, and this one
drifted from it repeatedly — once *mechanically*, when a merge auto-resolved the figure from one
branch while hand-resolving the list it summarised, leaving them independent and right only by
arithmetic coincidence. So the rule is: this file states the discipline and the grounding; the gate
states the count.

The surface is covered across three case families, driven through the typed `RemoteScope` and raw
`bdp_protocol::http::send`:

- **Typed happy-path** — the client drives every declared primitive. For `enumerate` and
  `revisions`, it repeats the selection on the same URL and supplies the page cursor as
  `after`. The reference server keeps a bounded set of snapshots. An evicted cursor faults
  with `410`. Change replay uses `GET /-/changes` with an exclusive ordinal. A backup
  captures that position in `ExportBegin.changeOrdinal` separately from its cursor.
  The reference server offers JSON Lines catch-up. The [provider probes](../docs/v02-call-stream-probe.md)
  use controlled operations to test live and interrupted delivery.
- **Typed semantic faults** — the declared `>=400` rows reachable through the typed client, keyed on
  the scope's declared traits (the `404`/`409`/`410`/`412` rows, and `415` on `patch`).
- **Raw-HTTP protocol faults** — the `400` family and `patch/415`: crafted malformed requests
  exercising the Server's wire validation that a well-formed client never reaches. Five of these are
  **scope-independent** — the Server decides them from the request alone, before the scope is
  consulted (`create/400`, `put/400`, `patch/400`, `delete/400`, `patch/415`); the anti-vacuity test
  names that set exactly in `SCOPE_INDEPENDENT_ROWS`.

**How the surface reached full coverage (RC3).** This file last described a `30/50` surface with
twenty uncovered rows. Three classes of change closed the gap, each a *ruling or a plumbing fix*
rather than a case papering over a hole — recorded because the distinction is the point:

- **The read-op `400`s were grounded and made reachable by the group-B/C read-parameter rulings, not
  by implementing an optional capability.** The earlier text called `list/400`, `export/400` and
  `revisions/400` a *principled gap* — unreachable without the optional `bodyFormSpill` body-form
  read, so tier-1 "can never reach full coverage" for a subject that declines it. That was overturned:
  group-B bound `where`/`select`/`revisions` onto `export` and `select` onto `revisions` in the query
  string and named the `format` header (BDP-02/03/05); group-C ruled `from` a changefeed-only
  parameter, so a snapshot read (`list`/`revisions`/`export`) rejects `from` with `400
  invalid-parameter` over the ordinary binding (C2/BDP-04). The input each row needs is now
  expressible without `bodyFormSpill`, so the rows are reachable and covered. **This retires the
  earlier `BDP_GATE_STRICT` caveat** that a blocking flip would need a "rows unreachable because of a
  declared capability" exemption for these: full coverage is reachable today.
- **`get/400` was the last uncovered row, and it was UNCOVERED, not producerless.** `InMemScope::get`
  already answered `invalid-parameter` with `capability: "get.selector"` for a `select` to a scope
  advertising `selector: false` — but `do_get` passed `None` for the selector, so the producer sat
  behind a binding that never delivered the input. Carrying `get`'s selector params (the four that
  lower to the baseline plus `select`, which are **one** capability and so are carried together) made
  it reachable: `44/45 → 45/45`, red-greened by reverting `do_get` to `None`. The row had been
  misdiagnosed twice — once as "no producer because the subject advertises `selector` TRUE" (it
  advertises FALSE; `git log -G 'selector: true'` finds it on no branch), then re-pointed at a
  FieldPath root rule `get` cannot reach (`get` takes a JsonPointer `select`; the root rule scopes
  `list`/`export` `where` and a write's `precondition`). A row's producer is established by reaching
  it from the wire, never by reading the store.
- **Negotiation** — calls require JSON input. The gate checks rejection of unsupported
  input media and unacceptable response media before dispatch.

The **grounding** of each status class — spec truth, independent of whether a row is covered — reads:

| status | how it is grounded |
|---|---|
| `400` | ruling B's D.8 entry `malformed-request` / `invalid-parameter` (unparseable body, non-array JSON Patch, truncated export, invalid parameter value), plus C2's `from`-on-a-snapshot rejection |
| `404` | D.8 — a read of an absent resource |
| `406` | Unsupported response format for a call or change log read |
| `409` | D.8 — id collision / declared failure |
| `410` | D.8 — expired cursor or a write targeting a retired id under `idModel: permanent` |
| `412` | D.3 — a revision guard on `put`/`patch`/`delete` |
| `415` | D.8 — unsupported media type on `call`, `import` or `patch` |

The `422` rows an earlier version of this table carried are gone from the surface entirely — see
*Five declared fault rows*, below. They were declared without a normative producer and were **undeclared**, which is
what took the fault surface `37 → 32` and the total `50 → 45`.

Two row-level records are worth keeping, because each is a defect the coverage number alone would
hide:

- **`patch/400` is one row with two independent producers** — a non-array body, and `If-None-Match`
  on an op whose capability record has no `ifAbsent` field. `SurfaceId` is `(op, status)`, so
  "covered" means *a* trigger was exercised; both cases exist, and removing either leaves the figure
  unchanged with a live producer untested. See *The malformed-vs-capability line*.
- **All three `410` rows are covered under `idModel: permanent`**, each keyed on the declared model
  rather than asserting terminality outright. `put/410` was the last `410` blocked on the subject:
  `put` over a tombstone used to revive a spent identity — the subject contradicting a merged rule —
  and a subject test pinned that behaviour by name, so the fix could not land without it going red.
  `get/410` was re-keyed from an outright terminality assertion (right only because `versioned`
  REQUIRES `permanent`) to one that reads the declared `idModel` and asserts `410` under `permanent`
  or `404` under `reusable`, so the next subject need not be versioned for the case to stay honest.

### `cancel`: what the three rows cost, and what the spec does not settle

**Historical — `cancel` and asynchronous invocation have since been removed from Core.** `call` is
synchronous only, Core has twelve primitives, and the three rows below (`op/cancel`, `cancel/404`,
`cancel/409`) left the surface with their cases; the subject no longer routes or advertises
`cancel`, and advertises `call` as the empty record. The section is kept as the record of what
binding it cost and of the questions the spec left open, should asynchronous invocation return.

`cancel` was the expensive primitive and the reason is structural: **there is nothing to cancel
until an operation can be minted asynchronously.** Binding it was not binding one primitive, it was
building the `AsyncResult` lifecycle — `?mode=async` minting a pending handle, a `CallMode` on the
trait's `call`, a 202 carrying `rep<AsyncResult>`, and only then the three rows. Before this,
`do_call` answered `?mode=async` with `501` and `InMemScope` advertised `asyncSupported: false`.

Each row's producer, and where it comes from:

| row | producer | grounding |
|---|---|---|
| `op/cancel` | cancel a pending handle; `reply.outcome = canceled` is then readable on it | the description names the write |
| `cancel/404` | a handle id that was never minted | D.8 names it: *"404 get of an absent resource"* |
| `cancel/409` | the handle is already SETTLED (`reply` present) | **derived**, see below |

**The 409's status is grounded and its producer is derived, and the difference matters.** D.8 has a
`409` entry — unlike `400`, `406` and `422`, which have none anywhere — but that entry names `call`'s
declared failure, id collisions, and "also some Problems". It does not name this producer. The
derivation: `cancel` declares `[404, 409]`; D.8 gives 404 to absence and this target demonstrably
exists; `cancel` acts on a *running* handle (its description), and `Outcome`'s normative line says
*"A present `outcome` means the invocation is settled, whichever arm it holds; a transient state
(running/waiting) is NOT an arm"*. So settled ⇒ not running ⇒ the remaining declared status.

**That same normative line settles whether `cancel` is idempotent, and the answer is no.** `delete`
is idempotent on an existing resource and declares no `410` as a consequence; `cancel` declares a
`409`, and "settled *whichever arm it holds*" deliberately refuses to privilege one arm — so
"already `canceled`" is not a state distinguishable from "already failed", and reading a second
cancel as a no-op would invent the distinction the spec flattens. Double-cancel is therefore how the
409 is reached here. The race the spec is really about — the operation settling on its own just
before the cancel lands — needs a scheduler, and this store has none: a minted handle stays pending
forever, which is also what makes it cancellable at all.

**An absent fault did real work again.** `cancel` takes `unpinned<AsyncResult>` and declares no
`412`, while `put`, `patch` and `delete` each carry a revision guard (D.3) and each declare one. The
missing parameter and the missing fault agree, which is what makes this a derivation rather than a
preference: `cancel` has no precondition channel, so a revision on the handle is an argument its
declared type forbids and is REFUSED rather than dropped. Dropping it is the `do_put`-ignored-
`If-Match` defect exactly — a caller who asked "cancel only if still at this revision" gets a
success and cannot learn from the result that nothing checked.

This has a consequence worth naming, because it is forced by the types and reads like a wart:
`call ?mode=async` answers `rep<AsyncResult>`, whose `id` is PINNED, and `cancel` takes `unpinned`.
**The handle you are handed is not in the form the primitive that kills it accepts**, so a caller
must unpin it — which is sound, since `cancel` declares no `412` and could not have used the
revision anyway. The gate does that step explicitly (`unpinned()` in `gate.rs`) rather than letting
a client do it invisibly.

Three things the spec does not settle, flagged rather than resolved:

- **The async disposition is declared twice.** `Request.async: bool = false` is a member of the
  request BODY; `call`'s `openapi.params` declares `mode` on the REQUEST LINE; and Core's `call`
  prose speaks only of the query form. No precedence rule is given. This binding carries it on the
  request line and adds a `CallMode` parameter to the trait's `call` so there is exactly one source
  of truth; the body's `async` member is not read. A mode mismatch in either direction is refused
  with `mode-refused` — **at `500`, not `409`**, because `call/409` is the one `>=400` row in this
  binding whose body is declared to be a `Reply` rather than a `Problem`, so a bare Problem at 409
  from `call` is unrepresentable: a conformant client reads the status as a declared failure and
  looks for an `outcome` that is not there. (Found by red-then-green, not by reading.) `500` also
  says whose fault it is — the server checks `asyncSupported` before dispatching, so reaching a
  mismatch means the scope advertised a mode and did not honour it.
- **`cancel` declares no `410`.** Under the declared `permanent` id model a write targeting a retired
  id is Gone and a cancel is a write, so this subject faults `410` there via D.8's catch-all
  (*"any fault — the body is the Problem, carried at the Problem's own status"*). But `put` declares
  `410` for exactly this situation and `cancel` does not, so either the declaration is short a row
  or a retired handle is meant to answer something else. No case asserts it either way.
- **D.9 names no problem code for the 409.** The nearest entries (`precondition-failed`,
  `identity-taken`) are bound to other statuses and other producers, so `already-settled` is coined
  and the gate keys on the STATUS, which is what the surface declares. This is a pre-existing
  condition rather than a new one: the subject's whole code vocabulary already diverges from D.9
  (`not-found` vs `resource-not-found`, `erased` vs `resource-erased`, `already-exists` vs
  `identity-taken`). Reconciling it is its own change.

One correction fell out of choosing an encoding: the sync `Reply` emitted `"cause": {"id": …}` and
`"callId": {"id": …}`, which no declaration supports — `type Cause is string` and
`type CallId is string`. It was caught while writing the same two members onto a minted
`AsyncResult`, where they sit at top level precisely so they stay queryable while `reply` is absent,
and `cancel` reads them back so the settlement it writes is correlatable to the call it settles.

### Ruling D — 7 rows undeclared, 54 → 47

**Declared is not obliged, and the gate could not tell the difference.** Seven fault rows were
declared on their ops and grounded in D.8, yet no origin was ever obliged to emit any of them. They
were undeclared rather than defined, and the denominator went **54 → 47** with coverage reading
**29/47** for unchanged work.

| rows | why no origin owes them |
|---|---|
| `414` on `get`, `list`, `revisions`, `export` | the spec says the URL-byte limit "is imposed by intermediaries (proxies/CDNs/browsers), not the origin", and advertises no origin-side budget. The origin is not the conformance point, so no direct-to-origin case can force a `414` at any length. |
| `413` on `put`, `patch`, `delete` | unreachable on BOTH triggers. The over-budget URL guard has no declared budget. The request-context header path says "its max is advertised" — but **no capability field carries it** (`ScopeCapabilities` is `{ storageClasses, revisionModel, idModel, aliases?, bodyFormSpill? }`), and D.5's 4096 is a floor a Scope MUST ACCEPT, so a case at 4096 must *succeed*. No portable threshold exists. |

**Three levels, not two.** A row can be **grounded** (the spec says the fault exists), **reachable**
(a case can construct the trigger), and **obliged** (*this party* must produce it). These seven were
the first two and never the third. Rulings #2/#3 brought them in on the strength of "D.8 names the
producer" — true, and irrelevant, because the producer D.8 names is not the origin.

**Undeclaring strands no grounding**, since there was no origin producer to strand, and costs no case
rework: all seven were uncovered, so the numerator stayed at 29. The off-by-one canary survived too
(`get` went `[404, 410, 414]` → `[404, 410]`, so `404` is still first).

The lesson is about the instrument, not the spec: **the denominator is built from where a status is
DECLARED, so it counts rows nobody owes.** Before calling an uncovered row work-to-do, find the prose
that says who must emit it — if the answer is an intermediary or the environment, the row is
misfiled, not missing.

### Five declared fault rows have no normative producer

**Five fault rows — all `422` — were once declared without any normative line naming what produces
them, and have since been undeclared, taking the fault surface `37 → 32` (total `50 → 45`).** Appendix
D.8 is a status-to-producer table covering `404`, `405`, `409`, `410`, `412` and `415`. It did not
cover:

| status | rows | state |
|---|---|---|
| `422` | 5 | mentioned only incidentally — **since undeclared** |

  The `400` rows left this table when ruling B added a D.8 `400` entry —
  `malformed-request` / `invalid-parameter`, naming an unparseable body, a non-array JSON Patch, a
  truncated export, or an invalid parameter value. That is the mapping D.9's code list never
  carried, and it grounds the whole `400` family, now eleven rows including `import/400`,
  `pull/400`, `push/400`, `patch/400` and `delete/400`.

(`406` held 2 rows with **zero** prose anywhere — a probe showed `Accept: application/xml` returning
`200`, so it was declared, undefined *and* unimplemented. Rulings #2/#3 undeclared both.)

So **the denominator counted rows the spec did not define**, and the question it forced — *does the
surface declare faults the spec does not define, and for each, define it or undeclare it?* — was
answered by undeclaring the five `422` rows, the ruling that took the surface to `45`. It followed the
precedent set for `delete/404`: ground a row in the spec, not in an implementation's behaviour.

A related limit, from the same appendix: *"4xx/5xx — any fault — the body is the Problem, carried at the
Problem's own status."* So **any operation may answer a status its own declaration omits.** The declared
fault lists are a subset of what can occur, by design — which means this denominator measures the
*declared* surface and cannot measure the reachable one.

### Two rows retired with the legacy binding — and one of them came back

`get/400` and `delete/400` were produced by the router rejecting a `:`-bearing id as an unknown verb —
the pre-0.2.3 `id:verb` convention the action fence replaces. A `:` is now an ordinary id character, so
those requests are well-formed reads of absent resources and correctly answer `404`.

**`create/400` and `put/400` survived the same change, and the difference is the lesson:** they malform
the *body* on a valid route, which is a real producer. The retired two malformed the *id*, which was
only a producer because of the convention. Four rows looked at risk; two actually were — and the way to
tell was to run it, not to reason about it.

**`delete/400` has since been re-declared, and the reason the retirement held for two merges is worth
more than the row.** The finding above — "its producer died with the convention" — was true. It was
also incomplete, and nothing in it was wrong enough to re-open. A second producer sat in the spec the
whole time: `If-None-Match` on `delete`, where `DeleteCaps` declares `ifRevision` and `precondition`
and no `ifAbsent` at all. That producer is **a shape, not a sentence** — it lives in a capability
record's field list rather than in D.8's prose — so searching the prose for a producer could not find
it, and finding no sentence read as finding no producer.

`get/400` stays retired, and checking why is what keeps this from being a convenient rule. The
distinction is scoped to **write guards**: `GetCaps` is `{ selector: bool }`, a projection and not a
guard, so a `get` has no guard vocabulary for a request to fall outside of. **What is NOT settled is
whether the same reasoning reaches an unknown read PARAMETER** — `?precondition=` on a `get`, say.
If it does, `get/400` is reachable again by the identical argument, and so are rows on `list`,
`revisions` and `export`. That is a ruling, not gate work, and it is recorded here rather than
resolved in whichever direction suits the numerator.

### The malformed-vs-capability line

`patch/400` and `delete/400` are both grounded on one distinction, and stating it is what made them
re-declarable:

| the request carries | the operation's answer |
|---|---|
| a guard **in** its capability record, advertised false | a decline it can state — `limit-exceeded`, `422` |
| a guard **absent from** its capability record | `malformed-request`, `400` |

`ifAbsent` is a field of `PutCaps` and of neither `PatchCaps` nor `DeleteCaps`. So `If-None-Match` on
a `put` is an advertised option, and on a `patch` or a `delete` it is an input the operation does not
define — malformed rather than declined, because **no field exists that could advertise it either
way**. A `422` there would claim a bound was exceeded when no bound was ever published.

Two things follow that are easy to get backwards:

- **The line is drawn by the capability record, not by the status table.** D.8's prose does not
  mention guards at all; the three capability types do, by what they omit. An argument about which
  status is right that only reads D.8 cannot reach the answer.
- **`patch/400` is now one row with two producers** — a non-array body and the out-of-vocabulary
  guard. `SurfaceId` is `(op, status)` and cannot hold that, so "covered" for this row means *a*
  trigger was exercised. Both cases exist; removing either leaves the figure unchanged with a live
  producer untested, which was verified by removing each in turn rather than argued.

The same unit retired a case that had read green since it was written. `patch_unprocessable_422` sent
a non-array patch body and asserted `422`, because the body fell through to the applier — and D.8
names that body under `400`. The row `op/patch/fault/422` was therefore recorded covered by a case
that never touched a capability bound. **A single-subject suite cannot find this class of defect**: the
subject and the case agreed, and nothing else had a vote. It surfaced only when a peer ran three
independent backends and the grid disagreed with itself.

The fix generalises past this one row: the cases for these faults assert the D.9 **`code`**, not only
the status. `malformed-request` and `limit-exceeded` both answered `422` here, so a case checking the
number alone could not say which obligation it had exercised. Asserting the code was verified to bite
— emitting the right status with the wrong code fails the case, with both codes named in the
diagnostic.

### Counting honestly

**Coverage counts rows a case TOUCHES. It is not a claim that each row is independently verified.**
Those are different properties, and conflating them is how a suite comes to overstate itself:

- `delete+erased` was **vacuous** — it passed with its seed `put` never having run, because the
  subject minted a tombstone for an id that never existed, so both `op/delete` and
  `op/get/fault/410` were falsely claimed. Fixed in the subject and the case.
- **5 of the covered rows do not depend on the scope at all** — `create/400`, `put/400`,
  `patch/400`, `delete/400` and `patch/415`: the `Server` decides each from the request alone, before
  the scope is consulted. The anti-vacuity test names that set exactly — see
  `SCOPE_INDEPENDENT_ROWS`.

  This bullet read **"(the four malformed-id `400`s and `patch/415`)"**, which was wrong on the
  mechanism and on the count, and had already been corrected in the code's own comment — where the
  record of the correction still sits — while this copy went on asserting it. The number is 5 again
  today, by coincidence and not because the old text was right: a figure that happens to be correct
  beside a reason that is not is harder to catch than a wrong figure, because spot-checking the
  number passes.
- A case that has **never been seen to fail is not yet evidence.** Each fix here was verified
  red-then-green: the fix removed, the case observed failing with the right diagnostic, the fix
  restored.

## Generated clients

Run the [OpenAPI interop target](openapi-interop/README.md) after changes to Lumen's
BDP HTTP projection, the combined bundle, or the service's catalog or routes.
