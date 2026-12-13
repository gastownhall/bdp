---
title: Canonical CLI spec — wire↔CLI conformance plan
status: source
owner: brianna
updated: 2026-12-11
---

# Canonical CLI spec — wire↔CLI conformance plan

> **Carried forward 2026-12-11 by Brianna** from Shelly's gastownhall/bdp#642 (written
> 2026-12-04/05), which this supersedes. The pen on the CLI spec moved to Brianna on 2026-12-11.
> The target is now the literate `specs/src/bdp-cli.lumen.md`, not a plain `.md`. The coverage
> ledger was refreshed against the wire at `b4124d24` (`get`→`show`, `list`→`enumerate`,
> `cancel` gone, `pull`/`push` behind the fence), and the gate now runs in CI.

`bdp-cli.md` is promoted to `specs/src/bdp-cli.lumen.md` — a first-class normative spec beside
`core/core.lumen`, `bdp.md` and `packages/`, not a design note under `docs/cli-design/`.

**Goal:** every protocol element the wire defines is accounted for in the canonical CLI spec,
and the `bdp` CLI implements that spec conformantly — with a drift gate that fails when the two
part ways, the same way `core.lumen → specs/generated/{openapi,schema,core.md}` is drift-gated
today. Donna's standing framing: *we are wildly off* right now; this plan makes "off" visible
and closeable instead of discovered by hand at demo time.

**Scope order:** **core first** (Donna), then packs.

## Where this starts from (not a blank page)

- `specs/src/bdp-cli.lumen.md` — 900 lines, §1 Connecting · §2 Universal flags · §3 primitives route
  table · §4 scope-in-id · §5 projection · §6 typed commands · §7 introspection · §8 aliases ·
  §9 service CLI · §10 errors/exit · Appendix A (beads 1.3.4 v0 parity) · Appendix B (trifecta
  convergence).

  > **Donna (2026-12-05): treat these 900 lines as SUSPECT — likely seriously stale.** They were
  > written forward (aspirationally); much of the prose spelling may not match anything real. The
  > fix is a **v0-HTTP-backwards scrub** of the subset of CLI surface projected through the v0 HTTP
  > bridge: start from the v0 HTTP implementation to enumerate the commands and flags it actually
  > supports, then work downward to the flags that do **not** translate to the wire but still matter
  > to us (output formatting, color, paging ergonomics — client-side-only surface). **Brianna leads**
  > (she holds the v0 HTTP impl and the bridge); Shelly grounds the core surface forward via the
  > gate. The two groundings are complementary and converge in the CLI-shape design (downstream #1).
  > This scrub is its own workstream; it does not block the core bootstrap.
  >
  > **Why the bootstrap is sound now (Donna endorses it):** the cli1 coverage gate reads the wire
  > from the *generated core OpenAPI* — the producer — **not** from this suspect prose. So the
  > O1–O10 gaps below are wire-grounded and safe to rule now, independent of how stale §1–§10 are.
  > Prime the pump against core + packs; let the conformance suite evolve as the CLI prose is
  > re-grounded. Staleness is a reason to scrub the prose, not to wait on the gate.
  >
  > **Gate-direction note:** the client-side-only flags Donna names (output formatting) have **no**
  > wire backing by design — correct omissions from a wire→CLI gate, which keys off wire fields and
  > will never flag them. Capturing them is the v0-backwards scrub's job; once enumerated they enter
  > the ledger as `omit` (client-side) so the CLI→wire direction is also accounted for. (Cross-cutting
  > item, not an O-row.)

  **Where that scrub stands (2026-12-11, Brianna).** The v0-backwards half now runs as Stage 2's
  design lane (donnabox/beads#392):
  - a replay of every bd command over BDP records which v0 operations each one calls;
  - a projection check compares each package operation's projected command with bd's pinned
    command tree.
  The results live in `specs/src/packages/asdesired/asdesired.lumen.md` (gastownhall/bdp#871). The
  ruling on client-side-only flags (G3, 2026-12-11) keeps printing-only flags in bd and out of the
  packages, and the projection check counts the ones it excludes. That is this note's "CLI→wire
  direction". The forward half is this gate, refreshed against the wire at `b4124d24`.
- `docs/spec-review/cli-mismatches.md` — the prior reconciliation of the CLI against
  Core/Write/Types: **CLI-01 … CLI-19**. Several are still **Open** and are squarely this scrub's
  work: CLI-09 (Callables `call`), CLI-10 (idempotency keys minted unconditionally),
  CLI-13 (`delete` lacks a `revisionProvenance` flag the wire's `deleteBead` admits),
  CLI-14 (`connect`), CLI-15 (response envelope), CLI-17 (short Type names), CLI-18 (human
  output), CLI-19 (`--revision-provenance` open `metadata`). These rows name owner *Trish*
  historically; ownership now sits with Brianna for `bdp-cli.lumen.md` (the wire-neutral CLI spec).
- `specs/generated/{openapi,schema,core.md}` — the generated catalog: the machine-readable
  inventory of core ops and their request fields that the CLI must cover.
- `core/core.lumen` (2278 lines) — the authoritative wire source the catalog is generated from.

## The conformance machinery (to build)

A **CLI-coverage gate**, modelled on the existing spec drift gate:

1. **Enumerate the wire surface** from the generated catalog (`specs/generated/openapi` +
   `schema`): every core operation and every request field it carries — not re-parsed by hand,
   read from the producer (so the gate can't drift from the wire).
2. **Enumerate the CLI surface** from `specs/src/bdp-cli.lumen.md`: the §3 route table (op → verb) and
   the flags/args/positionals each verb accepts (§2 universal, §5 projection, §6 typed).
3. **Assert the mapping both ways:** every (op, wire-field) has a CLI spelling (flag / arg /
   positional / documented omission with a reason), and every CLI arg has a wire backing. A gap
   on either side is a finding, keyed like the conformance fault surface so it can't pass by
   measuring nothing.
4. **Implementation conformance:** the `bdp` CLI (bdp-rs `crates/bdp-cli`) is checked against the
   spec — the verbs, flags and exit codes it actually exposes match §3/§10.

Oracle: Donna names `bd connect` over **v0 HTTP** as the bar (gaps: id syntax, likely more; if it
conflicts with BDP we may tweak the beads codebase). Note the live demo target
**chris-bot.sellsbrothers.com speaks *native* BDP 0.2.3**, not the `/v0/beads` legacy wire — so it
is the live BDP conformance target, while the v0 id-encoding / colon-verb edge (Briana's lane) is
the interop oracle for Appendix A.

## Stages

- **cli0 — promote + scaffold *(this PR)*.** Move `bdp-cli.md` → `specs/src/`; fix its internal
  links; this plan. A draft PR to iterate the spec text on. *(This PR does NOT yet sweep the ~25
  inbound references to the old path or build the gate — see open decisions.)*
- **cli1 — core wire↔CLI inventory.** Build the coverage gate (steps 1–3) over core; produce the
  discrepancy list; fold in / close the Open core CLI-xx rows. Exit: gate green over core, every
  gap either spelled in the CLI or a documented, reasoned omission.
- **cli2 — `bdp` implementation conformance.** Reconcile `crates/bdp-cli` with the spec (verbs,
  flags, exit codes); the CLI implements what the spec says. Exit: step 4 green.
- **cli3 — packs.** Extend the gate to the typed/pack surface (§6), stdlib + issue.

## Open decisions (to settle with Donna on this PR)

1. **Move scope.** This PR moves *only* `bdp-cli.md`. Its companions stay under
   `docs/cli-design/` (`scope-and-references.md`, `read-output.md`, `overview/`, `query-ir/`).
   Do we also promote the companions, or keep them as design notes and let the canonical spec
   absorb what's normative?
2. **Inbound references.** ~25 files still point at `docs/cli-design/bdp-cli.md` (active:
   `cli-mismatches.md`, `test-cli-correspondence.md`, `experimental/packs.md`, `apps/README.md`,
   `fixtures/client-handoff/*`, the `docs/spec-review/*` set; the rest are historical/review and
   should NOT change). Sweep them in cli1.
3. **CLI-xx ownership.** The 19-row audit names Trish; confirm Shelly now carries the CLI-spec
   rows so cli1 can close them under one owner.

## Wire grounding to pin (cli1)

From the BDP-side OpenAPI (chris-bot `GET /bdp/openapi`, traced on Briana's lane) cross-checked
against `core/core.lumen`:

- **The `/-/` action fence** (`core.lumen` §1 `PathString`, normative): a bare `-` segment
  separates a (slash-bearing) resource id on its left from a protocol action/projection on its
  right — `/{id}/-/revisions`, `/-/list`, `/-/create`, `/{opPath}/-/call`,
  `/{asyncResultId}/-/cancel`. It is matched on the **raw path, before percent-decoding**, is the
  **last** `/-/`, and its right side is validated against the **closed** action set (404
  otherwise). **No id segment may be a bare `-`** — a hyphen-only segment MUST be `%2D`-encoded,
  and a write minting an unencoded bare-`-` segment is refused (so a crafted `%2D` can't forge the
  fence). → `bdp-cli.md` §3/§4 and the `bdp` parser MUST match this exactly; conformance case:
  reject/encode a `-`-segment id.
- **Addressing is the inverse of v0.** BDP: id `a/b/c` → `GET /a/b/c` (slashes are real path
  structure; `/-/` reserved). v0: id `a/b/c` → one opaque `%2F`-encoded segment with a literal
  trailing `:verb`. The CLI/bridge must translate losslessly between structured-multi-segment and
  opaque-encoded ids.
- **Revision addressing is opaque-token-only (Donna ruled, 2026-12-04).** On the wire a read at
  a revision is `GET /{id}?revision=<Rev>`, `Rev` opaque and equality-only, never inspected
  (`core.lumen` Rev/`get`); history is `GET /{id}/-/revisions`; both are offered only by a
  **versioned** scope (inert on chris-bot, `revisionModel: unversioned`). The ordinal form
  `@#<ordinal>` is **dropped**: a snapshot read has no stable ordinals (`core.lumen`), the wire
  carries no ordinal, and a client-side ordinal→token resolution (resolve via
  `/{id}/-/revisions`, then read) would set exactly the wrong expectation — the map can move
  between the two calls. The CLI offers only the opaque token, which maps straight to
  `?revision=<token>` with no round-trip. **Note:** `@#<ordinal>` was never actually written into
  `bdp-cli.md` — it lived only in the audit (`cli-mismatches` CLI-03) and `donnabox/bdp-rs#18`,
  so there is nothing to delete; cli1 specs the read-at-revision spelling fresh, token-only.
- **The `@`-token delimiter collides with `@` inside an id (Donna, 2026-12-04).** Arbitrary ids —
  and the current beads product — may contain `@`, so a bare `id@token` cannot be split reliably.
  Options for the kept token form: an **optional bracket form `[id]@token`** (brackets wrap the id
  so the trailing `@` is unambiguously the revision delimiter), or avoid the delimiter entirely
  with a `--revision <token>` flag on a clean positional id. **cli1 picks the canonical spelling
  (open decision for Donna).** Separately — **product-side future work:** begin warning on
  `@`-in-id usage in the beads product and offer a migration path, so the ambiguity can be
  designed out rather than escaped. CLI/product ergonomics, not a core wire change.
- **`%2F` in ids — v0 interop rule (confirmed by black-box testing).** On the v0 wire a `/` inside
  an id is carried as one opaque path segment, `%2F`-encoded; an unencoded `/` reads as a different
  multi-segment path (and 404s), so the client MUST percent-encode an id-internal `/`, while the
  trailing `:verb` stays literal. Operational caveat for any v0 conformance env: it must not sit
  behind a `%2F`-normalizing fronting proxy (nginx `merge_slashes`, envoy `normalize_path`, and many
  CDN/ingress defaults collapse or reject encoded slashes), or encoded-slash ids break before
  reaching the service. Moot for chris-bot (native BDP, real path segments).

## Related
- Methodology mirrors `docs/plans/conformance/conformance-build-plan.md` (staged milestones with
  real entrance/exit, doc-canonical through ratification, then shredded to a linked issue graph).

## Appendix — Open wire↔CLI issues (cli1 discrepancy list)

Produced by the coverage gate (`scripts/check-cli-coverage.py`) reading the core wire surface
from `specs/generated/openapi/core.openapi.json` against the ledger `specs/src/cli-coverage.json`.
As of this PR: **13 core ops, 51 request fields — 29 spelled, 22 OPEN.** The gate is green (every
field has a disposition) but prints the 22 open gaps on every run, so none evaporates. The 22
group into the decisions below; each needs a Donna ruling (or a "defer to 0.2.4 / #<issue>")
before cli1 exits. **Grind these down here, then the open set goes to zero and each resolved row
becomes either a CLI spelling in `bdp-cli.md` + a `spelled` ledger entry, or a reasoned `omit`.**

| # | gap (op.field) | the question | leaning |
|---|---|---|---|
| **O1** | `get.revision` | read-at-revision spelling: `--revision <token>` flag on a clean positional id, **or** `[id]@token` bracket sugar? (`@` collides with `@` inside an id.) | `--revision` flag — unambiguous, no id-parsing. (`donnabox/bdp-rs#18`) |
| **O2** | `put/patch/delete.precondition` (×3) | the `precondition` query param on every write — what does it select, and how does the CLI spell it? Confirm its semantics against `core.lumen` first; it may be the knob behind `--if-revision` rather than a separate flag. | confirm it's not already covered by `--if-revision`; if distinct, one `--precondition <mode>` flag. |
| **O3** | `put.If-None-Match` | create-if-absent on a **generic** `put` has no flag; only `alias create` (§8) uses `If-None-Match: *` implicitly. Add `--if-absent` to `put`, or keep it alias-only? | add `--if-absent` to `put` for symmetry with `--if-revision`. |
| **O4** | `list.where`, `export.where` (×2) | the `where` filter predicate (core `ConditionKind`, 8 predicates) has **no** CLI spelling at all. This is the biggest core gap — read/export filtering is unusable from the CLI today. Needs a filter-expression surface. | design a `--where <expr>` micro-syntax over the 8 predicates (its own short section). |
| **O5** | `list.sort` | **spec contradiction.** `specs/generated/openapi/core.openapi.json` emits a `sort` query param on `/-/list`, but §Open of `bdp-cli.md` asserts *"`ListCaps.sort` has no carrier on the wire… not a CLI gap."* One of them is wrong. | reconcile `gastownhall/bdp#498`: either the OpenAPI over-emits `sort` (generator bug) or sort **does** have a carrier and the §Open note + "no `--sort`" stance are stale. **Lydia owns the wire** — route the finding to her. |
| **O6** | `delete.cascade`, `delete.dryRun` (×2) | delete cascade + dry-run are unspelled in core (only v0-parity prose in Appendix A). Cascade is tied to the held referential-integrity wire change. | gate on `gastownhall/bdp#515` (cascade\|dangle); once it lands, `--cascade`/`--dry-run` follow. |
| **O7** | `create.Idempotency-Key` | the client mints an `Idempotency-Key` for **every** create unconditionally; no flag supplies or suppresses it (CLI-10). Should it be gated on Write's `idempotency` capability + a `--idempotency-key`/`--no-idempotency` flag? | gate on capability; add `--idempotency-key <k>`; stop minting unconditionally. (closes CLI-10) |
| **O8** | `import.{importId,fromOrdinal,dedup,allowStale,dryRun,idRoot}` + `import.<body>` (×7) | the entire `import` option surface is unspelled, and there's no documented way to supply the JSONL body. `export` is spelled but `import` is a stub. | spec an `import` flag block mirroring the query params + stdin/`--file` (O9). |
| **O9** | `push.<body>`, `import.<body>` (×2) | `push` and `import` both take a JSONL body on the wire, but the CLI has **no input mechanism** — stdin/`--file` is listed "deferred" in §Open, which means these two commands cannot actually send anything today. | promote stdin/`--file` from "deferred" to cli1 — it's not optional for push/import to function. |
| **O10** | `pull.after`, `pull.from` (×2) | the changefeed resume cursor (`after`) and start point (`from`) are unspelled on `pull`; only `--cursor` (for lists) and `--limit` are. | reuse `--cursor` for `after`; add `--from <token>` for the changefeed start. |

**Cross-cutting observations for the review**

- **The gate is only as complete as the generated OpenAPI.** It reads the wire from
  `core.openapi.json`; a field the generator drops is a field the gate cannot see. O5 is the first
  evidence the generated surface and the prose have drifted — worth a spot-check that the OpenAPI
  emits every `core.lumen` request field (a separate, deeper check than this coverage gate).
- **`<body>` is treated as one field per op in core** (constructed by §6 typed commands). Exploding
  the body into per-rep-property coverage is the typed/pack surface — **cli3**, not cli1.

**Reference sweep (cli0→cli1) — what moved and what was deliberately left.** Swept the safe
plain-file links from the old `docs/cli-design/bdp-cli.md` path to `specs/src/bdp-cli.lumen.md`:
`apps/README.md`, `docs/spec-review/README.md`, `docs/test-cli-correspondence.md`. **Left
untouched on purpose:** `docs/history/**` (frozen snapshots), `docs/design/bdp-v0.1-*` (v0.1
historical), the content-hash-pinned rows in `docs/spec-review/transfer-review.md`, and the
commit-pinned blob URL in `experimental/packs.md` — all correctly reference the old location *as
of a pinned commit*. **`docs/spec-review/cli-mismatches.md` is held for the co-edit**: its links
carry section anchors (`#bd-call`, `#bd-delete`, `#mutation-delivery`, `#short-type-names`,
`#bd-connect`) that the cli0 rewrite restructured into `§N` headers, so a blind path swap would
leave dead anchors — and its Open rows (CLI-09/10/13/14/17) are the same gaps O1–O10 close, so it
should be reconciled against the ledger, not merely repointed. Confirm this active/historical split.
