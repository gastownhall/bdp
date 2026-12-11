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

- **One operation per CLI command, for one resource or many** (Donna, 2026-12-10; names by
  Brianna, who holds the package-design pen). Each takes its targets as `resources`, a list, and
  is the command's one request; the core primitive is the fallback for a single id. The entries
  below keep the old names.
  - **`getMany` is renamed `showResources`** (`stdlib/showResources`, CLI `show`), with `refs`
    renamed `resources`. `GetManyResult` and `GetManyHit` are now `ShowResourcesResult` and
    `ShowResourcesHit`, same members.
  - **`deleteMany` is renamed `deleteResources`** (`stdlib/deleteResources`, CLI `delete`), with
    `refs` renamed `resources`. Nothing else changes.
  - **New: `updateResources`** (§3.7, CLI `update`): one JSON Patch applied to one or more
    resources, each settled as its own `UpdateOutcome` (statuses spelled as `DeleteOutcome`'s:
    `not-found` for an absent or retired target); `deleteResources`' guards; not atomic.
  - **New: `listResources`** (§3.8, CLI `list`): one bounded answer, `{ items, truncated }`;
    `limit` is at least 1 and defaults to 50; above `maxLimit` it is clamped, and a scope with
    no `maxLimit` has no ceiling.
  - **New: `showHistory`** (§3.9, CLI `history`, also used by `bd versions`): one resource's
    revisions, newest first, `{ revisions, recording, truncated }`; `recording` is false on an
    `unversioned` scope instead of a fault.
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
