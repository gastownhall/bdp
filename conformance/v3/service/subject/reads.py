"""`ReadRequest`, `Page` and the transport matrix — hand-written from prose.

Reads no spec artifact.
"""
import base64
import hashlib
import json

# `## ReadRequest` = { after?, from?, limit?, format?, filter?, select? }.
# THE WIRE PARAMETER NAMES, WHICH ARE NOT THE `ReadRequest` MEMBER NAMES. The member
# is `filter`; `list` carries it on the wire as `?where=`. I had the MEMBER name here,
# in a constant used to validate QUERY PARAMETERS -- latent, because my subject never
# implemented list filtering and my witness never sent `?where=`, so both ends of mine
# agreed by never exercising it. Exposed by a foreign implementation being RIGHT: I sent
# `?filter=` to bdp-rs, it correctly ignored an unknown parameter, and I nearly filed
# that as its defect.
#
# `list`'s declared query params: where, include, omit, expand, select, sort, after,
# limit (and `format` as a header). `from` belongs to a SOURCE read, which is why it is
# here and why a snapshot read declines it rather than calling it malformed.
READ_REQUEST_MEMBERS = ("after", "from", "limit", "format", "where", "select", "sort",
                        "include", "omit", "expand")

# The transport validity matrix. `page` is source+snapshot; `jsonl` excludes
# list/revisions; `sse` is SOURCE ONLY. So list/revisions are PAGE-ONLY.
PAGE_ONLY = ("page",)
EXPORT_ONLY = ("jsonl",)
ALL_TRANSPORTS = ("page", "jsonl", "sse")

# A page ceiling the read PAGES PAST — not a static bound that faults. Deliberately
# small so exhaustion and clamping are cheap to walk.
MAX_LIMIT = 3


class BadRequest(Exception):
    """(code, detail) for a 400."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def selection_fingerprint(**parts):
    """A cursor is bound to ONE stream AND THE SELECTION IT CAME FROM, and is refused
    elsewhere. The binding is carried in the cursor itself so the subject can refuse a
    cursor handed to a different selection without keeping server-side state.
    """
    raw = json.dumps(parts, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def encode_cursor(fingerprint, after_key):
    payload = json.dumps({"s": fingerprint, "a": after_key}, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(token, fingerprint):
    pad = "=" * (-len(token) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(token + pad))
    except Exception:
        raise BadRequest("invalid-parameter", "cursor is not a cursor")
    if payload.get("s") != fingerprint:
        # Bound to the selection it came from; refused elsewhere.
        raise BadRequest("invalid-parameter",
                         "cursor belongs to a different selection")
    return payload.get("a")


def parse_read_request(query, headers, op_transports, is_snapshot, sort_offered=None):
    """Validate the floor controls. MUST FAULT 400 on a malformed value, and MUST act
    on them — silently ignoring a resume cursor or a transport selector is the
    silent-failure class and is non-conformant.
    """
    params = {}
    for part in query.split("&"):
        if not part:
            continue
        key, _, value = part.partition("=")
        params.setdefault(key, []).append(value)

    # 1. Supplying BOTH `after` and `from` is MALFORMED.
    if "after" in params and "from" in params:
        raise BadRequest("malformed-request", "`after` and `from` are mutually exclusive")

    # 2. `from` applies ONLY to `pull`. A snapshot read rejects it with
    #    `invalid-parameter`, NOT `malformed-request`: `from` is in the read's
    #    vocabulary transitively, so it is a declared input the op DECLINES.
    if is_snapshot and "from" in params:
        raise BadRequest("invalid-parameter", "`from` applies only to a source read")

    limit = None
    if "limit" in params:
        raw = params["limit"][-1]
        try:
            limit = int(raw)
        except ValueError:
            raise BadRequest("invalid-parameter", "`limit` is not an integer")
        if limit < 1:
            raise BadRequest("invalid-parameter", "`limit` must be positive")

    # `format` is carried as the REQUEST HEADER `format`. A scope MAY also honour
    # `?format=`; where it does the two are ONE parameter, and both supplied with
    # CONFLICTING values is malformed -> 400 invalid-parameter.
    header_format = headers.get("format")
    query_format = params.get("format", [None])[-1]
    if header_format and query_format and header_format != query_format:
        raise BadRequest("invalid-parameter",
                         "`format` header and query disagree")
    fmt = header_format or query_format or "page"
    if fmt not in ALL_TRANSPORTS:
        raise BadRequest("invalid-parameter", "unknown transport %r" % fmt)
    if fmt not in op_transports:
        raise BadRequest("invalid-parameter",
                         "transport %r is not valid on this read" % fmt)

    # An ADVERTISED capability value GOVERNS behaviour; it is not decorative. The caller
    # passes what `ListCaps.sort` ADVERTISES -- read from the one document
    # `/sys/capabilities` serves -- so the decline and the advertisement cannot
    # disagree. Advertised false: a `sort` request is DECLINED 400 rather than silently
    # ignored with an unqualified success. Advertised true: the caller MUST honour it.
    # `sort_offered=None` is a read that declares no `sort` parameter at all
    # (`revisions`, `export`): declined the same way, as it always was here.
    if "sort" in params and not sort_offered:
        raise BadRequest("invalid-parameter",
                         "this scope advertises `sort: false`" if sort_offered is False
                         else "`sort` is not a parameter of this read")

    return {
        "after": params.get("after", [None])[-1],
        "limit": limit,
        "format": fmt,
        "select": params.get("select", [None])[-1],
        "sort": params.get("sort", [None])[-1],
    }


def page(items, after_key, limit, fingerprint, key_of, follows=None):
    """`## Page` = { items: [T], cursor?: Cursor, head?: bool }.

    - `cursor` resumes AFTER its last item (exclusive, opaque).
    - `cursor` is ABSENT once head is reached — NEVER a null sentinel.
    - `limit` ABSENT returns the whole current set in one Page, BOUNDED BY `maxLimit`.
    - A `limit` ABOVE `maxLimit` CLAMPS the same way — maxLimit items + a cursor,
      NOT a fault. `maxLimit` is a ceiling the read pages past; `limit-exceeded` is
      reserved for a static bound a request CANNOT page past.
    """
    # `follows(item, after_key)`: whether `item` comes AFTER the cursor's position in
    # THIS read's order. The default is id order. A sorted `list` passes its own,
    # because "key greater than the last id" resumes a SORTED walk at the wrong place:
    # it would skip every later-sorted item with a smaller id.
    if after_key is not None:
        follows = follows or (lambda i, k: key_of(i) > k)
        items = [i for i in items if follows(i, after_key)]

    window = MAX_LIMIT if limit is None else min(limit, MAX_LIMIT)
    chunk = items[:window]
    at_head = len(chunk) == len(items)

    out = {"items": chunk}
    if at_head:
        # Absent, not null.
        out["head"] = True
    else:
        out["cursor"] = encode_cursor(fingerprint, key_of(chunk[-1]))
    return out
