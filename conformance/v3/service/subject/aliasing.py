"""`## Alias` -- a second name for a resource. Reads no spec artifact.

THE WHOLE POINT OF THIS FILE IS HOW LITTLE IT CONTAINS. "An `Alias` is an ordinary Bead
at `sys/aliases/{name}`. It is managed ENTIRELY THROUGH THE EXISTING PRIMITIVES -- `put`
binds or repoints it, `delete` removes it, `get` reads it, and `list` over `sys/aliases`
enumerates." So there is no alias operation to implement: aliases ride `put`/`get`/
`delete` unchanged, and create-if-absent is the standard id-rooted mechanism
(`put sys/aliases/{name}` under `If-None-Match: *`), NOT a reserved-root `create`.

What IS new is an OVERLAY on id resolution, and three refusals:

  THE OVERLAY      a bare scope-root id naming an Alias resolves THROUGH it to the
                   target before the operation runs, so get/put/patch/delete on an alias
                   name act on the TARGET and a read returns the TARGET's id/rev. The
                   alias LEAVES NO TRACE in the result. Resolution is a TRANSPARENT
                   REWRITE -- no 3xx -- and the reply carries `Content-Location` naming
                   the target's canonical id.

  SINGLE HOP       `target` MUST NOT name another Alias. Binding one that does is
                   refused `400 invalid-parameter`, which is what makes chains and
                   cycles UNREPRESENTABLE rather than merely discouraged. There is no
                   loop detection here because there is no loop to detect.

  UNIQUENESS       a scope-root name is held by AT MOST ONE claimant -- a resource OR an
                   alias, never both -- and "the guarantee spans both claim paths at
                   once": `create` at a live alias name is refused `identity-taken`,
                   binding an alias whose name is a live resource id is refused likewise,
                   AND a minted id avoids live alias names exactly as it avoids live ids.

That third clause is the one a per-operation suite misses. Each path is individually
plausible; the invariant is that they agree, and only a case that claims a name by one
path and then tries the other can see it.
"""

ROOT = "sys/aliases/"


class AliasError(Exception):
    def __init__(self, status, code, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = status, code, detail


def is_alias_path(ident):
    return ident.startswith(ROOT) and len(ident) > len(ROOT)


def name_of(ident):
    return ident[len(ROOT):] if is_alias_path(ident) else None


def path_for(name):
    return ROOT + name


def target_of(rep):
    """The target id an alias representation points at, or None."""
    if not isinstance(rep, dict):
        return None
    body = rep.get("body") or {}
    target = body.get("target")
    if isinstance(target, dict):
        inner = target.get("id")
        # `target: ref<any>` is a ResourceRef, which is "just its id" -- so it may
        # arrive as {"id": "x"} or nested as {"id": {"id": "x"}}. Accept both rather
        # than being strict about a shape the spec calls a plain id.
        if isinstance(inner, dict):
            return inner.get("id")
        return inner
    if isinstance(target, str):
        return target
    return None


def live_alias(store, name):
    """The alias representation bound at `name`, or None. A TOMBSTONE IS NOT LIVE: a
    deleted alias releases its name, so `delete` really does remove it."""
    rep = store.head(path_for(name))
    if rep is None or rep.get("retired"):
        return None
    return rep


def resolve(store, ident):
    """SINGLE HOP. The target of the alias bound at `ident`, or None if no alias is.

    Deliberately NOT a loop: `target` must not name another alias, so one hop is the
    whole of resolution. Writing a loop here would be implementing a case the refusal
    below makes unrepresentable, and it would quietly accept chains the spec forbids.
    """
    if is_alias_path(ident) or "/" in ident:
        # The overlay is for a BARE SCOPE-ROOT id. An alias's own path is read
        # directly -- `get sys/aliases/{name}` returns the ALIAS, not the target.
        return None
    rep = live_alias(store, ident)
    return target_of(rep) if rep is not None else None


def check_scope(raw_target):
    """`target` is a ResourceId and so carries a `Scope`, which has exactly three arms.
    An alias names a resource "in the alias's own scope ... never a foreign scope", so
    only the local arm binds; the other two are real Scopes this scope cannot honour,
    and anything else is not a Scope at all."""
    from . import scopes
    try:
        arm = scopes.decode(raw_target)
    except scopes.NotAScope as e:
        raise AliasError(400, "invalid-parameter", str(e))
    if arm != scopes.LOCAL:
        raise AliasError(400, "invalid-parameter",
                         "an `Alias` target is in the alias's OWN scope: a %s target "
                         "names a different resource than the same id text here" % arm)


def raw_target(request):
    body = request.get("body") if isinstance(request, dict) else None
    return body.get("target") if isinstance(body, dict) else None


def check_binding(store, name, target):
    """The refusals owed when BINDING or REPOINTING an alias."""
    if not target:
        raise AliasError(400, "invalid-parameter",
                         "an `Alias` names its `target`")
    if live_alias(store, target) is not None:
        # SINGLE HOP: a target that is itself a live alias would be a chain.
        raise AliasError(400, "invalid-parameter",
                         "`target` must not name another `Alias` (`%s` is one): chains "
                         "and cycles are unrepresentable, not merely discouraged"
                         % target)
    held = store.head(name)
    if held is not None and not held.get("retired"):
        # UNIQUENESS, the second claim path: the NAME is already a live resource id.
        raise AliasError(409, "identity-taken",
                         "`%s` is a live resource id; a scope-root name is held by at "
                         "most one claimant, a resource OR an alias" % name)


def check_claim(store, ident):
    """The refusal owed when claiming a scope-root name by `create` or an id-rooted
    `put` -- the OTHER claim path. `identity-taken`, the same code the resource-vs-
    resource collision uses, because it is the same guarantee."""
    if "/" in ident:
        return
    if live_alias(store, ident) is not None:
        raise AliasError(409, "identity-taken",
                         "`%s` is a live alias; a scope-root name is held by at most "
                         "one claimant, a resource OR an alias" % ident)


def avoids(store):
    """Names a minted id must avoid: live alias names, "exactly as it avoids live ids"."""
    out = set()
    for ident in list(store._revisions):
        name = name_of(ident)
        if name and live_alias(store, name) is not None:
            out.add(name)
    return out
