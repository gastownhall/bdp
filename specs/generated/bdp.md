<!-- GENERATED from specs/src/bdp.md by scripts/generate-bdp-narrative.py. Do not edit; change the source and regenerate. -->

# BDP Protocol

BDP is a protocol for storing, naming, reading and changing versioned resources
over HTTP. Every resource has a stable identity, a type, and a body. A small,
fixed set of operations works the same way over every resource, whatever its
type. On top of that uniform base, a resource whose body follows a declared
schema is a **bead** — the unit a domain model is built from.

The slogan is **BDP = Beads × HTTP**. Beads give the data model; HTTP gives the
transport and the status vocabulary. This document explains the model and the
reasons behind it. It does not restate the exact shapes.

## How to read the specification

There are three layers, and each has one job.

- **The formal source** is [`core/core.lumen`](core/core.lumen). It is
  authoritative. Every shape, every operation, and every normative rule is
  written there, once, at the declaration it belongs to. When this narrative and
  the formal source disagree, the formal source is right.
- **The reference** is [`generated/core.md`](generated/core.md). It is generated
  from the formal source, never written by hand. It shows each form as its Lumen
  fragment followed by a member table, with the normative rules as labelled
  callouts.
- **This narrative** is the context. It says what the model is, how the areas fit
  together, and why the shapes are what they are. It cites a form by its id, for
  example [Resource](core.md#Resource), and leaves the exact fields to the reference.

The normative rules are not lost in this split. Each one is a `/// normative:`
line on its form in the formal source. They are the conformance points, and the
[conformance section](#12-conformance-and-the-normative-rules) below gathers the
store-wide ones.

A service may offer only part of the operation set. What it offers, it advertises
through discovery. Nothing here assumes more than a service claims.

---

## 1. Identity and scopes

A resource is named by an **id**, and the first thing to understand is how to read
one. The decoder ring is the id's `scope` ([Scope](core.md#Scope)), which has three
readings: absent (equivalently `null`) means the id is a local name in the store
you are talking to; a store URL means another BDP store, with the id relative to
it; and the literal `"uri"` means the id is itself an absolute URI, for a resource
that lives outside any store. An id is a [ResourceId](core.md#ResourceId) — a scope, the
id within it, and an optional revision.

Whether resources are versioned is a scope-wide trait, the scope's revision model
([RevisionModel](core.md#RevisionModel)): a versioned scope mints a new revision on every
change (and a reference may pin
one), while an unversioned scope mints none. In a versioned scope a
[Rev](core.md#Rev) names one revision, and a [Digest](core.md#Digest) is a content
hash that also serves as a revision, so an external, verifiable pin and a local
revision satisfy the same field. A reference that carries a revision is pinned to
that exact version; one that does not floats to the current version.

The revision model and the id model ([RevisionModel](core.md#RevisionModel),
[IdModel](core.md#IdModel)) do not combine freely. A scope that keeps revisions
cannot also reuse a retired id: the history at that id would run across two
unrelated resources, and a pinned reference would resolve one id to two different
things. So keeping revisions means ids are permanent, and reusing ids means there
are no revisions. A store that today does both is not yet conformant, and becomes
so by giving up exactly one of them. Keep revisions, and it stops reusing ids: it
records each retirement, so asking for a spent id faults rather than silently
starting a new life, and it keeps each deleted resource's tombstone revision.
Keep id reuse, and it gives up revisions and everything that rests on them —
pinned reads, the revision write-guard, the pinned form of a reference — and,
that guard gone, it leans on a content precondition to make a [delete](core.md#delete)
safe to retry. It cannot keep both; the only choice is which to surrender.

There is one reference world. A resource names another only through a
[ref](core.md#ref), and the pin, when there is one, lives in its `rev`. This
keeps "which resource" and "which version" in one place instead of two.

Two first path segments are reserved: `bdp` for the protocol's own routes, and
`sys` for in-band system resources such as the change log at `/sys/changes`.

A scope may also give a resource a second name — an alias. An alias is not a
special operation; it is itself a resource, an [Alias](core.md#Alias) bead that
lives under the reserved `sys/aliases/` root and holds the resource it points at.
You bind one by writing it, repoint it by writing it again, remove it by deleting
it, and find the names that point at a resource by listing that root. Because it
is an ordinary resource, repointing it keeps a history of where the name led.

Using an alias is transparent. When a scope supports aliases, a bare name resolves
to whichever single claimant holds it — a resource or an alias — and an alias
resolves through to its target before the operation runs. Because a name has at
most one claimant, there is no precedence to settle. So reading, writing, or deleting through an
alias name acts on the resource it points at, and a read comes back with the
target's own id and revision — the alias leaves no trace in the result. The
address of the alias record itself, under `sys/aliases/`, is the one name that
does not resolve through: deleting the record removes the name without touching
the resource, while deleting the bare name deletes the resource.

Two questions therefore need their own answer. To ask whether a name is an alias,
read it under the alias root; to ask which names point at a resource, enumerate
the scope filtered by target. And because a bare name now has two possible kinds of
claimant, it is held by at most one — a resource or an alias, never both. Creating
a resource at a name that is already an alias is refused, binding an alias at a
name that is already a resource is refused, and a server that mints its own id
avoids the alias names too. An alias points at a single resource in its own scope
— never at another alias, so there are no chains to follow and no cycles to guard
against — and the resolved read carries `Content-Location` naming the target's
canonical id. This was always true of ids; aliases only widen the set of names
already taken. All of this applies only where a scope advertises that it supports
aliases.

## 2. The resource model

Everything a store holds is a [Resource](core.md#Resource). The model is deliberately
small: an id, a type, and a body are always present, and the rest of the
envelope — the scope and the optional sidecars the protocol carries but does not
interpret — is not required. The reference lists the exact members; this narrative
does not restate them. The type is a path, such as `text/plain` or `issue/task`,
and the body is the content.

As with HTTP, a resource's body is **opaque**. The Content-Type aids its
interpretation — `text/html`, `image/jpeg` — but reading anything *inside* the
body otherwise takes context the protocol does not have. A piece of content, such
as a text file or an image, is exactly this: its type is a media type and its body
is raw bytes the protocol moves but never looks into.

A **bead** is the resource that lifts this restriction. A bead is a resource whose
body is **nominally typed**: a package names the type, and the type defines the
body's schematized properties. Because those properties are declared rather than
opaque, a bead supports uniform mechanisms to read, filter, and update the
individual properties of its body — the selector on a read (§3) and the
field-level [patch](core.md#patch) on an update (§8), where a piece of content can
only be fetched or replaced whole. The marker [Bead](core.md#Bead) tags such a type,
and the fields it declares *are* the body: they are not new members set beside the
id and type. The envelope stays the same fixed, closed shape for a bead and for a
piece of content alike, which is what lets one set of primitive operations serve
every type in the store.

What classifies a resource is therefore a single question: who named its type. A
package-defined type-path makes a bead, whose body is schematized; a media type
from a registry such as IANA makes content, whose body is opaque. The
[Authority](core.md#Authority) records that answer. A caller may supply it; absent on a
write, the server resolves it from the type — an installed default package of
standard types first, then a registry such as IANA, and a type that resolves to
neither is ad-hoc. A service caches the well-known media types so resolving content
does not reach out to IANA every time.

The optional parts carry the record around the record. [Metadata](core.md#Metadata) is
an open sidecar the protocol does not read. [Provenance](core.md#Provenance) says who
took part in a change and when; it is data, not proof — the protocol records it
and does not claim it is true.

## 3. References and representations

A [ref](core.md#ref) is a reference: a resource's name, nothing resolved. The type
parameter on it is for the checker only; it is gone on the wire. The by-value form
is the representation, [rep](core.md#rep) — the protocol envelope around a
`body: T`. So `ref<T>` is the by-reference form and `rep<T>` is the by-value form,
and [Resource](core.md#Resource) is the untyped representation, `rep<any>`.

[show](core.md#show) resolves a `ref<T>` to a `rep<T>`. It is safe — it never changes
anything — and it has no declared failure: it returns the representation or it
faults with a [Problem](core.md#Problem). A read can carry a selector that keeps only
part of the representation, and a projected read gets its own cacheable identity.

A reference either pins a revision or it does not. [pinned](core.md#pinned) carries a
`rev`; [unpinned](core.md#unpinned) floats to the current one. The distinction
matters most after a delete: a pinned reference still resolves, because revisions
are immutable and history is kept, while an unpinned reference follows the
resource to its tombstone.

## 4. The relationship model

A relationship between two resources is itself a resource. There is no separate
edge or link type: a relationship is declared with [rel](core.md#rel) — a bead whose
body carries two endpoints, `source` (the resource that asserts the relationship)
and `target` (the one it points at), plus the relationship's own properties. It
has an identity, a revision history, provenance and an authority like any other
resource, and it is subject to the whole model: you read it, reference it and
version it exactly as you do an issue or a document.

A relationship type is declared with the [rel](core.md#rel) form and refined with
`is`:

    type Dependency is unique acyclic rel<Issue, Issue> { note?: string }
    type Blocks     is Dependency

The trailing record is the relationship's body — ordinary properties, not a
second "edge metadata" bag — and the prefix modifiers carry its constraints. The
declared name, `Dependency`, is the one used everywhere: it is the
representation, and `ref<Dependency>` is how you point at one. Only `source` and
`target` make a relationship a relationship; a bare reference in any other body
field is data, not an edge. And because a relationship is a resource, a reference
may point at a relationship, and a relationship's endpoints may themselves be
relationships.

The most important consequence is what a relationship does **not** touch.
Creating or deleting a relationship revises the relationship itself and leaves
both endpoints untouched: an issue's revision does not move because something
started or stopped depending on it. The edge carries its own identity and its own
history; the endpoints carry theirs.

Whether a relationship type is unique is a modifier it declares, not a rule of the
model. `unique` keys the relationship by its natural key — the concrete `type`
together with `source` and `target` — and derives its id deterministically from
that key, so the same logical relationship resolves to one id in every replica. At
most one relationship of a given concrete type holds between a pair; different
concrete types over the same pair — `Blocks` and `Related` over A→B — coexist as
distinct resources with distinct ids, and re-typing one is a delete plus a create,
not a same-id mutation. Without `unique`, each relationship takes a surrogate id,
and several of the same type over the same pair coexist as distinct resources.
Further modifiers constrain the relation as a whole — `acyclic` makes it a DAG,
`symmetric` and `reflexive` shape its graph. Reachability and traversal through
relationships are a corelib surface, outside the core.

Referential integrity is a **declared disposition**, not one global rule and not a
fixed property of a reference's sort. A relationship type carries
`referential-integrity: cascade` or `dangle` on its structural `source`/`target`,
defaulting to `dangle`. A `dangle` reference tolerates a retired endpoint: the
relationship may outlive it, resolving to the tombstone. A `cascade` reference may
not dangle — retiring its endpoint either reaps the relationship (when the delete
asks to cascade) or is restricted while a cascade-typed dependent stands. A
reference that only points at a resource — a note, an annotation — is soft, and in
0.2.3 a soft reference is always `dangle`; a per-property opt-in is a later profile.
Deletion itself is the tombstone every resource gets: a terminal revision that keeps
the id and the history, with a true destroy (purge) a separate, rare operation.

A body property may be **computed** rather than authored — a pure function of the
store's state, such as a rollup or a blocked-by flag. `computed` is a field
modifier, and it carries one rule: a computed value leaves no trace in the
revision stream. Changing it mints no revision, emits no change event and never
enters a content hash; it surfaces read-only, and how it is kept — recomputed on
read, or cached — is the service's choice, so long as the authoritative value
stays the function of authored state. The protocol declares only that a property
is computed and revision-transparent; the formula that computes it belongs to a
package, not to Core.

## 5. Types

A type is a path, and the path is its meaning. `issue/task` is a task, which is a
subtype of issue. The path is built by single refinement: `task` refines `issue`,
and the chain from the root to the leaf is the path. Only one parent is allowed,
which is what keeps the path a tree and an id unique.

The type path is also the resource's **type**. The type is not a stored field; it is
the type's id. A filter that asks "is this an issue?" tests the path by prefix.

A [BeadSchema](core.md#BeadSchema) is a type represented as a value — the form an
operation's or a stream's schema takes, and the form that lowers to a JSON Schema for
consumers outside BDP. Writing a type down as a published definition — and
discovering the types, operations and streams a scope installs — is the work of a
stdlib profile, not Core; Core needs only the type path and the authority that
qualifies it.

## 6. Streams, cursors and sinks

Some things are read as a sequence rather than a single value: a scope's current
resources, and a [Stream](core.md#Stream) — a descriptor bead for a readable sequence
with a declared item schema, a retention policy and a delivery mode. The change log at
`/sys/changes` is the built-in Stream.

A sequence is finite or infinite: a finite one ends, and an infinite one can always
grow. A Stream declares which it is; the scope's resources and a resource's revisions
are finite. [enumerate](core.md#enumerate) reads a sequence: it takes the selection once and
answers a [Page](core.md#Page) — the first values, and a `next` [Cursor](core.md#Cursor)
while more remain. A cursor is an absolute URL the service mints, and
[pull](core.md#pull) follows it, in one of three patterns. Windowed JSON returns one
page at a time and is the floor every service offers. Bulk JSONL returns a run of
values, one per line, naming the next cursor in a `Link` header. Live SSE follows
the sequence as it grows. One cursor spans the three: page through in JSON, catch up
in JSONL, then hand the same cursor to SSE to follow. Fetching a cursor again never
skips a value, and the enumerate URL is the restartable start of the sequence — what
one piece of code hands another.

Writing mirrors reading. A factory — [import](core.md#import), or an operation that takes
streaming input — answers a [Sink](core.md#Sink), an absolute URL minted fresh for one
writer, and [push](core.md#push) writes to it. Each push is acknowledged with the
position taken so far; a re-pushed ordinal is a harmless no-op; the writer closes the
sink explicitly, and the final acknowledgement carries the outcome. How far back a
cursor can resume is the Stream's [Retention](core.md#Retention); below the floor, a stale
cursor faults and the reader resyncs.

## 7. Operations — call and the reply model

Most of BDP is data: you read and write resources, and a data operation returns
its value directly or faults with a Problem. One operation is different.

[call](core.md#call) invokes an [Operation](core.md#Operation) — a declared unit of work
with its own input and its own declared success and failure. This is the only
place with a rich result. A [Request](core.md#Request) goes in; a
[Reply](core.md#Reply) comes back carrying an [Outcome](core.md#Outcome). The outcome is
either the operation's declared success, its declared failure, or a fault. The
split matters: a declared failure is a normal, expected answer (the operation ran
and said no), while a fault is the call itself going wrong. On HTTP, a declared
failure is a 409; a fault takes the Problem's status.

[Reply](core.md#Reply), [Outcome](core.md#Outcome) and [Result](core.md#Result) belong to
`call` alone — the reply envelope, the fate it carries, and the domain
success-or-failure nested inside that fate. Data operations never carry them — a
read returns a representation, a write returns a pinned reference, a delete returns
a tombstone revision. Keeping the rich result in one place keeps the other
operations simple.

Three tokens tie an effect back to the work that set it off, and they are three
orthogonal axes rather than one. The **call** ([CallId](core.md#CallId)) is the call
tree: each call has an id, and `calledBy` points at its caller — control flow, who
invoked whom. The **cause** ([Cause](core.md#Cause)) is correlation: it is minted at
an initiating call and propagates unchanged to everything that call sets off,
however deep, with `causedBy` pointing at the parent cause — the distributed trace
that answers "what one initiation is all of this part of". The **transaction**
([Transaction](core.md#Transaction)) is atomicity: the set of changes that commit together,
all or nothing.

The three coincide for a single synchronous call and separate as work spreads out,
and what separates them is how each token crosses a call. Cause crosses
unconditionally — a callee always inherits its caller's cause; correlation is not
something you opt out of. A transaction crosses by enlistment — a callee joins its
caller's transaction, starts its own, or runs in none, by a declared disposition.
The default is *Required*: enlist in the caller's transaction if there is one, else
start a fresh one. *RequiresNew* always starts its own, keeping the cause but
beginning a new transaction. A **detach** is the full boundary — a new cause and a
new transaction both — and it is a propagation boundary in its own right.

Crossing a scope forces a transaction boundary. The base protocol has no
distributed commit, so a call into another store commits there on its own. The
cause still crosses — it is only a token to carry — so work stays correlated across
stores even where it is no longer atomic with them.

## 8. The resource lifecycle — the primitives

The core is a uniform set of operations over the resource store. Each one is
defined once, at the model it belongs to, and each is a primitive — not a
user-defined callable. A service advertises which it offers.

- [create](core.md#create) admits a new bead. The id may be proposed or left to the
  server; an id already in use, or used and retired, is refused. Its input is
  closed: an envelope field the core does not define is refused, not ignored.
- [put](core.md#put) is the full-state write — create-or-replace, idempotent. A
  write that changes nothing keeps the revision and records nothing.
- [patch](core.md#patch) applies a JSON Patch to the body and metadata.
- [delete](core.md#delete) retires a resource, minting a tombstone revision. Delete
  is not erasure: the id stays accounted for, and the tombstone is kept with its
  provenance. Whether a retired id may be minted again is the scope's declared id
  model ([IdModel](core.md#IdModel)), not a property of `delete` — never under
  `permanent`, possibly under `reusable` (§1).
- [show](core.md#show), [enumerate](core.md#enumerate) and [revisions](core.md#revisions) are the
  reads — one resource, a sequence (the scope's current resources at
  `GET /-/enumerate`, beside `GET /` for discovery, or a Stream), and one resource's
  history. `enumerate` and `revisions` answer with the first values and a `next`
  cursor while more remain, so the selection is sent once and every later page is a
  `pull` of a cursor.

The write operations take guards, and every guard rides the request line — a
header or the query string — never the body, so a `put` body stays exactly the
representation and a `patch` body stays exactly the JSON Patch. There are three.
`ifRevision` (the HTTP `If-Match`) is optimistic concurrency: the write applies
only if it matches the current revision, and a stale value faults
`revision-mismatch` (412). `ifAbsent` (`If-None-Match: *`) is create-if-absent:
the write applies only if nothing is there, and a collision faults
`identity-taken` (409) — the same status as a `create` collision, so a client has
one id-taken handler. `precondition` (`?precondition=`) is a state guard: the
write applies only if the current resource satisfies a flat-AND filter, and a miss
faults `precondition-failed` (412). There is no revision-keyed read cursor; a
specific revision is read with `show` under `?revision=`.

## 9. Change events and the change log

A store that reads Streams has one built-in change log — the Stream at
`/sys/changes` whose events are what the write operations commit. Read it with
`enumerate` (`GET /sys/changes/-/enumerate`), then follow its cursors with `pull`.

A [ChangeEvent](core.md#ChangeEvent) reports one committed change to one resource, sorted
by lifecycle: [Created](core.md#Created), [Updated](core.md#Updated),
[Deleted](core.md#Deleted). The rules are strict because consumers depend on them.
One commit produces exactly one event per resource changed, however many times
the request touched it. A failed request and a no-change request produce none. An
event is durable with its change — never committed without its event, never
published for a change that did not commit. A change that arrives by replication
still appears in the change log.

An event carries the new revision and the time, and three correlation tokens
spread from a shared [ChangeEnvelope](core.md#ChangeEnvelope): its call, its cause, and its
transaction (§7). With them a consumer groups the changes of one commit, traces
them to one initiation, and sees which committed atomically — without a second
query. An update's payload is either a full post-image or a patch; a delete
carries explicit provenance, because there is no post-image to carry it.

The change log also carries two operation-frame boundaries, `CallEnter` and `CallLeave`,
that bracket the resource events an operation caused: the enter names the
operation, the leave carries its outcome. They are emitted for an **unsafe**
operation only — a safe (read-only) operation makes no change and leaves no frame,
and its boundaries are read instead from the request/reply pair, which already
carries the same call, cause, and transaction tokens plus the outcome. So an unsafe
operation that changed nothing is still visible in the change log — its enter and
leave bracket no resource events — while a read leaves the change log untouched. These two arms
carry no `subject`; the subject-bearing fields belong to the resource arms alone.

## 10. Export and import

Export and the change log are the bulk and live faces of one thing. The change log
carries every commit as it happens; [export](core.md#export) serialises the same
representations as a backup.

An export is JSON Lines: a begin record, one resource per line, an end record. A
reader refuses a file that ends without the end record, so a truncated backup is
never taken for whole. By default an export is the current state; with
`--revisions` it is every revision in order — a true backup, from which the
revision chain can be rebuilt. The export reads from the authoritative revision
store, so it is a backup even when the change log has been compacted. Its cut is
a [Cursor](core.md#Cursor) into `/sys/changes`, so a consumer follows the change log
from where the backup ends.

[import](core.md#import) is the bulk write path. It answers a sink the export is pushed
to — or, with the export inline, loads it in one request — and replays a history
file in commit order to rebuild the chain, or sets current state from a state file.
It is not a filter operation.

## 11. The HTTP binding

BDP is an HTTP protocol, and the binding is part of the specification, not an
afterthought. Each operation has a method, a path, query parameters, headers, a
body and a set of status codes. The only type system on the wire is the media
type.

Discovery has a floor of fixed, well-known paths a client may hardcode: `GET /`
returns a thin service descriptor (its protocol version and typed links to the
rest), `GET /sys/capabilities` the live capabilities, and `GET /bdp/openapi` the
static contract. The links repeat in a `Link` header as an optional convenience,
but the paths, not the links, are load-bearing.

The guards carry the rest of the weight. A stale `If-Match` faults with 412
(optimistic concurrency); an `If-None-Match: *` collision and a `create` collision
both fault with 409 (`identity-taken`); a state guard that misses faults with 412
(`precondition-failed`); and a declared operation failure is a 409, which is how
the outcome split reaches the wire. The reference's HTTP appendix lists the
headers, the status table, and the Problem codes in full.

The context a request and reply carry — the transaction, the cause, the cursor —
rides in `BDP-*` headers, one value each, never folded into the body.

## 12. Conformance and the normative rules

A conformance suite is built from this specification, not from any
implementation. Each `/// normative:` line in the formal source is a conformance
point, and a service either meets it or does not.

The rules come in two sorts. Most sit on a single form and govern it — how
`delete` treats inbound references, when a revision changes, how a hidden
resource reads. Those travel with their form in the reference. The store-wide
guarantees — a change produces exactly one event, a hidden resource reads exactly
as a missing one — are gathered in the reference's conformance checklist. Id
permanence is not among them: whether a retired id is ever reused is a scope-wide
trait (the id model, §1), held under `permanent` and not under `reusable`.

There are no fixed tiers. The floor is `show` and a readable `/sys/capabilities`;
everything else — enumerate, the writes, pull and push, the operation calls, and export
and import — is offered à la carte. A service advertises exactly what it offers
through discovery (its [Capabilities](core.md#Capabilities)): a primitive is supported if and
only if it is advertised, and a
request that needs an un-offered primitive is refused `capability-not-supported`. A
client reads the advertisement once and never has to guess.

---

*This narrative is maintained alongside `core/core.lumen`. When a form is added,
renamed or re-shaped there, its mention here is updated to match. The formal
source remains the single source of truth.*
