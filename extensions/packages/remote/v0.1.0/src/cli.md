# Remote management and authentication · client design review

**Proposed target 0.1.0 · Unreleased**

Informative design for bd and bdp. See the [generated command appendix](../generated/cli.md)
for the [remote](remote.lumen.md) package and [authn](../../../authn/v0.1.0/src/authn.lumen.md)
for private provider calls. These examples do not describe installed commands.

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

- Bare providers reads the local catalog offline. With NAME, explain local eligibility for explicit bearer provisioning separately from anonymous discovery for methods that need it. A local match cannot verify remote support. Never load a credential or start a provider for enumeration. Report unavailable discovery separately from an empty match. JSON rows expose id, implementation, methods, eligibility and selection reason. Omit executable arguments and secret values.
- Enumerate approved installation manifests. Rust has no built-in provider implementations. Each entry supplies a unique ID, implementation (trusted launch descriptor, or linked in Go only), supported methods, approved resources and issuers, expected package authority and compatible version. Reserve any Go built-in IDs. Reject duplicate entries. Trust an external program separately from its manifest. Never accept provider registrations from a repository, environment supplied by a workspace, discovery document or ordinary remote registration.
- The client chooses trusted providers independently of destination selection. An unavailable registry need not prevent offline provider enumeration. Check executable trust, arguments, package authority, revision and interface independently. Match exact canonical resources and issuer identifiers.

### Selection for each login

1. Resolve all names before prompting. Check the current binding, destination and pins. With no arguments resolve the ambient destination, including an unnamed connection. With --all enumerate registered names only. Never interpret a bare local workspace as permission to log into the user default.
2. Determine the requested method. Browser and device request their respective flows. With-token reads a single private token from stdin. Token-env names a caller variable for a capable Go built-in only. Rust refuses it rather than inheriting the parent environment. Restrict either credential input to one resolved destination and reject --all before reading a value. With no flag prefer browser on an interactive desktop, device on a headless terminal, or machine for an explicitly chosen workload provider. Never guess a token source or initiate human login in unattended mode.
3. For interactive issuer selection use anonymous discovery and applicable protected-resource metadata. Check the exact resource and trusted issuer. Metadata can narrow compatible methods, never authorize a new executable. For an explicitly provisioned bearer, allow a trusted exact target without OAuth metadata. A failed trust or pin check always stops the request.
4. Choose explicit ID first, then the saved provider of this registration, then the sole compatible trusted provider. Restrict by resource, method and issuer policy. A saved or explicitly requested ID that is absent, incompatible or fails to start is an error. Changing a saved provider requires an explicit ID. Without a saved choice, an ambiguous match prints the candidates and a usable command such as `bd remote login work --provider company --device`. No match suggests `bd remote providers work`. A machine identity requires an explicit or saved selection. A service that permits anonymous reads need not be logged into.
5. Activate only the selected provider. Verify its package authority, version and signatures, call describe and check the live offer. Abort on disagreement. Start login only after preflight. Persist the chosen ID and account on complete, never on selection, failure or cancellation. Changing providers rebinds one name and leaves the previous stored credential untouched.

## Commands and dispatch

Both binaries use the verbs below. Substitute bdp for bd and BDP_REMOTE for BD_REMOTE. Unsupported product-specific selectors fail explicitly. Display only sanitized output. Use the client help option for the projected argument descriptions. Output options such as `--json` belong to the client.

### Directory connections

`bd remote add work https://beads.example.com/tasks` registers a name offline without selecting it. Unresolved protocol and pins are omitted until first verified use or login.
The following client commands sit outside the `remote` mount.

- `bd connect NAME` selects a registered destination for this directory. For example, `bd connect work` uses the registration and its identity pins.
- `bd connect URL` selects an unnamed destination here. For example, `bd connect https://beads.example.com/tasks` leaves registrations unchanged.
- `bd disconnect` removes this directory’s connection in either form. It leaves the workspace, registrations and user fallback intact. The underlying selection becomes visible again.

Check workspace conflicts and require `--force` for replacement. Use `bd context` to explain the active selection.
A refused removal lists references before the user decides whether to retry with `--force`.

### User fallback

`bd remote default work` selects the fallback when no directory connection, workspace or higher-priority selector applies. Inspect it with `bd remote default` and clear it with `bd remote default --clear`. Neither action changes a directory connection.

### Request dispatch

Context, workspace initialization and qualified operands stay outside this package. `bd -R NAME list` addresses the data service. Authenticated requests use authn/authorize per transmission and optionally authn/feedback. Login uses authn/describe, authn/login and pending authn/continueLogin or authn/cancelLogin. Logout uses authn/logout and whoami uses authn/identity when offered.

Init and native database creation stay in the product. Init participates through workspace discovery. It never needs to create a registry entry. Applicable protocol and trust options belong to the client. Accept bdp or v0 overrides only for HTTP endpoints. Preserve Beads project pins separately from BDP scope identity. Require explicit rebinding on missing or changed previously recorded identity. Never forward a credential merely because identities match.

Reserve management verbs including providers against ambiguous projected routes. Reject -R on management verbs. Names are positional. Ignore ambient selection for explicit names. Reject names combined with --all. Login, logout and whoami use ambient selection only with neither. Select explicit -R or an explicit workspace selector first, then caller BD_REMOTE, workspace environment, directory selection or workspace, then user default. Conflicting explicit selectors fail. Walk directory ancestors within workspace boundaries. An explicit directory connection at the same root wins over its workspace. Never bypass a closer workspace for a parent connection. Qualified operands resolve independently. Only relative operands require implicit selection.

### Qualified resources and references

`bd show //work/docs-42 //office/docs-42` reads two destinations in order.
`bd show //work/docs-42 docs-43` uses ambient selection only for docs-43.
`bd update //work/docs-42 --title Revised` targets work. A conflicting
explicit selector fails before the write. Use a qualified delete only
when the client offers that operation. Unsupported revision selection must
fail without reading or mutating the current revision.

If work names `https://example.invalid/team`, a declared reference value
`//work/folder/doc@r7` becomes
`{"scope":"https://example.invalid/team","id":"folder/doc","rev":"r7"}`.
The same text in a title stays literal. See the [binding rules](remote.lumen.md#qualified-operands).

### Multiple targets and failures

Run interactive steps serially in argument order. Deduplicate repeated names. Use name order for --all. Preflight all names and method constraints before interaction. Two unbound names at the same endpoint may represent different people. Do not combine their logins based on URL. Each distinct resource needs its own presentation even with a shared issuer session.

After binding, share by provider ID, canonical resource and provider account handle. Include scheme, host, effective port and full mount path in the resource key. Normalize host case and default port, retain path case and significant trailing slashes, reject userinfo, fragments, queries and ambiguous encoded path separators. Never use a synthetic transport hostname as an audience. A direct local extension has no implicit HTTP credential. Native SQL and workspace credentials stay with their existing adapters until separately supported.

For whoami report anonymous only with evidence of anonymous access. Report signed out for a known missing credential, expired for confirmed expiry and unavailable for provider failure. If no reliable evidence exists report unknown.

For logout enumerate affected aliases and directory bindings before removal. For example, signing out work also signs out office if they share the same key. A second account at the same URL and the same email at another URL are unaffected by local removal. Issuer revocation can have wider effects. Display that separately. Never silently switch credentials after logout.

If the subject, endpoint, pins or prior binding changed during login, report a conflict row and require explicit reconciliation. Do not automatically delete a potentially shared credential. For multi-target operations keep completed results, report each target in order, mark interrupted and remaining rows cancelled without further interaction and return nonzero for any failed target. See [JSON failures and row ordering](remote.lumen.md#target-selection). Never imply a cross-service transaction.

## Go and Rust adapters

The Lumen declarations own the records. The Go representation uses pointers for optional values, slices for lists and closed tagged variants for unions. Rust uses Option, Vec and enums. Inputs with defaults are filled before invocation. Go context cancellation and Rust future cancellation must release resources and cancel a pending login when possible. The [callable catalog](../generated/callables.json) gives the client operations. These signatures illustrate the separate provider adapters. Optional operations may be absent in the offer and return unsupported locally.

```go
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

Exercise `pipe:` and private stdio implementations, plus linked Go implementations with concurrent edits, offline inspection, concurrent rebindings and forced removal. Run each provider fixture from both clients. Include two issuers on one host, two names sharing credentials, a second account, ambiguous selection, missing configured provider, cancellation, nonce correlation and a rejected write with no unsafe replay. Verify private sentinels cannot enter ordinary output, logs, generic Calls or replay storage. Until those gates pass, these are proposed interfaces only.
