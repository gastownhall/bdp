# Revision wire pilot

Run `node conformance/rc8-client/revision-wire.mjs` from the repository root
with Node 24. The command runs offline and emits one JSON record per case.
It has no CI registration. The source pin in each row identifies the
contract being exercised. Record the checkout commit separately for a run.

The existing [argument checks](../v3/public_set1.py) and
[write examples](../../scripts/set1/check-writes.cjs) test schema admission.
[Client fixtures](https://github.com/gastownhall/bdp/pull/1365) distinguish
local refusal from sending a request. Here an intentionally malformed
request **reaches the service once**. Check the response independently of
the supplied observations of dispatch and state.

| Route on each mount | Positive witness | Destructive contrast |
| --- | --- | --- |
| Intrinsic GET | Head and earlier revision selected with revision query | Substitute head for the pin |
| Show GET Call | Encoded target, correlated Outcome | Repeat correlation or substitute head |
| Show POST Call | Structured reference, correlated Reply | Remove correlation or substitute head |
| Update POST Call | Return edited representation at new revision | Reuse old revision |
| Delete preview POST Call | Return unpinned affected reference | Add a revision |
| Delete commit POST Call | Return tombstone pin | Drop the revision |

Each write route also exercises omitted, null and matching string target
revisions with and without a separate matching guard. Compare the bare 400
with a dispatched stale-guard 412. Each case alters status, routing, attempt
count, dispatch count and effect separately. The observations in the public
examples are synthetic. A passed row establishes discrimination only.

For an offline adapter, import `contrasts(mount)` and `grade(case, seed, trace)`.
Use an independently recorded live revision as seed, or the earlier receipt
for a pinned read. The fixed corpus uses simple ASCII identifiers, a versioned
store and the stated installed paths. Supply all application requests in order,
including any fallback, projecting POST envelopes to their arguments. Preserve
the exact path with query. Supply a parsed JSON response with integer status
and a lowercase header multimap. Check raw transport completion separately.
Use a trusted invocation observer for the number of Call dispatches and a
durable state comparison for the changed flag. Omit unavailable measurements.
They remain blocked even on a matching HTTP response. This boolean comparison
cannot establish which records changed, transient effects or atomicity.
