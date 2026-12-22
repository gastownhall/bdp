# Authentication providers · proposed client package

**Proposed target 0.1.0 · Unreleased**

One trusted provider instance per local provider ID. The client chooses trusted providers independently of the target service. This package authenticates a caller to a protected resource. It does not grant permission to operate on the resource. See [selection and CLI bindings](../../../remote/v0.1.0/src/cli.md).

## What a provider offers

The client enumerates locally installed providers by trusted local policy. Each ID names exactly one installation. Only after selection does the client activate it and check its offer against that policy. A provider may narrow its offer for a particular resource. It cannot expand its trust beyond local policy.

```lumen!
type Method is "browser" | "device" | "provision" | "environment" | "machine"

type Offer {
  methods: [Method],
  canIdentify: bool,
  canRevoke: bool,
  acceptsNonce: bool
}

---: Report public methods and capabilities for a protected resource.
---bdp.path: authn/describe
readonly operation describe(resource: string) -> Offer
```

Describe returns public facts without reading a stored login, contacting an issuer or starting interaction. Require describe and authorize. A provider offering managed logins also implements login and logout. A pending response requires continueLogin and cancelLogin. Identify and nonce support require identity and feedback respectively. Reject incompatible operation signatures before sharing private input.

## Private child profile

The optional 0.1.0 child profile fixes the following interoperability subset.
A client accepts only an explicitly trusted installation with an exact ID,
executable, arguments, dependencies, methods, resources and issuer policy.
Validate installation identity and integrity at each launch. Neither service
discovery, a registration nor a workspace may supply a program. Launch directly
without a shell or ambient credentials. A changed or failed installation
requires explicit reconciliation. Never switch providers implicitly.

Use HTTP/2 prior knowledge over a dedicated connected stream. In the Unix
pipe binding pass the child endpoint number in `BDP_USP_FD` and close the
parent copy after launch. In the stdio binding reserve child stdin and stdout
for HTTP/2 frames. Use the [local channel authorities](../../../../local-transports/v0.1.0/src/transports.lumen.md#channel-contract)
only for framing. Bound every exchange and response size. Close and reap the
child on success, refusal, interruption, timeout and malformed input.

Discover the protected service using its own protocol, following its
capabilities link where applicable. Discover the child independently on its local
connection. Its profile version comes from the required operation rows
with `packageAuthority` equal to `{"id":"authn","rev":"0.1.0"}`.
The child profile requires no service root descriptor. Neither the service
protocol version nor the extension manifest's `bdpTarget` selects or
overrides the child revision. A child discovery failure must not trigger
a service protocol change or a retry against the protected service.

Two children implementing the same authn operations can use different
discovery profiles. A child using C0 root discovery starts with `GET /`
and follows the advertised link to `GET /-/capabilities` at the mount.
The private profile defined here starts directly at `GET /sys/capabilities`.
Select the profile explicitly before discovery. Do not probe the other
sequence on failure or infer a profile from the package revision.

Before private input, GET `/sys/capabilities` and require operations and
unkeyed Call support. GET `/-/operations` on the same stream connection.
For this profile require exactly one matching row per entry in the
[generated inventory](../generated/child-inventory.json). Compare by
`id.id`, independent of row order. Compare `body.packageAuthority` and
`body.signature` exactly. Parameter order matters and a trailing question
mark denotes an omissible argument. The authority pair is a local compatibility
marker checked against trusted installation policy. It cannot establish trust
or substitute for a published Model authority. The base package also declares
feedback. Require its matching signature before accepting nonce support.

POST `/sys/packages/authn/OPERATION/-/call` with JSON
`{"arguments":{...}}` and named arguments. Omit absent optionals and
use the declared defaults. Represent a union by an object with a `kind`
discriminator and the arm's fields alongside it. Only an HTTP 200 JSON
response with `outcome.kind` equal to `success` and a matching typed
`outcome.value` succeeds. Treat failure and fault as refusals. Reject
malformed responses, wrong tags, incompatible offers and channel changes
without exposing raw input or falling back. Call describe first and verify
the installed method list and capabilities for this resource.

## Consent and cancellation

Selecting a provider is separate from granting consent. Only explicit
login can start an interactive flow. Check the issuer, resource and method
before presenting an instruction through a private user channel. Never
accept a provider-supplied command. Silence, expiry, denial or unavailable
interaction cannot authorize a grant. A machine grant requires a separately
authorized workload identity. Keep pending and continuation calls on the
same provider session. On interruption cancel a pending flow once when the
channel is usable, stop polling and discard late completions. Report
cancellation distinctly from denial and transport failure. A failed grant
or failed binding must preserve every prior account selection. A new
account remains independent even at the same resource.

## Destination and private values

```lumen!
type Target {
  resource: string,
  account: string
}

type Secret is string
```

The resource is the canonical protected base URI including its mount path. The account is an opaque stable handle scoped by provider and resource. The provider maps it to issuer, tenant and subject when available. Never key by email, alias or advertised scope alone. For opaque provisioned tokens assign independent handles unless the provider can establish the same account. Never derive a public handle from a secret.

Secret is a nominal string. Syntax alone offers no protection. Require private handling of the entire invocation when its signature can carry a Secret, including nested arguments, results and errors. Reject before dispatch on an unsupported path. A child transport binding must use a dedicated private child channel over `pipe:` or `stdio:` under [local transports 0.1.0](../../../../local-transports/v0.1.0/src/transports.lumen.md#channel-contract). Reserve the channel for the selected provider. Keep diagnostics and inherited streams free of private values. Never let the child consume the caller’s token input directly. Never use a network or attached UDS binding for these Calls. The final HTTPS request to the intended resource is a separate operation.

Private Calls must bypass generic CLI rendering, body logging, telemetry payloads, synchronization, persisted results and generic replay caches. Do not store private data in idempotency records. Until a runtime enforces these properties and compatible retry semantics, exercise this contract with synthetic secrets only. Use one channel. A provider never exports a signing key or refresh credential.

## Establish a login

The client chooses a trusted provider and method. The provider validates the resource against its own policy and validates the chosen issuer before use. Only explicit login initiates user interaction. A new alias starts an independent selection even when the URL matches another alias. A provider may offer saved identities during interactive selection.

```lumen!
type LoginInput is union {
  browser {}
  device {}
  provision { token: Secret }
  environment { variable: string }
  machine {}
}

type LoginStep is union {
  complete { account: string, label?: string }
  pending {
    flow: Secret,
    verificationUri: Secret,
    userCode?: Secret,
    retryAfterSeconds: integer,
    expiresAt: string
  }
}

---: Start a login and report completion or a pending challenge.
---bdp.path: authn/login
operation login(
  resource: string,
  input: LoginInput,
  issuer?: string,
  previousAccount?: string
) -> LoginStep

---: Advance one pending login within the same session.
---bdp.path: authn/continueLogin
operation continueLogin(flow: Secret) -> LoginStep

type Receipt {
  accepted: bool
}

---: Cancel a pending login.
---bdp.path: authn/cancelLogin
operation cancelLogin(flow: Secret) -> Receipt
```

Previous account is a hint only for the same provider and resource. Never silently sign out another account. A complete result means the provider retained its credential or source and returned a nonsecret handle. It does not assert that a particular operation is permitted. A pending flow belongs to this instance and session. Present instructions only to the interactive user, poll no sooner than the specified positive interval and stop at the RFC 3339 expiry. Cancel on interruption when possible. Expire abandoned flows. Never write a pending handle to the registry. Do not automatically repeat an uncertain login.

Reference behaviors

- **bearer** supports provisioning from one private stdin value or a named caller environment source. Never pass the parent environment wholesale to a child. Reject environment mode unless a private caller binding is available.
- **oauth** supports browser authorization code with PKCE and device authorization. The provider owns callback, polling, token acquisition and renewal. Bind issuer selection to trusted policy and verified resource metadata.
- **machine** obtains an application credential from a trusted workload identity. Never prompt, borrow human credentials or fall back to a human session.

Isolate credentials by provider, resource and account. Missing, locked and unavailable are distinct failures. Never silently downgrade to plaintext. Serialize renewal per target. Keep provider bootstrap credentials independent and reject cycles.

## Authorize one transmission

```lumen!
type Rejection is union {
  invalidToken { attempt: string }
  useNonce { attempt: string, nonce: Secret }
}

type Presentation is union {
  bearer { token: Secret }
  dpop { token: Secret, proof: Secret }
}

type Authorization {
  attempt: string,
  presentation: Presentation,
  expiresAt?: string
}

---: Issue a presentation for one transmission.
---bdp.path: authn/authorize
operation authorize(
  target: Target,
  method: string,
  proofUri: string,
  rejection?: Rejection
) -> Authorization

---: Correlate a nonce with one authorization attempt.
---bdp.path: authn/feedback
operation feedback(attempt: string, nonce: Secret) -> Receipt
```

Pass the final HTTP method and destination URI without query or fragment. Both parties check the approved origin and mount boundary. No cookies, raw headers or body cross this interface. Correlate attempts within the provider session and target. Return an opaque unique attempt ID and optional RFC 3339 expiry. Never prompt here. Missing credentials or an expired session that cannot be renewed fail closed.

The transport constructs only the approved Authorization and optional DPoP fields. Reject malformed header values. Send the presentation only to its approved destination. Re-evaluate any redirect before issuing new credentials. Use a fresh proof for every transmission. A successful response may supply a nonce through feedback. A rejected transmission may supply a typed rejection on the next authorize. The client alone decides replay safety and allows at most one credential-related retry. Never automatically replay an ambiguous mutation.

## Identity and logout

```lumen!
type Identity is union {
  signedOut {}
  unknown {}
  identified {
    issuer: string,
    subject: string,
    observedAt: string,
    label?: string
  }
}

---: Report verified identity evidence when available.
---bdp.path: authn/identity
readonly operation identity(target: Target) -> Identity

type Revocation is "notRequested" | "revoked" | "unsupported" | "failed"

type LogoutResult {
  removed: bool,
  revocation: Revocation
}

---: Remove a credential and report requested issuer revocation separately.
---bdp.path: authn/logout
operation logout(target: Target, revoke: bool = false) -> LogoutResult
```

Identity reports evidence with its timestamp. Return signedOut for a known absent credential. Return unknown when the credential has no demonstrable subject. Never treat a local label or actor as proof. Logout forgets the selected credential or environment reference without editing the caller's environment. If requested, attempt issuer revocation before local removal. Report unsupported or failed revocation separately even when removal succeeds. An already absent credential counts as locally removed. Never revoke an unrelated issuer session as a substitute.

Report unavailable credential access, interaction required, unsupported method, rejected credential, cancellation and provider failure as distinct sanitized faults. Never include an issuer response body, token, nonce or login URL in a diagnostic. Precise wire fault registration and private Call replay rules remain package integration work.
