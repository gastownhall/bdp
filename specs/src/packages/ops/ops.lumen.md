# ops — the operations and administration package

The `ops` package is the operational surface over a scope. It covers health, scope configuration, storage maintenance, hard purge, and repair of derived state. These are the commands that keep a deployment running.

It is deliberately narrow. Reading and writing resource data belongs to core and `stdlib`. Domain behaviour belongs to `issue`. `ops` is an operator's surface, not an authoring one.

This file is the source of truth. The generators read the declarations in the ` ```lumen! ` fences below, extracted in document order by `scripts/lumen-md-extract.py`. The prose around them explains the design and is not extracted. The older `specs/src/packs/ops/ops.lumen` is kept until a removal decision but is no longer a generation source.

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

Resolves the scope, opens the store, runs a trivial read, and reports the outcome with per-stage timings. The CLI name is `health`, with `ping` as an alias for the native command it replaces.

The probe is read-only, side-effect-free and cheap. It reports a failure rather than faulting: even when a critical stage fails, the call still returns a report, with `status` set to `down`. Timings are in milliseconds.

```lumen!
/// description: A liveness + latency probe — resolve the scope, open the store, run a trivial read, and report status with per-stage timings. The operational "are you there, and how fast?" (`ops/health`; `cli.name: "health"`, alias `ping`.)
/// normative: Read-only, side-effect-free, and cheap. `status` is `ok` when every stage succeeds, `degraded` when it answers but a stage is slow or a non-critical subsystem is down, `down` when a critical stage fails (the call still returns a report, it does not fault). Timings are milliseconds.
fn health() -> HealthReport
```

### `HealthReport`

What `health` returns.

- `status` — `ok` when every stage succeeds. `degraded` when the scope answers but a stage is slow or a non-critical subsystem is down. `down` when a critical stage fails.
- `timings` — Optional milliseconds per stage, keyed by stage name (resolve, open, query). The stage names are open, so a service can report its own stages.
- `detail` — Optional human-readable explanation, typically of why the status is not `ok`.

```lumen!
/// description: What `health` returns — overall status, optional per-stage timings (resolve / open / query), and an optional human detail.
type HealthReport = {
  status:   "ok" | "degraded" | "down",
  timings?: { ...: integer },
  detail?:  string
}
```

## §2. Scope configuration

A scope's operational **settings**: a string key/value store under dotted namespaces. It holds integration pointers, policies, custom statuses and storage-class rules.

Configuration is distinct from two things it could be confused with:

- the package **catalog** (type and op definitions), which discovery serves; and
- resource **data** (beads).

Natively, `config` and `kv` are two slices of one key/value table. BDP splits them. Arbitrary user data (`kv`) is a `stdlib` data capability. Operational settings (`config`) are this surface. The two **must not** share keys, which is why `ConfigKey` refuses the reserved namespaces.

### `ConfigKey`

A dotted configuration key, such as `jira.url`, `claim.pools` or `storage-class.wisp`. It is a nominal refinement of `string` (`is`), so a key is its own named type rather than any string.

Reserved and internal namespaces (`kv.*`, `memory.*`, `sync.*` and others) are refused here. That refusal is what keeps configuration from overlapping `kv` and the other surfaces that share the native table.

```lumen!
/// description: A configuration key — a dotted namespace (`jira.url`, `claim.pools`, `storage-class.wisp`). Reserved/internal namespaces (`kv.*`, `memory.*`, `sync.*`, …) are refused here.
type ConfigKey is string
```

### `ConfigEntry`

One configuration entry.

- `key` — The entry's `ConfigKey`.
- `value` — The value. Configuration values are always strings; a consumer parses its own settings.
- `source` — Where the effective value comes from: the scope itself (the default), or a client-side override.

```lumen!
/// description: One configuration entry — its key, its string value, and where the effective value comes from (the scope, or a client-side override).
type ConfigEntry = {
  key:    ConfigKey,
  value:  string,
  source: "scope" | "client" = "scope"
}
```

### `getConfig`

Reads one configuration value. A missing key returns nothing rather than faulting, so "not set" is an ordinary answer.

Some keys hold secrets, such as credentials and tokens. Their values **must** be redacted in any unauthenticated read and must never be logged.

```lumen!
/// description: Read one configuration value. (`ops/config/get`; `cli.name: "config get"`.)
/// normative: Read-or-fault; a missing key returns absent (not a fault). A SECRET-bearing key (credentials, tokens) MUST be redacted in any non-authenticated read and never logged.
fn getConfig(key: ConfigKey) -> ConfigEntry?
```

### `listConfig`

Lists configuration entries. Give a `prefix` to list one namespace, such as `jira.`; omit it to list everything.

```lumen!
/// description: List configuration entries, optionally under a key prefix. (`ops/config/list`; `cli.name: "config list"`.)
fn listConfig(prefix?: string) -> [ ConfigEntry ]
```

### `setConfig`

Sets a configuration value and returns the resulting entry.

Two safety rules apply. Writing to a reserved or protected namespace faults `config-key-protected`. Writing something that looks like a live secret into a git-tracked scope **should** warn rather than silently persist it, because it would be committed where others can read it.

```lumen!
/// description: Set a configuration value. (`ops/config/set`; `cli.name: "config set"`.)
/// normative: Mutating. A write to a reserved/protected namespace faults `config-key-protected`. A value that looks like a live secret written into a git-tracked scope SHOULD warn (a safety check), not silently persist.
command setConfig(key: ConfigKey, value: string) -> ConfigEntry
```

### `unsetConfig`

Removes a configuration value and returns the revision of the change.

```lumen!
/// description: Remove a configuration value. (`ops/config/unset`; `cli.name: "config unset"`.)
command unsetConfig(key: ConfigKey) -> Rev
```

## §3. Storage maintenance

The native `compact`, `compact_dolt` and `gc` commands collapse into one generic intent: **reclaim space and compact internal state**.

The outcome is specified; the mechanism is the service's own. It might be Dolt GC, a log squash, a vacuum, or nothing at all. A service advertises `maintain` only if it actually has reclaimable state, so a stateless or log-structured backend leaves it out.

### `maintain`

Runs the maintenance sweep and reports what moved. The CLI name is `maintain`, with `gc` as an alias. The sweep is idempotent and safe to schedule.

The key guarantee is what it **never** touches. Maintenance may rewrite internal history, but it never changes resource content, revisions or identities.

- `dryRun` — Preview the sweep without changing anything.
- `olderThan` — Limit the sweep to state older than this duration.

The call is refused on a read-only scope (`read-only`). A service that does not offer it faults `capability-not-supported`.

```lumen!
/// description: Reclaim storage and compact internal history/state — the generic maintenance sweep. The service does its engine-specific work behind it (GC, log compaction, vacuum) and reports what moved. Idempotent; safe to schedule. (`ops/maintain`; `cli.name: "maintain"`, alias `gc`.)
/// normative: Mutating (reclaims space; MAY rewrite internal history but NEVER changes resource content, revisions, or identities). `dryRun` previews without touching anything. Refused on a read-only scope (`read-only`). Not offered ⇒ `capability-not-supported`.
command maintain(dryRun?: bool = false, olderThan?: Duration) -> MaintenanceReport
```

### `MaintenanceReport`

What `maintain` reports.

- `reclaimedBytes` — Bytes reclaimed, when the engine can measure it.
- `phases` — One entry per phase of the sweep, in order. A phase the engine has no work for is reported as skipped rather than left out, so the report shows the whole sweep.

```lumen!
/// description: What `maintain` reports — bytes reclaimed (when known), and a per-phase breakdown (each phase names what it did and whether it was skipped).
type MaintenanceReport = {
  reclaimedBytes?: integer,
  phases:          [ MaintenancePhase ]
}
```

### `MaintenancePhase`

One phase's outcome.

- `name` — The phase, in the engine's own terms (for example a GC pass or a log compaction).
- `skipped` — True when the phase had nothing to do or did not apply.
- `detail` — Optional human-readable account of what the phase did.

```lumen!
/// description: One maintenance phase's outcome.
type MaintenancePhase = {
  name:    string,
  skipped: bool = false,
  detail?: string
}
```

## §4. Purge: hard, terminal deletion

Core `delete` **tombstones** a resource. Its id stays retired, and a later read returns the tombstone.

`purge` goes further. It removes resources **and** their tombstones to reclaim space. It is the aggressive bulk counterpart to `delete`, and it only reaches resources that are already finished with: closed or ephemeral.

### `purge`

Hard-deletes terminal and ephemeral resources (closed, or in the ephemeral storage class), together with their dependent edges, annotations and events.

Purge is irreversible, and that is visible on the wire. A purged id leaves no tombstone, so a later read is `404` (not found) rather than the `410` a tombstone answers. Purge refuses any resource that is not terminal, such as one that is open or durably live. Pinned resources are skipped and counted.

- `dryRun` — Report the counts without deleting anything.
- `olderThan` — Only purge resources older than this duration.
- `storageClass` — Only purge resources in this storage class.
- `pattern` — Only purge resources whose id matches this pattern.

The CLI asks for confirmation before it runs. The call is refused on a read-only scope.

```lumen!
/// description: HARD-delete terminal/ephemeral resources (closed + ephemeral storage-class) and their dependent edges/annotations/events, reclaiming space. The irreversible counterpart to `delete`'s tombstone. Scoped by age, storage-class, and id pattern; pinned resources are skipped. (`ops/purge`; `cli.name: "purge"`.)
/// normative: Mutating and TERMINAL — a purged id leaves no tombstone (a later read is `404`, not `410`). `dryRun` previews the counts without deleting. Refuses to purge a non-terminal (open / live-durable) resource. Confirm-gated at the CLI; refused on a read-only scope.
command purge(dryRun?: bool = false, olderThan?: Duration, storageClass?: StorageClass, pattern?: string) -> PurgeReport
```

### `PurgeReport`

What `purge` removed (or, under `dryRun`, would remove).

- `purged` — Resources removed.
- `dependencies` — Dependency edges removed with them.
- `annotations` — Annotations removed with them.
- `events` — Events removed with them.
- `pinnedSkipped` — Resources that matched but were pinned, and so were kept.

```lumen!
/// description: What `purge` removed — the primary count plus cascaded dependent counts.
type PurgeReport = {
  purged:        integer,
  dependencies?: integer,
  annotations?:  integer,
  events?:       integer,
  pinnedSkipped?: integer
}
```

## §5. Recompute: derived-state repair

### `recompute`

Rebuilds a scope's denormalized and `computed` projections from their sources. Use it to repair a stale blocked flag or child count after an out-of-band change or a failed merge. It replaces the native `recompute_blocked`. It is idempotent integrity repair.

It writes only where it **corrects** a divergence. A `computed` property does not take part in a resource's revision, so a correction mints no new revision and emits no change event. It only realigns the stored value with what its derivation says it should be.

- `projection` — The one projection to rebuild. Omit it to rebuild all of them.
- `dryRun` — Report how many rows *would* be corrected, without changing them.

The call is refused on a read-only scope.

```lumen!
/// description: Recompute a scope's denormalized / `computed` projections from their source — e.g. repair a stale blocked-flag or child-count after an out-of-band change or a failed merge. Idempotent integrity repair. (`ops/recompute`; `cli.name: "recompute"`.)
/// normative: Mutating only where it CORRECTS a divergence (a `computed` property is revision-transparent, so a correction mints no resource revision and emits no change event — it only realigns the stored projection with its derivation). `projection` absent ⇒ recompute all. `dryRun` reports the count that WOULD be corrected. Refused on a read-only scope.
command recompute(projection?: string, dryRun?: bool = false) -> RecomputeReport
```

### `RecomputeReport`

- `corrected` — How many projection rows were corrected, or would be under `dryRun`.

```lumen!
/// description: How many projection rows were corrected (or would be, under `dryRun`).
type RecomputeReport = { corrected: integer }
```
