---
type: nonnormative/guidance
status: active
---

# Authentication and authorization in BDP — guidance

The BDP spec is effectively silent on authentication, and uneven on authorization: it pins
down exactly what a caller must see when a resource is hidden from them, and says almost
nothing else. BDP has no business specifying authn/authz protocols or mechanisms, but we do
need to ensure it is possible to have an interoperable ecosystem built on common
authentication techniques.

Citations here are to the generated Core reference under [`../generated/`](../generated/),
which `specs/README.md` names as the thing to cite; they were checked against Core at
`0a8d3e02` (specRevision `68af8b46`). The settled guidance in this document is extracted
from the design note [`docs/design/authentication.md`](../../docs/design/authentication.md),
which carries the open questions and the proposed `core.lumen` prose that this document
deliberately does not.

## Status of this document

The document itself is non-normative. Its findings fall into three categories:

- **In force** — a rule that already binds, with the place it comes from. Either Core says
  it, or an RFC that the HTTP binding sits on says it. These are restatements, and if one
  of them disagrees with its source, the source wins and this file is wrong.
- **Proposed** — prose drafted for `core.lumen` that is *not yet in force*. It binds nobody
  until it lands there. Core has a single writer; this document cannot shortcut that.
- **Recommended** — advice for people building or deploying a service. No conformance
  consequence, now or later.

Core specifies the *consequences* of authentication carefully. It does not specify a
*mechanism*, and that is mostly correct: a protocol that dictates one authentication scheme
ages badly, and deployments differ. But a client that meets a service requiring
authentication currently has no way to learn that fact, and no scheme it can count on. This
document is about that gap and nothing wider.

## 1. What Core specifies today

### 1.1 The authorization view

This is the part Core specifies well, and it is the part with security consequences.

**In force** ([core.lumen `get`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#get), and store guarantee 13): a resource outside the caller's
authorization view is reported *exactly* as a missing one, by every operation that resolves
an existing resource — `get`, `list`, `revisions`, `pull`, `patch`, `delete`. Identical
status, on every operation and every stream. A service never reveals that a hidden resource
exists, "including through an error only a hidden resource could cause."

Identity-asserting writes follow their own rule. `create` at an occupied identity faults
`identity-taken` (409) whether the occupant is visible or hidden — the same status either
way, so the fault discloses nothing.

The guarantee is about *silence*, not severity. A hidden resource and an absent one are
indistinguishable to the caller on purpose.

### 1.2 Identity and provenance

**In force** ([core.lumen `CallerPrincipal`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#callerprincipal), [core.lumen `CallerProvenance`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#callerprovenance)): a caller may
attest who took part in a change, and the service records it. What the caller may *not* do
is assert how that identity was established. `basis` and the channel-authenticated
`authority` are service-assigned and absent from the caller's input shape; sending one is
refused `400` (`invalid-parameter`).

So provenance is a record of what was claimed, not evidence of who called. Two phrases in
Core carry this, and both are worth keeping in mind when designing an authorization layer:

- `IdentityBasis` distinguishes `writer-supplied` (the writer asserted it, the service did
  not verify it) from `channel-authenticated` (the service established it itself), with
  `unknown` for an unrecorded basis. It is an **open union** — a reader must tolerate an
  arm it does not recognise, so a new basis is not a breaking change.
- *"A role grants no permission."* A principal's roles describe participation. They are not
  an access-control list, and a service must not read them as one.

### 1.3 The codes and statuses that exist

**In force** ([core.lumen `ProblemCode`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#problemcode), Appendix D.8): `unauthenticated` and `forbidden`
are both in Core's closed set of problem codes, each with a stable problem-type URI. Their
statuses are `401` and `403`.

Both are **cross-cutting**. Appendix D.8 states them once and declares them in no
operation's `problem` set, because any operation may answer either. The reasoning is sound,
and it has a consequence worth stating plainly: Core's conformance surface is keyed on
`(operation, status)`, so a status declared in no operation is a status nothing tests. The
`401` and `403` rows are prose, checked by no case.

Appendix D.8 also settles a question that would otherwise recur: a scope with **no**
authentication model emits neither `401` nor `403`, and that is conformant, not deficient.

### 1.4 What Core does not specify

Five gaps, in rough order of how much they cost:

1. **No mechanism.** No scheme, no header, no token format. Nothing says how a caller
   presents a credential.
2. **No discovery.** `/sys/capabilities` advertises capabilities; the served OpenAPI
   document describes the operations. Neither says whether the service authenticates, or
   how. A client finds out by being refused.
3. **No challenge obligation.** Appendix D.8 currently says `WWW-Authenticate` *may* name
   the scheme. Section 2.1 explains why that line is wrong.
4. **No visibility boundary on `403`.** Appendix D.8 describes `403` as "an authenticated
   principal not permitted the operation on the target," with no mention of the
   authorization view. Section 2.4 explains why that matters.
5. **Nothing exercises any of it.** The conformance subject authenticates nobody, so no
   case in the suite presents a credential, is refused, or distinguishes a hidden resource
   from an absent one across two principals.

## 2. Guidance for a service that authenticates

### 2.1 Answer a `401` with a challenge

**In force — and not ours to relax.** RFC 9110 §15.5.2: *"The server generating a 401
response MUST send a WWW-Authenticate header field."* Every HTTP `401` already owes a
challenge.

Appendix D.8's "`WWW-Authenticate` MAY name the scheme" is therefore not a policy choice
BDP made. It is permission BDP has no standing to give. A service that follows Core's
`MAY` and omits the header is violating HTTP, and the specification told it that was fine.

**Proposed:** restate this as a `MUST` in Appendix D.8. The draft prose is carried in the
design note ([`docs/design/authentication.md`](../../docs/design/authentication.md)), for the
Core editor to land or reject. Landing it removes a contradiction; it adds no obligation that
did not already exist.

The practical cost of the current text is specific. Because nothing else advertises
authentication (§1.4, gap 2), the challenge is the *only* place a scheme can be learned. A
challenge-less `401` tells a client that some credential is wanted and gives it no way to
find out which kind.

### 2.2 Accept `Bearer` as the baseline scheme

**Proposed (`SHOULD`):** a service that authenticates should accept the `Bearer` scheme
(RFC 6750).

A scope whose only scheme is interactive, or specific to one deployment, cannot be reached
by a general-purpose client at all — whatever its challenge says. One widely implemented
scheme is what makes a generic client possible.

This is a `SHOULD` and not a `MUST` deliberately. A `MUST` would generalise from the implementations this project happens to hold, and would make a service
authenticating by mutual TLS or signed requests non-conformant for a reason about client
convenience rather than about the protocol. What that leaves open — the cross-org
reachability question — is taken up in the design note
([`docs/design/authentication.md`](../../docs/design/authentication.md)).

#### 2.2.1 The Bearer scheme, concretely

**Recommended.** A scope's authentication is a fixed property of its deployment, not a per-request
negotiation: a scope is either `unauthenticated` or it requires a bearer token, and it does not
vary that by caller, operation or target. A client therefore learns the mode once and can treat it
as stable for the lifetime of the deployment.

Where a scope requires a bearer token:

- The credential travels in `Authorization: Bearer <token>`, per RFC 6750 §2.1. The token is an
  RFC 6750 `b64token` — `1*( ALPHA / DIGIT / "-" / "." / "_" / "~" / "+" / "/" ) *"="` — so it is
  safe in a header without further encoding.
- A minted token carries **at least 128 bits of entropy from a cryptographically secure
  generator**. State the floor in bits rather than characters: a character count conflates the
  encoding with the entropy it carries, and a length rule is satisfied by a predictable string of
  the right length. 256 bits, base64url-encoded, is a comfortable and common choice.
- Verification compares in constant time and does not vary with the length of the presented value,
  so neither a match prefix nor a length is recoverable by timing.
- A scope holds no credential it could replay. Whatever the scope keeps, presenting the stored
  form to the scope does not authenticate — so a reader of the store at rest gains nothing it can
  use as a caller. (The mechanism is a deployment choice and is deliberately not specified here.)

**The gate runs before dispatch.** Authentication is checked before the request is routed to an
operation, so a failure means the operation never ran and no `Outcome` exists. This is the same
position Core already gives it: `call`'s dispatch rule lists `unauthorized` among the PRE-dispatch
failures that fault as a `Problem` with no `Outcome` ([core.lumen `call`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#call)). A scope that
authenticated *after* routing would have to describe a half-executed operation, which Core has no
shape for.

**A failure answers `401` with `code: unauthenticated` and `WWW-Authenticate: Bearer`** — one
status, one Problem code, one challenge, for every reason the credential was unacceptable
(absent, malformed, unknown, expired, revoked). Distinguishing those to the caller tells an
unauthenticated party which of its guesses was closer.

**A cross-origin browser client cannot read that challenge by default.** `WWW-Authenticate` is
not CORS-safelisted, so a scope that expects clients to learn the scheme from the challenge
rather than advertising it must list `WWW-Authenticate` in `Access-Control-Expose-Headers`, or a
browser client learns only that it was refused. The Problem body carries the `code` but never the
scheme, so the body is not a substitute here. For such a scope the exposure is not an
optimisation — it is the only path by which the scheme is discoverable at all.

**Two carriers, and the preflight is NOT behind the gate.** "Before dispatch" means before BDP
routing, not before everything the scope answers. A CORS preflight is not a BDP operation, carries
no credentials by construction, and must be answered ahead of the authentication gate — a scope
that puts the gate in front of it refuses every cross-origin browser client unconditionally, and
the refusal is unreadable to the script that provoked it. An implementer following "pre-dispatch"
literally will get this wrong; it is called out here because the two rules read as though they
conflict and do not.

### 2.3 Keep `401` a single code

**Recommended.** A missing credential, a malformed one, an unrecognised one and one in a
scheme the service does not accept are all `unauthenticated`. Do not split them, and do not
let `detail` echo what was presented.

Telling a caller *which* way its credential was wrong is an oracle. An attacker learns
whether a token exists, whether it parsed, and whether a scheme is accepted, one request at
a time. The distinction is useful to the operator, so put it in the service's own log,
where it is not an answer to the person asking.

### 2.4 Divide `403` from "missing" on visibility

**In force** ([core.lumen `get`](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/generated/core.md#get)): the authorization view already decides this. A target
outside the caller's view is reported as a missing one.

**Proposed:** say so where `403` is defined, because today the two rules sit in different
parts of the specification and the `403` row reads as though severity decided it.

The boundary is **visibility**, not how severe the refusal is:

- The caller **cannot see** the target → the missing-resource answer. `404`, or `410` where
  the identity is erased.
- The caller **can see** the target but is not permitted the operation on it → `403`.

RFC 9110 §15.5.4 permits the substitution: *"An origin server that wishes to 'hide' the
current existence of a forbidden target resource MAY instead respond with a status code of
404 (Not Found)."* Core's authorization view makes that optional behaviour **obligatory**.
This is a narrowing of HTTP, not a departure from it.

A service that cannot tell the two cases apart owes the caller the missing-resource answer.
The more precise refusal is the right one only once naming the target discloses nothing. An
answer that is merely imprecise costs a retry. One that discloses cannot be withdrawn.

### 2.5 Treat a credential as replayable

**Recommended.** A bearer token is a bearer credential: whoever sees it can present it.
Send one only over a confidential channel.

Concretely, refuse to send a credential over plain HTTP to anything but a loopback host,
and make the refusal a refusal rather than a warning. If an operator needs the exception —
a reverse proxy terminating TLS in front of the service is the usual reason — require them
to say so explicitly, per target, rather than inferring consent from a missing flag.

The evidence for this one is a single implementation: the open-source beads client refuses
exactly this combination, after an earlier version only warned about it. That is one
data point, not a survey, which is why this is advice and not a proposed rule.

### 2.6 State the deployment posture out loud

**Recommended.** A service reachable beyond loopback should require authentication. One
that does not should *say so* — a startup declaration an operator can read, not the absence
of a flag.

This is what makes Appendix D.8's "a scope with no authentication model is conformant, not
deficient" safe to rely on. The statement is true. What it does not say is when no
authentication is a reasonable way to deploy, and silence there is easy to misread as
approval.

## 3. Guidance for a client

**Recommended.**

1. Have somewhere to put a credential before you need one. A client with no credential slot
   cannot talk to an authenticating service at all, however well that service behaves.
2. Read the challenge on a `401` and report the scheme it names. "Authentication required"
   is a far worse message than "this service wants a scheme I cannot present." But if you are a
   browser client on another origin, expect not to see that challenge: `WWW-Authenticate` is not
   a CORS-safelisted response header, so unless the service lists it in
   `Access-Control-Expose-Headers` your script sees a bare `401` with no scheme. The Problem body
   still carries `code: unauthenticated`, so classify from the body and treat the scheme as
   unavailable rather than absent.
3. Do not infer anything from `404` about whether a resource exists. Under Core's
   authorization view, "absent" and "hidden from you" are the same answer by design.
4. Do not treat provenance as proof of identity. A `writer-supplied` basis means the service
   recorded a claim and did not check it.

## Open questions and proposed Core changes

This guidance states only what is settled. The questions it does not resolve — the cross-org
reachability choice (whether the baseline scheme stays a `SHOULD`, becomes a `MUST`, or is
backed by discovery or a second conformance class), how a client learns the scheme before it
is refused, and whether a readable `/sys/capabilities` survives authentication being required
— and the proposed `core.lumen` changes (the Appendix D.8 `WWW-Authenticate` `MUST` of §2.1
and the `403` visibility boundary of §2.4) are carried in the design note
[`docs/design/authentication.md`](../../docs/design/authentication.md), not here.

