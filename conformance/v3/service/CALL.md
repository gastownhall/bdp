# Current Call refusal checks

[Protocol §3.6](../../../specs/src/protocol.lumen.md#s3-6),
[§3.8](../../../specs/src/protocol.lumen.md#s3-8) and
[§5.8](../../../specs/src/protocol.lumen.md#s5-8) govern the
[OpenAPI 3.1 example](call-refusals.openapi.json). Each response lists
its provider cases in `x-bdp-cases`. CI checks these bindings and grades
the examples against the [public Set 1 schema](../../../specs/generated/set1/).
The example describes a single fixture. A published service description
must reflect the actual installed path, signature, supported formats and
all applicable responses. Other operations can also return a dispatched
Reply at a failing HTTP status. Keep those alternatives distinct from a
bare refusal. The RC6 compatibility OpenAPI and its gate remain unchanged.

This grader checks the pinned Set 1 Request, Reply and Problem shapes.
It does not negotiate the wire version. Independently confirm
`0.2.3-rc.8.1.3` at the intended mount and carry that version on each
request. Preserve separate evidence of selection and response headers.
A historical discovery pass cannot establish this prerequisite.

## Adapter

Use one fresh isolated store per run. Install a protected operation that
appends an integer `value`, returns success, and advertises idempotency.
Keep its address, installation and service defaults stable across steps.
Use synthetic actors. Omit credentials for `anonymous`. For `denied`,
authenticate a caller lacking the invoke permission. For `allowed`,
authenticate the same permitted caller across all three attempts.

| Step | Access | Key | Value | Expected result |
|---|---|---|---|---|
| challenge | anonymous | A | 17 | 401 unauthenticated with WWW-Authenticate |
| forbid | denied | A | 17 | 403 forbidden |
| accept | allowed | A | 17 | 200 success |
| mismatch | allowed | A | 23 | 400 invalid-parameter |
| control | allowed | B | 23 | 200 success |

An operation concealed from the denied caller can instead exercise
`conceal` with 404 resource-not-found. Select this before the run.
A passing concealment check gives no 403 evidence. Every refusal must
return a bare `application/problem+json` Problem, never a Reply. Require
`retry: after-state-change` on 401, 403 and 404, and `retry: never` on
the 400 key mismatch. Count
zero handler entries and zero effects on each refusal. The two authorized
successes must each enter the handler once and commit once. The second
success rules out a rejection based simply on the value 23.

From this directory with the [service dependencies](README.md#reproduce)
installed, use the following Python adapter interface.

```python
import json
from witness.call_refusals import capture, grade

# post(access, request) sends one JSON POST to the fixture's installed
# /-/call with explicit Accept: application/json. Never retry.
# counters() reads (cumulative_handler_entries, cumulative_commits)
# independently from fixture instrumentation, outside the HTTP response.
observations = capture("forbid", post, counters)
print(json.dumps(observations))
grade(observations, "forbid")
```

Return a dictionary from `post` with integer HTTP `status`, base response
`media`, decoded JSON `body` and `headers` as a list of two-string arrays.
Retain only the response challenge fields. Do not capture credentials,
cookies, raw request headers or private data. Wait for each step to settle
before reading counters. The runner trusts the adapter for the actual
requests, authentication contexts and independent counters.

For another language, export the stimulus, run the ordered steps once and
replay the captured JSON. Preserve `format` and `denial` from the stimulus.
Supply `observations` keyed by every step ID. Each entry includes the
four response fields above plus integer deltas `dispatch` and `effects`.

```sh
python -B -m witness.call_refusals --inputs
python -B -m witness.call_refusals --grade capture.json
```

Append `--denial conceal` to both commands for a concealed fixture.
An exit of 0 indicates a matching profile, 1 indicates a mismatch, and
2 indicates missing observations, incomplete instrumentation or setup
errors. Keep source, installation and binary pins with the run. CI uses
synthetic observations only. This profile makes no claim about recovered
Replies, restart, replica overlap or the seven-day protection window.

### Replay a keyed provider trace

For an existing instrumented operation with a different argument schema,
keep its native arguments. Record an ordered JSON array with the same six
observation fields plus `name` and `request` (the decoded Request). Use
the exact names `anonymous`, `denied`, `accepted`, `conflict` and `fresh`.
This adapter exercises 403. Only authentication or permission changes on
the first three attempts. The conflict changes only the arguments. The
fresh control changes only the conflicting request's key. Record this
file locally as `566.json`.

Optionally repeat the accepted request twice as the same principal,
first after revoking access, then after restoring it. Store these two
records as `revoked` and `restored` in a second ordered array. Expect 403,
then the original 200 Reply, both without another dispatch or effect.

```sh
python -B -m witness.call_refusals --provider-trace 566.json --retry-trace 566-retry.json
```

An empty 401 with a challenge still fails. The challenge is required in
addition to the Problem media type and body. Record a missing body as
JSON null and leave the absent media type null. Do not synthesize either.
