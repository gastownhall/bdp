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
---: Which default to address.
type Placement is "user" | "directory"

---: A personal registration as seen from the caller's current directory.
type Remote {
  ---: Exact registration name.
  name: string,
  ---: Public destination URI with any private launch details omitted.
  uri: string,
  ---: Selected service protocol or local adapter.
  protocol: "bdp" | "v0" | "workspace" | "dolt",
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
  ---: Whether this is the named default here.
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

---: The named selection at one placement, if any.
type DefaultSelection {
  ---: Placement inspected or changed.
  placement: Placement,
  ---: Absent when there is no named default.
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

Validate the name, destination, trust and placement before changing anything.
Discover protocol and pin available identity. Require explicit reconciliation
of changed pins. Reject duplicates even for the same destination. Registration
and optional default take effect together.

```lumen!
---: Register a destination and optionally make it the default.
---extern.cli.name: "add"
---bdp.path: remote/add
operation add(
  ---: New case-sensitive name.
  ---extern.cli.positional: 0
  name: string,
  ---: Destination base URI or approved local transport URI.
  ---extern.cli.positional: 1
  uri: string,
  ---: Select user or directory. Omit to leave defaults unchanged.
  ---extern.cli.flag: default
  makeDefault?: Placement
)
  ---: New registration or invalid, duplicate, conflict, untrusted or unavailable.
  -> Result<Remote, RemoteError>
```

## List

Return all names in ascending UTF-8 byte order, including both default markers.
Return an empty array when there are none.

```lumen!
---: List personal registrations and mark defaults offline.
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

Report every default reference on refusal. Force clears those references and
removes the registration atomically. Leave credentials and workspaces untouched.

```lumen!
---: Remove a registration without signing out.
---extern.cli.name: "remove"
---bdp.path: remote/remove
operation remove(
  ---: Exact registered name.
  ---extern.cli.positional: 0
  name: string,
  ---: Also clear every default pointing to this name.
  ---extern.cli.flag: force
  ---extern.cli.default: false
  force: bool = false
)
  ---: Cleared references or missing, referenced, conflict or unavailable.
  -> Result<Removal, RemoteError>
```

## Default

With neither name nor clear, inspect only the requested placement. With a
name select an existing registration. Clear succeeds on absence. Reject a
name combined with clear. Directory means the caller's current root. Never
replace or clear an unnamed connection. Report conflict and direct the user
to disconnect first. A named override leaves the workspace intact.

```lumen!
---: Inspect, select or clear one named default.
---extern.cli.name: "default"
---bdp.path: remote/default
operation default(
  ---: Existing name to select. Omit to inspect or clear.
  ---extern.cli.positional: 0
  name?: string,
  ---: Clear instead of inspecting. Excludes NAME.
  ---extern.cli.flag: clear
  ---extern.cli.default: false
  clear: bool = false,
  ---: Address user or directory default.
  ---extern.cli.flag: for
  ---extern.cli.default: "user"
  placement: Placement = "user"
)
  ---: Resulting selection or invalid, missing, conflict or unavailable.
  -> Result<DefaultSelection, RemoteError>
```

## Providers

Enumerate trusted IDs offline without a name. For a name filter by public
discovery and exact resource and issuer policy. Distinguish discovery failure
from an empty match. Never activate a provider or read credentials here.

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
  ---: Registered name to check against public discovery.
  ---extern.cli.positional: 0
  name?: string
)
  ---: Public offers or missing, untrusted or unavailable.
  -> Result<[Provider], RemoteError>
```

## Target selection

Explicit names ignore ambient selection. Reject empty explicit lists and
names with all. Deduplicate in first occurrence order. All selects only
registered names in list order. With neither, resolve the ambient destination,
including an unnamed connection. Never bypass a local workspace to reach
the user default. Preflight every name and option before interaction.
Return a top-level error for preflight failure. Otherwise report one result
per target in order. Omit name only for an unnamed connection. Stop on
cancellation, mark remaining rows cancelled and preserve completed results.
Any failed row fails the command. Never imply a transaction across targets.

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
report an unbound login without retrying login or deleting credentials.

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
selection. Report wider issuer effects separately. Failed or unsupported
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
