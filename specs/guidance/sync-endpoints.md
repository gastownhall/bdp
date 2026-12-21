# Synchronizing two issue endpoints

This experiment tests the [split Protocol draft](../src/protocol.lumen.md#s6-5).
It leaves the published and vendored contracts unchanged. Test one repository
and a disposable destination with independent credentials. Only the client
contacts both services.

## Discovery from a resource URL

Start with only a successful resource URL on a nested public mount.
Check that the response has one distinct `rel="service"` target after
resolving HTTP links. Request JSON explicitly from the trusted public discovery URL. Use its
effective mount as the base. Ignore any legacy `base` for routing and check
the stable scope identity separately. Test current and pinned reads where supported,
a selected read where available, and the capabilities resource. Verify
that a current read stays unpinned even if its result includes a revision.
Reject a missing link, two conflicting service targets, a mount prefix
lost at a reverse proxy or an inconsistent descriptor. A `service-desc`
link to OpenAPI cannot substitute for a service link.

The tracker example exercises the generic Protocol guarantees independently
of any domain package.

## First comparison

Run the existing tracker engine against a fixed set of GitHub issues twice,
once using the native connector and once with a BDP IssueTracker adapter.
Start with identical empty Beads stores. Use the same source observations
and compare normalized results, then repeat in both directions against
isolated copies. Never point both writers at the same production issues.

1. Verify the configured scope identity and record the repository's stable
   identity independently of owner/name. Resolve installed operation IDs
   through the verified binding. Do not derive them from CLI names.
2. Map issue title, text and open/closed state. Include closed issues, exclude
   pull requests by type and keep unmapped fields intact. Treat closing as
   an update. Record the external issue identity as well as its URL.
3. Key each pairing by both scopes, both resource identities and mapping
   version. Save both last confirmed mapped values and unresolved work.
   A provider-wide last_sync time cannot distinguish two bindings.
4. Repeat the pull without edits. Expect no write. Edit the title externally
   and change another field locally. Preserve both changes or report the
   conflict. For simultaneous title edits, preserve both candidates unless
   an explicit policy selects a winner. Compare with the native engine's
   timestamp policy. A difference can reveal an unsafe assumption.
5. Swap the service endpoint for another tracker without changing adapter
   code. Record required mapping changes. This tests the remote half only.
   A second BDP-backed Store and independent checkpoint storage are needed
   to remove the Beads persistence dependency.

## Provider cases

Start with read-only observations. Use the optional changes feed only when
its actual guarantees hold. Polling an upstream timestamp cannot promise
complete event history. Test an insert behind a live list boundary, a
visibility change, a repository rename, a different repository at the old
URL and two edits in the same second. Missing records require reconciliation.
Where ETags are offered, check a conditional GET before and after the edit.

For writes, the example below uses the local target ID 42. Send this body
to the installed Core update operation using Call. Use the actual local ID and a fresh key
for each independent experiment. Reset the title to Draft before each test.

```json
{
  "arguments": {
    "target": {"id": "42"},
    "precondition": [
      {"kind": "compare", "field": ["body", "title"], "op": "eq", "value": "Draft"}
    ],
    "body": {"kind": "merge", "value": {"title": "Ready"}}
  },
  "idempotencyKey": "sync-update-42-1"
}
```

- **Match.** On an unchanged issue, require the new title and an unchanged
  unrelated field. A provider incapable of atomic comparison must refuse
  with 501 before mutation. Report unsupported separately from success.
- **Race.** Pause after any upstream comparison read. Edit the title directly
  at the tracker before the write. Require 412 or the unsupported refusal.
  Confirm the other writer's value independently. A successful uncontended
  run does not establish atomicity.
- **Lost reply.** Capture a successful create Reply at a proxy and drop it
  before the client receives it. Edit the resource, restart the adapter,
  retry with the original body and key, then count real creations upstream.
  Replay must recover the original Reply or report uncertainty without a
  second creation. Separately drop the upstream response before the adapter
  sees it and repeat. Also test overlapping requests, a changed title with
  the same key and revoked permissions. Never infer success from a 503.

## Replay captured evidence

From the repository root, generate the isolated schemas into a fresh directory.

```sh
out=$(mktemp -d)
node scripts/set1/check-writes.cjs --emit "$out/contracts"
node scripts/check-sync-trace.cjs "$out/contracts/split.schema.json"
```

The default run checks the example, a synthetic trace and negative controls.
Append a JSON file path to check one real run. Use `--example` in that position
to print the input shape. Each response contains an HTTP status and decoded
JSON body. Record the count of creations from independent upstream evidence.
Use no real credentials or private data in shared traces. The checker grades
the supplied observations only. It cannot prove a pause, a restart, the
absence of other requests or authenticity of the upstream count.
