---
type: nonnormative/design-note
status: draft
---

# Design Note: BDP Authentication and authorization

The BDP spec is effectively silent on authentication, and uneven on authorization: it pins
down exactly what a caller must see when a resource is hidden from them, and says almost
nothing else. BDP has no business specifying authn/authz protocols or mechanisms, but we do
need to ensure it is possible to have an interoperable ecosystem built on common
authentication techniques.

This document is based on a scrub of Core at `eb47128b`, the tip of `main`. For every
passage cited here that tree is identical to `bdp-core-0.2.3-rc3.1`: the two differ in
`unpinned`, the `pull`/`push` action fence, `patch`, `import` and two appendix tables, none
of which this document relies on. So the findings hold at the tag and at the tip alike.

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

**Proposed:** restate this as a `MUST` in Appendix D.8. The draft prose is in the pull
request that carries this file. Landing it removes a contradiction; it adds no obligation
that did not already exist.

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
convenience rather than about the protocol. What that leaves open is §4.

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
   is a far worse message than "this service wants a scheme I cannot present."
3. Do not infer anything from `404` about whether a resource exists. Under Core's
   authorization view, "absent" and "hidden from you" are the same answer by design.
4. Do not treat provenance as proof of identity. A `writer-supplied` basis means the service
   recorded a claim and did not check it.

## 4. Open issue — reach when the baseline scheme is a `SHOULD`

> **Open** — not decided. Stated as context, alternatives and tradeoffs. **The recommendation is deliberately left
out**: the decision belongs to this project's maintainers, and a recommendation here would put a
thumb on it.

### Context

§2.2 recommends `Bearer` as a `SHOULD`, and that wording is settled. What it leaves
unresolved is a reachability question it did not claim to answer.

Under a `SHOULD`, a service may accept only a scheme that no general-purpose client can
present, and be fully conformant to Core. Conformance and reachability come apart. A client
is owed a legible refusal — it will learn the scheme from the challenge in §2.1 — but
legibility is not access. It will still fail.

This is not hypothetical. It is the shape of the failure that prompted this document: a
reference client met a service that required authentication and could not proceed. The
mechanism gap was only half of it. The other half is client-side, and outside this file:
the reference client has nowhere to put a credential at all, so §2.1 and §2.2 together
would not have saved it.

### Alternatives

1. **Leave it.** `Bearer` stays a `SHOULD`. Core declines to make
   reachability-by-a-generic-client a conformance condition, and the mandatory challenge is
   the whole of the remedy.
2. **Make `Bearer` a `MUST`** for any service that authenticates. This reverses the choice
   in §2.2, so it needs a reason that choice did not weigh.
3. **Keep the `SHOULD`, add discovery.** Require a service that authenticates to publish
   the schemes it accepts somewhere a client can read *before* it is refused — the served
   OpenAPI document, `/sys/capabilities`, or both. A client could then tell it cannot speak
   to a service without making a doomed request.
4. **Name a second conformance class.** Core conformance stays as it is; a service may
   additionally claim something like *openly reachable*, which requires a scheme a
   general-purpose client can present. Reachability becomes a claim a deployment makes
   rather than a floor every deployment meets.

### Tradeoffs

**1 (leave it)** costs nothing and changes nothing. The cost is borne by whoever writes a
general-purpose client: it will meet conformant services it cannot use, and the project has
no standing to call that a defect. It also leaves this document's §4 as the permanent answer
to "why did my client fail?"

**2 (`MUST`)** is the only option that makes a generic client *always* work. It is also the
one that generalises a floor from the implementations we hold, which is the objection that
choice turned on. The payer is a service authenticating by mutual TLS or signed requests:
it becomes non-conformant without changing anything about its behaviour, for a reason about
our client. Reversing a settled choice costs credibility if the grounds have not
changed.

**3 (discovery)** converts a failure into a precondition, which is strictly better for a
client, and it does it without constraining what any service accepts. Its costs are real
though: it is a wire-visible change rather than prose, so it needs a carrier and a
projection decision, and it collides with two unsettled questions in §5. It also has a
bootstrap problem — a client must read the discovery document to learn the scheme, so that
document has to be readable without the credential it describes.

**4 (second class)** keeps Core's floor honest and makes reachability something a deployment
can be held to by name. The cost is a second conformance axis: more to specify, more to
test, and a claim that means nothing until something checks it. Core has one conformance
keying today, and splitting it is not a small act.

Each of 2, 3 and 4 raises the question of what *checks* the outcome. None of 1–4 is
testable against the current conformance subject, which authenticates nobody (§1.4, gap 5).

## 5. Also open

> **Open** — three smaller questions, none decided. Each belongs to someone.

- **Does the mandatory floor stay readable without a credential?** Appendix D.3 puts `get`,
  `GET /` and "a readable `/sys/capabilities`" in the mandatory floor. It does not say
  whether *readable* survives authentication being required. A service behind an
  authenticating edge has to answer this to be conformant, and alternative 3 above depends
  on the answer. **A scope question, for the protocol owner.**
- **May a deployment's served OpenAPI document carry security schemes?** Appendix D.8 calls
  `/bdp/openapi` the static contract, which reads as "the same for every deployment." If it
  is static, it cannot describe a deployment's authentication, and discovery needs another
  carrier. **A wire-projection question, for the Core editor.**
- **Should the cross-cutting statuses get a declared home?** `401`, `403` and `429` are
  declared in no operation, so nothing projects or tests them. Response headers *are*
  projected today, so a challenge could be modelled — there is simply no declared `401`
  response to attach it to. **A wire-projection question, for the Core editor.**

## 6. Proposed prose

Two changes to `core.lumen` are drafted in the pull request that carries this file: the
`WWW-Authenticate` `MUST` for the Appendix D.8 `401` row (§2.1), and the visibility
boundary for `403` (§2.4). Both also add the `/// id:` anchors those two rows lack, so that
either can be cited.

Neither is checkable by the conformance gate as it stands, and for the same reason: both
govern statuses that are declared in no operation, and the only subject available
authenticates nobody. They are prose that reviewers must read, not rules the gate will
hold. That is worth saying out loud rather than letting the wire-neutral exemption read as
coverage.
