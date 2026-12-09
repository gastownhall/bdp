# ops — the operations and administration package

The `ops` package is the operational surface over a scope. It covers health, scope configuration, storage maintenance, hard purge, and repair of derived state. These are the commands that keep a deployment running.

It is deliberately narrow. Reading and writing resource data belongs to core and `stdlib`. Domain behaviour belongs to `issue`. `ops` is an operator's surface, not an authoring one.

## How to read this file

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. Everything outside those fences is prose and is not extracted. Inside the fences, a `///` doc comment is a description (Markdown), and `---` carries keyed metadata such as CLI hints (Lumen `metadata.md` §1). When it extracts the fences, `scripts/lumen-md-extract.py` lowers both carriers to the one-line `/// key: value` form the generators read. The older `specs/src/packs/ops/ops.lumen` is kept until a removal decision but is no longer a generation source.

Each declaration follows one layout: a heading naming it; one or two sentences that are its description; its fence; a **Parameters** (or, for a record, **Fields**) list; for an operation, a **Returns** list, which for a `Result<T, E>` names the `success` value and each `failure`; then free-form prose. What a conforming service must do is stated separately, in the **requirements** that follow. A requirement is a prose section introduced by a ` ```yaml ` block carrying its `id`, `type: requirement`, and `applies-to` (the declaration it governs). Each one names a single testable constraint.

## Status: specified, not built

Do **not** implement this package yet. It was drafted from a handler-by-handler read of the Go `bd serve` admin surface: `compact`, `compact_dolt`, `gc`, `purge`, `prime`, `init`, `config`, `recompute_blocked`, `ping` and `version`. The name `ops` is a placeholder until the Lumen/BDP review settles it.

## Portability: generic intent, engine-specific work

Portability is the hard part of this package. The native admin surface is tied to one storage engine:

- `compact` squashes Dolt commits.
- `compact_dolt` and `gc` run `DOLT_GC`.
- `recompute_blocked` and `gc` repair integrity with raw SQL on a pinned connection.
- `init` bootstraps git and the filesystem.

A portable protocol package cannot specify any of that. Instead, each op here specifies the **generic intent** and the **outcome**. The service does its own engine-specific work behind the op.

Every op is optional, like every other capability. A service advertises the ops it can honour and simply omits the rest. Reading `/sys/capabilities` shows a scope's ops surface, and calling an op the service does not offer faults `capability-not-supported`.

## Out of scope

Four native commands look operational but do not belong here:

- **`init`** creates the store, database and git repo. That happens *before* a scope serves BDP, so it is provisioning, not a protocol op.
- **`prime`** orients an agent session: it emits workflow guidance and injects saved memories. That is an agent or memory feature. It belongs with a future memory/agent surface.
- **`orphans`** reconciles git commits against open issue ids found in commit messages. It is a git-integration feature, coupled to the VCS and filesystem, and not portable.
- **`version`** reports the binary's version and build. That is discovery, so it folds into `/sys/capabilities` as scope metadata (like `defaultType`) rather than standing alone as an op.

## Types reused from elsewhere

`ops` declares no shared vocabulary of its own. It reuses `Rev`, `integer`, `StorageClass` and `Problem` from core, and `Duration` from the `issue` package.

## §1. Health

One probe that answers the operator's first question: is the scope there, and how fast is it?

### `health`

Resolves the scope, opens the store, runs a trivial read, and reports the outcome with per-stage timings.

```lumen!
/// A liveness + latency probe — resolve the scope, open the store, run a trivial read, and report status with per-stage timings. The operational "are you there, and how fast?" (`ops/health`; `cli.name: "health"`, alias `ping`.)
fn health() -> HealthReport
```

**Returns**

A `HealthReport`, even when a stage fails (see [[#req.health-status]]).

The CLI name is `health`, with `ping` as an alias for the native command it replaces.

```yaml
id: req.health-read-only
type: requirement
applies-to: ["#health"]
```

### Health is read-only and cheap

`health` is read-only, side-effect-free, and cheap.

```yaml
id: req.health-status
type: requirement
applies-to: ["#health", "#HealthReport"]
```

### Health reports failure instead of faulting

`status` is `ok` when every stage succeeds, `degraded` when the scope answers but a stage is slow or a non-critical subsystem is down, and `down` when a critical stage fails. When a critical stage fails, the call still returns a report; it does not fault. Timings are in milliseconds.

### `HealthReport`

What `health` returns.

```lumen!
/// What `health` returns — overall status, optional per-stage timings (resolve / open / query), and an optional human detail.
type HealthReport = {
  status:   "ok" | "degraded" | "down",
  timings?: { ...: integer },
  detail?:  string
}
```

**Fields**

- `status` — `ok`, `degraded` or `down` (see [[#req.health-status]]).
- `timings` — Optional milliseconds per stage, keyed by stage name (resolve, open, query). The stage names are open, so a service can report its own stages.
- `detail` — Optional human-readable explanation, typically of why the status is not `ok`.

## §2. Scope configuration

A scope's operational **settings**: a string key/value store under dotted namespaces. It holds integration pointers, policies, custom statuses and storage-class rules.

Configuration is distinct from two things it could be confused with:

- the package **catalog** (type and op definitions), which discovery serves; and
- resource **data** (beads).

Natively, `config` and `kv` are two slices of one key/value table. BDP splits them. Arbitrary user data (`kv`) is a `stdlib` data capability. Operational settings (`config`) are this surface.

```yaml
id: req.config-kv-disjoint
type: requirement
applies-to: ["#ConfigKey"]
```

### Configuration and `kv` never share keys

The `config` and `kv` surfaces MUST NOT overlap keys.

### `ConfigKey`

A dotted configuration key, such as `jira.url`, `claim.pools` or `storage-class.wisp`. It is a nominal refinement of `string` (`is`), so a key is its own named type rather than any string.

```lumen!
/// A configuration key — a dotted namespace (`jira.url`, `claim.pools`, `storage-class.wisp`). Reserved/internal namespaces (`kv.*`, `memory.*`, `sync.*`, …) are refused here.
type ConfigKey is string
```

Reserved and internal namespaces (`kv.*`, `memory.*`, `sync.*` and others) are refused here. That refusal is what keeps configuration from overlapping `kv` and the other surfaces that share the native table.

### `ConfigEntry`

One configuration entry.

```lumen!
/// One configuration entry — its key, its string value, and where the effective value comes from (the scope, or a client-side override).
type ConfigEntry = {
  key:    ConfigKey,
  value:  string,
  source: "scope" | "client" = "scope"
}
```

**Fields**

- `key` — The entry's `ConfigKey`.
- `value` — The value, always a string.
- `source` — Where the effective value comes from: the scope itself (the default), or a client-side override.

### `getConfig`

Reads one configuration value.

```lumen!
/// Read one configuration value. (`ops/config/get`; `cli.name: "config get"`.)
fn getConfig(key: ConfigKey) -> ConfigEntry?
```

**Parameters**

- `key` — The key to read.

**Returns**

The `ConfigEntry`, or absent when the key is not set.

```yaml
id: req.config-get-missing
type: requirement
applies-to: ["#getConfig"]
```

### A missing key is an answer, not a fault

`getConfig` is read-or-fault, and a missing key returns absent rather than faulting.

```yaml
id: req.config-secret-redaction
type: requirement
applies-to: ["#getConfig", "#listConfig"]
```

### Secrets are redacted and never logged

A secret-bearing key (credentials, tokens) MUST be redacted in any non-authenticated read, and its value is never logged.

### `listConfig`

Lists configuration entries, optionally under one namespace.

```lumen!
/// List configuration entries, optionally under a key prefix. (`ops/config/list`; `cli.name: "config list"`.)
fn listConfig(prefix?: string) -> [ ConfigEntry ]
```

**Parameters**

- `prefix` — Only list keys under this prefix, such as `jira.`. Omit it to list everything.

**Returns**

The matching entries.

### `setConfig`

Sets a configuration value and returns the resulting entry.

```lumen!
/// Set a configuration value. (`ops/config/set`; `cli.name: "config set"`.)
command setConfig(key: ConfigKey, value: string) -> ConfigEntry
```

**Parameters**

- `key` — The key to set.
- `value` — The value to store.

**Returns**

The resulting `ConfigEntry`.

```yaml
id: req.config-protected-namespace
type: requirement
applies-to: ["#setConfig"]
```

### Protected namespaces refuse writes

A write to a reserved or protected namespace faults `config-key-protected`.

```yaml
id: req.config-secret-warning
type: requirement
applies-to: ["#setConfig"]
```

### A secret written to a git-tracked scope warns

A value that looks like a live secret, written into a git-tracked scope, SHOULD warn (a safety check) rather than silently persist. Persisting it would commit the secret where others can read it.

### `unsetConfig`

Removes a configuration value.

```lumen!
/// Remove a configuration value. (`ops/config/unset`; `cli.name: "config unset"`.)
command unsetConfig(key: ConfigKey) -> Rev
```

**Parameters**

- `key` — The key to remove.

**Returns**

The revision of the change.

## §3. Storage maintenance

The native `compact`, `compact_dolt` and `gc` commands collapse into one generic intent: **reclaim space and compact internal state**.

The outcome is specified; the mechanism is the service's own. It might be Dolt GC, a log squash, a vacuum, or nothing at all. A service advertises `maintain` only if it actually has reclaimable state, so a stateless or log-structured backend leaves it out.

### `maintain`

Runs the maintenance sweep and reports what moved. The sweep is idempotent and safe to schedule.

```lumen!
/// Reclaim storage and compact internal history/state — the generic maintenance sweep. The service does its engine-specific work behind it (GC, log compaction, vacuum) and reports what moved. Idempotent; safe to schedule. (`ops/maintain`; `cli.name: "maintain"`, alias `gc`.)
command maintain(dryRun?: bool = false, olderThan?: Duration) -> MaintenanceReport
```

**Parameters**

- `dryRun` — Preview the sweep without changing anything.
- `olderThan` — Limit the sweep to state older than this duration.

**Returns**

A `MaintenanceReport` of what the sweep did (or, under `dryRun`, would do).

The CLI name is `maintain`, with `gc` as an alias.

```yaml
id: req.maintain-preserves-resources
type: requirement
applies-to: ["#maintain"]
```

### Maintenance never changes resources

`maintain` is mutating: it reclaims space, and it MAY rewrite internal history. It NEVER changes resource content, revisions, or identities.

```yaml
id: req.maintain-dry-run
type: requirement
applies-to: ["#maintain"]
```

### A dry run touches nothing

With `dryRun`, `maintain` previews the sweep without touching anything.

```yaml
id: req.maintain-refusals
type: requirement
applies-to: ["#maintain"]
```

### When maintenance is refused

`maintain` is refused on a read-only scope (`read-only`). A service that does not offer it faults `capability-not-supported`.

### `MaintenanceReport`

What `maintain` reports.

```lumen!
/// What `maintain` reports — bytes reclaimed (when known), and a per-phase breakdown (each phase names what it did and whether it was skipped).
type MaintenanceReport = {
  reclaimedBytes?: integer,
  phases:          [ MaintenancePhase ]
}
```

**Fields**

- `reclaimedBytes` — Bytes reclaimed, when the engine can measure it.
- `phases` — One entry per phase of the sweep. Each phase names what it did and whether it was skipped.

### `MaintenancePhase`

One phase's outcome.

```lumen!
/// One maintenance phase's outcome.
type MaintenancePhase = {
  name:    string,
  skipped: bool = false,
  detail?: string
}
```

**Fields**

- `name` — The phase, in the engine's own terms (for example a GC pass or a log compaction).
- `skipped` — True when the phase was skipped.
- `detail` — Optional human-readable account of what the phase did.

## §4. Purge: hard, terminal deletion

Core `delete` **tombstones** a resource. Its id stays retired, and a later read returns the tombstone.

`purge` goes further. It removes resources **and** their tombstones to reclaim space. It is the aggressive bulk counterpart to `delete`, and it only reaches resources that are already finished with: closed or ephemeral.

### `purge`

Hard-deletes terminal and ephemeral resources (closed, or in the ephemeral storage class), together with their dependent edges, annotations and events. Pinned resources are skipped and counted.

```lumen!
/// HARD-delete terminal/ephemeral resources (closed + ephemeral storage-class) and their dependent edges/annotations/events, reclaiming space. The irreversible counterpart to `delete`'s tombstone. Scoped by age, storage-class, and id pattern; pinned resources are skipped. (`ops/purge`; `cli.name: "purge"`.)
command purge(dryRun?: bool = false, olderThan?: Duration, storageClass?: StorageClass, pattern?: string) -> PurgeReport
```

**Parameters**

- `dryRun` — Report the counts without deleting anything.
- `olderThan` — Only purge resources older than this duration.
- `storageClass` — Only purge resources in this storage class.
- `pattern` — Only purge resources whose id matches this pattern.

**Returns**

A `PurgeReport` of what was removed (or, under `dryRun`, would be).

```yaml
id: req.purge-no-tombstone
type: requirement
applies-to: ["#purge"]
```

### A purged id leaves no tombstone

`purge` is mutating and terminal. A purged id leaves no tombstone, so a later read is `404`, not the `410` a tombstone answers.

```yaml
id: req.purge-dry-run
type: requirement
applies-to: ["#purge", "#PurgeReport"]
```

### A dry run only counts

With `dryRun`, `purge` previews the counts without deleting.

```yaml
id: req.purge-terminal-only
type: requirement
applies-to: ["#purge"]
```

### Only terminal resources can be purged

`purge` refuses to purge a non-terminal resource (open, or live and durable).

```yaml
id: req.purge-gates
type: requirement
applies-to: ["#purge"]
```

### Purge is confirm-gated and refused when read-only

`purge` is confirm-gated at the CLI, and it is refused on a read-only scope.

### `PurgeReport`

What `purge` removed (or, under `dryRun`, would remove).

```lumen!
/// What `purge` removed — the primary count plus cascaded dependent counts.
type PurgeReport = {
  purged:        integer,
  dependencies?: integer,
  annotations?:  integer,
  events?:       integer,
  pinnedSkipped?: integer
}
```

**Fields**

- `purged` — Resources removed.
- `dependencies` — Dependency edges removed with them.
- `annotations` — Annotations removed with them.
- `events` — Events removed with them.
- `pinnedSkipped` — Resources that matched but were pinned, and so were kept.

## §5. Recompute: derived-state repair

### `recompute`

Rebuilds a scope's denormalized and `computed` projections from their sources. It is idempotent integrity repair, and replaces the native `recompute_blocked`.

```lumen!
/// Recompute a scope's denormalized / `computed` projections from their source — e.g. repair a stale blocked-flag or child-count after an out-of-band change or a failed merge. Idempotent integrity repair. (`ops/recompute`; `cli.name: "recompute"`.)
command recompute(projection?: string, dryRun?: bool = false) -> RecomputeReport
```

**Parameters**

- `projection` — The one projection to rebuild. Omit it to rebuild all of them.
- `dryRun` — Report how many rows *would* be corrected, without changing them.

**Returns**

A `RecomputeReport` with the number of rows corrected (or, under `dryRun`, that would be).

Use it to repair a stale blocked flag or child count after an out-of-band change or a failed merge.

```yaml
id: req.recompute-corrects-only
type: requirement
applies-to: ["#recompute"]
```

### Recompute writes only to correct a divergence

`recompute` is mutating only where it corrects a divergence. A `computed` property is revision-transparent, so a correction mints no resource revision and emits no change event; it only realigns the stored projection with its derivation.

```yaml
id: req.recompute-scope
type: requirement
applies-to: ["#recompute", "#RecomputeReport"]
```

### What recompute covers, and its dry run

With `projection` absent, `recompute` recomputes all projections. With `dryRun`, it reports the count that would be corrected.

```yaml
id: req.recompute-read-only
type: requirement
applies-to: ["#recompute"]
```

### Recompute is refused when read-only

`recompute` is refused on a read-only scope.

### `RecomputeReport`

What `recompute` reports.

```lumen!
/// How many projection rows were corrected (or would be, under `dryRun`).
type RecomputeReport = { corrected: integer }
```

**Fields**

- `corrected` — How many projection rows were corrected, or would be under `dryRun`.
