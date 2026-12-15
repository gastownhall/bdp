# Core v0.2 array call probe

Run `node --test scripts/call-stream.node-test.mjs` from the repository root
with the Node version in `.node-version`. The tests use an HTTP loopback fixture.
They run separately from the provider qualification profiles.

To check a provider, choose an operation on an isolated scope you control.
Every probe sends one POST. Even a refusal probe can have effects on a broken
server. Use a fresh key for each invocation. This example assumes a test
operation returning an array of integers and offering JSON Lines.

```js
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { probeArrayCall, probeCallRefusal } from "./scripts/v02-provider-kit/call-stream.mjs";

const url = "http://127.0.0.1:8080/example/-/call";
const request = () => ({
  arguments: [{ name: "limit", value: 2 }],
  idempotencyKey: randomUUID(),
});
const { items, reply } = await probeArrayCall(url, {
  request: request(),
  format: "jsonl",
  onItem(value) {
    assert.ok(Number.isSafeInteger(value));
  },
});
assert.equal(reply.outcome.kind, "success");
assert.equal(items.length, 2);
for (const status of [406, 415]) await probeCallRefusal(url, { request: request(), status });
```

`format` names the expected response (`json`, `jsonl`, or `sse`). Set `accept`
to test a preference list, or pass `null` to omit the header. Check the operation's
declared formats and supply your own element and domain-error assertions.
The probe checks the envelope and framing. It buffers items and defaults to
10 seconds and 8 MiB per response (`timeoutMs`, `maxBytes`).

Treat items as provisional. A JSON Lines item ends with LF, even when it looks
like a Reply. The final unterminated Reply settles only at a clean, explicitly
framed HTTP end. SSE settles at the named `reply` event and stops reading there.
Only a streamed success carries a null value in place of the delivered array.
Inspect the terminal outcome for late failures even on HTTP 200. A missing or
invalid settlement rejects the probe and leaves the outcome unknown. The probe
never reconnects or retries, and makes no assertion about result recovery or
the change log's call records.
