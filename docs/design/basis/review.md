# Basis review guide

The [Core draft](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/docs/design/basis/core-package.lumen.md) explores one way to move writes
behind Call. The [inventory](migration.md) maps published behavior to the
draft and records existing evidence. Neither document changes the published
protocol. Run `node docs/design/basis/check.cjs` from the repository root
with the repository dependencies installed for the structural checks.

## Decisions in dependency order

1. **What does every implementation ship?** Recommend one required Core
   vocabulary and separately discoverable execution support. Decide whether
   a read-only service without Call must expose Core descriptors. Keep
   credentials and caller permissions separate from installation support.
2. **Who owns each CLI verb?** Preserve the staged plural contracts at
   existing addresses. Share a single-target implementation on the server.
   Decide whether single-target writers need independent public addresses.
   Reflect effective owner and scope default type, including inheritance,
   local binding, overrides and an absent default. Check
   [#579](https://github.com/gastownhall/bdp/issues/579) before fallback.
3. **What protects a reused ID?** Keep atomic content guards on delete.
   Decide whether update and delete also need an incarnation token.
   A Filter cannot detect replacement by identical content. Separately,
   reserve permanent revival for [#956](https://github.com/gastownhall/bdp/issues/956).
4. **What survives a lost response?** Keep the original entry point and
   durably bind the key to the effective owner before effects. Decide the
   recovery window, concurrent retry behavior and unavailable-result error.
   Give unsafe frames their own log append transaction and require call ID
   on both frames. Resource events keep their actual commit identity.
   A preview may commit no resources and a plural call may commit many.
5. **What moves out with enumerate?** Move selection, projection, filters
   and sort together before switching the package prelude. Decide whether
   file restore preserves history or creates new local revisions under
   [#944](https://github.com/gastownhall/bdp/issues/944). Keep #945 on
   hold until Basis settles.

## What the reviews changed

Independent client, server and database reviews agreed that changing entry
points on retry risks duplicate effects, and that generic dispatch needs
discoverable ownership. Retaining the address and recording the effective
owner together handles a registration change between attempts.

The client review caught the CLI preview default. The database review
caught the need to return the closure under restrict and revalidate incoming
edges on a type change. The server review identified the distinction between
frame and resource transactions. The first two are reflected in the Core
draft. Frame transaction identity remains a Basis decision.

There is no `Page` or `ReadRequest` in the draft. Only fixed revision
history uses a continuation link. The split draft uses `responseFormat` with
`TransferFormat` values for response encodings. A separate request format field becomes useful when Call can
take streamed input.

## Call cases

For [#638](https://github.com/gastownhall/bdp/issues/638), keep the HTTP
mapping in Basis. The following examples use a hypothetical installation
where `GET /-/operations` supplied `sys/packages/work/update`. Each JSON
block is a complete body. The examples assume an authorized caller and a
versioned target.

### A conditional edit

Send `POST /sys/packages/work/update/-/call` with `Content-Type: application/json`
and `Accept: application/json`.

```json
{
  "arguments": {
    "target": {"id": "issues/42"},
    "ifRevision": "r7",
    "edit": {"kind": "patch", "operations": [
      {"op": "test", "path": "/body/status", "value": "open"},
      {"op": "replace", "path": "/body/status", "value": "closed"}
    ]}
  },
  "idempotencyKey": "update-42-7",
  "provenance": {"principals": [{"id": "urn:example:lee"}], "message": "Resolved upstream"}
}
```

If the revision still matches and both operations succeed, HTTP 200
carries the resulting state. Service fields can accompany the value.

```json
{"outcome":{"kind":"success","value":{"id":{"id":"issues/42","rev":"r8"},"type":"issue/task","body":{"status":"closed"}}},"cause":"c1","callId":"k1","transaction":"t8"}
```

If another edit won the race instead, HTTP 409 carries a declared failure.
These are alternate histories of one request. A retry with the original
key cannot turn the first history into the second.

```json
{"outcome":{"kind":"failure","error":{"kind":"stale"}},"cause":"c1","callId":"k1"}
```

### Two dispatch boundaries

An unknown argument (`ifRevison`) fails binding. HTTP 400 carries only
a Problem. Reject duplicate JSON names before object decoding discards
the duplicate. Check missing credentials and denied callers separately
under [#566](https://github.com/gastownhall/bdp/issues/566).

```json
{"type":"tag:bdp.dev,2026:problem/invalid-parameter","title":"Unknown argument","status":400,"code":"invalid-parameter","retry":"never","detail":"Unknown parameter ifRevison"}
```

After dispatch an unavailable dependency can cause a fault. HTTP 503
can then carry a Reply. A proxy error page has no such authority.

```json
{"outcome":{"kind":"fault","problem":{"type":"tag:bdp.dev,2026:problem/temporarily-unavailable","title":"Dependency unavailable","status":503,"code":"temporarily-unavailable","retry":"after-delay"}},"cause":"c2","callId":"k2"}
```

### A stream with a late refusal

Assume an operation returning `Result<[integer], WriteFailure>`. After
HTTP 200 the client has consumed 42 when a domain check fails. The
JSON string below represents the exact JSONL bytes after unescaping.
There is no LF after the last brace.

```json
"42\n{\"outcome\":{\"kind\":\"failure\",\"error\":{\"kind\":\"condition\"}},\"cause\":\"c3\",\"callId\":\"k3\"}"
```

The equivalent SSE body ends with a blank line.

```text
data: 42

event: reply
data: {"outcome":{"kind":"failure","error":{"kind":"condition"}},"cause":"c3","callId":"k3"}

```

Incomplete HTTP framing leaves the JSONL outcome unknown even when the
last brace arrived. Deliver SSE settlement on the completed `reply` event.
See [Basis §5.5](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/basis.lumen.md#s5-5) for success.

| Issue | Recommended assertion |
|---|---|
| [#582](https://github.com/gastownhall/bdp/issues/582) | A successful create returns 200. A package cannot choose a status. |
| [#672](https://github.com/gastownhall/bdp/issues/672) | Validate a declared failure against E. A 409 alone cannot establish that the operation ran. |
| [#673](https://github.com/gastownhall/bdp/issues/673) | Map an upstream refusal to E only if the owner declares that mapping. Otherwise report a fault. Terminate credentials locally. |
| [#680](https://github.com/gastownhall/bdp/issues/680) | Propose 200 for JSON cancellation. A disconnect alone leaves the result unknown. Preserve cause and distinguish nested call IDs. |
| [#681](https://github.com/gastownhall/bdp/issues/681) | Crash after commit, change registration and retry on another replica. Recover the original result without a second effect. Reject changed logical inputs and reauthorize access. |

## Release checks still needed

These are behavioral tests to add during migration. The structural checker
does not run a service.

- **Client.** Exercise `bd delete` and `bd delete --force` against one ID
  and a cascade. Verify the outgoing preview flag and actual state. Reject
  a missing flag in the adapter test. Preview under restrict still lists
  dependents. Check pins, dangles, cycles, hidden edges and shared prefixes.
- **Database.** Race type change with edge insertion. Check old pins after
  commit. Race two guarded edits. Reorder keys, compare `1` with `1.0` and
  compare adjacent large integers. Observe both revision and event counts.
- **Server.** Verify unauthorized, canceled, preview, failed and multi-commit
  calls independently. Count frames and resource events separately. Test
  replay after lost delivery, including a missing result and a changed Accept.
- **Package.** Resolve all 90 paths and their transitive dependencies from
  the replacement prelude. Check inherited and overridden registrations at
  nondefault bindings. Keep plural outcomes in input order with per-target
  guards, partial success and overlapping closures. Regenerate bindings and
  run native CLI parity before retiring published Core.
