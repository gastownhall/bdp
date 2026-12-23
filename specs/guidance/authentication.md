---
type: nonnormative/guidance
status: active
---

# Authentication and authorization in BDP

Start with the service URL the user trusts. A service that authenticates
callers advertises its login methods in the public descriptor. A client
can discover how to sign in before reading a protected inventory.

[Protocol §4.1](../src/protocol.lumen.md#s4-1) defines discovery.
[Core](../src/packages/core/wire.lumen.md#authentication) defines the
record shapes. For deployments using the earlier contract, see the
[pre-discovery guidance](https://github.com/gastownhall/bdp/blob/109694169058223311bedd67dc9c70f3b53b800a/specs/guidance/authentication.md).

## Read the public descriptor

Ask for JSON explicitly. A browser may otherwise receive Markdown.

```http
GET /stores/a/ HTTP/1.1
Host: example.org
Accept: application/json
```

```json
{
  "version": "0.2.3-rc.8",
  "links": {"serviceMeta": "https://example.org/stores/a/-/capabilities"},
  "metadata": {"example.org/region": "west"},
  "authentication": {
    "methods": [
      {"scheme": "Bearer", "flow": "oauth-device", "issuer": "https://id.example.org/tenant", "clientId": "bdp-public"},
      {"scheme": "Bearer", "flow": "manual", "instructions": "https://docs.example.org/start"}
    ]
  }
}
```

The example offers two methods in preference order. A service can offer
either alone. Generic clients support both. Public metadata can contain
unfamiliar hints. Ignore those hints when selecting credentials.

- **Device login.** Check the issuer, prior public client registration
  and resource binding against trusted configuration. In this example
  the intended service is `https://example.org/stores/a/`. A registration
  for `/stores/b/`, the origin alone, or a nested mount does not qualify.
  Decline this method if any prerequisite is missing.
- **Manual provisioning.** Show the instructions link for the user to
  review. If omitted, direct them to the administrator. Never send the
  service token to the instructions link.

Select credentials separately for each service base and account. Switching
from Alice to Bob on the same mount requires selecting Bob's credentials
and reading the inventory again. Keep credential material out of public
metadata, command arguments and URLs. A supplied actor or provenance
claim never establishes who authenticated.

## Read the capabilities document

Check the exact Protocol version before using a login method or following
a protected link. Stop on an unsupported version. Verify that
`links.serviceMeta` points to `/-/capabilities` under the trusted mount.

Use the in-scope `links.serviceMeta` target. A public inventory can return
200 immediately. A protected inventory challenges an anonymous request.

```http
HTTP/1.1 401 Unauthorized
WWW-Authenticate: Bearer
Cache-Control: private, no-store
Content-Type: application/problem+json
```

```json
{
  "type": "tag:bdp.dev,2026:problem/unauthenticated",
  "title": "Authentication required",
  "code": "unauthenticated",
  "status": 401,
  "retry": "after-state-change"
}
```

After login, read the same URL with the selected account's Bearer
credential in the Authorization header. A permitted read returns 200
and the caller's visible capabilities. If the account lacks permission
to read the known inventory, the response can look like this.

```http
HTTP/1.1 403 Forbidden
Cache-Control: private, no-store
Content-Type: application/problem+json
```

```json
{
  "type": "tag:bdp.dev,2026:problem/forbidden",
  "title": "Inventory access denied",
  "code": "forbidden",
  "status": 403,
  "retry": "after-state-change"
}
```

Stop on denial. Never retry as anonymous or silently switch accounts.
Keep protected and personalized responses private, including errors.
On allowed browser origins expose `WWW-Authenticate` on the challenge,
permit Authorization on the relevant preflight, and follow
[Protocol §3.9](../src/protocol.lumen.md#s3-9). A missing resource
response can also indicate that the resource is hidden from this caller.

## Upgrade readers first

A strict RC6 reader can reject the new outer fields. Update readers
before enabling them on a shared endpoint. Keep the outer record closed
and accept new namespaced keys inside metadata. Verify both public and
protected inventories, a wrong account, a sibling mount, and a denied
request before enabling login. Preserve the frozen RC6 profile for replay.
