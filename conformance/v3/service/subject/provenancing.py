"""`## CallerProvenance` -- the caller-suppliable part of provenance. Reads no spec
artifact.

Written because my subject accepted EVERY malformed shape I sent it: service-only
fields, a caller-asserted `basis`, an invented member -- all 200. The `call` Request's
`provenance` was carried through without being looked at, which is the accept-and-ignore
class again, and the third time today I found it in my own code after reporting it in
someone else's.

The rule is a THREE-WAY split, and the middle class is the one worth naming:

    a member Core does not define here          -> 400 invalid-parameter
    a SERVICE-ONLY provenance field             -> 400 invalid-parameter
      (`inception`, `committedAt`, `previousRevision`)
    a caller-asserted `basis` or channel-auth
      `authority` on a principal                -> 400 invalid-parameter

The service-only fields are not merely "undefined here" -- they are DEFINED in
`## Provenance` and service-supplied, so a caller sending one is asserting something
only the service may establish. Lumping them in with typos would be correct in outcome
and wrong in meaning: the obligation names them explicitly because that is the attack a
provenance record has to resist. `basis` is the same shape of rule one level down --
"`channel-authenticated` is service-assigned only".
"""

from jsonschema import FormatChecker

URI = FormatChecker(formats=["uri"])
ALLOWED = ("principals", "message", "metadata")
SERVICE_ONLY = ("inception", "committedAt", "previousRevision")
# `displayName?` BELONGS HERE and I left it out, so this module refused a legitimate
# caller-assertable field. The cause was a grep: I read the member list with
# `^\s+[a-z]+\??:`, which silently drops every camelCase member -- `displayName` here,
# and `committedAt` / `previousRevision` in `## Provenance`, where it nearly had me
# report my own correct output as emitting undeclared members.
#
# A PATTERN THAT SILENTLY UNDER-MATCHES IS WORSE THAN ONE THAT ERRORS: it returns a
# shorter list that looks complete, and every decision downstream inherits the omission
# without a hint that anything was missing. Same failure mode as the 83-vs-17 probe --
# confident output, quietly wrong.
PRINCIPAL_ALLOWED = ("id", "displayName", "roles")
# A caller may never assert HOW its identity was established, nor who established it.
PRINCIPAL_SERVICE_ONLY = ("basis", "authority")


class BadProvenance(Exception):
    def __init__(self, detail):
        super().__init__(detail)
        self.status, self.code, self.detail = 400, "invalid-parameter", detail


def validate_request(request):
    """Omission is valid. Explicit null is a supplied value."""
    if "provenance" in request:
        validate(request["provenance"])


def validate(prov):
    if not isinstance(prov, dict):
        raise BadProvenance("provenance: expected an object")

    service = [k for k in prov if k in SERVICE_ONLY]
    if service:
        raise BadProvenance(
            "provenance: %s %s service-supplied and never caller input — a caller "
            "cannot assert what only the service establishes"
            % (", ".join("`%s`" % k for k in sorted(service)),
               "is" if len(service) == 1 else "are"))
    unknown = [k for k in prov if k not in ALLOWED]
    if unknown:
        raise BadProvenance(
            "provenance: a caller supplies only `principals`, `message` and "
            "`metadata`; refused: %s"
            % ", ".join("`%s`" % k for k in sorted(unknown)))

    if "message" in prov and not isinstance(prov["message"], str):
        raise BadProvenance("provenance.message: expected a string")
    if "metadata" in prov and not isinstance(prov["metadata"], dict):
        raise BadProvenance("provenance.metadata: expected an object")

    principals = prov.get("principals", [])
    if not isinstance(principals, list):
        raise BadProvenance("provenance.principals: expected a list")
    for i, p in enumerate(principals):
        if not isinstance(p, dict):
            raise BadProvenance("provenance.principals[%d]: expected an object" % i)
        asserted = [k for k in p if k in PRINCIPAL_SERVICE_ONLY]
        if asserted:
            raise BadProvenance(
                "provenance.principals[%d]: %s service-assigned — "
                "`channel-authenticated` is the service's to establish, and a caller "
                "asserting it would be attesting its own authentication"
                % (i, ", ".join("`%s` is" % k for k in sorted(asserted))))
        extra = [k for k in p if k not in PRINCIPAL_ALLOWED]
        if extra:
            raise BadProvenance(
                "provenance.principals[%d]: a `CallerPrincipal` carries only `id`, "
                "`displayName` and `roles`; refused: %s"
                % (i, ", ".join("`%s`" % k for k in sorted(extra))))
        if "id" not in p:
            raise BadProvenance(
                "provenance.principals[%d]: `id` is REQUIRED — a principal with no "
                "identity attests nothing" % i)
        if not isinstance(p["id"], str) or not URI.conforms(p["id"], "uri"):
            raise BadProvenance("provenance.principals[%d].id: expected an absolute URI" % i)
        if "displayName" in p and not isinstance(p["displayName"], str):
            raise BadProvenance("provenance.principals[%d].displayName: expected a string" % i)
        roles = p.get("roles", [])
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
            raise BadProvenance("provenance.principals[%d].roles: expected a list of strings" % i)


def recorded(caller_prov, at):
    """Compose the STORED provenance from what the caller attested plus what the
    service establishes. "The service sets each principal's `basis` when it records the
    revision -- `writer-supplied` for a caller-attested principal."

    A service MUST NOT INVENT A PRINCIPAL to fill an absent role, so an absent
    `principals` stays absent rather than becoming a placeholder.
    """
    out = {"committedAt": at}
    if not isinstance(caller_prov, dict):
        return out
    if caller_prov.get("message") is not None:
        out["message"] = caller_prov["message"]
    if caller_prov.get("metadata") is not None:
        out["metadata"] = caller_prov["metadata"]
    principals = caller_prov.get("principals")
    if principals:
        out["principals"] = [
            dict(p, basis="writer-supplied") for p in principals]
    return out
