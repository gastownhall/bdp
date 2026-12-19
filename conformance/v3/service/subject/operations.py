"""Intrinsic operations for `call`, and the Outcome model.

THE DISPATCH RULE IS THE WHOLE POINT OF THIS MODULE. Read from the prose:

  A PRE-dispatch failure (unresolvable `operation`, malformed `request`, unauthorized,
  idempotency-key mismatch) faults as a `Problem` with NO `Outcome`: the operation never
  ran and nothing is recorded. A POST-dispatch failure rides the `Outcome`
  (`Result.failure` -> 409; `fault { problem }` -> the Problem's status; `canceled`).
  So a bare `Problem` means the call COULD NOT RUN; a `Problem` inside `Outcome.fault`
  means the operation RAN AND FAULTED.

So THE SAME PROBLEM DOCUMENT IN TWO POSITIONS MEANS TWO DIFFERENT THINGS, and a
post-dispatch `fault` carries "the Problem's status" -- which may be the SAME status a
pre-dispatch failure would answer. A suite that compares status codes alone cannot tell
them apart: the discriminator is WHETHER AN OUTCOME IS PRESENT, not the status.

An INTRINSIC operation is addressed by its well-known ELEMENT PATH (`issue/claim`), and
the client does NOT materialize an Operation bead first -- so these are declared here
rather than created over the wire.
"""
import itertools

_calls = itertools.count(1)


def call_id():
    return "call-%04d" % next(_calls)


def succeeds(args):
    return {"kind": "success", "value": {"echoed": args}}


def refuses(args):
    """The operation's OWN "no" -- a DECLARED failure, not a fault. 409."""
    return {"kind": "failure", "error": {"reason": "the operation declined"}}


def faults(args):
    """POST-dispatch fault: the operation RAN and faulted. Rides the Outcome, and
    answers THE PROBLEM'S STATUS -- here deliberately 400, the same status a
    pre-dispatch malformed request would answer, so the two are only distinguishable
    by the Outcome's presence."""
    return {"kind": "fault",
            "problem": {"type": "tag:bdp.dev,2026:problem/invalid-parameter",
                        "title": "Invalid parameter",
                        "status": 400,
                        "code": "invalid-parameter",
                        "retry": "after-state-change",
                        "detail": "the operation ran and faulted"}}


def mints(args):
    return {"kind": "success", "value": {"created": True}}


# Keyed by ELEMENT PATH, which carries a slash -- the reason `call`'s route needs
# path-from-root addressing and the fence taken at the LAST `/-/`.
INTRINSIC = {
    "demo/echo":   {"run": succeeds, "creates": False},
    "demo/refuse": {"run": refuses,  "creates": False},
    "demo/explode": {"run": faults,  "creates": False},
    "demo/mint":   {"run": mints,    "creates": True},
}

OUTCOME_KINDS = ("success", "failure", "fault", "canceled")


def reply(outcome, cause, metadata=None):
    """`## Reply` requires `outcome`, `cause` and `callId`; `transaction` and
    `metadata` are optional. Flat -- no context wrapper."""
    out = {"outcome": outcome, "cause": cause, "callId": call_id()}
    if metadata is not None:
        out["metadata"] = metadata
    return out


def status_for(outcome, creates):
    """Sync statuses: 200, 201 when the Operation `creates`, 409 on a DECLARED failure,
    and the Problem's own status on a `fault`."""
    kind = outcome.get("kind")
    if kind == "failure":
        return 409
    if kind == "fault":
        return outcome["problem"]["status"]
    if kind == "canceled":
        return 200
    return 201 if creates else 200
