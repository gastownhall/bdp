---
distribution: BDP extensions
status: draft
extern.cli.mount: /remote
---

# Remote · client package 0.1.0

The personal registry belongs to the calling client. Never dispatch these
operations to the selected service or allow its reflection to replace them.
The service may supply public discovery and identity evidence. Only the
client chooses trusted providers. See the [projected commands](../generated/cli.md)
and [client examples](cli.md). Provider operations belong to
[authn 0.1.0](../../../authn/v0.1.0/src/authn.lumen.md).

## Registrations

Names are nonempty, unique and case sensitive. Different names can identify
different accounts at the same URI. Never return secrets, private arguments
or credential sources. Match the canonical base including scheme, host,
effective port and full mount path. Reject userinfo, query, fragment and
ambiguous path separators. Preserve significant trailing slashes and path
case. A synthetic local transport authority is never a credential audience.

```lumen!
---: A personal registration as seen from the caller's current directory.
type Remote {
  ---: Exact registration name.
  name: string,
  ---: Public destination URI with any private launch details omitted.
  uri: string,
  ---: Verified protocol or known local adapter. Omit while unresolved.
  protocol?: "bdp" | "v0" | "workspace" | "dolt",
  ---: Logical BDP scope pin when known.
  scope?: string,
  ---: Independent Beads project pin when known.
  projectId?: string,
  ---: Selected authentication provider ID.
  provider?: string,
  ---: Display label only, never proof of identity.
  label?: string,
  ---: Whether this is the user's default.
  userDefault: bool,
  ---: Whether this directory connects to this name.
  directoryDefault: bool
}

---: A removed name and the references cleared with it.
type Removal {
  ---: Former registration name.
  name: string,
  ---: Whether the user default was cleared.
  userDefault: bool,
  ---: Affected directory roots.
  directories: [string]
}

---: The user fallback, independent of any directory connection.
type DefaultSelection {
  ---: Absent when there is no user fallback.
  name?: string
}

---: A sanitized failure. Never include credential material or issuer responses.
type RemoteError {
  ---: Stable reason for the failure.
  code: "invalid" | "duplicate" | "missing" | "referenced" | "conflict" | "untrusted" | "ambiguous" | "unsupported" | "unavailable" | "cancelled" | "rejected",
  ---: Public explanation and corrective action.
  message: string,
  ---: Affected directory references for a refused removal.
  directories?: [string],
  ---: Whether a refused removal would clear the user default.
  userDefault?: bool
}
```

## Add

Validate the name, URI and local trust constraints offline. Reject duplicates
even for the same destination. Never contact the service, activate a provider,
change the fallback or connect a directory during registration. Omit unresolved
protocol and unknown pins from add, list and show. Never infer them from an
alias, another registration at the same URL or a transport placeholder.

On first verified service use or login, establish the protocol and applicable
identity pins for this registration. Pin the v0 Beads project ID and the BDP
logical scope independently when applicable. A project pin alone cannot
establish BDP scope. Verify before accepting service data or binding a login.
Do not commit evidence from failed verification. A concurrent change to the
registration or prior selection must fail with conflict without overwriting it.

Subsequent use must verify the pins or require the service to enforce them
on the request. For example, a v0 request guarded by Bd-Project-Id can omit
another context lookup when the service rejects mismatches before acting.
On missing or changed required identity, including project_mismatch, stop,
preserve the prior pins and require explicit reconciliation. Never retry
unguarded, silently repin or fall back to another protocol or destination.

```lumen!
---: Register a destination offline without selecting it.
---extern.cli.name: "add"
---bdp.path: remote/add
operation add(
  ---: New case-sensitive name.
  ---extern.cli.positional: 0
  name: string,
  ---: Destination base URI or approved local transport URI.
  ---extern.cli.positional: 1
  uri: string
)
  ---: Offline registration or invalid, duplicate, conflict, untrusted or unavailable.
  -> Result<Remote, RemoteError>
```

## List

Return all names in ascending UTF-8 byte order, marking the user fallback and current named connection.
Return an empty array when there are none.

```lumen!
---: List personal registrations and mark the user fallback and directory connection offline.
---extern.cli.name: "list"
---bdp.path: remote/list
readonly operation list()
  ---: Registrations or unavailable.
  -> Result<[Remote], RemoteError>
```

## Show

Do not contact the endpoint or provider. An unknown name never selects a fallback.

```lumen!
---: Inspect one registration, its pins and account label offline.
---extern.cli.name: "show"
---bdp.path: remote/show
readonly operation show(
  ---: Exact registered name.
  ---extern.cli.positional: 0
  name: string
)
  ---: Registration or missing or unavailable.
  -> Result<Remote, RemoteError>
```

## Remove

Refuse removal of a referenced name unless forced. Return code `referenced`
with both `userDefault` (including false) and `directories` (including an empty
array). List only direct references to that name, as unique absolute directory
roots in ascending UTF-8 byte order. Never require parsing a diagnostic.
Force clears those references and removes the registration atomically.
Leave credentials and workspaces untouched.

```lumen!
---: Remove a registration without signing out.
---extern.cli.name: "remove"
---bdp.path: remote/remove
operation remove(
  ---: Exact registered name.
  ---extern.cli.positional: 0
  name: string,
  ---: Also clear the user fallback and directory connections pointing to this name.
  ---extern.cli.flag: force
  ---extern.cli.default: false
  force: bool = false
)
  ---: Cleared references or missing, referenced, conflict or unavailable.
  -> Result<Removal, RemoteError>
```

## Default

With neither name nor clear, inspect the user fallback even when connected
to another destination. With a name, select an existing registration. Clear
succeeds on absence. Reject a name combined with clear. This operation never
changes a directory connection or workspace. The fallback applies only when
no higher-priority selection or workspace applies. See the [client bindings](cli.md#directory-connections).

```lumen!
---: Inspect, select or clear the user fallback.
---extern.cli.name: "default"
---bdp.path: remote/default
operation default(
  ---: Existing name to select. Omit to inspect or clear.
  ---extern.cli.positional: 0
  name?: string,
  ---: Clear instead of inspecting. Excludes NAME.
  ---extern.cli.flag: clear
  ---extern.cli.default: false
  clear: bool = false
)
  ---: Resulting selection or invalid, missing, conflict or unavailable.
  -> Result<DefaultSelection, RemoteError>
```

## Providers

Enumerate trusted IDs offline without a name. For a name, local eligibility
for explicit bearer provisioning can be evaluated offline against the exact
resource and local policy. Identify that basis in the reason. Eligibility
does not establish service support, verified identity or issuer discovery.
For methods requiring public discovery, use anonymous metadata and exact
resource and issuer policy. If required discovery fails, report unavailable
instead of an empty match or a claim of compatibility. Never activate a
provider or read credentials during enumeration.

```lumen!
---: Public provider capabilities and selection evidence.
type Provider {
  ---: Unique trusted provider ID.
  id: string,
  ---: Public implementation kind without launch details.
  implementation: string,
  ---: Supported authn methods.
  methods: [Method],
  ---: Eligibility for the requested name, absent for an unfiltered listing.
  eligible?: bool,
  ---: Public selection reason.
  reason: string
}

---: Method vocabulary shared with authn 0.1.0.
type Method is "browser" | "device" | "provision" | "environment" | "machine"

---: List trusted providers, optionally filtered for one destination.
---extern.cli.name: "providers"
---bdp.path: remote/providers
readonly operation providers(
  ---: Name to check against local policy and any required public discovery.
  ---extern.cli.positional: 0
  name?: string
)
  ---: Public offers or missing, untrusted or unavailable.
  -> Result<[Provider], RemoteError>
```

## Qualified operands

These client bindings do not add operations to the remote mount. A command
declares which operands target resources and which values are references.
A personal name exists only in the client. A qualified target has the form
`//NAME/PATH` or `//NAME/PATH@REV`. Match the registration exactly. Split
at the first slash after NAME and keep all remaining path segments. Reject
empty names, empty segments, dot segments, a missing revision after `@`,
multiple delimiters and ambiguous encoded separators. An explicit literal
ID facility, if available, bypasses shorthand. Never guess which of two
syntaxes the caller intended. Support for the special unpinned selectors
`@current` and `@unpinned` is optional. Neither can satisfy a required pin.

```lumen!
---: Parsed client input, never transmitted as a record.
type ClientOperand {
  ---: Personal registration for a qualified target or reference.
  name?: string,
  ---: Resource path without the qualifier or revision suffix.
  id: string,
  ---: Exact requested revision, absent for a head request.
  rev?: string
}
```

Resolve qualified operands before consulting ambient selection. A fully
qualified read must succeed independently of a missing ambient default when
its explicit targets are available. Resolve relative operands at the selected
destination. Use the account and identity pins of each destination separately.
Never transmit the qualifier, reuse an account by URL or follow a redirect
to resolve a name. Preserve read order and duplicates. Report an unknown
name, an unsupported revision selector and a missing requested revision
distinctly. Never retry a missing revision at head. Check the returned ID
and any requested revision before accepting a read.

For update and delete, collect all target positions, including explicit
selectors and flags, before any write. Reject contradictory explicit targets,
different registrations even at one URL, cross-service writes, invalid
operands and unsupported revisions before effects. An ambient default cannot
override a qualified target. A revision in a reference value is independent
of a write guard. No cross-service atomicity is implied.

## Typed reference lowering

After CLI binding, interpret shorthand only in declared `ref<T>` or
ResourceRef positions, including positional, named and repeated inputs.
Apply it element by element to declared arrays or sets of references.
Preserve array order and apply declared set uniqueness. For a qualified
reference, lower to the base [ResourceRef](../../../../../specs/src/packages/model/values.lumen.md#resourceref)
with `scope` equal to the registration's canonical public HTTP(S) base URI
including its mount, `id` equal to the path and `rev` present only for a pin.
The advertised logical identity, alias, account and launch specification
are never the scope of this shorthand. Keep relative references local to
the operation with no scope. Reject nonpublic endpoints, unknown names,
conflicting pre-supplied components and qualified references in local-only
positions. Require a revision in pinned positions. Reject unsupported
reference shapes explicitly before dispatch. Do not recursively search
arbitrary JSON, rewrite strings, contact the referenced service, initiate
login or change the operation's destination because of a reference value.

## Target selection

Explicit names ignore ambient selection. Reject empty explicit lists and
names with all. Deduplicate in first occurrence order. All selects only
registered names in list order. With neither, resolve the ambient destination,
including an unnamed connection. Never bypass a local workspace to reach
the user default. Preflight every name and option before interaction.
For `--json`, a command or preflight failure returns an object with `error`
containing a RemoteError and no rows. A client may add envelope metadata
such as `schema_version`. Require a nonempty sanitized message and the exact
code. Use invalid for conflicting options, missing for an unknown name,
duplicate for an existing registration, conflict for stale selection or
concurrent changes (including removal during login), and cancelled for interruption. Do not collapse these
conditions into unavailable.

After preflight, login, logout and whoami return a JSON array with one row
per distinct target in selection order, even on partial failure. Omit name
only for an unnamed connection. Successful rows omit error. Failed rows
include a structured RemoteError in error. Continue after ordinary failures.
On cooperative cancellation preserve completed rows, cancel any pending flow,
and mark the interrupted and every unstarted row cancelled. Start no further
interaction. For unstarted logout rows return empty aliases and directories,
removed false and revocation notRequested. For cancelled whoami rows use
state unavailable. Never imply a transaction across targets. Return nonzero
for any command or row failure, zero for complete success.

## Login

Method flags are mutually exclusive. Provisioning and environment input require
one target and exclude all. Never accept a token value as an argument.
Select explicit provider, then prior selection, then sole compatible provider.
Fail closed on a missing or incompatible choice. For ambiguity report eligible
IDs and suggest an explicit choice. Prefer browser on interactive desktops,
device on headless terminals and machine only for an explicit or previously
selected workload provider. Never initiate human interaction unattended.

Verify authority, signatures and live offer before private input. Complete
pending flows through authn and cancel on interruption. Bind only on success
and only if destination, pins and previous selection still match. On conflict
return a conflict row. Preserve the previous login and any shared credentials.
Do not expose a candidate as selected or automatically repeat the login.

```lumen!
---: Outcome for one destination. On failure return only name and error.
type LoginResult {
  ---: Selected registration, if named.
  name?: string,
  ---: Chosen provider ID on success.
  provider?: string,
  ---: Public account label if available.
  label?: string,
  ---: Failure for this destination.
  error?: RemoteError
}

---: Sign in to selected destinations in order. Choose at most one method flag.
---extern.cli.name: "login"
---bdp.path: remote/login
operation login(
  ---: Registered names. Omit for ambient selection unless all is set.
  ---extern.cli.positional: 0
  names?: [string],
  ---: Select every registered name instead of positional names.
  ---extern.cli.flag: all
  ---extern.cli.default: false
  all: bool = false,
  ---: Choose a trusted provider by ID.
  ---extern.cli.flag: provider
  provider?: string,
  ---: Request browser authorization. Excludes device, with-token and token-env.
  ---extern.cli.flag: browser
  ---extern.cli.default: false
  browser: bool = false,
  ---: Request device authorization.
  ---extern.cli.flag: device
  ---extern.cli.default: false
  device: bool = false,
  ---: Read one token privately from stdin for a single destination. Excludes all.
  ---extern.cli.flag: with-token
  ---extern.cli.default: false
  withToken: bool = false,
  ---: Name one caller variable for a capable provider and a single destination. Excludes all.
  ---extern.cli.flag: token-env
  tokenEnv?: string
)
  ---: Ordered outcomes or invalid, missing, untrusted, unsupported, ambiguous or unavailable.
  -> Result<[LoginResult], RemoteError>
```

## Logout

Identify affected aliases and directory bindings before removal. Call authn
once per distinct provider, canonical resource and account. Preserve account
selection. An unbound name must never borrow another login at the same URL.
When no login is selected, report unavailable with removed false, empty
reference arrays and revocation notRequested. Report wider issuer effects separately. Failed or unsupported
requested revocation fails the command even if local removal succeeds.

```lumen!
---: Sign-out effects for one destination.
type LogoutResult {
  ---: Selected registration, if named.
  name?: string,
  ---: Names sharing this credential.
  aliases: [string],
  ---: Directory bindings sharing this credential.
  directories: [string],
  ---: Whether the credential is now absent locally.
  removed: bool,
  ---: Issuer outcome independent of local removal.
  revocation: "notRequested" | "revoked" | "unsupported" | "failed",
  ---: Failure for this destination.
  error?: RemoteError
}

---: Sign out without changing the selected account.
---extern.cli.name: "logout"
---bdp.path: remote/logout
operation logout(
  ---: Registered names. Omit for ambient selection unless all is set.
  ---extern.cli.positional: 0
  names?: [string],
  ---: Select every registered name instead of positional names.
  ---extern.cli.flag: all
  ---extern.cli.default: false
  all: bool = false,
  ---: Also request issuer revocation before local removal.
  ---extern.cli.flag: revoke
  ---extern.cli.default: false
  revoke: bool = false
)
  ---: Ordered effects or invalid, missing or unavailable.
  -> Result<[LogoutResult], RemoteError>
```

## Whoami

Report anonymous only with positive evidence, signed out for a known absent
credential, expired for confirmed expiry and unavailable with an error on
provider failure. Without reliable evidence report unknown. Never prompt.

```lumen!
---: Identity evidence for one destination.
type IdentityResult {
  ---: Selected registration, if named.
  name?: string,
  ---: Observed authentication state.
  state: "anonymous" | "signedOut" | "unknown" | "expired" | "identified" | "unavailable",
  ---: Verified issuer for an identified subject.
  issuer?: string,
  ---: Verified subject within that issuer.
  subject?: string,
  ---: RFC 3339 observation time for an identified subject.
  observedAt?: string,
  ---: Failure for this destination.
  error?: RemoteError
}

---: Check current identity without treating an account label as proof.
---extern.cli.name: "whoami"
---bdp.path: remote/whoami
readonly operation whoami(
  ---: Registered names. Omit for ambient selection unless all is set.
  ---extern.cli.positional: 0
  names?: [string],
  ---: Select every registered name instead of positional names.
  ---extern.cli.flag: all
  ---extern.cli.default: false
  all: bool = false
)
  ---: Ordered evidence or invalid, missing or unavailable.
  -> Result<[IdentityResult], RemoteError>
```
