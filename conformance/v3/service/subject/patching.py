"""JSON Patch application and the ACCESS-MODE CONTRACT check.

Hand-written, reading no spec artifact. The point of this module is the second half:
`patch`'s protection is on the representation the patch WOULD PRODUCE, not on the paths
the patch mentions. A path blacklist is the natural implementation and it is WRONG --
it passes every direct-path case and fails on an ancestor, which is precisely why the
obligation spells the ancestor case out.
"""
import copy

from . import envelope


class PatchError(Exception):
    """The patch document itself is ill-formed, or does not apply: 400."""


def _split(pointer):
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise PatchError("a JSON Pointer starts with / or is empty: %r" % pointer)
    return [p.replace("~1", "/").replace("~0", "~") for p in pointer[1:].split("/")]


def _get(doc, parts):
    cur = doc
    for p in parts:
        if isinstance(cur, list):
            try:
                cur = cur[int(p)]
            except (ValueError, IndexError):
                raise PatchError("no such index: %s" % p)
        elif isinstance(cur, dict):
            if p not in cur:
                raise PatchError("no such member: %s" % p)
            cur = cur[p]
        else:
            raise PatchError("cannot descend into %r" % type(cur).__name__)
    return cur


def _set(doc, parts, value, insert=False):
    if not parts:
        raise PatchError("the whole-document root is not writable")
    parent = _get(doc, parts[:-1])
    last = parts[-1]
    if isinstance(parent, list):
        idx = len(parent) if last == "-" else int(last)
        if insert:
            parent.insert(idx, value)
        else:
            parent[idx] = value
    elif isinstance(parent, dict):
        parent[last] = value
    else:
        raise PatchError("cannot set inside %r" % type(parent).__name__)


def _remove(doc, parts):
    if not parts:
        raise PatchError("the whole-document root is not removable")
    parent = _get(doc, parts[:-1])
    last = parts[-1]
    if isinstance(parent, list):
        del parent[int(last)]
    elif isinstance(parent, dict):
        if last not in parent:
            raise PatchError("no such member: %s" % last)
        del parent[last]
    else:
        raise PatchError("cannot remove inside %r" % type(parent).__name__)


def apply_patch(rep, ops):
    """Apply to a COPY and return what would be produced. Nothing is committed here:
    the contract check runs on the result, and only then is the write performed."""
    doc = copy.deepcopy(rep)
    for i, op in enumerate(ops):
        if not isinstance(op, dict) or "op" not in op or "path" not in op:
            raise PatchError("operation %d is not a JSON Patch operation" % i)
        kind = op["op"]
        path = _split(op["path"])
        if kind == "add":
            _set(doc, path, op.get("value"), insert=True)
        elif kind == "replace":
            _get(doc, path)
            _set(doc, path, op.get("value"))
        elif kind == "remove":
            _remove(doc, path)
        elif kind == "test":
            if _get(doc, path) != op.get("value"):
                raise PatchError("test failed at %s" % op["path"])
        elif kind in ("move", "copy"):
            if "from" not in op:
                raise PatchError("%s needs a `from` pointer" % kind)
            src = _split(op["from"])
            value = copy.deepcopy(_get(doc, src))
            if kind == "move":
                _remove(doc, src)
            _set(doc, path, value, insert=True)
        else:
            raise PatchError("unknown operation: %r" % kind)
    return doc


def contract_violation(before, after):
    """Compare the ACCESS-MODE CONTRACT of the two representations.

    Returns a description of the first violation, or None. This is deliberately a
    comparison of RESULTS rather than a scan of paths -- an ancestor `replace` that
    drops a computed property shows up here and in no path check.
    """
    for member in envelope.SERVICE_SET + ("id",):
        if before.get(member) != after.get(member):
            return "/%s" % member
        if (member in before) != (member in after):
            return "/%s (added or removed)" % member

    # The whole-document root: a patch that replaces or removes it is refused even
    # though "" names no member.
    if not isinstance(after, dict) or "body" not in after or "type" not in after:
        return '"" (the whole-document root)'

    for prop in envelope.non_settable_body_props(before.get("type")):
        b, a = before.get("body") or {}, after.get("body") or {}
        if not isinstance(a, dict):
            return "/body/%s (the body no longer carries it)" % prop
        if (prop in b) != (prop in a):
            return "/body/%s (added or removed)" % prop
        if prop in b and b[prop] != a[prop]:
            return "/body/%s" % prop
    return None


# The obligation describes TWO checks, not one, and both are needed:
#
#   SYNTACTIC -- "A patch whose path NAMES an envelope member ... the whole-document
#   root, or a property declared `computed` or `readonly` faults -- for ANY JSON Patch
#   operation, and for the `from` pointer of `move`/`copy`, WHATEVER the
#   implementation's patch document contains."
#
#   SEMANTIC -- "The protection is on the ACCESS-MODE CONTRACT of the resulting
#   representation, not the literal path set ... a service MUST validate against the
#   representation the patch would PRODUCE, never only the paths it mentions."
#
# The syntactic check is not redundant, and finding out why cost me three failures: a
# `replace` of an ABSENT optional envelope member (`/retired`, `/storageClass`, or
# `/provenance` on a resource that has none) never reaches the semantic check, because
# APPLYING it fails first with "no such member" -- which would fault
# `malformed-request` where the obligation says `invalid-parameter`. Naming a protected
# path is refused for WHAT IT NAMES, whether or not the member is there to change.
PROTECTED_ROOTS = ("id", "provenance", "createdAt", "storageClass", "retired")


def names_protected_path(rep, ops):
    """The syntactic half: refuse for what the patch NAMES, before applying anything."""
    computed = envelope.non_settable_body_props(rep.get("type"))
    for op in ops:
        if not isinstance(op, dict):
            continue
        for key in ("path", "from"):
            pointer = op.get(key)
            if not isinstance(pointer, str):
                continue
            if pointer == "":
                return '"" (the whole-document root)'
            parts = pointer.lstrip("/").split("/")
            if parts and parts[0] in PROTECTED_ROOTS:
                return "/%s" % parts[0]
            if len(parts) >= 2 and parts[0] == "body" and parts[1] in computed:
                return "/body/%s (declared computed)" % parts[1]
    return None
