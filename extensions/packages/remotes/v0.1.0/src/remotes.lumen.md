# Remotes · proposed client package

**Proposed target 0.1.0 · Unreleased**

A personal registry answers which destinations and accounts this user has selected. The registry lives in personal client configuration by default. Selecting a service never reads or writes registry state at that service. An optional private registry provider may store configuration separately, for example in a dedicated PostgreSQL database. This requires explicit local setup and is independent of the target service and its storage. Registry bootstrap is independent of the currently selected remote. [CLI and language bindings](cli.md) define who calls each operation.

## Addresses and identities

Only a name is unique. The endpoint is a canonical base URI or a local launch specification. The optional scope is the exact logical identity advertised by BDP. A Beads v0 project pin is separate. Keep both distinct from the login.

```lumen!
type Protocol is "bdp" | "v0" | "workspace" | "dolt"

type Endpoint {
  uri: string,
  protocol: Protocol,
  scope?: string,
  projectId?: string,
  caFile?: string,
  allowPlaintext: bool
}

type LoginBinding {
  provider: string,
  account: string,
  label?: string
}

type Destination {
  endpoint: Endpoint,
  login?: LoginBinding
}

type Remote {
  name: string,
  destination: Destination
}
```

The account is an opaque nonsecret identifier supplied by [authn](../../../authn/v0.1.0/src/authn.lumen.md). A label is for display only. Login absence means no account selection. A saved selection survives logout so failure to find that credential cannot select a different identity. For a launch endpoint store only an approved command and nonsecret arguments.

## Defaults and directory connections

Use an absolute canonical directory root as a personal key. Directory selections can point to the current registration or own a complete unnamed destination. The user default can only name a registration. A local database remains a workspace concern.

```lumen!
type Selection is union {
  named { name: string }
  connected { destination: Destination }
}

type DirectoryDefault {
  directory: string,
  selection: Selection
}

type Registry {
  remotes: [Remote],
  userDefault?: string,
  directories: [DirectoryDefault]
}

type Snapshot {
  revision: string,
  registry: Registry
}

---bdp.path: remotes/snapshot
readonly operation snapshot() -> Snapshot
```

Read a consistent snapshot. The empty registry has empty arrays, no default and a revision. Names and directory keys are unique within their arrays. Match names exactly. Return names and directory keys in ascending UTF-8 byte order. Never return credential material, keychain values, environment values or a provider's private configuration.

## Edits

Each call applies one edit to the supplied snapshot revision. A registration and its optional default change commit together. The placement refers to the calling client's directory, never the provider's working directory.

```lumen!
type Placement is union {
  user {}
  directory { directory: string }
}

type Subject is union {
  named { name: string }
  connected { directory: string }
}

type Edit is union {
  add { remote: Remote, makeDefault?: Placement }
  remove { name: string, force: bool }
  choose { placement: Placement, name: string }
  clear { placement: Placement }
  connect { directory: string, endpoint: Endpoint, force: bool }
  disconnect { directory: string }
  bindLogin { subject: Subject, login: LoginBinding }
}

---bdp.path: remotes/apply
operation apply(revision: string, edit: Edit) -> Snapshot
```

Compare the opaque revision under the write lock. Stale writes fail with conflict and change nothing. A committed edit returns a fresh revision and the resulting snapshot. If delivery is uncertain, read back before any new write. Never re-run a login to resolve a registry conflict.

- **add** requires a fresh name and no supplied login. Validate the endpoint and any placement before writing. Never overwrite an existing registration.
- **remove** refuses a referenced default unless forced. Force clears every reference to that name in this registry atomically. Report affected directories. Never delete credentials or local stores.
- **choose** requires an existing name. Replace a named default at that placement. Refuse to overwrite an unnamed connection until explicitly disconnected.
- **clear** removes only a named default at that placement. Clearing an absent default succeeds. For a connection direct the user to bd connect --clear.
- **connect** stores an unnamed endpoint at the root. Refuse replacement of another target or a local workspace without explicit force. Preserve an existing login only for an unchanged target and pins. Never copy credentials to another URI. No local data moves.
- **disconnect** removes only the unnamed connection at that root. A named default requires remote default --clear. A removed selection reveals the underlying workspace or fallback.
- **bindLogin** updates only the designated registration or unnamed connection after a successful login. Reject missing subjects and stale revisions. Never change the default in this operation.

The client checks workspace conflicts before invoking apply and the registry enforces its own invariants independently. A named directory default is an explicit reversible override of a local workspace. It leaves its contents untouched. A missing or invalid selected endpoint is an error. Do not silently continue to the user default.

## Installation boundary

Bootstrap the registry implementation from a user-owned setting outside this registry. Validate the configured executable and package contract before use. A repository, service descriptor or reflected command cannot select it. A configured registry failure stops selection. Never silently switch to an empty local registry. Validate returned data as strictly as local input. A custom registry is trusted to select destinations, but cannot by itself grant executable trust or authorize credential use.

This draft specifies logical state. A compatibility adapter must still recognize existing workspace sidecars, redirects and managed profile restrictions. Existing sidecars are read as unnamed connections. Refuse ambiguous dual ownership until explicitly migrated. Do not write two competing defaults.
