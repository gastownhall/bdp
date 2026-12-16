---
package: core
version: 0.2.3
imports:
  package: "^0.2"
files:
  - wire.lumen.md
---

# Core

**Working draft** · [Protocol](../../protocol.lumen.md) · [Wire formats](wire.lumen.md) · [Reads](#reads) · [Writes](#writes) · [Dispatch](#type-resolution-and-dispatch) · [Delete](#delete)

Core defines application data behavior. It imports the
[type vocabulary](../package/package.lumen.md) and supplies the exact
[wire formats](wire.lumen.md) for [Protocol](../../protocol.lumen.md).

```lumen!
using package
```

## Graph and names

Relationships constrain endpoints. Aliases and alias support are features of the data model.

```lumen!
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

```lumen!
type Alias is Bead {
  target: ref<any>
}
```

```lumen!
type RelationshipType is BeadType {
  source?:               TypeRef
  target?:               TypeRef
  referentialIntegrity?: "cascade" | "dangle"
  unique?:               bool
  acyclic?:              bool
  symmetric?:            bool
  reflexive?:            bool
}
```

```lumen!
type AliasCaps {}
```

### Requirements

#### [relationship-identity] Use structural endpoints

The service MUST enforce endpoint types and relationship constraints on every write path. A unique edge is keyed by the declaring type, source and target. A subtype inheriting that declaration shares its key. Without uniqueness, distinct edges can have the same endpoints.

#### [relationship-lifetime] Apply deletion policy to edges

Deleting an endpoint MUST apply the relationship type’s cascade or dangle policy to incident edges. Neither arbitrary references nor the spelling of an ID create a cascade.

#### [relationship-constraints] Enforce graph constraints

An acyclic type MUST reject cycles, including self-edges. A symmetric type relates both directions. Enforce uniqueness at the declaring type as specified in [structural endpoints](#graph-and-names). Graph validation and the mutation must agree at commit.

#### [alias-single-hop] Resolve an alias once

An alias MUST identify a non-alias target in the same scope. Read the stored alias at its own ID. An overlay lookup returns the target’s identity and respects any pin. A dangling alias does not create its target.

## Computed properties

A read-only property can be stored. A computed property derives its value at
read time. Both appear in representations. Exclude computed values from
stored revision identity. A change in a computed value alone creates no
history entry or resource change event. The response validator accounts
for the value returned.

## Selection

Use flat predicates for guards and simple lists. Recursive expressions stay in the optional library.

```lumen!
---jsonschema: { projected: true }
type ProjectedResource {
  id:            ResourceId,
  authority?:    Authority,
  type:          PathString,
  body?:         any,
  metadata?:     Metadata,
  provenance?:   Provenance,
  createdAt?:    Timestamp,
  storageClass?: StorageClass,
  retired?:      bool
}
```

```lumen!
type JsonPointer is string
```

```lumen!
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

```lumen!
type FieldPath is [ string ]
```

```lumen!
type listCondition is union {
  compare     { field: FieldPath, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value: any }
  matches     { field: FieldPath, pattern: string, using: "substring"|"glob"|"regex" }
  has         { field: FieldPath }
  missing     { field: FieldPath }
  contains    { field: FieldPath, value: any }
  containsAny { field: FieldPath, values: [ any ] }
  excludes    { field: FieldPath, value: any }
  isType      { type: TypeRef, match: "exact" | "is-a" = "is-a" }
  not         { condition: listCondition }
}
```

```lumen!
type Filter is [ listCondition ]
```

```lumen!
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

## Reads

Show and list remain under design.

```lumen!
type ShowHit {
  ref: ref<any>
  resource: ProjectedResource
}

type MissingRef {
  ref: ref<any>
  retired?: bool
}

type ShowResult {
  found: [ ShowHit ],

  missing: [ MissingRef ]
}
```

```lumen!
operation show(scope: Scope, refs?: [ref<any>], current?: bool,
                      asOf?: Rev, select?: selector) -> ShowResult

operation list(scope: Scope, where?: Filter, sort?: [SortKey],
                      limit?: integer, select?: selector) -> [ProjectedResource]
```

## Writes

Each Core write addresses one resource through [Call](../../protocol.lumen.md#s5-2).
Stdlib can offer plural update and delete with one outcome per input.
Core reports a refusal through Call and returns the following values on success.

```lumen!
operation create(scope: Scope, type: PathString, authority?: Authority | null,
                 body?: any, metadata?: Metadata, requestedId?: RequestedId)
  -> rep<any>

operation update(target: unpinned<any>, type?: PathString | null,
                 authority?: Authority | null, body?: Edit<any>,
                 metadata?: Edit<Metadata>, ifRevision?: Rev,
                 precondition?: Filter, upsert?: bool)
  -> rep<any>

operation delete(target: unpinned<any>, ifRevision?: Rev,
                 precondition?: Filter, cascade?: bool, dryRun?: bool)
  -> DeleteOutcome
```

#### [write-atomic] Commit the complete operation together

The service MUST authorize the operation, check the current state and guards,
resolve the implementation and validate its effects in one atomic transaction.
A refusal leaves no partial effects. A successful create or update returns
the resulting representation, including service-managed fields. Apply the
[revision rules](../../protocol.lumen.md#s2-1) to each affected resource.

Update and delete take an unpinned target. Reject a supplied revision pin.
Both guards apply to the current live target before editing or retiring it.
Compare `ifRevision` by equality and require every `precondition` clause
to match. Fail a mismatch with `revision-mismatch` or `precondition-failed`,
respectively. Reject a revision guard on an unversioned scope. Neither
guard can succeed without a live target.

## Type resolution and dispatch

A type name can be convenient locally while its definition has an identity
that survives installation elsewhere. For example, a client can submit
`issue/bug` without looking up the defining authority.

#### [write-type-resolution] Resolve names when writing

| Input | Effect |
|---|---|
| Create, including creation or revival by upsert | Require a type name. Resolve an omitted authority. |
| Live update with type omitted or unchanged | Retain the current authority including any pin unless explicitly supplied. |
| Live update with a different name | Resolve an omitted authority against the new name. |
| Explicit authority | Use that authority with the supplied or retained name. |
| Explicit null authority | Clear qualification. The resulting type is informal. |
| Explicit null type | Clear the name. Validation fails because a live representation requires a name. |

For automatic resolution the service MUST first consult the root package
binding. Its namespace is reserved. Reject an unknown member there.
Translate the local name through the binding to the declared type name and
defining authority. A local member ID addresses the descriptor. It does
not identify the authority. Outside reserved namespaces resolve recognized
registry types such as IANA `image/png`. Leave other names informal.
Reject ambiguous resolution. A supplied authority cannot silently fall
back to another authority.

Store the resolved pair with the revision. Reads MUST preserve it even if a
binding changes. Installing a package over informal resources leaves them
informal. Adoption requires an explicit mutation. A resource whose defining
package is removed remains readable and deletable through generic Core.
Refuse ordinary edits under the missing definition. Permit an authorized
change to an available type. A known external registry and an informal
type do not require installed package code.

#### [write-dispatch] Choose behavior without changing the signature

A type can register `bdp.create`, `bdp.update` and `bdp.delete` independently.
Each names an operation through a package binding. Use the nearest
registration in the type's declared ancestry, falling back to generic Core
when no registration applies. A registered operation MUST accept the
Core signature and return its result type. It implements the write and
its side effects. A refusal is final. Never retry through generic Core.
A direct call to a registered implementation must enforce the same selection
and guards. Internal dispatch requires no extra client request.

| Action | Implementation selected by the service |
|---|---|
| Creation or revival | Resulting type's create |
| Live update, including retyping | Resulting type's update |
| Deletion, including a dependent | Current stored type's delete |

Compute the proposed state once. A change from task to bug preserves
unmodified properties and metadata. Validate the entire result against
the destination definition. Authorize the transition from the old state
as well as the resulting state. Local policy can restrict transitions.
A type change produces one successor revision on a versioned store.

The type parameter of `ref<T>` expresses intent. It creates no automatic
constraint on the referent. Preserve incident relationships on update.
Reject an edit that violates enforced reference or endpoint constraints.
Update never cascades.

## Create

```lumen!
type RequestedId {
  kind: "exact" | "prefix",
  value: string
}
```

Omit `requestedId` to delegate allocation. An exact request requires
that ID. A prefix constrains service allocation. The spelling of these
two forms is provisional. Create MUST fail on an occupied or retired
permanent ID. Use upsert for revival. Apply creation defaults and validate
the result, including when the caller omits the body.

## Update

The editable values are the type reference, body and metadata. Assign
the name and authority independently as above. Each supplied edit selects
one transformation of its own value. Omitted edits preserve existing values.

```lumen!
---jsonschema: { open: true }
type Edit<T> is union {
  replace   { value: T }
  merge     { value: T }
  jsonpatch { operations: JsonPatch }
}
```

#### [write-edit] Apply independent edits

- **Replace** supplies the entire value.
- **Merge** requires records. Replace each supplied top-level property
  wholesale, including arrays and nested objects. Preserve omitted
  properties. A null property stores null. An absent metadata record
  starts empty.
- **JSON Patch** applies the ordered [RFC 6902](https://www.rfc-editor.org/rfc/rfc6902)
  operations to an existing JSON value. Both `path` and `from` are relative
  to that value. Use remove to delete a property.

Reject an unsupported arm, an inapplicable edit or a write to a read-only
or computed property. Any failure MUST reject the entire update. Neither
edit can address the resource envelope. Validate the final metadata as a record.

For example, these arguments keep unrelated body properties, replace
the whole settings object and remove a metadata entry.

```json
{
  "target": {"id":"work/42"},
  "body": {"kind":"merge","value":{"settings":{"theme":"dark"}}},
  "metadata": {"kind":"jsonpatch","operations":[{"op":"remove","path":"/draft"}]}
}
```

#### [write-upsert] Distinguish a new state from a restored state

`upsert` defaults to false. A live target always follows normal update
semantics. Without upsert, fail on a missing or retired target. With
upsert, require an explicit type and apply creation semantics at the
requested identity. Replace supplies a value and merge starts from an
empty record. Reject JSON Patch without a live target. Revival MUST
continue the same permanent identity and history with fresh editable
state. No prior properties, metadata or type are implicitly restored.

## Delete

```lumen!
type DeleteOutcome {
  affected: [ref<any>]
  cascadeRequired: bool
  dryRun: bool
}
```

#### [write-delete] Apply graph policy once per resource

Both flags default to false. Starting with the live target, apply the
[incident edge policy](#graph-and-names) and follow declared dependent
deletions transitively. Neither ID prefixes nor ordinary references imply
dependency. Include each resource to be retired once in `affected`,
including the root and retiring relationships. Set `cascadeRequired` if
deletion requires retiring dependents beyond incident edge cleanup.
A cycle or shared dependent MUST NOT run a registered delete twice.
Any refusal aborts the entire operation.

#### [write-preview] Separate inspection from consent

| dryRun | cascade | When dependents require consent |
|---|---|---|
| false | false | Refuse with `referential-integrity`. |
| false | true | Delete the complete authorized set atomically. |
| true | false | Report the proposed set with `cascadeRequired: true`. |
| true | true | Validate and report the proposed cascade. |

Return the effective `dryRun` value. A preview follows the same authorization,
dispatch, guards and validation as execution except for cascade consent.
It MUST NOT commit effects or allocate revisions. Refuse a preview that
would disclose an unauthorized dependency. Execution recomputes the set
and rechecks all conditions. A preview confers no rights or reservation.

## Acceptance cases

1. On a versioned service with replay support, lose a create reply, edit the
   resource and retry the same keyed call. After reauthorization recover
   the original pinned result. Race two changes from one revision. Only
   one state-changing write can win.
2. Install a package over an informal name. Read the old revision unchanged,
   explicitly adopt the type and verify dispatch. Remove the package.
   Refuse ordinary update and allow explicit retyping or deletion.
3. Merge a nested object and patch metadata in one call. A failing patch
   leaves both unchanged. Retype with an incompatible incident edge and
   verify neither the edge nor the endpoint changes.
4. Revive a tombstone by merge. Check fresh state, retained history and
   create dispatch. Repeat on separate tombstones with a guard or JSON
   Patch and require refusal.
5. Preview a cyclic graph with a shared dependent. Check each delete
   implementation once, no new revisions and no leakage. Change a guard
   before execution and verify atomic refusal.
