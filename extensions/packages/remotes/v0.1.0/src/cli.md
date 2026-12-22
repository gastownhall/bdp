# Remote management and authentication · client design review

**Proposed target 0.1.0 · Unreleased**

Proposed interfaces for bd in Go and bdp in Rust. The two packages are [remotes](remotes.lumen.md) for private configuration and [authn](../../../authn/v0.1.0/src/authn.lumen.md) for provider operations. The Rust client uses personal configuration for its registry by default. It invokes authentication providers and optional custom registries as trusted external programs through `pipe:` or private stdio. Go may also implement them in process. No public BDP service has to implement either one. This document does not describe installed commands.

## Discover and choose a provider

```text
$ bd remote providers
ID         IMPLEMENTATION   METHODS
bearer     pipe              provision
oauth      pipe              browser, device
machine    pipe              machine
company    pipe              browser, device

$ bd remote providers work
ID         METHODS           SELECTION
oauth      browser, device   eligible
company    browser, device   eligible

$ bd remote login work --provider company --device
$ bd remote whoami work
$ bd remote show work
```

Illustrative output assumes all four are registered and work matches two trusted OAuth providers. Only provider IDs are entered by users. Method flags choose how a provider authenticates.

```text
bd remote providers [NAME] [--json]
bd remote login [NAME...] [--all] [--provider ID]
                [--browser | --device | --with-token | --token-env VARIABLE]
bd remote logout [NAME...] [--all] [--revoke]
bd remote whoami [NAME...] [--all]
```

- Bare providers reads the local catalog offline. With NAME, resolve that registration and consult public discovery for compatible methods. Never load a credential or start a provider for enumeration. Report unavailable discovery separately from an empty match. JSON rows expose id, implementation, methods, eligibility and selection reason. Omit executable arguments and secret values.
- Enumerate approved installation manifests. Rust has no built-in provider implementations. A user can additionally install a reviewed manifest in personal configuration. Each entry supplies a unique ID, implementation (trusted launch descriptor, or linked in Go only), supported methods, approved resources and issuers, expected package authority and compatible version. Reserve any Go built-in IDs. Duplicate entries fail configuration validation. Trust an external program separately from its manifest. Never accept provider registrations from a repository, environment supplied by a workspace, discovery document or ordinary remote registration.
- The host owns this catalog and the bootstrap choice of registry. It is intentionally available even if the registry is down. A registry implementation cannot install providers. A `pipe:` registry is selected by a trusted local setting before any destination lookup. No remote gets to override either package through reflection.

### Local bootstrap example

Illustrative personal configuration for both native clients. The example identifiers stand for locally vetted installations. Package pins are checked against a separately trusted installation record, never learned from the target. Rust reports a missing configured registry with setup guidance. It never falls back to an in-process provider.

```yaml
registry:
  implementation: pipe
  endpoint: "pipe:/opt/example/bin/settings serve"
  installation: personal-settings
providers:
  - id: company
    implementation: pipe
    endpoint: "pipe:/opt/example/bin/company-auth serve"
    installation: company-auth
    resources: ["https://beads.example.com/tasks"]
    issuers: ["https://login.example.com"]
    methods: [browser, device]
```

The installation record binds the approved executable and arguments to the package authority, revision and compatible interface. Changing any of them requires renewed trust. Resource entries are exact canonical bases. Issuers are exact identifiers. Do not infer trust from a common hostname. Never put tokens or private keys in this file.

### Selection for each login

1. Resolve all names before prompting. Snapshot the current binding, destination and pins. With no arguments resolve the ambient destination, including an unnamed connection. With --all enumerate registered names only. Never interpret a bare local workspace as permission to log into the user default.
2. Determine the requested method. Browser and device request their respective flows. With-token reads a single private token from stdin. Token-env names a caller variable for a capable Go built-in only. Rust refuses it rather than inheriting the parent environment. Restrict either credential input to one resolved destination and reject --all before reading a value. With no flag prefer browser on an interactive desktop, device on a headless terminal, or machine for an explicitly chosen workload provider. Never guess a token source or initiate human login in unattended mode.
3. For interactive issuer selection use anonymous discovery and applicable protected-resource metadata. Check the exact resource and trusted issuer. Metadata can narrow compatible methods, never authorize a new executable. For an explicitly provisioned bearer, allow a trusted exact target without OAuth metadata. A failed trust or pin check always stops the request.
4. Choose explicit ID first, then the saved provider of this registration, then the sole compatible trusted provider. Restrict by resource, method and issuer policy. A saved or explicitly requested ID that is absent, incompatible or fails to start is an error. Changing a saved provider requires an explicit ID. Without a saved choice, an ambiguous match prints the candidates and a usable command such as `bd remote login work --provider company --device`. No match suggests `bd remote providers work`. A machine identity requires an explicit or saved selection. A service that permits anonymous reads need not be logged into.
5. Activate only the selected provider. Verify its package authority, version and signatures, call describe and check the live offer. Abort on disagreement. Start login only after preflight. Persist the chosen ID and account on complete, never on selection, failure or cancellation. Changing providers rebinds one name and leaves the previous stored credential untouched.

## Commands and dispatch

Both binaries use the verbs below. Substitute bdp for bd and BDP_REMOTE for BD_REMOTE. Unsupported product-specific selectors fail explicitly. Each registry edit below means snapshot followed by apply with the observed revision. Interpret optional flags before constructing the edit. All display commands use sanitized output.

| Invocation | Host action | Package operations |
|---|---|---|
| bd remote add NAME URI [--default user\|directory] | Validate URI, discover protocol and pin if available, apply trust policy | remotes/apply add with optional makeDefault |
| bd remote list | Mark user and current directory defaults | remotes/snapshot |
| bd remote show NAME | Show endpoint, pins, provider and saved account label offline | remotes/snapshot |
| bd remote remove NAME [--force] | Report references before forced removal | remotes/apply remove |
| bd remote default [--for user\|directory] | Inspect that placement, default user | remotes/snapshot |
| bd remote default NAME [--for user\|directory] | Select an existing name | remotes/apply choose |
| bd remote default --clear [--for user\|directory] | Clear the named default | remotes/apply clear |
| bd connect URI [--force] | Inspect local workspace, discover and pin an unnamed target | remotes/apply connect |
| bd connect --clear | Restore underlying directory selection | remotes/apply disconnect |
| bd context, bd -R NAME context | Resolve locally and explain the winner alongside existing workspace diagnostics | remotes/snapshot |
| bd remote providers [NAME] | Enumerate catalog, optionally filter by public service metadata | remotes/snapshot only for NAME |
| bd remote login [NAME...] | Resolve and choose per destination | remotes/snapshot, authn/describe, authn/login, zero or more authn/continueLogin, remotes/apply bindLogin on completion. On interruption use authn/cancelLogin if pending |
| bd remote logout [NAME...] | Group shared credentials and report affected aliases | remotes/snapshot, authn/logout once per distinct credential. Keep bindings |
| bd remote whoami [NAME...] | Distinguish anonymous, signed out, unknown, expired, identified and unavailable | remotes/snapshot, authn/identity when offered. A label alone cannot establish identity |
| bd -R NAME list, bd show //NAME/ID | Resolve each target independently and invoke the selected service | remotes/snapshot, authn/authorize per authenticated transmission, optional authn/feedback |

Init and native database creation stay in the product. Init participates through workspace discovery. It never needs to create a registry entry. Connect and add retain applicable protocol and trust flags. Accept bdp or v0 overrides only for HTTP endpoints. Preserve Beads project pins separately from BDP scope identity. Require explicit rebinding on missing or changed previously recorded identity. Never forward a credential merely because identities match.

Reserve management verbs including providers against ambiguous projected routes. Reject -R on management verbs. Names are positional. Ignore ambient selection for explicit names. Reject names combined with --all. Login, logout and whoami use ambient selection only with neither. Select explicit -R or an explicit workspace selector first, then caller BD_REMOTE, workspace environment, directory selection or workspace, then user default. Conflicting explicit selectors fail. Walk directory ancestors within workspace boundaries. An explicit directory default at the same root wins over its workspace. Never bypass a closer workspace for a parent default. Qualified operands resolve independently. Only relative operands require implicit selection.

### Multiple targets and failures

Run interactive steps serially in argument order. Deduplicate repeated names. Use name order for --all. Preflight all names and method constraints before interaction. Two unbound names at the same endpoint may represent different people. Do not combine their logins based on URL. Each distinct resource needs its own presentation even with a shared issuer session.

After binding, share by provider ID, canonical resource and provider account handle. Include scheme, host, effective port and full mount path in the resource key. Normalize host case and default port, retain path case and significant trailing slashes, reject userinfo, fragments, queries and ambiguous encoded path separators. Never use a synthetic transport hostname as an audience. A direct local extension has no implicit HTTP credential. Native SQL and workspace credentials stay with their existing adapters until separately supported.

For whoami report anonymous only with evidence of anonymous access. Report signed out for a known missing credential, expired for confirmed expiry and unavailable for provider failure. If no reliable evidence exists report unknown.

For logout enumerate affected aliases and directory bindings before removal. For example, signing out work also signs out office if they share the same key. A second account at the same URL and the same email at another URL are unaffected by local removal. Issuer revocation can have wider effects. Display that separately. Never silently switch credentials after logout.

On a registry conflict after login, reread and retry only the binding write if the subject, endpoint, pins and prior binding are unchanged. Otherwise report the saved but unbound account and require explicit reconciliation. Do not automatically delete a potentially shared credential. For multi-target operations keep completed results, report each target in order, stop on cancellation and return nonzero for any failed target. Never imply a cross-service transaction.

## Go and Rust adapters

The Lumen declarations own the records. The Go representation uses pointers for optional values, slices for lists and closed tagged variants for unions. Rust uses Option, Vec and enums. Inputs with defaults are filled before invocation. Go context cancellation and Rust future cancellation must release resources and cancel a pending login when possible. These signatures illustrate the complete adapters. Optional operations may be absent in the offer and return unsupported locally.

```go
type RegistryClient interface {
    Snapshot(ctx context.Context) (Snapshot, error)
    Apply(ctx context.Context, revision string, edit Edit) (Snapshot, error)
}

type AuthProvider interface {
    Describe(ctx context.Context, resource string) (Offer, error)
    Login(ctx context.Context, resource string, input LoginInput, issuer, previousAccount *string) (LoginStep, error)
    ContinueLogin(ctx context.Context, flow Secret) (LoginStep, error)
    CancelLogin(ctx context.Context, flow Secret) (Receipt, error)
    Authorize(ctx context.Context, target Target, method, proofUri string, rejection *Rejection) (Authorization, error)
    Feedback(ctx context.Context, attempt string, nonce Secret) (Receipt, error)
    Identity(ctx context.Context, target Target) (Identity, error)
    Logout(ctx context.Context, target Target, revoke bool) (LogoutResult, error)
}
```

```rust
trait RegistryClient {
    async fn snapshot(&self) -> Result<Snapshot, Fault>;
    async fn apply(&self, revision: String, edit: Edit) -> Result<Snapshot, Fault>;
}

trait AuthProvider {
    async fn describe(&self, resource: String) -> Result<Offer, Fault>;
    async fn login(&self, resource: String, input: LoginInput, issuer: Option<String>,
                   previous_account: Option<String>) -> Result<LoginStep, Fault>;
    async fn continue_login(&self, flow: Secret) -> Result<LoginStep, Fault>;
    async fn cancel_login(&self, flow: Secret) -> Result<Receipt, Fault>;
    async fn authorize(&self, target: Target, method: String, proof_uri: String,
                       rejection: Option<Rejection>) -> Result<Authorization, Fault>;
    async fn feedback(&self, attempt: String, nonce: Secret) -> Result<Receipt, Fault>;
    async fn identity(&self, target: Target) -> Result<Identity, Fault>;
    async fn logout(&self, target: Target, revoke: bool) -> Result<LogoutResult, Fault>;
}
```

Go exports the operation name. Rust uses snake case. Both preserve Lumen parameter names in named wire arguments. The `pipe:` adapter uses the selected provider's BdpScope and the installed operation at sys/packages/PACKAGE/OPERATION, never the data service's command tree. A Go built-in can use these values directly. Rust traits describe transport adapters only. Keep each Rust provider in a separate executable-only crate outside the client dependency graph.

[Julian’s existing Go CredentialProvider](https://github.com/gastownhall/beads/blob/d021f43ba033056bf87a02768f85747f418f96b8/internal/httpclient/wire/credential.go#L22-L49) remains usable for bearer requests through ProvidedCredential. Its Authorize mutates the HTTP request. The adapter extracts the typed inputs and applies only approved presentation headers. Refresh can request one safe retry. The parameterless Refresh cannot correlate concurrent attempts or successful nonce updates. Add a per-transmission hook to the HTTP client before enabling request-bound proofs. Never store the last request globally.

## Review gates

Exercise `pipe:` and private stdio implementations, plus linked Go implementations with concurrent edits, offline inspection, stale revisions and forced removal. Run each provider fixture from both clients. Include two issuers on one host, two names sharing credentials, a second account, ambiguous selection, missing configured provider, cancellation, nonce correlation and a rejected write with no unsafe replay. Verify private sentinels cannot enter ordinary output, logs, generic Calls or replay storage. Until those gates pass, these are proposed interfaces only.
