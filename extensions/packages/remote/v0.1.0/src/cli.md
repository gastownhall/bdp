# Remote management and authentication · client design review

**Proposed target 0.1.0 · Unreleased**

Informative design for bd and bdp. See the [generated command appendix](../generated/cli.md)
for the [remote](remote.lumen.md) package and its
[credential helper binding](remote.lumen.md#credential-helpers).

## Choose a personal account

```sh
bd remote providers
bd remote providers work
bd remote login work --provider company
bd remote whoami work
bd remote logout work
```

Here company is a trusted local ID with an executable and a configured
account for the exact work endpoint. No command accepts an executable
from the destination. A get-only helper can supply a credential without
performing interactive sign-in. Report that distinction on login and
distinguish local sign-out from revocation on logout. A subject is a
provider report. Never treat it as a service-verified identity.

Explicit ID takes precedence over prior selection, then the sole compatible
choice. For ambiguity list eligible IDs. Never substitute for an unavailable
selection. Method flags apply only when supported. Only explicit login can
prompt. Enumeration reports public eligibility without starting helpers.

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

Context, workspace initialization and qualified operands stay outside this package. `bd -R NAME list` addresses the data service. Use the selected account for that exact endpoint.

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

Follow the [helper cache and resource rules](remote.lumen.md#credential-helpers).
Keep account configuration distinct for separate identities, even at one URL.
To share work’s active account, explicitly select its helper and account
for office. The client verifies access with get alone. If that session needs
interaction, inspect the affected aliases before running `bd remote logout work`
and signing in again. Repeating logout reports unavailable.

For whoami report anonymous only with evidence of anonymous access. Report signed out for a known missing credential, expired for confirmed expiry and unavailable for provider failure. If no reliable evidence exists report unknown.

For logout enumerate affected aliases and directory bindings before removal. For example, signing out work also signs out office if they share the same key. A second account at the same URL and the same email at another URL are unaffected by local removal. Issuer revocation can have wider effects. Display that separately. Never silently switch credentials after logout.

If the subject, endpoint, pins or prior binding changed during login, report a conflict row and require explicit reconciliation. Do not automatically delete a potentially shared credential. For multi-target operations keep completed results, report each target in order, mark interrupted and remaining rows cancelled without further interaction and return nonzero for any failed target. See [JSON failures and row ordering](remote.lumen.md#target-selection). Never imply a cross-service transaction.
