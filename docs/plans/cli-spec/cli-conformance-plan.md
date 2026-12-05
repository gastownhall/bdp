---
title: Canonical CLI spec — wire↔CLI conformance plan
status: source
owner: shelly
updated: 2026-12-04
---

# Canonical CLI spec — wire↔CLI conformance plan

`bdp-cli.md` is promoted to `specs/src/bdp-cli.md` — a first-class normative spec beside
`core/core.lumen`, `bdp.md` and `packs/`, not a design note under `docs/cli-design/`.

**Goal:** every protocol element the wire defines is accounted for in the canonical CLI spec,
and the `bdp` CLI implements that spec conformantly — with a drift gate that fails when the two
part ways, the same way `core.lumen → specs/generated/{openapi,schema,core.md}` is drift-gated
today. Donna's standing framing: *we are wildly off* right now; this plan makes "off" visible
and closeable instead of discovered by hand at demo time.

**Scope order:** **core first** (Donna), then packs.

## Where this starts from (not a blank page)

- `specs/src/bdp-cli.md` — 900 lines, §1 Connecting · §2 Universal flags · §3 primitives route
  table · §4 scope-in-id · §5 projection · §6 typed commands · §7 introspection · §8 aliases ·
  §9 service CLI · §10 errors/exit · Appendix A (beads 1.3.4 v0 parity) · Appendix B (trifecta
  convergence).
- `docs/spec-review/cli-mismatches.md` — the prior reconciliation of the CLI against
  Core/Write/Types: **CLI-01 … CLI-19**. Several are still **Open** and are squarely this scrub's
  work: CLI-09 (Callables `call`), CLI-10 (idempotency keys minted unconditionally),
  CLI-13 (`delete` lacks a `revisionProvenance` flag the wire's `deleteBead` admits),
  CLI-14 (`connect`), CLI-15 (response envelope), CLI-17 (short Type names), CLI-18 (human
  output), CLI-19 (`--revision-provenance` open `metadata`). These rows name owner *Trish*
  historically; ownership now sits with Shelly for `bdp-cli.md` (the wire-neutral CLI spec).
- `specs/generated/{openapi,schema,core.md}` — the generated catalog: the machine-readable
  inventory of core ops and their request fields that the CLI must cover.
- `core/core.lumen` (2278 lines) — the authoritative wire source the catalog is generated from.

## The conformance machinery (to build)

A **CLI-coverage gate**, modelled on the existing spec drift gate:

1. **Enumerate the wire surface** from the generated catalog (`specs/generated/openapi` +
   `schema`): every core operation and every request field it carries — not re-parsed by hand,
   read from the producer (so the gate can't drift from the wire).
2. **Enumerate the CLI surface** from `specs/src/bdp-cli.md`: the §3 route table (op → verb) and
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
