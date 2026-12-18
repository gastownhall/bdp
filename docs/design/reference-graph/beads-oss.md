# Generic beads in Beads OSS

**Draft for review.** This is a product storage proposal for two Dolt
engines. No migration, protocol version, deployment or release is approved.
The [implementation plan](beads-plan.md) sets the evidence required before
each capability can be enabled. The [Model proposal](constraints.md) defines
the descriptor vocabulary. This document specifies one provider profile.
Within this profile, “must” identifies a condition of conformance.

## 1. The contract

A workspace has one resource identity space and one durable history
mechanism. Ordinary Issues continue to use native fields. A generic bead
uses the same ID allocation, history and transaction machinery and carries
an installed type and a JSON record. A connection with independent history
is an ordinary bead. A stored reference is navigable even when its owner
is unrelated to scheduling.

Three rules govern the design.

1. A body read returns the authored reference, including its pin. A
   traversal may resolve it. Reading or editing the target never silently
   rewrites the owner.
2. Deleting the occurrence index and rebuilding it from canonical bodies
   and installed schemas must reproduce exactly the same rows.
3. A reader sees one consistent state across bodies, history, navigation
   and native projections. Any rejected write leaves that state unchanged.

The first vertical slice is local durable Memory, including parallel
References and the SupersededBy chain. Wisps, arbitrary remote resolution,
historical reverse search and custom computed indexes are outside this
slice. Existing Issue and wisp behavior must remain compatible.

## 2. Storage and ownership

### 2.1 Durable row

The prototype stores type and authority separately. This draft proposes
two nullable fields on the existing issues storage row once the type
registry below is available. Keep column
order and nullability compatible in wisps wherever a shared query or codec
requires it. Generic writes to wisps must fail before mutation in this profile.
Use explicit column lists. Preserve the public Go `types.Issue` and existing
Issue HTTP contracts. A private persistence record joins the native data
with the extension and supplies the history writer.

| Field | Native Issue | Generic durable bead |
| --- | --- | --- |
| Existing ID | Native ID | Same allocator and uniqueness domain |
| `bead_type_id` | SQL NULL | Indexed reference to one immutable registry entry |
| `body` | SQL NULL | Complete JSON object in the effective body schema |
| Existing metadata | Native metadata | Separate metadata with existing access rules |
| Title and description | Native fields | Derived text for presentation and search |

Only the two complete row shapes are valid. Never infer the shape from
a title, native issue kind, ID prefix or JSON contents. No magic metadata
key is reserved. A mixed row is corrupt and must be quarantined from
ordinary reads and writes until repaired. Legacy SQL NULL differs from
a JSON null value inside a body. Retain unknown properties only where
the installed record is open. Reject duplicate object keys, lossy numeric
conversions, malformed references and values that cannot survive the
canonical history encoding before changing durable state.

A package-defined registry entry must bind one immutable effective schema
including inherited fields and pinned imports. Retain that binding while
live or historical data depends on it. Resolve installed IDs through the
binding map. Never concatenate a mount and a member name. A package
upgrade cannot silently reinterpret old JSON. Explicit migration must
validate the resulting extent, re-extract edges and mint new revisions
for changed owners. If a binding becomes unavailable, preserve authorized
raw reads and history where safe. Refuse operations that require a missing
schema or deletion policy, including repairs that would guess an edge.

Use the descriptor's title and body properties for text projections.
Fallback title is the ID, fallback description is empty. Native storage
defaults needed for insertion are private implementation details. Direct
edits to derived columns are forbidden. A body edit must refresh both
projections in the transaction. Projected text cannot authorize access.

### 2.1.1 Type registry and membership

Use a separate `bead_types` table. A type identity exists independently
of a descriptor bead. Keep only the compact key, exact resolved name,
authority including its pin when present, origin, optional descriptor
locator and optional parent key here. Leave schema bodies and metadata in
the descriptor store. Intern each distinct resolved identity once, including
concurrent writes. Handle absent authority explicitly in the unique key.

| Origin | Identity example | Source of ancestry |
| --- | --- | --- |
| Installed package | Defining package authority A and member Blocks | Bound refines chain |
| External registry | Recognized IANA image/png | No descriptor required |
| Informal | Unqualified user name with explicitly cleared authority | No descriptor required |

Resolve the query type once against the same snapshot as the data.
Honor Core's reserved package prefixes before recognizing external
registries. Preserve the exact resolved type and authority in snapshots,
exports and digests. An explicit informal type stays informal even if a
package or registry later recognizes its spelling. A descriptor's local
bead ID must never substitute for a type key. Recognizing a media type
does not imply that an Issue row can store its binary payload.

Materialize `bead_type_closure(ancestor_id, descendant_id, depth)` with
a unique key on the first two columns and a reverse index starting with
descendant_id. Insert a depth-zero self row for each type, including
abstract types. For a new child copy its parent's ancestors with depth
incremented by one. Reject unresolved declared parents or cycles before
publication. The proposed default for external and informal types is
self only, unless an explicit ancestry rule applies. Never infer ancestry
from a slash, media type suffix or shared name.

Index `issues(bead_type_id)`. Exact tests compare one key. For an inclusive
test on generic rows use the following logical selection together with
visibility and lifecycle predicates before ordering and pagination.

```sql
SELECT i.id
FROM bead_type_closure AS c
JOIN issues AS i ON i.bead_type_id = c.descendant_id
WHERE c.ancestor_id = ?;
```

For a known candidate, test the indexed ancestor/descendant pair directly.
Native rows with NULL type keys use the provider's explicit native Issue
mapping. Combine the two populations before applying global limits.
Never assign an arbitrary installed type to a native row by spelling.

Publish bindings and closure consistently. A rebind must leave old rows
and pinned history attached to the old identity. Rebuild closure from
retained definitions. Local keys are private. Remap by full identity on
import and reconcile key collisions before publishing a merge. Qualify
the allocation strategy on independent Dolt branches before adopting
compact integer keys. Do not discard the prototype's authoritative fields
until lossless round-trip, orphan reads and merge tests pass.

### 2.2 History, hashes and provenance

Use the existing version writer in the mutation transaction. Extend its
canonical snapshot for generic rows to include type, authority, full body
and metadata alongside ID and the native history envelope. Preserve the
existing Issue encoding and hash byte for byte. For generic rows, use a
versioned, domain-separated digest over canonical authored state, including
ID, type, authority, body and writable metadata. Reuse the history codec's
number and Unicode rules. Never hash derived edges, computed projections,
receipt timestamps or a serialization with unstable map order. A body-only
change must change the digest even if the projected text is identical.
A digest is neither a revision token nor a concurrency guard.

Require active versioned history for generic writes. For each changed
owner write one final snapshot or retirement record, with the existing
actor, attribution, store epoch, revision and transaction evidence. Retain
inception independently of later edits. Never mint a temporary placeholder
revision. A no-op does not advance the owner. Preserve existing native
Issue version effects of dependency and annotation operations until an
explicit compatibility decision changes them. Do not synthesize a second
native revision for shadow maintenance.

Resolve a pinned address using the target scope, ID and validated revision
token, including epoch. Reuse the `issue_versions` lookup. A missing,
expired, wrong-epoch or unauthorized pin cannot fall back to current.
An owner historical read uses its own snapshot. Forward navigation from
that body preserves each stored address. A floating address resolves at
the query snapshot. A historical graph snapshot requires historical
owner selection as well. Refuse that mode until implemented.

### 2.3 Current occurrence index

The logical table `bead_edges` is local to one store. The prototype used
one row and two secondary index entries per occurrence. Column lengths
and physical encoding remain subject to the scale gate.

| Key | Columns | Purpose |
| --- | --- | --- |
| Primary | owner ID, concrete JSON Pointer | One occurrence per body location |
| Forward | owner ID, declaration path | Find all occurrences for a typed step |
| Reverse | normalized target scope, target ID, optional pin | Find owners across pins or at one pin |

Read the owner's revision and type from the same snapshot as its edges.
The declaration path identifies the field in that effective schema.
Encode property segments structurally so an array index, a property
named `0`, a slash and a literal wildcard cannot alias. Use exact binary
comparison. Never truncate an address or substitute an unchecked hash.
Reject unsupported sizes atomically with an explicit diagnostic.

Walk only stored schema positions. Descend through records, active union
arms and collections. For a union with ambiguous reference interpretations,
reject the declaration before activation. Open data, opaque JSON, computed
members and objects shaped like refs supply no implicit edges. Native
Issues require a declared mapping to their stored fields. Derive one row
per occurrence, including repeated array elements. Escape `~` as `~0` and
`/` as `~1` in pointers rooted at the body. Derive positions from the
persisted representation, including the stored ordering of a set.

For example, an owner with this declared array of references

```json
{"see/also":[{"id":"M"},{"id":"M"},{"id":"M","rev":"r1"}],"noise":{"id":"M"}}
```

contributes three rows at `/see~1also/0`, `/see~1also/1` and
`/see~1also/2`. The untyped noise contributes none. The revision is
illustrative. Normalize absent or null scope to the local store. Compare
explicit scope using the provider's verified scope identity. Preserve
foreign and URI addresses separately, even when IDs match. No network
fetch is implied by indexing.

On replacement, delete the owner's old occurrences and insert the new
ones in the same transaction. This costs k deletions and m insertions for
k old and m new occurrences. Retirement removes outgoing occurrences.
Incoming occurrences belong to their owners and follow section 5.

## 3. Read surfaces

| Surface | Required selection |
| --- | --- |
| Native Issue commands and Issue API | Native rows only, including point reads, counts, bulk updates, cleanup, scheduling, blocked state and export intended only for Issues |
| Generic show and discovery | Authorized resource and descriptor reads using installed IDs |
| Typed list, search and count | Explicit type extent, declared subtype policy and visibility |
| Workspace backup and sync | Every supported durable row including generic state, history and binding dependencies |
| Graph navigation | Declared occurrences in one authorized snapshot |

Apply visibility and row-kind predicates before ordering, pagination,
aggregation and limits. All Issue writers must perform the same check in
the transaction. A generic ID must never let an Issue-only update,
delete or batch command bypass it. Preserve identity allocation across
both populations even when a row is invisible to Issue queries.

Generic text search initially covers authorized title and description.
Full body indexing requires a separate capability. Refuse unsupported
filters or traversal rather than silently broadening the result.

Forward navigation resolves the stored address with its pin. Inverse
navigation compares scope and ID across pins and yields each visible
current owner once. Occurrence enumeration retains positions and duplicates.
A graph result identifies the owner revision, pointer and exact target.
Apply authorization at each step, including intermediate connection
beads. Hidden paths cannot contribute counts or witnesses. A missing
required read, unsupported operation or exhausted budget must follow
the declared error policy. Never return a partial success as complete.

## 4. Mutation and integrity

### 4.1 Commit protocol

All entry points, including native writes, generic Calls, batch operations,
repair, import and merge publication, must provide the same guarantees.
A transaction wrapper around a stale reachability check is insufficient.

1. Establish the addressed store, principal, capability, request identity
   and immutable package binding. Decode omissions and nulls separately.
2. Enter the serialization boundary for constrained writes **before**
   reading the graph used for validation. Read a fresh snapshot. Check
   revision guards and authorization for every affected resource.
3. Construct final candidate bodies and the delete closure. Resolve
   effective schemas, evaluate local predicates, derive keys and edges
   and plan all compatibility effects. Validate final state with removed
   occurrences excluded and every candidate insertion included.
4. For preview, return the authorized plan without writing. A later
   commit must recompute it and recheck guards. For commit, persist rows,
   indexes, history, native shadows, scheduling and transactional evidence.
5. Commit once. Report success only after durability. On any failure roll
   back everything. Retry a proven serialization conflict from step 2
   with fresh reads and bounded attempts. An ambiguous commit must use
   the established replay mechanism before another attempt. Never retry
   a stale client revision as an unconditional write.

Require the storage adapter to demonstrate ordering of conflicting
transactions across participating processes. Use existing transaction
and replay facilities. A product-level lock or engine-specific retry
loop cannot substitute for the driver's guarantee. If the storage
interface cannot express the invariant, propose the smallest interface
or driver change with a reproducer and refuse the affected capability
until proven. Direct unmanaged writes invalidate qualification.

### 4.2 What must be checked

| Rule | Domain | Example |
| --- | --- | --- |
| Local predicate | One schema value | Positive quantity |
| Set membership | Complete address, including pin | M@1 and M@2 may coexist |
| Unique key | Live declaring type and descendants in this store | One Dependency per ordered pair |
| Acyclic projection | Directed union of all selected subtypes | Blocks, ConditionalBlocks and ParentChild together |

Use normalized scope and ID for reference components of structural keys
and cycle vertices. Enforce distinct required scalar or reference key
fields. A key is scoped to its declaring identity, including across
subtypes. A new package revision must explicitly preserve or migrate
existing key domains. Never allocate two owners for the same logical
key during an upgrade. No ID generation follows from uniqueness alone.

Validate graph constraints against all rows, including hidden owners.
Return a refusal without exposing hidden witnesses. For an owner-parent
rule use the owner as source. For a connection use its declared fields.
Reject self loops and cycles of any length in an acyclic projection.
A single added arc A → B fails when B can reach A. For a batch, verify
the combined final graph, including interactions among new arcs. A full
cycle check is the reference algorithm. An incremental implementation
must agree with it. WaitsFor remains outside the scheduling cycle set.

Initially support strong graph constraints only on current local
endpoints. Preserve pinned and foreign references as ordinary data.
Reject unsupported constrained writes and advertise the restriction.
The broader Model proposal admits resolvable local pins. This provider
must pass pin-aware integrity tests before claiming that profile.

## 5. Retirement and native compatibility

Default reference behavior is dangle. Only a declared cascade on a local
floating reference retires the owner. Compute incoming cascades to a fixed
point by identity. Never follow outgoing edges to retire unrelated targets.
With cascade permission absent, refuse a plan requiring additional
retirements. Validate all surviving owners, guards and permissions.
Preview and commit use the same planner and explicit dry-run setting.
Pins and foreign references never cascade. Restrict and detach remain
reserved for later review. Refuse unsupported policies at installation.

| Population | Initial policy |
| --- | --- |
| Memory References | Independent owners. Allow parallel edges. Require at least one Memory endpoint and reject self-links through a package-specific check. |
| SupersededBy | One successor per source and an acyclic source-to-target projection. Editing the link leaves participant revisions intact. |
| Dependencies | Existing native rows remain authoritative until the compatibility gate. After conversion, a dependency bead owns the pair and a transactional shadow preserves scheduler behavior. |
| Labels | Retain native storage, indexed lookup and existing target revision semantics. No automatic conversion to beads. |
| Comments | Preserve native comments. A new independent Comment bead may name a pin or foreign target. Its history survives target retirement under dangle. |

A native shadow is permitted only for a lossless supported mapping.
A pinned or foreign link cannot masquerade as a current local dependency.
Until there is a mapping, preserve existing external dependency behavior
and refuse incompatible conversions. No generic connection enters the
scheduler by virtue of field names. Route both dependency APIs through
one writer, with one stable mapping per native pair, no recursive mirroring
and atomic blocked-state and history maintenance. A shadow failure fails
the whole operation. Never expose a second logical edge for a shadow.

Do not create a comment shadow in the first slice. A later optional
local floating shadow needs a stable owner mapping and a proven policy
for edits, deletes and target cascades. Native comment deletion must
never erase an independent owner as an accidental side effect.

## 6. Recovery and publication

Rebuild the index in a private generation from a consistent body and
binding snapshot. Compare exact tuples in both directions. Reject missing,
extra or mismatched occurrences. Validate constraints before publishing.
Switch atomically while writes are quiesced or after verified catch-up.
If validation fails, retain the last valid generation and disable affected
reads and writes until consistency is established.

Import and merge canonical data privately. Ignore incoming derived edges
as authority. Rebuild edges, validate history and identities, reconcile
native shadows and recompute blocked state. Two individually valid
branches may form one cycle or duplicate key. Quarantine the candidate
and keep the previous published head on any conflict. Never resolve an
integrity conflict by silently dropping a link. Preserve enough authorized
evidence for explicit repair. Verify no conflicting publication occurred
before advancing the head.

A workspace with generic data must reject incompatible writers before
they can drop fields, bypass guards or leak rows. If safe writer fencing
cannot be enforced, keep the feature restricted to disposable workspaces.
