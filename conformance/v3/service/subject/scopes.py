"""`## Scope` -- the decoder ring for every id. Reads no spec artifact.

From the prose: "A Scope is exactly one of --
   - `null` (equivalently, absent on the wire): the local BDP scope;
   - a BdpScope URL: another BDP store, `id` relative to that URL;
   - the literal `"uri"`: NOT a BDP scope, `id` is itself an absolute URI."

`BdpScope` is an absolute URI. Anything else is not a Scope.

The subject has ONE store, so it can only RESOLVE the local arm. What it must still do
is tell the arms apart, because an `id` read through the wrong arm names a different
resource: `sc-local` relative to another store is not `sc-local` here. Ignoring the
scope and using the bare id text is the defect this file exists to prevent.
"""
import re

LOCAL, BDP, URI = "local", "bdp-scope", "uri"

# An absolute URI starts with a scheme (RFC 3986): ALPHA *( ALPHA / DIGIT / "+" / "-" /
# "." ) ":" and carries something after it.
_ABSOLUTE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:\S+$")


class NotAScope(ValueError):
    pass


def decode(target):
    """The arm a `ResourceId` carries. `target` is the whole ref (a dict)."""
    if not isinstance(target, dict) or "scope" not in target:
        return LOCAL
    value = target["scope"]
    if value is None:
        return LOCAL
    if value == "uri":
        return URI
    if isinstance(value, str) and _ABSOLUTE.match(value):
        return BDP
    raise NotAScope("`scope` is %s: not null, not a BdpScope URL, not the literal "
                    '"uri"' % (repr(value)[:40],))
