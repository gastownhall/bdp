# Core package for 0.2.3 · working proposal

Read with [Basis](../../../specs/src/core/basis.lumen.md). This is a design
review copy outside the published package set. Existing clients keep using
the published Core until migration. Every rule here is proposed.

Core supplies the verbs `create`, `update` and `delete`. Each invocation
addresses one target in the operation's scope. The service resolves the
installed operation by its descriptor path. The short names below do not
reserve URLs. Basis owns POST, negotiation, identity, credentials, caller
provenance, correlation, replay and settlement. One logical write has one
`Request.idempotencyKey`, even when the CLI dispatches through a type owner.

**Installation question.** Require the Core vocabulary on all implementations
and advertise execution independently per operation. A read-only service can
describe the contract without granting writes. Decide whether even a service
without Call has to publish descriptors before requiring this profile.
Basis currently permits a minimum service with discovery, show and list.

## Values shared by the three operations

```lumen!
type EditableState {
  type: PathString,
  authority?: Authority,
  body: any,
  metadata?: Metadata
}

type RequestedId {
  kind: "exact" | "prefix",
  value: string
}

type Edit is union {
  replace { state: EditableState }
  patch { operations: JsonPatch }
}

type WriteFailure is union {
  missing {}
  taken {}
  stale {}
  condition {}
  dependent {}
  invalid { message: string }
  unsupported { feature: string }
}
```

The success value is the committed representation or a deletion receipt.
`WriteFailure` describes a domain refusal after dispatch. In order, the
variants mean missing target, occupied identity, stale revision, false test,
blocked cascade, invalid resulting state and unsupported policy. Apply Basis
authorization before disclosing existence or reporting any dependent.
Unexpected storage faults use `Outcome.fault`. A domain failure commits
no resource changes.

Keep the original operation address, key and arguments for a retry. Never
switch from generic to typed dispatch after a lost reply. Look up that
binding before resolving a changed registration. Store the effective owner,
effects, resource events and receipt atomically across replicas. Reauthorize
before returning a saved result. Refuse a changed request. If a retained
binding lacks its result, report recovery failure and suppress re-execution.
Retention and conflict signaling remain open under [#681](https://github.com/gastownhall/bdp/issues/681).

## Create

```lumen!
operation core.create(
  state: EditableState,
  requestedId?: RequestedId
) -> Result<rep<any>, WriteFailure>
```

Allocate an ID or honor the requested arm. An exact request either obtains
that ID or fails. A prefix requests a fresh leaf under that prefix. Refuse
unsupported arms explicitly. Check live IDs, permanent retirements and alias
reservations atomically with allocation. A reusable, unversioned scope can
mint a fresh identity at a retired name. Initial state goes through the same
type-owner validation and computation as update. Server-assigned identity,
timestamps, provenance and computed fields come back in the result.

## Update

```lumen!
operation core.update(
  target: unpinned<any>,
  edit: Edit,
  ifRevision?: Rev,
  upsert?: bool
) -> Result<rep<any>, WriteFailure>
```

1. Resolve the local head under the caller's permissions. Reject a pin or
   foreign target. Compare `ifRevision` with the current revision in the same
   transaction as the write. A missing head cannot satisfy the comparison.
   Reject a revision guard in an unversioned scope.
2. Default `upsert` to false. For a missing target only an unconditional
   `replace` with `upsert: true` can create. Apply exact-ID create checks.
   A patch needs an existing base. Reserve revival of permanent tombstones
   for [#956](https://github.com/gastownhall/bdp/issues/956).
3. Replace the entire editable projection, or apply JSON Patch in order to
   that projection. Its root contains only `type`, `authority`, `body` and
   `metadata`. A `test` can guard any editable value. Check both `from` and
   `path` and validate the root after a root replacement. Refuse attempts to
   supply service-owned fields, including through nested copies. A false
   test returns `condition` and rolls back the entire edit.
4. Allow a type change. Resolve the resulting authority, validate the final
   state and enforce the old and new type owners' invariants. Compare logical
   state before adding revision provenance. Compare editable JSON by value,
   ignoring object order and service-owned fields. Preserve array order,
   string characters and exact numeric value. `1` and `1.0` compare equal.
   Adjacent integers above 2⁵³ remain distinct. An equal write returns
   the existing rep without a resource event. Otherwise compute service fields
   and commit one revision in a versioned scope. Return the resulting rep.

Require a serializable result for concurrent guards. Two changing writes
against one revision cannot both win. A client that needs create-only uses
`create`. Ordinary replacement covers [#941](https://github.com/gastownhall/bdp/issues/941).

For a type change, the current owner coordinates the transition and the
destination owner checks admission. Execute effects once. Validate incoming
unpinned relationships against the new type in the same transaction,
including concurrent edge inserts and retargets. Refuse an incompatible
transition. Historical pins keep their original type.

## Delete

```lumen!
type DeleteReceipt {
  dryRun: bool,
  rev?: Rev,
  cascaded: [unpinned<any>]
}

operation core.delete(
  target: unpinned<any>,
  ifRevision?: Rev,
  tests?: JsonPatch,
  cascade?: bool,
  dryRun?: bool
) -> Result<DeleteReceipt, WriteFailure>
```

Use the same address and revision checks as update. Accept only `test` in
`tests`, evaluated against the editable state. On reusable scopes
require support for content guards on delete itself. Value tests cannot
distinguish identical successive
incarnations. Expose this limitation for both update and delete. **Open** — add an
incarnation token if callers need protection against identical replacements.
A content Filter alone cannot provide it.

Start with the target. For every member, find live dependents whose
structural edge to it is unpinned and declared `cascade`. Include incident
link resources subject to that policy. Repeat to closure, visiting
each ID once. Preserve dangles and historical pins. Never follow arbitrary
body references, shared ID prefixes or a link to the opposite endpoint.
Changing a link alone leaves its endpoints' revisions alone.

Authorize and validate the entire plan, including alias policy. Refuse the
whole plan if a dependent cannot be removed. Do not leak hidden IDs. For
execution only, refuse required secondary deletions unless
`cascade` is true. Commit the closure atomically, accounting for edges
inserted during planning, or
retry planning. The receipt lists secondary IDs once, excluding the target,
in Basis list order. Return the target tombstone revision when available.
A repeated unguarded permanent deletion returns the retained tombstone
revision with an empty secondary list. An unknown permanent ID is missing.
An absent reusable ID with no guard is a no-op where unguarded deletion
is permitted. Replay returns the original receipt while retained.

`dryRun` defaults to false on the operation. The CLI adapter **always sends**
`dryRun: true` by default and `dryRun: false` with `--force`. Even under restrict, a
preview reports the full authorized closure. It checks one
snapshot and returns the planned secondary IDs without reserving a revision,
mutating resources or emitting resource events. It promises no future lock.
Use a new key for execution. Unsafe Call frames are independent of resource
events. Preview for create and update remains undecided.

## CLI and package boundary

The [proposed catalog](../../../specs/src/packages/proposed/proposed.lumen.md)
is already consumed by clients. Keep its paths stable while choosing owners.
These signatures **cannot** be substituted behind those paths.

| CLI verb | Staged stdlib contract | Adapter or decision needed |
|---|---|---|
| create | Explicit scope, flat fields, optional body and key, one rep | Bind scope once, apply declared body defaults, build state, promote key to Request. Reject conflicting keys. |
| update | Multiple refs, field set/unset, Filter and revision, array of per-target outcomes | Preserve partial success. Translate field paths with pointer escaping and preserve missing versus null. Reject conflicting pin and revision guards. Evaluate filters atomically on the server. |
| delete | Multiple unpinned refs, Filter, revision, cascade and preview, array of per-target outcomes | Pass preview explicitly and keep per-target receipts and failures. Overlapping closures and arbitrary filters need server-side batch semantics. |

Prefer one public CLI verb per action. Use the installed type owner's
operation when it owns the invariant. The generic path enforces the same
rules. Share an in-process implementation with bulk operations. Avoid a
read/check/write round trip and avoid dispatching one remote call per row.
Choose the public owner and plural contract before regenerating bindings.
See [migration inventory](migration.md) for the remaining primitives.
