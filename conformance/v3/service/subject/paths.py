"""`## PathString` -- the ACTION FENCE and the two reserved first segments.

Reads no spec artifact. Written because my subject FAILED both rules, and the first
failure was worse than "a write was allowed that should not be":

    create requestedId="vic/-/revisions"  -> 201
    GET /vic/-/revisions                  -> 200, the REVISIONS of `vic`

The resource was created AND PERMANENTLY UNREACHABLE. Nothing ever reads it, because
the path that names it is read as a fenced projection of a different resource. That is
what "the id/action split is deterministic" buys, and what losing it costs: not a
confusing error, but a resource that exists and cannot be addressed.

The spec's phrasing makes the mechanism explicit -- "a crafted `%2D` NEVER FORGES THE
FENCE": the fence is matched on the RAW path BEFORE percent-decoding, so `%2D` stays a
literal hyphen inside an id and can never be mistaken for the separator. That only holds
if the other half is enforced too: a write must refuse to mint an id with an UNENCODED
bare `-` segment. Decode-then-split and split-then-decode agree only when no id contains
a raw `-` segment, and the write-side refusal is what guarantees it.
"""

RESERVED_FIRST = ("bdp", "sys")

# `sys` is reserved for IN-BAND SYSTEM RESOURCES, which is not the same as "no client
# may ever write under it": `## Alias` routes alias binding through `put
# sys/aliases/{name}` explicitly. So the rule is that a client may not INVENT system
# resources, not that `sys/` is write-closed.
CLIENT_WRITABLE_SYS = ("sys/aliases/",)


class PathRefused(Exception):
    def __init__(self, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = 400, "invalid-parameter", detail


def forges_the_fence(ident):
    """True if any segment is an UNENCODED bare `-`."""
    return any(seg == "-" for seg in str(ident).split("/"))


def check_mintable(ident):
    """The write-side half of fence determinism, plus the reserved first segments."""
    ident = str(ident)
    if forges_the_fence(ident):
        raise PathRefused(
            "`%s` has a bare `-` segment: no resource-id segment may be a bare `-`, "
            "and a literal hyphen-only segment MUST be percent-encoded (`%%2D`). "
            "Minting this id would make the id/action split ambiguous — the resource "
            "would exist and never be addressable." % ident)
    first = ident.split("/")[0]
    if first in RESERVED_FIRST:
        if any(ident.startswith(p) and len(ident) > len(p)
               for p in CLIENT_WRITABLE_SYS):
            return
        raise PathRefused(
            "`%s` is reserved: the two first path segments `bdp` (the protocol's own "
            "routes and artifacts) and `sys` (in-band system resources) are not a "
            "client's to mint. `sys/aliases/{name}` is the one exception, because "
            "`## Alias` routes alias binding through it." % ident)
