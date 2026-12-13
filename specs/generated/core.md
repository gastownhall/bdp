# Overview

This single Lumen source is the Core spec. The toolchain projects it deterministically to the JSON Schema bundle and the OpenAPI catalog (both shipped as part of this specification), plus the generated Markdown reference, Go interfaces, and the canonical CLI. The Markdown under specs/generated/ is generated from this file, never hand-written.

Source of record: gastownhall/bdp @ main. Owner: the spec owner (Lumen + BDP). Version: 0.2.3 — see specs/src/CHANGELOG.md. Pre-1.0 draft; the changelog marks what moved so an implementer tracking the spec in parallel can diff against it.

## What BDP is

BDP is a refinement of HTTP (RFC 2616) and REST. The declarations below are a convenient surface syntax that lowers deterministically to JSON Schema and OpenAPI. A BDP service is a REST service; the forms here add, as OPTIONAL convention over REST:

- **provenance** — who changed a resource, how, and when.
- **revision history** — every resource is versioned; prior revisions are addressable.
- **streaming** — one convention for reading a sequence: the three pull forms (windowed · bulk · live) over a single cursor.
- **export & change notification** — one representation serves both the bulk backup (export) and the live changefeed.
- **an overlay system** — types, operations, and channels described as resources, so any BDP implementation can distribute them.
- **a collection** — a standard library of useful types, operations, and channels (a separate spec, layered on core).

This specification defines a small number of **primitives**: the specific uses of HTTP methods (`GET`, `POST` and the others) that give uniform access to BDP's abstractions. The set is deliberately small, so the surface every implementation must agree on stays small. For extensibility, one primitive, `call`, invokes **operations**: new behaviour can be implemented, exposed and discovered without the core protocol moving.

## §0. Design decisions (current — the newer ruling wins)

Recorded as decisions so the design does not read as drift. These reflect the model closed 2026-11-16; where an older dated ruling conflicts, this list wins (the archaeology lives in git history).

1. nominal types on the Lumen surface. Every named shape is a `type` with identity — the protocol is a vocabulary of named concepts, not structural shorthand. (`schema` — transparent, structural — is for app modeling, not this spec.) on the wire a Resource still carries only `type` (a path); identity is a source-language concern, erased on the wire.
2. one reference world. `ref<T>` (a typed, phantom `ResourceId`) is the only way one resource names another; the pin lives in `rev`. `AbsoluteUri` survives only for non-ref URIs (a Problem `type`, a Principal `id`).
3. `ref<T>` is by-reference; `T` itself is by-value — the representation a read returns. `show` turns a `ref<T>` into a `T`.
4. The type path (`type.id`) is NOT stored — it is the single-`is` refinement path (`type Task is Issue` ⇒ "issue/task"). Single inheritance is what makes the path a unique tree.
5. A `Resource { fields }` refinement puts the subtype's fields into `body` — the firewall is the default: `Resource { fields } ≡ Resource<XBody>`. A "bead" is just a resource whose body consists of schematized properties that are specified by the type and authority; content is a Resource with a media-type `type` and a raw `body`.
6. `union` is for closed value-level sum types only; type hierarchies are open single-`is` refinement.
7. Dispatch is implicit — a request routes to its target resource (a bead takes CRUD, an Operation takes `call`, a Channel takes `pull`/`push`). No dispatch table.
8. error model. A data primitive returns its success value directly and faults with a Problem (an HTTP status). `Result<T,E>` / `Outcome<T,E>` are `call`'s alone — the declared success/failure of a user Operation. Writes return a pinned ref; reads return a resource; `delete` returns the tombstone Rev.
9. The primitives are a subset a service may offer, with `show` and discovery the mandatory floor; discovery advertises which others, and how each behaves. Built-in data primitives are NOT Operations.
10. `committedAt` and `inception` are server-supplied on write, never request input; a Request's `provenance` is the caller's part only.

open / parked (not in this file): the scheduler (deadline, timeout, graceful cancel + compensation), and asynchronous invocation with it; the `/sys/` scheme beyond `/sys/changes`; capability discovery; full filter / query / search / count / graph (corelib capabilities, advertised, not base); Transfer; the `canceled` HTTP status; the deferred types pass (BeadSchema ⇄ TypeRef); scope relocation — identity across a scope's move to a new URL (#62).

# 1. Resources

A BDP scope manages versioned resources. A resource has an identity, a type, and a body; you name one with `ref<T>` and fetch it as a `T`. This section builds that vocabulary bottom-up: the id decoder ring (scope) and version tokens, identity, the reference/representation pair (and `show`), revision pinning, the universal Resource shape, the authority/type pair, then metadata and provenance.

## 1.1 Identity — Scopes, Revision Tokens, and Ids

Read this first. Every resource is named by an id, and `scope` is the decoder ring that says how to read that id. The revision tokens and the assembled ResourceId follow from it.

<a id="BdpScope"></a>

### `BdpScope`

The URL of a BDP scope (a store).

```lumen
type BdpScope is AbsoluteUri
```

The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`. The one place the three readings are defined; everything that carries an id is read through this.

<a id="Scope"></a>

### `Scope`

The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.

> **Normative.** A Scope is exactly one of — • `null` (equivalently, absent on the wire): the local BDP scope — `id` is a local name in the store you are talking to. • a BdpScope URL: another BDP store — `id` is relative to that URL (the wire URL is the scope URL ⊕ id). • the literal `"uri"`: NOT a BDP scope — `id` is itself an absolute URI, resolved by its scheme.

```lumen
type Scope is
    null
  | BdpScope
  | "uri"
```

| Alternative | Description |
|---|---|
| `null` |  |
| `BdpScope` | The URL of a BDP scope (a store). |
| `"uri"` |  |

<a id="Rev"></a>

### `Rev`

A resource-version token — opaque by definition; compared for exact equality only, never inspected.

> **Normative.** A `Rev` is opaque: compared for equality only, never parsed or inspected.

> **Normative.** The revision changes exactly when the resource's state changes; a write that would leave the state unchanged mints no new revision (and produces no event).

> **Normative.** A write leaves the state unchanged when the resource's representation (`type`, `authority`, `body`, `metadata`) is EQUAL AS A JSON VALUE to its current one: object members are compared without regard to order, insignificant whitespace is ignored, numbers are compared by numeric value, and strings by their characters. Service-set envelope members and `computed`/`readonly` members are left out of the comparison, as `put`'s closed input ignores them ([put](#put)). Stored bytes never decide it: a re-serialization changes no state, so it mints no revision and produces no event.

```lumen
type Rev is string
```

```
The wire body of a bare-`Rev` return (a `-> Rev` callable such as `removeDependency`) — a minimal self-describing object `{ "rev": <Rev> }`, never a raw JSON string; the `ETag` header mirrors it. `delete` does NOT use this shape: it returns the richer [[core.lumen#DeleteResult]], a superset of `{ rev }`, because a delete may retire more than its target (a cascade) and a `dryRun` delete mints no `rev` at all.
```

<a id="RevResult"></a>

### `RevResult`

The wire body of a bare-`Rev` return (a `-> Rev` callable such as `removeDependency`).

```lumen
type RevResult {
  rev: Rev
}
```

| Member | Type | Description |
|---|---|---|
| `rev` | `Rev` | The minted revision. |

```
The wire body of [[core.lumen#delete]] — a SUPERSET of [[core.lumen#RevResult]]. It carries the target's tombstone `rev` AND reports any cascade, so a client written to `{ rev }` still finds `rev` on an ordinary delete. `rev` is the minted tombstone and the `ETag` header mirrors it; it is ABSENT under `dryRun`, which mints nothing. `cascaded` lists the `cascade`-typed structural dependents the delete reaped (transitively), or — under `dryRun` — would reap; it is empty when the delete touched only its target.
```

<a id="DeleteResult"></a>

### `DeleteResult`

The wire body of [delete](#delete) — a SUPERSET of [RevResult](#RevResult).

```lumen
type DeleteResult {
  rev?:      Rev,
  cascaded:  [ ref<any> ],
  dryRun:    bool
}
```

| Member | Type | Description |
|---|---|---|
| `rev?` | `Rev` | The target's tombstone `Rev` — minted now, or the existing one on an idempotent re-delete. |
| `cascaded` | `[ ref<any> ]` | The `cascade`-typed structural dependents reaped (transitively) because the target was retired under `cascade`. |
| `dryRun` | `bool` | Echoes the request. |

- `rev` — The target's tombstone `Rev` — minted now, or the existing one on an idempotent re-delete. ABSENT under `dryRun` (nothing is minted).
- `cascaded` — The `cascade`-typed structural dependents reaped (transitively) because the target was retired under `cascade`; under `dryRun`, what WOULD be reaped. Empty when none. A `dangle`-typed reference is never here — it tolerates the tombstone and is left to resolve to it.
- `dryRun` — Echoes the request. `true` ⇒ nothing was committed; `rev` is absent and `cascaded` is the projection of what a real delete would retire.

<a id="Digest"></a>

### `Digest`

A content-addressed rev (sha256 / commit) — a Rev that is a digest.

> **Normative.** `Digest is Rev`, so a digest satisfies any `rev: Rev`; there is no Rev-vs-Digest split on the wire.

```lumen
type Digest is Rev
```

The identity of a resource — a scope, an id within it, and an optional revision. The wire URL is the projection (scope URL ⊕ id).

<a id="ResourceId"></a>

### `ResourceId`

The identity of a resource — a scope, an id within it, and an optional revision.

```lumen
type ResourceId {
  scope?: Scope
  id:     string
  rev?:   Rev
}
```

| Member | Type | Description |
|---|---|---|
| `scope?` | `Scope` | How to read the `id` — see [Scope](#Scope), the decoder ring. Absent on the wire ≡ the `null` arm (local). |
| `id` | `string` | The id, relative to `scope` (or the absolute URI when `scope` is `"uri"`). |
| `rev?` | `Rev` | The specific revision; absent ⇒ the current one. |

## 1.2 References & representations — ref<T>, rep<T>, and `show`

You name a resource with a `ref<T>` and read it into a `rep<T>`, its representation (the envelope around a `body: T`, §1.4).

The `show` primitive is an HTTP `GET` that retrieves the representation (`rep<T>`) of the resource a `ref<T>` names, as of one point in time.

The `T` in `ref<T>` and `rep<T>` is the type of the resource's `body`: `ref<Issue>` names a resource whose `body` is an `Issue`.

<a id="ResourceRef"></a>

### `ResourceRef`

A reference to a resource is just its id.

```lumen
type ResourceRef is ResourceId
```

A typed (phantom) reference — the by-reference form. `T` is the referenced resource's BODY type; it is checker-only and erases on the wire (a `ref` is a `ResourceId`).

<a id="ref"></a>

### `ref`

A typed (phantom) reference — the by-reference form.

```lumen
type ref<T> is ResourceRef
```

The `show` primitive is built on HTTP `GET`. It returns a structured JSON value, the representation, which carries the resource's provenance and metadata beside its body. It also defines how a read:

- includes or omits specific properties, and
- expands the references a body holds.

Safe point read — resolve a `ref<T>` to the current representation `rep<T>`, or a pinned revision when the ref pins `rev` (or `?revision=`). An optional `selector` projects the result (which gets its own cacheable identity). Faults 404/410 when absent or erased.

<a id="show"></a>

### `show`

Safe point read — resolve a `ref<T>` to the current representation `rep<T>`.

> **Normative.** `show` is safe and has no declared failure — it returns a `rep<T>` (the by-value representation of the referenced resource) or faults with a Problem. A `selector`-projected read is a partial representation, cacheable under its own query-string identity.

> **Normative.** A resource outside the caller's authorization view is reported exactly as a missing one by every operation that RESOLVES an existing resource — the reads (`show`/`enumerate`/`revisions`/`pull`) and the targeted mutates (`patch`/`delete`) — identical status, on every operation and every stream; a service never reveals that a hidden resource exists, including through an error only a hidden resource could cause. An identity-ASSERTING write follows its own identity rules instead: `create` and a creating `put` ([create](#create)/[put](#put)) neither read back nor overwrite a hidden resource's representation, and `create` at an occupied identity faults `identity-taken` (409) without disclosing whether the occupant is visible or hidden — the same status a visible occupant yields. (A `reusable` retired id is createable again, [IdModel](#IdModel); a tombstone is a retired revision, not an authorization-hidden resource.)

> **Normative.** A pinned read — `?revision=` (or a ref that pins `rev`) — is meaningful only where the scope is `versioned` ([RevisionModel](#RevisionModel)). On an `unversioned` scope, which mints no revisions so `rev` is absent everywhere, `?revision=` is a declared input the scope cannot honor: it faults `400` (`invalid-parameter`). The scope MUST NOT silently serve the current representation as if it were the requested revision — a declared read parameter it cannot satisfy is DECLINED, never ignored.

> **Normative.** A `selector` on a scope advertising [ShowCaps](#ShowCaps) `selector: false` faults `400` (`invalid-parameter`); it is never ignored.

> **Normative.** That refusal does not depend on the resource: a `selector` on such a scope faults `400` (`invalid-parameter`) for an id that does not exist exactly as for one that does, and takes precedence over `404`. Whether a request is acceptable is decided before the lookup, so the response reveals nothing about what is stored.

```lumen
fn show<T>(
    resource:  ref<T>,
    selector?: selector
  ) -> rep<T>
```

| Parameter | Type | Description |
|---|---|---|
| `resource` | `ref<T>` | The reference to resolve — current revision, or the pinned one when `rev` is set (or `?revision=`). |
| `selector?` | `selector` | Optional projection; a projected read gets its own cacheable identity. |

**Returns** `rep<T>`

## 1.3 Revision pinning — pinned<T> / unpinned<T>

Every resource is versioned; a reference either pins one exact revision or floats to the current one.

<a id="pinned"></a>

### `pinned`

A reference pinned to one exact revision (`rev` present).

> **Normative.** A pin is a local Rev or an external Digest; since `Digest is Rev`, both satisfy `rev: Rev`.

```lumen
type pinned<T>   is ref<T> { rev: Rev }
```

<a id="unpinned"></a>

### `unpinned`

An unpinned reference (`rev` absent) — floats to the current revision.

> **Normative.** An unpinned reference carries NO `rev`: it is a `ref<T>` with `rev` absent, so it resolves to the current revision. `rev` is STRUCTURALLY FORBIDDEN: the optional `rev?: null` narrows the base string-valued `Rev`, and no value satisfies both, so `rev` can only be absent. `rev: null` is refused too, never read as absent. A `rev` where an unpinned reference is expected faults `400` (`invalid-parameter`): it is declined, never ignored.

> **Normative.** The unpinned positions are `pull`'s and `push`'s `channel`, the `resource` of `put`, `patch`, `delete` and `revisions`, and the stdlib `deleteMany`'s `refs`. Over HTTP the core primitives take the resource from the path, which cannot carry a `rev`, so the refusal reaches only a reference sent in a body: through `call`, the CLI, or `deleteMany`'s `refs`.

```lumen
type unpinned<T> is ref<T> { rev?: null }
```

## 1.4 The representation — rep<T> — and the type markers

```
A resource splits cleanly in two: a uniform protocol ENVELOPE and a typed BODY.
`rep<T>` is the on-wire REPRESENTATION — the envelope around a `body: T`. A
domain type (`Issue`, `Channel`, `rel<…>`) is written as a plain record — the
body ALONE — and the envelope is applied by `rep<T>` at the point of use:
    type Issue is Bead { title: string, status: string }   // Issue IS the body
    show(ref<Issue>) -> rep<Issue>                           // { id, …, body: Issue }
There is no firewall rule and no envelope-field magic: the fields a type writes
ARE its body, and nothing nests them — `rep<T>` does, explicitly, once. So the
wire is root-addressed with no remapping: a selector / filter / patch names
`/body/status`, `/type`, `/metadata/…` literally. The CLI MAY sugar the `/body`
prefix away; the wire does not.
```

The representation of a versioned resource — the protocol envelope around a typed `body: T`. The by-value form a read returns; `ref<T>` is the by-reference form. `Resource` is `rep<any>`, an untyped representation.

<a id="rep"></a>

### `rep`

The representation of a versioned resource — the protocol envelope around a typed `body: T`.

> **Normative.** The envelope members are fixed and closed — a domain type contributes only `body`, never a new envelope member. `id`, `type` and `body` are always present; the rest is optional. On a representation `id.rev` is the resolved revision; a reference floats to the current revision when its `rev` is absent.

> **Normative.** At most one access mode applies. `computed` ⇒ derived and revision-transparent (never authored, never advances the revision, hash-excluded, surfaces read-only). `readonly` ⇒ set by the service, never a writer. All absent ⇒ an ordinary authored property. A NON-SETTABLE member — a body property marked `computed`/`readonly`, OR a SERVICE-SET envelope member (`createdAt`, `provenance`, `retired`, `storageClass`), each set by the service and never by a writer — supplied on `put` is IGNORED, never faulted, so a `show` → `put` round-trip of a whole representation is safe; supplied on `create` it is refused `400` (`invalid-parameter`), because `create` is a closed input and a writer MUST NOT forge such a value at birth. `id` joins this set — ignored on `put` (the URL is authoritative) and refused on `create` as a bare representation member — because the caller-proposed identity is carried instead by `create`'s `requestedId` ([RequestedId](#RequestedId)), the one proposal channel. Refusing a bare `id` on `create` therefore does NOT break `clientProposedId` ([CreateCaps](#CreateCaps)): a client proposes through `requestedId`, not by forging an `id` into the representation.

> **Normative.** ROUND-TRIP FIDELITY. Core does not interpret `body` or `metadata`, but a scope that stores and returns a `body` or `metadata` value MUST NOT ALTER it: a `show` → `put`/`create` of a representation returns the same `body` and `metadata` values it was given, preserving a scalar exactly (an integer's exact magnitude, a string's exact text). A scope that cannot preserve a value exactly MUST refuse the write `400` (`validation-failed`) rather than silently round or re-encode it — e.g. a store that parses body numbers as IEEE-754 doubles refuses an integer beyond its exact range instead of truncating it. Core adds no numeric interpretation or bound of its own; an ADVERTISED exact numeric bound (so a client learns the limit without failing) defers to 0.2.4 ([integer](#integer); #611).

> **Normative.** A TOMBSTONE — the final revision [delete](#delete) mints — carries `retired: true` and a `null` body, so it is an untyped [Resource](#Resource) (`rep<any>`), never a typed representation. It is a real, pinnable revision: it appears in [revisions](#revisions) (which yields `Resource`) and resolves through a pinned reference. A live revision has `retired` absent or false and a non-null body. An UNPINNED read of a retired resource faults `410 Gone`; the tombstone is still reachable by pinning its `rev`, so retirement is observable, not merely an error. `retired` is SERVICE-SET — minted only by `delete`, refused on `create` and ignored on `put`, and read-only to `patch` ([patch](#patch)); a write can neither forge nor clear a tombstone. A pinned `show<T>` of a tombstone revision therefore yields the untyped tombstone `rep<any>` (`body: null`), NOT a `rep<T>`; `show`'s effective return is `rep<T>` OR a tombstone `rep<any>`, and a typed client checks `retired` before relying on `body: T`.

```lumen
type rep<T> {
  id:            ResourceId
  authority?:    Authority
  type:          PathString
  body:          T
  metadata?:     Metadata
  provenance?:   Provenance
  createdAt?:    Timestamp
  storageClass?: StorageClass
  retired?:      bool
}
```

| Member | Type | Description |
|---|---|---|
| `id` | `ResourceId` | The resource's identity (scope + id); on a representation `rev` is the resolved revision. |
| `authority?` | `Authority` | The authoritative body that defines `type` — a bead's defining document, or a registry like IANA for content. |
| `type` | `PathString` | The type path, resolved within `authority`'s namespace. |
| `body` | `T` | The typed body — the domain payload. |
| `metadata?` | `Metadata` | Opaque per-resource sidecar the protocol does not interpret. |
| `provenance?` | `Provenance` | Who caused this revision, how its period began, and when. |
| `createdAt?` | `Timestamp` | The resource's birth time, denormalized onto every revision. |
| `storageClass?` | `StorageClass` | How the resource is kept — durable, ephemeral, or intrinsic. |
| `retired?` | `bool` | True on a tombstone — the final, retired revision ([delete](#delete)); its `body` is `null`. |

- `id` — The resource's identity (scope + id); on a representation `rev` is the resolved revision, on a reference the optional pin.
- `authority` — The authoritative body that defines `type` — a bead's defining document, or a registry like IANA for content. Absent ⇒ ad-hoc / duck-typed.
- `body` — The typed body — the domain payload. `any` for an untyped `Resource`; a record for a bead; raw bytes/text for a content resource.
- `retired` — True on a tombstone — the final, retired revision ([delete](#delete)); its `body` is `null`. Absent or false on a live revision.

> **Todo** — restore the earlier notation for `Resource` and `Bead` that needs no special > cases. A notational change only: nothing on the wire moves.

<a id="Resource"></a>

### `Resource`

An untyped representation — `rep<any>`. Used where the body type is unknown or open (a mixed listing, a generic read).

```lumen
type Resource is rep<any>
```

A possibly-projected representation — the read envelope whose payload MAY be omitted by a `selector`. A projection ([selector](#selector)) never drops `id` or `type`, so those are unconditional; `body` and every other envelope member MAY be absent. An UNPROJECTED read carries the full `body` (and is a [rep](#rep) / [Resource](#Resource), which validates as a `ProjectedResource`); an ids-only or metadata-only projection — expressly contemplated by [revisions](#revisions) — omits `body`. Projection-capable reads (`show` under a `selector`, and the items of projected `enumerate` / `revisions`) declare THIS shape, so a valid projected response is in-schema.

<a id="ProjectedResource"></a>

### `ProjectedResource`

A possibly-projected representation — the read envelope whose payload MAY be omitted by a `selector`.

> **Normative.** `id` and `type` are present on every `ProjectedResource`; a `selector` never drops them. Any other member, `body` included, MAY be absent because a projection omitted it — its absence here does NOT mean the resource lacks it. One level inward: a kept STRUCTURED member MAY itself be PARTIAL — a `selector` that keeps only a nested path (e.g. `include=/provenance/committedAt`) yields that member PRESENT but carrying only the kept sub-members, so a `ProjectedResource` asserts no structured member's full required-set; present sub-members keep their declared types, and the relaxation applies RECURSIVELY (through nested records and arrays of records). A read with no `selector` returns the full representation ([rep](#rep)), so `body` is then present and every kept member is complete.

```lumen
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

| Member | Type | Description |
|---|---|---|
| `id` | `ResourceId` | The resource's identity — never dropped by a projection. |
| `authority?` | `Authority` | The authoritative body that defines `type`; absent ⇒ ad-hoc / duck-typed, or omitted by projection. |
| `type` | `PathString` | The type path — never dropped by a projection. |
| `body?` | `any` | The typed body — present on an unprojected read; MAY be omitted by a projection. |
| `metadata?` | `Metadata` | Opaque per-resource sidecar; MAY be omitted by a projection. |
| `provenance?` | `Provenance` | Who caused this revision; MAY be omitted by a projection. |
| `createdAt?` | `Timestamp` | The resource's birth time; MAY be omitted by a projection. |
| `storageClass?` | `StorageClass` | How the resource is kept; MAY be omitted by a projection. |
| `retired?` | `bool` | True on a tombstone; MAY be omitted by a projection. |

A bead is a resource whose body is nominally typed: its type defines the body's schematized properties, and BDP reads, filters and updates those properties one at a time, the same way for every bead. `Bead` is the type of that body, not of the resource: a body type tagged `is Bead` is such a type, and its body is a JSON record authored under an authoritative body. So `type Issue is Bead` declares an issue's body, and `ref<Issue>` names the resource that holds one. `Bead` adds no members of its own; it lets a signature demand a bead (`ref<Bead>`), and it carries the rule that a bead body is a record under such an authority. It is the implicit ROOT of a bead's type path and contributes NO path segment: `type Issue is Bead` ⇒ type `"issue"`.

<a id="Bead"></a>

### `Bead`

A bead body — a nominally typed JSON record under an authoritative body, read and updated property by property.

```lumen
type Bead {}
```

A vacuous type marker — a body type tagged `is Content` is a registry-named (media-type) resource with an opaque body (bytes / text). The complement of `Bead`; a root marker, no path segment.

<a id="Content"></a>

### `Content`

A vacuous type marker: a body type tagged `is Content` is a media-type resource with an opaque body.

```lumen
type Content {}
```

## 1.5 Types on a resource — the (authority, type) pair

A resource's type is a path, fully qualified by the authority that names it.

<a id="PathString"></a>

### `PathString`

A slash-delimited path — `"issue/task"` (a bead type) or `"text/plain"` (a content media type).

> **Normative.** Two first path segments are reserved — `bdp` (the protocol's own fixed routes and artifacts, e.g. `/bdp/openapi`) and `sys` (in-band system resources, e.g. `/sys/changes`). Under `sys`, the `/sys/packages/<binding>/<name…>` subtree is where INSTALLED packages are mounted: each installed package binds under a locally-unique, rebindable binding segment, so an installed member's path-from-root address is `/sys/packages/<binding>/<memberName>` ([PackageMember](#PackageMember)) — the installed surface a service enumerates by reflection. It does not constrain where a non-installed (stored or transient) operation is addressed.

> **Normative.** WRITES UNDER A RESERVED ROOT ARE REFUSED BY DEFAULT. A `create`, `put`, `patch` or `delete` whose id lies under a reserved first segment (`sys`, `bdp`) is refused `invalid-parameter` (400) unless the resource that owns that path SANCTIONS the verb there; a `create` whose `requestedId` (either arm) lies under a reserved root is covered by the same rule. Core sanctions exactly one family — the alias writes at `sys/aliases/{name}`, and only while the scope advertises `aliases` ([Alias](#Alias)); on a scope that does not, a write under `sys/aliases/` is refused like any other. Nothing under `/sys/packages/` is sanctioned — Core defines no write that installs a package. `import` applies records as writes, so the rule holds PER RECORD: a record whose id lies under a reserved root that nothing sanctions — an alias record offered to a scope that does not advertise `aliases` — is rejected as `Conflicted` and the load continues ([import](#import)); the names are not restored there. Reads are unaffected, and `call`, `pull` and `push` are not resource writes — each follows its own declaration.

> **Normative.** A bare `-` segment is reserved everywhere as the ACTION FENCE: in any path the segment `-` separates a (possibly slash-bearing) resource id on its left from a protocol action or projection on its right (`/{id}/-/revisions`, `/-/enumerate`). The fence is matched on the RAW path, before percent-decoding, and is the LAST `/-/` in the path; the segment(s) to its right are validated against the closed, fence-free set of protocol actions (a right side that is not a known action faults `404`). No resource-id segment may be a bare `-`: a literal hyphen-only segment inside an id MUST be percent-encoded (`%2D`), and a write that would mint an id with an unencoded bare `-` segment is refused — so a crafted `%2D` never forges the fence and the id/action split is deterministic.

```lumen
type PathString is string
```

The reference and/or identifier of the authoritative body that defines and specifies this type (a bead's defining document, or a registry like IANA for content). A `ResourceRef`, silent as to whether it is a bdp reference or a plain URL; either serves.

<a id="Authority"></a>

### `Authority`

The authoritative body that defines and specifies this type.

> **Normative.** The pair (authority, type) fully qualifies a type. `authority.rev` MAY pin the definition revision — present when the authority is revision-addressable (a versioned bdp resource, or a version-bearing URL), absent for a bare/unversioned URL. When a pin is present, the type a resource was born against is frozen at inception and replays identically against that revision; when it is absent, the authority names the type only at document level. The place to REQUIRE the pin is a later packaging/publishing specification, which gives authoritative bodies versioned addresses to pin to.

> **Normative.** `Authority` is a `ResourceRef`, so it FOLLOWS THE SCOPE'S REVISION MODEL: under an `unversioned` scope it relaxes to `unpinned` exactly as other write refs do ([RevisionModel](#RevisionModel)) — an unversioned scope does not force a pinned authority. A content-`Digest` authority still pins regardless (it is content-addressed — `Digest is Rev`, independent of scope revisions), so a type frozen by digest stays frozen. This is the ref-relaxation rule already in the spec, not a new concept.

> **Normative.** `authority` MAY be caller-supplied (accepted as given); when absent on a write it is server-resolved from `type` — an installed default authority (the standard types) is consulted before a registry like IANA, and a `type` that resolves to neither is ad-hoc (authority absent / duck-typed). A service SHOULD cache the well-known media types so content resolution need not reach IANA. A relative authority is a convenience for rapid iteration, not the expected form: whatever was given, every read and change event serves it absolute ([TypeRef](#TypeRef)).

> **Normative.** THE CORE AUTHORITY is a pinned reference to the core specification itself: `{ "scope": "uri", "id": "https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md", "rev": <the spec revision> }`. The `id` names the generated core document, never a Lumen source file, so moving a source file cannot change it. The `rev` is the spec revision the scope reports as [ServiceDescriptor](#ServiceDescriptor) `revision`. A scope that serves a Core type absolutely — a `refines` or `supertypes` entry that reaches `rel`, the changefeed's `packageAuthority` — writes this value.

> **Normative.** FIXED CORE TYPE PATHS — reserved and STATED, not merely derivable. The core authority defines these bead types at these LITERAL type paths (each the single-`is` chain under the core authority; `is Bead` / `is PackageMember` contribute NO path segment, so no `core/` prefix — the authority is the `authority` field, never a path segment): `rel`, `beadtype`, `beadtype/relationship-type` (the concrete [RelationshipType](#RelationshipType) refinement), `operation`, `channel`, `alias`, `capabilities`, `content`. (`Bead` and `PackageMember` are abstract roots with NO type — they never name a resource.) The system-resource INSTANCES are `intrinsic` ([StorageClass](#StorageClass)) and service-managed: `/sys/capabilities` (type `capabilities`) and the changefeed at `/sys/changes` (type `channel`). These `(core-authority, type)` identities are RESERVED: a client `create` / `put` that would mint a resource whose resolved `(authority, type)` equals a reserved core system type is refused `invalid-parameter` (400), so an `isType` over a core system type ([listCondition](#listCondition)) whose `type` carries the core authority never mixes in client data. ONE reserved type is client-written, and only in its own namespace: an `alias` is bound by a client at `sys/aliases/{name}` on a scope that advertises `aliases` ([Alias](#Alias)) and is refused everywhere else, so every resource of type `alias` is a real binding. A client's OWN same-named type under its OWN authority is a DISTINCT TypeRef and is allowed; a client DEFINING its own bead types, operations, or channels is likewise unaffected — those carry the client's own `authority`, so ONLY the core authority's own `(authority, type)` identities (and their `/sys/` system-resource instances) are reserved, never the act of authoring a meta-resource. The reservation is on the core authority's paths, which is why the literal path alone (no authority) was ambiguous (`capabilities` vs `core/capabilities`): the `core/` form is wrong, the authority carries that role.

> **Normative.** A type with no authority (an ad-hoc type) is never `is-a` a Core type, whatever its path: a bare `channel/custom` does not refine `channel`. A type is a Core type's subtype only through a declared `refines`, never by path prefix alone; the path-prefix reading holds only within one authority ([BeadType](#BeadType)).

```lumen
type Authority is ResourceRef
```

## 1.6 Metadata & provenance

<a id="Metadata"></a>

### `Metadata`

Opaque, open per-resource (or per-call) sidecar — data the protocol does not interpret.

```lumen
type Metadata { ...: any }
```

Human-readable text in Markdown (CommonMark). Core carries it and never interprets it.

<a id="Markdown"></a>

### `Markdown`

Human-readable text in Markdown (CommonMark), carried and never interpreted.

```lumen
type Markdown is string
```

Who took part in the change that made a revision, how the Resource's present period began, and when. `previousRevision` is the before-image pointer — the basis for compensation — and rides in the post-image, so a ChangeEvent carries it for free.

<a id="Provenance"></a>

### `Provenance`

Who took part in the change that made a revision, how the Resource's present period began, and when.

> **Normative.** Provenance is data, not evidence — Core does not claim it is true. It describes one change and is not copied forward (the sole exception is `inception`). `committedAt` and `inception` are server-supplied, never caller input; a request that changes nothing records none, and one request that mints several revisions records provenance on each. A service MUST NOT invent a principal to fill an absent role; a caller cannot supply `basis` (`channel-authenticated` is service-assigned only, and `authority` then names that service).

```lumen
type Provenance {
  principals:        [ Principal ],
  inception:         "create" | "import" | "revive" | "unknown",
  committedAt:       Timestamp,
  previousRevision?: Rev,
  message?:          string,
  metadata?:         Metadata
}
```

| Member | Type | Description |
|---|---|---|
| `principals` | `[ Principal ]` | The principals who took part in the change. May be empty for observed or baseline revisions. |
| `inception` | `"create" \| "import" \| "revive" \| "unknown"` | How the Resource's present period began — freshly created, imported, revived, or unknown. |
| `committedAt` | `Timestamp` | When this revision committed; server-supplied, never request input. |
| `previousRevision?` | `Rev` | The before-image pointer — the basis for compensation. |
| `message?` | `string` | An optional free-text note describing the change. |
| `metadata?` | `Metadata` | Per-revision opaque data (data, open). |

- `inception` — How the Resource's present period began — freshly created, imported, revived, or unknown. A resource's life is one or more periods: under `permanent` a deleted identity is never reused for a different resource, and a deleted resource may return only as itself, by a `put` with `revive` ([put](#put)), which begins a new period with inception `revive`. Under `reusable` a retired id MAY be reminted per the scope's id model ([IdModel](#IdModel)).
- `previousRevision` — The before-image pointer — the basis for compensation. Null on create; structural lineage, often known even when the principals are not.

An identity that took part in a change — a person, agent or service account. A role grants no permission; authorization is a separate decision.

<a id="Principal"></a>

### `Principal`

An identity that took part in a change — a person, agent or service account.

```lumen
type Principal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ],
  basis:        IdentityBasis,
  authority?:   AbsoluteUri
}
```

| Member | Type | Description |
|---|---|---|
| `id` | `AbsoluteUri` | The principal's identity URI. Need not be resolvable. |
| `displayName?` | `string` | A saved human label — never identity, never a matching key. |
| `roles?` | `[ string ]` | Open set of roles this principal played in the change (initiator, contributor, submitter, …). |
| `basis` | `IdentityBasis` | How the service established this identity. |
| `authority?` | `AbsoluteUri` | The service that channel-authenticated this identity. |

- `roles` — Open set of roles this principal played in the change (initiator, contributor, submitter, …). A role grants no permission.

<a id="IdentityBasis"></a>

### `IdentityBasis`

How a service established a principal's identity.

> **Normative.** Open union — a reader MUST tolerate an unrecognized basis, and the GENERATED JSON Schema MUST admit one: a declared-open union lowers to an OPEN schema (an `oneOf` that validates an unknown arm — no closed `oneOf`/`enum`, no `unevaluatedProperties` gate), never a closed form that rejects the arm a reader MUST tolerate. New authentication bases are added without a breaking change.

```lumen
type IdentityBasis is union {
  "writer-supplied"
  "channel-authenticated"
  "unknown"
}
```

| Variant | Payload | Description |
|---|---|---|
| `"writer-supplied"` | — | The writer asserted the identity; the service did not verify it. |
| `"channel-authenticated"` | — | The channel authenticated the identity when the change arrived. |
| `"unknown"` | — | The basis is not recorded. |

The caller-suppliable part of provenance, sent on `call` ([Request](#Request)) and in the `BDP-Provenance` request header of every write (`create`, `put`, `patch`, `delete`) — the principals the caller attests, a free-text message, and opaque metadata. The service-supplied fields of [Provenance](#Provenance) (`inception`, `committedAt`, `previousRevision`) are NEVER caller input and are absent here; the service composes the stored `Provenance` from this plus what it establishes.

<a id="CallerProvenance"></a>

### `CallerProvenance`

The caller-suppliable part of provenance, sent on `call` and on every write.

> **Normative.** A caller supplies only this shape. Its `principals` carry only caller-assertable fields ([CallerPrincipal](#CallerPrincipal)) — no `basis` (service-assigned) and no channel-auth `authority`; the service sets each principal's `basis` when it records the revision (`writer-supplied` for a caller-attested principal, `channel-authenticated` for one it authenticates itself). The input is closed: a member Core does not define here — including a service-only provenance field (`inception`, `committedAt`, `previousRevision`) — is refused `400` (`invalid-parameter`). The `BDP-Provenance` request header of `create`, `put`, `patch` and `delete` carries exactly this shape, as JSON (Appendix D.5), under the same closed rule and the same `400`; every write already declares `400`.

```lumen
type CallerProvenance {
  principals?: [ CallerPrincipal ],
  message?:    string,
  metadata?:   Metadata
}
```

| Member | Type | Description |
|---|---|---|
| `principals?` | `[ CallerPrincipal ]` | The principals the caller attests took part. Optional — a caller may send only a `message`. |
| `message?` | `string` | An optional free-text note describing the change. |
| `metadata?` | `Metadata` | Per-call opaque data (data, open). |

The caller-suppliable subset of [Principal](#Principal) — an attested identity with its optional label and roles. `basis` and the channel-auth `authority` are service-assigned, never caller input, so they are absent here.

<a id="CallerPrincipal"></a>

### `CallerPrincipal`

The caller-suppliable subset of [Principal](#Principal) — an attested identity with its optional label and roles.

```lumen
type CallerPrincipal {
  id:           AbsoluteUri,
  displayName?: string,
  roles?:       [ string ]
}
```

| Member | Type | Description |
|---|---|---|
| `id` | `AbsoluteUri` | The principal's identity URI. Need not be resolvable. |
| `displayName?` | `string` | A saved human label — never identity, never a matching key. |
| `roles?` | `[ string ]` | Open set of roles this principal played in the change (initiator, contributor, …). A role grants no permission. |

How a Resource is kept — whether it is persisted, not whether it is versioned (that is the scope's revision model). Durable is replicated and exported; ephemeral is local and never exported; intrinsic is computed by the service, not stored (capability beads are intrinsic).

<a id="StorageClass"></a>

### `StorageClass`

How a Resource is kept — whether it is persisted, not whether it is versioned (that is the scope's revision model).

> **Normative.** Export (the primitive) includes only `durable` resources; `StorageClass` is per-resource, so a `durable` scope MAY hold individual `ephemeral` resources, and an `ephemeral` resource is local state that is NEVER included in an export stream; `intrinsic` is computed by the service, not stored.

> **Normative.** An `intrinsic` resource (computed, not stored — e.g. `/sys/capabilities` and the changefeed `/sys/changes`; an `Alias` is NOT Intrinsic — it is stored client data, [Alias](#Alias)) carries a CONTENT-DERIVED validator `rev`, so a conditional `show` / `If-None-Match` on it is meaningful — that is the intended way to detect a change (e.g. a capability change). That `rev` is NOT a revision: an Intrinsic keeps no `revisions` history and is not pinnable through a pinned read. The validator `rev` is present even on an `unversioned` scope; it is the one stated exception to `rev` being absent there ([RevisionModel](#RevisionModel)). Intrinsic changes are NOT emitted on the changefeed (`/sys/changes` is the stored-resource stream); a client POLLS / conditional-`GET`s instead. A scope MAY surface Intrinsic resources in an enumeration of the scope, but a client MUST NOT depend on their presence or absence there. (Interim — first-class versioning of Intrinsics stays available if a later need appears.)

> **Normative.** The wire answers for an `intrinsic` resource are fixed. A `show` pinned to a `rev` (by `?revision=` or a ref that pins `rev`) faults `400` (`invalid-parameter`), at any `rev`, the current one included. `revisions` of it faults `400` (`invalid-parameter`) too. A reference to an Intrinsic never carries `rev`. A conditional `show` with `If-None-Match: "<rev>"` answers `304 Not Modified` when the validator is unchanged, and the current representation otherwise.

> **Normative.** Whether revisions are kept is a SCOPE-WIDE property, not per-resource: a scope's `revisionModel` ([RevisionModel](#RevisionModel), advertised in discovery) is `versioned` (mints revisions; write refs `pinned`) or `unversioned` (mints none; write refs relax to `unpinned`). StorageClass is orthogonal — it says only whether a resource is persisted.

```lumen
type StorageClass is union {
  "durable"
  "ephemeral"
  "intrinsic"
}
```

| Variant | Payload | Description |
|---|---|---|
| `"durable"` | — | Replicated and exported (persisted). |
| `"ephemeral"` | — | Local and never exported. |
| `"intrinsic"` | — | Computed by the service, not stored. |

- `durable` — Replicated and exported (persisted). Whether its revisions are kept is the scope's `revisionModel`, not a property of the resource.

<a id="Timestamp"></a>

### `Timestamp`

RFC 3339 date-time; uppercase `T` and `Z`.

> **Normative.** A `Timestamp` is RFC 3339 with an uppercase `T` and `Z`.

```lumen
type Timestamp is string
```

A time span, such as a gate timeout or the age past which a purge applies. A client MAY accept a friendlier spelling (`--days 30`) and lower it to this form; the wire carries only the ISO 8601 text.

<a id="Duration"></a>

### `Duration`

A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.

> **Normative.** A `Duration` is an ISO 8601 duration in the grammar of RFC 3339 Appendix A, with uppercase designators (`P30D`, `PT15M`, `P1DT12H`).

```lumen
type Duration is string
```

<a id="AbsoluteUri"></a>

### `AbsoluteUri`

Any absolute URI — a Problem `type`, a Principal `id`; need not resolve. NOT a resource reference (those are `ref<T>`).

```lumen
type AbsoluteUri is string
```

An absolute, dereferenceable http(s) URL — a `Location` response header, a service link, an export stream's scope URL. Distinct from `AbsoluteUri` (any absolute URI, which need not resolve and may be a non-HTTP ref): an `AbsoluteHttpUrl` is expected to resolve over HTTP.

<a id="AbsoluteHttpUrl"></a>

### `AbsoluteHttpUrl`

An absolute, dereferenceable http(s) URL — a `Location` response header, a service link, an export stream's scope URL.

```lumen
type AbsoluteHttpUrl is string
```

<a id="SemVer"></a>

### `SemVer`

A semantic-version string.

```lumen
type SemVer is string
```

A whole number — JSON `number` restricted to an integer value. Distinct from `number` (which admits fractions) so a typed or generated client maps it to an integer type (e.g. i64); on the wire it is an integer-valued JSON number. Use `integer` for counts, bounds, positions and priorities; keep `number` for genuinely fractional values (a score, a ratio).

<a id="integer"></a>

### `integer`

A whole number — JSON `number` restricted to an integer value.

> **Normative.** The wire value is an integer-valued JSON number with NO protocol-imposed magnitude bound; `i64` is a client MAPPING HINT, not a wire limit. A client SHOULD follow I-JSON (RFC 7493 §2.2 — exact integers within ±(2^53 - 1)) where it cannot carry a wider integer exactly. An arbitrary-magnitude integer occurs only inside `body` (which Core does not interpret) or in a filter/`eq` against a body member; its preservation is governed by the round-trip-fidelity rule ([rep](#rep)). An advertised exact numeric bound defers to 0.2.4 (#611).

```lumen
type integer is number
```

## 1.7 Relationships — a relationship is a resource

```
A relationship between two resources is not a construct of its own: it is a
Resource (a bead) whose body implicitly carries two endpoints and the
relationship's own properties, with its own identity, revision history and
provenance. There is no separate edge or link type. A relationship type is
declared with the `rel<F, T>` form and refined with `is`, e.g.
`type Dependency is unique acyclic rel<Issue, Issue> { note?: string }` and
`type Blocks is Dependency`.
```

```
The relationship construct and its declaration form. `rel<F, T>` is a `Bead` body type that carries `source` (type F, the owning endpoint that asserts the relationship) and `target` (type T), plus the relationship type's own properties; its resource is `rep<rel<F, T>>`. A relationship type is declared `type X is <modifiers> rel<F, T> { <edge-fields> }` — a nominal refinement whose trailing record extends the body; a bare `<modifiers> rel<F, T>` is the same shape without the nominal identity. The declared name is the body type; `ref<X>` references the relationship, `rep<X>` is its representation.
```

<a id="rel"></a>

### `rel`

The relationship construct and its declaration form.

> **Normative.** A relationship IS a resource (a bead — its authority is an authoritative body): it has its own identity, revision history and provenance. Body is implicit — `source`/`target` are not written, and the `{ <edge-fields> }` are ordinary body properties, not a second "edge metadata" bag. Changing a property mints a new revision of the relationship itself; creating or deleting a relationship does NOT touch either endpoint's revision. A relationship is a valid reference target, and its endpoints MAY themselves be relationships.

> **Normative.** Nothing distinguishes a relationship but its structural `source`/`target` pair — a bare `ref<T>` in any other body field is data, not a relationship; an edge is a declared relationship type, never an incidental reference. Referential integrity is a DECLARED DISPOSITION, not a fixed property of a reference's kind: a relationship type (governing its `source`/`target`) carries `/// referential-integrity: cascade | dangle`, default `dangle`. A `dangle` reference TOLERATES a retired target — it resolves to the tombstone (an unpinned `show` faults `410 Gone`) and the relationship MAY outlive its endpoint. A `cascade` reference MUST NOT dangle: deleting its target either REAPS the reference (under `delete`'s `cascade`) or is RESTRICTED (`delete` without `cascade` faults `referential-integrity` (409) while a `cascade`-typed dependent stands). The disposition is the only thing `cascade` vs `dangle` changes, and reaping is transitive over `cascade`-typed edges; see [delete](#delete). In 0.2.3 the attribute is declared on relationship TYPES only (governing `source`/`target`); a `ref<T>` body property that merely points AT a resource (a note, an annotation) is SOFT and always `dangle` — a per-property opt-in is a later profile. Core declares the disposition MECHANISM and its `dangle` default but NO `cascade` type of its own — `rel<F, T>` and every relationship Core defines are `dangle`; a `cascade` disposition is POLICY an extension declares on one of its relationship types (inherited down `is`). The `referential-integrity` (409) fault surface is therefore unconditional ([delete](#delete)), while its triggering population is whatever `cascade`-typed types the loaded extensions supply: a scope with none loaded never restricts, and the machinery stands inert but conformant. Deletion is the resource tombstone ([delete](#delete)) — a terminal revision that keeps the id and history; a true destroy (purge) is a separate, rare operation, not a base primitive.

> **Normative.** `unique` is the optional uniqueness modifier — `unique rel<F, T>` keys the relationship by its natural key (the type that DECLARES `unique`, `source`, `target`) and derives its id deterministically, so the same logical relationship resolves to one id in every replica. Without `unique`, each takes a surrogate id and several over the same pair coexist as distinct resources. A subtype inherits `unique` and keeps its declaring type's key, so there is at most one relationship per pair across the declaring type and all its subtypes: a `Dependency` declared `unique` on its abstract parent admits one edge per pair, whichever subtype it is. A concrete type that declares `unique` itself keys per type, so two such types over the same pair (e.g. `Blocks` and `Related` over A→B, each declaring `unique`) coexist as distinct resources with distinct ids. Re-typing a relationship is a delete + create, not a same-id mutation. Graph modifiers constrain the relation as a whole — `acyclic` (a DAG), `symmetric`, `reflexive`; the default is irreflexive and `acyclic` implies it. Reachability and traversal through relationships are a corelib surface, not Core.

```lumen
type rel<F, T> is Bead { source: ref<F>, target: ref<T>, ...: any }
```

## 1.8 Computed properties — derived, and revision-transparent

`computed` is a body-property modifier, NOT a type — it sits with the access-mode family, whose one other member is `readonly`. A field marked `computed` is DERIVED — a pure function of the store's authored state, not authored input — and carries one rule: a derived value leaves no trace in the revision stream. It never contributes to the revision (a change in a computed value alone mints no new Rev and emits no ChangeEvent — the state-unchanged rule already excludes it), it is excluded from any content hash, and it surfaces read-only (a write that sets it is ignored, never authored). Its storage is unspecified — recompute on read, or cache — provided the authoritative value stays the function of authored state and the cache never appears in the revision stream. Core declares only the category and this contract; the derivation itself is supplied by an extension, never by Core.

> **Open** — the exact grammar by which `computed` and the access-mode > modifiers attach to a field is settled with that modifier family in the > Lumen scrub.

## 1.9 Aliases — a second name that overlays the scope root

An alias is a second name for a resource. It is itself a resource — an `Alias` bead parked in the reserved `sys/aliases/` namespace — so it is bound, read, repointed and removed with the ordinary primitives, and keeps its own history. No alias-specific PRIMITIVE exists; the alias verbs are a stdlib facade over these primitives (a callable facade is not itself a primitive). Aliases are present only when the scope advertises the `aliases` capability ([AliasCaps](#AliasCaps)).

A named pointer — a second name for a resource. The alias's own id is the name, under the reserved `sys/aliases/` root; its `target` names the resource the name stands for.

<a id="Alias"></a>

### `Alias`

A named pointer — a second name for a resource.

> **Normative.** An `Alias` is an ordinary Bead at `sys/aliases/{name}` — STORED client data, never `intrinsic` ([StorageClass](#StorageClass)): it is exported, its changes appear on the changefeed, and under `versioned` repointing mints a revision, so an alias carries its own history. It is managed entirely through the existing primitives, addressed directly at `sys/aliases/{name}` — `create` with an EXACT `requestedId` binds a new name (fail-if-exists, as everywhere: `identity-taken` on a live name), `put` binds or repoints it (a bare `put` is the upsert; under `If-None-Match: *` it binds only when the name is free and faults `identity-taken` on a live name — UNIQUENESS below; [put](#put)), `patch` repoints it, `delete` removes it, `show` reads it, and `enumerate` (filtered to aliases and on `target`) finds the names that point at a resource. An alias's name is always chosen by the caller: a `create` under `sys/aliases/` with no `requestedId`, or with the `prefix` arm, is refused `invalid-parameter` (400). These are the only writes sanctioned under the reserved `sys` root ([PathString](#PathString)), and only while the scope advertises `aliases`. `target` is a SOFT reference: a deleted target is not rewritten, so an unpinned alias then resolves to the target's tombstone and faults `410 Gone`.

> **Normative.** A NAME IS AN ID. `{name}` is everything after `sys/aliases/` and, like any id, MAY contain `/`: the binding at `sys/aliases/foo/bar/quux` makes `foo/bar/quux` a second name, so `GET /foo/bar/quux` resolves through it. Resolution matches the WHOLE id, never a prefix — an alias named `foo` does not capture `foo/bar`, and a resource at `foo/bar` does not block an alias named `foo`. A name whose first segment is reserved (`sys`, `bdp`) cannot be bound: it is refused `invalid-parameter` (400).

> **Normative.** THE OVERLAY (resolution, not an operation). When the scope advertises `aliases`, id resolution gains one step: a bare scope-root id that names an `Alias` resolves THROUGH it to the alias's `target` before the operation runs. So `show`, `put`, `patch` and `delete` on an alias name act on the TARGET, and a read returns the target's `id`/`rev` — the alias leaves no trace in the result. A guard follows the same resolution: `If-Match` and `?precondition=` are judged against the TARGET, after the hop. The one exception is `put` under `If-None-Match: *`, which asserts that the NAME is free and is judged BEFORE resolution — a live alias holds the name, so it faults `identity-taken` (UNIQUENESS below). The primitives are unchanged; only id resolution carries the extra hop. The binding itself is addressed directly at `sys/aliases/{name}`, never through the overlay, so `delete sys/aliases/{name}` removes the name while `delete {name}` deletes the target. Because a dereferenced read never reveals that a name was an alias, the two interrogations are explicit: a `show` on `sys/aliases/{name}` (present ⇒ it is an alias) and the filtered `enumerate` (the names that point at a target).

> **Normative.** SINGLE HOP, SAME SCOPE. `target` names a resource in the alias's own scope and MUST NOT name another `Alias` — binding an alias whose target is a live alias is refused `invalid-parameter` (`400`), so chains and cycles are unrepresentable. The overlay resolves by TRANSPARENT REWRITE (no `3xx`): `GET {name}` is served as `GET {target}` and the reply carries `Content-Location: /{target}` naming the target's canonical id (a cache still keys on the request target URI, not on this header; an unsafe request invalidates the named URI per RFC 9111 §4.4). The reverse lookup — `enumerate` filtered on `target` — matches `target` against the canonical id string.

> **Normative.** UNIQUENESS. A scope-root name is held by AT MOST ONE claimant — a resource OR an alias, never both. `create`, or a `put` under `ifAbsent` (`If-None-Match: *`), at a name that is a live alias is refused `identity-taken`; a bare `put` there is NOT a claim — it resolves through the alias and writes the target (THE OVERLAY above), because every `put` is id-rooted and the guard is what discriminates, exactly as for a retired id ([put](#put)). Binding an `Alias` whose name is a live resource id is refused likewise; and the id a server mints for an unrequested `create` avoids live alias names exactly as it avoids live ids. The guarantee spans both claim paths at once.

```lumen
type Alias is Bead {
  target: ref<any>
}
```

| Member | Type | Description |
|---|---|---|
| `target` | `ref<any>` | The resource this name stands for — a SOFT, SINGLE-HOP reference to a resource in the SAME scope. |

- `target` — The resource this name stands for — a SOFT, SINGLE-HOP reference to a resource in the SAME scope; never another alias (no chains) and never a foreign scope. Tolerates a retired target (resolves to its tombstone).

# 2. Beads

```
A bead is a resource whose body consists of schematized properties whose type is
identified by a type path and optionally defined by an authority. A bead type is
written as the BODY alone, tagged `is Bead`:
`type Issue is Bead { title: string, status: string }` — `Issue` IS the body
record, and its resource is `rep<Issue>` (§1.4). `Bead` is a vacuous type marker
(intention + static enforcement), the implicit root of the type path, adding no
path segment. "Content" (`is Content` — a media-type `type`, an opaque `body`)
is the complement; the marker also carries the authority intention (a defining-document
ref ⇒ bead; a registry ref like IANA ⇒ content), and `authority` is optional, so
a bead MAY be duck-typed. The definitional bead types (`Channel`, `Operation`)
are how BDP describes channels and operations — each is a `Bead` body type whose
resource is a `rep<…>`, with no separate `…Bead` wrapper type. The type-definition
bead moves to a stdlib profile in a later RC — it is not a Core concern.
```

Content is a bare Resource — no narrowing: `type` is a media type named by a registry, `body` is raw bytes/text. (See the worked examples at the end.)

## 2.1 Types — the type-path model & the value-schema

```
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
```

- additive: a child has all parent fields plus its own
- narrowing-only override: narrow a type, or optional→required; never widen or drop — preserves substitutability (ref<Issue> may hold a Task)
- a same-named child field must be a narrowing, else a diagnostic

resolver (Types-layer capability, NOT core): walk the pinned path base→leaf and merge per the rules — the path is the plan. A pinned authority ⇒ the effective schema is immutable and cacheable. A cross-document parent is a `refines` ref the resolver follows across authorities.

cross-module: a foreign name never enters the path. A cross-module `is` makes the child a local root whose `refines` holds a resolved ref (identity carries a ref, not a name). Within a module the type == schema-ancestry; across modules the type stays local and "is-a" is a `refines`-graph query (a capability), not a type-prefix scan.

refinement vs union: refinement (`is`) = open type hierarchy, path-addressed; `union` = closed value-level sum type.

One parameter of an operation — its name, its type, whether it is required, its description, and an open bag for tools. A default value is NOT a core concern; it is a CLI surface hint, and a tool that wants one carries it in the parameter's `metadata`.

<a id="ParameterDeclaration"></a>

### `ParameterDeclaration`

One parameter of an operation — its name, its type, and whether it is required.

```lumen
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  required?: bool,
  about?:    Markdown,
  metadata?: Metadata
}
```

| Member | Type | Description |
|---|---|---|
| `name` | `string` |  |
| `type` | `BeadSchema` |  |
| `required?` | `bool` |  |
| `about?` | `Markdown` | What the parameter means, for a reader. |
| `metadata?` | `Metadata` | An open bag for tools (`extern.*` namespaces); BDP never interprets it. |

```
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
```

A type written down as a value — the structural, ref-preserving type representation. (A `schema` has no identity, so a type-as-value is a `schema`.)

<a id="BeadSchema"></a>

### `BeadSchema`

A type written down as a value — the structural, ref-preserving type representation.

> **Normative.** A `BeadSchema` value serializes as the discriminated union declared below (`Scalar { of }`, `Record { properties }`, `Ref { to? }`, `JsonType { jsonSchema }`, …) — that is its wire form, and a descriptor producer and consumer exchange THAT shape. Separately, an external tooling step PROJECTS a `BeadSchema` to a JSON Schema document (and an OpenAPI contract) for external consumers; it is that projection — not the `BeadSchema` value itself — that is DETERMINISTIC over a DEFINED STRUCTURAL SUBSET (the constraint facets below are exactly the JSON Schema validation keywords), so the v0.2.0 freeze is NOT reopened. A schema with features OUTSIDE that subset (e.g. a `description` annotation, `Set.on`) rides the `JsonType` escape, which carries the original JSON Schema document VERBATIM and lossless; no byte-identity is claimed beyond the structural subset. Only genuinely open data uses `{ ...: any }`; a written-down type uses this.

> **Normative.** The union is CLOSED and fully structural but for the one advertised `JsonType` escape — a JSON Schema document carried by value or URL ([JsonSchemaSource](#JsonSchemaSource)), the OPAQUE PASS-THROUGH an implementation falls back to when it cannot project the schema. There is NO nominal-type-as-value arm: a schema value is either a STRUCTURE (the structural arms) or a resource REFERENCE (`Ref`). Nominal refinement of a bead type lives on the bead (`BeadType.refines`), not here.

> **Normative.** A `Record` property's `required: false` means the property MAY BE ABSENT — optionality (presence) — DISTINCT from a nullable type, which admits `null` while the property is PRESENT; absence and null are not the same, so a discovered definition distinguishes `title` (required) from `title?` (optional) by this flag. A `JsonType`'s `id` is a JSON Pointer in URI-fragment form (RFC 6901 §6 — a leading `#`, e.g. `#/$defs/ChangeEvent`) naming the referent definition inside the RESOLVED document; `#` or omitted ⇒ the whole document. An `id` that does not resolve to a schema node leaves the `JsonType` OPAQUE PASS-THROUGH ([JsonSchemaSource](#JsonSchemaSource)), never a rejection.

```lumen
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
  | Ref     { to?: TypeRef }
  | JsonType { jsonSchema: JsonSchemaSource, id?: string }
```

| Alternative | Description |
|---|---|
| `Scalar { of: "string" \| "number" \| "integer" \| "bool" \| "bytes", constraints?: { minimum?: number, maximum?: number, exclusiveMinimum?: number, exclusiveMaximum?: number, multipleOf?: number, minLength?: integer, maxLength?: integer, pattern?: string, format?: string } }` |  |
| `Literal { value: any }` |  |
| `Record { properties: [ { name: string, type: BeadSchema, required: bool, access?: "computed" \| "readonly", about?: Markdown, metadata?: Metadata } ], open: bool }` |  |
| `DU { arms: [ { tag: string, payload?: BeadSchema } ] }` |  |
| `Union { options: [ BeadSchema ] }` |  |
| `Array { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }` |  |
| `Set { element: BeadSchema, on?: [ LocalName ] }` |  |
| `Ref { to?: TypeRef }` |  |
| `JsonType { jsonSchema: JsonSchemaSource, id?: string }` |  |

Where a `JsonType`'s JSON Schema document comes from — carried by value or by URL. A DU so the two are mutually exclusive (illegal states unrepresentable), internally-tagged `kind` like every protocol DU.

<a id="JsonSchemaSource"></a>

### `JsonSchemaSource`

Where a `JsonType`'s JSON Schema document comes from — carried by value or by URL.

> **Normative.** Exactly one source, by construction. `Inline` carries the JSON Schema document verbatim and self-contained. `Url` NAMES a document to resolve: resolution MUST be pinned and trusted (a known, vetted document), NEVER a blind fetch of a URL that arrived on the wire. The SAME rule binds every reference a schema document resolves, whichever arm carries it: a `$ref` / `$dynamicRef` / `$schema` (or a redirect) met while processing an `Inline` body OR a resolved `Url` document is followed ONLY to pinned, trusted, already-local documents — a reference to an unapproved target is NOT fetched, and no value that arrived on the wire steers an outbound network read. A scope that does not resolve a given `Url` (or does not support a given `Inline`, or meets an unapproved reference) treats the carrying `JsonType` as OPAQUE PASS-THROUGH — it carries the body unchanged on read/write, performs NO structural validation or projection, MUST NOT claim it validated, and never rejects the resource for it; support is capability-advertised. The `Url` arm is in the type from day one, so lighting up URL resolution later is NOT a wire change.

```lumen
type JsonSchemaSource is
    Inline { text: string }
  | Url    { url: string }
```

| Alternative | Description |
|---|---|
| `Inline { text: string }` |  |
| `Url { url: string }` |  |

<a id="LocalName"></a>

### `LocalName`

A short identifier token for a view or a well-known name; leading letter.

```lumen
type LocalName is string
```

**Type references (how one type names another, across documents).**

```
The immutable, portable, globally-unique identifier for a type — the same two fields the envelope uses to name a resource's own type (`authority` + `type`), bundled into one value. A `Ref { to }` ([[core.lumen#BeadSchema]]) and a `BeadType.refines` edge carry a `TypeRef`; a resource's own type is this same pair unbundled into its envelope fields.
```

<a id="TypeRef"></a>

### `TypeRef`

The immutable, portable, globally-unique identifier for a type.

> **Normative.** `authority` is OPTIONAL — a relative (same-document) reference omits it, as `refines` does within one document. The ABSOLUTE form is what makes the pair globally unique and portable, and authority-PRESENT is NOT by itself absolute: the `authority` ([Authority](#Authority)) is absolute only when it names its scope absolutely (an absolute BDP scope URL, or `scope: "uri"` + an absolute URI), NOT a bare scope id that resolves relative to some receiving scope. A resource's own type is this same pair unbundled into its `authority` + `type` envelope fields.

> **Normative.** A TypeRef that is DISCOVERED or SERVED — carried in any type descriptor a scope returns through discovery or `reflect` (a [BeadType](#BeadType), a `Ref { to }`, a `refines` edge, a denormalized [ChangeEnvelope](#ChangeEnvelope) `type`) — MUST carry its `authority` in that absolute form; a scope NORMALISES every served TypeRef to absolute at the discovery boundary. A relative or bare-scope authority is portable only within its own document: moving such a descriptor to another scope would re-resolve it against the receiving scope and silently change the type's identity, or resolve its property types against the wrong document. A nested relative TypeRef inside a served descriptor (a `refines` chain, a property's `Ref { to }`) INHERITS the enclosing descriptor's absolute authority as its resolution context — a consumer resolves it against that inherited authority, never against the consumer's own scope. The same rule covers a resource's own `authority` envelope member: every read (`show`, `enumerate`, `revisions`, `export`) and every change event serves it absolute, so a read and its event never show two forms. A scope MAY store it absolute or as given; only the served form is pinned.

> **Normative.** A filter condition on the `authority` member — in `enumerate`'s or `export`'s `where`, or a write's `precondition` — compares against that SERVED form, never the stored one. A filter value that omits its scope, or names it by a bare scope id, is first resolved against the scope, as a served value is. An authority is a URI, not necessarily a URL: a value that is already absolute — `scope: "uri"` with a URN, a `tag:` URI, an `https:` URL or any other scheme, or an absolute BDP scope URL — is compared EXACTLY AS WRITTEN. It is never resolved as if it were a relative URL, and never rewritten.

```lumen
type TypeRef {
  authority?: Authority
  type:       PathString
}
```

| Member | Type | Description |
|---|---|---|
| `authority?` | `Authority` | The authoritative body that defines the type; absent ⇒ relative to the current document. |
| `type` | `PathString` | The type path within `authority`'s namespace (the single-`is` chain). |

## Packages — a package's three member kinds, and their shared identity base

A PACKAGE is a unit of extension: a named body of declarations layered on the Core primitives under one authority. A package consists of exactly three kinds of MEMBER — the bead TYPES it defines ([BeadType](#BeadType)), the OPERATIONS it offers ([Operation](#Operation)), and the event CHANNELS it publishes ([Channel](#Channel)). Core defines the SHAPE of each member here; a package specification supplies the contents. All three are declaration beads — read, enumerated and reflected with the ordinary primitives (the stdlib `reflect` op rides `call`) — so they share one identity base, [PackageMember](#PackageMember).

The abstract identity base shared by a package's three member kinds — a BeadType, an Operation, or a Channel. It carries the member's own portable identity and nothing else; every member is one of the three. An `enumerate` over PackageMember with an `isType` filter is how `reflect` enumerates members by kind.

<a id="PackageMember"></a>

### `PackageMember`

The abstract identity base shared by a package's three member kinds — a BeadType, an Operation, or a Channel.

> **Normative.** A declaration's description lives in ONE place, its `about`: a package member's own `about`, a [ParameterDeclaration](#ParameterDeclaration)'s, a `Record` property's ([BeadSchema](#BeadSchema)), and the return clause's ([Signature](#Signature) `returns`). It is never copied into `metadata.about`. A `metadata` bag on any of them carries tool namespaces (`extern.*`) only. A scope serves a package member's `about` and every one of those bags VERBATIM, as the package declared them; BDP never interprets `extern`.

> **Normative.** PackageMember is ABSTRACT. Its three refinements — [BeadType](#BeadType), [Operation](#Operation) and [Channel](#Channel) — are the MEMBER-TYPE axis (what `reflect`'s `--member-type` filter and an `isType` query key on); every member is one of the three, and types refine further BENEATH each (a relationship type, for one, is a [RelationshipType](#RelationshipType) `is BeadType`). Like [Bead](#Bead) it is a VACUOUS marker that contributes NO type-path segment: a type `is PackageMember` roots its own path exactly as `is Bead` does, so `BeadType` / `Operation` / `Channel` keep the bare type-paths `"beadtype"` / `"operation"` / `"channel"` (the base adds no `"package-member/"` prefix).

> **Normative.** `packageAuthority` + `memberName` are the member's own IDENTITY — WHO this member is, not a reference TO a type. A [TypeRef](#TypeRef) that CITES this member carries the same values in its `(authority, type)`, but a TypeRef is a REFERENCE (a citation) while these are IDENTITY: the DISTINGUISHED names mark that difference so the two roles never collapse — identity is what the member IS, a TypeRef is a pointer to it. `packageAuthority` (the member's authoritative body — a URL; absent ⇒ relative / in-document) is likewise DISTINCT from the bead's ENVELOPE `authority`, which classifies the bead itself (type `"beadtype"` / `"operation"` / `"channel"` under the defining authority): the two are the one authority CONCEPT ([Authority](#Authority)) borne by two different SUBJECTS — the member vs. the bead's own classification — not two kinds of authority. A member's local BeadID is its ADDRESS (rebindable); this identity is PORTABLE, and cross-scope references name it, never the local id.

> **Normative.** All three members share ONE name namespace per authoritative body — the member-type (BeadType / Operation / Channel) is a FACET, not a path segment — so `packageAuthority` + `memberName` identify ANY member uniformly: for a BeadType `memberName` is the type-path a `ref<T>` resolves through; for an Operation / Channel it is the op / channel path in the same namespace.

```lumen
type PackageMember is Bead {
  packageAuthority?: Authority
  memberName:        PathString
  about?:            Markdown
}
```

| Member | Type | Description |
|---|---|---|
| `packageAuthority?` | `Authority` | The member's authoritative body — a URL; the member's identity-authority (NOT the bead's envelope authority). |
| `memberName` | `PathString` | The member's own hierarchical name within its authority — its IDENTITY, not a reference. |
| `about?` | `Markdown` | What the member is and does, for a reader. |

- `packageAuthority` — The member's authoritative body — a URL; the member's identity-authority (NOT the bead's envelope authority). Absent ⇒ relative / in-document.
- `memberName` — The member's own hierarchical name within its authority — its IDENTITY, not a reference. For a BeadType this is the `type` a TypeRef cites.
- `about` — What the member is and does, for a reader: an operation's, a type's or a channel's description.

A type DEFINITION, reflected as a bead — a definition in the classical sense: the written-down structure of a type (`bodySchema`) together with its place in the refinement hierarchy (`refines` — the single parent type it specializes, from which `supertypes` is computed). Its resource is `rep<BeadType>`. A relationship type is defined by the [RelationshipType](#RelationshipType) refinement below, which adds the edge structure.

<a id="BeadType"></a>

### `BeadType`

A type DEFINITION, reflected as a bead — a definition in the classical sense.

> **Normative.** `refines` names the immediate parent type — a [TypeRef](#TypeRef) that MAY be cross-authority (carrying another package's `authority`); absent ⇒ a root type. `refines` is the BINDING edge: it is resolved when the type is DEFINED / installed (the ancestors' authorities MUST be reachable then) to compute `supertypes`. `supertypes` is the SERVICE-COMPUTED transitive `refines` chain to the root, each a frozen TypeRef — so an is-a membership query reads the RESOURCE type's own frozen `supertypes` LOCALLY — a resource is-a `T` ⇔ `T` is the resource's leaf `type` or is in its `supertypes`, reflexive — never re-resolving cross-authority at query time. (What happens when an ancestor's authority is NOT reachable at definition — fail the install vs. record a partial chain — is dependency-resolution policy, deferred to the 0.2.4 Package bead; see package.lumen `dependsOn` / `lock`.) `bodySchema` is the type's structure as a [BeadSchema](#BeadSchema) value. Refinement is SINGLE: `refines` is one parent, never a list (a type's lineage is the single-`is` chain) — the comma form a relationship type uses on the Lumen surface (`type Blocks is HardBlocking, acyclic rel<Issue,Issue>`) is ONE nominal parent plus a relationship-structure RESTIPULATION (the modifiers carried on its [RelationshipType](#RelationshipType) descriptor), not two parents.

> **Normative.** A relationship type is not a side-facet but a REFINEMENT — its descriptor is a [RelationshipType](#RelationshipType) (`is BeadType`), which a plain bead type is not. The service describes a type with a RelationshipType descriptor exactly when the type's lineage roots at core [rel](#rel) (`rel` is the type itself or is in its `supertypes` — the root `rel` itself qualifies, its own `supertypes` being empty); an ordinary type gets a plain BeadType descriptor. The RelationshipType carries the endpoints + graph / referential-integrity modifiers; the edge's own body-fields stay in `bodySchema` (a Record), not a second edge-metadata bag.

```lumen
type BeadType is PackageMember {
  refines?:    TypeRef
  abstract?:   bool
  bodySchema:  BeadSchema
  computed supertypes: [ TypeRef ]
}
```

| Member | Type | Description |
|---|---|---|
| `refines?` | `TypeRef` | The immediate parent in the refinement hierarchy (MAY be cross-authority); absent ⇒ a root type. |
| `abstract?` | `bool` | True for a type that cannot be instantiated directly (only refined). |
| `bodySchema` | `BeadSchema` | The written-down structure of the type. |

- `refines` — The immediate parent in the refinement hierarchy (MAY be cross-authority); absent ⇒ a root type. The binding edge from which `supertypes` is computed. SINGLE — one parent, never a list.
- `bodySchema` — The written-down structure of the type (for a relationship type, the edge body-fields; `source`/`target` are NOT body properties — see [RelationshipType](#RelationshipType)).
- `supertypes` — SERVICE-COMPUTED — the transitive `refines` chain to the root (the type's ancestors), each a frozen TypeRef; the is-a membership test reads this. As a non-settable member ([rep](#rep)) a caller-supplied value is refused on `create` (`400`) and IGNORED on `put`; it is present on read.

A relationship-type DEFINITION — the [BeadType](#BeadType) refinement that describes a `type X is <modifiers> rel<F, T>`. It adds, to the BeadType it refines, the endpoint types and the graph / referential-integrity modifiers that core [rel](#rel) governs; `source`/`target` are the relationship's structural endpoints (NOT `bodySchema` properties). A type's descriptor is a RelationshipType — rather than a plain BeadType — exactly when its lineage roots at `rel`. Enables `bd reflect` / `bd type show` to describe a relationship type fully.

<a id="RelationshipType"></a>

### `RelationshipType`

A relationship-type DEFINITION — the BeadType refinement that describes a `rel<F, T>` type.

> **Normative.** A relationship type's lineage roots at core `rel` (a canonical [TypeRef](#TypeRef), `type: "rel"`), so its descriptor is a `RelationshipType` (`is BeadType`); `refines` (inherited from BeadType) names the immediate relationship-type parent, or is absent at the root `rel` itself. Each relationship field restates to NARROW and is otherwise INHERITED down `refines` (e.g. a parent's `source: resource` narrowed to `source: Issue` in a child): `source`/`target` absent ⇒ inherited endpoints; `referentialIntegrity` absent ⇒ inherited, `dangle` at the root; a graph modifier absent ⇒ inherited / its default. The modifiers are exactly core `rel`'s: `unique` (natural key: the type that declares `unique`, `source`, `target`; deterministic id), `acyclic` (a DAG; implies irreflexive), `symmetric`, `reflexive`. The descriptor-is-RelationshipType ⟺ `rel` is the type itself or is in its `supertypes` correspondence is service-maintained.

```lumen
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

| Member | Type | Description |
|---|---|---|
| `source?` | `TypeRef` | The source endpoint type F — the owning endpoint that asserts the relationship. |
| `target?` | `TypeRef` | The target endpoint type T. Absent ⇒ inherited. |
| `referentialIntegrity?` | `"cascade" \| "dangle"` | The declared referential-integrity disposition ([rel](#rel)); absent ⇒ inherited, `dangle` at the root. |
| `unique?` | `bool` | `unique` — keyed by the natural key (the declaring type, source, target); id derives deterministically. |
| `acyclic?` | `bool` | `acyclic` — the relation is a DAG (implies irreflexive). |
| `symmetric?` | `bool` | `symmetric` — the relation is symmetric. |
| `reflexive?` | `bool` | `reflexive` — the relation is reflexive (default irreflexive). |

- `source` — The source endpoint type F — the owning endpoint that asserts the relationship. Absent ⇒ inherited from the refined relationship type.

## 2.2 Sequences, Channels, and pull/push

A channel is a sequence of values. The values may be the members of a collection, results an operation computes one after another, or events as they happen. `pull` takes values out of a channel, and `push` puts values into one. Most channels can be pulled; few can be pushed. §2.2.1 lays out the channels `enumerate` and `revisions` open, the `Page` they answer with, and `pull`; §2.2.2 `export`, the one sequence without a channel; §2.2.3 `push`; §2.2.4 the channel's own descriptor; and §2.2.5 how an operation hands back a sequence.

**Finite and infinite.** A channel holds either a FINITE or an INFINITE sequence. A finite sequence ends: after its last value nothing follows. An infinite sequence never ends: another value may always follow. A channel declares which it is (`finite`, [Channel](#Channel)). The channels `enumerate` and `revisions` open are always finite, and so is what `export` returns (§2.2.2).

## 2.2.1 Opening and pulling a channel

**Opening a channel.** Two primitives open a channel over a finite sequence:

- `enumerate` — the current resources in this scope ([enumerate](#enumerate)).
- `revisions` — the kept revisions of one resource ([revisions](#revisions)).

Each answers in JSON with a `Page`: the first values in `items` and, when more remain, a `channel` that holds the whole sequence, from its first value, with a `cursor` that marks where `items` stops. The first values come back in the first response, so the caller can begin processing after one round trip, and a short result needs no more. Asked for `limit: 0`, a primitive sends no values and always opens the channel, for a caller that will hand the channel to other code.

One window of a sequence: some values, and how to get the rest. It is the one answer shape for values handed back a window at a time, by a primitive or by an operation (§2.2.5):

- **From `enumerate`, `revisions` or an operation,** a `Page` carries `channel` when more values remain, or when the caller asked for `limit: 0`. The channel holds the whole sequence, from its first value, and `cursor` marks where `items` stops. The caller continues with `pull` and `after` set to that cursor, exactly as for every later window. Code handed only the `channel` `pull`s it with no `after` and starts at the beginning.
- **From `pull`,** a `Page` carries `cursor` while the channel continues: the next `pull` sends it as `after`. On an infinite channel it also carries `head: true` once caught up.

`cursor` means one thing everywhere: where the next `pull` of this sequence resumes. `channel` appears only on a first answer. With neither, nothing more follows. A `Page`'s items may be values of any type; in 0.2.3 the primitives that open a channel answer with resources (`ResourcePage`).

<a id="Page"></a>

### `Page`

One window of a sequence — some values, and how to get the rest.

```lumen
type Page<T> {
  items:    [T],
  cursor?:  Cursor,
  channel?: ref<Channel>,
  head?:    bool
}
```

| Member | Type | Description |
|---|---|---|
| `items` | `[T]` | The values in this window, in order (`ChangeEvent` for the changefeed). |
| `cursor?` | `Cursor` | Where the next `pull` of this sequence resumes (its `after`); opaque. |
| `channel?` | `ref<Channel>` | The channel holding the whole sequence from its first value, read with `pull`; on a first answer only. |
| `head?` | `bool` | Caught up with an infinite sequence? |

- `cursor` — Where the next `pull` resumes; opaque, bound to this stream and selection. Present while the sequence continues; ABSENT at the end of a finite sequence ([pull](#pull)); an infinite sequence always carries one.
- `channel` — Present on the first answer of `enumerate`, `revisions` or an operation when values remain beyond `items`, or when `limit` is `0`; it holds the whole sequence from its first value. Absent when `items` holds every value.

A `Page` whose items are (possibly projected) representations ([ProjectedResource](#ProjectedResource)), each shaped by the projection the opening request carried (`select`/`include`/`omit`/`expand`; absent ⇒ the full representation). It is the answer of `enumerate` and `revisions`, and each window of the channels they open.

It is a named use of `Page`, so its schema is `Page`'s with `items` typed as `[ProjectedResource]`, published under the name `ResourcePage` (Appendix C).

<a id="ResourcePage"></a>

### `ResourcePage`

A `Page` of (possibly projected) representations — what `enumerate` and `revisions` answer.

```lumen
type ResourcePage is Page<ProjectedResource>
```

**Sequence types.** The values of a channel travel in one of three PATTERNS, each with exactly one wire shape:

| type | pattern | media type | requests | where the position rides | the end of a finite sequence |
|---|---|---|---|---|---|
| `page<T>` | windowed | `application/json` | one per window | the `cursor` of each `Page` ([Page](#Page)) | the last `Page` has no `cursor` |
| `jsonl<T>` | bulk | `application/jsonl` | one per run of values, as `limit` cuts it | the `BDP-Cursor` response header (D.6) | the last response has no `BDP-Cursor` |
| `sse<T>` | live | `text/event-stream` | one, held open | the SSE event id (D.7) | a final `end` event, then the stream closes |

On an infinite sequence every `Page` carries a `cursor` (and `head: true` once caught up), every `jsonl` response carries `BDP-Cursor`, and an `sse` stream stays open. That is the only thing on the wire that finite or infinite changes.

`feed<T>` is the caller's pick of the three, made with `transport` ([Transport](#Transport)); it is what `pull` returns. These name wire patterns, not schemas: none has a declaration of its own, and the table is the whole of each.

**Taking values out of a channel.** Exactly one primitive does it:

- `pull` — the values of a channel, from where the caller resumes, in the pattern the caller picks.

A primitive's declared type is the whole statement of which patterns it answers in. `pull` takes all three, chosen with `transport`, and is the only primitive that offers `sse` or takes `from`, a starting ordinal. Every other sequence read has exactly one pattern and takes no `transport`. One Cursor spans the three patterns of a `feed<T>`: page in JSON, catch up in JSONL, then hand the same cursor to SSE to follow.

Takes values out of a Channel — the changefeed (well-known `/sys/changes`) or a declared stream — as a `feed<T>` of its `pullSchema` values. `transport` picks the pattern (`page` windowed, `jsonl` bulk, `sse` live); one Cursor spans all three. `pull` is the one primitive that offers `sse`.

<a id="pull"></a>

### `pull`

Read a Channel — the changefeed (well-known `/sys/changes`) or a declared stream.

> **Normative.** Valid on a `source`/`duplex` channel; a `sink`-only channel faults `channel-not-pullable`. Faults `cursor-expired` below the retention floor.

> **Normative.** A channel is a resource (`rep<Channel>`, [Channel](#Channel)), so its absence and retirement resolve as `show`'s do: `pull` of an ABSENT channel faults `404` (`resource-not-found`), and `pull` of a RETIRED channel faults `410` (`resource-erased`) — distinct from `cursor-expired`, the other `410` (below the retention floor). Offering `pull` advertises the operation, not a channel inventory; which channels exist is discovered per-channel.

> **Normative.** `pull` rides the ACTION FENCE at `GET /{channel}/-/pull` ([PathString](#PathString)), consistent with `call`. This disambiguates it from `show`: a bare `GET /{channel}` is a `show` that reads the channel's DESCRIPTOR (`rep<Channel>`), while `GET /{channel}/-/pull` reads the channel's EVENTS (its `feed<T>`). Because a Channel is a `show`-addressable resource, the descriptor read and the event read would otherwise be the same HTTP request; the fence separates them.

> **Normative.** WHERE A PULL STARTS. With neither `after` nor `from`, `pull` starts at the first value the channel still holds: the beginning of a channel `enumerate`, `revisions` or an operation opened, and the oldest value still retained on the changefeed or a declared stream.

> **Normative.** THE END OF A FINITE CHANNEL. A read that delivers the last event of a finite channel ([Channel](#Channel)) says so in its pattern's own terms, and nothing follows it. On `page` the `Page` carries NO `cursor`, as any finite sequence's last page does ([Page](#Page)). On `jsonl` the response carries no `BDP-Cursor` (D.6). On `sse` the service sends a final event named `end`, with no data, and closes the stream; a client that receives it does not reconnect. Until the channel has ended, and always on an infinite channel, a read carries its resume position: the `Page` has a `cursor`, and a `jsonl` response has `BDP-Cursor`.

```lumen
fn pull(
    channel: unpinned<Channel>,
    request: ReadRequest
  ) -> feed<any>
```

| Parameter | Type | Description |
|---|---|---|
| `channel` | `unpinned<Channel>` | The channel to read — the changefeed or a declared stream. |
| `request` | `ReadRequest` | Where to resume, how much, and the transport (see [ReadRequest](#ReadRequest)). |

**Returns** `feed<any>`

How many requests a pull takes follows the pattern:

- On `page`, each request returns one window. While the `Page` carries a `cursor`, the caller sends another request with `after` set to it.
- On `jsonl`, one request returns a run of values, as many as `limit` allows. While the response carries `BDP-Cursor`, the caller sends another request with `after` set to it.
- On `sse`, one request returns a stream that stays open and delivers values as they come. A dropped connection reconnects with `Last-Event-ID`, which resumes as `after` does.

The end of a finite channel is marked in each pattern's own terms (the table in §2.2).

Choosing between `page<T>`, `jsonl<T>` and `sse<T>`. The transport encoding a caller selects (the `--transport` arm): `page` (windowed JSON pages), `jsonl` (bulk JSON-lines), or `sse` (live SSE). The token mirrors the typed projection — `page<T>` / `jsonl<T>` / `sse<T>`. Only `pull` takes a `transport` (§2.2.1); every other sequence read has one pattern: `export` answers in `jsonl` (§2.2.2), and `enumerate` and `revisions` answer with a `Page`, opening channels that are `pull`ed like any other.

<a id="Transport"></a>

### `Transport`

The transport encoding a caller selects (the `--transport` arm).

> **Normative.** `transport` is a parameter of `pull` only. `enumerate`, `revisions` and `export` take none: each has one pattern, and a `transport` sent to one of them is not read.

> **Normative.** The first answer of `enumerate` and `revisions` is a `Page` ([Page](#Page)), and the `pull` of the channel they open takes any pattern `pull` offers. `export` answers in `jsonl`.

> **Normative.** A response whose representation depends on a request header MUST name that header in `Vary` — at least `transport` and `Accept` on a content-negotiated read, and any `BDP-*` request header a scope reflects in the representation — so a shared cache keyed on the request URI cannot serve one request's representation (a page) in answer to another (a `jsonl` stream). Omitting `Vary` where the representation varies by a request header is NON-CONFORMANT, per RFC 9110 §12.5.5.

> **Normative.** `transport` is carried as the request header `transport`. A scope MAY ALSO honour it as a `?transport=` query parameter; where it does, the header and the query form are ONE parameter — a request supplying both with CONFLICTING values is malformed and faults `400` (`invalid-parameter`). The header is the declared carrier; a client cannot assume the query form is accepted unless it is the one it sent.

> **Normative.** On `pull` (of any channel), an OMITTED `transport` resolves to `page` BEFORE any capability check, so a pull that names no transport MUST NOT fault on transport. `page` is the floor no scope advertises, so a scope that offers neither `jsonl` nor `sse` still answers.

```lumen
type Transport is "page" | "jsonl" | "sse"
```

The input to every primitive that returns a sequence — where to resume, how much, the pattern, and per-item shaping. ONE request type for both ([pull](#pull), [export](#export)), and so for the `pull` of a channel `enumerate` or `revisions` opened; only `pull` reads `transport` (§2.2.1). `after` (a cursor) xor `from` (a fresh ordinal) are mutually exclusive. The target is the op's first parameter, not restated here.

<a id="ReadRequest"></a>

### `ReadRequest`

The input to a primitive that returns a sequence — where to resume, how much, the pattern, and shaping.

> **Normative.** Supplying both `after` and `from` is malformed and faults `400`.

> **Normative.** `from` (an Ordinal) applies ONLY to `pull` — a position in a monotonic stream. `export`, and a `pull` of a channel `enumerate` or `revisions` opened, have no stable ordinals, so each REJECTS `from` with `400` (`invalid-parameter`) and resumes only by `after` (a Cursor). The code is `invalid-parameter`, not `malformed-request`: `from` is in the read's vocabulary TRANSITIVELY — a `ReadRequest` member the read's signature carries — so it is a declared input the op declines, even where the op's own param table omits it.

> **Normative.** A service offering a read MUST HONOR the floor controls it accepts — not merely declare them: `after` (resume from the cursor), `limit` (window the result), and `transport` (encode in the selected transport) — and MUST fault `400` on a malformed value. Silently ignoring a resume cursor or a transport selector — returning the whole set from the start, or the default encoding, as if the param were absent — is NON-CONFORMANT (the silent-failure class, like a dropped `where`). A declared floor param is a promise to act on it.

```lumen
type ReadRequest {
  after?:     Cursor,
  from?:      Ordinal,
  limit?:     integer,
  transport?: Transport,
  filter?:    Filter,
  select?:    selector
}
```

| Member | Type | Description |
|---|---|---|
| `after?` | `Cursor` | Resume at an opaque cursor (exact). |
| `from?` | `Ordinal` | Start at a known ordinal (xor `after`). |
| `limit?` | `integer` | Cap the window size. |
| `transport?` | `Transport` | The pattern `pull` answers in (`page`/`jsonl`/`sse`); no other read takes one. |
| `filter?` | `Filter` | Filter the stream. |
| `select?` | `selector` | Project each event. |

Opaque, transport-independent resume token, bound to one stream and the selection it came from; refused elsewhere. Also the point an export is cut at. On `export` the cursor alone is enough to ask for the next chunk: the request need not repeat the filter, projection or `revisions`. (`enumerate` and `revisions` need no such rule: their selection travels once, and later pages are `pull`ed from the channel they open.)

<a id="Cursor"></a>

### `Cursor`

Opaque, transport-independent resume token, bound to one stream and the selection it came from; refused elsewhere.

> **Normative.** A CURSOR CARRIES ITS SELECTION. On `export`, a cursor carries the selection of the read it came from: the filter (`where`), the projection (`select`, `include`, `omit`, `expand`) and `revisions`. A request that resumes with `after` NEED NOT repeat them; the service continues that selection, so `GET /-/export?after=<cursor>` is a whole next-chunk request. A client SHOULD NOT repeat them. A resuming request that does carry selection parameters MUST carry the selection the cursor came from; one that differs faults `400` (`invalid-parameter`). Two selections are the same when each parameter is equal as a JSON value once decoded: spacing and the order of an object's members do not count, numbers compare by value (`1` equals `1.0`), the order of conditions does count, and a projection's two encodings ([selector](#selector)) are one selector. `limit` and `transport` MAY change from one page to the next. How the cursor carries the selection (a key to a result the service holds, or the selection itself, encoded) is the service's choice; the cursor stays opaque.

```lumen
type Cursor is string
```

<a id="Ordinal"></a>

### `Ordinal`

An event's position in its stream; monotone within one Channel.

```lumen
type Ordinal is integer
```

```
**Windows.** On the `page` pattern every response is a `Page` window `{ items, cursor?, channel?, head? }`:
the sequence is the logical whole, and `Page` is its one-request window, so `pull` returns a
Page, never a bare array. `enumerate` and `revisions` answer with a
[[core.lumen#Page]] too, whose `channel` names the sequence and whose `cursor` marks where
`items` stops; the later windows of that channel are `pull`ed as Pages, so every window has one
shape. `export` is the exception: a bulk backup, it is a `jsonl` stream
framed by `ExportBegin` and `ExportEnd`. A `cursor` resumes AFTER the window's last item
(exclusive and opaque); it is ABSENT at the end of a finite sequence, never a `null` sentinel,
and an infinite one always carries it. With `limit` absent a request returns the whole current
set in one Page, BOUNDED by the service's advertised `maxLimit`: a larger set returns `maxLimit`
items and a resume `cursor`, never an unbounded page. A `limit` ABOVE `maxLimit` CLAMPS the same
way and is NOT a fault, because `maxLimit` is a page ceiling the caller pages past. (Contrast
`limit-exceeded` (`400`), kept for a static bound a request CANNOT page past, such as `maxBatch`
on a write.)
```

## 2.2.2 An aside — `export`, a sequence without a channel

`export` is the one primitive that returns a sequence itself rather than opening a channel. It declares `jsonl<ExportRecord>`: a backup of the scope, framed by `ExportBegin` and `ExportEnd` ([export](#export)). It is finite, and it takes only `jsonl`. A caller may take it in one response, or in several cut by `limit`: each response but the last carries `BDP-Cursor`, and the next request resumes with `after`. It takes the same request as `pull` ([ReadRequest](#ReadRequest)), and its cursor carries the export's selection ([Cursor](#Cursor)), so a resuming request need not repeat it.

## 2.2.3 Writing a channel — push

**Sending a sequence.** Only `jsonl<T>` can be sent. The other patterns describe a sequence the receiver walks, and a service never calls back to its caller, so it cannot walk a sequence the caller holds. A primitive takes at most one `jsonl<T>` parameter, and it is the whole request body: `application/jsonl`, one `T` per line, with no enclosing array or object. The target rides in the path, every other parameter in the query string, and the request context (cause, provenance, metadata) in the request headers of D.5.

`push` and `import` are the two sends, and they follow one pattern:

- The caller drives. It sends a batch; the service accepts a prefix, defers the rest under backpressure, and initiates nothing.
- The reply is an acknowledgement: `acceptedThrough`, `credit`, an optional `retryAfter`, and one result per item ([PushAck](#PushAck), [ImportAck](#ImportAck)).
- The caller re-offers from `acceptedThrough + 1`. A re-offered item that has a position is recognised and reported `Deduped`, so re-offering is harmless.

Where the two differ:

|  | `push` | `import` |
|---|---|---|
| what is sent | `jsonl<PushEvent<T>>` | `jsonl<ExportRecord>` |
| an item's position | the event's own `ordinal`, when the pusher assigns one | `fromOrdinal` plus the record's index in the batch |
| what names the upload | the channel (one logical writer) | a caller-minted `importId` |
| the end | none — a pushed channel is written, not ended, by `push` | the batch that carries `ExportEnd`; its acknowledgement is `complete` |
| acknowledgement | `PushAck` | `ImportAck`, which adds `complete`, `tallies` and the `Conflicted` result |

An event pushed WITHOUT an `ordinal` has no position, so a re-offer of it cannot be recognised and it is appended again. A pusher that may re-send (after a lost reply, say) assigns ordinals.

Append one or more events to a Channel. The pusher offers a batch and the channel accepts what it can take now — `push` is non-blocking: it accepts a prefix, defers the rest under backpressure, and the pusher re-offers from `acceptedThrough + 1`. The pusher owns the pump. A keyed event (carrying a pusher-assigned `ordinal`) is idempotent — a re-push is a benign no-op. `jsonl` body (bulk).

<a id="push"></a>

### `push`

Append one or more events to a Channel.

> **Normative.** Valid on a `sink`/`duplex` channel; a `source`-only channel faults `channel-not-pushable`. A terminal (closed/failed) channel faults; a `single`-cardinality channel caps the batch at one.

> **Normative.** Append is idempotent on `(channel, ordinal)`. A keyed event — one carrying a pusher-assigned `ordinal` — is first-write-wins and immutable: a re-push of that ordinal is a benign no-op success, reported `Deduped`, never a fault. A single logical writer per channel makes pusher-assigned ordinals collision-free. An event with no `ordinal` is appended and the channel assigns one, reported `Accepted`.

> **Normative.** Backpressure rides the acknowledgement, not a reverse stream. The channel accepts a prefix of the batch up to its current admission `credit` (advertised as `window` in discovery), marks the remainder `Deferred`, and returns `acceptedThrough` (the high-water ordinal) with `credit` (how many more it will take now) and an optional `retryAfter`. The pusher holds the deferred tail and re-offers from `acceptedThrough + 1` after `retryAfter`; because re-offer is idempotent, the pusher tracks no per-event acknowledgement. The channel initiates nothing — it only annotates each pusher-initiated call.

> **Normative.** Backpressure — a `PushAck` carrying `credit: 0` and a deferred tail — is soft and temporal, not an error. It is distinct from `limit-exceeded` (`400`), the hard rejection of a request that exceeds a static capability bound (e.g. `maxBatch`), fixed by shrinking the request.

> **Normative.** `push` rides the ACTION FENCE at `POST /{channel}/-/push` ([PathString](#PathString)), consistent with `pull`'s `GET /{channel}/-/pull` and with `call`. A Channel is a `show`-addressable resource, so appending events is an ACTION on that resource, not a write OF it: `put`/`patch` at the bare `/{channel}` replace or amend the channel's own representation, while `POST /{channel}/-/push` appends to its event feed. The fence carries the action and keeps the bare path for the resource's representation.

```lumen
command push(
    channel: unpinned<Channel>,
    events:  jsonl<PushEvent<any>>
  ) -> PushAck
```

| Parameter | Type | Description |
|---|---|---|
| `channel` | `unpinned<Channel>` | The channel to append to — must accept writes (`sink`/`duplex`). |
| `events` | `jsonl<PushEvent<any>>` | One or more events to append, in order; each the channel's `pushSchema` type. |

**Returns** `PushAck` — What [push](#push) returns — the high-water ordinal accepted, a per-event result.

- `events` — One or more events to append, in order; each the channel's `pushSchema` type. A keyed event carries a pusher-assigned `ordinal`.

Single-writer assumption (v0.2): a channel has one logical writer, so pusher-assigned ordinals are collision-free and `(channel, ordinal)` idempotency needs no strategy. A multi-writer channel (ordinals not collision-free) would reintroduce a fault-vs-skip push strategy — an additive, non-breaking extension, out of scope for v0.2.

One event offered to [push](#push). `body` is the payload (the channel's `pushSchema` type — which MAY be any value, not only a record, so `body: T` is deliberately unconstrained); `ordinal`, when present, is the pusher-assigned position that makes the append idempotent (keyed). Absent, the channel assigns the ordinal.

<a id="PushEvent"></a>

### `PushEvent`

One event offered to [push](#push).

```lumen
type PushEvent<T> {
  ordinal?: Ordinal,
  body:     T
}
```

| Member | Type | Description |
|---|---|---|
| `ordinal?` | `Ordinal` | The pusher-assigned position, for a keyed (idempotent) append; absent, the channel assigns one. |
| `body` | `T` | The event payload — the channel's `pushSchema` type. |

What [push](#push) returns — the high-water ordinal accepted, a per-event result, and the backpressure signal (`credit` + optional `retryAfter`). A short `results` with `credit: 0` and a deferred tail is normal flow, not an error.

<a id="PushAck"></a>

### `PushAck`

What [push](#push) returns — the high-water ordinal accepted, a per-event result.

```lumen
type PushAck {
  acceptedThrough: Ordinal,
  results:         [PushResult],
  credit:          integer,
  retryAfter?:     integer
}
```

| Member | Type | Description |
|---|---|---|
| `acceptedThrough` | `Ordinal` | The high-water ordinal durably appended by this call; the pusher re-offers from `acceptedThrough + 1`. |
| `results` | `[PushResult]` | Per offered event, in order — appended, deduped (idempotent re-push), or deferred under backpressure. |
| `credit` | `integer` | How many more events the channel will accept right now (admission credit); `0` means hold and retry. |
| `retryAfter?` | `integer` | How long to wait before re-offering the deferred tail (seconds; maps to HTTP `Retry-After`). |

<a id="PushResult"></a>

### `PushResult`

The fate of one offered event.

```lumen
type PushResult is union {
  Accepted { ordinal: Ordinal }
  Deduped  { ordinal: Ordinal }
  Deferred
}
```

| Variant | Payload | Description |
|---|---|---|
| `Accepted` | `{ ordinal: Ordinal }` | Appended at this ordinal. |
| `Deduped` | `{ ordinal: Ordinal }` | Already present at this ordinal (idempotent re-push) — a benign no-op. |
| `Deferred` | — | Not accepted on this call (backpressure); re-offer after `retryAfter`. |

## 2.2.4 The channel descriptor

A channel is itself a resource. `show` on it reads its descriptor (`rep<Channel>`): what `pull` delivers and `push` accepts, which of the two it allows, how far back a reader can resume, and whether it is finite. Reading or writing its values never changes the descriptor.

A channel-descriptor bead body — its two event schemas, direction, and delivery characteristics. Its resource is `rep<Channel>`.

<a id="Channel"></a>

### `Channel`

A channel-descriptor bead body — its two event schemas, direction, and delivery characteristics.

> **Normative.** `direction` and the two schemas are mutually constraining — `source` ⟺ pullSchema set & pushSchema null; `sink` ⟺ pushSchema set & pullSchema null; `duplex` ⟺ both set.

> **Normative.** A Channel bead's revision does NOT change when events arrive — the bead is not the stream. Appended events ride the channel's own stream, never the changefeed.

> **Normative.** A channel is FINITE or INFINITE, fixed when it is created. An INFINITE channel has no end: another value may always follow. A FINITE channel (`finite: true`) ENDS: after its last value nothing follows, and a reader that has read through it has read the whole sequence. A finite channel that has not yet ended reads as an infinite one does until it ends ([pull](#pull)).

```lumen
type Channel is PackageMember {
  pushSchema?: BeadSchema
  pullSchema?: BeadSchema
  direction:   "source" | "sink" | "duplex"
  retention:   Retention
  cardinality: "single" | "broadcast"
  finite?:     bool
}
```

| Member | Type | Description |
|---|---|---|
| `pushSchema?` | `BeadSchema` | What `push` accepts; null on a source (pull-only). |
| `pullSchema?` | `BeadSchema` | What `pull` delivers; null on a sink (push-only). |
| `direction` | `"source" \| "sink" \| "duplex"` | The advertised facet — source · sink · duplex. |
| `retention` | `Retention` | How far back a cursor can resume. |
| `cardinality` | `"single" \| "broadcast"` | Delivery cardinality — single or broadcast. |
| `finite?` | `bool` | True when the channel ends after a last value; absent or false, it is infinite. |

How far back a cursor can resume; below the floor a cursor faults `cursor-expired` and the reader resyncs (list-bootstrap + follow from head).

<a id="Retention"></a>

### `Retention`

How far back a cursor can resume; below the floor a cursor faults `cursor-expired`.

```lumen
type Retention is union {
  Forever
  Window    { by: "time" | "count" | "size", amount: integer }
  Compacted { window?: Retention }
}
```

| Variant | Payload | Description |
|---|---|---|
| `Forever` | — | Every event is resumable; the stream is never trimmed. |
| `Window` | `{ by: "time" \| "count" \| "size", amount: integer }` | Resumable within a trailing window, bounded by time, count, or size. |
| `Compacted` | `{ window?: Retention }` | Compacted to latest-per-key; an optional window bounds the compacted tail. |

## 2.2.5 Sequences from operations

An operation (§2.3) answers through `call`, and `call` carries one JSON value each way: the arguments in, the outcome out. A sequence type is a wire pattern, not a JSON value, so an operation does not declare `page<T>`, `jsonl<T>`, `sse<T>` or `feed<T>`, as its result or as a parameter: it never returns or receives JSONL, or any other sequence, directly. Those are for primitives.

An operation with a sequence to hand back answers as `enumerate` does: it makes a finite channel that holds the sequence, and answers with a [Page](#Page): the first values and, when more remain, the channel and the `cursor` where those values stop (§2.2.1). The caller pulls on from the cursor, or hands the channel to other code, which pulls it from the beginning. An operation that takes a sequence in takes a `ref<Channel>` and pulls from it.

So an operation can:

- answer with a `ref<Channel>`, alone or beside the first values;
- make the channel it answers with, one per call; a channel that is never pulled is the service's to retire;
- take a `ref<Channel>` as an argument, and pull from it or push to it.

## 2.3 Operations — call

An operation is a declared callable. `call` invokes it; it is the only primitive with the rich Outcome (a user Operation has a declared success/failure in its signature; the data primitives do not).

<a id="Operation"></a>

### `Operation`

An operation-descriptor bead body — the call contract and the behavioural guarantees. Its resource is `rep<Operation>`.

> **Normative.** The effect markers (`pure`/`safe`/`idempotent`/`atomic`) are three-valued — present = a known guarantee, absent = unknown. `pure` ⟹ `safe`; `pure:true` + `safe:false` is a rejectable contradiction. The Lumen surface callable keywords lower to these fields (`fn` ⇒ pure).

> **Normative.** An `Operation` is itself a RESOURCE — `rep<Operation>` ([rep](#rep)) at its path-from-root. `show` on that path yields this descriptor (the `signature` and effect markers), so resolving then reading a callable is meaningful and a scope offering `call` HOSTS its callable operations as resources. Such a callable is TYPICALLY [StorageClass](#StorageClass) `intrinsic` — computed, not an authored stored bead — but it is a resource with a readable representation, not a bare verb; a call-only scope still hosts show-able `Operation` resources, so its resource traits describe them honestly.

```lumen
type Operation is PackageMember {
  signature:       Signature
  pure?:           bool
  safe?:           bool
  idempotent?:     bool
  atomic?:         bool
}
```

| Member | Type | Description |
|---|---|---|
| `signature` | `Signature` | The call contract. |
| `pure?` | `bool` | Known to neither read nor write external state. |
| `safe?` | `bool` | Known not to write (reads allowed); pure ⟹ safe. |
| `idempotent?` | `bool` | Known to be idempotent. |
| `atomic?` | `bool` | Known to commit as a single transaction. deferred to the scheduler. |

Open: define `fn` / `command` at the core level, or leave it to the upper layers (extensions induce it)?

<a id="Signature"></a>

### `Signature`

An operation's call contract — its interface, kept separate from the implementation and the effect markers.

```lumen
type Signature {
  parameters?: [ ParameterDeclaration ]
  success?:    BeadSchema
  failure?:    BeadSchema
  returns?:    { about?: Markdown, metadata?: Metadata }
  creates?:    bool
}
```

| Member | Type | Description |
|---|---|---|
| `parameters?` | `[ ParameterDeclaration ]` | The input record — the operation's parameter declarations. |
| `success?` | `BeadSchema` | The success type (T). |
| `failure?` | `BeadSchema` | The declared failure type (E). |
| `returns?` | `{ about?: Markdown, metadata?: Metadata }` | The return clause as a whole — its description and tool bag. |
| `creates?` | `bool` | Whether the operation mints a resource — informational metadata only. |

- `returns` — The return clause as a whole — its description and tool bag. For `Result<T, E>` it describes the outcome; each failure keeps its error type's own `about`.
- `creates` — Whether the operation mints a resource — informational metadata only; the created resource is returned in the call's declared `success` `Outcome`, NOT via a `201`/`Location`. A `call` success is always `200`.

**The call protocol: correlation, request/reply, result/outcome/problem.**

A correlation token shared down a causal chain — minted at an initiating (often detached) call and propagated unchanged to every call it sets off; `causedBy` points at the parent cause. Correlates all of one initiation's work. See bdp.md §6.

A correlation token naming one call — a node in the call tree; `calledBy` points at the parent call. Distinct from `Cause` (correlation to an initiation) and `Transaction` (the atomic commit). Diagnostic-tier.

A correlation token naming one atomic commit — shared by every change that commits together. Propagated by enlistment, not unconditionally (Required / RequiresNew / detach); crossing a scope forces a new one. See bdp.md §6.

<a id="Cause"></a>

### `Cause`

A correlation token shared down a causal chain.

```lumen
type Cause       is string
```

<a id="CallId"></a>

### `CallId`

A correlation token naming one call — a node in the call tree; `calledBy` points at the parent call.

```lumen
type CallId      is string
```

<a id="Transaction"></a>

### `Transaction`

A correlation token naming one atomic commit — shared by every change that commits together.

```lumen
type Transaction is string
```

<a id="IdempotencyKey"></a>

### `IdempotencyKey`

Caller-chosen key that makes a retried write safe to collapse onto the first effect.

```lumen
type IdempotencyKey is string
```

<a id="Request"></a>

### `Request`

What a caller sends to `call`. `arguments` is a name/value list whose shape the Operation's `parameters` dictate.

```lumen
type Request {
  arguments:      [ { name: string, value: any } ],
  causedBy?:      Cause,
  calledBy?:      CallId,
  provenance?:    CallerProvenance,
  idempotencyKey: IdempotencyKey,
  metadata?:      Metadata
}
```

| Member | Type | Description |
|---|---|---|
| `arguments` | `[ { name: string, value: any } ]` | The positional-by-name arguments, shaped by the Operation's `parameters`. |
| `causedBy?` | `Cause` | The cause that triggered this call (correlation). |
| `calledBy?` | `CallId` | The parent call — its CallId (correlation, diagnostic-tier). |
| `provenance?` | `CallerProvenance` | The caller's part of provenance only — attested principals, message, metadata. |
| `idempotencyKey` | `IdempotencyKey` | Collapses a retried call onto the first effect. |
| `metadata?` | `Metadata` | Opaque per-call sidecar. |

- `provenance` — The caller's part of provenance only — attested principals, message, metadata; never server fields ([CallerProvenance](#CallerProvenance)).

<a id="Reply"></a>

### `Reply`

What a `call` returns — flat, no context wrapper. `outcome` keeps the domain `Result` nested in `Outcome`.

> **Normative.** The `outcome`'s `T` and `E` are those declared by the target Operation's signature (`success` / `failure`); the envelope itself carries `Outcome<any, any>` and is narrowed only at the call site.

```lumen
type Reply {
  outcome:      Outcome<any, any>,
  cause:        Cause,
  callId:       CallId,
  transaction?: Transaction,
  metadata?:    Metadata
}
```

| Member | Type | Description |
|---|---|---|
| `outcome` | `Outcome<any, any>` | What happened — the domain Result or a non-domain fate. |
| `cause` | `Cause` | The cause this call ran under (correlation). |
| `callId` | `CallId` | This call's id (correlation). |
| `transaction?` | `Transaction` | The commit this call belonged to, if any. |
| `metadata?` | `Metadata` | Opaque per-reply sidecar. |

<a id="Result"></a>

### `Result`

A callable's own verdict — succeeded with a value, or failed with its declared error.

```lumen
type Result<T, E> is union {
  success { value: T }
  failure { error: E }
}
```

| Variant | Payload | Description |
|---|---|---|
| `success` | `{ value: T }` | Succeeded, carrying the value. |
| `failure` | `{ error: E }` | Failed with the declared error (E). |

<a id="Outcome"></a>

### `Outcome`

What happened to an invocation — the domain Result, or a non-domain fate.

> **Normative.** The non-domain set (`fault` · `canceled`) is open — a reader MUST tolerate an unrecognized arm, and the GENERATED JSON Schema MUST admit one: a declared-open union lowers to an OPEN schema (its `oneOf` validates an unknown arm — no closed `oneOf`/`enum`, no `unevaluatedProperties` gate), never a closed form. This is the one sanctioned open union: the evolution surface for invocation fates (a closed union cannot gain arms). A domain failure is `Result.failure`; a non-domain failure is `fault`.

> **Normative.** A present `outcome` means the invocation is settled, whichever arm it holds; a transient state (running/waiting) is NOT an arm. Each arm is an open record — a reader MUST ignore a member it does not know. Only `success` means the operation went as intended.

> **Normative.** Wire encoding — `Result` and `Outcome` lower to an INTERNALLY-TAGGED JSON object with a `kind` discriminator: `{ "kind": "success", "value": T }` · `{ "kind": "failure", "error": E }` · `{ "kind": "fault", "problem": Problem }` · `{ "kind": "canceled", "reason"?: string }`. The HTTP status aligns (200 success · 409 the domain failure · the Problem's own status for a fault), but `kind` is explicit in the body so a reader never infers the arm from the status alone.

```lumen
type Outcome<T, E> is union {
  Result<T, E>
  fault { problem: Problem }
  canceled { reason?: string }
}
```

| Variant | Payload | Description |
|---|---|---|
| `Result<T, E>` | — | The domain Result — success \| failure. |
| `fault` | `{ problem: Problem }` | An undeclared failure (NOT an E) — carries a Problem. |
| `canceled` | `{ reason?: string }` | Kill -9 — runs no compensation. `timed_out` is a cancel reason, with the scheduler. |

The closed set of Core problem codes — Appendix D.9's registry AS A TYPE, so it lowers to a JSON `enum` in the generated schema and a consumer DERIVES the register instead of transcribing the prose catalogue. Each has a stable problem-type URI `tag:bdp.dev,2026:problem/<code>` carried in `Problem.type`. Extension codes are declared in their own extensions, not here; a Core+extensions scope's `code` is this set OR an extension's (the extension's own `ProblemCode`), which is why Core's set is closed at the Core level, not open.

<a id="ProblemCode"></a>

### `ProblemCode`

The closed set of Core problem codes — Appendix D.9's registry AS A TYPE.

```lumen
type ProblemCode is "malformed-request" | "invalid-parameter" | "unauthenticated" | "forbidden" | "resource-not-found" | "resource-erased" | "revision-mismatch" | "precondition-failed" | "identity-taken" | "referential-integrity" | "validation-failed" | "cursor-expired" | "request-too-large" | "unsupported-media-type" | "limit-exceeded" | "rate-limited" | "capability-not-supported" | "channel-not-pullable" | "channel-not-pushable" | "temporarily-unavailable"
```

<a id="Problem"></a>

### `Problem`

An RFC 9457 problem document — what a `fault` carries, and the body of a failing response from the data primitives.

> **Normative.** `type`, `title`, `status`, `detail` and `instance` are the RFC 9457 standard members; `code` and `retry` are BDP EXTENSION members (RFC 9457 permits extension members). `type` is a stable, machine-readable problem-type URI identifier (`tag:bdp.dev,2026:problem/<code>`, one per `code` — Appendix D.9), not a bare token. A `tag:` URI (RFC 4151) identifies without being dereferenceable, which RFC 9457 §3.1.1 permits.

> **Normative.** The fault model. Every primitive returns its declared value on success or faults with a Problem — delivered out of band as the HTTP non-2xx response (RFC 9457), never part of the declared return type; a fault is orthogonal to the value. Only `call` additionally carries a declared failure (`Outcome.failure`, HTTP 409) — an operation's own "no". The data primitives have none: a read returns a `rep` or faults. A Problem is the universal fault channel, not the `E` of a `Result`.

> **Normative.** The HTTP status line is the NORMATIVE status of a fault; `Problem.status` is a copy that MUST equal it, and where the two disagree the HTTP status governs — a conformance assertion about a fault's status reads the HTTP status line, not the body member.

```lumen
type Problem {
  type:      AbsoluteUri,
  title:     string,
  status:    integer,
  code:      ProblemCode,
  retry:     "never" | "after-state-change" | "after-delay",
  detail?:   string,
  instance?: AbsoluteUri,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `type` | `AbsoluteUri` | A URI naming the problem type. |
| `title` | `string` | A short human summary. |
| `status` | `integer` | The HTTP status code. |
| `code` | `ProblemCode` | A stable, machine-readable problem code. |
| `retry` | `"never" \| "after-state-change" \| "after-delay"` | Whether a retry can help. |
| `detail?` | `string` | An optional human detail. |
| `instance?` | `AbsoluteUri` | An optional URI for the specific occurrence. |

- `code` — A stable, machine-readable problem code. This Core schema validates exactly the closed [ProblemCode](#ProblemCode) set (the twenty Core codes, Appendix D.9) — it never widens to admit an extension code. Where a scope offers extensions, an extension-owned code appears in this member but is declared and validated by that extension's own `ProblemCode`, not Core's, so a Core+extensions scope's Problem validates against whichever register owns its code (Core's or an extension's), never both at once.
- `...` — RFC 9457 §3.2 extension members. `code` and `retry` are BDP's own; a service MAY add others, so a Problem document is open. Closing it would forbid the extensibility this type's own normative note relies on.

Invoke an Operation. Returns the Outcome directly (200 on success / 409 on a declared failure / Problem status on `fault`). The only primitive with the rich Outcome.

<a id="call"></a>

### `call`

Invoke an Operation.

> **Normative.** Dispatch rule — `call` is a primitive and may fault with a `Problem` like any primitive. A PRE-dispatch failure (unresolvable `operation`, malformed `request`, unauthorized, idempotency-key mismatch) faults as a `Problem` with NO `Outcome`: the operation never ran and nothing is recorded. A POST-dispatch failure rides the `Outcome` (`Result.failure` → 409; `fault { problem }` → the Problem's status; `canceled`). So a bare `Problem` means the call could not run; a `Problem` inside `Outcome.fault` means the operation ran and faulted.

> **Normative.** Addressing — `call` targets an Operation by its path-from-root (its resource id); `operation: ref<Operation>` resolves to that path, and the client does NOT materialize an Operation bead first. There is NO special short call form: any resolvable Operation is callable at its own path-from-root — an INSTALLED package member at its `/sys/packages/<binding>/<name…>` address ([PathString](#PathString)), or a stored / transiently-created operation at its own id. A transient operation is callable the same way and by definition sits OUTSIDE `/sys/packages` (it is not installed), so `/sys/packages` is where installed packages live, never a precondition for `call`. (How a stored operation carries its mounted behaviour is deferred — the speculative `implementation` carrier was removed from [Operation](#Operation) this increment, re-addable non-breaking once the stored-operation story is specced.)

> **Normative.** SUCCESS STATUS. A synchronous `call` that succeeds returns `200` carrying the `success` `Outcome` — ALWAYS `200`, even when the operation mints a resource. An operation whose [Operation](#Operation) `creates` is true returns the created resource (its `ref` / representation) INSIDE the success `Outcome`, never via a `201` / `Location`; `creates` is descriptive metadata, not a status selector. A client branches on the `Outcome` arm, not on `200`-vs-`201`. `call` never returns a `Location`.

> **Normative.** CALLER CREDENTIAL TERMINATES AT THE SERVICE. `call` does NOT forward the caller's credential to a system the operation fronts: a BDP service authenticates to any upstream under its OWN identity. The caller's identity propagates only as attested [CallerProvenance](#CallerProvenance) (the `provenance` part of a [Request](#Request)), never as a relayed token. Per-caller end-to-end delegation — passing the caller's own credential through to an upstream — is a future capability, deferred to 0.2.4.

> **Normative.** AN OPERATION MAY RETURN A CHANNEL. An operation whose result is a sequence MAY deliver all or part of it through a channel the service creates for that call, naming the channel in its result with a `ref<Channel>`; the caller reads it with `pull` ([pull](#pull)). Such a channel is a `source`, is `finite` ([Channel](#Channel)) and is `ephemeral` ([StorageClass](#StorageClass)), so it is never exported. A position it has delivered is fixed: a later read of that position delivers the same item, at the same place in the sequence.

> **Normative.** ENDED IS NOT RETIRED. A finite channel that has ended stays readable until the service retires it: a read after the end delivers nothing and carries no resume position (on `page`, an empty `Page` with no `cursor`). The service MAY retire a channel an operation returned once it has ended, or when it has gone unread for a time the service chooses; a `pull` of a retired channel faults `resource-erased` (`410`), and the caller invokes the operation again.

```lumen
fn call(
    operation: ref<Operation>,
    request:   Request
  ) -> Reply
```

| Parameter | Type | Description |
|---|---|---|
| `operation` | `ref<Operation>` | The operation to invoke (see [Operation](#Operation)). |
| `request` | `Request` | The call input — arguments, idempotency key, and cause (see [Request](#Request)). |

**Returns** `Reply` — What a `call` returns — flat, no context wrapper. `outcome` keeps the domain `Result` nested in `Outcome`.

# 3. Primitives — the uniform set

Dispatch is implicit: a request routes to the target resource. Beads take client CRUD (create/put/patch/delete/enumerate/revisions); the three model-specific primitives live with their models (§1.2 `show`, §2.2 `pull`/`push`, §2.3 `call`). This section is the uniform write/read surface over any resource, then the export & change-notification cluster.

**The HTTP route table** (relative to a scope's base URL). Each primitive's `openapi.pathItem` (resource / scope / channel / operation) resolves to a concrete route below. The URL space has three parts:

- **an id space** — a resource is `/{id}`, where `{id}` is a free, slash-bearing string;
- **noun roots** — `/sys/*` for in-band system RESOURCES (addressed and read with `show`, e.g. `/sys/changes`, `/sys/capabilities`) and `/bdp/*` for the protocol's own fixed routes & artifacts (`/bdp/openapi` — static artifacts only);
- **the ACTION FENCE `/-/`** — a bare `-` segment separates a resource id (left) from a protocol action or projection (right). The fence (NOT a `:verb` suffix) is what carries actions, because an id is a free string: a `:` has URL-reference scheme ambiguity and the fleet's ids already bear colons (timestamp ids). At the scope root the left side is empty, so `/-/enumerate`, `/-/create` are scope actions. The fence is parsed on the RAW path (pre-decode) as the LAST `/-/`; the right side is validated against the closed, fence-free action set (else 404), and an id with a literal `-`-only segment is percent-encoded (`%2D`) — a write minting an unencoded bare `-` segment is refused — so no `%2D` forges the fence.

So `GET /` is free to be the discovery signpost, and nothing collides with an id.

| primitive | method | route | notes |
|---|---|---|---|
| discovery | `GET` | `/` | → `ServiceDescriptor` (the signpost; links mirrored in a `Link` header) |
| discovery | `GET` | `/sys/capabilities` | live, per-deployment `Capabilities` (a `show` on a `/sys` bead) |
| discovery | `GET` | `/bdp/openapi` | the static OpenAPI contract (RFC 8631 `service-desc`) |
| show | `GET` | `/{id}` | `?include=`/`?omit=`/`?expand=` (or `?select=`) projection; `?revision=` time-travel |
| enumerate | `GET` | `/-/enumerate` | enumerate the scope → a `Page` (the first resources, the channel holding them all, and where they stop) |
| create | `POST` | `/-/create` | body = the rep (`body: any`); fail-if-exists → `identity-taken` |
| put | `PUT` | `/{id}` | `If-Match` (OCC) · `If-None-Match: *` (create-if-absent) · `?precondition=` (state guard) |
| patch | `PATCH` | `/{id}` | `json-patch+json` body · `If-Match` · `?precondition=` |
| delete | `DELETE` | `/{id}` | `If-Match` · `?precondition=` |
| revisions | `GET` | `/{id}/-/revisions` | the resource's history → `Page` |
| call | `POST` | `/{opPath}/-/call` | invoke an operation → its `Reply` |
| pull | `GET` | `/{channel}/-/pull` | read a Channel's events, e.g. `/sys/changes/-/pull` (changefeed) |
| push | `POST` | `/{channel}/-/push` | append jsonl to a sink/duplex Channel's feed |
| export | `GET` | `/-/export` | bulk scope serialization → JSONL (scope action) |
| import | `POST` | `/-/import` | bulk load ← JSONL → `ImportAck` (resumable; scope action) |

```
`push` is NOT the stdlib `batch`: it appends to a Channel. A read whose query string
overruns the URL budget MAY re-send under the fence as a body-form POST (`/-/enumerate`,
`/{id}/-/show`) carrying the `ReadRequest`, and an over-budget write guard MAY spill to
`POST /{id}/-/{put|patch|delete}` carrying an `Envelope` — body-form spill is OPTIONAL
and advertised (a minimal scope rejects over-budget with `request-too-large`). See Appendix D.
```

Discovery, not tiers (§3.3): a scope advertises WHICH primitives it offers, à la carte. The mandatory floor is `show`, the `GET /` ServiceDescriptor, and a readable `/sys/capabilities`; every other primitive is present iff advertised. A request for an un-offered primitive is refused `capability-not-supported`.

Discovery is served by well-known TYPED artifacts, composed by the reader — there is no separate flat "capabilities document":

- `GET /` → a `ServiceDescriptor` ([ServiceDescriptor](#ServiceDescriptor)): a thin signpost (protocol version, the scope's identity/base, typed `links`); it does NOT embed capabilities.
- `GET /sys/capabilities` → a `show` of the `/sys/capabilities` bead: its `rep<Capabilities>` envelope, whose `body` is the scope's `Capabilities` ([Capabilities](#Capabilities)) — `{ core, scope }`, the base (`core`) primitive advertisements and the scope-wide traits (`scope`). THIS is the live capability document, and it advertises the CORE surface only.
- `GET /bdp/openapi` → the static OpenAPI contract.

The installed nominal TYPE, OPERATION and CHANNEL surface is NOT discovered through Core. Core defines the primitives, the `GET /` signpost and `/sys/capabilities`; a typed catalog of the types, operations and channels a scope installs — and how they come to be installed — is a stdlib profile's concern, published in a later RC, not Core's. A primitive is supported iff its capability is present in `Capabilities`.

Error model: a data primitive returns its success value and faults with a Problem. Writes return a pinned ref; reads a rep; `delete` a tombstone Rev. (Ruling §0.8.)

## 3.1 Write & read the resource store — create, put, patch, delete, enumerate, revisions

A caller-proposed identity at `create` ([CreateCaps](#CreateCaps) `clientProposedId`). A TAGGED shape so the two arms are unambiguous on the wire — a reader branches on `kind`, never inferring from which field is present. Absent, the server assigns the id.

<a id="RequestedId"></a>

### `RequestedId`

A caller-proposed identity at `create` ([CreateCaps](#CreateCaps) `clientProposedId`).

```lumen
type RequestedId {
  kind:  "exact" | "prefix",
  value: string
}
```

| Member | Type | Description |
|---|---|---|
| `kind` | `"exact" \| "prefix"` | Which arm — `exact` proposes `value` as the id verbatim (fail-if-exists ⇒ `identity-taken`). |
| `value` | `string` | The exact id (`kind = "exact"`) or the prefix to mint a leaf under (`kind = "prefix"`). |

- `kind` — Which arm — `exact` proposes `value` as the id verbatim (fail-if-exists ⇒ `identity-taken`); `prefix` asks the server to mint a fresh leaf under `value`.

Admit a new Bead at `POST /-/create` (under the action fence; the bare root `GET /` is the ServiceDescriptor). Caller-proposed id optional; fail-if-exists → `identity-taken` (409). Returns the created resource's pinned `ref` (rev = the minted revision); its URL in `Location`. (Create-if-absent at a known id is `put` with `ifAbsent` / `If-None-Match: *`, not `create`.)

<a id="create"></a>

### `create`

Admit a new Bead at `POST /-/create` (under the action fence; the bare root `GET /` is the ServiceDescriptor).

> **Normative.** `create` input is closed — an envelope member Core does not define is refused, not ignored (this does not reach inside `body`/`metadata`, which Core does not interpret). An id already in use, PERMANENTLY retired (under a `reusable` id model a retired id MAY be reminted — [IdModel](#IdModel) — so a later `create` at it succeeds), or — when `aliases` is advertised — held by a live alias ([Alias](#Alias)), is refused with `identity-taken`; an unrequested server-minted id likewise avoids live alias names. `clientProposedId` advertises that `requestedId` is honored but does NOT distinguish its [RequestedId](#RequestedId) arms: a scope advertising it MAY support a subset — `exact` but not `prefix`, say — and declines an unsupported arm `400` (`invalid-parameter`) naming it, so a client discovers per-arm support only by proposing. That is the single bool's one accepted cost; a scope that mints under a prefix and one that does not both advertise `clientProposedId: true`.

> **Normative.** IDEMPOTENT CREATE. When `CreateCaps.idempotencyKey` is advertised, `create` honors an `Idempotency-Key` request header — an opaque client string: within a scope-defined replay window, a repeat carrying the same key returns the ORIGINAL result (the same created resource's pinned `ref`), never a second resource and never `identity-taken`. A scope that does not advertise it MAY ignore the header (best-effort). `import` needs no such key — its resume idempotency is per-record `(session, ordinal)` ([import](#import)) — and `call` carries its key in the request body (`Request.idempotencyKey`), not this header. Idempotent create at a KNOWN id needs no key at all: it is `put` under `If-None-Match: *` ([put](#put)).

```lumen
command create(
    scope:        Scope,
    requestedId?: RequestedId,
    type:         PathString,
    authority?:   Authority,
    body:         any,
    metadata?:    Metadata,
    idempotencyKey?: IdempotencyKey
  ) -> pinned<any>
```

| Parameter | Type | Description |
|---|---|---|
| `scope` | `Scope` | The scope to create the resource in. |
| `requestedId?` | `RequestedId` | Caller-proposed identity (no rev yet) — the tagged [RequestedId](#RequestedId). |
| `type` | `PathString` | The bead's type path (e.g. `issue/task`). |
| `authority?` | `Authority` | The authoritative body that defines `type`. Caller may supply; absent, the server resolves it from `type`. |
| `body` | `any` | The bead's body — the domain payload (`any` at core; the typed `body: T` is the extension-level view). |
| `metadata?` | `Metadata` | Optional open sidecar the protocol does not interpret. |
| `idempotencyKey?` | `IdempotencyKey` | Optional client replay key → `Idempotency-Key` header (see the idempotent-create normative). |

**Returns** `pinned<any>`

- `requestedId` — Caller-proposed identity (no rev yet) — the tagged [RequestedId](#RequestedId): an exact id, or a prefix the server mints a leaf under. Absent, the server assigns the id. Carried in the `create` body.
- `body` — The bead's body — the domain payload (`any` at core; the typed `body: T` is the extension-level view). The CLI lowers property flags into this record.
- `idempotencyKey` — Optional client replay key → `Idempotency-Key` header (see the idempotent-create normative). Honored iff `CreateCaps.idempotencyKey`.

Upsert / remember — idempotent full-state write. Create-or-replace; the lifecycle effect (create vs update) is what the changefeed reports. Returns the written pinned `ref` (rev = the new revision).

<a id="put"></a>

### `put`

Upsert / remember — idempotent full-state write.

> **Normative.** `put` replaces resource state wholesale (a full-state write), NOT a merge.

> **Normative.** A full-state write that changes nothing succeeds, keeps the revision, records no provenance, and produces no event; the reply carries no `transaction`.

> **Normative.** `put`'s input is CLOSED, as `create`'s is ([create](#create)): an envelope member Core does not define is refused `400` (`invalid-parameter`), not ignored (this does not reach inside `body`/`metadata`, which Core does not interpret). A member Core DOES define that is read-only or service-set — a `computed`/`readonly` body property or a service-set envelope member ([rep](#rep)) — supplied on `put` is IGNORED, never faulted, so a `show` → `put` round-trip of a whole representation stays safe. `requestedId` ([RequestedId](#RequestedId)) is the one `WriteBody` member that is neither: it is a `create`-only input, NOT a representation member — a `show` never returns one, so no round-trip carries it — and on `put` the URL is authoritative. Supplied on `put` it is therefore REFUSED `400` (`invalid-parameter`), NOT ignored: a client that confuses which operation proposes an identity is told, rather than silently obeyed-then-dropped.

> **Normative.** WRITE GUARDS ARE PRECONDITIONS, NEVER BODY. A guard rides the request line (a header or the query string), never the payload — so a `put` body stays exactly the resource representation and a `patch` body stays exactly the JSON Patch, unwrapped and correctly typed. Three guards, carried by `put`, `patch` and `delete` (`put` also carries the second): (1) `ifRevision` → `If-Match: "<Rev>"` (the `Rev` as a double-quoted strong entity-tag, RFC 9110 §8.8.3), the optimistic-concurrency / revision guard — a stale value makes no change and faults `revision-mismatch` (412); (2) `ifAbsent` → `If-None-Match: *`, create-if-absent — the write applies only if nothing is there, else faults `identity-taken` (409 — the same status as a `create` collision, so a client has one id-taken handler) (`put` only); (3) `precondition` → `?precondition=<Filter>`, a STATE guard — the write applies only if the current resource satisfies the Filter, else faults `precondition-failed` (412). The state guard is the same flat-AND [Filter](#Filter) grammar `enumerate` uses, projected onto the query string exactly like a read filter. A guard too large for the URL budget MAY spill to an OPTIONAL, advertised `query`-tier body-form (`POST /{id}/-/{put|patch|delete}`, media type `application/vnd.bdp.envelope+json`) carrying an [Envelope](#Envelope) — `{ precondition?, representation }` for put (the FULL representation, never a bare body), `{ precondition?, patch }` for patch, `{ precondition? }` for delete — the one place an envelope appears; the `If-Match`/`If-None-Match` guards keep riding their headers, and a scope that does not advertise spill rejects an over-budget guard with `request-too-large`. See Appendix D. There is no revision-keyed read cursor: streaming reads resume by `after` (Cursor) xor `from` (Ordinal); a specific revision is read by `show` under `?revision=`.

> **Normative.** REVIVE. `revive` (`?revive=true`, CLI `--revive`) brings a deleted resource back. On a deleted id, `put` with `revive` mints a new live revision continuing the same history: the tombstone's revision is its `previousRevision`, and its `inception` is `revive`. Without `revive`, a `put` on a deleted id still faults `410`, so nothing is revived by accident. On a live or never-used id, `revive` is an ordinary `put`, so adding is one request in every case. Only `put` revives: `patch` cannot (a tombstone's body is `null`, so there is nothing to patch against), and `create` at a deleted id still faults `identity-taken`. A revive is a full `put`, so it MAY set a different `type` or `authority`, exactly as a `put` on a live resource may. The changefeed reports a revive as `Created`, not `Updated` ([ChangeEvent](#ChangeEvent)): a consumer that dropped the resource on `Deleted` admits it again, and the post-image's `inception: revive` tells it from a fresh create. A `precondition` sent with `revive` on a deleted id is evaluated against the tombstone, as against any current state: its `body` is `null`, so a condition on a body field sees it absent — `missing` matches, and every other arm no-matches and faults `precondition-failed` (412). A scope offering it advertises [PutCaps](#PutCaps) `revive: true`; a `revive` on a scope advertising `false` faults `400` (`invalid-parameter`), as any declared option advertised `false` does.

```lumen
idempotent command put(
    resource:    unpinned<any>,
    type:        PathString,
    authority?:  Authority,
    body:        any,
    metadata?:   Metadata,
    ifRevision?: Rev,
    ifAbsent?:   bool,
    precondition?: Filter,
    revive?:     bool
  ) -> pinned<any>
```

| Parameter | Type | Description |
|---|---|---|
| `resource` | `unpinned<any>` | The resource to write — its id; a `rev` here faults `400` (`invalid-parameter`), never ignored. |
| `type` | `PathString` | The bead's type path. |
| `authority?` | `Authority` | The authoritative body that defines `type`. Caller may supply; absent, the server resolves it from `type`. |
| `body` | `any` | The full new body — `put` replaces state wholesale (`any` at core; typed `body: T` at the extension level). |
| `metadata?` | `Metadata` | Optional open sidecar the protocol does not interpret. |
| `ifRevision?` | `Rev` | Revision guard → `If-Match`. Apply only if this matches the current revision. |
| `ifAbsent?` | `bool` | Create-if-absent guard → `If-None-Match: *`. Apply only if no resource exists at the id; else `identity-taken` (409). |
| `precondition?` | `Filter` | State guard → `?precondition=`. |
| `revive?` | `bool` | Bring a deleted resource back → `?revive=true`. On a live or unused id, an ordinary `put`. |

**Returns** `pinned<any>`

- `body` — The full new body — `put` replaces state wholesale (`any` at core; typed `body: T` at the extension level). On the wire the request payload is the full representation (`type` + `authority?` + this `body` + `metadata?`); the guards below are request metadata, never part of it.
- `precondition` — State guard → `?precondition=`. Apply only if the current resource satisfies this Filter; else `precondition-failed`. Rides the query string, not the body.

Note: a separate id proposal was folded into the `resource` ref. The guards (ifRevision/ifAbsent/precondition) are request metadata — headers and the query string — so the body is only ever the resource. See the guard rule above.

Whether a write "changes nothing" is decided as [Rev](#Rev) states: the representation is equal as a JSON value to the current one. Stored bytes never decide it.

JSON Patch over the resource representation, ROOT-addressed (`/body/…`, `/metadata/…`, `/type`, `/authority`). The immutable envelope (`/id`, `/provenance`, `/createdAt`, `/storageClass`, `/retired`) and any property declared `computed` or `readonly` are read-only — a patch that touches one faults. Guards ride the request line (`If-Match` for `ifRevision`; `?precondition=` for a state guard), so the body stays exactly the JSON Patch. Returns the patched resource's pinned `ref`. (JSON Patch is the base format; a richer patch format is an advertised capability.)

<a id="patch"></a>

### `patch`

JSON Patch over the resource representation, ROOT-addressed (`/body/…`, `/metadata/…`, `/type`, `/authority`).

> **Normative.** A failed JSON Patch `test` operation faults `precondition-failed` (412) — a `test` IS a state precondition, so it reuses the code `patch` already declares for its `?precondition=` guard. No new `ProblemCode` and no new HTTP status (NOT a `422`/`expectation-mismatch`): a client has one `precondition-failed` handler for both the `?precondition=` filter and an inline `test`.

> **Normative.** A patch whose path names an envelope member (`/id`, `/provenance`, `/createdAt`, `/storageClass`, `/retired`), the whole-document root (`""`), or a property declared `computed` or `readonly` faults — for ANY JSON Patch operation, and for the `from` pointer of `move`/`copy` — whatever the implementation's patch document contains. The protection is on the ACCESS-MODE CONTRACT of the resulting representation, not the literal path set: a patch that would ADD, CHANGE or REMOVE any non-settable member (a `computed`/`readonly` property or a service-set envelope member) faults EVEN WHEN no operation names it directly — as when `replace`/`remove` targets an ANCESTOR (such as `/body` or `/body/settings`) whose value carries or drops a nested non-settable member, or a `move`/`copy` lands one. A service MUST validate against the representation the patch would produce, never only the paths it mentions; the fault is `400` (`invalid-parameter`), as for a forged non-settable member on `create`.

```lumen
command patch(
    resource:    unpinned<any>,
```

| Parameter | Type | Description |
|---|---|---|
| `resource` | `unpinned<any>` | The resource to patch (its current revision). |

Resolved: `type` / `authority` are mutated by patching `/type` / `/authority` at root — no distinct arguments. Root-addressing means a layout change never changes this signature.

- `patch` — The JSON Patch to apply — root-addressed over the rep (`/body`, `/metadata`, `/type`, `/authority`; the rest is read-only). This IS the request payload (`application/json-patch+json`); the guards below are not part of it.
- `precondition` — State guard → `?precondition=`. Apply only if the current resource satisfies this Filter; else `precondition-failed`. Rides the query string, not the body.

A patch that leaves the representation equal as a JSON value to the current one changes nothing, so it mints no revision and produces no event ([Rev](#Rev)). Stored bytes never decide it.

Retire a Resource, minting a final (tombstone) revision. Idempotent. A `dangle`-typed inbound reference tolerates the tombstone; a `cascade`-typed structural dependent is REAPED (under `cascade`) or RESTRICTS the delete (`referential-integrity`, 409) — see [rel](#rel). `dryRun` previews the outcome without committing. Returns a [DeleteResult](#DeleteResult) (the tombstone `rev` plus any cascade), not a representation.

<a id="delete"></a>

### `delete`

Retire a Resource, minting a final (tombstone) revision.

> **Normative.** Wire body — a bare `Rev` return (any `-> Rev` callable, such as `removeDependency`) lowers to a minimal self-describing object `{ "rev": <Rev> }`, NOT a raw JSON string; the `ETag` header mirrors it. `delete` is NOT a bare-`Rev` return: it lowers to a [DeleteResult](#DeleteResult) (a superset of `{ "rev": … }`) whose `rev` member the `ETag` mirrors, and which is absent under `dryRun`.

> **Normative.** Delete is not erasure — a deleted resource's id stays accounted for, and its tombstone revision is kept with the delete's provenance (naming the last live as `previousRevision`). Keeping that tombstone revision is revision-dependent, so it relaxes under `unversioned` ([RevisionModel](#RevisionModel)); the id accounting does not relax with it. A non-cascading delete touches exactly one resource and does nothing else; it changes no identifier and no type. A `cascade` delete is the one declared exception ([rel](#rel), and the `cascade` normative below): it additionally reaps `cascade`-typed structural dependents, and even then changes no identifier and no type of any resource it retires.

> **Normative.** Whether the retired id may be minted again is the scope's declared id model ([IdModel](#IdModel)), not a property of `delete`: under `permanent` the id is never reused for a different resource (the deleted resource may return as itself by `put` with `revive`, [put](#put)), under `reusable` it may be. These are three separate obligations — id accounting, the tombstone revision, and id permanence — and only the second is revision-dependent.

> **Normative.** `delete` is idempotent on an EXISTING resource, not total. Deleting a resource that is already retired is the idempotent case: it returns the same tombstone `Rev` and does not fault, which is why `delete` alone among the writes declares no `410`. Deleting an id that NEVER existed is a different case and faults `404`, because an absent target is not a resource to retire: there is nothing for `delete` to act on, and the declared `404` has no other producer the caller can observe as distinct — an authorization-hidden resource ([show](#show)) is reported identically to a never-existed one, deliberately indistinguishable rather than a second observable producer. Retiring an id is a consequence of retiring a resource, never a way to reserve or deny one — so `delete` MUST NOT mint a tombstone for an id it did not retire. That prohibition stands on the sentence before it and not on any implementation's behaviour; note only as a consequence of violating it that under `permanent` ([IdModel](#IdModel)) a minting `delete` would let any caller able to delete permanently spend any id in the space, since `create` at that id would then fault `identity-taken` for ever.

> **Normative.** `delete`'s idempotency is UNCONDITIONAL; only its `404`'s reachability varies, and it varies with whether the scope can tell the two cases apart. A `permanent` scope retains a record of every retirement (the retired-id accounting, [IdModel](#IdModel)) and MUST fault `404` for an id that never existed. A `reusable` scope retains no such record — and keeps no tombstone revision either, since `reusable` ⇒ `unversioned` ([ScopeCapabilities](#ScopeCapabilities)) — so for it "already retired" and "never existed" are the same state: it answers the idempotent success, and its `404` is simply unreachable, exactly as a write's `410` is unreachable under `reusable`. Idempotency sits on the unconditional side because a fault that no scope can produce costs nothing, while a guarantee that varies by model forces every client to learn a scope's models before it can act. It is NOT justified by retry safety, and must not be read as making a `delete` retry safe.

> **Normative.** A write that TARGETS a retired resource faults `410 Gone`, so `put` and `patch` both declare it alongside `show`. It is distinct from its two neighbours: a never-retired missing id is `404`, and CLAIMING a spent id is `identity-taken` (409). On `put` the 409 is the **`ifAbsent` guard's** fault, never the operation's — every `put` is id-rooted (`PUT /{id}`), so rooting cannot discriminate and the guard is what does: a bare `put` targets the resource, so a retired target is `410`, while a `put` under `If-None-Match: *` asserts the id is free, so a spent id is `409` — the same status as a `create` collision, keeping one id-taken handler for the claiming path. Updating what is gone and claiming an identity that is spent are different faults, and on `put` the guard is what tells them apart. `put` declares no `404` because an absent id is not an error for it: `put` creates. Like `show`'s 410, a write's 410 is reachable only under `permanent`; under `reusable` a retired id is simply absent, so the write sees `404` or creates.

> **Normative.** Delete does not rewrite a resource holding a `dangle`-typed reference, so a `dangle` inbound reference may dangle. A reference that pins a revision (`rev` present) still resolves — revisions are immutable, and a deleted resource's history is kept — so only an unpinned `dangle` inbound reference dangles: resolving it (`show`) returns the current state, now the tombstone, and faults `410 Gone`. A `cascade`-typed structural dependent is the exception ([rel](#rel)): it does NOT dangle — `delete` reaps it under `cascade`, or faults `referential-integrity` (409) without `cascade`. Tracking SOFT inbound pins to restrict on them (beyond the structural `cascade` disposition) remains an advertised capability, not base.

> **Normative.** `cascade` chooses the fate of `cascade`-typed structural dependents ([rel](#rel)) when their endpoint is retired, and ONLY those — a `dangle`-typed reference is never affected by it. Absent or `false`, `delete` RESTRICTS: if any UNPINNED `cascade`-typed dependent would be left pointing at the tombstone, the delete commits NOTHING and faults `referential-integrity` (409). A `cascade`-typed structural ref that PINS a revision does not participate — like a pinned `dangle` ref (the reference-resolution normative above) it resolves to an immutable revision and never dangles, so it neither restricts nor is reaped; only an unpinned `cascade`-typed dependent does. `true` REAPS every such dependent, transitively over `cascade`-typed edges, each listed in [DeleteResult](#DeleteResult) `cascaded`; reaping a dependent mints its own tombstone and is itself subject to this rule. Offering `cascade` is an advertised capability ([DeleteCaps](#DeleteCaps)); a scope that does not advertise it faults `invalid-parameter` (400) on a `cascade=true` request — `cascade` is an advertised-false optional capability, refused like any such option (the advertised-false-guard rule), NOT an un-offered primitive (`capability-not-supported` is reserved for a primitive a scope does not offer at all). A scope that advertises neither `cascade` nor integrity enforcement lets every reference dangle.

> **Normative.** `dryRun: true` computes the full outcome WITHOUT committing — no tombstone is minted, no dependent is reaped, and the reply is a [DeleteResult](#DeleteResult) with `rev` ABSENT and `cascaded` carrying the dependents that WOULD be reaped (unpinned, since no `Rev` exists). A `dryRun` under restrict (`cascade` absent/`false`) reports the would-reap set rather than faulting `referential-integrity`, so the preview stays usable to decide whether to re-issue with `cascade`. Offering `dryRun` is an advertised capability ([DeleteCaps](#DeleteCaps)).

```lumen
idempotent command delete(
    resource:    unpinned<any>,
    ifRevision?: Rev,
    precondition?: Filter,
    cascade?:    bool,
    dryRun?:     bool
  ) -> DeleteResult
```

| Parameter | Type | Description |
|---|---|---|
| `resource` | `unpinned<any>` | The resource to retire (its current revision). |
| `ifRevision?` | `Rev` | Revision guard → `If-Match`. Delete only if this matches the current revision. |
| `precondition?` | `Filter` | State guard → `?precondition=`. |
| `cascade?` | `bool` | Cascade intention → `?cascade=`. |
| `dryRun?` | `bool` | Dry run → `?dryRun=`. |

**Returns** `DeleteResult` — The wire body of [delete](#delete) — a SUPERSET of [RevResult](#RevResult).

- `precondition` — State guard → `?precondition=`. Delete only if the current resource satisfies this Filter; else `precondition-failed`. Direct `DELETE` carries the guard on the request line; an over-budget delete guard MAY use the advertised POST spill (an `Envelope` with `precondition` only, no body).
- `cascade` — Cascade intention → `?cascade=`. Absent/`false` = RESTRICT: fault `referential-integrity` (409) if a `cascade`-typed structural dependent would be left ([rel](#rel)). `true` = REAP those dependents transitively, reported in [DeleteResult](#DeleteResult) `cascaded`. A `dangle`-typed reference is unaffected either way. Advertised ([DeleteCaps](#DeleteCaps) `cascade`); a scope that does not advertise it faults `invalid-parameter` (400) on `cascade=true` (an advertised-false optional capability, not an un-offered primitive).
- `dryRun` — Dry run → `?dryRun=`. `true` computes the full outcome — the tombstone that WOULD be minted and the cascade that WOULD be reaped — WITHOUT committing: nothing is retired, `DeleteResult.rev` is absent, and `cascaded` is the projection. Advertised ([DeleteCaps](#DeleteCaps) `dryRun`).

```
`delete` returns a [[core.lumen#DeleteResult]] (a superset of `RevResult`), not a bare
tombstone `Rev`: a delete may retire more than its target (a `cascade`), and a `dryRun`
mints no `Rev` at all, so a `{ rev }` body cannot carry the outcome. The `ETag` header
mirrors `DeleteResult.rev` when present; a tombstone itself has no typed representation to
return (`retired: true`, `body: null`) and is reachable by pinning that `Rev`.
```

> **Open** — the CLIENT side of the recycled-id retry. A `reusable` scope must now > advertise a guard on `delete` ([IdModel](#IdModel)), so the mechanism is always > there; what is not yet stated is whether a client retrying a `delete` under `reusable` > MUST use it. Offering a guard does not oblige anyone to reach for it, and an unguarded > retry stays unsafe: A deletes X, the response is lost, B legitimately takes the freed > id, and A's retry destroys B's resource — reporting success, so A cannot learn it from > the result. `delete`'s idempotency makes the STATUS stable, never the effect. The > obligation would sit beside the reference rule in [IdModel](#IdModel). Note that on a > `reusable` scope the guard is the ONLY such instrument: the parallel safety net for a > reference, a pinned revision, does not exist there, because `reusable` requires > `unversioned` ([ScopeCapabilities](#ScopeCapabilities)). That makes the question sharper, not > softer — there is nothing else for a careful client to reach for.

Enumerate the scope: its first current resources matching `where`, ordered by `sort` and projected by `select`, and a channel holding them all. `GET /-/enumerate`, with `POST` to the same address when the parameters outgrow the URL. Beside `GET /` (discovery), it is the scope's bootstrap read.

<a id="enumerate"></a>

### `enumerate`

Enumerate the scope — its first matching resources, and a channel holding them all.

> **Normative.** A CHANNEL FACTORY. `enumerate` answers with a [Page](#Page): the first matching members in `items` and, when more remain, a `channel` holding EVERY match from the first, read with `pull` ([pull](#pull)), with a `cursor`, the position in that channel just after `items`. The caller continues with `pull` and `after` set to that cursor; a `pull` with no `after` starts at the channel's first member. The channel is a `source`, is `finite` and is `ephemeral`, as an operation's result channel is ([call](#call)): a position it has delivered is fixed, and it ends after its last member. A `pull` after the end reads empty, and a `pull` from the beginning or from a cursor it issued reads as before, until the service retires the channel, after which a `pull` of it faults `410` (`resource-erased`). When every match fits in `items`, the answer names no channel and no cursor. `limit: 0` asks for no members: `items` is empty, the answer always names a channel, and it carries no cursor. The service SHOULD do no work for the channel until it is first read. The `channel` reference's `id` is the channel's resource id: the caller reads it at `/{id}/-/pull`.

> **Normative.** THE SELECTION TRAVELS ONCE. `where`, `sort` and the projection are sent on the `enumerate` request and checked there; a fault in any of them is raised by `enumerate`, never by a later `pull`. Every member the channel delivers matches that `where`, follows that order and carries that projection. A `pull` carries only a position and a window size.

> **Normative.** An `enumerate` answer MUST carry `Cache-Control: no-store`: each request opens its own channel, so a cached answer would name a channel opened for another caller. `enumerate` changes no resource, so it is safe and is served by `GET`.

> **Normative.** A scope that offers `enumerate` offers `pull` on the channels its enumerations open, even where it offers no other channel.

> **Normative.** The members are the scope's current resources; a retired resource is not one. Each is a representation ([ProjectedResource](#ProjectedResource)) shaped by the request's projection, the full representation when there is none. Absent a `sort`, members come in an order the service chooses and keeps for that enumeration.

> **Normative.** `where` and `sort` may name any member of the resource as it is read, `computed` members included (§1.8); so may `export`'s `where`. A computed member is matched and ordered on its current derived value. A scope that cannot evaluate a condition or a sort key on a particular computed member declines it `400` (`invalid-parameter`), as D.8's 400 row declines any declared option the scope does not support; it never ignores the condition.

> **Normative.** A `select` on a scope advertising [EnumerateCaps](#EnumerateCaps) `selector: false` faults `400` (`invalid-parameter`); it is never ignored.

```lumen
fn enumerate(
    scope:   Scope,
```

| Parameter | Type | Description |
|---|---|---|
| `scope` | `Scope` | The scope to enumerate. |

Resolved: yes — put / patch / delete accept a state guard, carried as a `precondition` Filter on the request line (`?precondition=`), NOT in the body; it reuses this flat-AND `Filter` grammar and faults `precondition-failed`. See the guard rule on `put`.

- `sort` — Server-side ordering — an ordered list of sort keys, primary first, each next breaking ties (offered iff `EnumerateCaps.sort`); a `sort` on a scope advertising `sort: false` faults `400` (`invalid-parameter`).
- `limit` — The most members `items` carries, bounded by the advertised `maxLimit`; absent, the service chooses. `0` sends none and always opens the channel; below `0` faults `400` (`invalid-parameter`). The channel's own pages are sized by each `pull`'s `limit`.

```
The history of one resource, oldest first: its first revisions, and a channel holding them all. `GET /{id}/-/revisions`. `select` controls payload (ids-only vs full representations).
```

<a id="revisions"></a>

### `revisions`

The history of one resource — its first revisions, and a channel holding them all.

> **Normative.** `revisions` is a channel factory, as `enumerate` is ([enumerate](#enumerate)), and follows its rules for the channel, the cursor and `limit` (`0` opens the channel only; below `0` faults `400` `invalid-parameter`): it answers with a [ResourcePage](#ResourcePage), the first revisions in `items` and, when more remain or `limit` is `0`, a finite, `ephemeral` channel holding every revision from the first, read with `pull`, with a `cursor` where `items` stops. The projection travels once, on the `revisions` request; a `pull` carries only a position and a window size. The answer MUST carry `Cache-Control: no-store`.

```lumen
fn revisions(
    resource: unpinned<any>,
    select?:  selector,
    limit?:   integer
  ) -> Page<ProjectedResource>
```

| Parameter | Type | Description |
|---|---|---|
| `resource` | `unpinned<any>` | The resource whose history to read. |
| `select?` | `selector` | Projection per revision — ids-only vs full representations. |
| `limit?` | `integer` | The most revisions `items` carries; `0` sends none and always opens the channel. |

**Returns** `Page<ProjectedResource>` — One window of a sequence — some values, and how to get the rest.

**Read-shaping & patch bodies (shared by the reads above).**

A read projection over a representation — include/omit subtrees (JSON Pointer) and expand. Query-string, so a projected read has its own cacheable identity; `type`/`id` are never dropped.

<a id="selector"></a>

### `selector`

A read projection over a representation — include/omit subtrees (JSON Pointer) and expand.

> **Normative.** Query-string encoding — the three fields lower to the baseline params `?include=`, `?omit=` (comma-separated JSON Pointers) and `?expand=` (comma-separated names), matching the CLI `--include` / `--omit` / `--expand` flags; a leading `/` on a pointer is optional. `?select=<URL-encoded selector JSON>` is the complete form (the CLI `--select` shorthand), accepted for tooling and for a pointer that contains a literal comma. `type`/`id` are never dropped.

> **Normative.** COMBINE RULES. `include` applies first, then `omit` SUBTRACTS from the included set. An array projection COMPACTS — surviving elements keep their relative order and reindex from 0 (no holes, no null-fill), so a projection is always valid JSON. A pointer that does not resolve CONTRIBUTES NOTHING and does NOT fault (an `include` of an absent path yields nothing; an `omit` of one removes nothing) — consistent with a filter, where absence is never a fault ([listCondition](#listCondition)) and non-brittle across revisions. `expand` inlines a ref-bearing member's target in place of the ref; an UNKNOWN or unexpandable name faults `400` (`invalid-parameter`). The `?select=` JSON form and the `?include=`/`?omit=`/`?expand=` params are ONE selector in two encodings, accepted identically on `show`, `enumerate` and `revisions`; supplying BOTH forms in one request faults `400` (`invalid-parameter`, ambiguous). The advertised expandable-name set (a `ShowCaps` field) defers to 0.2.4.

> **Normative.** An `expand` name is judged against the SCOPE, never against each resource read. A name is KNOWN when some type the scope hosts declares a member of that name as a reference, at any depth of its `bodySchema`, or when it names the envelope's `authority`, a relationship's `source` or `target`, or an alias's `target`. An unknown name faults `400` (`invalid-parameter`) on `show`, `enumerate` and `revisions`, whatever resources the read returns. A known name that a resource lacks contributes nothing, as an unresolved pointer does. Until `ShowCaps` advertises the set (0.2.4), a client derives it from `reflect`: the reference-typed members of the hosted `bodySchema`s.

```lumen
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

| Member | Type | Description |
|---|---|---|
| `include?` | `[ JsonPointer ]` | Keep only these subtrees (JSON Pointer); everything else is dropped. |
| `omit?` | `[ JsonPointer ]` | Drop these subtrees; everything else is kept. |
| `expand?` | `[ LocalName ]` | Expand these named references inline instead of leaving them as refs. |

<a id="JsonPointer"></a>

### `JsonPointer`

A JSON Pointer (RFC 6901) into a representation.

```lumen
type JsonPointer is string
```

One RFC 6902 operation. In `patch`, paths are root-addressed over the rep (`/body`, `/metadata`, `/type`, `/authority`; the rest is read-only).

<a id="JsonPatchOp"></a>

### `JsonPatchOp`

One RFC 6902 operation.

```lumen
type JsonPatchOp {
  op:     "add" | "remove" | "replace" | "move" | "copy" | "test",
  path:   string,
  value?: any,
  from?:  string
}
```

| Member | Type | Description |
|---|---|---|
| `op` | `"add" \| "remove" \| "replace" \| "move" \| "copy" \| "test"` | The RFC 6902 operation to perform. |
| `path` | `string` | The target location, as a JSON Pointer. |
| `value?` | `any` | The value, for `add` / `replace` / `test`. |
| `from?` | `string` | The source location, for `move` / `copy`. |

<a id="JsonPatch"></a>

### `JsonPatch`

An ordered list of JSON Patch operations — the `patch` body, and a change-event patch payload.

```lumen
type JsonPatch is [ JsonPatchOp ]
```

The request body of `create` and `put`. Its WRITABLE members are the representation a writer supplies — `type`, an optional `authority`, the `body`, optional `metadata`. `create` also reads `requestedId`, the caller-proposed identity; `put` REFUSES `requestedId` `400` (`invalid-parameter`) — it is a `create`-only input, not a representation member, and the URL is authoritative on `put` ([put](#put)). The remaining representation members — `id`, `createdAt`, `provenance`, `storageClass`, `retired` — are ADMITTED so a `show` → `put` round-trip of a whole [rep](#rep) validates against this schema, but they are IGNORED on `put` (service-managed, or URL-authoritative for `id`) and REFUSED on `create` (a closed input: a writer forges no identity or service value at birth — propose an id via `requestedId`, never a bare `id`). So the schema is the full representation plus `requestedId`; the per-member write rules are [put](#put)/§472, not the shape. Media type `application/json`.

<a id="WriteBody"></a>

### `WriteBody`

The request body of `create` and `put`.

```lumen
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

| Member | Type | Description |
|---|---|---|
| `type` | `PathString` |  |
| `authority?` | `Authority` |  |
| `body` | `any` |  |
| `metadata?` | `Metadata` |  |
| `requestedId?` | `RequestedId` |  |
| `id?` | `ResourceId` |  |
| `provenance?` | `Provenance` |  |
| `createdAt?` | `Timestamp` |  |
| `storageClass?` | `StorageClass` |  |
| `retired?` | `bool` |  |

```
The query-tier body-form envelope — the ONE place a write guard rides a body. Used only when an over-budget `precondition` (or representation) spills to `POST /{id}/-/{put|patch|delete}`; the direct `put`/`patch`/`delete` verbs never carry it. Media type `application/vnd.bdp.envelope+json`.
```

<a id="Envelope"></a>

### `Envelope`

The query-tier body-form envelope — the ONE place a write guard rides a body.

> **Normative.** Support is OPTIONAL and advertised ([ScopeCapabilities](#ScopeCapabilities) `bodyFormSpill`); a scope that does not offer it rejects an over-budget guard with `request-too-large`. Exactly one payload member by verb — `representation` for `put` (the FULL representation `{ type, authority?, body, metadata? }`, never a bare body), `patch` for `patch` (the raw RFC 6902 array carried as a JSON value governed by THIS envelope's media type, not `application/json-patch+json`), and none for `delete`. `precondition` is the optional state-guard Filter; the `If-Match` / `If-None-Match` guards keep riding their headers even in body-form.

```lumen
type Envelope {
  precondition?:   Filter,
  representation?: WriteBody,
  patch?:          JsonPatch
}
```

| Member | Type | Description |
|---|---|---|
| `precondition?` | `Filter` | The state-guard Filter (the `?precondition=` guard, relocated to the body when over-budget). |
| `representation?` | `WriteBody` | For `put` — the full representation to write (`{ type, authority?, body, metadata? }`). |
| `patch?` | `JsonPatch` | For `patch` — the RFC 6902 JSON Patch array, as a JSON value inside this envelope. |

The low-bar list filter — a flat conjunction (and) of simple field conditions, exactly the query-string-expressible set. The baseline every service supports; the full boolean/traversal predicate is a stdlib capability (`query`, query), not base.

<a id="Filter"></a>

### `Filter`

The low-bar list filter — a flat conjunction (and) of simple field conditions, exactly the query-string-expressible set.

```lumen
type Filter is [ listCondition ]
```

One flat field condition. `isType` tests the resource's type — by refinement MEMBERSHIP (`is-a`) or `exact` equality — against a [TypeRef](#TypeRef) (the resource's own type is its flat root member `["type"]`, not a nested `type.id`); see the arm below.

<a id="listCondition"></a>

### `listCondition`

One flat field condition.

> **Normative.** Field paths are root-addressed `FieldPath` ARRAYS (`["body","status"]`, `["metadata","x"]`, `["type"]`) — the array disambiguates a key that itself contains a dot, and the first segment names a root member: one of the resource's CLOSED envelope fields ([rep](#rep) — `id`, `authority`, `type`, `body`, `metadata`, `provenance`, `createdAt`, `storageClass`, `retired`), consistent with root-addressed `patch`/`selector`. NOT a dotted string.

> **Normative.** The filterable roots are EXACTLY that closed envelope. A first segment that is not one of those fields faults `400` (`invalid-parameter`) — a malformed filter, not an unsatisfied one; an EMPTY path (`[]`) names no root and is malformed the same way (`400` `invalid-parameter`) — and a scope MUST NOT resolve it against the body (so a filter on `["id"]` names the resource's identity, never a body member called `id`). A first segment that IS an envelope field but whose named sub-member is ABSENT on a given resource is never a fault; what absence decides is OPERATOR-KEYED. `missing` MATCHES — absence is exactly what it tests. Every other field-bearing arm — `has`, `compare` (every `op`, `ne` included), `matches`, `contains`, `containsAny` and `excludes` — is a NO-MATCH for that resource. A member PRESENT with the value `null` is present, not absent: `has` matches it and `missing` does not. The same grammar, roots and absence table govern `enumerate`'s `where`, `export`'s `where`, and a write's `precondition`.

> **Normative.** `not` wraps one condition and matches exactly when that condition does not (wire `kind` `"not"`). So `not` over a condition on a member ABSENT from a resource MATCHES that resource, since the inner condition is a no-match: `{"kind":"not","condition":{"kind":"compare","field":["body","pinned"],"op":"eq","value":true}}` selects a resource whose `pinned` is `false` or not there. It applies wherever the filter grammar does — `enumerate`'s `where`, `export`'s `where` and a write's `precondition` — and a scope advertises it in [EnumerateCaps](#EnumerateCaps) `conditions` like any other kind.

> **Normative.** Wire encoding — every protocol DU is INTERNALLY-TAGGED with a `kind` discriminator = the arm name in kebab-case (the convention of [Outcome](#Outcome), [ChangeEvent](#ChangeEvent)), NEVER externally-tagged (`{"compare":{…}}`). A condition is `{"kind":"compare","field":["body","status"],"op":"eq","value":…}`; a flat `Filter` is a JSON array of them. `enumerate` and the stdlib `query` share this one encoding. On the query string the baseline floor every scope accepts is the URL-encoded JSON of this `Filter` array — for both `?where=` (enumerate) and `?precondition=` (the write state guard). For `?where=` ONLY, a scope MAY ALSO advertise ([EnumerateCaps](#EnumerateCaps) `compactFilter`) a compact `field op value` dialect (comma-separated conditions, `/`-separated field paths) for the common `compare`/`has`/`missing` subset — a human-typable convenience, never required, with the gnarly arms (`matches`, `contains*`, array-valued `in`) staying JSON or going to the stdlib `query`. `?precondition=` is JSON-only — it is machine-generated, never the compact dialect.

> **Normative.** `sort` on the query string — `?sort=` carries the URL-encoded JSON of its `[SortKey]` array ([SortKey](#SortKey)), exactly as `?where=` carries its `Filter`: `?sort=[{"field":["body","status"],"direction":"desc"}]`. A value that is not a JSON array of `SortKey` faults `400` (`invalid-parameter`). There is no compact `?sort=` dialect; a body-form read carries `sort` as JSON in its `ReadRequest`.

> **Normative.** COMPARISON IS BY THE VALUE'S INTRINSIC JSON TYPE — not by a declared field type, and not lexically — so `body` stays uninterpreted ([rep](#rep)). `eq`/`ne` compare by JSON VALUE: for a scalar this is type-AND-value (`1` the number ≠ `"1"` the string), for a structured value it is deep JSON equality. `sort` ([SortKey](#SortKey)) uses ONE JSON-SCALAR TOTAL ORDER, since it must place every resource: `null` < `false` < `true` < number < string, where numbers order NUMERICALLY (`2 < 10`, on the exact value the round-trip guarantee preserves, [rep](#rep)) and strings order by UNICODE CODE POINT. The ordering operators `lt`/`le`/`gt`/`ge` use the same order WITHIN ONE JSON TYPE ONLY: they match only a field value of the operand's JSON type — a number against numbers, a string against strings, a boolean against booleans. A field value of any other JSON type is a NO-MATCH, so `published lt "2020"` never selects a `null`, a boolean or a number. A structured value (object or array) is UNORDERED — it NO-MATCHES an ordering operator, and `sort` places it consistently. `eq`, `ne` and `in` are unchanged: they compare by JSON value. This holds identically for `enumerate`'s `where`, a write `precondition`, and the stdlib `query`. Locale-aware collation is a future ADVERTISED capability, never the baseline.

```lumen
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

| Variant | Payload | Description |
|---|---|---|
| `compare` | `{ field: FieldPath, op: "eq"\|"ne"\|"lt"\|"le"\|"gt"\|"ge"\|"in", value: any }` | Compare a field to a value with a scalar operator (or set membership, `in`). |
| `matches` | `{ field: FieldPath, pattern: string, using: "substring"\|"glob"\|"regex" }` | Match a field's text against a pattern (substring, glob, or regex). |
| `has` | `{ field: FieldPath }` | The field is present (a `null` value counts as present). |
| `missing` | `{ field: FieldPath }` | The field is absent — the one arm that matches absence. |
| `contains` | `{ field: FieldPath, value: any }` | A list field contains the value. |
| `containsAny` | `{ field: FieldPath, values: [ any ] }` | A list field contains any of the values. |
| `excludes` | `{ field: FieldPath, value: any }` | A list field does not contain the value. |
| `isType` | `{ type: TypeRef, match: "exact" \| "is-a" = "is-a" }` | Test a resource's type against `type`: by refinement membership (IS-A) or exact equality. |
| `not` | `{ condition: listCondition }` | Negate one condition: matches exactly when `condition` does not. |

- `missing` — The field is absent. It is the one arm an absent field MATCHES; on every other arm an absent field is a no-match, never a fault, and the same holds when the condition is a write's `precondition`.
- `isType` — Test a resource's type against `type` — by refinement MEMBERSHIP (the "is it an issue?" test: the resource's type IS-A `type`) or by exact equality. IS-A reads the resource type's frozen `supertypes` ([BeadType](#BeadType)) — `type` is the leaf type or is in `supertypes` — NOT a type-path prefix scan, so it sees cross-authority refinement a path prefix cannot. `type` is a [TypeRef](#TypeRef) (authority optional). A `type` that carries an `authority` matches that authority only. A `type` that OMITS it (as a client naming a bare type sends) matches by type path under ANY authority — except that a resource whose type is ad-hoc (no authority) never matches a reserved core type path, so the reserved-type rule ([Authority](#Authority)) still keeps client data out of a core-type query.

<a id="FieldPath"></a>

### `FieldPath`

A field path as a segment array (disambiguates dotted keys); selector/patch keep JSON Pointer.

```lumen
type FieldPath is [ string ]
```

One ordering term for `enumerate` — a field to order by, and the direction. A `[SortKey]` is lexicographic: the first key is primary, each next breaks ties. Server-side sort is offered iff [EnumerateCaps](#EnumerateCaps) `sort`.

<a id="SortKey"></a>

### `SortKey`

One ordering term for `enumerate` — a field to order by, and the direction.

> **Normative.** `field` is a root-addressed `FieldPath` over the resource envelope, exactly as a `Filter` condition's `field`; a first segment that is not an envelope field faults `400` (`invalid-parameter`), the same malformed-field rule as `Filter`. Ordering uses the JSON-scalar total order defined for `listCondition`'s ordering operators ([listCondition](#listCondition)) — `null` < `false` < `true` < number (NUMERICALLY) < string (by code point); a structured value is unordered. A resource MISSING the `field`, or carrying a structured value there, is ordered consistently and sorts BEFORE all present scalar values under `asc` (and after them under `desc`); it does not fault.

```lumen
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

| Member | Type | Description |
|---|---|---|
| `field` | `FieldPath` | The field to order by — a root-addressed `FieldPath` (e.g. `["body","status"]`), as in a `Filter` condition. |
| `direction?` | `"asc" \| "desc"` | Ascending (the default) or descending. |

<a id="RelativeId"></a>

### `RelativeId`

A type-path as a local id segment, relative to the scope.

```lumen
type RelativeId is string
```

## 3.2 Export & change notification — the changefeed, then export/import

The live and bulk faces of the same thing: the changefeed streams every commit as a ChangeEvent; export serializes the same representations as a backup. Both carry a cut Cursor so a consumer resumes the feed from where a backup ends.

**The changefeed: /sys/changes + ChangeEvent.**

Each Scope has one built-in changefeed Channel (source; pullSchema = ChangeEvent) at the well-known id `/sys/changes`. Its events are what create/put/patch/delete commit; read it with `pull`.

Core's report of one committed change to one Resource — Created / Updated / Deleted — or an operation-frame boundary (CallEnter / CallLeave) for an unsafe call. A top-level DU on lifecycle (a relationship change is an Updated to the relationship resource). `subject.rev` is the new (or tombstone) revision. Provenance rides in the post-image where there is one and is explicit where there is not.

<a id="ChangeEvent"></a>

### `ChangeEvent`

Core's report of one committed change to one Resource — Created / Updated / Deleted.

> **Normative.** One commit produces exactly one event per resource changed, however many times the request touched it; a failed request and a no-change request produce no resource event. An event is durable with its change — never committed without its event, never published for a change that did not commit — and recording the commit is a FLOOR obligation, read back through the resource's own provenance and through `export` where offered. The CHANGEFEED STREAM at `/sys/changes` that carries these events, by contrast, is offered only with `pull` ([CoreCapabilities](#CoreCapabilities)): WHERE `pull` is offered, every commit — replicated changes included — MUST appear on the feed, with the full (post-image) encoding required there and the patch encoding optional (a reader that meets a patch it cannot apply re-reads the resource). A scope that does not offer `pull` still records each commit durably but exposes no changefeed to stream it from.

> **Normative.** CallEnter / CallLeave bound an operation's frame on the feed — the open carries the operation, the close its outcome. They are emitted for an UNSAFE or unspecified operation only (the `safe` marker on [Operation](#Operation) is the gate); a safe operation makes no change and leaves no frame — its boundaries are read from the Request/Reply pair, which already carries the same callId / cause / transaction and the outcome. So an unsafe operation that changes nothing is still visible — its enter and leave bracket no resource events — while a read leaves the feed untouched.

```lumen
type ChangeEvent is union {
  Created
  Updated
  Deleted
  CallEnter
  CallLeave
}
```

| Variant | Payload | Description |
|---|---|---|
| `Created` | — | A resource admitted. Full post-image; its provenance is the representation's provenance. |
| `Updated` | — | A resource changed. |
| `Deleted` | — | A resource retired — the tombstone. No post-image, so provenance is explicit; `subject.rev` is the tombstone revision. |
| `CallEnter` | — | An operation frame opened — the open boundary of an unsafe call on the changefeed. |
| `CallLeave` | — | An operation frame closed — the close boundary of an unsafe call. |

Fields common to EVERY arm — position, time, and the correlation tokens. No subject: a resource arm adds that via [ResourceChange](#ResourceChange); a frame arm (CallEnter / CallLeave) has none.

<a id="ChangeEnvelope"></a>

### `ChangeEnvelope`

Fields common to EVERY arm — position, time, and the correlation tokens.

```lumen
type ChangeEnvelope {
  ordinal:      Ordinal,
  at:           Timestamp,
  transaction:  Transaction,
  cause?:       Cause,
  causedBy?:    Cause,
  callId?:      CallId,
  calledBy?:    CallId
}
```

| Member | Type | Description |
|---|---|---|
| `ordinal` | `Ordinal` | Position in the changefeed, assigned on append. |
| `at` | `Timestamp` | When the event committed. |
| `transaction` | `Transaction` | The commit this event belongs to — and, for a read's frame, the OCC snapshot the operation saw. Always present. |
| `cause?` | `Cause` | The cause this event ran under. |
| `causedBy?` | `Cause` | The parent cause — the cause-tree back-pointer. |
| `callId?` | `CallId` | The call this event belongs to — its CallId (its own, for a frame arm) (diagnostic-tier). |
| `calledBy?` | `CallId` | The parent call — the call-tree back-pointer (diagnostic-tier). |

What the resource arms (Created / Updated / Deleted) add to [ChangeEnvelope](#ChangeEnvelope) — the subject and its denormalized type. A frame arm carries none of these.

<a id="ResourceChange"></a>

### `ResourceChange`

What the resource arms (Created / Updated / Deleted) add to [ChangeEnvelope](#ChangeEnvelope).

```lumen
type ResourceChange is ChangeEnvelope {
  subject:           ResourceId,
  subjectType?:      PathString,
  subjectAuthority?: Authority,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `subject` | `ResourceId` | The changed resource — { scope, id, rev }; `rev` is the new (or tombstone) revision. |
| `subjectType?` | `PathString` | The subject's type path (= `type.id`), denormalized for filtering. |
| `subjectAuthority?` | `Authority` | The authoritative body that defines the subject's type — a document or registry, denormalized. Absent ⇒ ad-hoc. |

<a id="Created"></a>

### `Created`

A resource admitted. Full post-image; its provenance is the representation's provenance.

```lumen
type Created is ResourceChange {
  representation: Resource,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `representation` | `Resource` | The full post-image of the new resource; its provenance is the change's provenance. |

A resource changed. `content` is the orthogonal encoding axis — `full` carries a post-image (provenance rides in it), `patch` is a delta with explicit provenance.

<a id="Updated"></a>

### `Updated`

A resource changed.

```lumen
type Updated is ResourceChange {
  content: ChangeContent,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `content` | `ChangeContent` | The change payload — a full post-image or a patch delta (see [ChangeContent](#ChangeContent)). |

<a id="Deleted"></a>

### `Deleted`

A resource retired — the tombstone. No post-image, so provenance is explicit; `subject.rev` is the tombstone revision.

```lumen
type Deleted is ResourceChange {
  provenance: Provenance,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `provenance` | `Provenance` | Explicit provenance for the retirement — there is no post-image to carry it. |

An operation frame opened — the open boundary of an unsafe call on the changefeed. Carries the operation; its callId / cause / transaction ride the envelope.

<a id="CallEnter"></a>

### `CallEnter`

An operation frame opened — the open boundary of an unsafe call on the changefeed.

```lumen
type CallEnter is ChangeEnvelope {
  operation: ref<Operation>,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `operation` | `ref<Operation>` | The operation whose frame opened. |

An operation frame closed — the close boundary of an unsafe call. Carries the outcome (success / failure / fault / canceled, with the value); its callId / cause / transaction ride the envelope.

<a id="CallLeave"></a>

### `CallLeave`

An operation frame closed — the close boundary of an unsafe call.

```lumen
type CallLeave is ChangeEnvelope {
  outcome: Outcome<any, any>,
  ...: any
}
```

| Member | Type | Description |
|---|---|---|
| `outcome` | `Outcome<any, any>` | How the call settled — the domain Result or a non-domain fate, with its value. |

<a id="ChangeContent"></a>

### `ChangeContent`

The change payload for Updated — full-vs-patch, the encoding axis (orthogonal to lifecycle).

```lumen
type ChangeContent is union {
  full  { representation: Resource }
  patch { patch: JsonPatch, provenance: Provenance }
}
```

| Variant | Payload | Description |
|---|---|---|
| `full` | `{ representation: Resource }` | a post-image; provenance rides in it |
| `patch` | `{ patch: JsonPatch, provenance: Provenance }` | a PATCH delta; no post-image → provenance explicit |

**The export format (JSON Lines: begin, representations, end).**

A begin record, one Resource record per line (literally the result of `show` — a full representation, or every revision under `--revisions`), then an end record. A reader refuses a file that ends without the end record.

One line of an export. The export is a strict in-order serialization, so a record's POSITION in the stream is its ordinal — the resume key a resumable `import` acks against ([import](#import)). No ordinal field is added to the record: its position carries it, anchored on import by the request's `fromOrdinal` when the stream is chunked across requests. `ExportBegin` carries the changefeed cut the export was taken at.

<a id="ExportRecord"></a>

### `ExportRecord`

One line of an export.

```lumen
type ExportRecord is ExportBegin | Resource | ExportEnd
```

| Alternative | Description |
|---|---|
| `ExportBegin` | The opening line — the Scope and the cursor the export was cut at (where a consumer resumes the changefeed). |
| `Resource` | An untyped representation — `rep<any>`. Used where the body type is unknown or open (a mixed listing, a generic read). |
| `ExportEnd` | The closing line — a count of the Resource records. |

The opening line — the Scope and the cursor the export was cut at (where a consumer resumes the changefeed). Told apart from a Resource line by `kind`.

<a id="ExportBegin"></a>

### `ExportBegin`

The opening line — the Scope and the cursor the export was cut at (where a consumer resumes the changefeed).

> **Normative.** `filtered: true` marks an export whose resource set was narrowed by `where`; each record is still a whole resource. `projected: true` marks an export whose records were cut down by `select`. Both may be set. A true backup omits both: the default current-state export with no `where`/`select`, and every `--revisions` export. A consumer reads them from this opening line before applying any record; [import](#import) accepts a `filtered` stream and REFUSES a `projected` one (`400`), since a cut-down record would overwrite the whole resource.

```lumen
type ExportBegin {
  kind:   "export-begin",
  scope:  AbsoluteHttpUrl,
  cursor: Cursor,
  filtered?:  bool,
  projected?: bool
}
```

| Member | Type | Description |
|---|---|---|
| `kind` | `"export-begin"` | The discriminator that tells a begin line from a resource line. |
| `scope` | `AbsoluteHttpUrl` | The scope this export covers. |
| `cursor` | `Cursor` | The cut the export was taken at — where a consumer resumes the changefeed. |
| `filtered?` | `bool` | Present and `true` only when `where` was applied: whole resources, a subset. |
| `projected?` | `bool` | Present and `true` only when `select` was applied: cut-down resources. |

- `filtered` — Present and `true` only when the op's `where` was applied to a current-state read: every record is a whole resource, and the set is a subset of the scope's.
- `projected` — Present and `true` only when the op's `select` was applied to a current-state read: a record may be cut down. Both omitted ⇒ complete and unprojected, so an unlabelled stream is byte-identical to one taken without either field.

The closing line — a count of the Resource records, so a truncated file (one ending without this line) is detectable and never taken for whole.

<a id="ExportEnd"></a>

### `ExportEnd`

The closing line — a count of the Resource records.

> **Normative.** The completed read is the truncation conformance point: a whole export — a one-shot reader's entire file, or a resumable import AT the call that consumes `ExportEnd` (the ack bearing `complete`) — MUST end with an `ExportEnd`, and a reader that takes a whole export lacking it refuses it (`400`). An intermediate resume chunk is a PREFIX by design: it is acked (`acceptedThrough`, not `complete`) and re-offered from, never refused for want of a terminator.

> **Normative.** A reader refuses (`400`) an `ExportEnd` whose `count` disagrees with the Resource records it closes over — this is what tells a whole file from two exports concatenated (each ending in its own `ExportEnd`), which the implicit record-ordinal (stream position) cannot distinguish.

```lumen
type ExportEnd {
  kind:  "export-end",
  count: integer
}
```

| Member | Type | Description |
|---|---|---|
| `kind` | `"export-end"` | The discriminator that marks the closing line. |
| `count` | `integer` | The number of resource records — lets a reader detect a truncated file. |

Bulk read of a scope — a `jsonl` BACKUP STREAM (`ExportBegin`, one resource line each, `ExportEnd`); `export` is the one read that is not windowed, and it always answers in `jsonl`. Current state by default, `--revisions` emits every revision in order (a true backup: createdAt, every committedAt, the previousRevision chain survive). Selection ⊆ Filter. Reads from the authoritative revision store, so it is a backup even when the live changefeed is compacted. Consistent as of a cut Cursor.

<a id="export"></a>

### `export`

Bulk read of a scope — a `jsonl` BACKUP STREAM (`ExportBegin`, one resource line each, `ExportEnd`).

> **Normative.** `export` honors only `after` and `limit` of `request` ([ReadRequest](#ReadRequest)); `request.filter`, `request.select` and `request.from` are rejected `400` — filtering and projection are the op's own `where`/`select`, and `export` resumes by cut `Cursor`, not a fresh ordinal. It takes no `transport`. The success media type is `application/jsonl` — `export` is jsonl-native, self-framed by `ExportBegin`/`ExportEnd`, since a backup is a stream, not a windowed `Page`.

> **Normative.** `where`/`select` are the op's projection and are legal ONLY on a current-state export. A `--revisions` (history) export REFUSES either (`400`): a true backup is neither filtered nor projected, so every revision and the `previousRevision` chain survive intact. A current-state export that carries `where` sets `filtered: true` in its `ExportBegin`, and one that carries `select` sets `projected: true` ([ExportBegin](#ExportBegin)); a current-state export with neither, and every `--revisions` export, omits both.

> **Normative.** `select` is honored iff the scope advertises it ([ExportCaps](#ExportCaps) `selector`), exactly as `show`/`enumerate`/`pull` advertise their own selector per-op — selector support MAY differ across reads. A scope advertising `selector: false` faults a `select` request `400` (`invalid-parameter`): the capability is advertised, so a client reads it and omits `select` rather than being refused.

> **Normative.** An export CUT ACROSS REQUESTS by `limit`/`after` (resumed by cut `Cursor` — NOT a windowed `Page`, since `export` is jsonl and never paged) frames its chunks as a resumable `import` reassembles them ([ExportEnd](#ExportEnd)): `ExportBegin` opens the FIRST chunk only; a non-final chunk hands its resume point to the next in the `BDP-Cursor` response header (Appendix D.6) — the jsonl analogue of the `Page` body's cursor and the SSE event id (D.7), since a jsonl stream has no envelope to hold it — and omits `ExportEnd`; the FINAL chunk carries `ExportEnd` and no `BDP-Cursor`, its `count` the WHOLE export (every Resource line across all chunks), which is the figure a reassembling reader validates `count` against. An intermediate chunk is a PREFIX: no `ExportBegin`, no `ExportEnd`, re-offered from by `after`.

```lumen
fn export(
    scope:      Scope,
    where?:     Filter,
    select?:    selector,
    revisions?: bool,
    request?:   ReadRequest
  ) -> jsonl<ExportRecord>
```

| Parameter | Type | Description |
|---|---|---|
| `scope` | `Scope` | The scope to back up. |
| `where?` | `Filter` | Restrict the export to matching resources — current-state only. |
| `select?` | `selector` | Project each exported resource — current-state only. |
| `revisions?` | `bool` | Emit every revision in order (a true backup) instead of current state. |
| `request?` | `ReadRequest` | Streaming controls — resume cursor, limit. |

**Returns** `jsonl<ExportRecord>` — One line of an export.

- `where` — Restrict the export to matching resources — current-state only; refused `400` on a `--revisions` export, and setting it marks the result `filtered` (see [Filter](#Filter), [ExportBegin](#ExportBegin)).
- `select` — Project each exported resource — current-state only; refused `400` on a `--revisions` export, and setting it marks the result `projected` ([ExportBegin](#ExportBegin)). Honored iff the scope advertises [ExportCaps](#ExportCaps) `selector`; a scope advertising `selector: false` faults `400`.
- `revisions` — Emit every revision in order (a true backup) instead of current state. A `--revisions` export refuses `where`/`select` (`400`) and never sets `filtered` or `projected`.
- `request` — Streaming controls — resume cursor and limit (`export` always answers in `jsonl`: it is a bulk backup stream, not a windowed read). See [ReadRequest](#ReadRequest).

<a id="ImportStrategy"></a>

### `ImportStrategy`

How `import` merges — strategy and id remap.

```lumen
type ImportStrategy {
  dedup?:      bool,
  allowStale?: bool,
  dryRun?:     bool,
  idRoot?:     string
}
```

| Member | Type | Description |
|---|---|---|
| `dedup?` | `bool` | Skip a record already present instead of faulting (idempotent re-import). |
| `allowStale?` | `bool` | Admit a record whose revision is behind the store's current one. |
| `dryRun?` | `bool` | Validate and report, but write nothing. |
| `idRoot?` | `string` | Remap incoming ids under this id-root prefix. |

One rejected import record. Keyed on its stream `ordinal` (always present, always unique); `id` and `revision` are optional context, absent when the record was malformed before its id could be read.

<a id="ImportConflict"></a>

### `ImportConflict`

One rejected import record.

> **Normative.** A conflict is keyed on the stream `ordinal`, never on `id`. An id-keyed list cannot represent two distinct records that fail at one id, nor a record malformed before its id is parsed (which has no id to key on); the stream ordinal is the only total, always-present key, so `id`/`revision` ride as optional context when known. This is a property of what the list must represent, independent of any implementation.

```lumen
type ImportConflict {
  ordinal:   Ordinal,
  id?:       ref<any>,
  revision?: Rev,
  reason:    string
}
```

| Member | Type | Description |
|---|---|---|
| `ordinal` | `Ordinal` | The stream ordinal of the rejected record — its position in the export. |
| `id?` | `ref<any>` | The resource id, when the record parsed far enough to carry one. |
| `revision?` | `Rev` | The record's revision, when known — context for a revision conflict. |
| `reason` | `string` | Why the record was rejected. |

The import tally — counts and any conflicted records. It is the `tallies` of the final [ImportAck](#ImportAck) (the call that consumes `ExportEnd`); the old terminal whole-batch report folds here. Also returned directly by extension ops that summarize a bulk load.

<a id="ImportReport"></a>

### `ImportReport`

The import tally — counts and any conflicted records.

```lumen
type ImportReport {
  imported:  integer,
  skipped:   integer,
  conflicts: [ ImportConflict ]
}
```

| Member | Type | Description |
|---|---|---|
| `imported` | `integer` | How many records were written. |
| `skipped` | `integer` | How many records were skipped as already present (content `dedup`). |
| `conflicts` | `[ ImportConflict ]` | Rejected records ([ImportConflict](#ImportConflict)) — each keyed by stream ordinal, with id/revision as context. |

The fate of one offered export record, in stream order — mirrors [PushResult](#PushResult) with an added hard-reject arm. The record is identified by its stream ordinal (its position in the export).

<a id="ImportResult"></a>

### `ImportResult`

The fate of one offered export record, in stream order.

```lumen
type ImportResult is union {
  Accepted   { ordinal: Ordinal }
  Deduped    { ordinal: Ordinal }
  Deferred
  Conflicted { ordinal: Ordinal, id?: ref<any>, revision?: Rev, reason: string }
}
```

| Variant | Payload | Description |
|---|---|---|
| `Accepted` | `{ ordinal: Ordinal }` | Applied (written) at this ordinal. |
| `Deduped` | `{ ordinal: Ordinal }` | A benign no-op — EITHER an idempotent resume re-offer (ordinal ≤ `acceptedThrough`). |
| `Deferred` | — | Not processed on this call (backpressure); re-offer the tail from `acceptedThrough + 1` after `retryAfter`. |
| `Conflicted` | `{ ordinal: Ordinal, id?: ref<any>, revision?: Rev, reason: string }` | Hard per-record reject — the record was PROCESSED (it counts toward `acceptedThrough`) but not applied. |

- `Deduped` — A benign no-op — EITHER an idempotent resume re-offer (ordinal ≤ `acceptedThrough`), OR a content `dedup` skip (the resource is already present). Two distinct mechanisms, one fate (see the import normative notes).
- `Conflicted` — Hard per-record reject — the record was PROCESSED (it counts toward `acceptedThrough`) but not applied; resume never re-offers it. Carries the [ImportConflict](#ImportConflict) shape (same `ordinal` key, same optional id/revision context), so the per-record fate and the folded [ImportReport](#ImportReport) tally never disagree on what a conflict is.

What [import](#import) returns — the push-style acknowledgement for a resumable, backpressured bulk load, mirroring [PushAck](#PushAck). `acceptedThrough` is the high-water record ordinal PROCESSED by this call; the importer re-offers the deferred tail from `acceptedThrough + 1`. The call that consumes `ExportEnd` sets `complete: true` and carries the final `tallies`; a one-shot (non-resumable) import returns a single ack already `complete`.

<a id="ImportAck"></a>

### `ImportAck`

What [import](#import) returns — the push-style acknowledgement for a resumable, backpressured bulk load.

```lumen
type ImportAck {
  acceptedThrough: Ordinal,
  credit:          integer,
  retryAfter?:     integer,
  results:         [ImportResult],
  complete?:       bool,
  tallies:         ImportReport
}
```

| Member | Type | Description |
|---|---|---|
| `acceptedThrough` | `Ordinal` | The high-water record ordinal PROCESSED (applied-or-rejected) by this call. |
| `credit` | `integer` | How many more records the scope will accept right now (admission credit); `0` means hold and retry. |
| `retryAfter?` | `integer` | How long to wait before re-offering the deferred tail (seconds; maps to HTTP `Retry-After`). |
| `results` | `[ImportResult]` | Per offered record, in stream order — applied, deduped, deferred, or conflicted. |
| `complete?` | `bool` | Present and `true` on the call that consumed `ExportEnd` — the import is whole. |
| `tallies` | `ImportReport` | The folded tally ([ImportReport](#ImportReport)) — authoritative on the final (`complete`) ack. |

- `acceptedThrough` — The high-water record ordinal PROCESSED (applied-or-rejected) by this call; the importer re-offers from `acceptedThrough + 1`.

A caller-minted token identifying one resumable import across its requests. Opaque to the scope; its only job is to correlate a resumed batch with the `acceptedThrough` the scope is tracking, and to keep concurrent imports into one scope from crossing.

<a id="ImportId"></a>

### `ImportId`

A caller-minted token identifying one resumable import across its requests.

```lumen
type ImportId is string
```

The bulk write path — put/create under If-Match with id remap; a history file is replayed in commit order to rebuild the chain (history-restore), else it sets current state. Not a filter op. Push-style and resumable: the importer sends the records, the scope accepts a prefix and defers the rest under backpressure, acks `acceptedThrough`, and the importer re-offers the deferred tail from `acceptedThrough + 1`. Resume is an advertised capability ([ImportCaps](#ImportCaps) `window`); a minimal scope keeps one-shot import (one ack, already `complete`).

<a id="import"></a>

### `import`

The bulk write path — put/create under If-Match with id remap.

> **Normative.** `import` is a bulk WRITE (put/create), not a filter/read; a history file is replayed in commit order (history-restore), otherwise it sets current state.

> **Normative.** `import` REFUSES (`400`) a stream whose opening `ExportBegin` carries `projected: true` ([ExportBegin](#ExportBegin)): a cut-down record would overwrite the whole resource. It ACCEPTS a `filtered` stream, whose records are whole resources. The refusal is read off the first record, before any resource is applied.

> **Normative.** `import` never deletes a resource absent from the stream. A current-state import sets the state of the resources it carries and leaves every other resource as it was.

> **Normative.** Import is RESUMABLE over ABSOLUTE record ordinals. A record's ordinal is `fromOrdinal + its index` in the delivered `records` array (`fromOrdinal` omitted ⇒ `1`), so the stream position survives chunking across requests even though each array restarts at index 0; `importId` names the session the scope keys `acceptedThrough` on, and a one-shot import omits both. `import` is non-blocking: the scope processes a prefix up to its current admission `credit` (advertised as `window`), marks the remainder `Deferred`, and returns `acceptedThrough` (the high-water ordinal PROCESSED) with `credit` and an optional `retryAfter`. The importer holds the deferred tail and re-offers from `acceptedThrough + 1` (`fromOrdinal = acceptedThrough + 1`); a record whose absolute ordinal is `≤ acceptedThrough` is a benign no-op reported `Deduped`, never a fault. This resume-idempotency is the model's own, not the caller's strategy.

> **Normative.** `acceptedThrough` is the last PROCESSED record — applied OR rejected — NOT the last success. A `Conflicted` record counts toward `acceptedThrough`, so resume SKIPS it and never re-offers it; a dropped-and-resumed import converges to the same per-record fates as one uninterrupted call. A record the scope cannot apply is rejected PER-RECORD as `Conflicted` (`reason` naming the cause), never a request-level fault — INCLUDING a non-tombstone record whose target id is RETIRED in the scope (the unpinned write a bare `put` would alone fault `410`): under `import` it is one `Conflicted` result and the load continues. A TOMBSTONE record is the distinct case — it is APPLIED by minting the tombstone (below). So `import`'s request-level faults stay `400` — a malformed stream or a static-bound breach, not a per-record apply failure — and `415` (`unsupported-media-type`) for a body that is not `application/jsonl`, including one that omits `Content-Type` (present-or-fault, as for a direct `patch`; Appendix D.7).

> **Normative.** TWO idempotencies ride import and MUST NOT be conflated. Resume-idempotency is protocol-level: a re-offered ordinal ≤ `acceptedThrough` is a no-op, independent of content. Content `dedup` ([ImportStrategy](#ImportStrategy)) is a merge strategy: a record whose resource is already present is skipped. Both surface as `Deduped`, but the first is keyed on the stream ordinal and the second on resource presence — they coincide only by accident.

> **Normative.** Backpressure — an `ImportAck` carrying `credit: 0` and a deferred tail — is soft and temporal, not an error, exactly as [push](#push). It is distinct from `limit-exceeded` (`400`), the hard rejection of a request that exceeds a static capability bound, fixed by shrinking the request. `dryRun` ([ImportStrategy](#ImportStrategy)) is inherently one-shot — nothing durable is written, so nothing can be resumed — and returns a single `complete` ack.

> **Normative.** `import` is CALLER-DRIVEN exactly as [push](#push) is pusher-driven — the caller DELIVERS the records in the request body; the scope reads nothing from a caller-supplied source and issues no call back to the caller. Backpressure rides the `ImportAck` (`credit`/`acceptedThrough`), and the caller re-offers the deferred tail as the next request: there is no service-initiated pull, and no stream, cursor or channel reference is handed to the scope to drain.

> **Normative.** Across a chunked (resumed) import, `ExportBegin` appears only in the FIRST batch (`fromOrdinal = 1`) and `ExportEnd` only in the final batch (the one that earns `complete`); intermediate batches carry neither. A TOMBSTONE record (`retired: true`, `body: null`, [rep](#rep)) is applied by MINTING the tombstone revision in commit order — history-restore replays a `delete` at that point, not a `create`/`put` of a null body — and a current-state import of a tombstone leaves the id retired.

```lumen
command import(
    scope:        Scope,
    records:      jsonl<ExportRecord>,
    strategy?:    ImportStrategy,
    importId?:    ImportId,
    fromOrdinal?: Ordinal
  ) -> ImportAck
```

| Parameter | Type | Description |
|---|---|---|
| `scope` | `Scope` | The scope to import into. |
| `records` | `jsonl<ExportRecord>` | The export records to apply — `ExportBegin`, the `Resource`s, `ExportEnd` (see [ExportRecord](#ExportRecord)). |
| `strategy?` | `ImportStrategy` | How to merge, and whether to remap ids (see [ImportStrategy](#ImportStrategy)). |
| `importId?` | `ImportId` | The resumable-import session this batch belongs to — minted by the caller, constant across every request of one import. |
| `fromOrdinal?` | `Ordinal` | The absolute stream ordinal of `records[0]`; `records[i]` is ordinal `fromOrdinal + i`. |

**Returns** `ImportAck` — What [import](#import) returns — the push-style acknowledgement for a resumable, backpressured bulk load.

- `records` — The export records to apply — `ExportBegin`, the `Resource`s, `ExportEnd` (see [ExportRecord](#ExportRecord)) — in stream order. The caller SENDS this batch in the request, as [push](#push) sends its `events`; a resumed call re-offers the deferred tail from `acceptedThrough + 1`.
- `importId` — The resumable-import session this batch belongs to — minted by the caller, constant across every request of one import. Omit for a one-shot (single-request) import. The scope keys `acceptedThrough` on it, so concurrent imports and re-offers never cross.
- `fromOrdinal` — The absolute stream ordinal of `records[0]`; `records[i]` is ordinal `fromOrdinal + i`. Omit ⇒ `1` (a fresh import). A resumed batch sets it to `acceptedThrough + 1`; a value `≤ acceptedThrough` re-offers already-processed records (reported `Deduped`).

## 3.3 Discovery & capabilities — the primitive set, advertised à la carte

Each primitive is defined once, at its anchor; this is the index, plus the discovery contract that lets a caller NEVER GUESS what a scope offers.

| primitive | target | defined in |
|---|---|---|
| `show` | resource | §1.2 |
| `enumerate` | scope | §3.1 |
| `pull` | channel | §2.2 |
| `create` | scope | §3.1 |
| `put` | resource | §3.1 |
| `patch` | resource | §3.1 |
| `delete` | resource | §3.1 |
| `revisions` | resource | §3.1 |
| `call` | operation | §2.3 |
| `push` | channel | §2.2 |
| `export` | scope | §3.2 |
| `import` | scope | §3.2 |

NO TIERS. A scope advertises WHICH primitives it offers, à la carte, through a well-known discovery resource. `show` and discovery are the mandatory floor; every other primitive is present iff advertised. A request for an un-offered primitive is refused `capability-not-supported`; an optional feature is never half-present. The stdlib operations (apply = batch, eval = query) are not advertised in core; discovering installed operations is a stdlib-profile concern. `call` advertises in core — the invoke mechanism is Core, only the callable catalog an operation names is per-extension.

Well-known resources (addressed by convention):

- `/sys/changes` — the scope's changefeed Channel (source; `pullSchema` = `ChangeEvent`).
- `/sys/capabilities` — the scope's discovery resource: `show` it for the scope's `Capabilities` (below). With `show` and the `GET /` ServiceDescriptor, it is the floor.

The bounded discovery signpost returned by `GET /` (a scope's base URL) — a THIN envelope that names the protocol and LINKS to the rest, never embedding it. With `show` and `/sys/capabilities`, it is the mandatory floor.

<a id="ServiceDescriptor"></a>

### `ServiceDescriptor`

The bounded discovery signpost returned by `GET /` (a scope's base URL).

> **Normative.** `GET /` returns a ServiceDescriptor, not the scope's resource collection — the scope's resources are enumerated at `/-/enumerate`. The MANDATORY floor is two ALWAYS-SERVED routes — `GET /` (this descriptor) and `GET /sys/capabilities`; every scope answers both. `GET /bdp/openapi` is an OPTIONAL route (advertised by `serviceDesc?`; absent ⇒ not offered), NOT part of the mandatory floor. All three are nonetheless FIXED well-known PATHS a client MAY hardcode as stable addresses: path STABILITY (these addresses are never discovered) is distinct from route EXISTENCE (only the two floor routes are guaranteed to answer; `/bdp/openapi` answers only where offered). The `links` (and their `Link`-header mirror, RFC 8288) are an OPTIONAL relation-following convenience over those paths — the body is authoritative; the `Link` header is a hint and MAY relocate the `base`.

```lumen
type ServiceDescriptor {
  version:   SemVer,
  revision?: Rev,
  supportedVersions?: [ SupportedVersion ],
  scope?: BdpScope,
  base?:  AbsoluteHttpUrl,
  links:  ServiceLinks
}
```

| Member | Type | Description |
|---|---|---|
| `version` | `SemVer` | The BDP version this service speaks — a full SemVer (e.g. `"0.2.3"`, `"0.2.3-rc5"`). |
| `revision?` | `Rev` | The spec revision behind `version` — the commit of the spec text this service was built against. |
| `supportedVersions?` | `[ SupportedVersion ]` | Every BDP version this service can speak, one entry each. See [SupportedVersion](#SupportedVersion). |
| `scope?` | `BdpScope` | The scope's identity, echoed for confirmation. Absent on a base URL that fronts no single scope. |
| `base?` | `AbsoluteHttpUrl` | The scope's base URL, echoed so a client can confirm the origin it reached. |
| `links` | `ServiceLinks` | Typed links to the rest of the service. See [ServiceLinks](#ServiceLinks). |

- `version` — the BDP version this response speaks: the full SemVer, `major.minor.patch` plus an optional pre-release suffix. A pre-release suffix marks a version still in development.
- `revision` — the spec revision behind `version`: the commit of the specification text the service was built against. It is the per-commit axis: a development line keeps one `version` across many commits, and `revision` tells those commits apart. It is provenance only, never a compatibility input.
- `supportedVersions` — optional; one [SupportedVersion](#SupportedVersion) per BDP version the service can speak, `version` among them. It is informative: this response is in `version` whatever the list holds. Absent, the service speaks exactly `version`. Each entry is an object, so later fields can be added without changing the shape of the list.

> **Open** — how a client asks for one of the `supportedVersions` (a request header) is not yet specified.

One BDP version a service can speak, and where its specification text is published. A SemVer alone does not say which commit of a development line is meant, so `spec` pins it: the URL may name a commit or a release tag, as a repository's links do, and then it names exactly one text.

<a id="SupportedVersion"></a>

### `SupportedVersion`

One BDP version a service can speak, and where its specification text is published.

```lumen
type SupportedVersion {
  version: SemVer,
  spec:    AbsoluteHttpUrl
}
```

| Member | Type | Description |
|---|---|---|
| `version` | `SemVer` | The BDP version — a full SemVer (`major.minor.patch`, optional pre-release suffix). |
| `spec` | `AbsoluteHttpUrl` | Where that version's specification text is published; may name a commit or a release tag. |

The discovery link set — RFC 8631 web-service link relations to the service's other resources. A relation's absence means the service does not offer it. Mirrored in the `Link` header.

<a id="ServiceLinks"></a>

### `ServiceLinks`

The discovery link set — RFC 8631 web-service link relations to the service's other resources.

> **Normative.** Relations — `service-desc` → `/bdp/openapi` (the static OpenAPI contract) and `service-meta` → `/sys/capabilities` (live, per-deployment capabilities) are the RFC 8631 registered relations (the OpenAPI location is advertised the traditional way, `Link: </bdp/openapi>; rel="service-desc"`); `service-doc` → human documentation. The changefeed is NOT an IANA relation, so it uses the BDP extension relation URI `tag:bdp.dev,2026:rel/changes` → `/sys/changes` (a bare `changes` token is never emitted in the `Link` header). The split is deliberate: `/bdp/openapi` is the STATIC contract, `/sys/capabilities` is LIVE per-deployment state.

```lumen
type ServiceLinks {
  serviceDesc?: AbsoluteHttpUrl,
  serviceMeta?: AbsoluteHttpUrl,
  serviceDoc?:  AbsoluteHttpUrl,
  changes?:     AbsoluteHttpUrl
}
```

| Member | Type | Description |
|---|---|---|
| `serviceDesc?` | `AbsoluteHttpUrl` | RFC 8631 `service-desc` — the machine contract (the OpenAPI document, `/bdp/openapi`). |
| `serviceMeta?` | `AbsoluteHttpUrl` | RFC 8631 `service-meta` — the scope's live `Capabilities` (`/sys/capabilities`). |
| `serviceDoc?` | `AbsoluteHttpUrl` | RFC 8631 `service-doc` — human-readable documentation. |
| `changes?` | `AbsoluteHttpUrl` | `changes` (BDP extension relation `tag:bdp.dev,2026:rel/changes`) — the scope's changefeed Channel (`/sys/changes`). |

What a scope advertises through discovery — read it by `show` on the well-known `/sys/capabilities` resource. It carries the CORE primitive capabilities (`core`), à la carte — a primitive is supported iff its capability is present — and the scope-wide traits that are not per-primitive (`scope`), and, for each installed package, the operations it offers and their limits (`packages`). It advertises what a caller can CALL. The installed types and channels, and a package's import table, are not here; they are read from the package itself at `/sys/packages/<binding>`.

<a id="Capabilities"></a>

### `Capabilities`

What a scope advertises through discovery — read it by `show` on the well-known `/sys/capabilities` resource.

> **Normative.** Every scope offers `show` and a readable `/sys/capabilities`. A caller reads it once and relies on it: a primitive is supported iff its capability is present; a request that needs an un-offered primitive is refused `capability-not-supported` (the enforce side of this advertisement), and an optional feature is never half-present.

> **Normative.** `GET /sys/capabilities` is a `show` of the `/sys/capabilities` bead, and answers its `rep<Capabilities>` envelope ([rep](#rep)). The `Capabilities` document — `core`, `scope`, and `packages` — is its `body`, never the bare response.

> **Normative.** A package is installed iff its binding is a key of `packages`. Installing, upgrading, rebinding or removing a package changes `/sys/capabilities`, so its content-derived validator `rev` changes too; a caller notices by comparing the `rev` it cached.

```lumen
type Capabilities is Bead {
  core:   CoreCapabilities,
  scope:  ScopeCapabilities,
  packages?: InstalledPackages
}
```

| Member | Type | Description |
|---|---|---|
| `core` | `CoreCapabilities` | The base (`core`) primitive capabilities — what every BDP caller can use by name. |
| `scope` | `ScopeCapabilities` | Scope-wide traits that are not per-primitive — storage classes and the revision model. |
| `packages?` | `InstalledPackages` | The installed packages, keyed by each one's local binding. Absent ⇔ none is installed. |

The `core` primitive capabilities, à la carte — a primitive is supported iff its field is present, and its value carries that primitive's limits. `show` is always present (the floor). Each NUMERIC limit record advertises a dual with `limit-exceeded`; exceeding the bound declines `400` (`invalid-parameter`), the same status as requesting a BOOLEAN capability advertised `false` — the fault surface does not split them by status. (The read page ceiling `maxLimit` is the exception — an over-`maxLimit` `limit` CLAMPS to `maxLimit` items + a resume cursor rather than declining: a ceiling a read pages past, not a bound it faults on.) These are the core primitives that advertise in the core record, `call` among them: the invoke MECHANISM is Core, and only the CALLABLE catalog an operation names is defined by the extension that declares the operation. A package's operations (stdlib's `query` and `batch` among them) are not advertised here: each installed package advertises its own, under [Capabilities](#Capabilities) `packages` ([PackageCapabilities](#PackageCapabilities)), by the same rules.

<a id="CoreCapabilities"></a>

### `CoreCapabilities`

The `core` primitive capabilities, à la carte.

> **Normative.** An advertised capability value GOVERNS behaviour; it is not decorative. A scope MUST act on what it advertises — honour an option it advertises support for, and decline the request `400` when it advertises `false` — and MUST NOT silently ignore the parameter and return an unqualified success. A discovery flag a client cannot rely on to predict the outcome is a conformance defect, not a nicety.

```lumen
type CoreCapabilities {
  show:       ShowCaps,
  enumerate?: EnumerateCaps,
  pull?:      PullCaps,
  create?:    CreateCaps,
  put?:       PutCaps,
  patch?:     PatchCaps,
  delete?:    DeleteCaps,
  revisions?: RevisionsCaps,
  export?:    ExportCaps,
  import?:    ImportCaps,
  push?:      PushCaps,
  call?:      CallCaps
}
```

| Member | Type | Description |
|---|---|---|
| `show` | `ShowCaps` | Always present — point reads are the floor. See [ShowCaps](#ShowCaps). |
| `enumerate?` | `EnumerateCaps` | Present iff `enumerate` is offered. See [EnumerateCaps](#EnumerateCaps). |
| `pull?` | `PullCaps` | Present iff the `pull` OPERATION is offered — this advertises the operation, not a channel inventory. |
| `create?` | `CreateCaps` | Present iff `create` is offered. See [CreateCaps](#CreateCaps). |
| `put?` | `PutCaps` | Present iff `put` is offered. See [PutCaps](#PutCaps). |
| `patch?` | `PatchCaps` | Present iff `patch` is offered. See [PatchCaps](#PatchCaps). |
| `delete?` | `DeleteCaps` | Present iff `delete` is offered. See [DeleteCaps](#DeleteCaps). |
| `revisions?` | `RevisionsCaps` | Present iff prior revisions are addressable (`revisions`); offered only by a `versioned` scope. |
| `export?` | `ExportCaps` | Present iff `export` is offered. See [ExportCaps](#ExportCaps). |
| `import?` | `ImportCaps` | Present iff `import` is offered. See [ImportCaps](#ImportCaps). |
| `push?` | `PushCaps` | Present iff `push` is offered. See [PushCaps](#PushCaps). |
| `call?` | `CallCaps` | Present iff `call` is offered — the invoke primitive. See [CallCaps](#CallCaps). |

- `pull` — Present iff the `pull` OPERATION is offered — this advertises the operation, not a channel inventory. Which channels exist (the changefeed, and any declared streams) is discovered per-channel; a changefeed-only scope offering `pull` is complete. See [PullCaps](#PullCaps).
- `revisions` — Present iff prior revisions are addressable (`revisions`); offered only by a `versioned` scope. See [RevisionsCaps](#RevisionsCaps).

A scope's scope-wide traits — the capabilities that are not per-primitive. Storage classes, the revision model, and whether aliases are supported live here.

<a id="ScopeCapabilities"></a>

### `ScopeCapabilities`

A scope's scope-wide traits — the capabilities that are not per-primitive.

> **Normative.** THE SCOPE-WIDE TRAITS DO NOT COMBINE FREELY. `versioned` ([RevisionModel](#RevisionModel)) with `reusable` ([IdModel](#IdModel)) is FORBIDDEN, and a scope MUST NOT advertise that pair. Such a scope would keep a tombstone revision and then re-admit the id, so [revisions](#revisions) at that id would answer with the history of TWO unrelated resources — contradicting its own definition, "the history of one resource" — and the `previousRevision` chain, the basis for compensation, would walk across the boundary into a resource the caller never named. A pinned `show` under `?revision=` would likewise resolve one id to two different resources. The prohibition is a consequence of what a revision chain MEANS, not of any implementation's behaviour. So `versioned` ⇒ `permanent`, and equivalently `reusable` ⇒ `unversioned`. The other three combinations are legal and each has its own read of `delete`'s `404` ([delete](#delete)): `versioned`+`permanent`, `unversioned`+`permanent`, `unversioned`+`reusable`.

```lumen
type ScopeCapabilities {
  storageClasses: [StorageClass],
  revisionModel:  RevisionModel,
  idModel:        IdModel,
  aliases?:       AliasCaps,
  bodyFormSpill?: bool
}
```

| Member | Type | Description |
|---|---|---|
| `storageClasses` | `[StorageClass]` | Which persistence classes the scope can honor — a set over `durable` / `ephemeral`. |
| `revisionModel` | `RevisionModel` | Whether the scope mints revisions, scope-wide. See [RevisionModel](#RevisionModel). |
| `idModel` | `IdModel` | Whether a retired id is permanently spent, scope-wide. See [IdModel](#IdModel). |
| `aliases?` | `AliasCaps` | Present iff the scope supports alias resources and the scope-root overlay. |
| `bodyFormSpill?` | `bool` | Present and `true` iff the scope accepts the optional body-form spill for an over-budget request. |

- `storageClasses` — Which persistence classes the scope can honor — a set over `durable` / `ephemeral`. A resource whose class is not honored cannot be hosted. `intrinsic` is universal and never appears here.
- `aliases` — Present iff the scope supports alias resources and the scope-root overlay. See [Alias](#Alias), [AliasCaps](#AliasCaps).
- `bodyFormSpill` — Present and `true` iff the scope accepts the OPTIONAL body-form spill ([Envelope](#Envelope)) for an over-budget read or write guard; absent/false ⇒ an over-budget request is refused `request-too-large`. There is no advertised URL-byte budget — intermediaries, not the origin, impose the limit, so a client is reactive to `414`/`431`/`400`-by-length regardless.

Advertised for `aliases` — its presence signals that `Alias` resources under `sys/aliases/` and the scope-root overlay are active. An alias is always single-hop and same-scope (no chains); any further limits (e.g. a cap on aliases per target) ride here.

<a id="AliasCaps"></a>

### `AliasCaps`

Advertised for `aliases`: its presence signals that alias resources and the root overlay are active.

```lumen
type AliasCaps { ...: any }
```

The installed packages, as a map from each one's local binding to what that binding holds. A map, not one member per package, because bindings are chosen at install and can't be fixed property names; `Capabilities` stays closed, and no binding name is reserved.

<a id="InstalledPackages"></a>

### `InstalledPackages`

The installed packages, keyed by local binding, as at `/sys/packages/<binding>`.

> **Normative.** Each key is a [LocalName](#LocalName), and the same binding addresses the package at `/sys/packages/<binding>`.

```lumen
type InstalledPackages { ...: PackageCapabilities }
```

What one installed package advertises: who it is, the exact version installed, and the operations this scope offers with their limits. The binding (the map key) is the caller's name for it; `package` is the name the package declares, which can differ, as when a second version is installed beside the first.

<a id="PackageCapabilities"></a>

### `PackageCapabilities`

What one installed package advertises, under its binding in [InstalledPackages](#InstalledPackages).

> **Normative.** An installed package's operation is offered iff it is a key of `operations`; a request that needs an operation that is not offered is refused `capability-not-supported`, as for a core primitive. Open by key never means "maybe": an operation that is absent is not offered.

> **Normative.** A package's required operations (every operation its source does not mark `bdp.optional`) are always present when the package is installed.

> **Normative.** `package`, `authority` and `version` identify the package a caller binds by; two publishers' packages of the same name differ by `authority`.

> **Normative.** The record is closed at this layer. Each package's own generated capabilities type (`<Package>Capabilities`) is closed at its version: exactly the operations it declares, each with exactly the limit fields its `bdp.caps` record declares. A caller checks an entry against the type for the `version` the entry states, and ignores operations and limit fields it does not know; a conformance kit reports an entry whose version it does not know as skipped, never passed.

```lumen
type PackageCapabilities {
  package:    LocalName,
  authority:  Authority,
  version:    SemVer,
  operations: { ...: OperationCaps }
}
```

| Member | Type | Description |
|---|---|---|
| `package` | `LocalName` | The name the package declares (not its binding). |
| `authority` | `Authority` | The package's authoritative body, as its members' `packageAuthority`. |
| `version` | `SemVer` | The exact installed version. |
| `operations` | `{ ...: OperationCaps }` | The operations offered, keyed by operation name. See [OperationCaps](#OperationCaps). |

```
One offered operation's advertised limits: the record its package source names with `bdp.caps`, or `{}` when it names none. Open at this layer, because a caller bound by a version constraint may meet a newer minor version with more limits; closed in each package's own generated type.
```

<a id="OperationCaps"></a>

### `OperationCaps`

One offered package operation's advertised limits; `{}` when it has none.

> **Normative.** The limit rules are core's ([CoreCapabilities](#CoreCapabilities)): a NUMERIC limit is the dual of `limit-exceeded`, and exceeding it declines `400`; a BOOLEAN advertised `false` declines the same way; a read ceiling marked `bdp.limit: clamp` clamps and returns a cursor instead of failing.

> **Normative.** The service enforces every limit it advertises, so a caller that ignores a limit it does not know cannot turn it into silent acceptance.

```lumen
type OperationCaps { ...: any }
```

<a id="RevisionModel"></a>

### `RevisionModel`

A scope's revision model — a scope-wide trait, stated outright (no implicit default).

> **Normative.** `versioned` ⇒ the scope mints revisions; write refs are `pinned`, pinned-revision (time-travel) `show` resolves, and the changefeed carries revisions. It also constrains the id model: `versioned` REQUIRES `permanent`, since a revision chain may not span two resources under one id ([ScopeCapabilities](#ScopeCapabilities)). `unversioned` ⇒ the scope mints no revisions; `rev` is absent everywhere except an Intrinsic's validator `rev`, which is not a revision ([StorageClass](#StorageClass)); write refs relax to `unpinned`, and every revision-dependent behaviour relaxes scope-wide. `unversioned` leaves the id model free — both `permanent` and `reusable` are legal with it.

```lumen
type RevisionModel is "versioned" | "unversioned"
```

A scope's id model — a scope-wide trait, stated outright (no implicit default). Whether an id retired by `delete` is permanently spent or may be minted again.

<a id="IdModel"></a>

### `IdModel`

A scope's id model — a scope-wide trait, stated outright (no implicit default).

> **Normative.** `permanent` ⇒ a retired id is never reused for a DIFFERENT resource; a deleted resource may return only as itself, by a `put` with `revive` ([put](#put)). While it is deleted, an unpinned inbound reference to it resolves to the tombstone and faults `410 Gone`; once it is revived the reference resolves again, and pinned references reach their revisions throughout. `create` at that id faults `identity-taken`, and so does a `put` under `ifAbsent`, which asserts the id is free; a bare `put` (no `revive`) instead TARGETS the retired resource and faults `410` — rooting cannot discriminate, since every `put` is id-rooted, so the guard is what does ([put](#put)). Where the scope is also `versioned`, a client that wants to read what the resource WAS pins a revision; the id alone only reaches the tombstone. `reusable` ⇒ a retired id MAY be minted again, and REQUIRES `unversioned` ([ScopeCapabilities](#ScopeCapabilities)). `show` of a retired id faults `404`, a later `create` at that id succeeds, and an unpinned inbound reference MAY therefore resolve to an UNRELATED resource. Pinning is NOT the remedy here and must not be offered as one: a `reusable` scope mints no revisions, so there is no pinned form of the reference to hold. On such a scope a reference cannot be made to survive a delete at all, and a client that needs one must carry identity the scope's ids do not supply.

> **Normative.** The id model is declared, never inferred, and a scope states it outright like its revision model. `permanent` is not a floor every provider can hold: a scope projecting an existing system whose id allocation it does not control is expected to state `reusable` rather than claim a guarantee it cannot keep. Stating `reusable` is conformant; claiming `permanent` and reusing an id is not.

> **Normative.** A scope declaring `reusable` and offering `delete` MUST advertise `precondition` ON `delete` — `precondition` true in [DeleteCaps](#DeleteCaps). It cannot discharge this with `ifRevision`: `reusable` requires `unversioned` ([ScopeCapabilities](#ScopeCapabilities)), so no revision exists for `If-Match` to carry, and `precondition` is the only guard such a scope can offer at all. That it pins by CONTENT rather than by revision is what makes the requirement reachable: a projection with no revision identity can still satisfy it. The guard must be on `delete` specifically, not merely somewhere among the writes — the hazard is a `delete` RETRY against a recycled id, so a scope guarding `put` while leaving `delete` unguarded would satisfy a looser rule and remain unsafe. Without a guard a client has no safe way to retry a `delete` at all, and cannot learn that from a failure, because the unsafe retry SUCCEEDS.

```lumen
type IdModel is "permanent" | "reusable"
```

<a id="ShowCaps"></a>

### `ShowCaps`

Limits advertised for `show`.

```lumen
type ShowCaps {
  selector: bool
}
```

| Member | Type | Description |
|---|---|---|
| `selector` | `bool` | Whether a `select` projection is honored on a read. |

<a id="EnumerateCaps"></a>

### `EnumerateCaps`

Limits advertised for `enumerate`.

```lumen
type EnumerateCaps {
  conditions: [ConditionKind],
  selector:   bool,
  sort:       bool,
  compactFilter: bool,
  matchModes?: [ "substring" | "glob" | "regex" ],
  maxLimit?:  integer
}
```

| Member | Type | Description |
|---|---|---|
| `conditions` | `[ConditionKind]` | The list-condition operators the low-bar filter supports. |
| `selector` | `bool` | Whether a `select` projection is honored. |
| `sort` | `bool` | Whether server-side `sort` (the `?sort=` ordering param, a `[SortKey]`) is offered. |
| `compactFilter` | `bool` | Whether the compact `?where=` dialect is accepted, in addition to the URL-encoded JSON Filter floor every scope accepts. |
| `matchModes?` | `[ "substring" \| "glob" \| "regex" ]` | The `matches` modes the scope honours, when it says; absent, only `conditions` is known. |
| `maxLimit?` | `integer` | The maximum page size, when capped. A ceiling a read pages past: a larger `limit` clamps. |

- `sort` — Whether server-side `sort` (the `?sort=` ordering param, a `[SortKey]`) is offered. A scope advertising `false` faults `400` (`invalid-parameter`) on a `sort` request; one advertising `true` MUST honor the ordering and MUST NOT silently ignore it (the advertised-capability-governs-behaviour rule, [CoreCapabilities](#CoreCapabilities)).
- `matchModes` — optional. Present, it lists exactly the `matches` modes (`using`) the scope honours, and a `matches` in an unlisted mode faults `400` (`invalid-parameter`). Absent, a client knows nothing beyond `conditions`: a scope advertising `matches` may still decline a mode. A write's `precondition` takes the same modes, because its operators are a subset of `conditions`. It is the one sub-option a scope may advertise (D.8's `400` row).

One operator in the low-bar `enumerate` filter. The richer filter / query language is a corelib (query extension) capability, not core.

<a id="ConditionKind"></a>

### `ConditionKind`

One operator in the low-bar `enumerate` filter.

> **Normative.** Each value IS the wire `kind` discriminator — the kebab-cased [listCondition](#listCondition) arm name (e.g. the `containsAny` arm is advertised and sent as `contains-any`, `isType` as `is-type`), per the internally-tagged DU encoding ([Filter](#Filter)). A scope advertises and accepts the same spelling.

```lumen
type ConditionKind is "compare" | "matches" | "has" | "missing" | "contains" | "contains-any" | "excludes" | "is-type" | "not"
```

<a id="PullCaps"></a>

### `PullCaps`

Limits advertised for `pull` (the changefeed and declared streams).

```lumen
type PullCaps {
  sse:      bool,
  jsonl:    bool,
  filter:   bool,
  selector: bool
}
```

| Member | Type | Description |
|---|---|---|
| `sse` | `bool` | Whether live `sse` transport is offered. |
| `jsonl` | `bool` | Whether bulk `jsonl` transport is offered. |
| `filter` | `bool` | Whether a `where` filter is honored on the stream. |
| `selector` | `bool` | Whether a `select` projection is honored on each item. |

<a id="CreateCaps"></a>

### `CreateCaps`

Limits advertised for `create`.

```lumen
type CreateCaps {
  serverAllocatesId: bool,
  clientProposedId:  bool,
  idempotencyKey:    bool
}
```

| Member | Type | Description |
|---|---|---|
| `serverAllocatesId` | `bool` | Whether the server will allocate the id (no `requestedId`). |
| `clientProposedId` | `bool` | Whether a caller-proposed id (`requestedId`) is honored. |
| `idempotencyKey` | `bool` | Whether `create` honors an `Idempotency-Key` header (replay within a scope-defined window). |

- `clientProposedId` — Whether a caller-proposed id (`requestedId`) is honored. One bool across both [RequestedId](#RequestedId) arms — a scope advertising `true` MAY support a subset (e.g. `exact` but not `prefix`) and declines an unsupported arm `400`; per-arm support is discovered by proposing ([create](#create)).

Limits advertised for `put` — which write guards it honors. The `precondition` operator set is ⊆ [EnumerateCaps](#EnumerateCaps) `conditions`.

<a id="PutCaps"></a>

### `PutCaps`

Limits advertised for `put` — which write guards it honors.

```lumen
type PutCaps {
  ifRevision:   bool,
  ifAbsent:     bool,
  precondition: bool,
  revive:       bool
}
```

| Member | Type | Description |
|---|---|---|
| `ifRevision` | `bool` | Whether the `ifRevision` (If-Match) guard is honored. |
| `ifAbsent` | `bool` | Whether the `ifAbsent` (If-None-Match: *) create-if-absent guard is honored. |
| `precondition` | `bool` | Whether the `?precondition=` state guard is honored. |
| `revive` | `bool` | Whether `revive` (`?revive=true`) is honored, bringing a deleted resource back. |

<a id="PatchCaps"></a>

### `PatchCaps`

Limits advertised for `patch`. The `precondition` operator set is ⊆ [EnumerateCaps](#EnumerateCaps) `conditions`.

```lumen
type PatchCaps {
  ifRevision:   bool,
  precondition: bool
}
```

| Member | Type | Description |
|---|---|---|
| `ifRevision` | `bool` | Whether the `ifRevision` (If-Match) precondition is honored. |
| `precondition` | `bool` | Whether the `?precondition=` state guard is honored. |

<a id="DeleteCaps"></a>

### `DeleteCaps`

Limits advertised for `delete`. The `precondition` operator set is ⊆ [EnumerateCaps](#EnumerateCaps) `conditions`.

```lumen
type DeleteCaps {
  ifRevision:            bool,
  precondition:          bool,
  referentialIntegrity?: bool,
  cascade?:              bool,
  dryRun?:               bool
}
```

| Member | Type | Description |
|---|---|---|
| `ifRevision` | `bool` | Whether the `ifRevision` (If-Match) precondition is honored. |
| `precondition` | `bool` | Whether the `?precondition=` state guard is honored. |
| `referentialIntegrity?` | `bool` | Present and `true` iff the scope ENFORCES `cascade`-typed structural integrity ([rel](#rel)). |
| `cascade?` | `bool` | Present and `true` iff `delete` accepts `?cascade=true` to REAP `cascade`-typed dependents. |
| `dryRun?` | `bool` | Present and `true` iff `delete` accepts `?dryRun=true` to preview the outcome without committing. |

- `referentialIntegrity` — Present and `true` iff the scope ENFORCES `cascade`-typed structural integrity ([rel](#rel)): a `delete` without `cascade` faults `referential-integrity` (409) rather than letting a `cascade`-typed dependent dangle. Absent/false ⇒ the scope tracks no such dependents and every reference dangles (the base behaviour).
- `cascade` — Present and `true` iff `delete` accepts `?cascade=true` to REAP `cascade`-typed dependents. Requires `referentialIntegrity` (nothing to reap without the disposition tracked); a `cascade=true` request to a scope without it faults `invalid-parameter` (400) — an advertised-false optional capability, not an un-offered primitive.

<a id="RevisionsCaps"></a>

### `RevisionsCaps`

Limits advertised for `revisions`; present only on a `versioned` scope (prior revisions are addressable).

```lumen
type RevisionsCaps {
  selector: bool
}
```

| Member | Type | Description |
|---|---|---|
| `selector` | `bool` | Whether a `select` projection is honored on `revisions`. |

- `selector` — Whether a `select` projection is honored on `revisions` — advertised per-op, as `show`/`enumerate`/`export` advertise their own. A scope advertising `selector: false` faults a `select` request `400` (`invalid-parameter`).

<a id="ExportCaps"></a>

### `ExportCaps`

Limits advertised for `export`.

```lumen
type ExportCaps {
  revisions: bool,
  selector:  bool
}
```

| Member | Type | Description |
|---|---|---|
| `revisions` | `bool` | Whether the export can include prior revisions (history), not only the current state. |
| `selector` | `bool` | Whether a `select` projection is honored on the export — advertised per-op, as the other reads advertise their own. |

<a id="ImportCaps"></a>

### `ImportCaps`

Limits advertised for `import`.

```lumen
type ImportCaps {
  historyRestore: bool,
  window?:        integer
}
```

| Member | Type | Description |
|---|---|---|
| `historyRestore` | `bool` | Whether importing prior revisions (history restore) is honored. |
| `window?` | `integer` | The admission window — how many export records the scope will accept before backpressure, when bounded. |

- `window` — The admission window — how many export records the scope will accept before backpressure, when bounded. Its PRESENCE advertises resumable/backpressured import ([ImportAck](#ImportAck)); absent ⇒ one-shot import only (a single `complete` ack, no resume). Mirrors [PushCaps](#PushCaps) `window`.

<a id="PushCaps"></a>

### `PushCaps`

Limits advertised for `push`.

```lumen
type PushCaps {
  maxBatch?: integer,
  window?:   integer
}
```

| Member | Type | Description |
|---|---|---|
| `maxBatch?` | `integer` | The maximum number of events accepted in one batch, when capped. |
| `window?` | `integer` | The admission window — how many events the channel will take before backpressure, when bounded. |

Limits advertised for `call` — the invoke primitive. Presence here in [CoreCapabilities](#CoreCapabilities) advertises that `call` is offered as a Core primitive (never a packaged operation). It carries no limits, so the record is empty.

<a id="CallCaps"></a>

### `CallCaps`

Limits advertised for `call` — the invoke primitive.

```lumen
type CallCaps { }
```

# 4. Conformance — what a Core service MUST provide

A conformance suite is built from this spec, not from any implementation. Each `---requirement:` line above is a conformance point; the list below gathers the store-wide guarantees (harvested from the prose Core §10).

These guarantees are NOT unconditional, and reading them as such is a known trap: a guarantee naming a primitive binds a store only where that primitive is offered, and one naming a revision or a retired id is conditioned by the scope's declared models ([ScopeCapabilities](#ScopeCapabilities)). The conditions are written into the entries below that carry them. A suite that derives an unconditional obligation from this list will fail a conformant store on a guarantee its declared models never promised.

So the count of this list is not its shape. Fourteen entries, and SIX of them are conditional: 1, 5 and 14 bind only under a model the scope declares, while 6, 11, 12 and 14 bind only where the primitive is offered (14 carries both gates; 11 binds only where `pull` offers a changefeed). The remaining eight bind every store. Do not partition this list as "eleven unconditional and three gated" — that count is only reachable by reading "unconditional" as "not model-conditioned", which silently drops the offering gate on 6, 11 and 12.

A suite CITING any of the six is not thereby testing it — the citation must carry the GATE the entry names, or the case asserts against scopes the guarantee was never addressed to. A case whose precondition is that one of these guarantees is false is testing the relaxation, which is sound, and is not evidence about the guarantee.

A second axis, distinct from conditionality, is BLACK-BOX OBSERVABILITY: whether a portable suite probing only the offered HTTP surface can establish an assertion AT ALL. Along it the `---requirement:` points and the guarantees here fall into four classes:

- STRUCTURAL — establishable from the shape of a single response, wherever the producing op is offered;
- WIRE-BEHAVIORAL — establishable across a sequence of offered calls;
- CAPABILITY-GATED — observable only where the gating primitive/model is offered (e.g. the changefeed guarantee 11 only under `pull`), unobservable rather than false otherwise;
- CRASH-TEST / UNOBSERVABLE-BY-CONSTRUCTION — not establishable from the offered wire surface at all: `Rev` "never parsed or inspected" (internal opacity), "provenance is never invented" (a negative no probe can close), and a durable change record kept by a scope that offers no changefeed or `export` to read it back.

The last class names real provider obligations a portable suite cannot witness; the suite DOCUMENTS these as coverage limits. A conformance claim records, per cited assertion, the class under which it was established — a citation carrying no establishing observation is a coverage gap, not a pass. (Splitting a compound `---requirement:` into its per-clause testable assertions is tracked separately, #700.)

Discovery advertises, per scope: the primitives offered; whether history / patch / push are offered; which storage classes `create` accepts; which invocation modes are refused; the max request-context size; and where the changefeed is. A request that needs an un-offered primitive is refused `capability-not-supported`; an optional feature is never half-present (an advertised-false option is declined at 400, not here).

A conformant store keeps the guarantees below. They are the store-wide conformance points; each declaration's own points sit in its `Requirements` section.

## Requirements

1. A stable identity per resource — never changed, and under `permanent` ([IdModel](#IdModel)) never reused for a different resource (a deleted resource may return only as itself, by `put` with `revive`); opaque local part. Under `reusable` a retired id MAY be minted again, which is what that model declares. The id is the scope's public name for the resource. How a store locates the resource — any internal key, and any change to it — is not part of the protocol: it is never written in place of the id, and changing it is not a change to the resource.
2. A type per resource — the (authority, type) pair, frozen at inception when the authority is pinned.
3. A body and metadata it stores and does NOT interpret.
4. A storage class per resource — `durable` | `ephemeral` | `intrinsic`; whether revisions are kept is the scope's revisionModel, not a per-resource field.
5. Under `versioned` ([RevisionModel](#RevisionModel)), a revision per resource that changes exactly when its state changes. Under `unversioned` no revision is minted and `rev` is absent everywhere (an Intrinsic's validator `rev` aside, [StorageClass](#StorageClass)), so this guarantee is vacuous rather than violated.
6. History where offered — prior revisions addressable; offered or not, discoverable.
7. A transaction marker shared by everything committed together.
8. A cause minted once per incoming request, stamped on every effect it sets off.
9. A durable change record per resource per commit — none for a failed or no-change request.
10. Provenance saved with the change, immutable, never invented.
11. Where `pull` is offered, a changefeed at /sys/changes carrying every commit (replication included); where `pull` is not offered there is no changefeed, though the commit record (9) and its provenance (10) are still kept.
12. Where `export` is offered, an export consistent with itself, with the cursor that matches it.
13. An authorization view — a hidden resource reads exactly as a missing one.
14. Where `delete` is offered, deletion that does not erase — under `permanent` the id stays accounted for, and where the scope is also `versioned` the tombstone revision is kept. A `reusable` scope retains neither record ([delete](#delete)); that is the declared model, not a breach of this guarantee.

# Appendix A. Worked examples (wire representations)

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

# Appendix B. The attribute vocabulary

```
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
```

- `bdp` — protocol markers: `{ kind: "primitive", primitive: "show", id: "<uri>" }`.
- `openapi` — projection control: `{ operationId, method, pathItem, tags, params, paramGroups, request, success, problem, responses, responseHeaders }`.
- `jsonschema` — base-type refinements `{ format }`, `{ pattern }`, `{ minLength }`, `{ closed }`; and `{ open: true }` on a `union` declaration → OPEN lowering (the `oneOf` admits an unrecognized arm — [IdentityBasis](#IdentityBasis), [Outcome](#Outcome)), consumed by the generator, never emitted.
- `doc` — reference-rendering mode: `{ style: "http" | "rpc" }`.
- `requirement` — a conformance statement, lowered to a numbered MUST/SHOULD line.
- `referential-integrity` — on a relationship TYPE: `cascade` | `dangle` (default `dangle`), the delete-time disposition of its `source`/`target` edges ([rel](#rel), [delete](#delete)). Inherited through `is`, like the graph modifiers. Authoring metadata — it governs conformance, not a wire field; a `ref<T>` body property is always `dangle` in 0.2.3 (a per-property opt-in is a later profile).

Request and reply context lower to headers: `requestContext` → `BDP-Cause` / `BDP-Provenance` / `BDP-Metadata` request headers; `replyContext` → `BDP-Cause` / `BDP-Transaction` / `BDP-Metadata` reply headers.

# Appendix C. Lowering — Lumen → JSON Schema & OpenAPI (the isomorphism)

The lowering is deterministic and structure-preserving: a Lumen declaration and its JSON Schema are the same shape. The one thing that does not round-trip is nominal identity — two structurally-equal `type`s are distinct in Lumen but identical in JSON Schema (which is structural). So the map is an isomorphism on structure; identity is the quotient it factors out. On the wire a Resource carries only `type` (a path), never its Lumen type name.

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

```
**Operations → OpenAPI.** An operation carrying `---bdp: { kind: "primitive" }` and
`---openapi: { … }` lowers to one path item + operation:
```

| `openapi` key | OpenAPI |
|---|---|
| `method` | the HTTP method |
| `pathItem` | the path (resource / scope / channel / operation) |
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

```
Counting the fault surface — read BOTH response forms. Eleven of the twelve primitives declare
their 4xx/5xx rows through `problem { status: [ … ] }`, and `call` alone uses `responses [ … ]`,
because its statuses carry distinct bodies. A counter that reads only the shorthand silently drops
`call`'s 409 — its only >=400 row — and undercounts the surface by one (49 where the answer is 50).
The explicit form is NOT an inconsistency to normalize away: the shorthand asserts "this status
carries a Problem", and `call/409` does not.
```

So `call/409` is the ONLY >=400 response in this binding whose body is not a Problem: it is `application/json` + `Reply`, against `application/problem+json` + `Problem` everywhere else. A conformance case for it asserts a Reply, and the response content type is the discriminator — machine-checkable, no prose needed. A second non-Problem >=400 response would make this a class rather than an exception, and should be ruled on rather than assumed Problem-shaped.

**Normative & context → prose / headers.**

- `---requirement: …` — one numbered MUST / SHOULD / MAY line in the generated reference, plus an `x-normative` note on the lowered schema/op.
- BDP-* context — lowers to request/reply headers (Appendix B), never to the URL or body: the body carries the value, the headers the context.

# Appendix D. The HTTP/BDP binding

BDP is an HTTP protocol; this binding is normative. core.lumen is the home of all normative material, HTTP included (bdp.md is the overview / transclusion shell). The route table in §3 and the per-primitive `openapi` annotations lower to a generated OpenAPI document (`/bdp/openapi`); this appendix states the parts that span operations — the URL space, discovery, write guards, read projection, headers, status codes, Problem codes and cross-origin access.

## D.1 The URL space & the action fence

Three parts (see [PathString](#PathString) and the §3 route table):

- **an ID space** — a resource is `/{id}`, `{id}` a free, slash-bearing string.
- **noun roots** — `/sys/*` in-band system RESOURCES (show-addressable beads: `/sys/changes`, `/sys/capabilities`, `/sys/aliases/*`); `/bdp/*` the protocol's own fixed routes & artifacts (`/bdp/openapi` — static only).
- **the ACTION FENCE `/-/`** — a bare `-` segment separates a resource id (left) from a protocol action or projection (right): `/{id}/-/revisions`, `/{opPath}/-/call`, `/{channel}/-/pull`, `/{channel}/-/push`; at the scope root the left side is empty, so `/-/enumerate`, `/-/create`, `/-/export`.

The fence, not a `:verb` suffix, carries actions: an id is a free string, a `:` has URL-reference scheme ambiguity, and real-world ids already bear colons. PARSE: match the fence on the RAW path (pre-decode) as the LAST `/-/`; validate the right side against the closed, fence-free action set (else 404). No id segment may be a bare `-`: a literal hyphen-only segment is percent-encoded (`%2D`) and a write minting an unencoded one is refused, so `%2D` never forges the fence. Scope bulk actions `export`/`import` ride the fence too: `GET /-/export`, `POST /-/import`. `/bdp/*` holds static artifacts only.

## D.2 Discovery (the floor)

- `GET /` → `ServiceDescriptor` ([ServiceDescriptor](#ServiceDescriptor)) — a thin signpost: `{ version, scope?, base?, links }`. The `links` repeat in a `Link` header (RFC 8288).
- `GET /sys/capabilities` → the scope's live `Capabilities` (a `show` on a bead).
- `GET /bdp/openapi` → the static OpenAPI contract.

The fixed paths ARE load-bearing: a client MAY hardcode `GET /`, `GET /sys/capabilities`, `GET /bdp/openapi`. Relations are an OPTIONAL convenience mirroring them, in `links` and a `Link` response header (RFC 8288, body authoritative): `service-desc` → `/bdp/openapi` and `service-meta` → `/sys/capabilities` are the RFC 8631 registered relations (the OpenAPI location is advertised the traditional way, `Link: </bdp/openapi>; rel="service-desc"`); `service-doc` → docs; the changefeed uses the BDP extension relation `tag:bdp.dev,2026:rel/changes` → `/sys/changes` (never a bare `changes` token). The mandatory floor is `show`, `GET /`, and a readable `/sys/capabilities`.

`GET /` and `GET /sys/capabilities` MUST answer without credentials: a client learns what a scope is and what it offers before it authenticates. Any other read MAY require authentication. A scope that must stay private restricts at the network level, not by locking its discovery.

## D.3 Write guards (preconditions — request line, never the body)

A guard says what must be true to proceed; it is request metadata, carried by a header or the query string, NEVER the payload. So a `put` body is only ever the resource and a `patch` body only ever the JSON Patch. Four guards:

| guard | meaning | on failure |
|---|---|---|
| `create` | fail-if-exists is create's nature | `identity-taken` (409) |
| `If-Match: "<Rev>"` | revision / OCC guard (put/patch/delete). `<Rev>` in any header is the double-quoted strong entity-tag (RFC 9110 §8.8.3). | stale ⇒ `revision-mismatch` (412) |
| `If-None-Match: *` | create-if-absent (put) | present ⇒ `identity-taken` (409 — one id-taken status, shared with create) |
| `?precondition=<Filter>` | STATE guard (put/patch/delete): the current resource must satisfy the flat-AND [Filter](#Filter) (the same grammar `enumerate`'s `where` uses, projected onto the query string) | fails ⇒ `precondition-failed` (412) |

```
A `precondition` too large for the URL budget MAY spill to an OPTIONAL, advertised
([[core.lumen#ScopeCapabilities]] `bodyFormSpill`) `query`-tier body-form
(`POST /{id}/-/{put|patch|delete}`, media type `application/vnd.bdp.envelope+json`, body =
[[core.lumen#Envelope]]: `representation` for put — the FULL rep, never a bare body — `patch` for
patch, `precondition?` throughout) — the ONE place a write envelope appears; the
`If-Match`/`If-None-Match` guards keep riding their headers. A scope that does not advertise spill
refuses an over-budget guard with `request-too-large`. Direct `DELETE` has no body and carries its
guard on the request line; an over-budget delete guard MAY still use the advertised POST spill (an
`Envelope` with `precondition` only, no body).
```

One read guard sits beside them. On an `intrinsic` resource ([StorageClass](#StorageClass)), a `show` with `If-None-Match: "<rev>"` answers `304 Not Modified` when the content-derived validator `rev` is unchanged, and the current representation otherwise. It is how a client detects a change to a computed resource such as `/sys/capabilities`. A pinned `show` or a `revisions` read of an Intrinsic faults `400` (`invalid-parameter`).

## D.4 Reads: projection & the POST spillover

```
`show` `?include=`/`?omit=`/`?expand=` (or the full `?select=`), and `enumerate` `?where=`, `?sort=` + the selector
params, project onto the query string (the selector lowers to the CLI-matching params; the flat-AND
Filter lowers to URL-encoded JSON, or an advertised compact dialect; the `[SortKey]` lowers to
URL-encoded JSON only), giving a projected read its
own cacheable URL. When the query string overruns the URL budget, the read MAY re-send under the
fence as a body-form carrying the `ReadRequest`: where `bodyFormSpill` is advertised a service
answers `POST` (`/-/enumerate`, `/{id}/-/show`) and MAY answer the draft HTTP `QUERY` method. A body-form
read is SAFE and app-idempotent (it mutates nothing); it is not cached by default, so a client
prefers the query-string form when it fits. There is NO advertised URL-byte budget: the limit is
imposed by intermediaries (proxies/CDNs/browsers), not the origin, so a client reacts to
`414`/`431`/`400`-by-length (and MAY spill proactively above a conservative built-in threshold)
regardless of what the origin would accept.
```

## D.5 Request context (headers — never the URL or body)

| header | carries |
|---|---|
| `BDP-Cause` | a bare cause token |
| `BDP-Provenance` | the caller's provenance part, a closed `CallerProvenance`, as JSON (ASCII, escaped), on `call` and every write |
| `BDP-Metadata` | per-request metadata, as JSON |
| `Idempotency-Key` | opaque client replay key for `create` (iff `CreateCaps.idempotencyKey`) |

Rules: one header per member; each appears at most once; header names use hyphens, never underscores. The three together have a floor of 4096 bytes a Scope MUST accept; oversize ⇒ `request-too-large`, never truncated. A browser EventStream reader sends no request context — allowed, since every member is optional.

## D.6 Reply context (response headers)

| header | carries |
|---|---|
| `BDP-Cause` | always present |
| `BDP-Transaction` | present only where the request made exactly one commit |
| `BDP-Metadata` | per-reply metadata |
| `BDP-Cursor` | the resume cursor of a jsonl read — an `export` cut across requests ([export](#export)) or a jsonl `pull` ([pull](#pull)): the jsonl analogue of the `Page` body's cursor and the SSE event id (D.7). On `export` it is present on a chunk that is NOT the last (resume the next by `after`) and ABSENT on the final chunk, which carries `ExportEnd` instead. On `pull` it is present while the channel continues and ABSENT on the read that delivers the last event of a finite channel ([Cursor](#Cursor)) |
| `Link` | discovery relations (RFC 8288), mirroring `links` — on `GET /` and, for `service-desc`, advertisable on any response |
| `ETag` | the resource's `Rev` as a STRONG entity-tag, double-quoted (`ETag: "<Rev>"`), so `If-Match: "<Rev>"` is a conformant ETag check |
| `Content-Location` | the canonical id of the returned representation — on an alias rewrite (it names the target) and on a body-form (POST-tunneled) read/write. A cache keys on the REQUEST target URI, not on this header; an unsafe request invalidates the named URI per RFC 9111 §4.4 |
| `Location` | the new URL on `create` |
| `Vary` | the request headers the representation depends on — at least `transport` and `Accept` on a content-negotiated read — so a shared cache keyed on the request URI never serves one request's representation to another (RFC 9110 §12.5.5) |

The body is the value alone; the context rides in the headers.

## D.7 Content types

| media type | used for |
|---|---|
| `application/json` | a value / one windowed page; a ServiceDescriptor |
| `application/jsonl` | bulk stream (pull / export; push / import body). For the `import` body it is REQUIRED, PRESENT-OR-FAULT as for a direct `patch`: an `import` whose `Content-Type` names another media type, or omits the header, faults `415` |
| `text/event-stream` | live pull (SSE); the SSE event id is the cursor, so a reconnect's `Last-Event-ID` resumes exactly as `after`. A finite channel ends with an event named `end` ([pull](#pull)) |
| `application/json-patch+json` | the direct `patch` body (RFC 6902). REQUIRED means PRESENT-OR-FAULT: a direct `patch` whose `Content-Type` names another media type, OR OMITS THE HEADER, faults `415`. Absence is not the lenient case — a requirement that bites only when you declare something else can be evaded by declaring nothing, and an omission must never downgrade a guarantee. The guarantee here is that RFC 7396 merge-patch is never silently applied; one mistake gets one fault, so a wrong OR missing media type is `415`. |
| `application/vnd.bdp.envelope+json` | the OPTIONAL body-form spill body ([Envelope](#Envelope)): a POST `/{id}/-/{put\|patch\|delete}` carrying an over-budget guard |
| `application/problem+json` | every failing body (RFC 9457 Problem) |

## D.8 Status codes

- **200** — show / put / patch / enumerate / revisions / pull success; call → outcome success.
- **201** — create success — `Location`: the new URL.
- **400** — `malformed-request` / `invalid-parameter` / `validation-failed` — a malformed or invalid request. Shapes that reach it. A BAD BODY (`malformed-request`): unparseable JSON, a patch that is not a JSON-Patch array, a truncated export. AN INVALID PARAMETER VALUE (`invalid-parameter`) — INCLUDING A DECLARED OPTION THE SCOPE DOES NOT SUPPORT, advertised at no finer granularity: a filter sub-operator (`in` / `glob` / `regex`) under an advertised kind, a `select` on a read whose caps carry no `selector`, a per-op `filter` with no advertisement, an import `idRoot`. BDP deliberately does not advertise support at this sub-capability granularity — a client sends and may be declined rather than discovery carrying every sub-option — with ONE exception: a scope MAY list the `matches` modes it honours in [EnumerateCaps](#EnumerateCaps) `matchModes`, and a mode it does not list is declined the same way. A missing advertisement does not change the fault, only a client's ability to predict it: the option is IN the operation's vocabulary and simply unsupported, so it declines `invalid-parameter`, not malformed. ("Declared" means the operation's SIGNATURE — the normative source for an input; a signature-declared option is subject to this rule even where the op's `openapi` annotation omits it, that omission being a declaration divergence the drift check catches, not a behaviour exemption.) A VALIDATION FAILURE (`validation-failed`): a well-formed body whose values violate a declared constraint or a limit of the scope itself, such as a number it cannot store exactly, and not an identity conflict (`409`). Or A WRITE GUARD THE OPERATION DOES NOT DEFINE (`malformed-request`) — `If-None-Match: *` on `patch` or `delete`, whose [PatchCaps](#PatchCaps) and [DeleteCaps](#DeleteCaps) carry no `ifAbsent` field at all (only [PutCaps](#PutCaps) does): an out-of-vocabulary guard is not an advertised option carrying a bad value, it is an input the operation does not have. The line is drawn by VOCABULARY, not by whether a caps field advertises the option: an input IN the operation's vocabulary — advertised `false`, OR unsupported with no advertisement at that granularity — is a decline it can state (`invalid-parameter`, or `validation-failed` for a constraint breach); only an input OUTSIDE the vocabulary is `malformed-request`. *(400, continued.)* A request exceeding an advertised capability bound (`limit-exceeded` — a batch over `maxBatch`, fixed by shrinking) ALSO resolves here. `malformed-request`, `invalid-parameter`, `validation-failed` and `limit-exceeded` all resolve here.
- **409** — call → a declared failure (ruled); any id collision — `create` fail-if-exists OR `put` + `If-None-Match: *` (`identity-taken`); also some Problems
- **412** — a failed guard on put / patch / delete — a stale `If-Match` (`revision-mismatch`) or a `precondition` the resource does not satisfy (`precondition-failed`). A present `If-None-Match: *` collision is NOT 412: it is `identity-taken` (409).
- **413** — CLIENT-REACTIVE, never origin-declared (`request-too-large`): a request refused as too large. NO operation declares it — ruling D undeclared it from `put`/`patch`/`delete` — because the threshold it would fire at is advertised nowhere. The URL-guard budget is undeclared, and D.5 declares no advertised request-context max — only a 4096-byte floor a Scope MUST ACCEPT. A client handles this reactively; no portable conformance case can construct the boundary.
- **414** — CLIENT-REACTIVE, never origin-declared: the read's query string exceeds the URL budget — retry as a body-form POST. NO operation declares it — ruling D undeclared it from `show`/`enumerate`/`revisions`/`export` — because the limit is imposed by intermediaries (proxies/CDNs/browsers), not the origin, so the origin is not the conformance point and cannot be made to emit one at any length; intermediaries may instead surface it as `431` or a length-related `400`.
- **415** — `unsupported-media-type` — a direct `patch` body whose media type is not `application/json-patch+json`, or that omits `Content-Type` (a body-form patch under `application/vnd.bdp.envelope+json` is exempt); an `import` body whose media type is not `application/jsonl`, or that omits `Content-Type`
- **404** — `resource-not-found` — `show` of an absent resource, or `pull` of an absent channel; an unknown action to the right of the `/-/` fence
- **405** — `channel-not-pullable` / `channel-not-pushable` — pull / push on the wrong channel direction; `capability-not-supported` — patch where a Scope offers no patch, or any un-offered primitive (an un-offered primitive is declined here, never 501)
- **410** — `resource-erased` — `show` of an erased resource, or `pull` of a retired channel; `cursor-expired` — `pull` below the retention floor
- **401** — `unauthenticated` — a request without valid authentication where the scope requires it. CROSS-CUTTING: any operation may answer it, so it is stated here once rather than in each operation's `problem` set; `WWW-Authenticate` MAY name the scheme.
- **403** — `forbidden` — an authenticated principal not permitted the operation on the target. CROSS-CUTTING: any operation may answer it; stated here once, not declared per-op. A scope with NO authentication model emits neither 401 nor 403: declaring these binds only scopes that authenticate, so a binding with no auth model producing neither is conformant, not deficient. (They are declared-but-unemittable for such a scope — the benign mirror of the emitted-but-undeclared orphans this reconciliation closes.)
- **429** — `rate-limited` — the client exceeded an allowed request rate; the `retry` member MAY carry when to try again. CROSS-CUTTING: any operation may answer it; stated here once, not per-op.
- **4xx** — the declared fault surface: each 4xx row above is a conformance point an operation may be required to emit. The body is the Problem, carried at the Problem's own status.
- **5xx** — OFF-SURFACE — not declared per-op and not a conformance point. A scope MAY answer any operation with a 5xx, and the origin is often not even the producer: the HTTP server framework beneath the binding (a panic, a timeout) or an intermediary (proxy, load balancer, CDN → 502/503/504) can emit one the binding never chose. So, as ruling D reasons for 414, no portable conformance case can require or forbid a 5xx — the origin is not the conformance point for it. The body is a Problem BY CONVENTION when the origin emits it (it MAY carry a `code` and a `retry` member) and MAY be absent when an intermediary does; a client MUST treat any 5xx as a generic, possibly-retryable transport/server failure, NEVER a protocol outcome to branch on. A 5xx answered by something other than the service (a proxy, gateway or load balancer) need not be a Core `Problem`, and a client MUST NOT treat a schema mismatch on a 5xx as a protocol fault.
- **503** — `temporarily-unavailable` — the service is up but declining; retry later. It is the shape for a deliberate backpressure signal, and a registered D.9 code, so a 503 the service emits validates as a Core `Problem`. It stays off-surface like the rest of the 5xx band: not declared per-op and not a conformance point.

## D.9 Problem codes (BDP extension member `code`; stable `type` URIs)

`code`/`retry` are BDP extension members, not RFC 9457 core; each code has a stable problem-type URI `tag:bdp.dev,2026:problem/<code>` carried in the Problem `type` member. The Core register is the twenty codes of [ProblemCode](#ProblemCode) — Appendix D.9 AS A TYPE, lowered to a JSON `enum`. A consumer derives the register from that schema rather than from any prose catalogue; the set is not transcribed here, so there is no second copy to drift. (Three more codes are NOT Core codes and NOT in `ProblemCode`: the call-dispatch codes `callable-not-found` and `callable-unavailable`, and the Types code `type-not-installed`, which belong to the `call` and Types extensions. Those extensions are NOT YET WRITTEN, so these three are currently registered NOWHERE — a Core+extensions scope MAY emit them, and each gains a declared home when its extension lands its own `ProblemCode`. Until then they are deliberately unregistered, by design, not promised to extensions that exist.)

## D.10 Cross-origin browser clients (CORS)

A browser script on another origin reaches a scope only through CORS (the Fetch standard), and a scope that gets it partly right fails ONLY in browsers: every server-side client still works. This section binds a scope that intends to serve such clients. A scope that does not is unaffected, and which origins a scope admits is its own policy, not Core's.

**The preflight.** A CORS preflight (`OPTIONS` carrying `Access-Control-Request-Method`) is not a BDP operation: it binds to no primitive, is in no operation's `problem` set, and is no operation's conformance point. Such a scope MUST answer it BEFORE authentication and authorization — a preflight carries no credentials by construction, so a scope that gates it refuses every cross-origin browser client — and MUST compute the answer from the ROUTE TABLE alone (the methods and headers this binding defines for a URL of that shape; D.1 and §3), NEVER from the state of the resource addressed or from what the eventual caller is permitted. A preflight that answered differently for a present and an absent resource, or a visible and a hidden one, would disclose existence to an unauthenticated origin — which the authorization view forbids even to an authenticated caller (§4, guarantee 13). So `Access-Control-Allow-Methods` MAY name a method the real request is then refused: a preflight is not a permission oracle, and a client MUST NOT read it as one.

**Request headers the scope allows.** `Access-Control-Allow-Headers` MUST admit every request header this binding defines that a browser will not send cross-origin unasked:

| header | why |
|---|---|
| `BDP-Cause`, `BDP-Provenance`, `BDP-Metadata` | the request context (D.5) |
| `Idempotency-Key` | the `create` replay key (D.5), where the scope offers it |
| `If-Match`, `If-None-Match` | the write guards (D.3) |
| `Content-Type` | no BDP request media type is CORS-safelisted (D.7); without it a direct `patch`, which is present-or-fault on its media type, cannot be sent at all |
| `Accept` | content negotiation on a read (D.7); safelisted only within the Fetch standard's limits on its value |

Where the scope authenticates by a request header, it admits that header as well (`Authorization` for an HTTP authentication scheme). Core names no authentication scheme, so it names no such header.

**Response headers the scope exposes.** A script can read only the CORS-safelisted response headers unless the scope names more, so `Access-Control-Expose-Headers` MUST name the reply context (D.6): `ETag`, `BDP-Cause`, `BDP-Transaction`, `BDP-Metadata`, `BDP-Cursor`, `Link`, `Content-Location` and `Location`. These are load-bearing for a script, not decoration: without `ETag` a browser client cannot make a revision-guarded write (it never learns the `Rev` to send in `If-Match`), and without `BDP-Cursor` it cannot resume a chunked `export`. `Vary` is left out — caches read it, scripts do not. `WWW-Authenticate` SHOULD be exposed, and MUST be where the `401` challenge is the only way a client learns the scope's authentication scheme: the Problem body carries `unauthenticated` but never the scheme (D.8).

**Caching.** A response whose `Access-Control-Allow-Origin` echoes the request's `Origin` depends on that request header, so it names `Origin` in `Vary`. That is the existing `Vary` obligation ([Transport](#Transport)) applied, not a new one; a scope that answers `Access-Control-Allow-Origin: *` to every request does not vary by `Origin`.

**Before credentials.** The discovery floor (D.2) answers without credentials, so a browser client on another origin can learn the scope's version, capabilities and contract before it authenticates. How a browser `EventSource` authenticates a live `pull` across origins (it can set no request header) is not Core's: the authentication guidance covers it (`specs/guidance/authentication.md`).
