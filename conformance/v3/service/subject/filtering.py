"""`Filter` -- the low-bar flat conjunction, and the state guard `precondition` rides.

Two rules here are easy to get wrong and both are stated outright:

THE FILTERABLE ROOTS ARE EXACTLY THE CLOSED ENVELOPE. A first segment that is not one
of those fields faults 400 `invalid-parameter` -- A MALFORMED FILTER, NOT AN UNSATISFIED
ONE. An EMPTY path (`[]`) names no root and is malformed the same way, and a scope MUST
NOT resolve it against the body. So a filter on `["id"]` names the resource's IDENTITY,
never a body member.

WIRE ENCODING IS INTERNALLY TAGGED with a `kind` discriminator -- NEVER externally
tagged (`{"compare": {...}}`). A flat Filter is a JSON array of such objects.

And v0 `compare` is LEXICAL (string) comparison, so a numeric `lt` on a value like
`priority` orders as text: `"10" < "2"`. That is a stated v0 property, not a bug to fix
in the subject.
"""

# `## rep`'s closed envelope, which is EXACTLY the filterable root set.
FILTERABLE_ROOTS = ("id", "authority", "type", "body", "metadata", "provenance",
                    "createdAt", "storageClass", "retired")
# `compare`'s operators. `in` was MISSING: this subject advertised the `compare` arm and
# refused one of its seven operators as malformed -- an arm advertised whole and
# implemented in part.
OPS = ("eq", "ne", "lt", "le", "gt", "ge", "in")

# THE ARMS THIS SUBJECT IMPLEMENTS, by their WIRE spelling. `## ConditionKind`: "Each
# value IS the wire `kind` discriminator -- the kebab-cased `listCondition` arm name
# (the `containsAny` arm is advertised and sent as `contains-any`) ... A scope
# advertises and accepts the same spelling."
#
# So there is ONE table, and both halves read it: `capabilities.py` advertises exactly
# these strings, and `parse` accepts a `kind` only if it is one of the advertised ones.
# The arm NAME (`containsAny`) appears nowhere -- it is not a wire value, and a request
# carrying it carries a discriminator no arm has.
#
# `matches` and `is-type` are NOT implemented and so NOT advertised: `matches` needs a
# glob/regex dialect the prose does not pin, and `is-type`'s `is-a` reads a type's
# frozen `supertypes`, a population a core-only subject does not hold.
#
# value: the members each arm REQUIRES beside `kind` and `field`.
IMPLEMENTED = {
    "compare": ("op", "value"),
    "has": (),
    "missing": (),
    "contains": ("value",),
    "contains-any": ("values",),
    "excludes": ("value",),
}


class BadFilter(Exception):
    """A MALFORMED filter: 400 invalid-parameter. Distinct from an UNSATISFIED one,
    which is 412 precondition-failed on a guard, or simply no match on a list."""


_ABSENT = object()


def _lookup(rep, path):
    """The value at `path`, or `_ABSENT`. Presence and value are different questions:
    `has`/`missing` ask the first, and a member that is present and `null` is PRESENT."""
    cur = rep
    for i, seg in enumerate(path):
        if i == 0 and seg == "id":
            # `["id"]` names the resource's IDENTITY, never a body member.
            cur = (rep.get("id") or {}).get("id", _ABSENT)
            continue
        if not isinstance(cur, dict) or seg not in cur:
            return _ABSENT
        cur = cur[seg]
    return cur


def _field(rep, path):
    cur = rep
    for i, seg in enumerate(path):
        if i == 0 and seg == "id":
            # `["id"]` names the resource's IDENTITY, never a body member.
            cur = (rep.get("id") or {}).get("id")
            continue
        if not isinstance(cur, dict) or seg not in cur:
            return None
        cur = cur[seg]
    return cur


def parse(doc, advertised=None):
    """A Filter is a JSON ARRAY of internally-tagged conditions.

    `advertised` is the scope's `ListCaps.conditions` -- the kinds it SAYS it supports.
    A `kind` outside it is declined, including one this module could evaluate: the
    advertisement governs, so a scope advertising only `compare` does not quietly
    honour `has`. Defaults to everything implemented.
    """
    allowed = tuple(IMPLEMENTED if advertised is None else advertised)
    if not isinstance(doc, list):
        raise BadFilter("a Filter is a flat ARRAY of conditions")
    for cond in doc:
        if not isinstance(cond, dict):
            raise BadFilter("a condition is an object")
        if "kind" not in cond:
            # An externally-tagged `{"compare": {...}}` lands here, which is the point:
            # it is refused rather than guessed at.
            raise BadFilter("a condition is INTERNALLY tagged with `kind`; "
                            "externally-tagged forms are not the encoding")
        kind = cond["kind"]
        if kind not in allowed or kind not in IMPLEMENTED:
            raise BadFilter("`kind` %r is not a condition this scope advertises "
                            "(`ListCaps.conditions` = %s); the wire value is the "
                            "kebab-cased arm name" % (kind, list(allowed)))
        for member in IMPLEMENTED[kind]:
            if member not in cond:
                raise BadFilter("`%s` needs `%s`" % (kind, member))
        if kind == "contains-any" and not isinstance(cond["values"], list):
            raise BadFilter("`contains-any` takes a `values` ARRAY")
        path = cond.get("field")
        if not isinstance(path, list) or not path:
            # An EMPTY path names no root and is malformed -- NOT resolved against the
            # body.
            raise BadFilter("`field` is a non-empty root-addressed FieldPath ARRAY")
        if not all(isinstance(p, str) for p in path):
            raise BadFilter("a FieldPath holds strings")
        if path[0] not in FILTERABLE_ROOTS:
            raise BadFilter("the filterable roots are EXACTLY the closed envelope; "
                            "%r is not one" % path[0])
        if kind == "compare":
            if cond.get("op") not in OPS:
                raise BadFilter("`op` is one of %s" % ", ".join(OPS))
            if cond["op"] == "in" and not isinstance(cond["value"], list):
                raise BadFilter("`in` is set membership; its `value` is an ARRAY")
    return doc


def _holds(rep, cond):
    """One non-`compare` arm. A sub-member absent on this resource is a NO-MATCH, never
    a fault -- `## listCondition` says so for the envelope roots, and the list arms
    follow it: a `contains` against a member that is missing, or is not a list, simply
    does not match."""
    kind = cond["kind"]
    found = _lookup(rep, cond["field"])
    if kind == "has":
        return found is not _ABSENT
    if kind == "missing":
        return found is _ABSENT
    items = found if isinstance(found, list) else None
    if kind == "contains":
        return items is not None and cond["value"] in items
    if kind == "contains-any":
        return items is not None and any(v in items for v in cond["values"])
    if kind == "excludes":
        # "A list field does not contain the value." An ABSENT field is not a list
        # field that lacks the value -- it is no list field at all -- so it is a
        # no-match, by the same absent-sub-member rule as every other arm.
        return items is not None and cond["value"] not in items
    raise AssertionError("parse() admits only implemented kinds: %r" % kind)


def satisfies(rep, conditions):
    """A FLAT CONJUNCTION: every condition must hold."""
    for cond in conditions:
        if cond["kind"] != "compare":
            if not _holds(rep, cond):
                return False
            continue
        have = _field(rep, cond["field"])
        want = cond["value"]
        op = cond["op"]
        if op == "in":
            if have not in want:
                return False
            continue
        if op == "eq":
            if have != want:
                return False
            continue
        if op == "ne":
            if have == want:
                return False
            continue
        # v0 `compare` is LEXICAL. Stringifying both sides is what makes "10" < "2",
        # which is the stated v0 behaviour rather than an accident of this subject.
        a, b = ("" if have is None else str(have)), str(want)
        if not {"lt": a < b, "le": a <= b, "gt": a > b, "ge": a >= b}[op]:
            return False
    return True
