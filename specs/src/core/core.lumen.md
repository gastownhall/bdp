---
version: 0.2.3
module: core
---

# BDP Core

The Beads Protocol Core, authored as literate Lumen. The `lumen!` blocks are the declarations;
the build extracts them, in order, into `specs/generated/core.lumen`, which the generators read.
The prose around them is the specification's text: its normative statements bind as much as the
declarations do. The spec version is this file's front matter (`version`).

Cite this file by name, never by line: `core.lumen.md#<Declaration>`, `#§3.1` (a section),
`#D.6` (an Appendix D item).

## Overview

This single Lumen source is the Core spec. The toolchain projects it
deterministically to the JSON Schema bundle and the OpenAPI catalog (both
shipped as part of this specification), plus the generated Markdown reference,
Go interfaces, and the canonical CLI. The Markdown under specs/generated/ is
generated from this file, never hand-written.

Source of record: gastownhall/bdp @ main. Owner: the spec owner (Lumen + BDP).
Version: 0.2.3 — see specs/src/CHANGELOG.md. Pre-1.0 draft; the changelog marks
what moved so an implementer tracking the spec in parallel can diff against it.

### What BDP is

BDP is a refinement of HTTP (RFC 2616) and REST. The declarations below are a convenient surface
syntax that lowers deterministically to JSON Schema and OpenAPI. A BDP service is a REST service;
the forms here add, as OPTIONAL convention over REST:

- **provenance** — who changed a resource, how, and when.
- **revision history** — every resource is versioned; prior revisions are addressable.
- **streaming** — one convention for reading a sequence: the three pull forms (windowed · bulk ·
  live) over a single cursor.
- **export & change notification** — one representation serves both the bulk backup (export) and
  the live change log.
- **an overlay system** — types, operations, and streams described as resources, so any BDP
  implementation can distribute them.
- **a collection** — a standard library of useful types, operations, and streams (a separate
  spec, layered on core).

#### Primitives and operations

This specification defines a small number of **primitives**: the specific uses of HTTP
methods (`GET`, `POST` and the others) that give uniform access to BDP's abstractions. The set
is deliberately small, so the surface every implementation must agree on stays small. For
extensibility, one primitive, `call`, invokes **operations**: new behaviour can be
implemented, exposed and discovered without the core protocol moving.

### §0. Design decisions (current — the newer ruling wins)

Recorded as decisions so the design does not read as drift. These reflect the
model closed 2026-11-16; where an older dated ruling conflicts, this list wins
(the archaeology lives in git history).

 1. nominal types on the Lumen surface. Every named shape is a `type` with
    identity — the protocol is a vocabulary of named concepts, not structural
    shorthand. (`schema` — transparent, structural — is for app modeling, not
    this spec.) on the wire a Resource still carries only `type` (a path);
    identity is a source-language concern, erased on the wire.
 2. one reference world. `ref<T>` (a typed, phantom `ResourceId`) is the only
    way one resource names another; the pin lives in `rev`. `AbsoluteUri`
    survives only for non-ref URIs (a Problem `type`, a Principal `id`).
 3. `ref<T>` is by-reference; `T` itself is by-value — the representation a read
    returns. `show` turns a `ref<T>` into a `T`.
 4. The type path (`type.id`) is NOT stored — it is the single-`is` refinement
    path (`type Task is Issue` ⇒ "issue/task"). Single inheritance is what makes
    the path a unique tree.
 5. A `Resource { fields }` refinement puts the subtype's fields into `body` —
    the firewall is the default: `Resource { fields } ≡ Resource<XBody>`. A
    "bead" is just a resource whose body consists of schematized properties that
    are specified by the type and authority; content is a Resource with a
    media-type `type` and a raw `body`.
 6. `union` is for closed value-level sum types only; type hierarchies are open
    single-`is` refinement.
 7. Dispatch is implicit — a request routes to its target resource (a bead takes
    CRUD, an Operation takes `call`, a Stream takes `enumerate`, a cursor takes `pull`
    and a sink takes `push`). No dispatch table.
 8. error model. A data primitive returns its success value directly and faults
    with a Problem (an HTTP status). `Result<T,E>` / `Outcome<T,E>` are `call`'s
    alone — the declared success/failure of a user Operation. Writes return a
    pinned ref; reads return a resource; `delete` returns the tombstone Rev.
 9. The primitives are a subset a service may offer, with `show` and discovery the
    mandatory floor; discovery advertises which others, and how each behaves.
    Built-in data primitives are NOT Operations.
10. `committedAt` and `inception` are server-supplied on write, never request
    input; a Request's `provenance` is the caller's part only.

open / parked (not in this file): the scheduler (deadline, timeout, graceful
cancel + compensation), and asynchronous invocation with it; the `/sys/` scheme beyond `/sys/changes`; capability
discovery; full filter / query / search / count / graph (corelib capabilities,
advertised, not base); Transfer; the `canceled` HTTP status;
the deferred types pass (BeadSchema ⇄ TypeRef); scope relocation — identity across a scope's
move to a new URL (#62).

Review markers: a line beginning `>DB?` is an open question for the owner;
`// TYPES-PASS:` marks work deferred to the type-value reconciliation.

## 1. Resources

A BDP scope manages versioned resources. A resource has an identity, a type, and
a body; you name one with `ref<T>` and fetch it as a `T`. This section builds
that vocabulary bottom-up: the id decoder ring (scope) and version tokens,
identity, the reference/representation pair (and `show`), revision pinning, the
universal Resource shape, the authority/type pair, then metadata and provenance.

### 1.1 Identity — Scopes, Revision Tokens, and Ids

Read this first. Every resource is named by an id, and `scope` is the decoder
ring that says how to read that id. The revision tokens and the assembled
ResourceId follow from it.

#### `BdpScope`

```lumen!
---: The URL of a BDP scope (a store).
type BdpScope is AbsoluteUri
```

#### `Scope`

The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`. The one place the three readings are defined; everything that carries an id is read through this.

```lumen!
---
about: The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.
---
type Scope is
    null
  | BdpScope
  | "uri"
```

##### Requirements

###### [scope-three-forms] A `Scope` is local, another BDP store, or `"uri"`

A Scope is exactly one of —
• `null` (equivalently, absent on the wire): the local BDP scope — `id` is a local name in the store you are talking to.
• a BdpScope URL: another BDP store — `id` is relative to that URL (the wire URL is the scope URL ⊕ id).
• the literal `"uri"`: NOT a BDP scope — `id` is itself an absolute URI, resolved by its scheme.

#### `Rev`

```lumen!
---: |
  A resource-version token — opaque by definition; compared for exact equality only, never
  inspected.
type Rev is string
```

##### Requirements

###### [rev-opaque] A `Rev` is compared for equality only

A `Rev` is opaque: compared for equality only, never parsed or inspected.

###### [rev-changes-with-state] The revision changes exactly when the state changes

The revision changes exactly when the resource's state changes; a write that would leave the
state unchanged mints no new revision (and produces no event).

###### [rev-unchanged-by-json-equality] Unchanged state is judged by JSON equality, not stored bytes

A write leaves the state unchanged when the resource's representation (`type`, `authority`,
`body`, `metadata`) is EQUAL AS A JSON VALUE to its current one: object members are compared
without regard to order, insignificant whitespace is ignored, numbers are compared by numeric
value, and strings by their characters. Service-set envelope members and `computed`/`readonly`
members are left out of the comparison, as `put`'s closed input ignores them
([[core.lumen#put]]). Stored bytes never decide it: a re-serialization changes no state, so it
mints no revision and produces no event.

#### `RevResult`

The wire body of a bare-`Rev` return (a `-> Rev` callable such as `removeDependency`) — a minimal self-describing object `{ "rev": <Rev> }`, never a raw JSON string; the `ETag` header mirrors it. `delete` does NOT use this shape: it returns the richer [[core.lumen#DeleteResult]], a superset of `{ rev }`, because a delete may retire more than its target (a cascade) and a `dryRun` delete mints no `rev` at all.

```lumen!
---: The wire body of a bare-`Rev` return (a `-> Rev` callable such as `removeDependency`).
type RevResult {
  ---: The minted revision.
  rev: Rev
}
```

#### `DeleteResult`

The wire body of [[core.lumen#delete]] — a SUPERSET of [[core.lumen#RevResult]]. It carries the target's tombstone `rev` AND reports any cascade, so a client written to `{ rev }` still finds `rev` on an ordinary delete. `rev` is the minted tombstone and the `ETag` header mirrors it; it is ABSENT under `dryRun`, which mints nothing. `cascaded` lists the `cascade`-typed structural dependents the delete reaped (transitively), or — under `dryRun` — would reap; it is empty when the delete touched only its target.

```lumen!
---: The wire body of [[core.lumen#delete]] — a SUPERSET of [[core.lumen#RevResult]].
type DeleteResult {
  ---: The target's tombstone `Rev` — minted now, or the existing one on an idempotent re-delete.
  rev?:      Rev,
  ---: |
    The `cascade`-typed structural dependents reaped (transitively) because the target was retired
    under `cascade`.
  cascaded:  [ ref<any> ],
  ---: Echoes the request.
  dryRun:    bool
}
```

- `rev` — The target's tombstone `Rev` — minted now, or the existing one on an idempotent re-delete. ABSENT under `dryRun` (nothing is minted).
- `cascaded` — The `cascade`-typed structural dependents reaped (transitively) because the target was retired under `cascade`; under `dryRun`, what WOULD be reaped. Empty when none. A `dangle`-typed reference is never here — it tolerates the tombstone and is left to resolve to it.
- `dryRun` — Echoes the request. `true` ⇒ nothing was committed; `rev` is absent and `cascaded` is the projection of what a real delete would retire.

#### `Digest`

```lumen!
---: A content-addressed rev (sha256 / commit) — a Rev that is a digest.
type Digest is Rev
```

##### Requirements

###### [digest-is-rev] A `Digest` satisfies any `rev: Rev`

`Digest is Rev`, so a digest satisfies any `rev: Rev`; there is no Rev-vs-Digest split on the
wire.

#### `ResourceId`

The identity of a resource — a scope, an id within it, and an optional revision. The wire URL is the projection (scope URL ⊕ id).

```lumen!
---: The identity of a resource — a scope, an id within it, and an optional revision.
type ResourceId {
  ---: |
    How to read the `id` — see [[core.lumen#Scope]], the decoder ring. Absent on the wire ≡ the
    `null` arm (local).
  scope?: Scope
  ---: The id, relative to `scope` (or the absolute URI when `scope` is `"uri"`).
  id:     string
  ---: The specific revision; absent ⇒ the current one.
  rev?:   Rev
}
```

### 1.2 References & representations — ref<T>, rep<T>, and `show`

You name a resource with a `ref<T>` and read it into a `rep<T>`, its representation (the
envelope around a `body: T`, §1.4).

The `show` primitive is an HTTP `GET` that retrieves the representation (`rep<T>`) of the
resource a `ref<T>` names, as of one point in time.

The `T` in `ref<T>` and `rep<T>` is the type of the resource's `body`: `ref<Issue>` names a
resource whose `body` is an `Issue`.

#### `ResourceRef`

```lumen!
---: A reference to a resource is just its id.
type ResourceRef is ResourceId
```

#### `ref`

A typed (phantom) reference — the by-reference form. `T` is the referenced resource's BODY type; it is checker-only and erases on the wire (a `ref` is a `ResourceId`).

```lumen!
---: A typed (phantom) reference — the by-reference form.
type ref<T> is ResourceRef
```

#### `show`

The `show` primitive is built on HTTP `GET`. It returns a structured JSON value, the
representation, which carries the resource's provenance and metadata beside its body. It also
defines how a read:

- includes or omits specific properties, and
- expands the references a body holds.

Safe point read — resolve a `ref<T>` to the current representation `rep<T>`, or a pinned revision when the ref pins `rev` (or `?revision=`). An optional `selector` projects the result (which gets its own cacheable identity). Faults 404/410 when absent or erased.

```lumen!
---
bdp:
  kind: primitive
  primitive: show
about: Safe point read — resolve a `ref<T>` to the current representation `rep<T>`.
openapi:
  operationId: show
  method: GET
  pathItem: resource
  tags: [Core]
  params:
    revision:
      in: query
      schema: Rev
      required: false
    include:
      in: query
      schema: "[JsonPointer]"
      required: false
    omit:
      in: query
      schema: "[JsonPointer]"
      required: false
    expand:
      in: query
      schema: "[LocalName]"
      required: false
    select:
      in: query
      schema: selector
      required: false
  success:
    status: 200
    schema: ProjectedResource
  problem:
    status: [400, 404, 410]
---
fn show<T>(
    ---: |
      The reference to resolve — current revision, or the pinned one when `rev` is set (or
      `?revision=`).
    resource:  ref<T>,
    ---: Optional projection; a projected read gets its own cacheable identity.
    selector?: selector
  ) -> rep<T>
```

##### Requirements

###### [show-safe-no-declared-failure] `show` is safe and returns a representation or faults

`show` is safe and has no declared failure — it returns a `rep<T>` (the by-value representation
of the referenced resource) or faults with a Problem. A `selector`-projected read is a partial
representation, cacheable under its own query-string identity.

###### [show-hidden-reads-as-missing] A hidden resource is reported exactly as a missing one

A resource outside the caller's authorization view is reported exactly as a missing one by every
operation that RESOLVES an existing resource — the reads (`show`/`enumerate`/`revisions`/`pull`) and
the targeted mutates (`patch`/`delete`) — identical status, on every operation and every stream;
a service never reveals that a hidden resource exists, including through an error only a hidden
resource could cause. An identity-ASSERTING write follows its own identity rules instead:
`create` and a creating `put` ([[core.lumen#create]]/[[core.lumen#put]]) neither read back nor
overwrite a hidden resource's representation, and `create` at an occupied identity faults
`identity-taken` (409) without disclosing whether the occupant is visible or hidden — the same
status a visible occupant yields. (A `reusable` retired id is createable again,
[[core.lumen#IdModel]]; a tombstone is a retired revision, not an authorization-hidden
resource.)

###### [show-pinned-read-needs-versioned] A pinned read on an `unversioned` scope faults `400`

A pinned read — `?revision=` (or a ref that pins `rev`) — is meaningful only where the scope is
`versioned` ([[core.lumen#RevisionModel]]). On an `unversioned` scope, which mints no revisions
so `rev` is absent everywhere, `?revision=` is a declared input the scope cannot honor: it
faults `400` (`invalid-parameter`). The scope MUST NOT silently serve the current representation
as if it were the requested revision — a declared read parameter it cannot satisfy is DECLINED,
never ignored.

###### [show-selector-unsupported-faults] A `selector` on a scope without selector support faults `400`

A `selector` on a scope advertising [[core.lumen#ShowCaps]] `selector: false` faults `400`
(`invalid-parameter`); it is never ignored.

###### [show-selector-refusal-before-lookup] The `selector` refusal precedes the lookup and reveals nothing

That refusal does not depend on the resource: a `selector` on such a scope faults `400`
(`invalid-parameter`) for an id that does not exist exactly as for one that does, and takes
precedence over `404`. Whether a request is acceptable is decided before the lookup, so the
response reveals nothing about what is stored.

### 1.3 Revision pinning — pinned<T> / unpinned<T>

Every resource is versioned; a reference either pins one exact revision or
floats to the current one.

#### `pinned`

```lumen!
---: A reference pinned to one exact revision (`rev` present).
type pinned<T>   is ref<T> { rev: Rev }
```

##### Requirements

###### [pinned-local-or-digest] A pin is a local `Rev` or an external `Digest`

A pin is a local Rev or an external Digest; since `Digest is Rev`, both satisfy `rev: Rev`.

#### `unpinned`

```lumen!
---: An unpinned reference (`rev` absent) — floats to the current revision.
type unpinned<T> is ref<T> { rev?: null }
```

##### Requirements

###### [unpinned-rev-forbidden] An unpinned reference carries no `rev`, and one supplied faults `400`

An unpinned reference carries NO `rev`: it is a `ref<T>` with `rev` absent, so it resolves to the
current revision. `rev` is STRUCTURALLY FORBIDDEN: the optional `rev?: null` narrows the base
string-valued `Rev`, and no value satisfies both, so `rev` can only be absent. `rev: null` is
refused too, never read as absent. A `rev` where an unpinned reference is expected faults `400`
(`invalid-parameter`): it is declined, never ignored.

###### [unpinned-positions] The listed Stream and resource positions take unpinned references

The unpinned positions are the Stream an `enumerate` reads, the `resource` of `put`, `patch`,
`delete` and `revisions`, and the stdlib `deleteMany`'s `refs`. Over HTTP the core primitives
take the resource from the path, which cannot carry a `rev`, so the refusal reaches only a
reference sent in a body: through `call`, the CLI, or `deleteMany`'s `refs`.

### 1.4 The representation — rep<T> — and the type markers

A resource splits cleanly in two: a uniform protocol ENVELOPE and a typed BODY.
`rep<T>` is the on-wire REPRESENTATION — the envelope around a `body: T`. A
domain type (`Issue`, `Stream`, `rel<…>`) is written as a plain record — the
body ALONE — and the envelope is applied by `rep<T>` at the point of use:
    type Issue is Bead { title: string, status: string }   // Issue IS the body
    show(ref<Issue>) -> rep<Issue>                           // { id, …, body: Issue }
There is no firewall rule and no envelope-field magic: the fields a type writes
ARE its body, and nothing nests them — `rep<T>` does, explicitly, once. So the
wire is root-addressed with no remapping: a selector / filter / patch names
`/body/status`, `/type`, `/metadata/…` literally. The CLI MAY sugar the `/body`
prefix away; the wire does not.

#### `rep`

The representation of a versioned resource — the protocol envelope around a typed `body: T`. The by-value form a read returns; `ref<T>` is the by-reference form. `Resource` is `rep<any>`, an untyped representation.

```lumen!
---: |
  The representation of a versioned resource — the protocol envelope around a typed `body: T`.
type rep<T> {
  ---: The resource's identity (scope + id); on a representation `rev` is the resolved revision.
  id:            ResourceId
  ---: |
    The authoritative body that defines `type` — a bead's defining document, or a registry like IANA
    for content.
  authority?:    Authority
  ---: The type path, resolved within `authority`'s namespace.
  type:          PathString
  ---: The typed body — the domain payload.
  body:          T
  ---: Opaque per-resource sidecar the protocol does not interpret.
  metadata?:     Metadata
  ---: Who caused this revision, how its period began, and when.
  provenance?:   Provenance
  ---: The resource's birth time, denormalized onto every revision.
  createdAt?:    Timestamp
  ---: How the resource is kept — durable, ephemeral, or intrinsic.
  storageClass?: StorageClass
  ---: |
    True on a tombstone — the final, retired revision ([[core.lumen#delete]]); its `body` is `null`.
  retired?:      bool
}
```

- `id` — The resource's identity (scope + id); on a representation `rev` is the resolved revision, on a reference the optional pin.
- `authority` — The authoritative body that defines `type` — a bead's defining document, or a registry like IANA for content. Absent ⇒ ad-hoc / duck-typed.
- `body` — The typed body — the domain payload. `any` for an untyped `Resource`; a record for a bead; raw bytes/text for a content resource.
- `retired` — True on a tombstone — the final, retired revision ([[core.lumen#delete]]); its `body` is `null`. Absent or false on a live revision.

##### Requirements

###### [rep-closed-envelope] The envelope is closed, with `id`, `type` and `body` always present

The envelope members are fixed and closed — a domain type contributes only `body`, never a new
envelope member. `id`, `type` and `body` are always present; the rest is optional. On a
representation `id.rev` is the resolved revision; a reference floats to the current revision
when its `rev` is absent.

###### [rep-non-settable-members] Non-settable members are ignored on `put` and refused on `create`

At most one access mode applies. `computed` ⇒ derived and revision-transparent (never authored,
never advances the revision, hash-excluded, surfaces read-only). `readonly` ⇒ set by the
service, never a writer. All absent ⇒ an ordinary authored property. A NON-SETTABLE member — a
body property marked `computed`/`readonly`, OR a SERVICE-SET envelope member (`createdAt`,
`provenance`, `retired`, `storageClass`), each set by the service and never by a writer —
supplied on `put` is IGNORED, never faulted, so a `show` → `put` round-trip of a whole
representation is safe; supplied on `create` it is refused `400` (`invalid-parameter`), because
`create` is a closed input and a writer MUST NOT forge such a value at birth. `id` joins this
set — ignored on `put` (the URL is authoritative) and refused on `create` as a bare
representation member — because the caller-proposed identity is carried instead by `create`'s
`requestedId` ([[core.lumen#RequestedId]]), the one proposal channel. Refusing a bare `id` on
`create` therefore does NOT break `clientProposedId` ([[core.lumen#CreateCaps]]): a client
proposes through `requestedId`, not by forging an `id` into the representation.

###### [rep-round-trip-fidelity] A stored `body` or `metadata` value comes back unaltered

ROUND-TRIP FIDELITY. Core does not interpret `body` or `metadata`, but a scope that stores and
returns a `body` or `metadata` value MUST NOT ALTER it: a `show` → `put`/`create` of a
representation returns the same `body` and `metadata` values it was given, preserving a scalar exactly (an integer's exact magnitude, a string's
exact text). A scope that cannot preserve a value exactly MUST refuse the write `400`
(`validation-failed`) rather than silently round or re-encode it — e.g. a store that parses body
numbers as IEEE-754 doubles refuses an integer beyond its exact range instead of truncating it.
Core adds no numeric interpretation or bound of its own; an ADVERTISED exact numeric bound (so a
client learns the limit without failing) defers to 0.2.4 ([[core.lumen#integer]]; #611).

###### [rep-tombstone-untyped] A tombstone is a pinnable, untyped revision with a `null` body

A TOMBSTONE — the final revision [[core.lumen#delete]] mints — carries `retired: true` and a
`null` body, so it is an untyped [[core.lumen#Resource]] (`rep<any>`), never a typed
representation. It is a real, pinnable revision: it appears in [[core.lumen#revisions]] (which
yields `Resource`) and resolves through a pinned reference. A live revision has `retired` absent
or false and a non-null body. An UNPINNED read of a retired resource faults `410 Gone`; the
tombstone is still reachable by pinning its `rev`, so retirement is observable, not merely an
error. `retired` is SERVICE-SET — minted only by `delete`, refused on `create` and ignored on
`put`, and read-only to `patch` ([[core.lumen#patch]]); a write can neither forge nor clear a
tombstone. A pinned `show<T>` of a tombstone revision therefore yields the untyped tombstone
`rep<any>` (`body: null`), NOT a `rep<T>`; `show`'s effective return is `rep<T>` OR a tombstone
`rep<any>`, and a typed client checks `retired` before relying on `body: T`.

#### `Resource`

> **Todo** — restore the earlier notation for `Resource` and `Bead` that needs no special
> cases. A notational change only: nothing on the wire moves.

```lumen!
---: |
  An untyped representation — `rep<any>`. Used where the body type is unknown or open (a mixed
  listing, a generic read).
type Resource is rep<any>
```

#### `ProjectedResource`

A possibly-projected representation — the read envelope whose payload MAY be omitted by a `selector`. A projection ([[core.lumen#selector]]) never drops `id` or `type`, so those are unconditional; `body` and every other envelope member MAY be absent. An UNPROJECTED read carries the full `body` (and is a [[core.lumen#rep]] / [[core.lumen#Resource]], which validates as a `ProjectedResource`); an ids-only or metadata-only projection — expressly contemplated by [[core.lumen#revisions]] — omits `body`. Projection-capable reads (`show` under a `selector`, and the items of projected `enumerate` / `revisions`) declare THIS shape, so a valid projected response is in-schema.

```lumen!
---: |
  A possibly-projected representation — the read envelope whose payload MAY be omitted by a
  `selector`.
---jsonschema: { projected: true }
type ProjectedResource {
  ---: The resource's identity — never dropped by a projection.
  id:            ResourceId,
  ---: |
    The authoritative body that defines `type`; absent ⇒ ad-hoc / duck-typed, or omitted by
    projection.
  authority?:    Authority,
  ---: The type path — never dropped by a projection.
  type:          PathString,
  ---: The typed body — present on an unprojected read; MAY be omitted by a projection.
  body?:         any,
  ---: Opaque per-resource sidecar; MAY be omitted by a projection.
  metadata?:     Metadata,
  ---: Who caused this revision; MAY be omitted by a projection.
  provenance?:   Provenance,
  ---: The resource's birth time; MAY be omitted by a projection.
  createdAt?:    Timestamp,
  ---: How the resource is kept; MAY be omitted by a projection.
  storageClass?: StorageClass,
  ---: True on a tombstone; MAY be omitted by a projection.
  retired?:      bool
}
```

##### Requirements

###### [projected-resource-partial-members] A projection keeps `id` and `type`; other members may be partial

`id` and `type` are present on every `ProjectedResource`; a `selector` never drops them. Any other
member, `body` included, MAY be absent because a projection omitted it — its absence here does NOT
mean the resource lacks it. One level inward: a kept STRUCTURED member MAY itself be PARTIAL — a
`selector` that keeps only a nested path (e.g. `include=/provenance/committedAt`) yields that
member PRESENT but carrying only the kept sub-members, so a `ProjectedResource` asserts no
structured member's full required-set; present sub-members keep their declared types, and the
relaxation applies RECURSIVELY (through nested records and arrays of records). A read with no
`selector` returns the full representation ([[core.lumen#rep]]), so `body` is then present and
every kept member is complete.

#### `Bead`

A bead is a resource whose body is nominally typed: its type defines the body's schematized properties, and BDP reads, filters and updates those properties one at a time, the same way for every bead. `Bead` is the type of that body, not of the resource: a body type tagged `is Bead` is such a type, and its body is a JSON record authored under an authoritative body. So `type Issue is Bead` declares an issue's body, and `ref<Issue>` names the resource that holds one. `Bead` adds no members of its own; it lets a signature demand a bead (`ref<Bead>`), and it carries the rule that a bead body is a record under such an authority. It is the implicit ROOT of a bead's type path and contributes NO path segment: `type Issue is Bead` ⇒ type `"issue"`.

```lumen!
---: A bead body — a nominally typed JSON record under an authoritative body, read and updated property by property.
type Bead {}
```

#### `Content`

A vacuous type marker — a body type tagged `is Content` is a registry-named (media-type) resource with an opaque body (bytes / text). The complement of `Bead`; a root marker, no path segment.

```lumen!
---: |
  A vacuous type marker: a body type tagged `is Content` is a media-type resource with an opaque
  body.
type Content {}
```

### 1.5 Types on a resource — the (authority, type) pair

A resource's type is a path, fully qualified by the authority that names it.

#### `PathString`

```lumen!
---: A slash-delimited path — `"issue/task"` (a bead type) or `"text/plain"` (a content media type).
type PathString is string
```

##### Requirements

###### [path-string-reserved-roots] The `bdp` and `sys` first segments are reserved

Two first path segments are reserved — `bdp` (the protocol's own fixed routes and artifacts,
e.g. `/bdp/openapi`) and `sys` (in-band system resources, e.g. `/sys/changes`). Under `sys`, the
`/sys/packages/<binding>/<name…>` subtree is where INSTALLED packages are mounted: each
installed package binds under a locally-unique, rebindable binding segment, so an installed
member's path-from-root address is `/sys/packages/<binding>/<memberName>`
([[core.lumen#PackageMember]]) — the installed surface a service enumerates by reflection. It
does not constrain where a non-installed (stored or transient) operation is addressed.

###### [path-string-reserved-writes-refused] Writes under a reserved root are refused unless sanctioned

WRITES UNDER A RESERVED ROOT ARE REFUSED BY DEFAULT. A `create`, `put`, `patch` or `delete`
whose id lies under a reserved first segment (`sys`, `bdp`) is refused `invalid-parameter` (400)
unless the resource that owns that path SANCTIONS the verb there; a `create` whose `requestedId`
(either arm) lies under a reserved root is covered by the same rule. Core sanctions exactly one
family — the alias writes at `sys/aliases/{name}`, and only while the scope advertises `aliases`
([[core.lumen#Alias]]); on a scope that does not, a write under `sys/aliases/` is refused like
any other. Nothing under `/sys/packages/` is sanctioned — Core defines no write that installs a
package. `import` applies records as writes, so the rule holds PER RECORD: a record whose id
lies under a reserved root that nothing sanctions — an alias record offered to a scope that does
not advertise `aliases` — is rejected as `Conflicted` and the load continues
([[core.lumen#import]]); the names are not restored there. Reads are unaffected, and `call`,
`pull` and `push` are not resource writes — each follows its own declaration.

###### [path-string-action-fence] A bare `-` segment is the action fence, never part of an id

A bare `-` segment is reserved everywhere as the ACTION FENCE: in any path the segment `-`
separates a (possibly slash-bearing) resource id on its left from a protocol action or
projection on its right (`/{id}/-/revisions`, `/-/enumerate`). The fence is matched on the RAW path,
before percent-decoding, and is the LAST `/-/` in the path; the segment(s) to its right are
validated against the closed, fence-free set of protocol actions (a right side that is not a
known action faults `404`). No resource-id segment may be a bare `-`: a literal hyphen-only
segment inside an id MUST be percent-encoded (`%2D`), and a write that would mint an id with an
unencoded bare `-` segment is refused — so a crafted `%2D` never forges the fence and the
id/action split is deterministic.

#### `Authority`

The reference and/or identifier of the authoritative body that defines and specifies this type (a bead's defining document, or a registry like IANA for content). A `ResourceRef`, silent as to whether it is a bdp reference or a plain URL; either serves.

```lumen!
---: The authoritative body that defines and specifies this type.
type Authority is ResourceRef
```

##### Requirements

###### [authority-pin-freezes-type] A pinned authority freezes the type at inception

The pair (authority, type) fully qualifies a type. `authority.rev` MAY pin the definition
revision — present when the authority is revision-addressable (a versioned bdp resource, or a
version-bearing URL), absent for a bare/unversioned URL. When a pin is present, the type a
resource was born against is frozen at inception and replays identically against that revision;
when it is absent, the authority names the type only at document level. The place to REQUIRE the
pin is a later packaging/publishing specification, which gives authoritative bodies versioned
addresses to pin to.

###### [authority-follows-revision-model] An `Authority` follows the scope's revision model

`Authority` is a `ResourceRef`, so it FOLLOWS THE SCOPE'S REVISION MODEL: under an `unversioned`
scope it relaxes to `unpinned` exactly as other write refs do ([[core.lumen#RevisionModel]]) —
an unversioned scope does not force a pinned authority. A content-`Digest` authority still pins
regardless (it is content-addressed — `Digest is Rev`, independent of scope revisions), so a
type frozen by digest stays frozen. This is the ref-relaxation rule already in the spec, not a
new concept.

###### [authority-server-resolved] An absent authority is resolved from `type` and served absolute

`authority` MAY be caller-supplied (accepted as given); when absent on a write it is
server-resolved from `type` — an installed default authority (the standard types) is consulted
before a registry like IANA, and a `type` that resolves to neither is ad-hoc (authority absent /
duck-typed). A service SHOULD cache the well-known media types so content resolution need not
reach IANA. A relative authority is a convenience for rapid iteration, not the expected form:
whatever was given, every read and change event serves it absolute ([[core.lumen#TypeRef]]).

###### [authority-core-authority-value] The core authority is a pinned reference to the core spec

THE CORE AUTHORITY is a pinned reference to the core specification itself: `{ "scope": "uri",
"id": "https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md", "rev": <the spec
revision> }`. The `id` names the generated core document, never a Lumen source file, so moving
a source file cannot change it. The `rev` is the spec revision the scope reports as
[[core.lumen#ServiceDescriptor]] `revision`. A scope that serves a Core type absolutely — a
`refines` or `supertypes` entry that reaches `rel`, the change log's `packageAuthority` —
writes this value.

###### [authority-reserved-core-types] Core type paths are fixed and reserved under the core authority

FIXED CORE TYPE PATHS — reserved and STATED, not merely derivable. The core authority defines
these bead types at these LITERAL type paths (each the single-`is` chain under the core
authority; `is Bead` / `is PackageMember` contribute NO path segment, so no `core/` prefix — the
authority is the `authority` field, never a path segment): `rel`, `beadtype`,
`beadtype/relationship-type` (the concrete [[core.lumen#RelationshipType]] refinement),
`operation`, `stream`, `alias`, `capabilities`, `content`. (`Bead` and `PackageMember` are
abstract roots with NO type — they never name a resource.) The system-resource INSTANCES are
`intrinsic` ([[core.lumen#StorageClass]]) and service-managed: `/sys/capabilities` (type
`capabilities`) and the change log at `/sys/changes` (type `stream`). These `(core-authority,
type)` identities are RESERVED: a client `create` / `put` that would mint a resource whose
resolved `(authority, type)` equals a reserved core system type is refused `invalid-parameter`
(400), so an `isType` over a core system type ([[core.lumen#listCondition]]) whose `type`
carries the core authority never mixes in client data. ONE reserved type is client-written, and only in its own namespace: an `alias` is
bound by a client at `sys/aliases/{name}` on a scope that advertises `aliases`
([[core.lumen#Alias]]) and is refused everywhere else, so every resource of type `alias` is a
real binding. A client's OWN same-named type under its OWN authority is a DISTINCT TypeRef and
is allowed; a client DEFINING its own bead types, operations, or streams is likewise unaffected
— those carry the client's own `authority`, so ONLY the core authority's own `(authority, type)`
identities (and their `/sys/` system-resource instances) are reserved, never the act of
authoring a meta-resource. The reservation is on the core authority's paths, which is why the
literal path alone (no authority) was ambiguous (`capabilities` vs `core/capabilities`): the
`core/` form is wrong, the authority carries that role.

###### [authority-ad-hoc-never-core-subtype] An ad-hoc type never refines a Core type by path

A type with no authority (an ad-hoc type) is never `is-a` a Core type, whatever its path: a
bare `stream/custom` does not refine `stream`. A type is a Core type's subtype only through a
declared `refines`, never by path prefix alone; the path-prefix reading holds only within one
authority ([[core.lumen#BeadType]]).

### 1.6 Metadata & provenance

#### `Metadata`

```lumen!
---: Opaque, open per-resource (or per-call) sidecar — data the protocol does not interpret.
type Metadata { ...: any }
```

#### `Markdown`

Human-readable text in Markdown (CommonMark). Core carries it and never interprets it.

```lumen!
---: Human-readable text in Markdown (CommonMark), carried and never interpreted.
type Markdown is string
```

#### `Provenance`

Who took part in the change that made a revision, how the Resource's present period began, and when. `previousRevision` is the before-image pointer — the basis for compensation — and rides in the post-image, so a ChangeEvent carries it for free.

```lumen!
---: |
  Who took part in the change that made a revision, how the Resource's present period began, and
  when.
type Provenance {
  ---: The principals who took part in the change. May be empty for observed or baseline revisions.
  principals:        [ Principal ],
  ---: How the Resource's present period began — freshly created, imported, revived, or unknown.
  inception:         "create" | "import" | "revive" | "unknown",
  ---: When this revision committed; server-supplied, never request input.
  committedAt:       Timestamp,
  ---: The before-image pointer — the basis for compensation.
  previousRevision?: Rev,
  ---: An optional free-text note describing the change.
  message?:          string,
  ---: Per-revision opaque data (data, open).
  metadata?:         Metadata
}
```

- `inception` — How the Resource's present period began — freshly created, imported, revived, or unknown. A resource's life is one or more periods: under `permanent` a deleted identity is never reused for a different resource, and a deleted resource may return only as itself, by a `put` with `revive` ([[core.lumen#put]]), which begins a new period with inception `revive`. Under `reusable` a retired id MAY be reminted per the scope's id model ([[core.lumen#IdModel]]).
- `previousRevision` — The before-image pointer — the basis for compensation. Null on create; structural lineage, often known even when the principals are not.

##### Requirements

###### [provenance-data-not-evidence] Provenance is server-stamped data, never invented or copied forward

Provenance is data, not evidence — Core does not claim it is true. It describes one change and is
not copied forward (the sole exception is `inception`). `committedAt` and `inception` are
server-supplied, never caller input; a request that changes nothing records none, and one request
that mints several revisions records provenance on each. A service MUST NOT invent a principal to
fill an absent role; a caller cannot supply `basis` (`channel-authenticated` is service-assigned
only, and `authority` then names that service).

#### `Principal`

An identity that took part in a change — a person, agent or service account. A role grants no permission; authorization is a separate decision.

```lumen!
---: An identity that took part in a change — a person, agent or service account.
type Principal {
  ---: The principal's identity URI. Need not be resolvable.
  id:           AbsoluteUri,
  ---: A saved human label — never identity, never a matching key.
  displayName?: string,
  ---: Open set of roles this principal played in the change (initiator, contributor, submitter, …).
  roles?:       [ string ],
  ---: How the service established this identity.
  basis:        IdentityBasis,
  ---: The service that channel-authenticated this identity.
  authority?:   AbsoluteUri
}
```

- `roles` — Open set of roles this principal played in the change (initiator, contributor, submitter, …). A role grants no permission.

##### Requirements

###### [principal-display-name-not-identity] A `displayName` is never identity or a matching key

`displayName` is never identity and never a matching/resolution key.

#### `IdentityBasis`

```lumen!
---: How a service established a principal's identity.
---jsonschema: { open: true }
type IdentityBasis is union {
  ---: The writer asserted the identity; the service did not verify it.
  "writer-supplied"
  ---: The channel authenticated the identity when the change arrived.
  "channel-authenticated"
  ---: The basis is not recorded.
  "unknown"
}
```

##### Requirements

###### [identity-basis-open-union] An unrecognized identity basis is tolerated and admitted by the schema

Open union — a reader MUST tolerate an unrecognized basis, and the GENERATED JSON Schema MUST
admit one: a declared-open union lowers to an OPEN schema (an `oneOf` that validates an unknown
arm — no closed `oneOf`/`enum`, no `unevaluatedProperties` gate), never a closed form that rejects
the arm a reader MUST tolerate. New authentication bases are added without a breaking change.

#### `CallerProvenance`

The caller-suppliable part of provenance, sent on `call` ([[core.lumen#Request]]) and in the `BDP-Provenance` request header of every write (`create`, `put`, `patch`, `delete`) — the principals the caller attests, a free-text message, and opaque metadata. The service-supplied fields of [[core.lumen#Provenance]] (`inception`, `committedAt`, `previousRevision`) are NEVER caller input and are absent here; the service composes the stored `Provenance` from this plus what it establishes.

```lumen!
---: The caller-suppliable part of provenance, sent on `call` and on every write.
type CallerProvenance {
  ---: The principals the caller attests took part. Optional — a caller may send only a `message`.
  principals?: [ CallerPrincipal ],
  ---: An optional free-text note describing the change.
  message?:    string,
  ---: Per-call opaque data (data, open).
  metadata?:   Metadata
}
```

##### Requirements

###### [caller-provenance-closed-input] Caller provenance is closed and carries no service-only fields

A caller supplies only this shape. Its `principals` carry only caller-assertable fields
([[core.lumen#CallerPrincipal]]) — no `basis` (service-assigned) and no channel-auth `authority`;
the service sets each principal's `basis` when it records the revision (`writer-supplied` for a
caller-attested principal, `channel-authenticated` for one it authenticates itself). The input is
closed: a member Core does not define here — including a service-only provenance field
(`inception`, `committedAt`, `previousRevision`) — is refused `400` (`invalid-parameter`). The
`BDP-Provenance` request header of `create`, `put`, `patch` and `delete` carries exactly this
shape, as JSON (Appendix D.5), under the same closed rule and the same `400`; every write already
declares `400`.

#### `CallerPrincipal`

The caller-suppliable subset of [[core.lumen#Principal]] — an attested identity with its optional label and roles. `basis` and the channel-auth `authority` are service-assigned, never caller input, so they are absent here.

```lumen!
---: |
  The caller-suppliable subset of [[core.lumen#Principal]] — an attested identity with its optional
  label and roles.
type CallerPrincipal {
  ---: The principal's identity URI. Need not be resolvable.
  id:           AbsoluteUri,
  ---: A saved human label — never identity, never a matching key.
  displayName?: string,
  ---: |
    Open set of roles this principal played in the change (initiator, contributor, …). A role grants
    no permission.
  roles?:       [ string ]
}
```

#### `StorageClass`

How a Resource is kept — whether it is persisted, not whether it is versioned (that is the scope's revision model). Durable is replicated and exported; ephemeral is local and never exported; intrinsic is computed by the service, not stored (capability beads are intrinsic).

```lumen!
---: |
  How a Resource is kept — whether it is persisted, not whether it is versioned (that is the scope's
  revision model).
type StorageClass is union {
  ---: Replicated and exported (persisted).
  "durable"
  ---: Local and never exported.
  "ephemeral"
  ---: Computed by the service, not stored.
  "intrinsic"
}
```

- `durable` — Replicated and exported (persisted). Whether its revisions are kept is the scope's `revisionModel`, not a property of the resource.

##### Requirements

###### [storage-class-export-durable-only] Export includes only `durable` resources

Export (the primitive) includes only `durable` resources; `StorageClass` is per-resource, so a
`durable` scope MAY hold individual `ephemeral` resources, and an `ephemeral` resource is local
state that is NEVER included in an export stream; `intrinsic` is computed by the service, not
stored.

###### [storage-class-intrinsic-validator-rev] An `intrinsic` resource carries a validator `rev`, not a revision

An `intrinsic` resource (computed, not stored — e.g. `/sys/capabilities` and the change log
`/sys/changes`; an `Alias` is NOT Intrinsic — it is stored client data, [[core.lumen#Alias]])
carries a CONTENT-DERIVED validator `rev`, so a conditional `show` / `If-None-Match` on it is
meaningful — that is the intended way to detect a change (e.g. a capability change). That `rev`
is NOT a revision: an Intrinsic keeps no `revisions` history and is not pinnable through a
pinned read. The validator `rev` is present even on an `unversioned` scope; it is the one stated
exception to `rev` being absent there ([[core.lumen#RevisionModel]]). Intrinsic changes are NOT emitted in the change log (`/sys/changes` is the
stored-resource stream); a client POLLS / conditional-`GET`s instead. A scope MAY surface
Intrinsic resources in an enumeration of the scope, but a client MUST NOT depend on their
presence or absence there.
(Interim — first-class versioning of Intrinsics stays available if a later need appears.)

###### [storage-class-intrinsic-wire-answers] Pinned reads and `revisions` of an `intrinsic` resource fault `400`

The wire answers for an `intrinsic` resource are fixed. A `show` pinned to a `rev` (by
`?revision=` or a ref that pins `rev`) faults `400` (`invalid-parameter`), at any `rev`, the
current one included. `revisions` of it faults `400` (`invalid-parameter`) too. A reference to
an Intrinsic never carries `rev`. A conditional `show` with `If-None-Match: "<rev>"` answers
`304 Not Modified` when the validator is unchanged, and the current representation otherwise.

###### [storage-class-revisions-scope-wide] Whether revisions are kept is scope-wide, not per-resource

Whether revisions are kept is a SCOPE-WIDE property, not per-resource: a scope's `revisionModel`
([[core.lumen#RevisionModel]], advertised in discovery) is `versioned` (mints revisions; write
refs `pinned`) or `unversioned` (mints none; write refs relax to `unpinned`). StorageClass is
orthogonal — it says only whether a resource is persisted.

#### `Timestamp`

```lumen!
---: RFC 3339 date-time; uppercase `T` and `Z`.
---jsonschema: { format: "date-time" }
type Timestamp is string
```

##### Requirements

###### [timestamp-rfc3339] A `Timestamp` is RFC 3339 with uppercase `T` and `Z`

A `Timestamp` is RFC 3339 with an uppercase `T` and `Z`.

#### `Duration`

A time span, such as a gate timeout or the age past which a purge applies. A client MAY accept a friendlier spelling (`--days 30`) and lower it to this form; the wire carries only the ISO 8601 text.

```lumen!
---: A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.
---jsonschema: { format: "duration" }
type Duration is string
```

##### Requirements

###### [duration-iso8601] A `Duration` is ISO 8601 with uppercase designators

A `Duration` is an ISO 8601 duration in the grammar of RFC 3339 Appendix A, with uppercase
designators (`P30D`, `PT15M`, `P1DT12H`).

#### `AbsoluteUri`

```lumen!
---: |
  Any absolute URI — a Problem `type`, a Principal `id`; need not resolve. NOT a resource reference
  (those are `ref<T>`).
---jsonschema: { format: "uri" }
type AbsoluteUri is string
```

#### `AbsoluteHttpUrl`

An absolute, dereferenceable http(s) URL — a `Location` response header, a service link, an export stream's scope URL. Distinct from `AbsoluteUri` (any absolute URI, which need not resolve and may be a non-HTTP ref): an `AbsoluteHttpUrl` is expected to resolve over HTTP.

```lumen!
---: |
  An absolute, dereferenceable http(s) URL — a `Location` response header, a service link, an export
  stream's scope URL.
---jsonschema: { format: "uri" }
type AbsoluteHttpUrl is string
```

#### `SemVer`

```lumen!
---: A semantic-version string.
type SemVer is string
```

#### `integer`

A whole number — JSON `number` restricted to an integer value. Distinct from `number` (which admits fractions) so a typed or generated client maps it to an integer type (e.g. i64); on the wire it is an integer-valued JSON number. Use `integer` for counts, bounds, positions and priorities; keep `number` for genuinely fractional values (a score, a ratio).

```lumen!
---: A whole number — JSON `number` restricted to an integer value.
---jsonschema: { type: "integer" }
type integer is number
```

##### Requirements

###### [integer-no-magnitude-bound] An integer has no protocol-imposed magnitude bound

The wire value is an integer-valued JSON number with NO protocol-imposed magnitude bound; `i64` is
a client MAPPING HINT, not a wire limit. A client SHOULD follow I-JSON (RFC 7493 §2.2 — exact
integers within ±(2^53 - 1)) where it cannot carry a wider integer exactly. An arbitrary-magnitude
integer occurs only inside `body` (which Core does not interpret) or in a filter/`eq` against a
body member; its preservation is governed by the round-trip-fidelity rule ([[core.lumen#rep]]). An
advertised exact numeric bound defers to 0.2.4 (#611).

###### [integer-no-exact-decimal] A package using an exact-decimal type is refused

BDP admits no exact-decimal type. A package declaration whose type is, or contains, Lumen's
`decimal` or `decimal128` is refused when the package is installed (in 0.2.3, when a service is
configured with it at start). An exact quantity travels as a string type instead.

### 1.7 Relationships — a relationship is a resource

A relationship between two resources is not a construct of its own: it is a
Resource (a bead) whose body implicitly carries two endpoints and the
relationship's own properties, with its own identity, revision history and
provenance. There is no separate edge or link type. A relationship type is
declared with the `rel<F, T>` form and refined with `is`, e.g.
`type Dependency is unique acyclic rel<Issue, Issue> { note?: string }` and
`type Blocks is Dependency`.

#### `rel`

The relationship construct and its declaration form. `rel<F, T>` is a `Bead` body type that carries `source` (type F, the owning endpoint that asserts the relationship) and `target` (type T), plus the relationship type's own properties; its resource is `rep<rel<F, T>>`. A relationship type is declared `type X is <modifiers> rel<F, T> { <edge-fields> }` — a nominal refinement whose trailing record extends the body; a bare `<modifiers> rel<F, T>` is the same shape without the nominal identity. The declared name is the body type; `ref<X>` references the relationship, `rep<X>` is its representation.

```lumen!
---: The relationship construct and its declaration form.
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

##### Requirements

###### [rel-relationship-is-resource] A relationship is a resource, and its writes leave endpoints untouched

A relationship IS a resource (a bead — its authority is an authoritative body): it has its own
identity, revision history and provenance. Body is implicit — `source`/`target` are not written,
and the `{ <edge-fields> }` are ordinary body properties, not a second "edge metadata" bag.
Changing a property mints a new revision of the relationship itself; creating or deleting a
relationship does NOT touch either endpoint's revision. A relationship is a valid reference
target, and its endpoints MAY themselves be relationships.

###### [rel-referential-integrity-disposition] Referential integrity is a declared `cascade` or `dangle` disposition

Nothing distinguishes a relationship but its structural `source`/`target` pair — a bare `ref<T>`
in any other body field is data, not a relationship; an edge is a declared relationship type,
never an incidental reference. Referential integrity is a DECLARED DISPOSITION, not a fixed
property of a reference's kind: a relationship type (governing its `source`/`target`) carries
`/// referential-integrity: cascade | dangle`, default `dangle`. A `dangle` reference TOLERATES
a retired target — it resolves to the tombstone (an unpinned `show` faults `410 Gone`) and the
relationship MAY outlive its endpoint. A `cascade` reference MUST NOT dangle: deleting its
target either REAPS the reference (under `delete`'s `cascade`) or is RESTRICTED (`delete`
without `cascade` faults `referential-integrity` (409) while a `cascade`-typed dependent
stands). The disposition is the only thing `cascade` vs `dangle` changes, and reaping is
transitive over `cascade`-typed edges; see [[core.lumen#delete]]. In 0.2.3 the attribute is
declared on relationship TYPES only (governing `source`/`target`); a `ref<T>` body property that
merely points AT a resource (a note, an annotation) is SOFT and always `dangle` — a per-property
opt-in is a later profile. Core declares the disposition MECHANISM and its `dangle` default but
NO `cascade` type of its own — `rel<F, T>` and every relationship Core defines are `dangle`; a
`cascade` disposition is POLICY an extension declares on one of its relationship types
(inherited down `is`). The `referential-integrity` (409) fault surface is therefore
unconditional ([[core.lumen#delete]]), while its triggering population is whatever
`cascade`-typed types the loaded extensions supply: a scope with none loaded never restricts,
and the machinery stands inert but conformant. Deletion is the resource tombstone
([[core.lumen#delete]]) — a terminal revision that keeps the id and history; a true destroy
(purge) is a separate, rare operation, not a base primitive.

###### [rel-unique-natural-key] A `unique` relationship has one deterministic id per pair

`unique` is the optional uniqueness modifier — `unique rel<F, T>` keys the relationship by its
natural key (the type that DECLARES `unique`, `source`, `target`) and derives its id
deterministically, so the same logical relationship resolves to one id in every replica. Without
`unique`, each takes a surrogate id and several over the same pair coexist as distinct
resources. A subtype inherits `unique` and keeps its declaring type's key, so there is at most
one relationship per pair across the declaring type and all its subtypes: a `Dependency`
declared `unique` on its abstract parent admits one edge per pair, whichever subtype it is. A
concrete type that declares `unique` itself keys per type, so two such types over the same pair
(e.g. `Blocks` and `Related` over A→B, each declaring `unique`) coexist as distinct resources
with distinct ids. Re-typing a relationship is a delete + create, not a same-id mutation. Graph
modifiers constrain the relation as a whole — `acyclic` (a DAG), `symmetric`, `reflexive`; the
default is irreflexive and `acyclic` implies it.
Reachability and traversal through relationships are a corelib surface, not Core.

### 1.8 Computed properties — derived, and revision-transparent

`computed` is a body-property modifier, NOT a type — it sits with the
access-mode family, whose one other member is `readonly`. A field
marked `computed` is DERIVED — a pure function of the store's authored state,
not authored input — and carries one rule: a derived value leaves no trace in
the revision stream. It never contributes to the revision (a change in a
computed value alone mints no new Rev and emits no ChangeEvent — the
state-unchanged rule already excludes it), it is excluded from any content
hash, and it surfaces read-only (a write that sets it is ignored, never
authored). Its storage is unspecified — recompute on read, or cache — provided
the authoritative value stays the function of authored state and the cache
never appears in the revision stream. Core declares only the category and this
contract; the derivation itself is supplied by an extension, never by Core.

> **Open** — the exact grammar by which `computed` and the access-mode
> modifiers attach to a field is settled with that modifier family in the
> Lumen scrub.

### 1.9 Aliases — a second name that overlays the scope root

An alias is a second name for a resource. It is itself a resource — an `Alias`
bead parked in the reserved `sys/aliases/` namespace — so it is bound, read,
repointed and removed with the ordinary primitives, and keeps its own history.
No alias-specific PRIMITIVE exists; the alias verbs are a stdlib facade over
these primitives (a callable facade is not itself a primitive). Aliases are
present only when the scope advertises the `aliases` capability ([[core.lumen#AliasCaps]]).

#### `Alias`

A named pointer — a second name for a resource. The alias's own id is the name, under the reserved `sys/aliases/` root; its `target` names the resource the name stands for.

```lumen!
---: A named pointer — a second name for a resource.
type Alias is Bead {
  ---: |
    The resource this name stands for — a SOFT, SINGLE-HOP reference to a resource in the SAME
    scope.
  target: ref<any>
}
```

- `target` — The resource this name stands for — a SOFT, SINGLE-HOP reference to a resource in the SAME scope; never another alias (no chains) and never a foreign scope. Tolerates a retired target (resolves to its tombstone).

##### Requirements

###### [alias-stored-bead] An `Alias` is stored client data managed by the primitives

An `Alias` is an ordinary Bead at `sys/aliases/{name}` — STORED client data, never `intrinsic`
([[core.lumen#StorageClass]]): it is exported, its changes appear in the change log, and under
`versioned` repointing mints a revision, so an alias carries its own history. It is managed
entirely through the existing primitives, addressed directly at `sys/aliases/{name}` — `create`
with an EXACT `requestedId` binds a new name (fail-if-exists, as everywhere: `identity-taken` on
a live name), `put` binds or repoints it (a bare `put` is the upsert; under `If-None-Match: *`
it binds only when the name is free and faults `identity-taken` on a live name — UNIQUENESS
below; [[core.lumen#put]]), `patch` repoints it, `delete` removes it, `show` reads it, and `enumerate`
(filtered to aliases and on `target`) finds the names that point at a resource. An
alias's name is always chosen by the caller: a `create` under `sys/aliases/` with no
`requestedId`, or with the `prefix` arm, is refused `invalid-parameter` (400). These are the
only writes sanctioned under the reserved `sys` root ([[core.lumen#PathString]]), and only while
the scope advertises `aliases`. `target` is a SOFT reference: a deleted target is not rewritten,
so an unpinned alias then resolves to the target's tombstone and faults `410 Gone`.

###### [alias-name-is-id] An alias name is a whole id, never matched by prefix

A NAME IS AN ID. `{name}` is everything after `sys/aliases/` and, like any id, MAY contain `/`:
the binding at `sys/aliases/foo/bar/quux` makes `foo/bar/quux` a second name, so `GET
/foo/bar/quux` resolves through it. Resolution matches the WHOLE id, never a prefix — an alias
named `foo` does not capture `foo/bar`, and a resource at `foo/bar` does not block an alias
named `foo`. A name whose first segment is reserved (`sys`, `bdp`) cannot be bound: it is
refused `invalid-parameter` (400).

###### [alias-overlay-resolves-target] Operations on an alias name act on its target

THE OVERLAY (resolution, not an operation). When the scope advertises `aliases`, id resolution
gains one step: a bare scope-root id that names an `Alias` resolves THROUGH it to the alias's
`target` before the operation runs. So `show`, `put`, `patch` and `delete` on an alias name act
on the TARGET, and a read returns the target's `id`/`rev` — the alias leaves no trace in the
result. A guard follows the same resolution: `If-Match` and `?precondition=` are judged against
the TARGET, after the hop. The one exception is `put` under `If-None-Match: *`, which asserts
that the NAME is free and is judged BEFORE resolution — a live alias holds the name, so it
faults `identity-taken` (UNIQUENESS below). The primitives are unchanged; only id resolution
carries the extra hop. The binding itself is addressed directly at `sys/aliases/{name}`, never
through the overlay, so `delete sys/aliases/{name}` removes the name while `delete {name}`
deletes the target. Because a dereferenced read never reveals that a name was an alias, the two
interrogations are explicit: a `show` on `sys/aliases/{name}` (present ⇒ it is an alias) and the
filtered `enumerate` (the names that point at a target).

###### [alias-single-hop] An alias names a non-alias target in its own scope

SINGLE HOP, SAME SCOPE. `target` names a resource in the alias's own scope and MUST NOT name
another `Alias` — binding an alias whose target is a live alias is refused `invalid-parameter`
(`400`), so chains and cycles are unrepresentable. The overlay resolves by TRANSPARENT REWRITE
(no `3xx`): `GET {name}` is served as `GET {target}` and the reply carries `Content-Location:
/{target}` naming the target's canonical id (a cache still keys on the request target URI, not
on this header; an unsafe request invalidates the named URI per RFC 9111 §4.4). The reverse
lookup — `enumerate` filtered on `target` — matches `target` against the canonical id
string.

###### [alias-name-uniqueness] A name is held by a resource or an alias, never both

UNIQUENESS. A scope-root name is held by AT MOST ONE claimant — a resource OR an alias, never
both. `create`, or a `put` under `ifAbsent` (`If-None-Match: *`), at a name that is a live alias
is refused `identity-taken`; a bare `put` there is NOT a claim — it resolves through the alias
and writes the target (THE OVERLAY above), because every `put` is id-rooted and the guard is
what discriminates, exactly as for a retired id ([[core.lumen#put]]). Binding an `Alias` whose
name is a live resource id is refused likewise; and the id a server mints for an unrequested
`create` avoids live alias names exactly as it avoids live ids. The guarantee spans both claim
paths at once.

## 2. Beads

A bead is a resource whose body consists of schematized properties whose type is
identified by a type path and optionally defined by an authority. A bead type is
written as the BODY alone, tagged `is Bead`:
`type Issue is Bead { title: string, status: string }` — `Issue` IS the body
record, and its resource is `rep<Issue>` (§1.4). `Bead` is a vacuous type marker
(intention + static enforcement), the implicit root of the type path, adding no
path segment. "Content" (`is Content` — a media-type `type`, an opaque `body`)
is the complement; the marker also carries the authority intention (a defining-document
ref ⇒ bead; a registry ref like IANA ⇒ content), and `authority` is optional, so
a bead MAY be duck-typed. The definitional bead types (`Stream`, `Operation`)
are how BDP describes streams and operations — each is a `Bead` body type whose
resource is a `rep<…>`, with no separate `…Bead` wrapper type. The type-definition
bead moves to a stdlib profile in a later RC — it is not a Core concern.

Content is a bare Resource — no narrowing: `type` is a media type named by a
registry, `body` is raw bytes/text. (See the worked examples at the end.)

### 2.1 Types — the type-path model & the value-schema

path = chain. Bead subtypes use single inheritance; the `is` chain builds the
element path, which is `type.id`:
  type Issue is Bead  { … }   → "issue"
  type Task  is Issue { … }   → "issue/task"
Only one `is` parent is allowed — that is what makes the path (a tree) unique.
A type-path PREFIX test is SEGMENT-bounded: a prefix matches only at a `/`
boundary (or the whole path), so `issue` matches `issue` and `issue/task` but NOT
`issuecomment`. Naive string-prefix matching false-matches siblings — a real bug,
and it governs every capability query (`dependency/ready-affecting/*`). A path prefix
COINCIDES with refinement ancestry only WITHIN a module; `is-a` itself is DEFINED as
`supertypes`-membership ([[core.lumen#BeadType]]), never a path-prefix scan — across modules
a foreign name never enters the path, so the prefix cannot see the refinement is-a must (the
cross-module note below).
A segment is the type NAME kebab-cased (PascalCase/camelCase → kebab): `Issue` → "issue",
`IssueComment` → "issue-comment", `HardBlocking` → "hard-blocking", `ReadyAffecting` →
"ready-affecting" — matching the dependency types and the cli-flag convention; NOT
lowercase-run-together ("issuecomment" is wrong).

inheritance (how a chain flattens to one effective schema):
  - additive: a child has all parent fields plus its own
  - narrowing-only override: narrow a type, or optional→required; never widen or
    drop — preserves substitutability (ref<Issue> may hold a Task)
  - a same-named child field must be a narrowing, else a diagnostic

resolver (Types-layer capability, NOT core): walk the pinned path base→leaf and
merge per the rules — the path is the plan. A pinned authority ⇒ the effective
schema is immutable and cacheable. A cross-document parent is a `refines` ref the
resolver follows across authorities.

cross-module: a foreign name never enters the path. A cross-module `is` makes the
child a local root whose `refines` holds a resolved ref (identity carries a ref,
not a name). Within a module the type == schema-ancestry; across modules the type
stays local and "is-a" is a `refines`-graph query (a capability), not a type-prefix scan.

refinement vs union: refinement (`is`) = open type hierarchy, path-addressed;
`union` = closed value-level sum type.

#### `ParameterDeclaration`

One parameter of an operation — its name, its type, whether it is required, its description, and an open bag for tools. A default value is NOT a core concern; it is a CLI surface hint, and a tool that wants one carries it in the parameter's `metadata`.

```lumen!
---: One parameter of an operation — its name, its type, and whether it is required.
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  required?: bool,
  ---: What the parameter means, for a reader.
  about?:    Markdown,
  ---: An open bag for tools (`extern.*` namespaces); BDP never interprets it.
  metadata?: Metadata
}
```

#### `BeadSchema`

REFLECTION-INCREMENT (docs/design/reflection-beadtype.md §1): dropped `Nominal`
and the type-as-value arm (was `TypeRef { to }`; no nominal DATA types to name — `Url`/`DateTime`
are `Scalar { format }`); added `Ref { to? }` (`ref<T>`, the previously unspellable arm); renamed
`Record.fields` → `properties` (+ `access?`); added fixed constraint facets to `Scalar`/`Array`.
FOLD (#707/#587/#708): facet spellings → JSON-Schema-exact keywords (`minimum`/`maximum`,
`exclusiveMinimum`/`exclusiveMaximum`/`multipleOf`, `uniqueItems`) so the structural projection
is deterministic over its defined subset (schemas beyond it ride the `JsonType` escape verbatim);
`JsonSchema { text }` → `JsonType { jsonSchema: JsonSchemaSource, id? }` (a JSON Schema doc by
value or URL); `required: false` stated as optionality (presence), not nullability; added
`integer` to `Scalar.of` (a JSON Schema scalar kind) so reflection preserves it, not flattened
to `number`.

A type written down as a value — the structural, ref-preserving type representation. (A `schema` has no identity, so a type-as-value is a `schema`.)

```lumen!
---: A type written down as a value — the structural, ref-preserving type representation.
type BeadSchema is
    Scalar  { of: "string" | "number" | "integer" | "bool" | "bytes",
              constraints?: { minimum?: number, maximum?: number,
                              exclusiveMinimum?: number, exclusiveMaximum?: number,
                              multipleOf?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
  | Literal { value: any }
  | Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly",
                              about?: Markdown, metadata?: Metadata } ], open: bool }
  | DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
  | Union   { options: [ BeadSchema ] }
  | Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
  | Set     { element: BeadSchema, on?: [ LocalName ] }
  | Ref     { to?: TypeRef }                                  // ref<T>; `to` omitted ⇒ ref<any>
  | JsonType { jsonSchema: JsonSchemaSource, id?: string }    // a JSON Schema doc, by value or URL; `id` = JSON Pointer into the resolved doc
```

##### Requirements

###### [bead-schema-wire-form] A `BeadSchema` travels as its union; only its projection is deterministic

A `BeadSchema` value serializes as the discriminated union declared below (`Scalar { of }`,
`Record { properties }`, `Ref { to? }`, `JsonType { jsonSchema }`, …) — that is its wire form,
and a descriptor producer and consumer exchange THAT shape. Separately, an external tooling step
PROJECTS a `BeadSchema` to a JSON Schema document (and an OpenAPI contract) for external
consumers; it is that projection — not the `BeadSchema` value itself — that is DETERMINISTIC
over a DEFINED STRUCTURAL SUBSET (the constraint facets below are exactly the JSON Schema
validation keywords), so the v0.2.0 freeze is NOT reopened. A schema with features OUTSIDE that
subset (e.g. a `description` annotation, `Set.on`) rides the `JsonType` escape, which carries
the original JSON Schema document VERBATIM and lossless; no byte-identity is claimed beyond the
structural subset. Only genuinely open data uses `{ ...: any }`; a written-down type uses this.

###### [bead-schema-closed-union] The schema union is closed but for the `JsonType` escape

The union is CLOSED and fully structural but for the one advertised `JsonType` escape — a JSON
Schema document carried by value or URL ([[core.lumen#JsonSchemaSource]]), the OPAQUE
PASS-THROUGH an implementation falls back to when it cannot project the schema. There is NO
nominal-type-as-value arm: a schema value is either a STRUCTURE (the structural arms) or a
resource REFERENCE (`Ref`). Nominal refinement of a bead type lives on the bead
(`BeadType.refines`), not here.

###### [bead-schema-optional-not-nullable] An optional property is distinct from a nullable one

A `Record` property's `required: false` means the property MAY BE ABSENT — optionality
(presence) — DISTINCT from a nullable type, which admits `null` while the property is PRESENT;
absence and null are not the same, so a discovered definition distinguishes `title` (required)
from `title?` (optional) by this flag. A `JsonType`'s `id` is a JSON Pointer in URI-fragment
form (RFC 6901 §6 — a leading `#`, e.g. `#/$defs/ChangeEvent`) naming the referent definition
inside the RESOLVED document; `#` or omitted ⇒ the whole document. An `id` that does not resolve
to a schema node leaves the `JsonType` OPAQUE PASS-THROUGH ([[core.lumen#JsonSchemaSource]]),
never a rejection.

#### `JsonSchemaSource`

Where a `JsonType`'s JSON Schema document comes from — carried by value or by URL. A DU so the two are mutually exclusive (illegal states unrepresentable), internally-tagged `kind` like every protocol DU.

```lumen!
---: Where a `JsonType`'s JSON Schema document comes from — carried by value or by URL.
type JsonSchemaSource is
    Inline { text: string }
  | Url    { url: string }
```

##### Requirements

###### [json-schema-source-pinned-resolution] Schema references resolve only to pinned, trusted local documents

Exactly one source, by construction. `Inline` carries the JSON Schema document verbatim and
self-contained. `Url` NAMES a document to resolve: resolution MUST be pinned and trusted (a known,
vetted document), NEVER a blind fetch of a URL that arrived on the wire. The SAME rule binds every
reference a schema document resolves, whichever arm carries it: a `$ref` / `$dynamicRef` /
`$schema` (or a redirect) met while processing an `Inline` body OR a resolved `Url` document is
followed ONLY to pinned, trusted, already-local documents — a reference to an unapproved target is
NOT fetched, and no value that arrived on the wire steers an outbound network read. A scope that
does not resolve a given `Url` (or does not support a given `Inline`, or meets an unapproved
reference) treats the carrying `JsonType` as OPAQUE PASS-THROUGH — it carries the body unchanged
on read/write, performs NO structural validation or projection, MUST NOT claim it validated, and
never rejects the resource for it; support is capability-advertised. The `Url` arm is in the type
from day one, so lighting up URL resolution later is NOT a wire change.

#### `LocalName`

```lumen!
---: A short identifier token for a view or a well-known name; leading letter.
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

**Type references (how one type names another, across documents).**

#### `TypeRef`

The immutable, portable, globally-unique identifier for a type — the same two fields the envelope uses to name a resource's own type (`authority` + `type`), bundled into one value. A `Ref { to }` ([[core.lumen#BeadSchema]]) and a `BeadType.refines` edge carry a `TypeRef`; a resource's own type is this same pair unbundled into its envelope fields.

```lumen!
---: The immutable, portable, globally-unique identifier for a type.
type TypeRef {
  ---: The authoritative body that defines the type; absent ⇒ relative to the current document.
  authority?: Authority
  ---: The type path within `authority`'s namespace (the single-`is` chain).
  type:       PathString
}
```

##### Requirements

###### [type-ref-absolute-form] Only an absolutely scoped authority makes a `TypeRef` absolute

`authority` is OPTIONAL — a relative (same-document) reference omits it, as `refines` does
within one document. The ABSOLUTE form is what makes the pair globally unique and portable, and
authority-PRESENT is NOT by itself absolute: the `authority` ([[core.lumen#Authority]]) is
absolute only when it names its scope absolutely (an absolute BDP scope URL, or `scope: "uri"` +
an absolute URI), NOT a bare scope id that resolves relative to some receiving scope. A
resource's own type is this same pair unbundled into its `authority` + `type` envelope fields.

###### [type-ref-served-absolute] Every served `TypeRef` and `authority` is absolute

A TypeRef that is DISCOVERED or SERVED — carried in any type descriptor a scope returns through
discovery or `reflect` (a [[core.lumen#BeadType]], a `Ref { to }`, a `refines` edge, a
denormalized [[core.lumen#ChangeEnvelope]] `type`) — MUST carry its `authority` in that absolute
form; a scope NORMALISES every served TypeRef to absolute at the discovery boundary. A relative
or bare-scope authority is portable only within its own document: moving such a descriptor to
another scope would re-resolve it against the receiving scope and silently change the type's
identity, or resolve its property types against the wrong document. A nested relative TypeRef
inside a served descriptor (a `refines` chain, a property's `Ref { to }`) INHERITS the enclosing
descriptor's absolute authority as its resolution context — a consumer resolves it against that
inherited authority, never against the consumer's own scope. The same rule covers a resource's
own `authority` envelope member: every read (`show`, `enumerate`, `revisions`, `export`) and
every change event serves it absolute, so a read and its event never show two forms. A scope
MAY store it absolute or as given; only the served form is pinned.

###### [type-ref-filter-served-form] An `authority` filter compares against the served form

A filter condition on the `authority` member — in `enumerate`'s or `export`'s `where`, or a
write's `precondition` — compares against that SERVED form, never the stored one. A filter
value that omits its scope, or names it by a bare scope id, is first resolved against the
scope, as a served value is. An authority is a URI, not necessarily a URL: a value that is
already absolute — `scope: "uri"` with a URN, a `tag:` URI, an `https:` URL or any other
scheme, or an absolute BDP scope URL — is compared EXACTLY AS WRITTEN. It is never resolved as
if it were a relative URL, and never rewritten.

### Packages — a package's three member kinds, and their shared identity base

A PACKAGE is a unit of extension: a named body of declarations layered on the
Core primitives under one authority. A package consists of exactly three kinds of
MEMBER — the bead TYPES it defines ([[core.lumen#BeadType]]), the OPERATIONS it
offers ([[core.lumen#Operation]]), and the readable STREAMS it declares
([[core.lumen#Stream]]). Core defines the SHAPE of each member here; a package
specification supplies the contents. All three are declaration beads — read,
enumerated and reflected with the ordinary primitives (the stdlib `reflect` op rides
`call`) — so they share one identity base, [[core.lumen#PackageMember]].

#### `PackageMember`

The abstract identity base shared by a package's three member kinds — a BeadType, an Operation, or a Stream. It carries the member's own portable identity and nothing else; every member is one of the three. An `enumerate` over PackageMember with an `isType` filter is how `reflect` enumerates members by kind.

```lumen!
---: |
  The abstract identity base shared by a package's three member kinds — a BeadType, an Operation, or
  a Stream.
type PackageMember is Bead {
  ---: |
    The member's authoritative body — a URL; the member's identity-authority (NOT the bead's
    envelope authority).
  packageAuthority?: Authority
  ---: The member's own hierarchical name within its authority — its IDENTITY, not a reference.
  memberName:        PathString
  ---: What the member is and does, for a reader.
  about?:            Markdown
}
```

- `packageAuthority` — The member's authoritative body — a URL; the member's identity-authority (NOT the bead's envelope authority). Absent ⇒ relative / in-document.
- `memberName` — The member's own hierarchical name within its authority — its IDENTITY, not a reference. For a BeadType this is the `type` a TypeRef cites.
- `about` — What the member is and does, for a reader: an operation's, a type's or a stream's description.

##### Requirements

###### [package-member-about-single-place] A declaration's description lives only in its `about`

A declaration's description lives in ONE place, its `about`: a package member's own `about`, a
[[core.lumen#ParameterDeclaration]]'s, a `Record` property's ([[core.lumen#BeadSchema]]), and
the return clause's ([[core.lumen#Signature]] `returns`). It is never copied into
`metadata.about`. A `metadata` bag on any of them carries tool namespaces (`extern.*`) only.
A scope serves a package member's `about` and every one of those bags VERBATIM, as the package
declared them; BDP never interprets `extern`.

###### [package-member-abstract] `PackageMember` is abstract, with three member types and no path segment

PackageMember is ABSTRACT. Its three refinements — [[core.lumen#BeadType]],
[[core.lumen#Operation]] and [[core.lumen#Stream]] — are the MEMBER-TYPE axis (what `reflect`'s
`--member-type` filter and an `isType` query key on); every member is one of the three, and
types refine further BENEATH each (a relationship type, for one, is a
[[core.lumen#RelationshipType]] `is BeadType`). Like [[core.lumen#Bead]] it is a VACUOUS marker
that contributes NO type-path segment: a type `is PackageMember` roots its own path exactly as
`is Bead` does, so `BeadType` / `Operation` / `Stream` keep the bare type-paths `"beadtype"` /
`"operation"` / `"stream"` (the base adds no `"package-member/"` prefix).

###### [package-member-identity-not-ref] `packageAuthority` and `memberName` are identity, not a type reference

`packageAuthority` + `memberName` are the member's own IDENTITY — WHO this member is, not a
reference TO a type. A [[core.lumen#TypeRef]] that CITES this member carries the same values in
its `(authority, type)`, but a TypeRef is a REFERENCE (a citation) while these are IDENTITY: the
DISTINGUISHED names mark that difference so the two roles never collapse — identity is what the
member IS, a TypeRef is a pointer to it. `packageAuthority` (the member's authoritative body — a
URL; absent ⇒ relative / in-document) is likewise DISTINCT from the bead's ENVELOPE `authority`,
which classifies the bead itself (type `"beadtype"` / `"operation"` / `"stream"` under the
defining authority): the two are the one authority CONCEPT ([[core.lumen#Authority]]) borne by
two different SUBJECTS — the member vs. the bead's own classification — not two kinds of
authority. A member's local BeadID is its ADDRESS (rebindable); this identity is PORTABLE, and
cross-scope references name it, never the local id.

###### [package-member-one-namespace] All members share one name namespace per authority

All three members share ONE name namespace per authoritative body — the member-type (BeadType /
Operation / Stream) is a FACET, not a path segment — so `packageAuthority` + `memberName`
identify ANY member uniformly: for a BeadType `memberName` is the type-path a `ref<T>` resolves
through; for an Operation / Stream it is the op / stream path in the same namespace.

#### `BeadType`

A type DEFINITION, reflected as a bead — a definition in the classical sense: the written-down structure of a type (`bodySchema`) together with its place in the refinement hierarchy (`refines` — the single parent type it specializes, from which `supertypes` is computed). Its resource is `rep<BeadType>`. A relationship type is defined by the [[core.lumen#RelationshipType]] refinement below, which adds the edge structure.

```lumen!
---: A type DEFINITION, reflected as a bead — a definition in the classical sense.
type BeadType is PackageMember {
  ---: |
    The immediate parent in the refinement hierarchy (MAY be cross-authority); absent ⇒ a root type.
  refines?:    TypeRef
  ---: True for a type that cannot be instantiated directly (only refined).
  abstract?:   bool
  ---: The written-down structure of the type.
  bodySchema:  BeadSchema
  ---: |
    SERVICE-COMPUTED — the transitive `refines` chain to the root (the type's ancestors), each a
    frozen TypeRef.
  computed supertypes: [ TypeRef ]
}
```

- `refines` — The immediate parent in the refinement hierarchy (MAY be cross-authority); absent ⇒ a root type. The binding edge from which `supertypes` is computed. SINGLE — one parent, never a list.
- `bodySchema` — The written-down structure of the type (for a relationship type, the edge body-fields; `source`/`target` are NOT body properties — see [[core.lumen#RelationshipType]]).
- `supertypes` — SERVICE-COMPUTED — the transitive `refines` chain to the root (the type's ancestors), each a frozen TypeRef; the is-a membership test reads this. As a non-settable member ([[core.lumen#rep]]) a caller-supplied value is refused on `create` (`400`) and IGNORED on `put`; it is present on read.

##### Requirements

###### [bead-type-single-refinement] `refines` names one parent, and `supertypes` is computed and frozen

`refines` names the immediate parent type — a [[core.lumen#TypeRef]] that MAY be cross-authority
(carrying another package's `authority`); absent ⇒ a root type. `refines` is the BINDING edge:
it is resolved when the type is DEFINED / installed (the ancestors' authorities MUST be
reachable then) to compute `supertypes`. `supertypes` is the SERVICE-COMPUTED transitive
`refines` chain to the root, each a frozen TypeRef — so an is-a membership query reads the
RESOURCE type's own frozen `supertypes` LOCALLY — a resource is-a `T` ⇔ `T` is the
resource's leaf `type` or is in its `supertypes`, reflexive — never re-resolving cross-authority at query time.
(What happens when an ancestor's authority is NOT reachable at definition — fail the install vs.
record a partial chain — is dependency-resolution policy, deferred to the 0.2.4 Package bead;
see package.lumen `dependsOn` / `lock`.) `bodySchema` is the type's structure as a
[[core.lumen#BeadSchema]] value. Refinement is SINGLE: `refines` is one parent, never a list (a
type's lineage is the single-`is` chain) — the comma form a relationship type uses on the Lumen
surface (`type Blocks is HardBlocking, acyclic rel<Issue,Issue>`) is ONE nominal parent plus a
relationship-structure RESTIPULATION (the modifiers carried on its
[[core.lumen#RelationshipType]] descriptor), not two parents.

###### [bead-type-relationship-descriptor] A type rooted at `rel` is described as a `RelationshipType`

A relationship type is not a side-facet but a REFINEMENT — its descriptor is a
[[core.lumen#RelationshipType]] (`is BeadType`), which a plain bead type is not. The service
describes a type with a RelationshipType descriptor exactly when the type's lineage roots at
core [[core.lumen#rel]] (`rel` is the type itself or is in its `supertypes` — the root `rel` itself qualifies, its
own `supertypes` being empty); an ordinary type gets a plain BeadType descriptor. The
RelationshipType carries the endpoints + graph / referential-integrity modifiers; the edge's own
body-fields stay in `bodySchema` (a Record), not a second edge-metadata bag.

#### `RelationshipType`

A relationship-type DEFINITION — the [[core.lumen#BeadType]] refinement that describes a `type X is <modifiers> rel<F, T>`. It adds, to the BeadType it refines, the endpoint types and the graph / referential-integrity modifiers that core [[core.lumen#rel]] governs; `source`/`target` are the relationship's structural endpoints (NOT `bodySchema` properties). A type's descriptor is a RelationshipType — rather than a plain BeadType — exactly when its lineage roots at `rel`. Enables `bd reflect` / `bd type show` to describe a relationship type fully.

```lumen!
---: A relationship-type DEFINITION — the BeadType refinement that describes a `rel<F, T>` type.
type RelationshipType is BeadType {
  ---: The source endpoint type F — the owning endpoint that asserts the relationship.
  source?:               TypeRef
  ---: The target endpoint type T. Absent ⇒ inherited.
  target?:               TypeRef
  ---: |
    The declared referential-integrity disposition ([[core.lumen#rel]]); absent ⇒ inherited,
    `dangle` at the root.
  referentialIntegrity?: "cascade" | "dangle"
  ---: |
    `unique` — keyed by the natural key (the declaring type, source, target); id derives
    deterministically.
  unique?:               bool
  ---: |
    `acyclic` — the relation is a DAG (implies irreflexive).
  acyclic?:              bool
  ---: |
    `symmetric` — the relation is symmetric.
  symmetric?:            bool
  ---: |
    `reflexive` — the relation is reflexive (default irreflexive).
  reflexive?:            bool
}
```

- `source` — The source endpoint type F — the owning endpoint that asserts the relationship. Absent ⇒ inherited from the refined relationship type.

##### Requirements

###### [relationship-type-inherited-modifiers] Relationship fields narrow or inherit down `refines`

A relationship type's lineage roots at core `rel` (a canonical [[core.lumen#TypeRef]], `type:
"rel"`), so its descriptor is a `RelationshipType` (`is BeadType`); `refines` (inherited from
BeadType) names the immediate relationship-type parent, or is absent at the root `rel` itself.
Each relationship field restates to NARROW and is otherwise INHERITED down `refines` (e.g. a
parent's `source: resource` narrowed to `source: Issue` in a child): `source`/`target` absent ⇒
inherited endpoints; `referentialIntegrity` absent ⇒ inherited, `dangle` at the root; a graph
modifier absent ⇒ inherited / its default. The modifiers are exactly core `rel`'s: `unique`
(natural key: the type that declares `unique`, `source`, `target`; deterministic id),
`acyclic` (a DAG; implies irreflexive), `symmetric`, `reflexive`. The descriptor-is-RelationshipType ⟺ `rel` is the type itself or is in its `supertypes`
correspondence is service-maintained.

### 2.2 Sequences — streams, cursors and sinks

A sequence is an ordered run of values of one item type: the members of a collection, results
an operation computes one after another, or events as they happen. BDP reads a sequence with
three names and writes one with two:

- a `Stream` is a descriptor bead for a readable sequence that a package or Core declares
  ([[core.lumen#Stream]]); `/sys/changes`, the change log, is one;
- `enumerate` takes a selection once and answers a `Page<T>`: the first values, and a `Cursor`
  in its `next`;
- a `Cursor` is an absolute URL the service mints, and `pull` follows it to the next window;
- a `Sink<T>` is an absolute URL a factory mints for one writer, and `push` writes to it.

§2.2.1 lays out reading: what `enumerate` applies to, the `Page`, the `Cursor` and `pull`;
§2.2.2 the `Stream` descriptor; §2.2.3 writing, with sinks and `push`; and §2.2.4 how an
operation hands a sequence back or takes one in.

**Finite and infinite.** A sequence is either FINITE or INFINITE. A finite sequence ends: after
its last value nothing follows. An infinite sequence never ends: another value may always
follow. The scope's current resources and a resource's revisions are finite; a Stream declares
which it is (`finite`, [[core.lumen#Stream]]), and the change log is infinite.

### 2.2.1 Reading — enumerate, the page and the cursor

**What `enumerate` reads.** `enumerate` applies to a sequence, and there are two kinds:

| sequence | address | items | finite? |
|---|---|---|---|
| the scope | `/` (so `GET /-/enumerate`) | its current resources | finite |
| a Stream | the Stream bead's id (so `GET /{stream}/-/enumerate`) | its `itemSchema` values | as declared |

`GET /{stream}` is a `show` of the descriptor; `GET /{stream}/-/enumerate` reads the values. The
change log is the Stream at `/sys/changes`, read with `GET /sys/changes/-/enumerate`
([[core.lumen#ChangeEvent]]).

`enumerate` takes the selection once (`where`, the projection, `sort`, `limit`) and answers in
JSON with a `Page`: the first values in `items` and, while the sequence continues, a `next`
cursor. The first values come back in the first response, so the caller can begin processing
after one round trip, and a short result needs no more. The enumerate URL itself (or its POST
form) is the restartable START of the sequence: it is what one piece of code hands another, and
fetching it again reads the sequence again from the beginning.

#### `Page`

One window of a sequence: some values, and how to get the rest. It is the one answer shape for
values handed back a window at a time, by `enumerate`, `revisions`, `pull` or an operation
(§2.2.4). `next` means one thing everywhere: the cursor that reads the next window. With no
`next`, nothing more follows. A `Page`'s items may be values of any type: resources from the
scope (`ResourcePage`), `ChangeEvent`s from the change log, a Stream's items from it.

```lumen!
---: One window of a sequence — some values, and how to get the rest.
---extern.jsonschema.name: "{T}Page"
type Page<T> {
  ---: The values in this window, in order (`ChangeEvent` for the change log).
  items:    [T],
  ---: The cursor that reads the next window; absent at the end of a finite sequence.
  next?:    Cursor,
  ---: Caught up with an infinite sequence?
  head?:    bool
}
```

- `next` — The cursor that reads the next window ([[core.lumen#Cursor]]). Present while the sequence continues; ABSENT on the last window of a finite sequence; an infinite sequence always carries one.
- `head` — Present and `true` on a window of an infinite sequence that reached the newest value: the reader is caught up, and `next` reads what arrives after it.

#### `ResourcePage`

A `Page` whose items are (possibly projected) representations ([[core.lumen#ProjectedResource]]),
each shaped by the projection the opening request carried (`select`/`include`/`omit`/`expand`;
absent ⇒ the full representation). It is the answer of an `enumerate` of the scope and of
`revisions`, and each window their cursors read.

It is a named use of `Page`, so its schema is `Page`'s with `items` typed as
`[ProjectedResource]`, published under the name `ResourcePage` (Appendix C).

```lumen!
---: A `Page` of (possibly projected) representations — what `enumerate` and `revisions` answer.
type ResourcePage is Page<ProjectedResource>
```

#### `Cursor`

The read handle: an absolute URL the service mints, bound to one sequence and the selection it came from. A client treats it as opaque, with one exception: it may set or replace the cursor's `limit` query parameter to size the next window. Fetching it is `pull` ([[core.lumen#pull]]).

```lumen!
---: |
  The read handle — an absolute URL the service mints, bound to one sequence and the selection it
  came from.
---jsonschema: { format: "uri" }
type Cursor is string
```

##### Requirements

###### [cursor-minted-url] A cursor is a minted absolute URL, opaque but for `limit`

A cursor is an absolute URL, and only the service mints one. A client never builds a cursor and
never edits one, except to set or replace its `limit` query parameter, which sizes the window
the next `pull` answers. A cursor is bound to one sequence and to the selection it came from:
the filter, the projection and the order travel inside it, so a `pull` repeats none of them.

###### [cursor-retry-never-skips] Fetching a cursor again never skips a value

Fetching the same cursor again never skips a value: it answers the window it answered before,
or, on a sequence that has grown since, that window and newer values after it. A reader that
lost a reply fetches the cursor again.

###### [cursor-validity] A cursor is good to its retention floor, or as long as the service keeps it

A cursor into an infinite Stream is good down to the Stream's retention floor
([[core.lumen#Retention]]); below it, `pull` faults `410` (`cursor-expired`). A cursor into a
finite sequence is good for as long as the service chooses to keep it; after that `pull` faults
`410` (`cursor-expired`), and the client starts again from the enumerate URL, which the cursor
never replaces.

###### [cursor-state-service-choice] A cursor may carry the whole read or key state the service keeps

How a cursor holds its read is the service's choice: it may encode the whole position and
selection in the URL, or keep state and key it by the URL (a selection too large for a URL is
the usual reason). A client cannot tell the difference and does not need to.

#### `Ordinal`

```lumen!
---: A value's position in its sequence; monotone within one Stream or one sink.
type Ordinal is integer
```

**Sequence types.** The values a cursor reads travel in one of three PATTERNS, each with exactly
one wire shape:

| type | pattern | media type | requests | where the next cursor rides | the end of a finite sequence |
|---|---|---|---|---|---|
| `page<T>` | windowed | `application/json` | one per window | the `next` of each `Page` ([[core.lumen#Page]]) | the last `Page` has no `next` |
| `jsonl<T>` | bulk | `application/jsonl` | one per run of values, as `limit` cuts it | a `Link: <cursor>; rel="next"` response header (D.6) | the last response has no `rel="next"` link |
| `sse<T>` | live | `text/event-stream` | one, held open | each event's `id` (D.7) | a final `end` event, then the response closes |

On an infinite sequence every `Page` carries `next` (and `head: true` once caught up), every
`jsonl` response carries a `rel="next"` link, and an SSE connection stays open. That is the only
thing on the wire that finite or infinite changes.

`feed<T>` is the caller's pick of the three, made with `transport` ([[core.lumen#Transport]]); it
is what `pull` returns. These name wire patterns, not schemas: none has a declaration of its
own, and the table is the whole of each. One cursor spans the three patterns: page in JSON,
catch up in JSONL, then hand the same cursor to SSE to follow.

#### `pull`

Follows a Cursor: `GET` on the cursor's URL answers the next values as a `feed<T>`. `transport` picks the pattern (`page` windowed, `jsonl` bulk, `sse` live). `pull` is the one primitive that offers `jsonl` and `sse` reads.

```lumen!
---
bdp:
  kind: primitive
  primitive: pull
about: Follow a Cursor — the next values of the sequence it reads.
openapi:
  operationId: pull
  method: GET
  pathItem: next
  tags: [Core]
  params:
    limit:
      in: query
      schema: number
      required: false
    transport:
      in: header
      name: transport
      schema: Transport
      required: false
  success:
    status: 200
  problem:
    status: [400, 404, 410]
---
fn pull(
    ---: The cursor to follow — a URL the service minted.
    next:       Cursor,
    ---: The pattern to answer in (`page`/`jsonl`/`sse`); absent, `page`.
    transport?: Transport,
    ---: The most values the next window carries, overriding the cursor's own.
    limit?:     integer
  ) -> feed<any>
```

How many requests a pull takes follows the pattern:

- On `page`, each request returns one window. While the `Page` carries `next`, the caller fetches
  that cursor for the next window.
- On `jsonl`, one request returns a run of values, as many as `limit` allows. While the response
  carries a `Link` with `rel="next"`, the caller fetches that cursor for the next run.
- On `sse`, one request opens an SSE connection that stays open and delivers values as they come.
  Each event's `id` is a continuation: a dropped connection reconnects to the SAME cursor URL with
  `Last-Event-ID` set to the last id it received, and resumes just after that event.

##### Requirements

###### [pull-at-the-cursor] `pull` is a `GET` on the cursor's own URL

`pull` is a `GET` on the cursor's URL, and the cursor is the whole address: there is no route a
client composes from a Stream's id. The `limit` query parameter, when the client sets it,
overrides the window size the cursor carries; `transport` is a request header. A `pull` carries
no selection: its filter, projection and order are the cursor's.

###### [pull-unknown-or-expired] An unknown cursor faults `404`, an expired one `410`

A `GET` on a URL that names no cursor the service minted faults `404` (`resource-not-found`).
A cursor the service no longer honours faults `410` (`cursor-expired`)
([[core.lumen#Cursor]]).

###### [pull-finite-end-signal] Each pattern signals the end of a finite sequence

THE END OF A FINITE SEQUENCE. A read that delivers the last value of a finite sequence says so
in its pattern's own terms, and nothing follows it. On `page` the `Page` carries NO `next`. On
`jsonl` the response carries no `Link` with `rel="next"` (D.6). On `sse` the service sends a
final event named `end`, with no data, and closes the response; a client that receives it does
not reconnect. Until the sequence has ended, and always on an infinite one, a read carries the
next cursor: the `Page` has `next`, a `jsonl` response has its `rel="next"` link, and each SSE
event has an `id`.

###### [pull-no-store] A `pull` answer carries `Cache-Control: no-store`

A `pull` answer MUST carry `Cache-Control: no-store`, as an `enumerate` answer does: a window
read from a live sequence is not a representation a cache may replay.

#### `Transport`

Choosing between `page<T>`, `jsonl<T>` and `sse<T>`. The transport encoding a caller selects (the `--transport` arm): `page` (windowed JSON pages), `jsonl` (bulk JSON-lines), or `sse` (live SSE). The token mirrors the typed projection — `page<T>` / `jsonl<T>` / `sse<T>`. `pull` takes a read `transport` (§2.2.1), and `push` takes a write one (§2.2.3); every other sequence read has one pattern: `export` answers in `jsonl`, and `enumerate` and `revisions` answer with a `Page`.

```lumen!
---: The transport encoding a caller selects (the `--transport` arm).
type Transport is "page" | "jsonl" | "sse"
```

##### Requirements

###### [transport-pull-only] Of the reads, `transport` is a parameter of `pull` only

Of the reads, `transport` is a parameter of `pull` only. `enumerate`, `revisions` and `export`
take none: each has one pattern, and a `transport` sent to one of them is not read.

###### [transport-first-answer-forms] `enumerate` and `revisions` answer a `Page`; `export` answers `jsonl`

The first answer of `enumerate` and `revisions` is a `Page` ([[core.lumen#Page]]), and a `pull`
of its `next` takes any pattern `pull` offers. `export` answers in `jsonl`.

###### [transport-vary-header] A header-dependent representation names that header in `Vary`

A response whose representation depends on a request header MUST name that header in `Vary` — at
least `transport` and `Accept` on a content-negotiated read, and any `BDP-*` request header a
scope reflects in the representation — so a shared cache keyed on the request URI cannot serve one
request's representation (a page) in answer to another (a `jsonl` stream). Omitting
`Vary` where the representation varies by a request header is NON-CONFORMANT, per RFC 9110
§12.5.5.

###### [transport-header-and-query] Conflicting header and query `transport` values fault `400`

`transport` is carried as the request header `transport`. A scope MAY ALSO honour it as a
`?transport=` query parameter; where it does, the header and the query form are ONE parameter — a
request supplying both with CONFLICTING values is malformed and faults `400`
(`invalid-parameter`). The header is the declared carrier; a client cannot assume the query form
is accepted unless it is the one it sent.

###### [transport-omitted-is-page] An omitted `transport` on `pull` resolves to `page`

On `pull`, an OMITTED `transport` resolves to `page` BEFORE any capability check, so a pull that
names no transport MUST NOT fault on transport. `page` is the floor no scope advertises, so a
scope that offers neither `jsonl` nor `sse` still answers.

###### [transport-floor-controls-honored] A read honors `limit` and `transport`, never ignoring them

A service offering a read MUST HONOR the controls it accepts — not merely declare them: `limit`
(window the result) and `transport` (encode in the selected transport) — and MUST fault `400` on
a malformed value. Silently ignoring a window size or a transport selector — returning the whole
set, or the default encoding, as if the parameter were absent — is NON-CONFORMANT (the
silent-failure class, like a dropped `where`). A declared parameter is a promise to act on it.

**Windows.** On the `page` pattern every response is a `Page` window `{ items, next?, head? }`:
the sequence is the logical whole, and `Page` is its one-request window, so `pull` returns a
Page, never a bare array. `enumerate` and `revisions` answer with a [[core.lumen#Page]] too, and
the later windows their `next` reads are Pages, so every window has one shape. `export` is the
exception: a bulk backup, it is a `jsonl` stream framed by `ExportBegin` and `ExportEnd`. A
`next` reads from just AFTER the window's last item; it is ABSENT at the end of a finite
sequence, never a `null` sentinel, and an infinite one always carries it. With `limit` absent a
request returns the whole current set in one Page, BOUNDED by the service's advertised
`maxLimit`: a larger set returns `maxLimit` items and a `next`, never an unbounded page. A `limit`
ABOVE `maxLimit` CLAMPS the same way and is NOT a fault, because `maxLimit` is a page ceiling the
caller pages past. (Contrast `limit-exceeded` (`400`), kept for a static bound a request CANNOT
page past, such as `maxBatch` on a write.)

### 2.2.2 The Stream descriptor

A Stream is a resource. `show` on it reads its descriptor (`rep<Stream>`): what its values are,
how far back a reader can start, whether it ends, and how its values are delivered. A package
declares its readable streams as Stream beads, and Core declares one, the change log at
`/sys/changes`. Reading its values never changes the descriptor.

#### `Stream`

The descriptor bead of a readable sequence — its item schema, retention, whether it ends, and its delivery. Its resource is `rep<Stream>`; its values are read with `enumerate` at `/{stream}/-/enumerate`.

```lumen!
---: |
  The descriptor bead of a readable sequence — its item schema, retention, whether it ends, and its
  delivery.
type Stream is PackageMember {
  ---: What each value is.
  itemSchema: BeadSchema
  ---: How far back a reader can start.
  retention:  Retention
  ---: True when the stream ends after a last value; absent or false, it is infinite.
  finite?:    bool
  ---: Every reader sees every value (`broadcast`, the default), or each value goes to one reader.
  delivery?:  "broadcast" | "single"
}
```

- `delivery` — `broadcast` (the default when absent): every reader's cursors read every value. `single`: a work queue, where each value goes to exactly one reader ([[core.lumen#Stream]] requirements).

##### Requirements

###### [stream-read-with-enumerate] A Stream's values are read with `enumerate`, never by `show`

A Stream's values are read with `enumerate` at `/{stream}/-/enumerate` and the cursors it answers;
a bare `GET /{stream}` is a `show` that reads the DESCRIPTOR. The fence keeps the two apart: a
Stream is a `show`-addressable resource, so the descriptor read and the value read would
otherwise be the same request.

###### [stream-order-fixed] A Stream's order is fixed, and `sort` on it faults `400`

A Stream's order is its own: values come in the order the Stream assigns them, each at its
[[core.lumen#Ordinal]]. An `enumerate` of a Stream that carries `sort` faults `400`
(`invalid-parameter`).

###### [stream-start-from] An infinite Stream starts at `from`, or at its oldest retained value

On an infinite Stream, `enumerate` takes `from`, an [[core.lumen#Ordinal]], as the position of
the first value to read; with none it starts at the oldest value still retained. A `from` below
the retention floor faults `410` (`cursor-expired`). `from` on the scope, or on a finite Stream,
faults `400` (`invalid-parameter`). Resuming from a saved position is not a parameter: the reader
fetches the cursor it saved.

###### [stream-rev-unchanged-by-values] Arriving values do not change a Stream's revision

A Stream bead's revision does NOT change when values arrive — the bead is not the sequence. A
Stream's values ride its own sequence, never the change log as changes to the descriptor.

###### [stream-finite-or-infinite] A Stream is finite or infinite, fixed at creation

A Stream is FINITE or INFINITE, fixed when it is created. An INFINITE Stream has no end: another
value may always follow. A FINITE Stream (`finite: true`) ENDS: after its last value nothing
follows, and a reader that has read through it has read the whole sequence. A finite Stream that
has not yet ended reads as an infinite one does until it ends ([[core.lumen#pull]]).

###### [stream-delivery-single] A `single` Stream gives each value to one reader's cursor chain

`delivery: single` makes a Stream a work queue: each value goes to exactly one reader's cursor
chain. A reader's chain starts at its `enumerate`, and each value it is handed is its own until
it advances. Advancing acknowledges: fetching a window's `next` confirms the window before it.
Fetching the same cursor again redelivers the same values to the same reader. A reader that stops
advancing for longer than the Stream's lease (a duration the service chooses for the Stream)
loses its unacknowledged values back to the pool, and a later reader receives them. This needs
state per reader, so a `single` Stream's cursors key state the service keeps
([[core.lumen#Cursor]]). A scope MAY refuse `single` in 0.2.3: it then faults `400`
(`invalid-parameter`) on an `enumerate` of a `single` Stream, and on a write that declares one.

#### `Retention`

How far back a reader can start; below the floor a cursor faults `cursor-expired`. A reader that falls below it resyncs: it takes a fresh `export` and follows the change log from the export's cut, a cursor into `/sys/changes` ([[core.lumen#ExportBegin]]).

```lumen!
---: How far back a cursor can resume; below the floor a cursor faults `cursor-expired`.
type Retention is union {
  ---: Every value is resumable; the stream is never trimmed.
  Forever
  ---: Resumable within a trailing window, bounded by time, count, or size.
  Window    { by: "time" | "count" | "size", amount: integer }
  ---: Compacted to latest-per-key; an optional window bounds the compacted tail.
  Compacted { window?: Retention }
}
```

### 2.2.3 Writing — sinks and push

The write side mirrors the read side. A factory answers a `Sink<T>` link, and `push` writes to
it, as `enumerate` answers a cursor and `pull` follows it:

| | read | write |
|---|---|---|
| factory | `enumerate`, or an operation | `import`, or an operation that takes streaming input |
| answers | a `Page<T>` with a `next` cursor | a `Sink<T>` link |
| primitive | `pull` (a cursor) | `push` (a sink) |
| transports | `page` · `jsonl` · `sse` | `page` (a batch per request) · `jsonl` (one streamed request) |
| position | each answer's `next` | `acceptedThrough` on each acknowledgement |
| retry | fetching a cursor again never skips | pushing an ordinal again is `Deduped` |
| flow control | the reader's pace | `credit` and `retryAfter` (`page`); TCP (`jsonl`) |
| end | no `next` | an explicit close; the final acknowledgement carries the outcome |

**Sending a sequence.** Only `jsonl<T>` can be sent. The other patterns describe a sequence
the receiver walks, and a service never calls back to its caller, so it cannot walk a
sequence the caller holds. A primitive takes at most one `jsonl<T>` parameter, and it is
the whole request body: `application/jsonl`, one `T` per line, with no enclosing array or
object. The target rides in the URL, every other parameter in the query string, and the request
context (cause, provenance, metadata) in the request headers of D.5.

A package never declares a sink. Streaming input into an operation is an operation that answers
a `Sink<T>`, made fresh for that call.

#### `Sink`

The write handle: an absolute URL a factory mints for one writer. `push` writes to it ([[core.lumen#push]]). Each factory call mints a fresh sink, private to the caller it answered.

```lumen!
---: The write handle — an absolute URL a factory mints for one writer.
---jsonschema: { format: "uri" }
type Sink<T> is string
```

#### `push`

Writes items to a Sink: `POST` on the sink's URL with a `jsonl` body of `PushEvent`s. On `page` the sink takes what it can now — it accepts a prefix, defers the rest under backpressure, and the writer re-offers from `acceptedThrough + 1`; on `jsonl` one request streams every item and TCP paces it. A keyed item (carrying a writer-assigned `ordinal`) is idempotent. `final=true` closes the sink and `abort=true` abandons it.

```lumen!
---
bdp:
  kind: primitive
  primitive: push
about: Write items to a Sink — `POST` on the sink's URL with a `jsonl` body.
openapi:
  operationId: push
  method: POST
  pathItem: sink
  tags: [Core]
  params:
    final:
      in: query
      schema: bool
      required: false
    abort:
      in: query
      schema: bool
      required: false
    transport:
      in: header
      name: transport
      schema: Transport
      required: false
  request:
    contentType: application/jsonl
  success:
    status: 200
    schema: PushAck
  problem:
    status: [400, 404, 410]
---
command push(
    ---: The sink to write to — a URL a factory minted.
    sink:       Sink<any>,
    ---: The items to write, in order; each a `PushEvent` of the sink's item type.
    items:      jsonl<PushEvent<any>>,
    ---: Close the sink once these items are taken; the acknowledgement is the final one.
    final?:     bool,
    ---: Abandon the sink; what was already applied stays applied.
    abort?:     bool,
    ---: `page` (a batch per request, the default) or `jsonl` (one streamed request).
    transport?: Transport
  ) -> PushAck
```

- `items` — The items to write, in order; each a `PushEvent` of the sink's item type. A keyed item carries a writer-assigned `ordinal`.
- `transport` — `page` (the default): the request is one batch, and the acknowledgement may accept a prefix and defer the rest. `jsonl`: the request streams every item, the sink reads as fast as it applies, TCP paces the writer, and nothing is deferred. `sse` faults `400` (`invalid-parameter`): a service never reads a stream from its caller.

##### Requirements

###### [push-fresh-sink-single-writer] Each factory call mints a fresh sink with one writer

A factory mints a FRESH sink for each call, private to the caller it answered. A sink therefore
has exactly one writer, so writer-assigned ordinals cannot collide and `(sink, ordinal)`
idempotency needs no strategy. A `POST` on a URL that names no sink the service minted faults
`404` (`resource-not-found`).

###### [push-idempotent-ordinal] A re-pushed ordinal is a benign `Deduped` no-op

Writing is idempotent on `(sink, ordinal)`. A keyed item — one carrying a writer-assigned
`ordinal` — is first-write-wins: a push of that ordinal again is a benign no-op success,
reported `Deduped`, never a fault. An item with no `ordinal` is taken and the sink assigns the
next one, reported `Accepted`; a writer that may send again (after a lost reply, say) assigns
ordinals, because an item without one cannot be recognised and is taken again.

###### [push-backpressure-ack] Backpressure rides the acknowledgement as credit and a deferred tail

On the `page` transport backpressure rides the acknowledgement, not a reverse stream. The sink
takes a prefix of the batch up to its current admission `credit` (advertised as `window` in
discovery), marks the remainder `Deferred`, and returns `acceptedThrough` (the high-water
ordinal) with `credit` (how many more it will take now) and an optional `retryAfter`. The writer
holds the deferred tail and re-offers from `acceptedThrough + 1` after `retryAfter`; because
re-offering is idempotent, the writer tracks no per-item acknowledgement. The sink initiates
nothing — it only annotates each writer-initiated request. On the `jsonl` transport nothing is
deferred: the sink reads the body as fast as it applies the items, TCP flow control paces the
writer, and the one acknowledgement at the end of the body covers every item.

###### [push-backpressure-not-error] Backpressure is soft and distinct from `limit-exceeded`

Backpressure — a `PushAck` carrying `credit: 0` and a deferred tail — is soft and temporal, not
an error. It is distinct from `limit-exceeded` (`400`), the hard rejection of a request that
exceeds a static capability bound (e.g. `maxBatch`), fixed by shrinking the request.

###### [push-close-explicit] A sink closes only on `final` or its factory's end record

A sink closes only when its writer says so: a push with `final=true`, or an item the factory
defines as its end (`ExportEnd` for an `import` sink, [[core.lumen#import]]). The sink closes
once every item up to the close is taken; a `final` push whose tail is deferred does not close,
and the writer re-offers the tail with `final=true`. The acknowledgement that closes the sink is
the FINAL one: it carries `closed: true` and the factory's outcome in `report`. A closed sink
takes nothing more: a push whose items are all at or below `acceptedThrough` (a retry of the
close) answers the final acknowledgement again, and one carrying a new item faults `410`
(`resource-erased`).

###### [push-abort-explicit] A push with `abort=true` abandons the sink

A push with `abort=true`, on either transport, abandons the sink. It carries no items (one that
does faults `400`, `invalid-parameter`), and its acknowledgement carries `aborted: true`. What the
sink already applied stays applied: an abort undoes nothing. A dry run can detect errors in advance,
but only an explicit atomicity guarantee from the factory makes the write all or nothing. There is no `DELETE` of a
sink. An aborted sink takes nothing more, exactly as a closed one.

###### [push-eof-is-interruption] A body that ends without close or abort is an interruption

A request body that ends without `final` or `abort` — a dropped connection, or a `page` batch
that simply ends — is an INTERRUPTION, not an abort. The sink stays open: an empty push answers
the current acknowledgement, and the writer resumes from `acceptedThrough + 1`. A sink left
idle longer than its expiry, a duration the service chooses, is gone, and every push to it
faults `410` (`resource-erased`).

###### [push-item-meaning-factory] What an item does is the factory's definition

What a pushed item does is the definition of the factory that minted the sink. An `import` sink
applies each record as `put`/`create` do ([[core.lumen#import]]), so transactions, the change log
and provenance apply to it exactly as to those writes. A sink MAY refuse one item without
refusing the request: the item is reported `Conflicted`, counts toward `acceptedThrough`, and is
never re-offered.

#### `PushEvent`

>DB? Renaming waits on your word: `PushEvent` → `PushElement` changes a schema name only, but
`body` → `value` changes every pushed line on the wire, and bdp-rs, the vendored conformance
subject and the gate move with it.

One item offered to [[core.lumen#push]]. `body` is the payload (the sink's item type — which MAY be any value, not only a record, so `body: T` is deliberately unconstrained); `ordinal`, when present, is the writer-assigned position that makes the write idempotent (keyed). Absent, the sink assigns the ordinal.

```lumen!
---: One item offered to [[core.lumen#push]].
type PushEvent<T> {
  ---: |
    The writer-assigned position, for a keyed (idempotent) write; absent, the sink assigns one.
  ordinal?: Ordinal,
  ---: The item — the sink's item type.
  body:     T
}
```

#### `PushAck`

What [[core.lumen#push]] returns — the high-water ordinal taken, a per-item result, and the backpressure signal (`credit` + optional `retryAfter`). A short `results` with `credit: 0` and a deferred tail is normal flow, not an error. The acknowledgement that closes the sink is the final one, and carries the factory's outcome in `report`.

```lumen!
---: What [[core.lumen#push]] returns — the high-water ordinal taken, and a per-item result.
type PushAck {
  ---: |
    The high-water ordinal processed (applied or conflicted); the writer re-offers from
    `acceptedThrough + 1`.
  acceptedThrough: Ordinal,
  ---: |
    Per offered item, in order — accepted, deduped (idempotent re-push), deferred under
    backpressure, or conflicted.
  results:         [PushResult],
  ---: |
    How many more items the sink will take right now (admission credit); `0` means hold and retry.
  credit:          integer,
  ---: How long to wait before re-offering the deferred tail (seconds; maps to HTTP `Retry-After`).
  retryAfter?:     integer,
  ---: The sink this acknowledges; present on a factory's own answer, so the caller can push the rest.
  sink?:           Sink<any>,
  ---: Present and `true` on the final acknowledgement — the one that closed the sink.
  closed?:         bool,
  ---: Present and `true` on the acknowledgement of an abort.
  aborted?:        bool,
  ---: The factory's outcome, on the final acknowledgement (an `import` sink's `ImportReport`).
  report?:         any
}
```

- `sink` — The sink this acknowledges. A factory that answers with an acknowledgement (as `import` does) carries its fresh sink here while it stays open; a writer pushing to the sink already holds it.
- `report` — The factory's outcome, present on the final (`closed`) acknowledgement: for an `import` sink, its [[core.lumen#ImportReport]].

#### `PushResult`

```lumen!
---: The fate of one offered item.
type PushResult is union {
  ---: Taken at this ordinal.
  Accepted   { ordinal: Ordinal }
  ---: Already taken at this ordinal (idempotent re-push) — a benign no-op.
  Deduped    { ordinal: Ordinal }
  ---: Not taken on this request (backpressure); re-offer after `retryAfter`.
  Deferred
  ---: Processed at this ordinal but refused by the sink — it counts toward `acceptedThrough`.
  Conflicted { ordinal: Ordinal, id?: ref<any>, revision?: Rev, reason: string }
}
```

- `Deduped` — A benign no-op — EITHER an idempotent re-push (an ordinal already taken), OR, on an `import` sink, a content `dedup` skip (the resource is already present). Two distinct mechanisms, one fate ([[core.lumen#import]]).
- `Conflicted` — A per-item refusal: the item was PROCESSED (it counts toward `acceptedThrough`) but not applied, and a resume never re-offers it. Carries the [[core.lumen#ImportConflict]] shape (the same `ordinal` key and optional id/revision context), so the per-item fate and the folded [[core.lumen#ImportReport]] tally never disagree on what a conflict is.

### 2.2.4 Sequences from operations

An operation (§2.3) answers through `call`, and `call` carries one JSON value each way: the
arguments in, the outcome out. A sequence type is a wire pattern, not a JSON value, so an
operation does not declare `page<T>`, `jsonl<T>`, `sse<T>` or `feed<T>`, as its result or as a
parameter: it never returns or receives JSONL, or any other sequence, directly. Those are for
primitives.

So an operation:

- that hands back a sequence answers a [[core.lumen#Page]]: the first values and, while more
  remain, a `next` cursor the service minted, read with `pull` like any other;
- that takes a sequence by reference takes a [[core.lumen#Cursor]] — a start link such as an
  enumerate URL — and reads it with `pull`;
- that takes streaming input answers a [[core.lumen#Sink]], fresh for the call, and its caller
  writes to it with `push`.

### 2.3 Operations — call

An operation is a declared callable. `call` invokes it; it is the
only primitive with the rich Outcome (a user Operation has a declared
success/failure in its signature; the data primitives do not).

#### `Operation`

```lumen!
---: |
  An operation-descriptor bead body — the call contract and the behavioural guarantees. Its resource
  is `rep<Operation>`.
type Operation is PackageMember {
  ---: The call contract.
  signature:       Signature
  ---: Known to neither read nor write external state.
  pure?:           bool
  ---: Known not to write (reads allowed); pure ⟹ safe.
  safe?:           bool
  ---: Known to be idempotent.
  idempotent?:     bool
  ---: Known to commit as a single transaction. deferred to the scheduler.
  atomic?:         bool
}
```

Open: define `fn` / `command` at the core level, or leave it to the upper layers (extensions induce it)?

##### Requirements

###### [operation-effect-markers] Effect markers are three-valued, and `pure` implies `safe`

The effect markers (`pure`/`safe`/`idempotent`/`atomic`) are three-valued — present = a known
guarantee, absent = unknown. `pure` ⟹ `safe`; `pure:true` + `safe:false` is a rejectable
contradiction. The Lumen surface callable keywords lower to these fields (`fn` ⇒ pure).

###### [operation-is-resource] An `Operation` is a resource readable by `show`

An `Operation` is itself a RESOURCE — `rep<Operation>` ([[core.lumen#rep]]) at its
path-from-root. `show` on that path yields this descriptor (the `signature` and effect markers),
so resolving then reading a callable is meaningful and a scope offering `call` HOSTS its
callable operations as resources. Such a callable is TYPICALLY [[core.lumen#StorageClass]]
`intrinsic` — computed, not an authored stored bead — but it is a resource with a readable
representation, not a bare verb; a call-only scope still hosts show-able `Operation` resources,
so its resource traits describe them honestly.

#### `Signature`

```lumen!
---: |
  An operation's call contract — its interface, kept separate from the implementation and the effect
  markers.
type Signature {
  ---: The input record — the operation's parameter declarations.
  parameters?: [ ParameterDeclaration ]
  ---: The success type (T).
  success?:    BeadSchema
  ---: The declared failure type (E).
  failure?:    BeadSchema
  ---: The return clause as a whole — its description and tool bag.
  returns?:    { about?: Markdown, metadata?: Metadata }
  ---: Whether the operation mints a resource — informational metadata only.
  creates?:    bool
}
```

- `returns` — The return clause as a whole — its description and tool bag. For `Result<T, E>` it describes the outcome; each failure keeps its error type's own `about`.
- `creates` — Whether the operation mints a resource — informational metadata only; the created resource is returned in the call's declared `success` `Outcome`, NOT via a `201`/`Location`. A `call` success is always `200`.

**The call protocol: correlation, request/reply, result/outcome/problem.**

#### `Cause` · `CallId` · `Transaction` · `IdempotencyKey`

A correlation token shared down a causal chain — minted at an initiating (often detached) call and propagated unchanged to every call it sets off; `causedBy` points at the parent cause. Correlates all of one initiation's work. See bdp.md §6.

A correlation token naming one call — a node in the call tree; `calledBy` points at the parent call. Distinct from `Cause` (correlation to an initiation) and `Transaction` (the atomic commit). Diagnostic-tier.

A correlation token naming one atomic commit — shared by every change that commits together. Propagated by enlistment, not unconditionally (Required / RequiresNew / detach); crossing a scope forces a new one. See bdp.md §6.

```lumen!
---: A correlation token shared down a causal chain.
type Cause       is string
---: |
  A correlation token naming one call — a node in the call tree; `calledBy` points at the parent
  call.
type CallId      is string
---: A correlation token naming one atomic commit — shared by every change that commits together.
type Transaction is string
---: Caller-chosen key that makes a retried write safe to collapse onto the first effect.
---jsonschema: { pattern: "^[A-Za-z0-9_-]{1,256}$" }
type IdempotencyKey is string
```

#### `Request`

```lumen!
---: |
  What a caller sends to `call`. `arguments` is a name/value list whose shape the Operation's
  `parameters` dictate.
type Request {
  ---: The positional-by-name arguments, shaped by the Operation's `parameters`.
  arguments:      [ { name: string, value: any } ],
  ---: The cause that triggered this call (correlation).
  causedBy?:      Cause,
  ---: The parent call — its CallId (correlation, diagnostic-tier).
  calledBy?:      CallId,
  ---: The caller's part of provenance only — attested principals, message, metadata.
  provenance?:    CallerProvenance,
  ---: Collapses a retried call onto the first effect.
  idempotencyKey: IdempotencyKey,
  ---: Opaque per-call sidecar.
  // Open: rename the per-call metadata fields to requestMetadata / responseMetadata (and provenanceMetadata)?
  metadata?:      Metadata
}
```

- `provenance` — The caller's part of provenance only — attested principals, message, metadata; never server fields ([[core.lumen#CallerProvenance]]).

#### `Reply`

```lumen!
---: |
  What a `call` returns — flat, no context wrapper. `outcome` keeps the domain `Result` nested in
  `Outcome`.
type Reply {
  ---: What happened — the domain Result or a non-domain fate.
  outcome:      Outcome<any, any>,
  ---: The cause this call ran under (correlation).
  cause:        Cause,
  ---: This call's id (correlation).
  callId:       CallId,
  ---: The commit this call belonged to, if any.
  transaction?: Transaction,
  ---: Opaque per-reply sidecar.
  metadata?:    Metadata
}
```

##### Requirements

###### [reply-outcome-from-signature] A reply's `outcome` is narrowed by the operation's signature

The `outcome`'s `T` and `E` are those declared by the target Operation's signature (`success` /
`failure`); the envelope itself carries `Outcome<any, any>` and is narrowed only at the call site.

#### `Result`

```lumen!
---: A callable's own verdict — succeeded with a value, or failed with its declared error.
type Result<T, E> is union {
  ---: Succeeded, carrying the value.
  success { value: T }
  ---: Failed with the declared error (E).
  failure { error: E }
}
```

#### `Outcome`

```lumen!
---: What happened to an invocation — the domain Result, or a non-domain fate.
---jsonschema: { open: true }
type Outcome<T, E> is union {
  ---: The domain Result — success | failure.
  Result<T, E>
  ---: An undeclared failure (NOT an E) — carries a Problem.
  fault { problem: Problem }
  ---: Kill -9 — runs no compensation. `timed_out` is a cancel reason, with the scheduler.
  canceled { reason?: string }
}
```

>DB? you rejected an explicit `other { kind }` arm (it just moves the problem down
a level). Left as a declared-open union instead — new fates ride as new arms that
old readers tolerate. Confirm this is the resolution you want.

##### Requirements

###### [outcome-open-non-domain-arms] An unrecognized non-domain outcome arm is tolerated and schema-admitted

The non-domain set (`fault` · `canceled`) is open — a reader MUST tolerate an unrecognized arm,
and the GENERATED JSON Schema MUST admit one: a declared-open union lowers to an OPEN schema
(its `oneOf` validates an unknown arm — no closed `oneOf`/`enum`, no `unevaluatedProperties`
gate), never a closed form. This is the one sanctioned open union: the evolution surface for
invocation fates (a closed union cannot gain arms). A domain failure is `Result.failure`; a
non-domain failure is `fault`.

###### [outcome-present-means-settled] A present `outcome` means the invocation is settled

A present `outcome` means the invocation is settled, whichever arm it holds; a transient state
(running/waiting) is NOT an arm. Each arm is an open record — a reader MUST ignore a member it
does not know. Only `success` means the operation went as intended.

###### [outcome-internally-tagged] `Result` and `Outcome` carry an explicit `kind` in the body

Wire encoding — `Result` and `Outcome` lower to an INTERNALLY-TAGGED JSON object with a `kind`
discriminator: `{ "kind": "success", "value": T }` · `{ "kind": "failure", "error": E }` · `{
"kind": "fault", "problem": Problem }` · `{ "kind": "canceled", "reason"?: string }`. The HTTP
status aligns (200 success · 409 the domain failure · the Problem's own status for a fault),
but `kind` is explicit in the body so a reader never infers the arm
from the status alone.

#### `ProblemCode`

The closed set of Core problem codes — Appendix D.9's registry AS A TYPE, so it lowers to a JSON `enum` in the generated schema and a consumer DERIVES the register instead of transcribing the prose catalogue. Each has a stable problem-type URI `tag:bdp.dev,2026:problem/<code>` carried in `Problem.type`. Extension codes are declared in their own extensions, not here; a Core+extensions scope's `code` is this set OR an extension's (the extension's own `ProblemCode`), which is why Core's set is closed at the Core level, not open.

```lumen!
---: The closed set of Core problem codes — Appendix D.9's registry AS A TYPE.
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "temporarily-unavailable"
```

#### `Problem`

```lumen!
---: |
  An RFC 9457 problem document — what a `fault` carries, and the body of a failing response from the
  data primitives.
type Problem {
  ---: A URI naming the problem type.
  type:      AbsoluteUri,
  ---: A short human summary.
  title:     string,
  ---: The HTTP status code.
  status:    integer,
  ---: A stable, machine-readable problem code.
  code:      ProblemCode,
  ---: Whether a retry can help.
  retry:     "never" | "after-state-change" | "after-delay",
  ---: An optional human detail.
  detail?:   string,
  ---: An optional URI for the specific occurrence.
  instance?: AbsoluteUri,
  ---: RFC 9457 §3.2 extension members.
  ...: any
}
```

- `code` — A stable, machine-readable problem code. This Core schema validates exactly the closed [[core.lumen#ProblemCode]] set (the twenty Core codes, Appendix D.9) — it never widens to admit an extension code. Where a scope offers extensions, an extension-owned code appears in this member but is declared and validated by that extension's own `ProblemCode`, not Core's, so a Core+extensions scope's Problem validates against whichever register owns its code (Core's or an extension's), never both at once.
- `...` — RFC 9457 §3.2 extension members. `code` and `retry` are BDP's own; a service MAY add others, so a Problem document is open. Closing it would forbid the extensibility this type's own normative note relies on.

##### Requirements

###### [problem-rfc9457-members] A Problem uses RFC 9457 members and a `tag:` type URI

`type`, `title`, `status`, `detail` and `instance` are the RFC 9457 standard members; `code` and
`retry` are BDP EXTENSION members (RFC 9457 permits extension members). `type` is a stable,
machine-readable problem-type URI identifier (`tag:bdp.dev,2026:problem/<code>`, one per `code`
— Appendix D.9), not a bare token. A `tag:` URI (RFC 4151) identifies without being
dereferenceable, which RFC 9457 §3.1.1 permits.

###### [problem-fault-out-of-band] A fault is a Problem outside the declared return type

The fault model. Every primitive returns its declared value on success or faults with a Problem
— delivered out of band as the HTTP non-2xx response (RFC 9457), never part of the declared
return type; a fault is orthogonal to the value. Only `call` additionally carries a declared
failure (`Outcome.failure`, HTTP 409) — an operation's own "no". The data primitives have none:
a read returns a `rep` or faults. A Problem is the universal fault channel, not the `E` of a
`Result`.

###### [problem-http-status-governs] The HTTP status line governs over `Problem.status`

The HTTP status line is the NORMATIVE status of a fault; `Problem.status` is a copy that MUST
equal it, and where the two disagree the HTTP status governs — a conformance assertion about a
fault's status reads the HTTP status line, not the body member.

#### `call`

Invoke an Operation. Returns the Outcome directly (200 on success / 409 on a declared failure / Problem status on `fault`). The only primitive with the rich Outcome.

```lumen!
---bdp: { kind: "primitive", primitive: "call" }
---: Invoke an Operation.
```

Declared Problem statuses cover the pre-dispatch faults a reference service produces today:
400 (malformed `request`), 404 (unresolvable `operation`), 410 (erased `operation`). The
`unauthorized` and idempotency-mismatch faults named above await an authorization surface and
an assigned status respectively, and are not declared here yet.

```lumen!
---
openapi:
  operationId: call
  method: POST
  pathItem: operation
  tags: [Core]
  request:
    contentType: application/json
    schema: Request
  responses: [{ status: 200, schema: Reply, description: ok }, { status: 409, schema: Reply, description: declared failure — branch on the arm }]
  problem:
    status: [400, 404, 410]
---
fn call(
    ---: The operation to invoke (see [[core.lumen#Operation]]).
    operation: ref<Operation>,
    ---: The call input — arguments, idempotency key, and cause (see [[core.lumen#Request]]).
    request:   Request
  ) -> Reply
```

##### Requirements

###### [call-dispatch-rule] A pre-dispatch failure is a bare Problem with no `Outcome`

Dispatch rule — `call` is a primitive and may fault with a `Problem` like any primitive. A
PRE-dispatch failure (unresolvable `operation`, malformed `request`, unauthorized,
idempotency-key mismatch) faults as a `Problem` with NO `Outcome`: the operation never ran and
nothing is recorded. A POST-dispatch failure rides the `Outcome` (`Result.failure` → 409; `fault
{ problem }` → the Problem's status; `canceled`). So a bare `Problem` means the call could not
run; a `Problem` inside `Outcome.fault` means the operation ran and faulted.

###### [call-addressed-by-path] An operation is called at its own path-from-root

Addressing — `call` targets an Operation by its path-from-root (its resource id); `operation:
ref<Operation>` resolves to that path, and the client does NOT materialize an Operation bead
first. There is NO special short call form: any resolvable Operation is callable at its own
path-from-root — an INSTALLED package member at its `/sys/packages/<binding>/<name…>` address
([[core.lumen#PathString]]), or a stored / transiently-created operation at its own id. A
transient operation is callable the same way and by definition sits OUTSIDE `/sys/packages` (it
is not installed), so `/sys/packages` is where installed packages live, never a precondition for
`call`. (How a stored operation carries its mounted behaviour is deferred — the speculative
`implementation` carrier was removed from [[core.lumen#Operation]] this increment, re-addable
non-breaking once the stored-operation story is specced.)

###### [call-success-always-200] A successful `call` returns `200`, never `201` or `Location`

SUCCESS STATUS. A synchronous `call` that succeeds returns `200` carrying the `success`
`Outcome` — ALWAYS `200`, even when the operation mints a resource. An operation whose
[[core.lumen#Operation]] `creates` is true returns the created resource (its `ref` /
representation) INSIDE the success `Outcome`, never via a `201` / `Location`; `creates` is
descriptive metadata, not a status selector. A client branches on the `Outcome` arm, not on
`200`-vs-`201`. `call` never returns a `Location`.

###### [call-credential-terminates] The caller's credential is never forwarded upstream

CALLER CREDENTIAL TERMINATES AT THE SERVICE. `call` does NOT forward the caller's credential to
a system the operation fronts: a BDP service authenticates to any upstream under its OWN
identity. The caller's identity propagates only as attested [[core.lumen#CallerProvenance]] (the
`provenance` part of a [[core.lumen#Request]]), never as a relayed token. Per-caller end-to-end
delegation — passing the caller's own credential through to an upstream — is a future
capability, deferred to 0.2.4.

###### [call-may-answer-page] An operation may answer a `Page` whose `next` reads the rest

AN OPERATION MAY ANSWER A SEQUENCE. An operation whose result is a sequence MAY answer a
[[core.lumen#Page]]: the first values and, while more remain, a `next` cursor the service mints
for that call; the caller reads on with `pull` ([[core.lumen#pull]]). The cursor follows every
cursor rule ([[core.lumen#Cursor]]): fetching it again never skips a value, and once the service
stops honouring it `pull` faults `410` (`cursor-expired`) and the caller invokes the operation
again. A position the sequence has delivered is fixed: a later read of it delivers the same item,
at the same place in the sequence.

###### [call-may-answer-sink] An operation that takes streaming input answers a fresh `Sink`

An operation that takes streaming input answers a [[core.lumen#Sink]], minted fresh for that
call and private to its caller, and the caller writes to it with `push` ([[core.lumen#push]]).
What each pushed item does, and what the final acknowledgement reports, is the operation's own
definition.

## 3. Primitives — the uniform set

Dispatch is implicit: a request routes to the target resource. Beads take client
CRUD (create/put/patch/delete/enumerate/revisions); the three model-specific
primitives live with their models (§1.2 `show`, §2.2 `pull`/`push`, §2.3
`call`). This section is the uniform write/read surface over any
resource, then the export & change-notification cluster.

**The HTTP route table** (relative to a scope's base URL). Each primitive's `openapi.pathItem`
(resource / scope / sequence / next / sink / operation) resolves to a concrete route below. The URL
space has three parts:

- **an id space** — a resource is `/{id}`, where `{id}` is a free, slash-bearing string;
- **noun roots** — `/sys/*` for in-band system RESOURCES (addressed and read with `show`, e.g.
  `/sys/changes`, `/sys/capabilities`) and `/bdp/*` for the protocol's own fixed routes & artifacts
  (`/bdp/openapi` — static artifacts only);
- **the ACTION FENCE `/-/`** — a bare `-` segment separates a resource id (left) from a protocol
  action or projection (right). The fence (NOT a `:verb` suffix) is what carries actions, because
  an id is a free string: a `:` has URL-reference scheme ambiguity and the fleet's ids already bear
  colons (timestamp ids). At the scope root the left side is empty, so `/-/enumerate`, `/-/create` are
  scope actions. The fence is parsed on the RAW path (pre-decode) as the LAST `/-/`; the right side
  is validated against the closed, fence-free action set (else 404), and an id with a literal
  `-`-only segment is percent-encoded (`%2D`) — a write minting an unencoded bare `-` segment is
  refused — so no `%2D` forges the fence.

So `GET /` is free to be the discovery signpost, and nothing collides with an id.

| primitive | method | route | notes |
|---|---|---|---|
| discovery | `GET` | `/` | → `ServiceDescriptor` (the signpost; links mirrored in a `Link` header) |
| discovery | `GET` | `/sys/capabilities` | live, per-deployment `Capabilities` (a `show` on a `/sys` bead) |
| discovery | `GET` | `/bdp/openapi` | the static OpenAPI contract (RFC 8631 `service-desc`) |
| show | `GET` | `/{id}` | `?include=`/`?omit=`/`?expand=` (or `?select=`) projection; `?revision=` time-travel |
| enumerate | `GET` | `/-/enumerate` | enumerate the scope → a `Page` (the first resources, and a `next` cursor while more remain) |
| enumerate | `GET` | `/{stream}/-/enumerate` | enumerate a Stream, e.g. `/sys/changes/-/enumerate` (the change log) → a `Page` |
| create | `POST` | `/-/create` | body = the rep (`body: any`); fail-if-exists → `identity-taken` |
| put | `PUT` | `/{id}` | `If-Match` (OCC) · `If-None-Match: *` (create-if-absent) · `?precondition=` (state guard) |
| patch | `PATCH` | `/{id}` | `json-patch+json` body · `If-Match` · `?precondition=` |
| delete | `DELETE` | `/{id}` | `If-Match` · `?precondition=` |
| revisions | `GET` | `/{id}/-/revisions` | the resource's history → `Page` |
| call | `POST` | `/{opPath}/-/call` | invoke an operation → its `Reply` |
| pull | `GET` | the cursor's URL | follow a `Cursor` the service minted → the next values (D.1) |
| push | `POST` | the sink's URL | write jsonl to a `Sink` a factory minted → `PushAck` (D.1) |
| export | `GET` | `/-/export` | bulk scope serialization → JSONL (scope action) |
| import | `POST` | `/-/import` | open an import `Sink`, or load JSONL in one request → `PushAck` (scope action) |

`push` is NOT the stdlib `batch`: it writes to a Sink a factory minted. A read whose query string
overruns the URL budget MAY re-send under the fence as a body-form POST (`/-/enumerate`,
`/{stream}/-/enumerate`, `/{id}/-/show`) carrying the read's parameters, and an over-budget write guard MAY spill to
`POST /{id}/-/{put|patch|delete}` carrying an `Envelope` — body-form spill is OPTIONAL
and advertised (a minimal scope rejects over-budget with `request-too-large`). See Appendix D.

Discovery, not tiers (§3.3): a scope advertises WHICH primitives it offers, à la
carte. The mandatory floor is `show`, the `GET /` ServiceDescriptor, and a readable
`/sys/capabilities`; every other primitive is present iff advertised. A request for
an un-offered primitive is refused `capability-not-supported`.

Discovery is served by well-known TYPED artifacts, composed by the reader — there is no separate
flat "capabilities document":

- `GET /` → a `ServiceDescriptor` ([[core.lumen#ServiceDescriptor]]): a thin signpost (protocol
  version, the scope's identity/base, typed `links`); it does NOT embed capabilities.
- `GET /sys/capabilities` → a `show` of the `/sys/capabilities` bead: its `rep<Capabilities>`
  envelope, whose `body` is the scope's `Capabilities` ([[core.lumen#Capabilities]]) — `{ core,
  scope }`, the base (`core`) primitive advertisements and the scope-wide traits (`scope`). THIS
  is the live capability document, and it advertises the CORE surface only.
- `GET /bdp/openapi` → the static OpenAPI contract.

The installed nominal TYPE, OPERATION and STREAM surface is NOT discovered through Core. Core
defines the primitives, the `GET /` signpost and `/sys/capabilities`; a typed catalog of the types,
operations and streams a scope installs — and how they come to be installed — is a stdlib
profile's concern, published in a later RC, not Core's. A primitive is supported iff its capability
is present in `Capabilities`.

Error model: a data primitive returns its success value and faults with a Problem.
Writes return a pinned ref; reads a rep; `delete` a tombstone Rev. (Ruling §0.8.)

### 3.1 Write & read the resource store — create, put, patch, delete, enumerate, revisions

#### `RequestedId`

A caller-proposed identity at `create` ([[core.lumen#CreateCaps]] `clientProposedId`). A TAGGED shape so the two arms are unambiguous on the wire — a reader branches on `kind`, never inferring from which field is present. Absent, the server assigns the id.

```lumen!
---: A caller-proposed identity at `create` ([[core.lumen#CreateCaps]] `clientProposedId`).
type RequestedId {
  ---: Which arm — `exact` proposes `value` as the id verbatim (fail-if-exists ⇒ `identity-taken`).
  kind:  "exact" | "prefix",
  ---: The exact id (`kind = "exact"`) or the prefix to mint a leaf under (`kind = "prefix"`).
  value: string
}
```

- `kind` — Which arm — `exact` proposes `value` as the id verbatim (fail-if-exists ⇒ `identity-taken`); `prefix` asks the server to mint a fresh leaf under `value`.

#### `create`

Admit a new Bead at `POST /-/create` (under the action fence; the bare root `GET /` is the ServiceDescriptor). Caller-proposed id optional; fail-if-exists → `identity-taken` (409). Returns the created resource's pinned `ref` (rev = the minted revision); its URL in `Location`. (Create-if-absent at a known id is `put` with `ifAbsent` / `If-None-Match: *`, not `create`.)

```lumen!
---
bdp:
  kind: primitive
  primitive: create
about: Admit a new Bead at `POST /-/create` (under the action fence; the bare root `GET /` is the ServiceDescriptor).
openapi:
  operationId: create
  method: POST
  pathItem: scope
  tags: [Core]
  params:
    idempotencyKey:
      in: header
      name: Idempotency-Key
      schema: IdempotencyKey
      required: false
  request:
    contentType: application/json
    schema: WriteBody
  success:
    status: 201
  responseHeaders:
    Location:
      schema: AbsoluteHttpUrl
  problem:
    status: [400, 409]
---
command create(
    ---: The scope to create the resource in.
    // Open: adopt `self` parameters here for the Lumen language bindings?
    scope:        Scope,
    ---: Caller-proposed identity (no rev yet) — the tagged [[core.lumen#RequestedId]].
    requestedId?: RequestedId,
    ---: The bead's type path (e.g. `issue/task`).
    type:         PathString,
    ---: |
      The authoritative body that defines `type`. Caller may supply; absent, the server resolves it
      from `type`.
    authority?:   Authority,
    ---: |
      The bead's body — the domain payload (`any` at core; the typed `body: T` is the
      extension-level view).
    body:         any,
    ---: Optional open sidecar the protocol does not interpret.
    metadata?:    Metadata,
    ---: |
      Optional client replay key → `Idempotency-Key` header (see the idempotent-create normative).
    idempotencyKey?: IdempotencyKey
  ) -> pinned<any>
```

- `requestedId` — Caller-proposed identity (no rev yet) — the tagged [[core.lumen#RequestedId]]: an exact id, or a prefix the server mints a leaf under. Absent, the server assigns the id. Carried in the `create` body.
- `body` — The bead's body — the domain payload (`any` at core; the typed `body: T` is the extension-level view). The CLI lowers property flags into this record.
- `idempotencyKey` — Optional client replay key → `Idempotency-Key` header (see the idempotent-create normative). Honored iff `CreateCaps.idempotencyKey`.

>DB? can `create` admit a content resource (media-type `type` + registry authority), or only `put`?

##### Requirements

###### [create-closed-input] `create` input is closed and a taken identity is refused

`create` input is closed — an envelope member Core does not define is refused, not ignored (this
does not reach inside `body`/`metadata`, which Core does not interpret). An id already in use,
PERMANENTLY retired (under a `reusable` id model a retired id MAY be reminted —
[[core.lumen#IdModel]] — so a later `create` at it succeeds), or — when `aliases` is advertised
— held by a live alias ([[core.lumen#Alias]]), is refused with `identity-taken`; an unrequested
server-minted id likewise avoids live alias names. `clientProposedId` advertises that
`requestedId` is honored but does NOT distinguish its [[core.lumen#RequestedId]] arms: a scope
advertising it MAY support a subset — `exact` but not `prefix`, say — and declines an
unsupported arm `400` (`invalid-parameter`) naming it, so a client discovers per-arm support
only by proposing. That is the single bool's one accepted cost; a scope that mints under a
prefix and one that does not both advertise `clientProposedId: true`.

###### [create-idempotency-key] A repeated `Idempotency-Key` returns the original created resource

IDEMPOTENT CREATE. When `CreateCaps.idempotencyKey` is advertised, `create` honors an
`Idempotency-Key` request header — an opaque client string: within a scope-defined replay
window, a repeat carrying the same key returns the ORIGINAL result (the same created resource's
pinned `ref`), never a second resource and never `identity-taken`. A scope that does not
advertise it MAY ignore the header (best-effort). `import` needs no such key — its resume
idempotency is per-record `(session, ordinal)` ([[core.lumen#import]]) — and `call` carries its
key in the request body (`Request.idempotencyKey`), not this header. Idempotent create at a
KNOWN id needs no key at all: it is `put` under `If-None-Match: *` ([[core.lumen#put]]).

#### `put`

Upsert / remember — idempotent full-state write. Create-or-replace; the lifecycle effect (create vs update) is what the change log reports. Returns the written pinned `ref` (rev = the new revision).

```lumen!
---
bdp:
  kind: primitive
  primitive: put
about: Upsert / remember — idempotent full-state write.
openapi:
  operationId: put
  method: PUT
  pathItem: resource
  tags: [Core]
  params:
    ifRevision:
      in: header
      name: If-Match
      schema: Rev
      required: false
    ifAbsent:
      in: header
      name: If-None-Match
      schema: "\"*\""
      required: false
    precondition:
      in: query
      name: precondition
      schema: Filter
      required: false
    revive:
      in: query
      name: revive
      schema: bool
      required: false
  request:
    contentType: application/json
    schema: WriteBody
  success:
    status: 200
    schema: ResourceRef
  problem:
    status: [400, 409, 410, 412]
---
idempotent command put(
    ---: The resource to write — its id; a `rev` here faults `400` (`invalid-parameter`), never ignored.
    resource:    unpinned<any>,
    ---: The bead's type path.
    type:        PathString,
    ---: |
      The authoritative body that defines `type`. Caller may supply; absent, the server resolves it
      from `type`.
    authority?:  Authority,
    ---: |
      The full new body — `put` replaces state wholesale (`any` at core; typed `body: T` at the
      extension level).
    body:        any,
    ---: Optional open sidecar the protocol does not interpret.
    metadata?:   Metadata,
    ---: Revision guard → `If-Match`. Apply only if this matches the current revision.
    ifRevision?: Rev,
    ---: |
      Create-if-absent guard → `If-None-Match: *`. Apply only if no resource exists at the id; else
      `identity-taken` (409).
    ifAbsent?:   bool,
    ---: State guard → `?precondition=`.
    precondition?: Filter,
    ---: Bring a deleted resource back → `?revive=true`. On a live or unused id, an ordinary `put`.
    revive?:     bool
  ) -> pinned<any>
```

- `body` — The full new body — `put` replaces state wholesale (`any` at core; typed `body: T` at the extension level). On the wire the request payload is the full representation (`type` + `authority?` + this `body` + `metadata?`); the guards below are request metadata, never part of it.
- `precondition` — State guard → `?precondition=`. Apply only if the current resource satisfies this Filter; else `precondition-failed`. Rides the query string, not the body.

Note: a separate id proposal was folded into the `resource` ref. The guards
(ifRevision/ifAbsent/precondition) are request metadata — headers and the query
string — so the body is only ever the resource. See the guard rule above.

Whether a write "changes nothing" is decided as [[core.lumen#Rev]] states: the
representation is equal as a JSON value to the current one. Stored bytes never decide it.

##### Requirements

###### [put-full-state-replace] `put` replaces state wholesale, not by merge

`put` replaces resource state wholesale (a full-state write), NOT a merge.

###### [put-no-change-no-revision] A `put` that changes nothing keeps the revision and emits nothing

A full-state write that changes nothing succeeds, keeps the revision, records no provenance, and
produces no event; the reply carries no `transaction`.

###### [put-closed-input] `put` input is closed, and a `requestedId` on it is refused

`put`'s input is CLOSED, as `create`'s is ([[core.lumen#create]]): an envelope member Core does
not define is refused `400` (`invalid-parameter`), not ignored (this does not reach inside
`body`/`metadata`, which Core does not interpret). A member Core DOES define that is read-only
or service-set — a `computed`/`readonly` body property or a service-set envelope member
([[core.lumen#rep]]) — supplied on `put` is IGNORED, never faulted, so a `show` → `put`
round-trip of a whole representation stays safe. `requestedId` ([[core.lumen#RequestedId]]) is
the one `WriteBody` member that is neither: it is a `create`-only input, NOT a representation
member — a `show` never returns one, so no round-trip carries it — and on `put` the URL is
authoritative. Supplied on `put` it is therefore REFUSED `400` (`invalid-parameter`), NOT
ignored: a client that confuses which operation proposes an identity is told, rather than
silently obeyed-then-dropped.

###### [put-guards-on-request-line] Write guards ride the request line, never the body

WRITE GUARDS ARE PRECONDITIONS, NEVER BODY. A guard rides the request line (a header or the
query string), never the payload — so a `put` body stays exactly the resource representation and
a `patch` body stays exactly the JSON Patch, unwrapped and correctly typed. Three guards,
carried by `put`, `patch` and `delete` (`put` also carries the second): (1) `ifRevision` →
`If-Match: "<Rev>"` (the `Rev` as a double-quoted strong entity-tag, RFC 9110 §8.8.3), the
optimistic-concurrency / revision guard — a stale value makes no change and faults
`revision-mismatch` (412); (2) `ifAbsent` → `If-None-Match: *`, create-if-absent — the write
applies only if nothing is there, else faults `identity-taken` (409 — the same status as a
`create` collision, so a client has one id-taken handler) (`put` only); (3) `precondition` →
`?precondition=<Filter>`, a STATE guard — the write applies only if the current resource
satisfies the Filter, else faults `precondition-failed` (412). The state guard is the same
flat-AND [[core.lumen#Filter]] grammar `enumerate` uses, projected onto the query string exactly like
a read filter. A guard too large for the URL budget MAY spill to an OPTIONAL, advertised
`query`-tier body-form (`POST /{id}/-/{put|patch|delete}`, media type
`application/vnd.bdp.envelope+json`) carrying an [[core.lumen#Envelope]] — `{ precondition?,
representation }` for put (the FULL representation, never a bare body), `{ precondition?, patch
}` for patch, `{ precondition? }` for delete — the one place an envelope appears; the
`If-Match`/`If-None-Match` guards keep riding their headers, and a scope that does not advertise
spill rejects an over-budget guard with `request-too-large`. See Appendix D. There is no
revision-keyed read cursor: a streaming read resumes by fetching a cursor ([[core.lumen#Cursor]]); a
specific revision is read by `show` under `?revision=`.

###### [put-revive] `put` with `revive` restores a deleted resource, continuing its history

REVIVE. `revive` (`?revive=true`, CLI `--revive`) brings a deleted resource back. On a deleted
id, `put` with `revive` mints a new live revision continuing the same history: the tombstone's
revision is its `previousRevision`, and its `inception` is `revive`. Without `revive`, a `put`
on a deleted id still faults `410`, so nothing is revived by accident. On a live or never-used
id, `revive` is an ordinary `put`, so adding is one request in every case. Only `put` revives:
`patch` cannot (a tombstone's body is `null`, so there is nothing to patch against), and
`create` at a deleted id still faults `identity-taken`. A revive is a full `put`, so it MAY set a
different `type` or `authority`, exactly as a `put` on a live resource may. The change log
reports a revive as `Created`, not `Updated` ([[core.lumen#ChangeEvent]]): a consumer that
dropped the resource on `Deleted` admits it again, and the post-image's `inception: revive`
tells it from a fresh create. A `precondition` sent with `revive` on a deleted id is evaluated
against the tombstone, as against any current state: its `body` is `null`, so a condition on a
body field sees it absent — `missing` matches, and every other arm no-matches and faults
`precondition-failed` (412). A scope offering it advertises
[[core.lumen#PutCaps]] `revive: true`; a `revive` on a scope advertising `false` faults `400`
(`invalid-parameter`), as any declared option advertised `false` does.

#### `patch`

JSON Patch over the resource representation, ROOT-addressed (`/body/…`, `/metadata/…`, `/type`, `/authority`). The immutable envelope (`/id`, `/provenance`, `/createdAt`, `/storageClass`, `/retired`) and any property declared `computed` or `readonly` are read-only — a patch that touches one faults. Guards ride the request line (`If-Match` for `ifRevision`; `?precondition=` for a state guard), so the body stays exactly the JSON Patch. Returns the patched resource's pinned `ref`. (JSON Patch is the base format; a richer patch format is an advertised capability.)

```lumen!
---
bdp:
  kind: primitive
  primitive: patch
about: JSON Patch over the resource representation, ROOT-addressed (`/body/…`, `/metadata/…`, `/type`, `/authority`).
openapi:
  operationId: patch
  method: PATCH
  pathItem: resource
  tags: [Core]
  params:
    ifRevision:
      in: header
      name: If-Match
      schema: Rev
      required: false
    precondition:
      in: query
      name: precondition
      schema: Filter
      required: false
  request:
    contentType: application/json-patch+json
  success:
    status: 200
    schema: ResourceRef
  problem:
    status: [400, 404, 410, 412, 415]
---
command patch(
    ---: The resource to patch (its current revision).
    resource:    unpinned<any>,
    ---: The JSON Patch to apply, root-addressed over the rep; this IS the request payload.

// Resolved: `type` / `authority` are mutated by patching `/type` / `/authority` at root — no distinct arguments. Root-addressing means a layout change never changes this signature.

    patch:       JsonPatch,
    ---: Revision guard → `If-Match`. Apply only if this matches the current revision.
    ifRevision?: Rev,
    ---: State guard → `?precondition=`.
    precondition?: Filter
  ) -> pinned<any>
```

- `patch` — The JSON Patch to apply — root-addressed over the rep (`/body`, `/metadata`, `/type`, `/authority`; the rest is read-only). This IS the request payload (`application/json-patch+json`); the guards below are not part of it.
- `precondition` — State guard → `?precondition=`. Apply only if the current resource satisfies this Filter; else `precondition-failed`. Rides the query string, not the body.

A patch that leaves the representation equal as a JSON value to the current one changes
nothing, so it mints no revision and produces no event ([[core.lumen#Rev]]). Stored bytes
never decide it.

##### Requirements

###### [patch-test-failure-precondition] A failed JSON Patch `test` faults `precondition-failed`

A failed JSON Patch `test` operation faults `precondition-failed` (412) — a `test` IS a state
precondition, so it reuses the code `patch` already declares for its `?precondition=` guard. No
new `ProblemCode` and no new HTTP status (NOT a `422`/`expectation-mismatch`): a client has one
`precondition-failed` handler for both the `?precondition=` filter and an inline `test`.

###### [patch-non-settable-protected] A patch that alters any non-settable member faults `400`

A patch whose path names an envelope member (`/id`, `/provenance`, `/createdAt`,
`/storageClass`, `/retired`), the whole-document root (`""`), or a property declared `computed`
or `readonly` faults — for ANY JSON Patch operation, and for the `from` pointer of `move`/`copy`
— whatever the implementation's patch document contains. The protection is on the ACCESS-MODE
CONTRACT of the resulting representation, not the literal path set: a patch that would ADD,
CHANGE or REMOVE any non-settable member (a `computed`/`readonly` property or a service-set
envelope member) faults EVEN WHEN no operation names it directly — as when `replace`/`remove`
targets an ANCESTOR (such as `/body` or `/body/settings`) whose value carries or drops a nested
non-settable member, or a `move`/`copy` lands one. A service MUST validate against the
representation the patch would produce, never only the paths it mentions; the fault is `400`
(`invalid-parameter`), as for a forged non-settable member on `create`.

#### `delete`

Retire a Resource, minting a final (tombstone) revision. Idempotent. A `dangle`-typed inbound reference tolerates the tombstone; a `cascade`-typed structural dependent is REAPED (under `cascade`) or RESTRICTS the delete (`referential-integrity`, 409) — see [[core.lumen#rel]]. `dryRun` previews the outcome without committing. Returns a [[core.lumen#DeleteResult]] (the tombstone `rev` plus any cascade), not a representation.

```lumen!
---
bdp:
  kind: primitive
  primitive: delete
about: Retire a Resource, minting a final (tombstone) revision.
openapi:
  operationId: delete
  method: DELETE
  pathItem: resource
  tags: [Core]
  params:
    ifRevision:
      in: header
      name: If-Match
      schema: Rev
      required: false
    precondition:
      in: query
      name: precondition
      schema: Filter
      required: false
    cascade:
      in: query
      name: cascade
      schema: bool
      required: false
    dryRun:
      in: query
      name: dryRun
      schema: bool
      required: false
  success:
    status: 200
    schema: DeleteResult
  problem:
    status: [400, 404, 409, 412]
---
idempotent command delete(
    ---: The resource to retire (its current revision).
    resource:    unpinned<any>,
    ---: Revision guard → `If-Match`. Delete only if this matches the current revision.
    ifRevision?: Rev,
    ---: State guard → `?precondition=`.
    precondition?: Filter,
    ---: Cascade intention → `?cascade=`.
    cascade?:    bool,
    ---: Dry run → `?dryRun=`.
    dryRun?:     bool
  ) -> DeleteResult
```

- `precondition` — State guard → `?precondition=`. Delete only if the current resource satisfies this Filter; else `precondition-failed`. Direct `DELETE` carries the guard on the request line; an over-budget delete guard MAY use the advertised POST spill (an `Envelope` with `precondition` only, no body).
- `cascade` — Cascade intention → `?cascade=`. Absent/`false` = RESTRICT: fault `referential-integrity` (409) if a `cascade`-typed structural dependent would be left ([[core.lumen#rel]]). `true` = REAP those dependents transitively, reported in [[core.lumen#DeleteResult]] `cascaded`. A `dangle`-typed reference is unaffected either way. Advertised ([[core.lumen#DeleteCaps]] `cascade`); a scope that does not advertise it faults `invalid-parameter` (400) on `cascade=true` (an advertised-false optional capability, not an un-offered primitive).
- `dryRun` — Dry run → `?dryRun=`. `true` computes the full outcome — the tombstone that WOULD be minted and the cascade that WOULD be reaped — WITHOUT committing: nothing is retired, `DeleteResult.rev` is absent, and `cascaded` is the projection. Advertised ([[core.lumen#DeleteCaps]] `dryRun`).

`delete` returns a [[core.lumen#DeleteResult]] (a superset of `RevResult`), not a bare
tombstone `Rev`: a delete may retire more than its target (a `cascade`), and a `dryRun`
mints no `Rev` at all, so a `{ rev }` body cannot carry the outcome. The `ETag` header
mirrors `DeleteResult.rev` when present; a tombstone itself has no typed representation to
return (`retired: true`, `body: null`) and is reachable by pinning that `Rev`.

> **Open** — the CLIENT side of the recycled-id retry. A `reusable` scope must now
> advertise a guard on `delete` ([[core.lumen#IdModel]]), so the mechanism is always
> there; what is not yet stated is whether a client retrying a `delete` under `reusable`
> MUST use it. Offering a guard does not oblige anyone to reach for it, and an unguarded
> retry stays unsafe: A deletes X, the response is lost, B legitimately takes the freed
> id, and A's retry destroys B's resource — reporting success, so A cannot learn it from
> the result. `delete`'s idempotency makes the STATUS stable, never the effect. The
> obligation would sit beside the reference rule in [[core.lumen#IdModel]]. Note that on a
> `reusable` scope the guard is the ONLY such instrument: the parallel safety net for a
> reference, a pinned revision, does not exist there, because `reusable` requires
> `unversioned` ([[core.lumen#ScopeCapabilities]]). That makes the question sharper, not
> softer — there is nothing else for a careful client to reach for.

##### Requirements

###### [delete-result-wire-body] A bare `Rev` return lowers to an object; `delete` returns `DeleteResult`

Wire body — a bare `Rev` return (any `-> Rev` callable, such as `removeDependency`) lowers to a
minimal self-describing object `{ "rev": <Rev> }`, NOT a raw JSON string; the `ETag` header
mirrors it. `delete` is NOT a bare-`Rev` return: it lowers to a [[core.lumen#DeleteResult]] (a
superset of `{ "rev": … }`) whose `rev` member the `ETag` mirrors, and which is absent under
`dryRun`.

###### [delete-not-erasure] Delete keeps the id accounted for and the tombstone revision

Delete is not erasure — a deleted resource's id stays accounted for, and its tombstone revision
is kept with the delete's provenance (naming the last live as `previousRevision`). Keeping that
tombstone revision is revision-dependent, so it relaxes under `unversioned`
([[core.lumen#RevisionModel]]); the id accounting does not relax with it. A non-cascading delete
touches exactly one resource and does nothing else; it changes no identifier and no type. A
`cascade` delete is the one declared exception ([[core.lumen#rel]], and the `cascade` normative
below): it additionally reaps `cascade`-typed structural dependents, and even then changes no
identifier and no type of any resource it retires.

###### [delete-id-reuse-by-id-model] Whether a retired id is reused is the scope's id model

Whether the retired id may be minted again is the scope's declared id model
([[core.lumen#IdModel]]), not a property of `delete`: under `permanent` the id is never reused
for a different resource (the deleted resource may return as itself by `put` with `revive`,
[[core.lumen#put]]), under `reusable` it may be. These are three separate obligations — id accounting, the tombstone
revision, and id permanence — and only the second is revision-dependent.

###### [delete-idempotent-existing-only] Deleting a retired resource is idempotent; a never-existing id faults `404`

`delete` is idempotent on an EXISTING resource, not total. Deleting a resource that is already
retired is the idempotent case: it returns the same tombstone `Rev` and does not fault, which is
why `delete` alone among the writes declares no `410`. Deleting an id that NEVER existed is a
different case and faults `404`, because an absent target is not a resource to retire: there is
nothing for `delete` to act on, and the declared `404` has no other producer the caller can
observe as distinct — an authorization-hidden resource ([[core.lumen#show]]) is reported
identically to a never-existed one, deliberately indistinguishable rather than a second
observable producer. Retiring an id is a consequence of retiring a resource, never a way to
reserve or deny one — so `delete` MUST NOT mint a tombstone for an id it did not retire. That
prohibition stands on the sentence before it and not on any implementation's behaviour; note
only as a consequence of violating it that under `permanent` ([[core.lumen#IdModel]]) a minting
`delete` would let any caller able to delete permanently spend any id in the space, since
`create` at that id would then fault `identity-taken` for ever.

###### [delete-idempotency-unconditional] Delete idempotency is unconditional; only its `404` varies by id model

`delete`'s idempotency is UNCONDITIONAL; only its `404`'s reachability varies, and it varies
with whether the scope can tell the two cases apart. A `permanent` scope retains a record of
every retirement (the retired-id accounting, [[core.lumen#IdModel]]) and MUST fault `404` for an
id that never existed. A `reusable` scope retains no such record — and keeps no tombstone
revision either, since `reusable` ⇒ `unversioned` ([[core.lumen#ScopeCapabilities]]) — so for it
"already retired" and "never existed" are the same state: it answers the idempotent success, and
its `404` is simply unreachable, exactly as a write's `410` is unreachable under `reusable`.
Idempotency sits on the unconditional side because a fault that no scope can produce costs
nothing, while a guarantee that varies by model forces every client to learn a scope's models
before it can act. It is NOT justified by retry safety, and must not be read as making a
`delete` retry safe.

###### [delete-retired-target-write-gone] A write targeting a retired resource faults `410 Gone`

A write that TARGETS a retired resource faults `410 Gone`, so `put` and `patch` both declare it
alongside `show`. It is distinct from its two neighbours: a never-retired missing id is `404`,
and CLAIMING a spent id is `identity-taken` (409). On `put` the 409 is the **`ifAbsent`
guard's** fault, never the operation's — every `put` is id-rooted (`PUT /{id}`), so rooting
cannot discriminate and the guard is what does: a bare `put` targets the resource, so a retired
target is `410`, while a `put` under `If-None-Match: *` asserts the id is free, so a spent id is
`409` — the same status as a `create` collision, keeping one id-taken handler for the claiming
path. Updating what is gone and claiming an identity that is spent are different faults, and on
`put` the guard is what tells them apart. `put` declares no `404` because an absent id is not an
error for it: `put` creates. Like `show`'s 410, a write's 410 is reachable only under
`permanent`; under `reusable` a retired id is simply absent, so the write sees `404` or creates.

###### [delete-dangle-references-dangle] Only unpinned `dangle` inbound references dangle after delete

Delete does not rewrite a resource holding a `dangle`-typed reference, so a `dangle` inbound
reference may dangle. A reference that pins a revision (`rev` present) still resolves —
revisions are immutable, and a deleted resource's history is kept — so only an unpinned `dangle`
inbound reference dangles: resolving it (`show`) returns the current state, now the tombstone,
and faults `410 Gone`. A `cascade`-typed structural dependent is the exception
([[core.lumen#rel]]): it does NOT dangle — `delete` reaps it under `cascade`, or faults
`referential-integrity` (409) without `cascade`. Tracking SOFT inbound pins to restrict on them
(beyond the structural `cascade` disposition) remains an advertised capability, not base.

###### [delete-cascade-reaps-or-restricts] `cascade` reaps cascade-typed dependents; without it, delete restricts

`cascade` chooses the fate of `cascade`-typed structural dependents ([[core.lumen#rel]]) when
their endpoint is retired, and ONLY those — a `dangle`-typed reference is never affected by it.
Absent or `false`, `delete` RESTRICTS: if any UNPINNED `cascade`-typed dependent would be left
pointing at the tombstone, the delete commits NOTHING and faults `referential-integrity` (409).
A `cascade`-typed structural ref that PINS a revision does not participate — like a pinned
`dangle` ref (the reference-resolution normative above) it resolves to an immutable revision and
never dangles, so it neither restricts nor is reaped; only an unpinned `cascade`-typed dependent
does. `true` REAPS every such dependent, transitively over `cascade`-typed edges, each listed in
[[core.lumen#DeleteResult]] `cascaded`; reaping a dependent mints its own tombstone and is
itself subject to this rule. Offering `cascade` is an advertised capability
([[core.lumen#DeleteCaps]]); a scope that does not advertise it faults `invalid-parameter` (400)
on a `cascade=true` request — `cascade` is an advertised-false optional capability, refused like
any such option (the advertised-false-guard rule), NOT an un-offered primitive
(`capability-not-supported` is reserved for a primitive a scope does not offer at all). A scope
that advertises neither `cascade` nor integrity enforcement lets every reference dangle.

###### [delete-dry-run-preview] `dryRun` reports the outcome without committing

`dryRun: true` computes the full outcome WITHOUT committing — no tombstone is minted, no
dependent is reaped, and the reply is a [[core.lumen#DeleteResult]] with `rev` ABSENT and
`cascaded` carrying the dependents that WOULD be reaped (unpinned, since no `Rev` exists). A
`dryRun` under restrict (`cascade` absent/`false`) reports the would-reap set rather than
faulting `referential-integrity`, so the preview stays usable to decide whether to re-issue with
`cascade`. Offering `dryRun` is an advertised capability ([[core.lumen#DeleteCaps]]).

#### `enumerate`

Enumerate a sequence — the scope or a Stream: its first values matching `where`, ordered by `sort` (the scope only) and projected by `select`, and a `next` cursor while more remain. `GET /-/enumerate` for the scope and `GET /{stream}/-/enumerate` for a Stream, with `POST` to the same address when the parameters outgrow the URL. Beside `GET /` (discovery), the scope's enumerate is its bootstrap read.

```lumen!
---
bdp:
  kind: primitive
  primitive: enumerate
about: Enumerate a sequence — the scope or a Stream — its first matching values, and a cursor to the rest.
openapi:
  operationId: enumerate
  method: GET
  pathItem: sequence
  tags: [Core]
  params:
    where:
      in: query
      schema: Filter
      required: false
    include:
      in: query
      schema: "[JsonPointer]"
      required: false
    omit:
      in: query
      schema: "[JsonPointer]"
      required: false
    expand:
      in: query
      schema: "[LocalName]"
      required: false
    select:
      in: query
      schema: selector
      required: false
    sort:
      in: query
      schema: "[SortKey]"
      required: false
    limit:
      in: query
      schema: number
      required: false
    from:
      in: query
      schema: Ordinal
      required: false
  success:
    status: 200
    schema: ResourcePage
  problem:
    status: [400, 404, 410]
---
fn enumerate(
    ---: The sequence to read — the scope (`/`), or a Stream bead such as `/sys/changes`.
    sequence: Scope,
    ---: |
      The low-bar filter — a flat conjunction of field conditions ([[core.lumen#Filter]]).

// Resolved: yes — put / patch / delete accept a state guard, carried as a `precondition`
// Filter on the request line (`?precondition=`), NOT in the body; it reuses this flat-AND
// `Filter` grammar and faults `precondition-failed`. See the guard rule on `put`.

    where?:  Filter,
    ---: Projection applied to each value.
    select?: selector,
    ---: Server-side ordering — an ordered list of sort keys, primary first; the scope only.
    sort?:   [ SortKey ],
    ---: The most values `items` carries.
    limit?:  integer,
    ---: On an infinite Stream, the ordinal of the first value to read.
    from?:   Ordinal
  ) -> Page<ProjectedResource>
```

- `sequence` — The sequence to read: the scope, addressed by the empty id left of the fence (`/-/enumerate`), or a Stream bead, addressed by its id (`/{stream}/-/enumerate`, [[core.lumen#Stream]]). An id that names no Stream faults `404` (`resource-not-found`).
- `sort` — Server-side ordering — an ordered list of sort keys, primary first, each next breaking ties (offered iff `EnumerateCaps.sort`); a `sort` on a scope advertising `sort: false` faults `400` (`invalid-parameter`), and so does any `sort` on a Stream, whose order is fixed.
- `limit` — The most values `items` carries, bounded by the advertised `maxLimit`; absent, the service chooses. `0` sends none, with a `next` that reads from the first value; below `0` faults `400` (`invalid-parameter`). Later windows are sized by the cursor, or by the `limit` a `pull` sets on it.
- `from` — On an infinite Stream, the ordinal of the first value to read; absent, the oldest value still retained ([[core.lumen#Stream]]).

The declared result is the scope's `ResourcePage`; an `enumerate` of a Stream answers a `Page` of the Stream's `itemSchema` values (`ChangeEvent`s for the change log).

##### Requirements

###### [enumerate-page-and-next] `enumerate` answers a page and a cursor to the rest

`enumerate` answers with a [[core.lumen#Page]]: the first matching values in `items` and, while
more remain, a `next` cursor ([[core.lumen#Cursor]]) that reads from just after `items`. The
caller follows `next` with `pull` ([[core.lumen#pull]]), and each window it reads carries the
`next` after it. On the scope the sequence is finite: when every match fits in `items` the
answer carries no `next`. On an infinite Stream every answer carries `next`, and `head: true`
once caught up. `limit: 0` asks for no values: `items` is empty and `next` reads from the first.
The service SHOULD do no work for the rest of the sequence until its cursor is first fetched.

###### [enumerate-selection-travels-once] The selection is checked on `enumerate`, never on a later `pull`

THE SELECTION TRAVELS ONCE. `where`, `sort`, `from` and the projection are sent on the
`enumerate` request and checked there; a fault in any of them is raised by `enumerate`, never by
a later `pull`. Every value the cursors deliver matches that `where`, follows that order and
carries that projection. A `pull` carries only the cursor, a window size and a transport.

###### [enumerate-no-store] An `enumerate` answer carries `Cache-Control: no-store`

An `enumerate` answer MUST carry `Cache-Control: no-store`: each request mints its own cursors,
so a cached answer would hand one caller cursors minted for another. `enumerate` changes no
resource, so it is safe and is served by `GET`.

###### [enumerate-offers-pull] A scope offering `enumerate` offers `pull` on its cursors

A scope that offers `enumerate` offers `pull` on the cursors its answers carry.

###### [enumerate-current-members] Members are current resources, in a kept order absent `sort`

On the scope, the members are its current resources; a retired resource is not one. Each is a
representation ([[core.lumen#ProjectedResource]]) shaped by the request's projection, the full
representation when there is none. Absent a `sort`, members come in an order the service
chooses and keeps for that enumeration.

###### [enumerate-computed-members-filterable] `where` and `sort` may name computed members or decline `400`

`where` and `sort` may name any member of the resource as it is read, `computed` members
included (§1.8); so may `export`'s `where`. A computed member is matched and ordered on its
current derived value. A scope that cannot evaluate a condition or a sort key on a particular
computed member declines it `400` (`invalid-parameter`), as D.8's 400 row declines any declared
option the scope does not support; it never ignores the condition.

###### [enumerate-select-unsupported-faults] A `select` on a scope without selector support faults `400`

A `select` on a scope advertising [[core.lumen#EnumerateCaps]] `selector: false` faults `400`
(`invalid-parameter`); it is never ignored. On a Stream, `where` and `select` are honoured iff the
scope advertises them in [[core.lumen#StreamCaps]], and one it advertises `false` faults `400`
(`invalid-parameter`) the same way.

#### `revisions`

The history of one resource, oldest first: its first revisions, and a `next` cursor to the rest. `GET /{id}/-/revisions`. `select` controls payload (ids-only vs full representations).

```lumen!
---
bdp:
  kind: primitive
  primitive: revisions
about: The history of one resource — its first revisions, and a cursor to the rest.
openapi:
  operationId: revisions
  method: GET
  pathItem: resource
  tags: [Core]
  params:
    include:
      in: query
      schema: "[JsonPointer]"
      required: false
    omit:
      in: query
      schema: "[JsonPointer]"
      required: false
    expand:
      in: query
      schema: "[LocalName]"
      required: false
    select:
      in: query
      schema: selector
      required: false
    limit:
      in: query
      schema: number
      required: false
  success:
    status: 200
    schema: ResourcePage
  problem:
    status: [400, 404]
---
fn revisions(
    ---: The resource whose history to read.
    resource: unpinned<any>,
    ---: Projection per revision — ids-only vs full representations.
    select?:  selector,
    ---: The most revisions `items` carries; `0` sends none, with a `next` from the first.
    limit?:   integer
  ) -> Page<ProjectedResource>
```

**Read-shaping & patch bodies (shared by the reads above).**

##### Requirements

###### [revisions-page-and-next] `revisions` answers a page and a cursor, as `enumerate` does

`revisions` answers as an `enumerate` of the scope does ([[core.lumen#enumerate]]), and follows
its rules for the `Page`, the `next` cursor and `limit` (`0` sends no revisions, with a `next`
from the first; below `0` faults `400` `invalid-parameter`): a [[core.lumen#ResourcePage]] with
the first revisions in `items` and, while more remain, a `next` cursor that reads the rest of
this finite sequence with `pull`. The projection travels once, on the `revisions` request; a
`pull` carries only the cursor, a window size and a transport. The answer MUST carry
`Cache-Control: no-store`.

#### `selector`

A read projection over a representation — include/omit subtrees (JSON Pointer) and expand. Query-string, so a projected read has its own cacheable identity; `type`/`id` are never dropped.

```lumen!
---: A read projection over a representation — include/omit subtrees (JSON Pointer) and expand.
type selector {
  ---: Keep only these subtrees (JSON Pointer); everything else is dropped.
  include?: [ JsonPointer ],
  ---: Drop these subtrees; everything else is kept.
  omit?:    [ JsonPointer ],
  ---: Expand these named references inline instead of leaving them as refs.
  expand?:  [ LocalName ]
}
```

##### Requirements

###### [selector-query-encoding] A selector lowers to `include`, `omit` and `expand` query params

Query-string encoding — the three fields lower to the baseline params `?include=`, `?omit=`
(comma-separated JSON Pointers) and `?expand=` (comma-separated names), matching the CLI
`--include` / `--omit` / `--expand` flags; a leading `/` on a pointer is optional.
`?select=<URL-encoded selector JSON>` is the complete form (the CLI `--select` shorthand),
accepted for tooling and for a pointer that contains a literal comma. `type`/`id` are never
dropped.

###### [selector-combine-rules] `omit` subtracts from `include`, and an absent pointer contributes nothing

COMBINE RULES. `include` applies first, then `omit` SUBTRACTS from the included set. An array
projection COMPACTS — surviving elements keep their relative order and reindex from 0 (no holes,
no null-fill), so a projection is always valid JSON. A pointer that does not resolve CONTRIBUTES
NOTHING and does NOT fault (an `include` of an absent path yields nothing; an `omit` of one
removes nothing) — consistent with a filter, where absence is never a fault ([[core.lumen#listCondition]])
and non-brittle across revisions. `expand` inlines a ref-bearing member's target in place of the
ref; an UNKNOWN or unexpandable name faults `400` (`invalid-parameter`). The `?select=` JSON
form and the `?include=`/`?omit=`/`?expand=` params are ONE selector in two encodings, accepted
identically on `show`, `enumerate` and `revisions`; supplying BOTH forms in one request faults `400`
(`invalid-parameter`, ambiguous). The advertised expandable-name set (a `ShowCaps` field) defers
to 0.2.4.

###### [selector-expand-name-by-scope] An `expand` name is judged against the scope, not the resource

An `expand` name is judged against the SCOPE, never against each resource read. A name is KNOWN
when some type the scope hosts declares a member of that name as a reference, at any depth of
its `bodySchema`, or when it names the envelope's `authority`, a relationship's `source` or
`target`, or an alias's `target`. An unknown name faults `400` (`invalid-parameter`) on `show`,
`enumerate` and `revisions`, whatever resources the read returns. A known name that a resource
lacks contributes nothing, as an unresolved pointer does. Until `ShowCaps` advertises the set
(0.2.4), a client derives it from `reflect`: the reference-typed members of the hosted
`bodySchema`s.

#### `JsonPointer`

```lumen!
---: A JSON Pointer (RFC 6901) into a representation.
type JsonPointer is string
```

#### `JsonPatchOp`

One RFC 6902 operation. In `patch`, paths are root-addressed over the rep (`/body`, `/metadata`, `/type`, `/authority`; the rest is read-only).

```lumen!
---: One RFC 6902 operation.
type JsonPatchOp {
  ---: The RFC 6902 operation to perform.
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  ---: The target location, as a JSON Pointer.
  path:   string,
  ---: The value, for `add` / `replace` / `test`.
  value?: any,
  ---: The source location, for `move` / `copy`.
  from?:  string
}
```

#### `JsonPatch`

```lumen!
---: An ordered list of JSON Patch operations — the `patch` body, and a change-event patch payload.
type JsonPatch is [ JsonPatchOp ]
```

#### `WriteBody`

The request body of `create` and `put`. Its WRITABLE members are the representation a writer supplies — `type`, an optional `authority`, the `body`, optional `metadata`. `create` also reads `requestedId`, the caller-proposed identity; `put` REFUSES `requestedId` `400` (`invalid-parameter`) — it is a `create`-only input, not a representation member, and the URL is authoritative on `put` ([[core.lumen#put]]). The remaining representation members — `id`, `createdAt`, `provenance`, `storageClass`, `retired` — are ADMITTED so a `show` → `put` round-trip of a whole [[core.lumen#rep]] validates against this schema, but they are IGNORED on `put` (service-managed, or URL-authoritative for `id`) and REFUSED on `create` (a closed input: a writer forges no identity or service value at birth — propose an id via `requestedId`, never a bare `id`). So the schema is the full representation plus `requestedId`; the per-member write rules are [[core.lumen#put]]/§472, not the shape. Media type `application/json`.

```lumen!
---: The request body of `create` and `put`.
type WriteBody {
  type:          PathString,
  authority?:    Authority,
  body:          any,
  metadata?:     Metadata,
  requestedId?:  RequestedId,
  id?:           ResourceId,
  provenance?:   Provenance,
  createdAt?:    Timestamp,
  storageClass?: StorageClass,
  retired?:      bool
}
```

#### `Envelope`

The query-tier body-form envelope — the ONE place a write guard rides a body. Used only when an over-budget `precondition` (or representation) spills to `POST /{id}/-/{put|patch|delete}`; the direct `put`/`patch`/`delete` verbs never carry it. Media type `application/vnd.bdp.envelope+json`.

```lumen!
---: The query-tier body-form envelope — the ONE place a write guard rides a body.
type Envelope {
  ---: The state-guard Filter (the `?precondition=` guard, relocated to the body when over-budget).
  precondition?:   Filter,
  ---: For `put` — the full representation to write (`{ type, authority?, body, metadata? }`).
  representation?: WriteBody,
  ---: For `patch` — the RFC 6902 JSON Patch array, as a JSON value inside this envelope.
  patch?:          JsonPatch
}
```

##### Requirements

###### [envelope-body-form-spill] Body-form spill is optional and carries one payload per verb

Support is OPTIONAL and advertised ([[core.lumen#ScopeCapabilities]] `bodyFormSpill`); a scope
that does not offer it rejects an over-budget guard with `request-too-large`. Exactly one payload
member by verb — `representation` for `put` (the FULL representation `{ type, authority?, body,
metadata? }`, never a bare body), `patch` for `patch` (the raw RFC 6902 array carried as a JSON
value governed by THIS envelope's media type, not `application/json-patch+json`), and none for
`delete`. `precondition` is the optional state-guard Filter; the `If-Match` / `If-None-Match`
guards keep riding their headers even in body-form.

#### `Filter`

The low-bar list filter — a flat conjunction (and) of simple field conditions, exactly the query-string-expressible set. The baseline every service supports; the full boolean/traversal predicate is a stdlib capability (`query`, [[stdlib.lumen#query]]), not base.

```lumen!
---: |
  The low-bar list filter — a flat conjunction (and) of simple field conditions, exactly the
  query-string-expressible set.
type Filter is [ listCondition ]
```

#### `listCondition`

One flat field condition. `isType` tests the resource's type — by refinement MEMBERSHIP (`is-a`) or `exact` equality — against a [[core.lumen#TypeRef]] (the resource's own type is its flat root member `["type"]`, not a nested `type.id`); see the arm below.

```lumen!
---: One flat field condition.
type listCondition is union {
  ---: Compare a field to a value with a scalar operator (or set membership, `in`).
  compare     { field: FieldPath, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value: any }
  ---: Match a field's text against a pattern (substring, glob, or regex).
  matches     { field: FieldPath, pattern: string, using: "substring"|"glob"|"regex" }
  ---: The field is present (a `null` value counts as present).
  has         { field: FieldPath }
  ---: The field is absent — the one arm that matches absence.
  missing     { field: FieldPath }
  ---: A list field contains the value.
  contains    { field: FieldPath, value: any }
  ---: A list field contains any of the values.
  containsAny { field: FieldPath, values: [ any ] }
  ---: A list field does not contain the value.
  excludes    { field: FieldPath, value: any }
  ---: |
    Test a resource's type against `type`: by refinement membership (IS-A) or exact equality.
  isType      { type: TypeRef, match: "exact" | "is-a" = "is-a" }
  ---: Negate one condition: matches exactly when `condition` does not.
  not         { condition: listCondition }
}
```

- `missing` — The field is absent. It is the one arm an absent field MATCHES; on every other arm an absent field is a no-match, never a fault, and the same holds when the condition is a write's `precondition`.
- `isType` — Test a resource's type against `type` — by refinement MEMBERSHIP (the "is it an issue?" test: the resource's type IS-A `type`) or by exact equality. IS-A reads the resource type's frozen `supertypes` ([[core.lumen#BeadType]]) — `type` is the leaf type or is in `supertypes` — NOT a type-path prefix scan, so it sees cross-authority refinement a path prefix cannot. `type` is a [[core.lumen#TypeRef]] (authority optional). A `type` that carries an `authority` matches that authority only. A `type` that OMITS it (as a client naming a bare type sends) matches by type path under ANY authority — except that a resource whose type is ad-hoc (no authority) never matches a reserved core type path, so the reserved-type rule ([[core.lumen#Authority]]) still keeps client data out of a core-type query.

##### Requirements

###### [list-condition-field-path-array] Field paths are root-addressed arrays, not dotted strings

Field paths are root-addressed `FieldPath` ARRAYS (`["body","status"]`, `["metadata","x"]`,
`["type"]`) — the array disambiguates a key that itself contains a dot, and the first segment
names a root member: one of the resource's CLOSED envelope fields ([[core.lumen#rep]] — `id`,
`authority`, `type`, `body`, `metadata`, `provenance`, `createdAt`, `storageClass`, `retired`),
consistent with root-addressed `patch`/`selector`. NOT a dotted string.

###### [list-condition-absence-operator-keyed] A non-envelope root faults, and absence matches only `missing`

The filterable roots are EXACTLY that closed envelope. A first segment that is not one of those
fields faults `400` (`invalid-parameter`) — a malformed filter, not an unsatisfied one; an EMPTY
path (`[]`) names no root and is malformed the same way (`400` `invalid-parameter`) — and a
scope MUST NOT resolve it against the body (so a filter on `["id"]` names the resource's
identity, never a body member called `id`). A first segment that IS an envelope field but whose
named sub-member is ABSENT on a given resource is never a fault; what absence decides is
OPERATOR-KEYED. `missing` MATCHES — absence is exactly what it tests. Every other field-bearing
arm — `has`, `compare` (every `op`, `ne` included), `matches`, `contains`, `containsAny` and
`excludes` — is a NO-MATCH for that resource. A member PRESENT with the value `null` is present,
not absent: `has` matches it and `missing` does not. The same grammar, roots and absence table
govern `enumerate`'s `where`, `export`'s `where`, and a write's `precondition`.

###### [list-condition-not-matches-absence] `not` matches when its condition does not, absence included

`not` wraps one condition and matches exactly when that condition does not (wire `kind`
`"not"`). So `not` over a condition on a member ABSENT from a resource MATCHES that resource,
since the inner condition is a no-match:
`{"kind":"not","condition":{"kind":"compare","field":["body","pinned"],"op":"eq","value":true}}`
selects a resource whose `pinned` is `false` or not there. It applies wherever the filter grammar does —
`enumerate`'s `where`, `export`'s `where` and a write's `precondition` — and a scope advertises
it in [[core.lumen#EnumerateCaps]] `conditions` like any other kind.

###### [list-condition-internally-tagged] Conditions are tagged by `kind`, and the filter floor is JSON

Wire encoding — every protocol DU is INTERNALLY-TAGGED with a `kind` discriminator = the arm
name in kebab-case (the convention of [[core.lumen#Outcome]], [[core.lumen#ChangeEvent]]), NEVER
externally-tagged (`{"compare":{…}}`). A condition is
`{"kind":"compare","field":["body","status"],"op":"eq","value":…}`; a flat `Filter` is a JSON
array of them. `enumerate` and the stdlib `query` share this one encoding. On the query string the
baseline floor every scope accepts is the URL-encoded JSON of this `Filter` array — for both
`?where=` (enumerate) and `?precondition=` (the write state guard). For `?where=` ONLY, a scope MAY
ALSO advertise ([[core.lumen#EnumerateCaps]] `compactFilter`) a compact `field op value` dialect
(comma-separated conditions, `/`-separated field paths) for the common `compare`/`has`/`missing`
subset — a human-typable convenience, never required, with the gnarly arms (`matches`,
`contains*`, array-valued `in`) staying JSON or going to the stdlib `query`. `?precondition=` is
JSON-only — it is machine-generated, never the compact dialect.

###### [list-condition-sort-query-json] `?sort=` carries a JSON array of `SortKey`

`sort` on the query string — `?sort=` carries the URL-encoded JSON of its `[SortKey]` array
([[core.lumen#SortKey]]), exactly as `?where=` carries its `Filter`:
`?sort=[{"field":["body","status"],"direction":"desc"}]`. A value that is not a JSON array of
`SortKey` faults `400` (`invalid-parameter`). There is no compact `?sort=` dialect; a body-form
read carries `sort` as JSON in its body.

###### [list-condition-json-type-comparison] Comparison follows the value's JSON type and one total order

COMPARISON IS BY THE VALUE'S INTRINSIC JSON TYPE — not by a declared field type, and not
lexically — so `body` stays uninterpreted ([[core.lumen#rep]]). `eq`/`ne` compare by JSON VALUE:
for a scalar this is type-AND-value (`1` the number ≠ `"1"` the string), for a structured value
it is deep JSON equality. `sort` ([[core.lumen#SortKey]]) uses ONE JSON-SCALAR TOTAL ORDER,
since it must place every resource: `null` < `false` < `true` < number < string, where numbers
order NUMERICALLY (`2 < 10`, on the exact value the round-trip guarantee preserves,
[[core.lumen#rep]]) and strings order by UNICODE CODE POINT. The ordering operators
`lt`/`le`/`gt`/`ge` use the same order WITHIN ONE JSON TYPE ONLY: they match only a field value
of the operand's JSON type — a number against numbers, a string against strings, a boolean
against booleans. A field value of any other JSON type is a NO-MATCH, so `published lt "2020"`
never selects a `null`, a boolean or a number. A structured value (object or array) is UNORDERED
— it NO-MATCHES an ordering operator, and `sort` places it consistently. `eq`, `ne` and `in`
are unchanged: they compare by JSON value. This holds identically for `enumerate`'s `where`, a
write `precondition`, and the stdlib `query`. Locale-aware collation is a future ADVERTISED
capability, never the baseline.

#### `FieldPath`

```lumen!
---: A field path as a segment array (disambiguates dotted keys); selector/patch keep JSON Pointer.
type FieldPath is [ string ]
```

#### `SortKey`

One ordering term for `enumerate` — a field to order by, and the direction. A `[SortKey]` is lexicographic: the first key is primary, each next breaks ties. Server-side sort is offered iff [[core.lumen#EnumerateCaps]] `sort`.

```lumen!
---: One ordering term for `enumerate` — a field to order by, and the direction.
type SortKey {
  ---: |
    The field to order by — a root-addressed `FieldPath` (e.g. `["body","status"]`), as in a
    `Filter` condition.
  field:      FieldPath,
  ---: Ascending (the default) or descending.
  direction?: "asc" | "desc"
}
```

##### Requirements

###### [sort-key-missing-sorts-first] A missing or structured sort value orders before scalars ascending

`field` is a root-addressed `FieldPath` over the resource envelope, exactly as a `Filter`
condition's `field`; a first segment that is not an envelope field faults `400`
(`invalid-parameter`), the same malformed-field rule as `Filter`. Ordering uses the JSON-scalar
total order defined for `listCondition`'s ordering operators ([[core.lumen#listCondition]]) —
`null` < `false` < `true` < number (NUMERICALLY) < string (by code point); a structured value is
unordered. A resource MISSING the `field`, or carrying a structured value there, is ordered
consistently and sorts BEFORE all present scalar values under `asc` (and after them under `desc`);
it does not fault.

#### `RelativeId`

```lumen!
---: A type-path as a local id segment, relative to the scope.
type RelativeId is string
```

### 3.2 Export & change notification — the change log, then export/import

The live and bulk faces of the same thing: the change log carries every commit
as a ChangeEvent; export serializes the same representations as a backup. An
export carries its cut, a cursor into the change log, so a consumer follows the
log from where a backup ends.

**The change log: /sys/changes + ChangeEvent.**

The change log is a built-in Stream ([[core.lumen#Stream]]) at the well-known id
`/sys/changes`: infinite, in ordinal order, with a retention policy, and
`itemSchema` = ChangeEvent. Its events are what create/put/patch/delete commit.
Read it with `enumerate`, which takes the selection once and answers the first
events and a cursor:
`GET /sys/changes/-/enumerate?where=…&select=…&from=…`. `where` matches the
event's own fields (`kind`, `subject`, `subjectType`) and the post-image it
carries.

#### `ChangeEvent`

Core's report of one committed change to one Resource — Created / Updated / Deleted — or an operation-frame boundary (CallEnter / CallLeave) for an unsafe call. A top-level DU on lifecycle (a relationship change is an Updated to the relationship resource). `subject.rev` is the new (or tombstone) revision. Provenance rides in the post-image where there is one and is explicit where there is not.

```lumen!
---: Core's report of one committed change to one Resource — Created / Updated / Deleted.
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

>DB? the delete-provenance shape (provenance per-arm, elided where the post-image
carries it, explicit on patch/delete) is the proposal you marked "review this shape".

##### Requirements

###### [change-event-one-per-resource-commit] One commit yields one durable event per changed resource

One commit produces exactly one event per resource changed, however many times the request
touched it; a failed request and a no-change request produce no resource event. An event is
durable with its change — never committed without its event, never published for a change that
did not commit — and recording the commit is a FLOOR obligation, read back through the
resource's own provenance and through `export` where offered. The CHANGE LOG, the Stream at
`/sys/changes` that carries these events, by contrast, is offered only where the scope reads
Streams ([[core.lumen#EnumerateCaps]] `streams`): WHERE it is offered, every commit —
replicated changes included — MUST appear in the change log, in commit order, with the full
(post-image) encoding required there and the patch encoding optional (a reader that meets a
patch it cannot apply re-reads the resource). A scope that does not offer it still records each
commit durably but exposes no change log to read it from.

###### [change-event-call-frames-unsafe-only] Call frames appear on the feed for unsafe operations only

CallEnter / CallLeave bound an operation's frame in the change log — the open carries the operation,
the close its outcome. They are emitted for an UNSAFE or unspecified operation only (the `safe`
marker on [[core.lumen#Operation]] is the gate); a safe operation makes no change and leaves no
frame — its boundaries are read from the Request/Reply pair, which already carries the same
callId / cause / transaction and the outcome. So an unsafe operation that changes nothing is
still visible — its enter and leave bracket no resource events — while a read leaves the change
log untouched.

#### `ChangeEnvelope`

Fields common to EVERY arm — position, time, and the correlation tokens. No subject: a resource arm adds that via [[core.lumen#ResourceChange]]; a frame arm (CallEnter / CallLeave) has none.

```lumen!
---: Fields common to EVERY arm — position, time, and the correlation tokens.
type ChangeEnvelope {
  ---: Position in the change log, assigned on append.
  ordinal:      Ordinal,
  ---: When the event committed.
  at:           Timestamp,
  ---: |
    The commit this event belongs to — and, for a read's frame, the OCC snapshot the operation saw.
    Always present.
  transaction:  Transaction,
  ---: The cause this event ran under.
  cause?:       Cause,
  ---: The parent cause — the cause-tree back-pointer.
  causedBy?:    Cause,
  ---: The call this event belongs to — its CallId (its own, for a frame arm) (diagnostic-tier).
  callId?:      CallId,
  ---: The parent call — the call-tree back-pointer (diagnostic-tier).
  calledBy?:    CallId
}
```

#### `ResourceChange`

What the resource arms (Created / Updated / Deleted) add to [[core.lumen#ChangeEnvelope]] — the subject and its denormalized type. A frame arm carries none of these.

```lumen!
---: What the resource arms (Created / Updated / Deleted) add to [[core.lumen#ChangeEnvelope]].
type ResourceChange is ChangeEnvelope {
  ---: The changed resource — { scope, id, rev }; `rev` is the new (or tombstone) revision.
  subject:           ResourceId,
  ---: The subject's type path (= `type.id`), denormalized for filtering.
  subjectType?:      PathString,
  ---: |
    The authoritative body that defines the subject's type — a document or registry, denormalized.
    Absent ⇒ ad-hoc.
  subjectAuthority?: Authority
}
```

#### `Created`

```lumen!
---: A resource admitted. Full post-image; its provenance is the representation's provenance.
type Created is ResourceChange {
  ---: The full post-image of the new resource; its provenance is the change's provenance.
  representation: Resource
}
```

#### `Updated`

A resource changed. `content` is the orthogonal encoding axis — `full` carries a post-image (provenance rides in it), `patch` is a delta with explicit provenance.

```lumen!
---: A resource changed.
type Updated is ResourceChange {
  ---: The change payload — a full post-image or a patch delta (see [[core.lumen#ChangeContent]]).
  content: ChangeContent
}
```

#### `Deleted`

```lumen!
---: |
  A resource retired — the tombstone. No post-image, so provenance is explicit; `subject.rev` is the
  tombstone revision.
type Deleted is ResourceChange {
  ---: Explicit provenance for the retirement — there is no post-image to carry it.
  provenance: Provenance
}
```

#### `CallEnter`

An operation frame opened — the open boundary of an unsafe call in the change log. Carries the operation; its callId / cause / transaction ride the envelope.

```lumen!
---: An operation frame opened — the open boundary of an unsafe call in the change log.
type CallEnter is ChangeEnvelope {
  ---: The operation whose frame opened.
  operation: ref<Operation>
}
```

#### `CallLeave`

An operation frame closed — the close boundary of an unsafe call. Carries the outcome (success / failure / fault / canceled, with the value); its callId / cause / transaction ride the envelope.

```lumen!
---: An operation frame closed — the close boundary of an unsafe call.
type CallLeave is ChangeEnvelope {
  ---: How the call settled — the domain Result or a non-domain fate, with its value.
  outcome: Outcome<any, any>
}
```

#### `ChangeContent`

```lumen!
---: The change payload for Updated — full-vs-patch, the encoding axis (orthogonal to lifecycle).
type ChangeContent is union {
  full  { representation: Resource }               // a post-image; provenance rides in it
  patch { patch: JsonPatch, provenance: Provenance }    // a PATCH delta; no post-image → provenance explicit
}
```

**The export format (JSON Lines: begin, representations, end).**

A begin record, one Resource record per line (literally the result of `show` — a
full representation, or every revision under `--revisions`), then an end record.
A reader refuses a file that ends without the end record.

#### `ExportRecord`

One line of an export. The export is a strict in-order serialization, so a record's POSITION in the stream is its ordinal. No ordinal field is added to the record: a one-shot `import` reads it from the record's position in the body, and a push to an `import` sink carries it as the `PushEvent`'s `ordinal` ([[core.lumen#import]]). `ExportBegin` carries the change-log cut the export was taken at.

```lumen!
---: One line of an export.
type ExportRecord is ExportBegin | Resource | ExportEnd
```

#### `ExportBegin`

The opening line — the Scope and the cut the export was taken at: a cursor into `/sys/changes`, where a consumer follows the change log from. Told apart from a Resource line by `kind`.

```lumen!
---: |
  The opening line — the Scope and the cut the export was taken at, a cursor into the change log.
type ExportBegin {
  ---: The discriminator that tells a begin line from a resource line.
  kind:   "export-begin",
  ---: The scope this export covers.
  scope:  AbsoluteHttpUrl,
  ---: The cut — a cursor into `/sys/changes`; pulling it follows the change log from the export.
  cursor: Cursor,
  ---: Present and `true` only when `where` was applied: whole resources, a subset.
  filtered?:  bool,
  ---: Present and `true` only when `select` was applied: cut-down resources.
  projected?: bool
}
```

- `filtered` — Present and `true` only when the op's `where` was applied to a current-state read: every record is a whole resource, and the set is a subset of the scope's.
- `projected` — Present and `true` only when the op's `select` was applied to a current-state read: a record may be cut down. Both omitted ⇒ complete and unprojected, so an unlabelled stream is byte-identical to one taken without either field.

##### Requirements

###### [export-begin-filtered-projected-flags] `ExportBegin` flags a filtered or projected export

`filtered: true` marks an export whose resource set was narrowed by `where`; each record is still
a whole resource. `projected: true` marks an export whose records were cut down by `select`.
Both may be set. A true backup omits both: the default current-state export with no
`where`/`select`, and every `--revisions` export. A consumer reads them from this opening line
before applying any record; [[core.lumen#import]] accepts a `filtered` stream and REFUSES a
`projected` one (`400`), since a cut-down record would overwrite the whole resource.

#### `ExportEnd`

The closing line — a count of the Resource records, so a truncated file (one ending without this line) is detectable and never taken for whole.

```lumen!
---: The closing line — a count of the Resource records.
type ExportEnd {
  ---: The discriminator that marks the closing line.
  kind:  "export-end",
  ---: The number of resource records — lets a reader detect a truncated file.
  count: integer
}
```

##### Requirements

###### [export-end-required] A whole export lacking `ExportEnd` is refused

The completed read is the truncation conformance point: a whole export — a one-shot reader's
entire file, or an `import` sink AT the push that closes it (the final acknowledgement, bearing
`closed`) — MUST end with an `ExportEnd`, and a reader that takes a whole export lacking it
refuses it (`400`). An intermediate push to an `import` sink is a PREFIX by design: it is acked
(`acceptedThrough`, not `closed`) and resumed from, never refused for want of a terminator.

###### [export-end-count-checked] An `ExportEnd` whose `count` disagrees with its records is refused

A reader refuses (`400`) an `ExportEnd` whose `count` disagrees with the Resource records it
closes over — this is what tells a whole file from two exports concatenated (each ending in its
own `ExportEnd`), which the implicit record-ordinal (stream position) cannot distinguish.

#### `export`

Bulk read of a scope — a `jsonl` BACKUP STREAM (`ExportBegin`, one resource line each, `ExportEnd`); `export` is the one read that is not windowed, and it always answers in `jsonl`. Current state by default, `--revisions` emits every revision in order (a true backup: createdAt, every committedAt, the previousRevision chain survive). Selection ⊆ Filter. Reads from the authoritative revision store, so it is a backup even when the change log is compacted. Consistent as of its cut, a cursor into `/sys/changes`.

```lumen!
---
bdp:
  kind: primitive
  primitive: export
about: Bulk read of a scope — a `jsonl` BACKUP STREAM (`ExportBegin`, one resource line each, `ExportEnd`).
openapi:
  operationId: export
  method: GET
  pathItem: scope
  tags: [Core]
  params:
    where:
      in: query
      schema: Filter
      required: false
    select:
      in: query
      schema: selector
      required: false
    revisions:
      in: query
      schema: bool
      required: false
    limit:
      in: query
      schema: number
      required: false
  success:
    status: 200
  problem:
    status: [400]
---
fn export(
    ---: The scope to back up.
    scope:      Scope,
    ---: Restrict the export to matching resources — current-state only.
    where?:     Filter,
    ---: Project each exported resource — current-state only.
    select?:    selector,
    ---: Emit every revision in order (a true backup) instead of current state.
    revisions?: bool,
    ---: The most records one response carries; the rest follow its `rel="next"` cursor.
    limit?:     integer
  ) -> jsonl<ExportRecord>
```

- `where` — Restrict the export to matching resources — current-state only; refused `400` on a `--revisions` export, and setting it marks the result `filtered` (see [[core.lumen#Filter]], [[core.lumen#ExportBegin]]).
- `select` — Project each exported resource — current-state only; refused `400` on a `--revisions` export, and setting it marks the result `projected` ([[core.lumen#ExportBegin]]). Honored iff the scope advertises [[core.lumen#ExportCaps]] `selector`; a scope advertising `selector: false` faults `400`.
- `revisions` — Emit every revision in order (a true backup) instead of current state. A `--revisions` export refuses `where`/`select` (`400`) and never sets `filtered` or `projected`.
- `limit` — The most records one response carries. A response cut short carries a `Link: <cursor>; rel="next"` header, and the caller fetches that cursor (`pull`, in `jsonl`) for the next chunk ([[core.lumen#Cursor]]). `export` always answers in `jsonl`: it is a bulk backup stream, not a windowed read.

##### Requirements

###### [export-honors-limit] `export` honors `limit`, answers `jsonl`, and continues by cursor

`export` honors `limit`, and answers in `jsonl`: it is jsonl-native, self-framed by
`ExportBegin`/`ExportEnd`, since a backup is a stream, not a windowed `Page`. It takes no
`transport` and no start position: an export cut by `limit` continues through the cursor each
non-final response names, which carries the export's selection, so a continuing request repeats
none of it.

###### [export-history-unfiltered] A `--revisions` export refuses `where` and `select`

`where`/`select` are the op's projection and are legal ONLY on a current-state export. A
`--revisions` (history) export REFUSES either (`400`): a true backup is neither filtered nor
projected, so every revision and the `previousRevision` chain survive intact. A current-state
export that carries `where` sets `filtered: true` in its `ExportBegin`, and one that carries
`select` sets `projected: true` ([[core.lumen#ExportBegin]]); a current-state export with
neither, and every `--revisions` export, omits both.

###### [export-select-advertised] `export` honors `select` only where advertised, else faults `400`

`select` is honored iff the scope advertises it ([[core.lumen#ExportCaps]] `selector`), exactly
as `show`/`enumerate` advertise their own selector per-op — selector support MAY differ across
reads. A scope advertising `selector: false` faults a `select` request `400`
(`invalid-parameter`): the capability is advertised, so a client reads it and omits `select`
rather than being refused.

###### [export-chunk-framing] A chunked export opens with `ExportBegin` and closes with `ExportEnd`

An export CUT ACROSS REQUESTS by `limit` frames its chunks as an `import` sink reassembles them
([[core.lumen#ExportEnd]]): `ExportBegin` opens the FIRST chunk only; a non-final chunk names
the next in a `Link: <cursor>; rel="next"` response header (Appendix D.6) — the jsonl form of
the `Page` body's `next` — and omits `ExportEnd`; the FINAL chunk carries `ExportEnd` and no
`rel="next"` link, its `count` the WHOLE export (every Resource line across all chunks), which
is the figure a reassembling reader validates `count` against. An intermediate chunk is a
PREFIX: no `ExportBegin`, no `ExportEnd`. The caller fetches each chunk's cursor (`pull`, in
`jsonl`) for the next.

#### `ImportStrategy`

```lumen!
---: How `import` merges — strategy and id remap.
type ImportStrategy {
  ---: Skip a record already present instead of faulting (idempotent re-import).
  dedup?:      bool,
  ---: Admit a record whose revision is behind the store's current one.
  allowStale?: bool,
  ---: Validate and report, but write nothing.
  dryRun?:     bool,
  ---: Remap incoming ids under this id-root prefix.
  idRoot?:     string
}
```

#### `ImportConflict`

One rejected import record. Keyed on its stream `ordinal` (always present, always unique); `id` and `revision` are optional context, absent when the record was malformed before its id could be read.

```lumen!
---: One rejected import record.
type ImportConflict {
  ---: The stream ordinal of the rejected record — its position in the export.
  ordinal:   Ordinal,
  ---: The resource id, when the record parsed far enough to carry one.
  id?:       ref<any>,
  ---: The record's revision, when known — context for a revision conflict.
  revision?: Rev,
  ---: Why the record was rejected.
  reason:    string
}
```

##### Requirements

###### [import-conflict-keyed-by-ordinal] An import conflict is keyed on the stream ordinal, not `id`

A conflict is keyed on the stream `ordinal`, never on `id`. An id-keyed list cannot represent two
distinct records that fail at one id, nor a record malformed before its id is parsed (which has no
id to key on); the stream ordinal is the only total, always-present key, so `id`/`revision` ride
as optional context when known. This is a property of what the list must represent, independent of
any implementation.

#### `ImportReport`

The import tally — counts and any conflicted records. It is the `report` of an `import` sink's final [[core.lumen#PushAck]] (the push that closes the sink). Also returned directly by extension ops that summarize a bulk load.

```lumen!
---: The import tally — counts and any conflicted records.
type ImportReport {
  ---: How many records were written.
  imported:  integer,
  ---: How many records were skipped as already present (content `dedup`).
  skipped:   integer,
  ---: |
    Rejected records ([[core.lumen#ImportConflict]]) — each keyed by stream ordinal, with
    id/revision as context.
  conflicts: [ ImportConflict ]
}
```

#### `import`

The bulk write path — a SINK FACTORY. `import` answers a fresh `Sink<ExportRecord>` the importer pushes the export to ([[core.lumen#push]]); each record is applied as put/create under If-Match with id remap; a history file is replayed in commit order to rebuild the chain (history-restore), else it sets current state. Not a filter op. A one-shot `import` carries the whole export inline and answers the final acknowledgement in one request.

```lumen!
---
bdp:
  kind: primitive
  primitive: import
about: The bulk write path — answers a Sink the export is pushed to, or loads one inline.
openapi:
  operationId: import
  method: POST
  pathItem: scope
  tags: [Core]
  params:
    dedup:
      in: query
      schema: bool
      required: false
    allowStale:
      in: query
      schema: bool
      required: false
    dryRun:
      in: query
      schema: bool
      required: false
    idRoot:
      in: query
      schema: string
      required: false
  request:
    contentType: application/jsonl
  success:
    status: 200
    schema: PushAck
  problem:
    status: [400, 415]
---
command import(
    ---: The scope to import into.
    scope:     Scope,
    ---: For a one-shot import, the whole export inline; absent, `import` opens a sink.
    records?:  jsonl<ExportRecord>,
    ---: How to merge, and whether to remap ids (see [[core.lumen#ImportStrategy]]).
    strategy?: ImportStrategy
  ) -> PushAck
```

- `records` — For a one-shot import, the whole export inline, in stream order: a record's ordinal is its position in the body, from `1`. With records, `import` opens a sink, pushes them, closes it and answers the FINAL acknowledgement in one request. With an empty body it opens the sink and answers an acknowledgement carrying it (`sink`, [[core.lumen#PushAck]]), with nothing yet taken.

##### Requirements

###### [import-sink-factory] `import` answers a fresh sink, or loads an inline export in one request

`import` is a SINK FACTORY ([[core.lumen#Sink]]). With an empty body it answers a
[[core.lumen#PushAck]] carrying a fresh `Sink<ExportRecord>` in `sink`, with `acceptedThrough`
`0`, the sink's `credit` and no results; the importer pushes the export to it
([[core.lumen#push]]), each line a `PushEvent` whose `body` is one [[core.lumen#ExportRecord]]
and whose `ordinal` is that record's position in the export. The strategy travels once, on the
`import` request. With records inline the request is ONE-SHOT: it opens a sink, pushes the
records, closes it and answers the final acknowledgement, so the records MUST be a whole export.
A scope offering `import` offers `push` on the sinks it answers.

###### [import-bulk-write] `import` is a bulk write that replays history in commit order

`import` is a bulk WRITE (put/create), not a filter/read; a history file is replayed in commit
order (history-restore), otherwise it sets current state. Each record is applied as those
writes apply, so transactions, the change log and provenance apply to it.

###### [import-refuses-projected] `import` refuses a projected stream and accepts a filtered one

`import` REFUSES (`400`) a stream whose opening `ExportBegin` carries `projected: true`
([[core.lumen#ExportBegin]]): a cut-down record would overwrite the whole resource. It ACCEPTS
a `filtered` stream, whose records are whole resources. The refusal is read off the first
record, before any resource is applied.

###### [import-never-deletes-absent] `import` never deletes a resource absent from the stream

`import` never deletes a resource absent from the stream. A current-state import sets the state
of the resources it carries and leaves every other resource as it was.

###### [import-closes-on-export-end] An `import` sink closes on `ExportEnd`, and its final ack carries the tally

An `import` sink's own end record is `ExportEnd`: the push that delivers it closes the sink, as
`final=true` does ([[core.lumen#push]]), and its acknowledgement is the final one, carrying
`closed: true` and the [[core.lumen#ImportReport]] in `report`. A `final=true` push before
`ExportEnd` closes a sink whose export is incomplete, which is refused (`400`) as a truncated
export ([[core.lumen#ExportEnd]]). A sink that is interrupted stays open and is resumed from
`acceptedThrough + 1`, as every sink is.

###### [import-retired-target-conflicted] An unapplicable record, even a retired target, is `Conflicted` and processed

`acceptedThrough` is the last PROCESSED record — applied OR rejected — NOT the last success. A
`Conflicted` record counts toward `acceptedThrough`, so resume SKIPS it and never re-offers it;
an interrupted and resumed import converges to the same per-record fates as one uninterrupted
push. A record the scope cannot apply is rejected PER-RECORD as `Conflicted` (`reason` naming
the cause), never a request-level fault — INCLUDING a non-tombstone record whose target id is
RETIRED in the scope (the unpinned write a bare `put` would alone fault `410`): under `import`
it is one `Conflicted` result and the load continues. A TOMBSTONE record is the distinct case —
it is APPLIED by minting the tombstone (below). So `import`'s request-level faults stay
`400` — a malformed stream or a static-bound breach, not a per-record apply failure — and `415`
(`unsupported-media-type`) for a body carrying records that is not `application/jsonl`,
including one that omits `Content-Type` (present-or-fault, as for a direct `patch`; Appendix
D.7).

###### [import-two-idempotencies] Resume idempotency and content `dedup` are distinct

TWO idempotencies ride import and MUST NOT be conflated. Resume-idempotency is the sink's own: a
re-pushed ordinal at or below `acceptedThrough` is a no-op, independent of content. Content
`dedup` ([[core.lumen#ImportStrategy]]) is a merge strategy: a record whose resource is already
present is skipped. Both surface as `Deduped`, but the first is keyed on the record's ordinal and
the second on resource presence — they coincide only by accident.

###### [import-dry-run] An `import` under `dryRun` writes nothing and reports what it would do

`dryRun` ([[core.lumen#ImportStrategy]]) writes nothing: each record is validated and reported
as it would be applied, and the final acknowledgement's tally is the one a real import would
reach. A caller that needs all or nothing runs `dryRun` first, because an aborted or interrupted
import leaves what it already applied in place ([[core.lumen#push]]).

###### [import-caller-driven] `import` is caller-driven, and the scope reads from no source

`import` is CALLER-DRIVEN, as every sink is: the caller DELIVERS the records, inline or by `push`;
the scope reads nothing from a caller-supplied source and issues no call back to the caller.
Backpressure rides the [[core.lumen#PushAck]] (`credit`/`acceptedThrough`), and the caller
re-offers the deferred tail as its next push: there is no service-initiated read, and no cursor
is handed to the scope to drain.

###### [import-tombstone-record-minted] Framing holds across pushes, and a tombstone record is minted

Across the pushes to one `import` sink, `ExportBegin` appears only in the FIRST (at ordinal `1`)
and `ExportEnd` only in the push that closes the sink; the pushes between carry neither. A
TOMBSTONE record (`retired: true`, `body: null`, [[core.lumen#rep]]) is applied by MINTING the
tombstone revision in commit order — history-restore replays a `delete` at that point, not a
`create`/`put` of a null body — and a current-state import of a tombstone leaves the id retired.

### 3.3 Discovery & capabilities — the primitive set, advertised à la carte

Each primitive is defined once, at its anchor; this is the index, plus the discovery contract that
lets a caller NEVER GUESS what a scope offers.

| primitive | target | defined in |
|---|---|---|
| `show` | resource | §1.2 |
| `enumerate` | scope, or a Stream | §3.1 |
| `pull` | cursor | §2.2 |
| `create` | scope | §3.1 |
| `put` | resource | §3.1 |
| `patch` | resource | §3.1 |
| `delete` | resource | §3.1 |
| `revisions` | resource | §3.1 |
| `call` | operation | §2.3 |
| `push` | sink | §2.2 |
| `export` | scope | §3.2 |
| `import` | scope | §3.2 |

NO TIERS. A scope advertises WHICH primitives it offers, à la carte, through a well-known discovery
resource. `show` and discovery are the mandatory floor; every other primitive is present iff
advertised. A request for an un-offered primitive is refused `capability-not-supported`; an
optional feature is never half-present. The stdlib operations (apply = batch, eval = query) are not
advertised in core; discovering installed operations is a stdlib-profile concern. `call`
advertises in core — the invoke mechanism is Core, only the callable catalog an operation
names is per-extension.

Well-known resources (addressed by convention):

- `/sys/changes` — the scope's change log, a Stream (infinite; `itemSchema` = `ChangeEvent`).
- `/sys/capabilities` — the scope's discovery resource: `show` it for the scope's `Capabilities`
  (below). With `show` and the `GET /` ServiceDescriptor, it is the floor.

#### `ServiceDescriptor`

The bounded discovery signpost returned by `GET /` (a scope's base URL) — a THIN envelope that names the protocol and LINKS to the rest, never embedding it. With `show` and `/sys/capabilities`, it is the mandatory floor.

```lumen!
---: The bounded discovery signpost returned by `GET /` (a scope's base URL).
type ServiceDescriptor {
  ---: The BDP version this service speaks — a full SemVer (e.g. `"0.2.3"`, `"0.2.3-rc5"`).
  version:   SemVer,
  ---: The spec revision behind `version` — the commit of the spec text this service was built against.
  revision?: Rev,
  ---: Every BDP version this service can speak, one entry each. See [[core.lumen#SupportedVersion]].
  supportedVersions?: [ SupportedVersion ],
  ---: |
    The scope's identity, echoed for confirmation. Absent on a base URL that fronts no single scope.
  scope?: BdpScope,
  ---: The scope's base URL, echoed so a client can confirm the origin it reached.
  base?:  AbsoluteHttpUrl,
  ---: Typed links to the rest of the service. See [[core.lumen#ServiceLinks]].
  links:  ServiceLinks
}
```

- `version` — the BDP version this response speaks: the full SemVer, `major.minor.patch` plus an optional pre-release suffix. A pre-release suffix marks a version still in development.
- `revision` — the spec revision behind `version`: the commit of the specification text the service was built against. It is the per-commit axis: a development line keeps one `version` across many commits, and `revision` tells those commits apart. It is provenance only, never a compatibility input.
- `supportedVersions` — optional; one [[core.lumen#SupportedVersion]] per BDP version the service can speak, `version` among them. It is informative: this response is in `version` whatever the list holds. Absent, the service speaks exactly `version`. Each entry is an object, so later fields can be added without changing the shape of the list.

> **Open** — how a client asks for one of the `supportedVersions` (a request header) is not yet specified.

##### Requirements

###### [service-descriptor-floor-routes] `GET /` and `GET /sys/capabilities` always answer

`GET /` returns a ServiceDescriptor, not the scope's resource collection — the scope's resources are enumerated at
`/-/enumerate`. The MANDATORY floor is two ALWAYS-SERVED routes — `GET /` (this descriptor) and `GET
/sys/capabilities`; every scope answers both. `GET /bdp/openapi` is an OPTIONAL route (advertised
by `serviceDesc?`; absent ⇒ not offered), NOT part of the mandatory floor. All three are
nonetheless FIXED well-known PATHS a client MAY hardcode as stable addresses: path STABILITY
(these addresses are never discovered) is distinct from route EXISTENCE (only the two floor routes
are guaranteed to answer; `/bdp/openapi` answers only where offered). The `links` (and their
`Link`-header mirror, RFC 8288) are an OPTIONAL relation-following convenience over those paths —
the body is authoritative; the `Link` header is a hint and MAY relocate the `base`.

#### `SupportedVersion`

One BDP version a service can speak, and where its specification text is published. A SemVer alone does not say which commit of a development line is meant, so `spec` pins it: the URL may name a commit or a release tag, as a repository's links do, and then it names exactly one text.

```lumen!
---: One BDP version a service can speak, and where its specification text is published.
type SupportedVersion {
  ---: The BDP version — a full SemVer (`major.minor.patch`, optional pre-release suffix).
  version: SemVer,
  ---: Where that version's specification text is published; may name a commit or a release tag.
  spec:    AbsoluteHttpUrl
}
```

#### `ServiceLinks`

The discovery link set — RFC 8631 web-service link relations to the service's other resources. A relation's absence means the service does not offer it. Mirrored in the `Link` header.

```lumen!
---: The discovery link set — RFC 8631 web-service link relations to the service's other resources.
type ServiceLinks {
  ---: RFC 8631 `service-desc` — the machine contract (the OpenAPI document, `/bdp/openapi`).
  serviceDesc?: AbsoluteHttpUrl,
  ---: RFC 8631 `service-meta` — the scope's live `Capabilities` (`/sys/capabilities`).
  serviceMeta?: AbsoluteHttpUrl,
  ---: RFC 8631 `service-doc` — human-readable documentation.
  serviceDoc?:  AbsoluteHttpUrl,
  ---: |
    `changes` (BDP extension relation `tag:bdp.dev,2026:rel/changes`) — the change-log Stream
    (`/sys/changes`).
  changes?:     AbsoluteHttpUrl
}
```

##### Requirements

###### [service-links-relations] Service links use RFC 8631 relations and a BDP changes relation

Relations — `service-desc` → `/bdp/openapi` (the static OpenAPI contract) and `service-meta` →
`/sys/capabilities` (live, per-deployment capabilities) are the RFC 8631 registered relations (the
OpenAPI location is advertised the traditional way, `Link: </bdp/openapi>; rel="service-desc"`);
`service-doc` → human documentation. The change log is NOT an IANA relation, so it uses the BDP
extension relation URI `tag:bdp.dev,2026:rel/changes` → `/sys/changes`, the Stream a client
enumerates at `/sys/changes/-/enumerate` (a bare `changes` token is
never emitted in the `Link` header). The split is deliberate: `/bdp/openapi` is the STATIC
contract, `/sys/capabilities` is LIVE per-deployment state.

#### `Capabilities`

What a scope advertises through discovery — read it by `show` on the well-known `/sys/capabilities` resource. It carries the CORE primitive capabilities (`core`), à la carte — a primitive is supported iff its capability is present — and the scope-wide traits that are not per-primitive (`scope`). The installed type / operation / stream surface is NOT advertised here; a typed catalog of it is a stdlib-profile concern, not Core's.

```lumen!
---: |
  What a scope advertises through discovery — read it by `show` on the well-known `/sys/capabilities`
  resource.
type Capabilities is Bead {
  ---: The base (`core`) primitive capabilities — what every BDP caller can use by name.
  core:   CoreCapabilities,
  ---: Scope-wide traits that are not per-primitive — storage classes and the revision model.
  scope:  ScopeCapabilities
}
```

##### Requirements

###### [capabilities-presence-means-support] A primitive is supported exactly when its capability is present

Every scope offers `show` and a readable `/sys/capabilities`. A caller reads it once and relies on
it: a primitive is supported iff its capability is present; a request that needs an un-offered
primitive is refused `capability-not-supported` (the enforce side of this advertisement), and an
optional feature is never half-present.

###### [capabilities-served-as-rep] `GET /sys/capabilities` answers a representation whose `body` is the document

`GET /sys/capabilities` is a `show` of the `/sys/capabilities` bead, and answers its
`rep<Capabilities>` envelope ([[core.lumen#rep]]). The `Capabilities` document — `core`,
`scope`, and any package members — is its `body`, never the bare response.

#### `CoreCapabilities`

The `core` primitive capabilities, à la carte — a primitive is supported iff its field is present, and its value carries that primitive's limits. `show` is always present (the floor). Each NUMERIC limit record advertises a dual with `limit-exceeded`; exceeding the bound declines `400` (`invalid-parameter`), the same status as requesting a BOOLEAN capability advertised `false` — the fault surface does not split them by status. (The read page ceiling `maxLimit` is the exception — an over-`maxLimit` `limit` CLAMPS to `maxLimit` items + a resume cursor rather than declining: a ceiling a read pages past, not a bound it faults on.) These are the core primitives that advertise in the core record, `call` among them: the invoke MECHANISM is Core, and only the CALLABLE catalog an operation names is defined by the extension that declares the operation. The stdlib operations (`apply` = batch, `eval` = query) are not advertised here; discovering which operations a scope installs is a stdlib-profile concern.

```lumen!
---: The `core` primitive capabilities, à la carte.
type CoreCapabilities {
  ---: Always present — point reads are the floor. See [[core.lumen#ShowCaps]].
  show:       ShowCaps,
  ---: Present iff `enumerate` is offered. See [[core.lumen#EnumerateCaps]].
  enumerate?: EnumerateCaps,
  ---: Present iff the `pull` OPERATION is offered — following cursors. See [[core.lumen#PullCaps]].
  pull?:      PullCaps,
  ---: Present iff `create` is offered. See [[core.lumen#CreateCaps]].
  create?:    CreateCaps,
  ---: Present iff `put` is offered. See [[core.lumen#PutCaps]].
  put?:       PutCaps,
  ---: Present iff `patch` is offered. See [[core.lumen#PatchCaps]].
  patch?:     PatchCaps,
  ---: Present iff `delete` is offered. See [[core.lumen#DeleteCaps]].
  delete?:    DeleteCaps,
  ---: |
    Present iff prior revisions are addressable (`revisions`); offered only by a `versioned` scope.
  revisions?: RevisionsCaps,
  ---: Present iff `export` is offered. See [[core.lumen#ExportCaps]].
  export?:    ExportCaps,
  ---: Present iff `import` is offered. See [[core.lumen#ImportCaps]].
  import?:    ImportCaps,
  ---: Present iff `push` is offered. See [[core.lumen#PushCaps]].
  push?:      PushCaps,
  ---: Present iff `call` is offered — the invoke primitive. See [[core.lumen#CallCaps]].
  call?:      CallCaps
}
```

- `pull` — Present iff the `pull` OPERATION is offered — following the cursors `enumerate`, `revisions`, `export` and operations answer. Which Streams exist (the change log, and any a package declares) is discovered per Stream. See [[core.lumen#PullCaps]].
- `revisions` — Present iff prior revisions are addressable (`revisions`); offered only by a `versioned` scope. See [[core.lumen#RevisionsCaps]].

##### Requirements

###### [core-capabilities-govern-behaviour] A scope acts on every capability value it advertises

An advertised capability value GOVERNS behaviour; it is not decorative. A scope MUST act on what
it advertises — honour an option it advertises support for, and decline the request `400` when it
advertises `false` — and MUST NOT silently ignore the parameter and return an unqualified success.
A discovery flag a client cannot rely on to predict the outcome is a conformance defect, not a
nicety.

#### `ScopeCapabilities`

A scope's scope-wide traits — the capabilities that are not per-primitive. Storage classes, the revision model, and whether aliases are supported live here.

```lumen!
---: A scope's scope-wide traits — the capabilities that are not per-primitive.
type ScopeCapabilities {
  ---: Which persistence classes the scope can honor — a set over `durable` / `ephemeral`.
  storageClasses: [StorageClass],
  ---: Whether the scope mints revisions, scope-wide. See [[core.lumen#RevisionModel]].
  revisionModel:  RevisionModel,
  ---: Whether a retired id is permanently spent, scope-wide. See [[core.lumen#IdModel]].
  idModel:        IdModel,
  ---: Present iff the scope supports alias resources and the scope-root overlay.
  aliases?:       AliasCaps,
  ---: |
    Present and `true` iff the scope accepts the optional body-form spill for an over-budget
    request.
  bodyFormSpill?: bool
}
```

- `storageClasses` — Which persistence classes the scope can honor — a set over `durable` / `ephemeral`. A resource whose class is not honored cannot be hosted. `intrinsic` is universal and never appears here.
- `aliases` — Present iff the scope supports alias resources and the scope-root overlay. See [[core.lumen#Alias]], [[core.lumen#AliasCaps]].
- `bodyFormSpill` — Present and `true` iff the scope accepts the OPTIONAL body-form spill ([[core.lumen#Envelope]]) for an over-budget read or write guard; absent/false ⇒ an over-budget request is refused `request-too-large`. There is no advertised URL-byte budget — intermediaries, not the origin, impose the limit, so a client is reactive to `414`/`431`/`400`-by-length regardless.

##### Requirements

###### [scope-capabilities-versioned-requires-permanent] `versioned` with `reusable` is forbidden

THE SCOPE-WIDE TRAITS DO NOT COMBINE FREELY. `versioned` ([[core.lumen#RevisionModel]]) with
`reusable` ([[core.lumen#IdModel]]) is FORBIDDEN, and a scope MUST NOT advertise that pair. Such a
scope would keep a tombstone revision and then re-admit the id, so [[core.lumen#revisions]] at
that id would answer with the history of TWO unrelated resources — contradicting its own
definition, "the history of one resource" — and the `previousRevision` chain, the basis for
compensation, would walk across the boundary into a resource the caller never named. A pinned
`show` under `?revision=` would likewise resolve one id to two different resources. The prohibition
is a consequence of what a revision chain MEANS, not of any implementation's behaviour. So
`versioned` ⇒ `permanent`, and equivalently `reusable` ⇒ `unversioned`. The other three
combinations are legal and each has its own read of `delete`'s `404` ([[core.lumen#delete]]):
`versioned`+`permanent`, `unversioned`+`permanent`, `unversioned`+`reusable`.

#### `AliasCaps`

Advertised for `aliases` — its presence signals that `Alias` resources under `sys/aliases/` and the scope-root overlay are active. An alias is always single-hop and same-scope (no chains); any further limits (e.g. a cap on aliases per target) ride here.

```lumen!
---: |
  Advertised for `aliases`: its presence signals that alias resources and the root overlay are
  active.
type AliasCaps { ...: any }
```

#### `RevisionModel`

```lumen!
---: A scope's revision model — a scope-wide trait, stated outright (no implicit default).
type RevisionModel is "versioned" | "unversioned"
```

##### Requirements

###### [revision-model-versioned-or-unversioned] `versioned` mints revisions; `unversioned` mints none and relaxes refs

`versioned` ⇒ the scope mints revisions; write refs are `pinned`, pinned-revision (time-travel)
`show` resolves, and the change log carries revisions. It also constrains the id model: `versioned`
REQUIRES `permanent`, since a revision chain may not span two resources under one id
([[core.lumen#ScopeCapabilities]]). `unversioned` ⇒ the scope mints no revisions; `rev` is absent
everywhere except an Intrinsic's validator `rev`, which is not a revision
([[core.lumen#StorageClass]]); write refs relax to `unpinned`, and every revision-dependent behaviour relaxes
scope-wide. `unversioned` leaves the id model free — both `permanent` and `reusable` are legal
with it.

#### `IdModel`

A scope's id model — a scope-wide trait, stated outright (no implicit default). Whether an id retired by `delete` is permanently spent or may be minted again.

```lumen!
---: A scope's id model — a scope-wide trait, stated outright (no implicit default).
type IdModel is "permanent" | "reusable"
```

##### Requirements

###### [id-model-permanent-or-reusable] `permanent` never reuses a retired id; `reusable` may

`permanent` ⇒ a retired id is never reused for a DIFFERENT resource; a deleted resource may
return only as itself, by a `put` with `revive` ([[core.lumen#put]]). While it is deleted, an
unpinned inbound reference to it resolves to the tombstone and faults `410 Gone`; once it is
revived the reference resolves again, and pinned references reach their revisions throughout.
`create` at that id faults `identity-taken`, and so does a `put` under `ifAbsent`, which
asserts the id is free; a bare `put` (no `revive`) instead TARGETS the retired resource and
faults `410` — rooting cannot discriminate, since every `put` is id-rooted, so the guard is
what does ([[core.lumen#put]]). Where the scope is also `versioned`, a client that
wants to read what the resource WAS pins a revision; the id alone only reaches the tombstone.
`reusable` ⇒ a retired id MAY be minted again, and REQUIRES `unversioned`
([[core.lumen#ScopeCapabilities]]). `show` of a retired id faults `404`, a later `create` at that
id succeeds, and an unpinned inbound reference MAY therefore resolve to an UNRELATED resource.
Pinning is NOT the remedy here and must not be offered as one: a `reusable` scope mints no
revisions, so there is no pinned form of the reference to hold. On such a scope a reference
cannot be made to survive a delete at all, and a client that needs one must carry identity the
scope's ids do not supply.

###### [id-model-declared-not-inferred] A scope declares its id model and claims no more than it keeps

The id model is declared, never inferred, and a scope states it outright like its revision
model. `permanent` is not a floor every provider can hold: a scope projecting an existing system
whose id allocation it does not control is expected to state `reusable` rather than claim a
guarantee it cannot keep. Stating `reusable` is conformant; claiming `permanent` and reusing an
id is not.

###### [id-model-reusable-delete-precondition] A `reusable` scope offering `delete` advertises `precondition` on it

A scope declaring `reusable` and offering `delete` MUST advertise `precondition` ON `delete` —
`precondition` true in [[core.lumen#DeleteCaps]]. It cannot discharge this with `ifRevision`:
`reusable` requires `unversioned` ([[core.lumen#ScopeCapabilities]]), so no revision exists for
`If-Match` to carry, and `precondition` is the only guard such a scope can offer at all. That it
pins by CONTENT rather than by revision is what makes the requirement reachable: a projection
with no revision identity can still satisfy it. The guard must be on `delete` specifically, not
merely somewhere among the writes — the hazard is a `delete` RETRY against a recycled id, so a
scope guarding `put` while leaving `delete` unguarded would satisfy a looser rule and remain
unsafe. Without a guard a client has no safe way to retry a `delete` at all, and cannot learn
that from a failure, because the unsafe retry SUCCEEDS.

#### `ShowCaps`

```lumen!
---: Limits advertised for `show`.
type ShowCaps {
  ---: Whether a `select` projection is honored on a read.
  selector: bool
}
```

#### `EnumerateCaps`

```lumen!
---: Limits advertised for `enumerate`.
type EnumerateCaps {
  ---: The list-condition operators the low-bar filter supports.
  conditions: [ConditionKind],
  ---: Whether a `select` projection is honored.
  selector:   bool,
  ---: Whether server-side `sort` (the `?sort=` ordering param, a `[SortKey]`) is offered.
  sort:       bool,
  ---: |
    Whether the compact `?where=` dialect is accepted, in addition to the URL-encoded JSON Filter
    floor every scope accepts.
  compactFilter: bool,
  ---: The `matches` modes the scope honours, when it says; absent, only `conditions` is known.
  matchModes?: [ "substring" | "glob" | "regex" ],
  ---: The maximum page size, when capped.
  maxLimit?:  integer,
  ---: Present iff `enumerate` reads Streams, the change log among them. See [[core.lumen#StreamCaps]].
  streams?:   StreamCaps
}
```

- `sort` — Whether server-side `sort` (the `?sort=` ordering param, a `[SortKey]`) is offered. A scope advertising `false` faults `400` (`invalid-parameter`) on a `sort` request; one advertising `true` MUST honor the ordering and MUST NOT silently ignore it (the advertised-capability-governs-behaviour rule, [[core.lumen#CoreCapabilities]]).
- `matchModes` — optional. Present, it lists exactly the `matches` modes (`using`) the scope honours, and a `matches` in an unlisted mode faults `400` (`invalid-parameter`). Absent, a client knows nothing beyond `conditions`: a scope advertising `matches` may still decline a mode. A write's `precondition` takes the same modes, because its operators are a subset of `conditions`. It is the one sub-option a scope may advertise (D.8's `400` row).

- `streams` — Present iff `enumerate` reads Streams ([[core.lumen#Stream]]), the change log at `/sys/changes` among them; absent, the scope offers no Stream and no change log. Its fields say which selection an `enumerate` of a Stream honours.

#### `StreamCaps`

```lumen!
---: Limits advertised for an `enumerate` of a Stream, the change log among them.
type StreamCaps {
  ---: Whether a `where` filter is honored on a Stream.
  filter:   bool,
  ---: Whether a `select` projection is honored on each value.
  selector: bool
}
```

#### `ConditionKind`

One operator in the low-bar `enumerate` filter. The richer filter / query language is a corelib (query extension) capability, not core.

```lumen!
---: One operator in the low-bar `enumerate` filter.
type ConditionKind is "compare" | "matches" | "has" | "missing" | "contains" | "contains-any" | "excludes" | "is-type" | "not"
```

##### Requirements

###### [condition-kind-kebab-wire] Each `ConditionKind` value is the kebab-case wire `kind`

Each value IS the wire `kind` discriminator — the kebab-cased [[core.lumen#listCondition]] arm
name (e.g. the `containsAny` arm is advertised and sent as `contains-any`, `isType` as `is-type`),
per the internally-tagged DU encoding ([[core.lumen#Filter]]). A scope advertises and accepts the
same spelling.

#### `PullCaps`

```lumen!
---: Limits advertised for `pull` — which transports a cursor can be followed in.
type PullCaps {
  ---: Whether live `sse` transport is offered.
  sse:      bool,
  ---: Whether bulk `jsonl` transport is offered.
  jsonl:    bool
}
```

#### `CreateCaps`

```lumen!
---: Limits advertised for `create`.
type CreateCaps {
  ---: Whether the server will allocate the id (no `requestedId`).
  serverAllocatesId: bool,
  ---: Whether a caller-proposed id (`requestedId`) is honored.
  clientProposedId:  bool,
  ---: Whether `create` honors an `Idempotency-Key` header (replay within a scope-defined window).
  idempotencyKey:    bool
}
```

- `clientProposedId` — Whether a caller-proposed id (`requestedId`) is honored. One bool across both [[core.lumen#RequestedId]] arms — a scope advertising `true` MAY support a subset (e.g. `exact` but not `prefix`) and declines an unsupported arm `400`; per-arm support is discovered by proposing ([[core.lumen#create]]).

#### `PutCaps`

Limits advertised for `put` — which write guards it honors. The `precondition` operator set is ⊆ [[core.lumen#EnumerateCaps]] `conditions`.

```lumen!
---: Limits advertised for `put` — which write guards it honors.
type PutCaps {
  ---: Whether the `ifRevision` (If-Match) guard is honored.
  ifRevision:   bool,
  ---: |
    Whether the `ifAbsent` (If-None-Match: *) create-if-absent guard is honored.
  ifAbsent:     bool,
  ---: Whether the `?precondition=` state guard is honored.
  precondition: bool,
  ---: Whether `revive` (`?revive=true`) is honored, bringing a deleted resource back.
  revive:       bool
}
```

#### `PatchCaps`

```lumen!
---: |
  Limits advertised for `patch`. The `precondition` operator set is ⊆ [[core.lumen#EnumerateCaps]]
  `conditions`.
type PatchCaps {
  ---: Whether the `ifRevision` (If-Match) precondition is honored.
  ifRevision:   bool,
  ---: Whether the `?precondition=` state guard is honored.
  precondition: bool
}
```

#### `DeleteCaps`

```lumen!
---: |
  Limits advertised for `delete`. The `precondition` operator set is ⊆ [[core.lumen#EnumerateCaps]]
  `conditions`.
type DeleteCaps {
  ---: Whether the `ifRevision` (If-Match) precondition is honored.
  ifRevision:            bool,
  ---: Whether the `?precondition=` state guard is honored.
  precondition:          bool,
  ---: |
    Present and `true` iff the scope ENFORCES `cascade`-typed structural integrity
    ([[core.lumen#rel]]).
  referentialIntegrity?: bool,
  ---: Present and `true` iff `delete` accepts `?cascade=true` to REAP `cascade`-typed dependents.
  cascade?:              bool,
  ---: |
    Present and `true` iff `delete` accepts `?dryRun=true` to preview the outcome without
    committing.
  dryRun?:               bool
}
```

- `referentialIntegrity` — Present and `true` iff the scope ENFORCES `cascade`-typed structural integrity ([[core.lumen#rel]]): a `delete` without `cascade` faults `referential-integrity` (409) rather than letting a `cascade`-typed dependent dangle. Absent/false ⇒ the scope tracks no such dependents and every reference dangles (the base behaviour).
- `cascade` — Present and `true` iff `delete` accepts `?cascade=true` to REAP `cascade`-typed dependents. Requires `referentialIntegrity` (nothing to reap without the disposition tracked); a `cascade=true` request to a scope without it faults `invalid-parameter` (400) — an advertised-false optional capability, not an un-offered primitive.

#### `RevisionsCaps`

```lumen!
---: |
  Limits advertised for `revisions`; present only on a `versioned` scope (prior revisions are
  addressable).
type RevisionsCaps {
  ---: Whether a `select` projection is honored on `revisions`.
  selector: bool
}
```

- `selector` — Whether a `select` projection is honored on `revisions` — advertised per-op, as `show`/`enumerate`/`export` advertise their own. A scope advertising `selector: false` faults a `select` request `400` (`invalid-parameter`).

#### `ExportCaps`

```lumen!
---: Limits advertised for `export`.
type ExportCaps {
  ---: Whether the export can include prior revisions (history), not only the current state.
  revisions: bool,
  ---: |
    Whether a `select` projection is honored on the export — advertised per-op, as the other reads
    advertise their own.
  selector:  bool
}
```

#### `ImportCaps`

```lumen!
---: Limits advertised for `import`.
type ImportCaps {
  ---: Whether importing prior revisions (history restore) is honored.
  historyRestore: bool,
  ---: |
    The admission window — how many export records the scope will accept before backpressure, when
    bounded.
  window?:        integer
}
```

- `window` — The admission window of an `import` sink — how many export records it will take before backpressure, when bounded ([[core.lumen#PushAck]] `credit`); absent ⇒ unbounded. Mirrors [[core.lumen#PushCaps]] `window`.

#### `PushCaps`

```lumen!
---: Limits advertised for `push`.
type PushCaps {
  ---: The maximum number of items accepted in one batch, when capped.
  maxBatch?: integer,
  ---: |
    The admission window — how many items a sink will take before backpressure, when bounded.
  window?:   integer
}
```

#### `CallCaps`

Limits advertised for `call` — the invoke primitive. Presence here in [[core.lumen#CoreCapabilities]] advertises that `call` is offered as a Core primitive (never a packaged operation). It carries no limits, so the record is empty.

```lumen!
---: Limits advertised for `call` — the invoke primitive.
type CallCaps { }
```

## 4. Conformance — what a Core service MUST provide

A conformance suite is built from this spec, not from any implementation. Each `---requirement:`
line above is a conformance point; the list below gathers the store-wide guarantees (harvested from
the prose Core §10).

These guarantees are NOT unconditional, and reading them as such is a known trap: a
guarantee naming a primitive binds a store only where that primitive is offered, and one
naming a revision or a retired id is conditioned by the scope's declared models
([[core.lumen#ScopeCapabilities]]). The conditions are written into the entries below that
carry them. A suite that derives an unconditional obligation from this list will fail a
conformant store on a guarantee its declared models never promised.

So the count of this list is not its shape. Fourteen entries, and SIX of them are
conditional: 1, 5 and 14 bind only under a model the scope declares, while 6, 11, 12 and 14
bind only where the primitive is offered (14 carries both gates; 11 binds only where the scope
offers the change log). The remaining eight bind every store. Do not partition this list as
"eleven unconditional and three gated" — that count is only reachable by reading
"unconditional" as "not model-conditioned", which silently drops the offering gate on 6, 11
and 12.

A suite CITING any of the six is not thereby testing it — the citation must carry the GATE
the entry names, or the case asserts against scopes the guarantee was never addressed to. A
case whose precondition is that one of these guarantees is false is testing the relaxation,
which is sound, and is not evidence about the guarantee.

A second axis, distinct from conditionality, is BLACK-BOX OBSERVABILITY: whether a portable
suite probing only the offered HTTP surface can establish an assertion AT ALL. Along it the
`---requirement:` points and the guarantees here fall into four classes:

- STRUCTURAL — establishable from the shape of a single response, wherever the producing op
  is offered;
- WIRE-BEHAVIORAL — establishable across a sequence of offered calls;
- CAPABILITY-GATED — observable only where the gating primitive/model is offered (e.g. the
  change-log guarantee 11 only where Streams are read), unobservable rather than false otherwise;
- CRASH-TEST / UNOBSERVABLE-BY-CONSTRUCTION — not establishable from the offered wire surface
  at all: `Rev` "never parsed or inspected" (internal opacity), "provenance is never invented"
  (a negative no probe can close), and a durable change record kept by a scope that offers no
  change log or `export` to read it back.

The last class names real provider obligations a portable suite cannot witness; the suite
DOCUMENTS these as coverage limits. A conformance claim records, per cited assertion, the class
under which it was established — a citation carrying no establishing observation is a coverage
gap, not a pass. (Splitting a compound `---requirement:` into its per-clause testable assertions
is tracked separately, #700.)

Discovery advertises, per scope: the primitives offered; whether history / patch /
push are offered; which storage classes `create` accepts; which invocation modes are
refused; the max request-context size; and where the change log is. A request that
needs an un-offered primitive is refused `capability-not-supported`; an optional
feature is never half-present (an advertised-false option is declined at 400, not here).

A conformant store keeps the guarantees below. They are the store-wide conformance points;
each declaration's own points sit in its `Requirements` section.

### Requirements

1. A stable identity per resource — never changed, and under `permanent` ([[core.lumen#IdModel]])
   never reused for a different resource (a deleted resource may return only as itself, by
   `put` with `revive`); opaque local part. Under `reusable` a retired id MAY be minted again, which is what
   that model declares. The id is the scope's public name for the resource. How a store locates
   the resource — any internal key, and any change to it — is not part of the protocol: it is never
   written in place of the id, and changing it is not a change to the resource.
2. A type per resource — the (authority, type) pair, frozen at inception when the authority is
   pinned.
3. A body and metadata it stores and does NOT interpret.
4. A storage class per resource — `durable` | `ephemeral` | `intrinsic`; whether revisions are kept is the
   scope's revisionModel, not a per-resource field.
5. Under `versioned` ([[core.lumen#RevisionModel]]), a revision per resource that changes exactly
   when its state changes. Under `unversioned` no revision is minted and `rev` is absent everywhere
   (an Intrinsic's validator `rev` aside, [[core.lumen#StorageClass]]), so this guarantee is
   vacuous rather than violated.
6. History where offered — prior revisions addressable; offered or not, discoverable.
7. A transaction marker shared by everything committed together.
8. A cause minted once per incoming request, stamped on every effect it sets off.
9. A durable change record per resource per commit — none for a failed or no-change request.
10. Provenance saved with the change, immutable, never invented.
11. Where the change log is offered ([[core.lumen#EnumerateCaps]] `streams`), a change log at
    /sys/changes carrying every commit (replication included); where it is not offered there is no
    change log, though the commit record (9) and its provenance (10) are still kept.
12. Where `export` is offered, an export consistent with itself, with the cursor that matches it.
13. An authorization view — a hidden resource reads exactly as a missing one.
14. Where `delete` is offered, deletion that does not erase — under `permanent` the id stays
    accounted for, and where the scope is also `versioned` the tombstone revision is kept. A
    `reusable` scope retains neither record ([[core.lumen#delete]]); that is the declared model, not
    a breach of this guarantee.

## Appendix A. Worked examples (wire representations)

Authoring, in Lumen:

```lumen
type Issue is Bead  { title: string, status: "open" | "closed" }   // → "issue"
type Task  is Issue { estimate?: number }                          // → "issue/task"
type Bug   is Issue { severity: "low" | "high" }                   // → "issue/bug"
type Memory     { statement: string }
type Spec       is Memory     { status: "draft" | "accepted" }     // → "memory/spec"
type Constraint is Memory     { applies: "always" | "conditional" }// → "memory/constraint"
type Policy     is Constraint { enforcement: "advisory" | "block" }// → "memory/constraint/policy"
```

A bead on the wire (a task). Its type (derived) is `type.id` = `"issue/task"`.

```jsonc
{ id:        { id: "4821", rev: "r7" },                              // scope absent ⇒ local
  authority: { scope: "uri", id: "https://pkg.gastownhall.dev/beads", rev: "sha256:9f…" },
  type:      "issue/task",
  body:      { title: "Wire the changefeed", status: "open", estimate: 3 },   // firewalled
  metadata: {}, provenance: { … }, createdAt: "2026-11-16T18:04:12Z",
  storageClass: "durable" }
```

A content resource on the wire (`text/plain`) — a bare Resource:

```jsonc
{ id:        { id: "assets/readme.txt", rev: "r1" },                 // scope absent ⇒ local
  authority: { scope: "uri", id: "https://www.iana.org/assignments/media-types" },
  type:      "text/plain",
  body:      "Hello, world.\n",                                      // raw, flat — no firewall
  metadata: {}, provenance: { … }, createdAt: "2026-11-02T09:00:00Z",
  storageClass: "durable" }
```

## Appendix B. The attribute vocabulary

A description — of a declaration or a member — is a `---: text` line directly above it, kept short:
it is what `--help` and an editor's hover show. Prose under a heading is prose and never becomes a
description, so no prose edit can change a schema. Every other piece of metadata is an attribute line, `---key: value` (YAML, no space after `---`),
directly above the declaration or member it describes. The key is a backend's namespace — one
namespaced record per backend, no dotted keys — and a structured value is a YAML flow mapping, e.g.
`---bdp: { kind: "primitive", primitive: "show" }`. A long value is written `---key: |` with its
text on the following lines, indented deeper than the `---`; those lines are one paragraph and fold
into a single line (no blank lines, no quotes needed). Three or more attributes, or one too long
for a line, go in a `---` … `---` block instead: one YAML mapping, block style, holding the same
keys. The backends are the schema bundle, OpenAPI,
Go, the reference, and the CLI.

- `bdp` — protocol markers: `{ kind: "primitive", primitive: "show", id: "<uri>" }`.
- `openapi` — projection control: `{ operationId, method, pathItem, tags, params, paramGroups,
  request, success, problem, responses, responseHeaders }`.
- `jsonschema` — base-type refinements `{ format }`, `{ pattern }`, `{ minLength }`, `{ closed }`;
  and `{ open: true }` on a `union` declaration → OPEN lowering (the `oneOf` admits an
  unrecognized arm — [[core.lumen#IdentityBasis]], [[core.lumen#Outcome]]), consumed by the
  generator, never emitted.
- `doc` — reference-rendering mode: `{ style: "http" | "rpc" }`.
- `requirement` — a conformance statement, lowered to a numbered MUST/SHOULD line.
- `referential-integrity` — on a relationship TYPE: `cascade` | `dangle` (default `dangle`), the
  delete-time disposition of its `source`/`target` edges ([[core.lumen#rel]],
  [[core.lumen#delete]]). Inherited through `is`, like the graph modifiers. Authoring metadata — it
  governs conformance, not a wire field; a `ref<T>` body property is always `dangle` in 0.2.3 (a
  per-property opt-in is a later profile).

Request and reply context lower to headers: `requestContext` → `BDP-Cause` / `BDP-Provenance` /
`BDP-Metadata` request headers; `replyContext` → `BDP-Cause` / `BDP-Transaction` / `BDP-Metadata`
reply headers.

## Appendix C. Lowering — Lumen → JSON Schema & OpenAPI (the isomorphism)

The lowering is deterministic and structure-preserving: a Lumen declaration and
its JSON Schema are the same shape. The one thing that does not round-trip is
nominal identity — two structurally-equal `type`s are distinct in Lumen but
identical in JSON Schema (which is structural). So the map is an isomorphism on
structure; identity is the quotient it factors out. On the wire a Resource
carries only `type` (a path), never its Lumen type name.

**Types → JSON Schema.**

| Lumen | JSON Schema |
|---|---|
| a declaration heading `` #### `Name` `` | a named schema (component; `$id` = `Name`) |
| `---: …` on the declaration or member | `"description"` |
| `---jsonschema: { k: v }` | merged as keyword `k` (`format` / `pattern` / …) |
| `type X is string` | `{ "type": "string" }` (+ refinements) |
| `type X is number` | `{ "type": "number" }` |
| `type X = Y` | `{ "$ref": "#/…/Y" }` (transparent alias) |
| `type X { a: T, b?: U }` | `{ "type": "object", "properties": {a, b}, "required": ["a"], "additionalProperties": false }` |
| `b?` (optional field) | omitted from `"required"` |
| `{ ...: any }` | `{ "type": "object", "additionalProperties": true }` |
| `[ T ]` | `{ "type": "array", "items": T }` |
| `"open" \| "closed"` | `{ "enum": ["open", "closed"] }` |
| `A \| B` (type union) | `{ "oneOf": [A, B] }` |
| `= v` (default) | `"default": v` |
| `type X is Y { … }` (refinement) | `{ "allOf": [ {$ref Y}, {narrowing} ] }` — flattened to the narrowed schema by the resolver |
| `union { Tag {f} … }` (closed DU) | `{ "oneOf": [ {tagged arm}, … ], "discriminator": { "propertyName": "<tag>" } }` |
| `union { Ref  Tag {…} }` (mixed) | `oneOf` of the `$ref`'d schema + the tagged arms |
| open union (`Outcome`, `IdentityBasis`) | the same `oneOf`, no closed/unevaluated gate — a reader MUST tolerate an unrecognized arm |
| `ref<T>` | `{ "$ref": "#/…/ResourceRef" }` (`T` erases) |
| `G<A>`, where `G<T>` carries `---extern.jsonschema.name: "{T}G"` | `{ "$ref": "#/…/AG" }`: one named schema per use, the template with `{T}` replaced by `A`'s schema name, and `G`'s schema with `T` replaced by `A` |
| `type X is G<A>`, `G` as above | `G`'s schema with `T` replaced by `A`, named `X`; every other use of `G<A>` refs `X` |
| `G<A>`, where `G` carries no name template | `{ "$ref": "#/…/G" }` (the arguments erase) |
| `pinned<T>` / `unpinned<T>` | `ResourceRef` with `"rev"` required / forbidden (`rev?: null` narrows `Rev`, so `"rev"` can only be absent) |
| `Resource { fields }` | `Resource` with `"body"` = the fields' schema (firewall) |

**Operations → OpenAPI.** An operation carrying `---bdp: { kind: "primitive" }` and
`---openapi: { … }` lowers to one path item + operation:

| `openapi` key | OpenAPI |
|---|---|
| `method` | the HTTP method |
| `pathItem` | the path, named by the parameter it carries (resource / scope / sequence / next / sink / operation) |
| `operationId`, `tags` | `operationId`, `tags` |
| `params { in: query }` | a query parameter (e.g. `?revision=`, `?limit=`) |
| `params { in: header }` | a header parameter (`If-Match`, `Accept`) |
| `request { contentType }` | requestBody media type (`json-patch+json`, `jsonl`) |
| `success { status }` | the 2xx response; body = the op's return type |
| `problem { status: […] }` | each 4xx/5xx response; body = `Problem` (`application/problem+json`) |
| `responses [ … ]` | explicit per-status responses (`call`: 200 / 409) |
| `responseHeaders` | response headers (`Location`) |
| `fn` (pure / safe) | a safe method (GET-shaped); no state change |
| `command` | a mutating method |

Counting the fault surface — read BOTH response forms. Eleven of the twelve primitives declare
their 4xx/5xx rows through `problem { status: [ … ] }`, and `call` alone uses `responses [ … ]`,
because its statuses carry distinct bodies. A counter that reads only the shorthand silently drops
`call`'s 409 — its only >=400 row — and undercounts the surface by one (49 where the answer is 50).
The explicit form is NOT an inconsistency to normalize away: the shorthand asserts "this status
carries a Problem", and `call/409` does not.

So `call/409` is the ONLY >=400 response in this binding whose body is not a Problem: it is
`application/json` + `Reply`, against `application/problem+json` + `Problem` everywhere else. A
conformance case for it asserts a Reply, and the response content type is the discriminator —
machine-checkable, no prose needed. A second non-Problem >=400 response would make this a class
rather than an exception, and should be ruled on rather than assumed Problem-shaped.

**Normative & context → prose / headers.**

- `---requirement: …` — one numbered MUST / SHOULD / MAY line in the generated reference, plus an
  `x-normative` note on the lowered schema/op.
- BDP-* context — lowers to request/reply headers (Appendix B), never to the URL or body: the body
  carries the value, the headers the context.

## Appendix D. The HTTP/BDP binding

BDP is an HTTP protocol; this binding is normative. core.lumen is the home of
all normative material, HTTP included (bdp.md is the overview / transclusion
shell). The route table in §3 and the per-primitive `openapi` annotations
lower to a generated OpenAPI document (`/bdp/openapi`); this appendix states
the parts that span operations — the URL space, discovery, write guards,
read projection, headers, status codes, Problem codes and cross-origin access.

### D.1 The URL space & the action fence

Three parts (see [[core.lumen#PathString]] and the §3 route table):

- **an ID space** — a resource is `/{id}`, `{id}` a free, slash-bearing string.
- **noun roots** — `/sys/*` in-band system RESOURCES (show-addressable beads: `/sys/changes`,
  `/sys/capabilities`, `/sys/aliases/*`); `/bdp/*` the protocol's own fixed routes & artifacts
  (`/bdp/openapi` — static only).
- **the ACTION FENCE `/-/`** — a bare `-` segment separates a resource id (left) from a protocol
  action or projection (right): `/{id}/-/revisions`, `/{opPath}/-/call`,
  `/{stream}/-/enumerate`; at the scope root the left side is empty, so `/-/enumerate`,
  `/-/create`, `/-/export`.

The fence, not a `:verb` suffix, carries actions: an id is a free string, a `:` has URL-reference
scheme ambiguity, and real-world ids already bear colons. PARSE: match the fence on the RAW path
(pre-decode) as the LAST `/-/`; validate the right side against the closed, fence-free action set
(else 404). No id segment may be a bare `-`: a literal hyphen-only segment is percent-encoded
(`%2D`) and a write minting an unencoded one is refused, so `%2D` never forges the fence. Scope bulk
actions `export`/`import` ride the fence too: `GET /-/export`, `POST /-/import`. `/bdp/*` holds
static artifacts only.

MINTED URLS. A cursor ([[core.lumen#Cursor]]) and a sink ([[core.lumen#Sink]]) are absolute URLs
the service mints; `pull` is a `GET` on a cursor and `push` a `POST` on a sink, and there is no
route a client composes for either. A client follows the URL it was handed, changing nothing but
a cursor's `limit` query parameter. The OpenAPI catalog has to write each at some path, so it
writes `pull` at `GET /sys/cursors/{cursor}` and `push` at `POST /sys/sinks/{sink}`, under the
reserved `sys` root where a minted URL cannot collide with a resource id. A service MAY mint
URLs of another form, on another host among them; a client cannot tell the difference and does
not need to.

### D.2 Discovery (the floor)

- `GET /` → `ServiceDescriptor` ([[core.lumen#ServiceDescriptor]]) — a thin signpost:
  `{ version, scope?, base?, links }`. The `links` repeat in a `Link` header (RFC 8288).
- `GET /sys/capabilities` → the scope's live `Capabilities` (a `show` on a bead).
- `GET /bdp/openapi` → the static OpenAPI contract.

The fixed paths ARE load-bearing: a client MAY hardcode `GET /`, `GET /sys/capabilities`,
`GET /bdp/openapi`. Relations are an OPTIONAL convenience mirroring them, in `links` and a `Link`
response header (RFC 8288, body authoritative): `service-desc` → `/bdp/openapi` and `service-meta` →
`/sys/capabilities` are the RFC 8631 registered relations (the OpenAPI location is advertised the
traditional way, `Link: </bdp/openapi>; rel="service-desc"`); `service-doc` → docs; the change log
uses the BDP extension relation `tag:bdp.dev,2026:rel/changes` → `/sys/changes`, the change-log
Stream (never a bare `changes` token). The mandatory floor is `show`, `GET /`, and a readable `/sys/capabilities`.

`GET /` and `GET /sys/capabilities` MUST answer without credentials: a client learns what a scope
is and what it offers before it authenticates. Any other read MAY require authentication. A scope
that must stay private restricts at the network level, not by locking its discovery.

### D.3 Write guards (preconditions — request line, never the body)

A guard says what must be true to proceed; it is request metadata, carried by a header or the query
string, NEVER the payload. So a `put` body is only ever the resource and a `patch` body only ever
the JSON Patch. Four guards:

| guard | meaning | on failure |
|---|---|---|
| `create` | fail-if-exists is create's nature | `identity-taken` (409) |
| `If-Match: "<Rev>"` | revision / OCC guard (put/patch/delete). `<Rev>` in any header is the double-quoted strong entity-tag (RFC 9110 §8.8.3). | stale ⇒ `revision-mismatch` (412) |
| `If-None-Match: *` | create-if-absent (put) | present ⇒ `identity-taken` (409 — one id-taken status, shared with create) |
| `?precondition=<Filter>` | STATE guard (put/patch/delete): the current resource must satisfy the flat-AND [[core.lumen#Filter]] (the same grammar `enumerate`'s `where` uses, projected onto the query string) | fails ⇒ `precondition-failed` (412) |

A `precondition` too large for the URL budget MAY spill to an OPTIONAL, advertised
([[core.lumen#ScopeCapabilities]] `bodyFormSpill`) `query`-tier body-form
(`POST /{id}/-/{put|patch|delete}`, media type `application/vnd.bdp.envelope+json`, body =
[[core.lumen#Envelope]]: `representation` for put — the FULL rep, never a bare body — `patch` for
patch, `precondition?` throughout) — the ONE place a write envelope appears; the
`If-Match`/`If-None-Match` guards keep riding their headers. A scope that does not advertise spill
refuses an over-budget guard with `request-too-large`. Direct `DELETE` has no body and carries its
guard on the request line; an over-budget delete guard MAY still use the advertised POST spill (an
`Envelope` with `precondition` only, no body).

One read guard sits beside them. On an `intrinsic` resource ([[core.lumen#StorageClass]]), a
`show` with `If-None-Match: "<rev>"` answers `304 Not Modified` when the content-derived
validator `rev` is unchanged, and the current representation otherwise. It is how a client
detects a change to a computed resource such as `/sys/capabilities`. A pinned `show` or a
`revisions` read of an Intrinsic faults `400` (`invalid-parameter`).

### D.4 Reads: projection & the POST spillover

`show` `?include=`/`?omit=`/`?expand=` (or the full `?select=`), and `enumerate` `?where=`, `?sort=` + the selector
params, project onto the query string (the selector lowers to the CLI-matching params; the flat-AND
Filter lowers to URL-encoded JSON, or an advertised compact dialect; the `[SortKey]` lowers to
URL-encoded JSON only), giving a projected read its
own cacheable URL. When the query string overruns the URL budget, the read MAY re-send under the
fence as a body-form carrying the read's parameters as one JSON object: where `bodyFormSpill` is
advertised a service answers `POST` (`/-/enumerate`, `/{stream}/-/enumerate`, `/{id}/-/show`) and MAY answer the draft HTTP `QUERY` method. A body-form
read is SAFE and app-idempotent (it mutates nothing); it is not cached by default, so a client
prefers the query-string form when it fits. There is NO advertised URL-byte budget: the limit is
imposed by intermediaries (proxies/CDNs/browsers), not the origin, so a client reacts to
`414`/`431`/`400`-by-length (and MAY spill proactively above a conservative built-in threshold)
regardless of what the origin would accept.

### D.5 Request context (headers — never the URL or body)

| header | carries |
|---|---|
| `BDP-Cause` | a bare cause token |
| `BDP-Provenance` | the caller's provenance part, a closed `CallerProvenance`, as JSON (ASCII, escaped), on `call` and every write |
| `BDP-Metadata` | per-request metadata, as JSON |
| `Idempotency-Key` | opaque client replay key for `create` (iff `CreateCaps.idempotencyKey`) |

Rules: one header per member; each appears at most once; header names use hyphens, never
underscores. The three together have a floor of 4096 bytes a Scope MUST accept; oversize ⇒
`request-too-large`, never truncated. A browser EventStream reader sends no request context —
allowed, since every member is optional.

### D.6 Reply context (response headers)

| header | carries |
|---|---|
| `BDP-Cause` | always present |
| `BDP-Transaction` | present only where the request made exactly one commit |
| `BDP-Metadata` | per-reply metadata |
| `Link` | discovery relations (RFC 8288), mirroring `links` — on `GET /` and, for `service-desc`, advertisable on any response. On a `jsonl` read — a `pull` ([[core.lumen#pull]]) or an `export` cut across requests ([[core.lumen#export]]) — `Link: <cursor>; rel="next"` names the cursor that reads on: the jsonl form of the `Page` body's `next` and the SSE event id (D.7). It is present while the sequence continues and ABSENT on the read that delivers the last value of a finite sequence (on `export`, the chunk that carries `ExportEnd`) |
| `Cache-Control` | `no-store` on every `enumerate` and `pull` answer: each mints cursors for one caller ([[core.lumen#enumerate]]) |
| `ETag` | the resource's `Rev` as a STRONG entity-tag, double-quoted (`ETag: "<Rev>"`), so `If-Match: "<Rev>"` is a conformant ETag check |
| `Content-Location` | the canonical id of the returned representation — on an alias rewrite (it names the target) and on a body-form (POST-tunneled) read/write. A cache keys on the REQUEST target URI, not on this header; an unsafe request invalidates the named URI per RFC 9111 §4.4 |
| `Location` | the new URL on `create` |
| `Vary` | the request headers the representation depends on — at least `transport` and `Accept` on a content-negotiated read — so a shared cache keyed on the request URI never serves one request's representation to another (RFC 9110 §12.5.5) |

The body is the value alone; the context rides in the headers.

### D.7 Content types

| media type | used for |
|---|---|
| `application/json` | a value / one windowed page; a ServiceDescriptor |
| `application/jsonl` | bulk stream (pull / export; the push and import bodies). For the `import` body it is REQUIRED, PRESENT-OR-FAULT as for a direct `patch`: an `import` whose `Content-Type` names another media type, or omits the header, faults `415` |
| `text/event-stream` | live pull (SSE); each event's `id` is a continuation, so a reconnect to the same cursor URL with `Last-Event-ID` resumes just after that event. A finite sequence ends with an event named `end` ([[core.lumen#pull]]) |
| `application/json-patch+json` | the direct `patch` body (RFC 6902). REQUIRED means PRESENT-OR-FAULT: a direct `patch` whose `Content-Type` names another media type, OR OMITS THE HEADER, faults `415`. Absence is not the lenient case — a requirement that bites only when you declare something else can be evaded by declaring nothing, and an omission must never downgrade a guarantee. The guarantee here is that RFC 7396 merge-patch is never silently applied; one mistake gets one fault, so a wrong OR missing media type is `415`. |
| `application/vnd.bdp.envelope+json` | the OPTIONAL body-form spill body ([[core.lumen#Envelope]]): a POST `/{id}/-/{put\|patch\|delete}` carrying an over-budget guard |
| `application/problem+json` | every failing body (RFC 9457 Problem) |

### D.8 Status codes

- **200** — show / put / patch / enumerate / revisions / pull / push / import success; call → outcome success.
- **201** — create success — `Location`: the new URL.

```lumen!
---id: d8-400
```

- **400** — `malformed-request` / `invalid-parameter` / `validation-failed` — a malformed or
  invalid request. Shapes that reach it. A BAD BODY (`malformed-request`): unparseable
  JSON, a patch that is not a JSON-Patch array, a truncated export. AN INVALID PARAMETER
  VALUE (`invalid-parameter`) — INCLUDING A DECLARED OPTION THE SCOPE DOES NOT SUPPORT,
  advertised at no finer granularity: a filter sub-operator (`in` / `glob` / `regex`)
  under an advertised kind, a `select` on a read whose caps carry no `selector`, a per-op
  `filter` with no advertisement, an import `idRoot`. BDP deliberately does not advertise
  support at this sub-capability granularity — a client sends and may be declined rather
  than discovery carrying every sub-option — with ONE exception: a scope MAY list the
  `matches` modes it honours in [[core.lumen#EnumerateCaps]] `matchModes`, and a mode it does
  not list is declined the same way. A missing advertisement does not change
  the fault, only a client's ability to predict it: the option is IN the operation's
  vocabulary and simply unsupported, so it declines `invalid-parameter`, not malformed.
  ("Declared" means the operation's SIGNATURE — the normative source for an input; a
  signature-declared option is subject to this rule even where the op's `openapi`
  annotation omits it, that omission being a declaration divergence the drift check
  catches, not a behaviour exemption.)
  A VALIDATION FAILURE (`validation-failed`): a well-formed body whose values violate a
  declared constraint or a limit of the scope itself, such as a number it cannot store
  exactly, and not an identity conflict (`409`). Or A WRITE GUARD THE OPERATION DOES
  NOT DEFINE (`malformed-request`) — `If-None-Match: *` on `patch` or `delete`, whose
  [[core.lumen#PatchCaps]] and [[core.lumen#DeleteCaps]] carry no `ifAbsent` field at all
  (only [[core.lumen#PutCaps]] does): an out-of-vocabulary guard is not an advertised
  option carrying a bad value, it is an input the operation does not have. The line is
  drawn by VOCABULARY, not by whether a caps field advertises the option: an input IN the
  operation's vocabulary — advertised `false`, OR unsupported with no advertisement at that
  granularity — is a decline it can state (`invalid-parameter`, or `validation-failed` for
  a constraint breach); only an input OUTSIDE the vocabulary is `malformed-request`.

```lumen!
---id: d8-422-membership
```

*(400, continued.)* A request exceeding an advertised capability bound (`limit-exceeded` — a batch over
`maxBatch`, fixed by shrinking) ALSO resolves here. `malformed-request`,
`invalid-parameter`, `validation-failed` and `limit-exceeded` all resolve here.

```lumen!
---id: d8-409
```

- **409** — call → a declared failure (ruled); any id collision — `create` fail-if-exists OR
  `put` + `If-None-Match: *` (`identity-taken`); also some Problems
- **412** — a failed guard on put / patch / delete — a stale `If-Match` (`revision-mismatch`)
  or a `precondition` the resource does not satisfy (`precondition-failed`). A
  present `If-None-Match: *` collision is NOT 412: it is `identity-taken` (409).
- **413** — CLIENT-REACTIVE, never origin-declared (`request-too-large`): a request refused as too
  large. NO operation declares it — ruling D undeclared it from `put`/`patch`/`delete` —
  because the threshold it would fire at is advertised nowhere. The URL-guard budget is
  undeclared, and D.5 declares no advertised request-context max — only a 4096-byte floor
  a Scope MUST ACCEPT. A client handles this
  reactively; no portable conformance case can construct the boundary.
- **414** — CLIENT-REACTIVE, never origin-declared: the read's query string exceeds the URL budget —
  retry as a body-form POST. NO operation declares it — ruling D undeclared it from
  `show`/`enumerate`/`revisions`/`export` — because the limit is imposed by intermediaries
  (proxies/CDNs/browsers), not the origin, so the origin is not the conformance point and
  cannot be made to emit one at any length; intermediaries may instead surface it as `431`
  or a length-related `400`.

```lumen!
---id: d8-415
```

- **415** — `unsupported-media-type` — a direct `patch` body whose media type is not
  `application/json-patch+json`, or that omits `Content-Type` (a body-form patch under
  `application/vnd.bdp.envelope+json` is exempt); an `import` body whose media type is not
  `application/jsonl`, or that omits `Content-Type`
- **404** — `resource-not-found` — `show` of an absent resource; `enumerate` of an id that names no Stream; `pull` or `push` on a URL that names no cursor or sink the service minted; an unknown action to the right of the `/-/` fence

```lumen!
---id: d8-405
```

- **405** — `capability-not-supported` — patch where a Scope offers no patch, or any
  un-offered primitive (an un-offered primitive is declined here, never 501)
- **410** — `resource-erased` — `show` of an erased resource; a `push` to a sink that has
  expired, or a new item pushed to one that is closed or aborted; `cursor-expired` — a `pull` of a
  cursor the service no longer honours (below a Stream's retention floor, or past the life it
  gave a finite read's cursor), or an `enumerate` whose `from` is below the retention floor
- **401** — `unauthenticated` — a request without valid authentication where the scope requires it.
  CROSS-CUTTING: any operation may answer it, so it is stated here once rather than in each
  operation's `problem` set; `WWW-Authenticate` MAY name the scheme.
- **403** — `forbidden` — an authenticated principal not permitted the operation on the target.
  CROSS-CUTTING: any operation may answer it; stated here once, not declared per-op.
  A scope with NO authentication model emits neither 401 nor 403: declaring these binds only
  scopes that authenticate, so a binding with no auth model producing neither is conformant,
  not deficient. (They are declared-but-unemittable for such a scope — the benign mirror of
  the emitted-but-undeclared orphans this reconciliation closes.)
- **429** — `rate-limited` — the client exceeded an allowed request rate; the `retry` member MAY carry
  when to try again. CROSS-CUTTING: any operation may answer it; stated here once, not per-op.
- **4xx** — the declared fault surface: each 4xx row above is a conformance point an operation may be
  required to emit. The body is the Problem, carried at the Problem's own status.
- **5xx** — OFF-SURFACE — not declared per-op and not a conformance point. A scope MAY answer any
  operation with a 5xx, and the origin is often not even the producer: the HTTP server
  framework beneath the binding (a panic, a timeout) or an intermediary (proxy, load
  balancer, CDN → 502/503/504) can emit one the binding never chose. So, as ruling D reasons
  for 414, no portable conformance case can require or forbid a 5xx — the origin is not the
  conformance point for it. The body is a Problem BY CONVENTION when the origin emits it (it
  MAY carry a `code` and a `retry` member) and MAY be absent when an intermediary does; a
  client MUST treat any 5xx as a generic, possibly-retryable transport/server failure, NEVER
  a protocol outcome to branch on. A 5xx answered by something other than the service (a proxy,
  gateway or load balancer) need not be a Core `Problem`, and a client MUST NOT treat a schema
  mismatch on a 5xx as a protocol fault.
- **503** — `temporarily-unavailable` — the service is up but declining; retry later. It is the
  shape for a deliberate backpressure signal, and a registered D.9 code, so a 503 the service
  emits validates as a Core `Problem`. It stays off-surface like the rest of the 5xx band: not
  declared per-op and not a conformance point.

### D.9 Problem codes (BDP extension member `code`; stable `type` URIs)

`code`/`retry` are BDP extension members, not RFC 9457 core; each code has a stable
problem-type URI `tag:bdp.dev,2026:problem/<code>` carried in the Problem `type` member.
The Core register is the eighteen codes of [[core.lumen#ProblemCode]] — Appendix D.9 AS A
TYPE, lowered to a JSON `enum`. A consumer derives the register from that schema rather than
from any prose catalogue; the set is not transcribed here, so there is no second copy to drift.
(Three more codes are NOT Core codes and NOT in `ProblemCode`: the call-dispatch codes
`callable-not-found` and `callable-unavailable`, and the
Types code `type-not-installed`, which belong to the `call` and Types extensions. Those
extensions are NOT YET WRITTEN, so these three are currently registered NOWHERE — a Core+extensions scope
MAY emit them, and each gains a declared home when
its extension lands its own `ProblemCode`. Until then they are deliberately unregistered, by design,
not promised to extensions that exist.)

### D.10 Cross-origin browser clients (CORS)

A browser script on another origin reaches a scope only through CORS (the Fetch standard), and a
scope that gets it partly right fails ONLY in browsers: every server-side client still works. This
section binds a scope that intends to serve such clients. A scope that does not is unaffected, and
which origins a scope admits is its own policy, not Core's.

**The preflight.** A CORS preflight (`OPTIONS` carrying `Access-Control-Request-Method`) is not a
BDP operation: it binds to no primitive, is in no operation's `problem` set, and is no operation's
conformance point. Such a scope MUST answer it BEFORE authentication and authorization — a preflight
carries no credentials by construction, so a scope that gates it refuses every cross-origin browser
client — and MUST compute the answer from the ROUTE TABLE alone (the methods and headers this
binding defines for a URL of that shape; D.1 and §3), NEVER from the state of the resource addressed
or from what the eventual caller is permitted. A preflight that answered differently for a present
and an absent resource, or a visible and a hidden one, would disclose existence to an unauthenticated
origin — which the authorization view forbids even to an authenticated caller (§4, guarantee 13). So
`Access-Control-Allow-Methods` MAY name a method the real request is then refused: a preflight is
not a permission oracle, and a client MUST NOT read it as one.

**Request headers the scope allows.** `Access-Control-Allow-Headers` MUST admit every request header
this binding defines that a browser will not send cross-origin unasked:

| header | why |
|---|---|
| `BDP-Cause`, `BDP-Provenance`, `BDP-Metadata` | the request context (D.5) |
| `Idempotency-Key` | the `create` replay key (D.5), where the scope offers it |
| `If-Match`, `If-None-Match` | the write guards (D.3) |
| `Content-Type` | no BDP request media type is CORS-safelisted (D.7); without it a direct `patch`, which is present-or-fault on its media type, cannot be sent at all |
| `Accept` | content negotiation on a read (D.7); safelisted only within the Fetch standard's limits on its value |

Where the scope authenticates by a request header, it admits that header as well (`Authorization`
for an HTTP authentication scheme). Core names no authentication scheme, so it names no such header.

**Response headers the scope exposes.** A script can read only the CORS-safelisted response headers
unless the scope names more, so `Access-Control-Expose-Headers` MUST name the reply context (D.6):
`ETag`, `BDP-Cause`, `BDP-Transaction`, `BDP-Metadata`, `Link`, `Content-Location` and
`Location`. These are load-bearing for a script, not decoration: without `ETag` a browser client
cannot make a revision-guarded write (it never learns the `Rev` to send in `If-Match`), and without
`Link` it cannot read on from a `jsonl` window or a chunked `export`. `Vary` is left out — caches read it, scripts do
not. `WWW-Authenticate` SHOULD be exposed, and MUST be where the `401` challenge is the only way a
client learns the scope's authentication scheme: the Problem body carries `unauthenticated` but never
the scheme (D.8).

**Caching.** A response whose `Access-Control-Allow-Origin` echoes the request's `Origin` depends on
that request header, so it names `Origin` in `Vary`. That is the existing `Vary` obligation
([[core.lumen#Transport]]) applied, not a new one; a scope that answers
`Access-Control-Allow-Origin: *` to every request does not vary by `Origin`.

**Before credentials.** The discovery floor (D.2) answers without credentials, so a browser client
on another origin can learn the scope's version, capabilities and contract before it authenticates.
How a browser `EventSource` authenticates a live `pull` across origins (it can set no request header)
is not Core's: the authentication guidance covers it (`specs/guidance/authentication.md`).
