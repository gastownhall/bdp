# BDP stdlib — Changelog

Versions of the BDP **stdlib** pack (`packs/stdlib/stdlib.lumen`) — the shared
types and cross-cutting operations that sit above the core primitive floor
(`show` + `list`). This is pre-1.0 and `status: draft`: each entry marks what moved
so an implementer tracking the pack in parallel can diff against it. The pack is
tagged independently as `bdp-stdlib-*` (a monorepo stopgap until the package
system is real); this log opens with the 0.2.3 line and does not reconstruct
earlier history.

## 0.2.3 — unreleased

Draft changes toward the next release (pre-1.0, status: draft).

**Relationships.** Add `relationship/create`, `relationship/update`,
`relationship/delete`, `relationship/show`, `relationship/list` and
`relationship/graph`. Keep the root `graph` operation during migration.
Relationship deletion defaults to preview.

**Read scope.** The request URL selects the store for `query`, `count` and
`search`. Omit `arguments.scope`. Supplying it, even as `null`, now fails
with `400 invalid-parameter` before dispatch.

**Deferred.** Stdlib no longer declares `batch` (§2.4). The proposed catalog
retains its draft signature and both supporting types for compatibility.

**Retired.** Clients now aggregate individual Core GETs for multi-ID reads.
Stdlib drops `showMany`, its result types and its `maxBatch` bound. The
proposed catalog retains `MissingRef` for its existing plural read contract.

**Breaking.** Query returns a finite sequence in one call, as JSON or
JSON Lines. Reflect filters the installed type and operation catalog.
The channel filter and result handles are retired.

- **Requirements move to Markdown headings** (Donna, 2026-12-10). Each requirement is now a
  `[id] Title` heading in its declaration's `Requirements` section, replacing the ` ```yaml `
  block (`id` / `type: requirement` / `applies-to`). Ids drop the `req.` prefix:
  `req.reflect-pure` is now `reflect-pure`. A requirement that governed two declarations sits in
  its section's `Requirements`. Same 57 requirements, same text; no wire or schema change.
- **`getMany` is renamed `showMany`, with CLI name `show`** (Donna, 2026-12-10), following core's
  `get` → `show`. The path is `stdlib/showMany`; `GetManyResult` and `GetManyHit` are now
  `ShowManyResult` and `ShowManyHit`, same members. `bd show <id>...` with several ids lands
  here; one id goes to core `show`. The entries below keep the old names.
- **`getMany` (§2.6) — miss-partitioned bulk point-read (new op).** Resolves many
  `ref<any>` within ONE scope against a single consistent snapshot, returned as
  `found: [GetManyHit]` + `missing: [MissingRef]`. A ref is partitioned by how it
  resolves (as core `get`): a ref that resolves — including a pinned `rev` naming a
  tombstone revision, or a pinned earlier live revision — is a `found` hit; an
  unpinned retired ref is `missing { retired: true }` (the `410` case); a ref that
  does not resolve is `missing` without `retired` (the `404` case). Request order is
  preserved, a duplicate ref resolves once, and `select` projects each hit. A
  `Problem` is raised only for a whole-request error (malformed, past `maxBatch` →
  `limit-exceeded`, or a cross-scope ref); an absent or retired ref never faults the
  request. New types `GetManyResult`, `GetManyHit`, `MissingRef`.
  (`cli.name: "get"` → `bd get <id>...`.)
- **`deleteMany` (§3.5) — multi-id delete facade (new op).** The stdlib facade
  over the core `delete` primitive: an array of `unpinned<any>` with a per-batch
  `cascade` and `dryRun`, settling per-ref as a `DeleteOutcome` (`deleted` /
  `would-delete` / `skipped` / `not-found` / `blocked`), one per target in request
  order. Each target is retired as by core `delete` (a tombstone revision,
  `retired: true` + `body: null`, idempotent) with the same `cascade` semantics
  applied per target: `cascade` false/absent RESTRICTS (a target with a
  `cascade`-typed structural dependent settles `blocked`, reason
  `referential-integrity`, without aborting its siblings), `cascade: true` reaps
  those dependents transitively (listed per target in `retired`). There is no
  soft-reference disposition — a `ref<T>` body property always dangles in 0.2.3.
  Guards `ifRevision` (single-ref only — `400` when `len(refs) ≠ 1`) and
  `precondition` (a `Filter`; else `blocked`); `dryRun` computes the full outcome
  without committing. New type `DeleteOutcome`. (`cli.name: "delete"` → `bd delete`.)
- **CLI arity-dispatch.** `bd get` / `bd delete` route a SINGLE id to the core
  primitive (`get → rep`, `delete → DeleteResult`) and MULTIPLE ids to these stdlib ops
  (`getMany → GetManyResult`, `deleteMany → [DeleteOutcome]`); the output shape
  follows the arity. A client whose scope does not advertise stdlib fans the
  multi-id form out to N core primitives and synthesizes the partition / outcome
  list itself.
