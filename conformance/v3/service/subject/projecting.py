"""`## selector` / `## ProjectedResource` -- partial representations. Reads no spec
artifact.

"`id` and `type` are present on EVERY `ProjectedResource`; a `selector` NEVER drops
them." The sharp part is that this holds against an EXPLICIT request to drop them: a
caller sending `?omit=/id` is asking for a record nothing can address, and the scope's
job is to keep identity anyway rather than to obey.

Lowering, per the route table: `?include=` / `?omit=` take comma-separated JSON
Pointers, `?expand=` the expansion list.
"""

from . import filtering

ALWAYS = ("id", "type")


class BadSelector(Exception):
    def __init__(self, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = 400, "invalid-parameter", detail


SELECTOR_MEMBERS = ("include", "omit", "expand")


def parse_select(raw):
    """`?select=<URL-encoded selector JSON>` -- "the complete form" of a selector, per
    `## selector`'s query-string-encoding normative. The value is the selector OBJECT
    (`{include?, omit?, expand?}`), each member an ARRAY -- not a bare member name.

    Returns (include, omit) as lists-or-None, the form `project` takes.

    THIS FUNCTION DID NOT EXIST, and its absence was invisible: `export` accepted
    `?select=id` -- which is not a selector at all -- answered 200, set `partial: true`,
    and projected NOTHING, while advertising `ExportCaps.selector: true`. My witness
    sent the same non-selector and asserted only the 200. Both ends agreed on a value
    neither had parsed.
    """
    import json
    try:
        doc = json.loads(raw)
    except (ValueError, TypeError):
        raise BadSelector("select: the complete form is the URL-encoded selector JSON "
                          "(`{\"include\": [...]}`), and this is not JSON")
    if not isinstance(doc, dict):
        raise BadSelector("select: a selector is an object with `include` / `omit` / "
                          "`expand`, not %s" % type(doc).__name__)
    unknown = sorted(k for k in doc if k not in SELECTOR_MEMBERS)
    if unknown:
        raise BadSelector("select: not a selector member: %s" % ", ".join(unknown))
    for name in SELECTOR_MEMBERS:
        value = doc.get(name)
        if value is not None and not (
                isinstance(value, list) and all(isinstance(p, str) for p in value)):
            raise BadSelector("select: `%s` is an array of strings" % name)
    check_expand(doc.get("expand"))
    return doc.get("include"), doc.get("omit")


def _decode(segment):
    """RFC 6901 unescaping: `~1` is `/`, `~0` is `~` (in that order)."""
    return segment.replace("~1", "/").replace("~0", "~")


def _pointers(raw):
    """JSON Pointers -> segment lists. Comma-separated on the lowered `?include=` /
    `?omit=` params, an ARRAY in the complete `?select=` form (which exists precisely so
    a pointer may hold a literal comma, so a list is never re-split). A leading `/` is
    optional (`## selector`), so `body` and `/body` are the same pointer.

    NESTED POINTERS WERE REFUSED HERE while `GetCaps.selector` was advertised true:
    "this scope projects top-level members only". `## ProjectedResource` (normative)
    names a nested include outright -- `include=/provenance/committedAt` keeps that
    member PRESENT but carrying only the kept sub-members -- so a scope advertising a
    selector and refusing the example the spec gives is advertise-then-decline."""
    out = []
    for piece in (raw if isinstance(raw, list) else str(raw).split(",")):
        piece = piece.strip()
        if not piece:
            continue
        if piece.startswith("/"):
            piece = piece[1:]
        path = [_decode(s) for s in piece.split("/")]
        if any(s == "" for s in path):
            raise BadSelector("selector: `%s` has an empty segment" % piece)
        out.append(path)
    return out


def _through_array(path, pointer):
    # How an `include` INTO one array element shapes the array (re-indexed? padded?) is
    # not stated. D.8's 400 text is: a DECLARED option the scope does not support is
    # DECLINED `invalid-parameter`, never ignored -- so it is declined, loudly.
    raise BadSelector("selector: `/%s` steps into an ARRAY at `%s`; this scope projects "
                      "through records only" % ("/".join(pointer), path))


def _copy_path(src, dst, path, pointer):
    """Copy the subtree at `path` from `src` into `dst`, creating the records on the way
    so a kept parent is PARTIAL. A path missing in `src` copies nothing."""
    for i, seg in enumerate(path):
        if isinstance(src, list):
            _through_array("/".join(path[:i]), pointer)
        if not isinstance(src, dict) or seg not in src:
            return
        if i == len(path) - 1:
            dst[seg] = src[seg]
            return
        src = src[seg]
        if isinstance(src, list):
            _through_array("/".join(path[:i + 1]), pointer)
        nxt = dst.get(seg)
        if not isinstance(nxt, dict):
            nxt = dst[seg] = {}
        dst = nxt


def _drop_path(rep, path, pointer):
    """Remove the subtree at `path` from `rep` (already a copy), if present."""
    cur = rep
    for i, seg in enumerate(path[:-1]):
        if not isinstance(cur, dict) or seg not in cur:
            return
        cur = cur[seg]
        if isinstance(cur, list):
            _through_array("/".join(path[:i + 1]), pointer)
    if isinstance(cur, dict):
        cur.pop(path[-1], None)


def check_expand(names):
    """`expand` names references to inline. A core-only scope holds NO named references
    (they come from type declarations a package supplies), so it supports no expansion.
    It was PARSED AND IGNORED here while `selector: true` was advertised; D.8 says an
    unsupported declared option is DECLINED `invalid-parameter`, so a non-empty
    `expand` is declined rather than answered as if it were absent."""
    if names:
        raise BadSelector("selector: `expand` is not supported by this scope (it holds "
                          "no named references to expand)")


# `## rep`'s CLOSED envelope. A pointer's first segment must name one of these: it is a
# property of the TYPE, not of one resource, so a member a given resource happens to lack
# (an optional `metadata`) is still a legal pointer and simply projects to absence. This
# was "not in THIS rep", which on `list` would fault a whole page over one item.
# One table, shared with `Filter` and `SortKey`, which root on the same closed envelope.
ENVELOPE = filtering.FILTERABLE_ROOTS


def validate(include, omit):
    """Check a selector WITHOUT a resource, so a malformed one faults even on an empty
    page. Returns the parsed paths of whichever of include/omit was given."""
    if include is not None and omit is not None:
        raise BadSelector(
            "selector: `include` and `omit` are two ways to say which members survive; "
            "supplying both is contradictory")
    paths = _pointers(include if include is not None else omit or [])
    unknown = sorted({p[0] for p in paths if p[0] not in ENVELOPE})
    if unknown:
        raise BadSelector("selector: no such envelope member: %s" % ", ".join(unknown))
    return paths


def project(rep, include=None, omit=None):
    """Return a ProjectedResource. `include` and `omit` are mutually exclusive -- two
    ways to say which members survive, so supplying both is contradictory rather than
    composable."""
    import copy
    if include is not None and omit is not None:
        raise BadSelector(
            "selector: `include` and `omit` are two ways to say which members survive; "
            "supplying both is contradictory")
    if include is None and omit is None:
        return rep

    if include is not None:
        paths = validate(include, None)
        # `id` and `type` survive WHOLE: a pointer inside them keeps them whole too.
        out = {k: copy.deepcopy(rep[k]) for k in ALWAYS if k in rep}
        for path in paths:
            if path[0] in ALWAYS:
                continue
            _copy_path(rep, out, path, path)
        return {k: out[k] for k in rep if k in out}

    out = copy.deepcopy(rep)
    for path in validate(None, omit):
        # IDENTITY SURVIVES AN EXPLICIT REQUEST TO DROP IT -- or any part of it.
        # Honouring `?omit=id` would produce a record nothing can address, so the
        # members are kept rather than the request being refused: a projection is a
        # shaping request, not an assertion the scope must either obey or reject.
        if path[0] in ALWAYS:
            continue
        _drop_path(out, path, path)
    return out
