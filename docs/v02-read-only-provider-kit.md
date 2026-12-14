# Core v0.2 read-only provider qualification

Run the updated provider kit against an isolated, quiescent read-only scope (a scope that
takes writes has its own [read/write profile](v02-read-write-provider-kit.md)):

```sh
pnpm install --frozen-lockfile
pnpm build
node scripts/current-provider-kit.mjs --spec v0.2 --profile read-only \
  --scope https://provider.example/ --allow-refusal-probes
node --test scripts/wire-discrimination.node-test.mjs
```

The default entry point retains its existing v0.1 behavior when `--spec` is absent.
The v0.2 profile follows `specs/src/core/core.lumen.md` and the stdlib source at
`c66f0c66b6026fd270a5d77252fcd01260601631`, the merged PR403 head. It uses structured
ResourceIds, `rep<T>`/`body`, capability presence, relationships as resources,
internally tagged Filter/QueryExpr, named call arguments, and Reply/Outcome.
It does not reinterpret v0.1 profiles or separate Link records as v0.2.

An OpenAPI description is optional. The read-only kit follows same-origin
`service-desc` links on the scope response for JSON OpenAPI 3 documents
with local schema references. It checks the live capabilities representation,
enumeration pages, reflected member representations and the requests and
replies of safe operations already exercised by the kit. It sends no extra
calls to check a description. These are sample checks. They cannot establish
equivalence for every value admitted by a signature.

`--allow-refusal-probes` permits PUT/PATCH/DELETE/POST negative checks against a
fresh random identity, and a push to the changefeed at `POST /sys/changes/-/push`.
They must all refuse. Use this flag only on an owned test
scope: a broken provider could accept one. No such methods are sent unless the
flag is present **and** discovery first passes read-only capability admission.
Without this permission the refusal row is `not-run`, so qualification is incomplete.
Successful calls are limited to advertised safe read-only operations: `query`,
`count`, `search`, `graph`, `duplicates`, `similar` and `lint`.
There is no inference, data ingestion or mutation fixture in this profile.

A bearer credential, if required, comes only from `--token-env NAME`; anonymous
providers require none. Credentials are never command arguments. Navigation stays
on the selected origin, redirects are not followed, and embedded URL credentials
are refused. Reports retain request-path/response hashes, byte counts and statuses,
not response bodies, arbitrary discovery extensions, or reflected error values.

The CLI writes one JSON report to stdout and measurable case/page progress to
stderr. `--timeout-ms`, `--max-bytes` and `--max-pages` override checker bounds.
`--stdlib-binding` names the binding the scope installs the standard library under
when it is not `stdlib`.
Exceeding a bound is a harness error, not provider nonconformance or a pass.
Integers have no protocol magnitude bound, so the checker reads one beyond
JavaScript's safe range exactly, as a BigInt from its source text, and writes it
back exactly. A number a double cannot hold losslessly (beyond a double's range,
or a fraction past 2^53) is still inconclusive: the checker never qualifies values
after silently rounding them.
Defaults are30000ms,256MiB per response and10000 pages. Run with the repository's
pinned Node24.22.1. A full inventory is consumed; there is no silent sample cutoff
for inventory, Query-all, or export equality. Point reads sample each observed type.

## Coverage and verdicts

The verdict is computed from the obligation rows the runner actually executes
against the provider. Every row carries its own `required` flag and resolves to
`pass`, `not-applicable`, `fail`, or `harness-error`; qualification requires that
the exact executed row-id set is present, that each row is required unless it is
not-applicable, that no row failed, and that provision and cleanup passed. An
optional stdlib obligation is not applicable only when that capability is absent
(`ifOffered`); a mutation obligation is out of scope for this explicitly read-only
profile. The former spec-clause census (a hand-pinned `coverage.json` manifest and
its `loadCoverage`/`harvest` loaders) was retired in gastownhall/bdp#556: it had
drifted from the spec, was enforced by nothing in CI, and its stale source pin
already forced every run that reached it to a harness-error. The live, independent
evidence that the checker can fail at all is the discrimination suite
(`scripts/wire-discrimination.node-test.mjs`), which the retirement leaves intact.

The runner checks discovery and closed wire envelopes, full inventory identity,
point/pinned/repeat reads, anonymous absence behavior, context correlation and its
4096-byte floor, projections, flat conditions, comparison by JSON type, boolean Query,
malformed Query admission, both relationship directions, count, continuation,
JSON/JSONL cursor interoperability, and export/feed-cut consistency. Body and
metadata values remain opaque; data is learned over HTTP, not from a provider's
private storage or expected-answer hook. No domain-specific type or known corpus
answer is hardcoded.

Discovery checks `/sys/capabilities` against Core 0.2.3's closed capability records
(`core.lumen` `Capabilities` through `CancelCaps`): every primitive's record, the
write primitives' guard members, `revisions.selector`, `call.async`, the kebab-case
ConditionKinds and the stated `idModel`, plus the cross-record rules Core gives
(`revisions` only on a versioned scope, `cancel` only with asynchronous `call`,
`cascade` only with `referentialIntegrity`, and `precondition` on `delete` for a
reusable scope). A scope that advertises write primitives passes discovery and is
then refused by `core.read-only`. A `limit` above the advertised `maxLimit` must
clamp to `maxLimit` items and a cursor, not fault.

The standard library is found where it is installed. Core addresses an installed
member at `/sys/packages/<binding>/<memberName>` and gives `call` no short form
(gastownhall/bdp#727 dropped `stdlib/<name>`), so a stdlib operation is offered
where a `get` of `sys/packages/stdlib/<name>` answers its `Operation`, and it is
called at `sys/packages/stdlib/<name>/-/call`. `stdlib` is the package's default
binding; `--stdlib-binding` names another. Core's `Capabilities` is `{ core, scope }`
and names no package, so an operation's bounds (search's modes, graph's depth,
query's `via`) are read from a `packs.stdlib.<name>` member where the scope serves
one, else from the Operation's own `metadata.capabilities`; neither place is
Core's, and a scope that states none is held to the floor. An operation a `packs`
member advertises and the scope does not install fails discovery.

Numbers sort numerically and strings by code point, for `enumerate` and the stdlib
`query` alike: the order is Core's (`core.lumen` `listCondition`, `SortKey`), so
`core.sorting` no longer waits for a scope to advertise it.

An ordering comparison (`lt`, `le`, `gt`, `ge`) uses the same order, by the
value's own JSON type: `null` < `false` < `true` < number < string. The reference
evaluator compared the two values as text, so it failed a provider that follows
the rule wherever an id began with a digit below the probe's. `core.enumerate-filter`
now also asks for the ids below `true` (none: every id is a string) and above
`null` (every one).

Export holds exactly the scope's Durable resources (`core.lumen` `StorageClass`): an
Ephemeral or Intrinsic resource in either export fails `core.export`, and so does a
Durable one the export leaves out. A resource that states no storage class counts
as Durable. A retired resource's tombstone (`retired: true`, a null body) is a
resource the current-state export may carry and `enumerate` does not, so the inventory
is compared with the export's live records; a tombstone for a resource the
inventory holds fails.

A package's members are checked as Core declares them since reflection (#653), at
the core authority's fixed type paths: `beadtype`, `beadtype/relationship-type`,
`operation` and `channel`, with no `core/` prefix. Each is a `PackageMember` and
states its `memberName`. A `BeadType` carries its `bodySchema`, the parent it
`refines` as a `TypeRef` (`authority`, `type`) and its computed `supertypes`; a
`RelationshipType` adds the endpoints and modifiers. A `BeadSchema` is checked as
its wire union (`scalar`, `record` with `properties`, `ref`, `json-type` and the
rest), not as a JSON Schema document. An `is-type` condition is sent with a
`TypeRef` and `match` `exact` or `is-a`; `is-a` is expected to follow the declared
`supertypes` of the resource's type, never its path prefix, so a type no listed
`BeadType` declares is-a only itself. The lint case reads its rules from a
`BeadType`'s metadata, by `memberName`.

Refusal probes use syntactically valid HTTP request targets. For example, history
rejects conflicting `after` and `from` positions with a BDP Problem and cause
header. A raw malformed percent escape can be rejected by an HTTP gateway before
BDP routing and is not a history-operation probe. The checker does not waive
Problem or reply-context requirements on any BDP response.

Channel Get and Pull share a URL in the draft binding. Descriptor point checks use
the already-defined Get `revision` parameter (or `selector` on unversioned scopes);
bare channel GET is exercised as Pull. A provider with neither disambiguator is
reported `not-run`, rather than inventing a route or mistaking a Page for a resource.
The JSONL List binding uses the documented bulk sequence of resources and resumes
JSON cursors. The callable Query checks use the JSON Reply containing a Page.

The changefeed's events are pulled at the action fence, `GET /sys/changes/-/pull`,
with `after`, `format` and `Last-Event-ID` there. A bare `GET /sys/changes` must
return the changefeed's own channel resource, a `source`, and not its events: a
resource of type `channel` whose body is Core's `Channel`, a `PackageMember` with
its `memberName` and a `BeadSchema` for what `pull` delivers.
An empty changefeed is valid. The checker does not require fabricated events,
principals, writes or deletion history from a frozen read-only provider. It checks
that observed safe call IDs acquire no unsafe call frames. General write/crash
semantics are outside this profile. Durable resources require a restart witness;
intrinsic computed resources do not acquire a persistence claim.

The optional-operation cases check bounded ranked SearchHit arrays, case-insensitive
lexical matching, QueryExpr prefilters, selector expansion, unoffered mode faults,
BFS graph depth/directions/type prefixes/cycle edges, exact duplicate field tuples,
bounded distinct similarity pairs, and lint result shape/selection. Where a provider
publishes `metadata.lint` rules in the tested field/required/nonempty/reference
form, lint findings are independently checked against those declarations. Other
rule languages are opaque; this is not a universal lint-language interpreter.

History checks sample each observed type, consume its revision pages and compare
pinned Get representations. History export checks framing, counts, unique
identity/revision pairs and inclusion of known current revisions. A single known
baseline revision is valid; tests do not fabricate older publications.

Live SSE checks observe two bounded open-stream windows, explicit `after` and
Accept/Last-Event-ID resumption, plus invalid cursor refusal. A keepalive-only stream
is valid for an unchanged snapshot. Observation receipts explicitly identify a
live window; they are not a claim of complete finite-stream consumption. Event
publication/recovery requires a real changed-data witness outside this frozen
read-only scope. The transport avoids pooled idle sockets so CPU-heavy reference
calculations cannot accidentally reuse a server-closed socket.

Sorting checks exercise standard stdlib Query Sort keys and cursor binding. A
numeric key is checked numerically whenever the inventory has one. `enumerate` takes
its order as `sort`, a `[SortKey]` (`core.lumen` `enumerate`), sent as URL-encoded JSON.

`enumerate` and `revisions` open a channel (`core.lumen` `enumerate`, `revisions`):
the first answer carries the first members and, when more remain or `limit` is 0,
the channel and the cursor where they stop; the kit pulls the channel to its end.
`core.enumerate-channel` checks that walk within one channel: it reconstructs the
inventory, a mid-walk cursor resumes the same suffix, a pull with no `after` starts
at the first member again, `limit` 0 opens the channel with no members and no
cursor, `limit` -1 and a pull carrying `from` are refused 400 `invalid-parameter`,
a `limit` above `maxLimit` clamps, and the answer is `Cache-Control: no-store`.

An offered feature without qualification cases stays `not-run`. This still
includes filtered/projected event streams and other optional stdlib operations.
This tool does not award coverage for those features. The target must remain quiescent during a run;
a changing baseline cannot support the inventory/export equality checks.

| Exit | State | Meaning |
| --- | --- | --- |
|0|pass|All cases and mapped applicable obligations in this named read-only profile pass; lifecycle cleanup succeeds|
|1|fail|An observed assertion fails|
|2|incomplete|Required evidence is missing or an offered feature lacks cases|
|3|harness-error|Transport, bounds, initialization or cleanup prevented observation|
|64|usage|Invalid CLI arguments; supplied arguments are not reflected|

`qualificationComplete` and `claimEligible` refer only to the named profile and
pinned sources. They are not a badge for every optional BDP pack, a performance
qualification, or deployment approval. The report fingerprints all assertion
modules as well as the source documents. Existing v0.1 results retain their
original meaning and incomplete-qualification policy.

## Adapter and checker tests

`--provider /absolute/adapter.mjs` may replace `--scope`. Its trusted `provision()`
returns only `{scope, authorization?, restart?, cleanup?}`; restart/cleanup are
administrative hooks, not expected-answer or verification hooks. A restart must
preserve the same logical scope and actually restart the candidate. Unknown
adapter fields are refused. A failed initialization still attempts owned cleanup.

Checker tests include a domain-neutral wire fixture, literal reference-semantics
assertions, report-accounting failures, and deliberately broken HTTP variants.
They ensure that ignored selection, missing JSONL, bad default windows, cursor
reuse, wrong traversal direction, malformed Query acceptance, invented commit
transactions, truncated exports, bad cut cursors and undefined envelope members
cannot qualify. These are checker regressions. Qualification of an application
still requires running the tool against that actual candidate and its real data.

The JavaScript runner accepts focused development `only` and `requiredStdlib`,
`requiredSort`, `requiredHistory`, `requiredSse` options. These drive red/green
implementation before discovery advertises a feature. Focused runs retain all
omitted rows as required `not-run` and cannot qualify. Final evidence must use
the full CLI run against the staged candidate.
