"""`/sys/capabilities` and `GET /`, hand-written from prose.

A NOTE ON ONE DELIBERATE REFUSAL. While preparing this I looked at the pinned
`core.schema.json` to see the capability shapes. Everything it said matched the prose
reading already in the contract -- required `get`, required
storageClasses/revisionModel/idModel, ListCaps' four required facets with optional
maxLimit, ServiceDescriptor's required version+links -- with ONE exception: the
schema spells `ServiceLinks`' members. The prose names the RELATIONS
(`service-desc`, `service-meta`, `service-doc`, and the changefeed's full extension
URI), not the member names.

So this file uses the PROSE spelling and does NOT copy the schema's. If the member
names differ, that is a real gap in my prose reading and the witness should say so --
which is worth far more than a silently-correct answer copied from the oracle. Fixing
such a mismatch by reading the generated schema would destroy the only property this
suite has.
"""
from . import filtering

# The scope profile this subject IS. `versioned` + `permanent`: the only legal pair
# where `revisions` is offerable at all. `versioned` + `reusable` is FORBIDDEN and a
# scope MUST NOT advertise it.
CHANGES_RELATION = "tag:bdp.dev,2026:rel/changes"

LEGAL_PROFILES = (("versioned", "permanent"),
                  ("unversioned", "permanent"),
                  ("unversioned", "reusable"))

# The profile is a RUNTIME PARAMETER, not a constant. All three legal pairs are
# serveable, so the SAME witness can be pointed at three differently-advertised
# subjects -- which is the only way to show the witness is not quietly coupled to one
# subject's choices. `versioned` + `reusable` is FORBIDDEN and is not constructible.
DEFAULT_PROFILE = ("versioned", "permanent")


def profile_from_name(name):
    for rev, idm in LEGAL_PROFILES:
        if name in (None, "", "%s+%s" % (rev, idm)):
            return rev, idm
    raise SystemExit("not a legal scope profile: %r (legal: %s)"
                     % (name, ["%s+%s" % p for p in LEGAL_PROFILES]))

# À LA CARTE: a primitive is supported IFF ITS FIELD IS PRESENT. `get` is always
# present. v1 offers get/create/list/revisions and NOTHING else -- so every other
# primitive is ABSENT here, not present-and-false, and a request for one is refused
# `capability-not-supported`.
# `call` WAS MISSING HERE while `/-/call` was fully routed and async-capable -- an
# advertise/behaviour mismatch in my own subject, of the same class I had just reported
# in a peer. It survived because the witness's un-offered-primitive probe used a
# HAND-PICKED list of primitives rather than deriving one from the advertisement, so
# `call` fell in the hole between "not advertised" and "not probed".
OFFERED = ("get", "create", "list", "revisions", "delete", "put", "patch",
           "export", "pull", "call")

ALL_PRIMITIVES = ("get", "create", "put", "patch", "delete", "list", "revisions",
                  "export", "import", "pull", "push", "call", "cancel")


def core_capabilities(max_limit, revision_model, pull_transports=None,
                      advertise=None):
    """`advertise` generalises `pull_transports`: per-primitive facet overrides, e.g.
    `{"export": {"selector": false}}`, applied to the document a client reads. The
    handlers derive their behaviour from THIS document and from nowhere else, so an
    override changes what the subject DOES as well as what it says. That is what makes
    an advertised-false decline reachable against this subject at all: with the
    advertisement fixed, every "advertised false => declined" claim was one only a
    foreign implementation could fail."""
    caps = _core_capabilities(max_limit, revision_model, pull_transports)
    for primitive, facets in (advertise or {}).items():
        if primitive not in caps:
            # An override cannot conjure a primitive this profile does not offer --
            # `revisions` on an unversioned scope stays ABSENT.
            continue
        caps[primitive] = dict(caps[primitive], **facets)
    return caps


def _core_capabilities(max_limit, revision_model, pull_transports=None):
    caps = {
        # `## GetCaps` = { selector: bool }
        "get": {"selector": True},
        # `## CreateCaps` = { serverAllocatesId, clientProposedId, idempotencyKey }.
        # All three are REQUIRED members of the caps object -- "present iff offered"
        # governs the PRIMITIVE's field, not the facets inside it. This subject mints
        # an id and honours `requestedId`, and does NOT offer idempotency.
        "create": {"serverAllocatesId": True, "clientProposedId": True,
                   "idempotencyKey": False},
        # `## ListCaps` = { conditions, selector, sort, compactFilter, maxLimit? }.
        # `sort` is advertised TRUE, and `subject/sorting.py` honours it -- an advertised
        # true is as much a promise as a false: the ordering MUST be honoured, never
        # silently ignored. (It was FALSE, declined 400, until `sort` was built.) The
        # decline path still runs: `advertise={"list": {"sort": false}}` flips it.
        #
        # `conditions` was `[]` while this subject honoured `compare` on
        # `?precondition=` -- which `core.lumen#PutCaps` forbids outright, since the
        # precondition operator set is a SUBSET of `ListCaps.conditions` and nothing is
        # a subset of empty. It read as "I filter not at all", and `list` behaved that
        # way (ignoring `?where=` entirely) while the write guards filtered fine.
        #
        # The honest value is the arm `subject/filtering.py` actually implements, and
        # the spelling is NORMATIVE: `core.lumen#ConditionKind` says each value IS the
        # wire `kind` discriminator, kebab-cased (`contains-any`, `is-type`), so an
        # advertisement and a request use the SAME spelling. `compare` needs no
        # kebab-casing, which is why this one is easy to get right and the next one
        # added will not be.
        # NOW DERIVED, not typed: the list is `filtering.IMPLEMENTED`, the one table
        # `filtering.parse` also reads, so an arm cannot be advertised without being
        # accepted or accepted without being advertised. `contains-any` is the first
        # arm here whose wire spelling differs from its arm name.
        # `selector` advertised TRUE on list and revisions: both now project every item
        # (`Handler._read_selector`). Both were FALSE while silently ignoring a selector,
        # so the advertisement promised a 400 the scope never gave.
        "list": {"conditions": list(filtering.IMPLEMENTED), "selector": True,
                 "sort": True,
                 "compactFilter": False, "maxLimit": max_limit},
        # `## RevisionsCaps` = { selector: bool } -- NOT ListCaps. `revisions` is
        # list-SHAPED but its capability object is its own, with no maxLimit of its
        # own. My contract had assumed ListCaps for both; the spec says otherwise.
        "revisions": {"selector": True},
        # `## DeleteCaps` = { ifRevision, precondition, referentialIntegrity?,
        # cascade? }. `cascade` is advertised FALSE, which is a promise: a
        # `cascade=true` request must then fault 400 `invalid-parameter` -- the
        # advertised-false guard -- and NOT `capability-not-supported`, which is
        # reserved for a primitive the scope does not offer AT ALL.
        # `## PutCaps` = { ifRevision, ifAbsent, precondition }. Advertised TRUE for
        # the two guards this subject honours -- and an advertised TRUE is as much a
        # promise as an advertised false: the scope MUST act on it, so these are
        # reachable cases rather than decoration.
        "put": {"ifRevision": True, "ifAbsent": True, "precondition": True},
        # `## PatchCaps` = { ifRevision, precondition }.
        "patch": {"ifRevision": True, "precondition": True},
        # A scope declaring `reusable` AND offering `delete` MUST advertise
        # `precondition` ON `delete`. It cannot discharge this with `ifRevision`:
        # `reusable` requires `unversioned`, so no revision exists for `If-Match` to
        # carry, and `precondition` is the ONLY guard such a scope can offer at all.
        # The guard must be on `delete` SPECIFICALLY, not merely somewhere among the
        # writes -- the hazard is a delete RETRY against a recycled id, so a scope
        # guarding `put` while leaving `delete` unguarded satisfies a looser rule and
        # stays unsafe. Without a guard a client has no safe way to retry a delete and
        # CANNOT LEARN THAT FROM A FAILURE, because the unsafe retry SUCCEEDS.
        #
        # My subject advertised `false` here under every profile, including `reusable`
        # -- non-conformant, and none of 421 claims caught it, because I had never
        # asserted the cross-capability constraint. Found by auditing my own uncovered
        # rows rather than by the suite.
        "delete": {"ifRevision": False, "precondition": True,
                   "referentialIntegrity": False, "cascade": False, "dryRun": True},
        # `## ExportCaps` = { revisions: bool, selector: bool }. Present IFF `export`
        # is offered. `revisions: true` only where the scope can serve history at all,
        # so it tracks the revision model rather than being hardcoded.
        "export": {"revisions": revision_model == "versioned", "selector": True},
        # `## CallCaps` = { async: bool } -- one member, and this subject serves
        # `?mode=async` with a 202 and a Location, so it is TRUE.
        "call": {"async": True},
        # `## PullCaps` = { sse, jsonl, filter, selector }. NO maxLimit -- I guessed
        # `selector` + `maxLimit` from the shape of the other caps objects and was
        # wrong; `pull` advertises its two TRANSPORTS instead, which is the interesting
        # part, since an advertised transport GOVERNS whether the scope may refuse it.
        # A RUNTIME PARAMETER, like the scope profile. `pull_transports` lets a run
        # advertise `sse`/`jsonl` FALSE so that the DECLINE path -- "a transport the
        # scope advertises false is declined, not silently answered in another" -- is
        # reachable against THIS subject. Until it was, that claim could only ever be
        # exercised against a foreign host, which means my own suite could not have
        # caught the violation in my own code. A claim only a stranger can fail is
        # half a claim.
        #
        # `page` is deliberately NOT a member here: it is the unadvertised BASELINE
        # transport, which is why an all-false PullCaps is coherent rather than broken.
        "pull": dict({"sse": True, "jsonl": True},
                     filter=False, selector=False,
                     **(pull_transports or {})),
    }
    if revision_model != "versioned":
        # `revisions` is offered ONLY by a `versioned` scope. À la carte means the
        # field is ABSENT, not present-and-empty -- and a request for it must then be
        # refused `capability-not-supported`.
        caps.pop("revisions")
    return caps


def scope_capabilities(revision_model, id_model):
    return {
        # `## StorageClass` = union { Durable, Ephemeral, Intrinsic }. The wire
        # spelling is the lower-cased arm name.
        "storageClasses": ["durable"],
        # `aliases?: AliasCaps` is a member of SCOPE capabilities, not CORE: it is a
        # scope-wide TRAIT like the revision and id models, not a primitive being
        # offered. `## AliasCaps = { ...: any }` is an OPEN BAG whose mere PRESENCE
        # signals that `Alias` resources and the scope-root overlay are active, so
        # an empty object is the honest advertisement -- inventing flags would
        # advertise capabilities Core does not define.
        "aliases": {},
        "revisionModel": revision_model,
        "idModel": id_model,
    }


def capabilities(max_limit, profile=DEFAULT_PROFILE, pull_transports=None,
                 advertise=None):
    """`## Capabilities` = { core: CoreCapabilities, scope: ScopeCapabilities }."""
    revision_model, id_model = profile
    assert (revision_model, id_model) in LEGAL_PROFILES, (
        "versioned+reusable is FORBIDDEN: a tombstone kept and then the id "
        "re-admitted would make `revisions` answer with the history of two "
        "unrelated resources")
    return {"core": core_capabilities(max_limit, revision_model,
                                      pull_transports=pull_transports,
                                      advertise=advertise),
            "scope": scope_capabilities(revision_model, id_model)}


def service_descriptor(base):
    """`## ServiceDescriptor` = { version, revision?, scope?, base?, links }.

    `links` and their RFC 8288 Link-header mirror are an OPTIONAL CONVENIENCE; the
    BODY IS AUTHORITATIVE. The changefeed relation is the BDP extension URI in full --
    a bare `changes` token is NEVER emitted in the Link header.
    """
    return {
        "version": "0.2.3",
        "base": base,
        # The witness DID catch it, and the fix came from `## ServiceLinks` in the
        # SPEC, not from the generated schema. The members are camelCase and the
        # changefeed member is a plain `changes` -- while the RFC 8288 LINK HEADER
        # relation for it is the full extension URI `tag:bdp.dev,2026:rel/changes`,
        # and a bare `changes` token is NEVER emitted there. The body member and the
        # header relation are deliberately different spellings; that asymmetry is
        # exactly what the `## ServiceLinks` normative is about, and my contract had
        # recorded the relations while never recording the member names.
        "links": {
            "serviceDesc": base + "/bdp/openapi",
            "serviceMeta": base + "/sys/capabilities",
            "changes": base + "/sys/changes",
        },
    }


# Body member -> the RFC 8288 relation it mirrors in the Link header.
HEADER_RELATIONS = {
    "serviceDesc": "service-desc",
    "serviceMeta": "service-meta",
    "serviceDoc": "service-doc",
    "changes": CHANGES_RELATION,
}


def link_header(base):
    d = service_descriptor(base)["links"]
    return ", ".join('<%s>; rel="%s"' % (uri, HEADER_RELATIONS[member])
                     for member, uri in d.items())
