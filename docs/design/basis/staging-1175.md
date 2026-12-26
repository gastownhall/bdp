# Staging the newest-eight and restore workloads

[Issue #1175](https://github.com/gastownhall/bdp/issues/1175#issuecomment-8087472498)
needs two observations on a representative deployment. Keep each open until
its owner can replay the workload. Missing optional support means the
workload is blocked on that service. It does not fail the Protocol floor.

## Rehearse offline

From the repository root with dependencies installed, run
`node docs/design/basis/check.cjs`. It exits nonzero on a failed assertion.
The examples use an injected clock and in-memory state on `/` and `/blog/`.

| Example | Observation |
| --- | --- |
| [Conditional Call](conditional-call.cjs) and [cache selection](metadata.cjs) | Count origin attempts separately from dispatches, compare the ordered result with POST, and isolate request metadata variants. |
| [Segmented Import](import-segments.cjs) via [recovery](recovery.cjs) | Relay 12,008 records in 121 parts. A shorter fork exercises both lost replies and restart at the forward reference, plus a malformed tail. |

A copied snapshot simulates restart. These tests supply neither a deployed
cache trace nor proof of crash durability.

## Prepare an authorized staging run

Use disposable scopes and synthetic data. Record service, client, cache
and schema revisions, negotiated version, mount, capabilities, operation
signature and relevant limits. Repeat on a root and a prefixed URL. Use
an isolated cache namespace and one writer. Record elapsed times, request
digests, statuses and response fields alongside independent origin and
committed-state observations. Keep keys, opaque URLs and raw recovery
bytes in the runner only. Use stable redacted labels for comparison.

### 1. Cache hit, validation and publication

Require a safe, GET-compatible operation with a declared ordering and a
public cacheable success with an ETag. Use a cache with observable origin
requests. A generic List sorted by ID cannot establish this workload.
For the [GET Call](../../../specs/src/protocol.lumen.md#s5-2) example use
the installed address relative to the mounted base, explicit JSON Accept
and the same version and selection headers throughout.

Seed nine published posts with equal publication time and an explicit
tie order of Z, A, M, D, E, F, G, H, I. Map the fixture order to the
operation's actual tie-breaker. Include a draft and a scheduled post due
at second 20. Align the freshness boundary with that publication or
record the equivalent times for the deployed policy. Never change a host clock.

1. Start cold. GET `posts/newest/-/call?count=8`. Save the 200 Outcome,
   ETag T, Vary, Date, Age and Cache-Control. Expect Z, A, M, D, E, F, G, H in the
   stated order. POST to the same address without the query, with JSON
   `{"arguments":{"count":8}}`. Compare the Reply's outcome to the GET
   Outcome. Require no-store on POST. Exclude POST from GET counters.
2. While fresh (second 19), repeat through the shared cache. Expect
   identical data and **zero** additional origin requests. Separately
   send `If-None-Match: T` directly to the same origin with the same
   public target and variant. Expect one origin attempt and a bodyless
   304 without new Call identity. A client-facing 200 alone cannot
   distinguish a hit from a revalidated cache entry.
3. Once stale and the scheduled post is visible, repeat through the cache.
   Observe T at the origin and require 200 with a changed validator,
   scheduled first followed by Z, A, M, D, E, F, G. Repeat the POST
   comparison. Fail on stale data or 304. If the cache evicted T, perform
   the direct conditional check too and record the cache path as unverified.

### 2. Restore across an unsafe boundary

Require [segmented import](../../../specs/src/protocol.lumen.md#segmented-import),
an empty destination, a fault injector able to discard a response **after**
settlement, and a way to inspect durable effects and receipts across restart.
Use a supported current-state file with distinct IDs in file order. Record
100 requires a live target at 101. Use a real restricted reference and
prove that the same complete file without the target cannot publish 100.
The example's `requires` field alone has no portable integrity semantics.

1. Split one JSONL backup on whole lines. At 100 records per request,
   12,008 records give 120 full parts and a final eight. Include one
   opener and one counted trailer. Verify concatenation by digest and
   check byte limits too. For the timing and fault runs use a separate
   101-record file with the same first part, then record 101 and its
   trailer. If limits differ, report actual boundaries and ensure the
   cut still separates 100 and 101.
2. POST `-/import?segmented=true&dryRun=false&conflict=fail` with
   `Content-Type: application/jsonl`, JSON Accept and one fresh
   `BDP-Import-Key`. Lose the settled 202, restart the same scope and
   retry the identical first request within protection. Compare to the
   injector's saved observation including the same next URL and
   receivedThrough 100. Non-atomic acceptedThrough must match the
   durable prefix and be at most 99. Zero is valid. Atomic and preview
   runs omit it and publish nothing here. Inspect from a separate reader.
3. POST each subsequent part to the exact supplied same-origin,
   same-mount `-/imports/{token}` URL without the initial key, redirects
   or appended options. Preserve supplied metadata and version. Require
   no-store throughout. Compare publication events or transaction records
   to rule out even transient exposure of 100 without 101.
4. Lose the final 200 after settlement. For the short file with a
   60-second guarantee, target issuance at 0, final settlement at 59
   and identical final POST after restart at 61. Record actual issuance,
   POST start and settlement times. Scale to the advertised interval,
   allowing restart margin. Require retry after the URL's original
   admission window but within the final receipt guarantee measured
   conservatively from final POST start. If timing cannot be established,
   leave this row unverified. Never start a fresh transfer on uncertainty.
5. Compare the original and recovered reports and the entire stored set.
   Expect imported and created equal to the file count, zero updates,
   skips and unchanged rows, no conflicts and no successor. Verify one
   creation per ID, unchanged revisions and event counts on retries,
   and no extra receipt positions. Counts alone miss duplicate edits.
6. On clean destinations repeat with malformed JSON at position 101.
   Expect 400, no visibility across the gap and no new effects after
   restart. For durable non-atomic progress require malformed-request,
   offendingRecord 101 and a partialReport matching the exact retained
   prefix. Replay the terminal failure within protection. Without durable
   progress a refusal can be correctable. For preview and any offered
   atomic mode require zero published rows after failure. Do not assume
   an unadvertised atomic mode or roll back a valid committed prefix.

Compare pre/post state digests and receipts before removing the disposable
scopes, cache entries and fault rules. Record cleanup and separate verdicts
for each mount, mode and failure point. Link sanitized evidence to the
workload review only after the deployment owner checks it.
