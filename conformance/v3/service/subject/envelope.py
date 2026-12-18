"""The rep<T> envelope, hand-written from the spec PROSE.

NO spec artifact is read here, at build time or run time. Everything this module
knows is in this file. That is the point: the witness validates it against the
generated catalog, and agreement is only informative because the two do not share
a source.
"""

# `## rep` is a FIXED, CLOSED envelope. id / type / body always present; the rest
# optional. A domain type contributes ONLY `body` — nothing nests it, so the wire is
# root-addressed (`/body/status`, `/type`, `/metadata/...`).
ALWAYS_PRESENT = ("id", "type", "body")
OPTIONAL = ("authority", "metadata", "provenance", "createdAt", "storageClass", "retired")
ENVELOPE_MEMBERS = ALWAYS_PRESENT + OPTIONAL

# Service-set envelope members. Refused on `create` (400 invalid-parameter), ignored
# on `put`. Ignore-vs-refuse split by op over the SAME member set.
SERVICE_SET = ("createdAt", "provenance", "retired", "storageClass")

# `create` refuses these outright: a writer forges no identity or service value at
# birth. An id is proposed via `requestedId`, never a bare `id`.
CREATE_REFUSED = ("id",) + SERVICE_SET

# A write envelope is the full representation plus `requestedId` (`## WriteBody`).
WRITE_MEMBERS = ENVELOPE_MEMBERS + ("requestedId",)

# `put`'s input is CLOSED, as `create`'s is -- but the rule has THREE classes, not
# two, and the third is the one easy to miss:
#
#   1. an envelope member Core does NOT define        -> REFUSED 400 invalid-parameter
#   2. a member Core DOES define that is read-only or
#      service-set                                    -> IGNORED, never faulted, so a
#                                                         get -> put round-trip of a
#                                                         whole representation is safe
#   3. `requestedId`                                  -> REFUSED 400 on put
#
# (3) is the EXCEPTION to (2): `requestedId` is a create-only input and not a
# representation member at all, so a `get` never returns one and no round-trip carries
# it. On put the URL is authoritative, so supplying it is a confusion about which
# operation proposes an identity -- and the client is told rather than silently
# obeyed-then-dropped.
PUT_IGNORED = SERVICE_SET + ("id",)
PUT_REFUSED = ("requestedId",)


def provenance(committed_at, inception="create", previous_revision=None):
    """`## Provenance` = { principals, inception, committedAt, previousRevision?,
    message?, metadata? } -- the first three REQUIRED.

    `## Principal` = { id: AbsoluteUri, displayName?, roles?, basis: IdentityBasis },
    and `## IdentityBasis` = "writer-supplied" | "channel-authenticated" | "unknown".

    This subject authenticates nobody, so the honest `basis` is `writer-supplied` and
    the principal is a URI naming this subject. Writing `unknown` would be a claim
    that the basis could not be determined, which is not the case: it is known, and it
    is that the writer simply said so.
    """
    p = {
        "principals": [{"id": "urn:bdp:v3-subject:anonymous",
                        "basis": "writer-supplied"}],
        "inception": inception,
        "committedAt": committed_at,
    }
    if previous_revision is not None:
        p["previousRevision"] = previous_revision
    return p


def resource_id(ident, rev=None, scope=None):
    """`## ResourceId` = { scope?, id, rev? }.

    Absent `scope` on the wire is the null (local) arm — so it is OMITTED, not null.
    On a representation `rev` is the RESOLVED revision.
    """
    out = {"id": ident}
    if scope is not None:
        out["scope"] = scope
    if rev is not None:
        out["rev"] = rev
    return out


def representation(ident, type_path, body, rev=None, metadata=None,
                   created_at=None, provenance=None, storage_class=None):
    """A live representation. `retired` absent-or-false and a non-null body."""
    rep = {
        "id": resource_id(ident, rev=rev),
        "type": type_path,
        "body": body,
    }
    if metadata is not None:
        rep["metadata"] = metadata
    if created_at is not None:
        rep["createdAt"] = created_at
    if provenance is not None:
        rep["provenance"] = provenance
    if storage_class is not None:
        rep["storageClass"] = storage_class
    return rep


def tombstone(ident, type_path_unused=None, rev=None, created_at=None, provenance=None):
    """The final revision `delete` mints: `retired: true` AND a `null` body.

    So a tombstone is an UNTYPED Resource, never a typed rep<T>. It is a real,
    pinnable revision: it appears in `revisions` and resolves through a pinned
    reference. `retired` is SERVICE-SET — minted only by delete.
    """
    rep = {
        "id": resource_id(ident, rev=rev),
        "type": "any",
        "body": None,
        "retired": True,
    }
    if created_at is not None:
        rep["createdAt"] = created_at
    if provenance is not None:
        rep["provenance"] = provenance
    return rep


# A TYPE REGISTRY, so the access-mode contract is reachable at all. `patch`'s protection
# is on "a property declared `computed` or `readonly`", which a subject with no such
# property can never exercise -- the rule would be declared and untested. `gauge`
# declares one computed body property.
COMPUTED = {"gauge": ("reading",)}


def non_settable_body_props(type_path):
    return COMPUTED.get(type_path, ())


def resource_ref(ident, rev=None):
    """`put` and `patch` return `pinned<any>` -- a ResourceRef (= ResourceId), NOT a
    representation. The full rep would be a superset that happens to validate against
    nothing the annotation declares."""
    ref = {"id": ident}
    if rev is not None:
        ref["rev"] = rev
    return ref


# `StorageClass` is PER-RESOURCE and SERVICE-SET: a `Durable` scope MAY hold individual
# `Ephemeral` resources, and an `Ephemeral` resource is local state NEVER included in an
# export. A client cannot ask for the class, so a scope needs a policy of its own for it
# to exist at all; this one assigns it by type, which makes the export-excludes-ephemeral
# obligation REACHABLE instead of vacuous.
EPHEMERAL_TYPES = ("ephemeral-note",)


def storage_class_for(type_path):
    return "ephemeral" if type_path in EPHEMERAL_TYPES else "durable"
