# Remote CLI appendix

Generated from the draft package. Use either `bd` or `bdp`.
Brackets mark optional arguments. Output formatting and help are client options.
See [selection and failure rules](../src/remote.lumen.md#target-selection).

## remote add

Register a destination and optionally make it the default.

```text
bd remote add NAME URI [--default user|directory]
bdp remote add NAME URI [--default user|directory]
```

- `NAME` — New case-sensitive name.
- `URI` — Destination base URI or approved local transport URI.
- `--default user|directory` — Select user or directory. Omit to leave defaults unchanged.

Returns `Remote`. New registration or invalid, duplicate, conflict, untrusted or unavailable.

## remote list

List personal registrations and mark defaults offline.

```text
bd remote list
bdp remote list
```

Returns `[Remote]`. Registrations or unavailable.

## remote show

Inspect one registration, its pins and account label offline.

```text
bd remote show NAME
bdp remote show NAME
```

- `NAME` — Exact registered name.

Returns `Remote`. Registration or missing or unavailable.

## remote remove

Remove a registration without signing out.

```text
bd remote remove NAME [--force]
bdp remote remove NAME [--force]
```

- `NAME` — Exact registered name.
- `--force` — Also clear every default pointing to this name. Default is `false`.

Returns `Removal`. Cleared references or missing, referenced, conflict or unavailable.

## remote default

Inspect, select or clear one named default.

```text
bd remote default [NAME] [--clear] [--for user|directory]
bdp remote default [NAME] [--clear] [--for user|directory]
```

- `NAME` — Existing name to select. Omit to inspect or clear.
- `--clear` — Clear instead of inspecting. Excludes NAME. Default is `false`.
- `--for user|directory` — Address user or directory default. Default is `"user"`.

Returns `DefaultSelection`. Resulting selection or invalid, missing, conflict or unavailable.

## remote providers

List trusted providers, optionally filtered for one destination.

```text
bd remote providers [NAME]
bdp remote providers [NAME]
```

- `NAME` — Registered name to check against public discovery.

Returns `[Provider]`. Public offers or missing, untrusted or unavailable.

## remote login

Sign in to selected destinations in order. Choose at most one method flag.

```text
bd remote login [NAME...] [--all] [--provider ID] [--browser] [--device] [--with-token] [--token-env VARIABLE]
bdp remote login [NAME...] [--all] [--provider ID] [--browser] [--device] [--with-token] [--token-env VARIABLE]
```

- `NAME...` — Registered names. Omit for ambient selection unless all is set.
- `--all` — Select every registered name instead of positional names. Default is `false`.
- `--provider ID` — Choose a trusted provider by ID.
- `--browser` — Request browser authorization. Excludes device, with-token and token-env. Default is `false`.
- `--device` — Request device authorization. Default is `false`.
- `--with-token` — Read one token privately from stdin for a single destination. Excludes all. Default is `false`.
- `--token-env VARIABLE` — Name one caller variable for a capable provider and a single destination. Excludes all.

Returns `[LoginResult]`. Ordered outcomes or invalid, missing, untrusted, unsupported, ambiguous or unavailable.

## remote logout

Sign out without changing the selected account.

```text
bd remote logout [NAME...] [--all] [--revoke]
bdp remote logout [NAME...] [--all] [--revoke]
```

- `NAME...` — Registered names. Omit for ambient selection unless all is set.
- `--all` — Select every registered name instead of positional names. Default is `false`.
- `--revoke` — Also request issuer revocation before local removal. Default is `false`.

Returns `[LogoutResult]`. Ordered effects or invalid, missing or unavailable.

## remote whoami

Check current identity without treating an account label as proof.

```text
bd remote whoami [NAME...] [--all]
bdp remote whoami [NAME...] [--all]
```

- `NAME...` — Registered names. Omit for ambient selection unless all is set.
- `--all` — Select every registered name instead of positional names. Default is `false`.

Returns `[IdentityResult]`. Ordered evidence or invalid, missing or unavailable.
