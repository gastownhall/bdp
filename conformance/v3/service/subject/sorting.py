"""`[SortKey]` -- server-side ordering for `list`, hand-written from prose.

Source, read whole at the pin (`gastownhall/bdp` rc4 `ae2c501e`, `specs/src/core/core.lumen`):
`## SortKey`, the `sort` parameter of `## list`, and `## ListCaps` `sort`.

What the prose states, and so what this module does:

- A `[SortKey]` is LEXICOGRAPHIC: the first key is primary, each next breaks ties.
- `field` is a root-addressed `FieldPath` over the resource envelope, EXACTLY as a
  `Filter` condition's `field`; a first segment that is not an envelope field faults 400
  `invalid-parameter` -- "the same malformed-field rule as `Filter`". So the root set and
  the empty-path rule come from `filtering`, not a second copy that could drift.
- `direction` is `"asc"` (the default) or `"desc"`.
- Ordering is LEXICAL in v0 (string comparison, as in `listCondition` `compare`), so a
  numeric body value orders as text: 10 before 2.
- A resource MISSING the field is "ordered consistently (it does not fault)". WHERE it
  goes is not stated. This subject puts a missing value BEFORE every present one in
  ascending order (so after them in descending). The witness asserts only what is
  stated -- no fault, and the missing ones held together -- never the position.

What the prose does NOT state, and so this module CHOSE (a surface question, recorded in
`result-sortkey-and-the-unstated-carrier.md`, not claimed):

- THE CARRIER. `## list` declares `sort` as an `in = "query"` param of schema
  `[SortKey]`, and nothing says how a structured array lowers onto the query string.
  `## listCondition` states the lowering for the other structured `list` param: the
  `Filter` array as URL-encoded JSON on `?where=`. This subject uses the same lowering
  for `?sort=` BY ANALOGY. That is a guess with a precedent, not a reading.

Ties are finally broken by the resource id. That is the subject's own choice, not the
spec's: it makes the order TOTAL, which the keyset cursor needs to resume exactly.
"""
import functools
import json

from . import filtering

DIRECTIONS = ("asc", "desc")
MEMBERS = ("field", "direction")


class BadSort(Exception):
    """A malformed `sort`: 400 invalid-parameter."""


def parse(raw):
    """URL-decoded `?sort=` text -> [(path, descending)], or raise BadSort."""
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise BadSort("`sort` is a URL-encoded JSON array of SortKey")
    if not isinstance(doc, list):
        raise BadSort("`sort` is a JSON ARRAY of SortKey")
    keys = []
    for i, key in enumerate(doc):
        if not isinstance(key, dict):
            raise BadSort("sort[%d] is not a SortKey object" % i)
        unknown = sorted(k for k in key if k not in MEMBERS)
        if unknown:
            raise BadSort("sort[%d]: no such SortKey member: %s" % (i, ", ".join(unknown)))
        path = key.get("field")
        if (not isinstance(path, list) or not path
                or not all(isinstance(s, str) for s in path)):
            # An EMPTY path names no root -- malformed, exactly as in a Filter.
            raise BadSort("sort[%d].field is a non-empty FieldPath (array of strings)" % i)
        if path[0] not in filtering.FILTERABLE_ROOTS:
            raise BadSort("sort[%d].field: `%s` is not an envelope field" % (i, path[0]))
        direction = key.get("direction", "asc")
        if direction not in DIRECTIONS:
            raise BadSort("sort[%d].direction is \"asc\" or \"desc\"" % i)
        keys.append((path, direction == "desc"))
    return keys


def _lexical(value):
    """v0 ordering is STRING comparison. A string is itself; anything else orders as its
    JSON text, so the integer 10 orders as "10"."""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def key_of(rep, keys):
    """The rep's position as a JSON-safe list: one [present, text] term per key, then
    the id. A cursor carries this, so it must survive a JSON round trip."""
    terms = []
    for path, _ in keys:
        value = filtering._lookup(rep, path)
        terms.append([0, ""] if value is filtering._ABSENT else [1, _lexical(value)])
    terms.append([1, rep["id"]["id"]])
    return terms


def compare(a, b, keys):
    """-1 / 0 / 1 between two `key_of` results under `keys`' directions."""
    descending = [desc for _, desc in keys] + [False]
    for x, y, desc in zip(a, b, descending):
        x, y = tuple(x), tuple(y)
        if x != y:
            less = x < y
            return (1 if less else -1) if desc else (-1 if less else 1)
    return 0


def order(items, keys):
    """Sort reps by `keys`, ties broken by id."""
    return sorted(items, key=functools.cmp_to_key(
        lambda p, q: compare(key_of(p, keys), key_of(q, keys), keys)))
