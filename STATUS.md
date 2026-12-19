> **Historical reference.** The v0.1 TypeScript service has retired. See [current conformance testing](docs/conformance-testing.md).

# BDP implementation status

## Current canonical delivery

This status distinguishes current source and scoped evidence from the historical
cumulative profiles below. Canonical [specifications](specs/README.md) own meaning;
[the stabilization plan](docs/plans/bdp-stabilization.md) owns execution and the
[decision map](docs/plans/decision-implementation-map.md) records remaining work.

The current receiving baseline is main
[`aad0a7ba`](https://github.com/gastownhall/bdp/commit/aad0a7baeece14ff9d10cf3ac8393a0fc5c372d0),
after experimental Callable/Package publication331, six-CRUD atomic batch339,
canonical CLI341 and historical Update343. Historical Update's independent
[incoming](https://github.com/gastownhall/bdp/actions/runs/41550342729) and
[actual-main](https://github.com/gastownhall/bdp/actions/runs/41552851795) runs passed
233 files/10,370 tests with one existing skip, nine actual CLI cases, preflight,
packed smoke and evidence gates. These are scoped engineering results, not an
arbitrary-provider conformance certificate or a count of normative obligations.

| Surface | Delivered source and current limits |
| --- | --- |
| Canonical reference/SDK/CLI | Ordinary Core/Write composition and explicit configuration; see the [actual API](docs/reference-service.md). Alias, page, guard/no-op, durable original-result and retry evidence retain their stated scopes. |
| Atomic batch1 | Fresh explicit format6; six CRUD operations share one atomic result. Richer batch2, full Query/Types and historical-update composition are not implied. |
| Historical Update1 | Fresh explicit format7; exact consumed source, independently guarded current baseline, genuine terminal version and same-ID undelete. Initial batch composition refuses. Append-only whole-Scope reference coverage does not qualify pruning/erasure or partial disclosure. |
| Default reference storage | Format5 remains the default. Optional compositions do not migrate an existing store or rewrite a consumer pin. |
| Types | Current specification/schema artifacts and readable notation are distinct from a runtime Types1 implementation. Descriptor-document adoption is tracked by327/346; a Type parser/compiler is separately deferred. |
| Callable and Package | Callables has a preview-1 profile, an opt-in generic [reference mechanism](docs/reference-service.md#optional-callables-and-the-issue-package) and [provider-kit rows](docs/current-provider-kit.md#optional-profiles-callables-and-the-issue-package). The reference does not serve the 45 Issue Callables. Package remains a draft and is not implemented. |
| Testing and CI | Three categories remain separate: artifact consistency, portable interoperability and reference correctness/reliability, with separate performance trends. The existing full CI remains authoritative; additive routing/verifier work344/345 does not cut over gates. |

The [packed smoke routes](docs/test-smoke-routes.md) preserve installation custody,
actual executables and cleanup. A portable current requirement-to-case map, thin
provider provisioning/lifecycle adapter, missing-required/not-run semantics,
qualified CI selection and cold five-minute target/ten-minute maximum remain
explicit engineering gates. Scheduled reference performance reporting starts with
repeatable trends; no numeric regression threshold is claimed yet.

## Historical cumulative-profile implementation and evidence

The material below is retained at its original sources and meanings. Its uses of
“current”, “profile” and cohort counts refer to those historical compositions.
It does not describe the canonical reference above, reinterpret old receipts, or
qualify the new contract by ancestry. Historical guarded startup remains intact
until its deliberate retirement is implemented and reviewed.


The specification remains a draft. Runtime claims require the evidence gates below.

| Surface | Specified | Validated |
| --- | --- | --- |
| Read profile | Foundation #29, shared HTTP/scalar guards, iterative deep JSON and canonical URL delimiter corrections; 49 executable scenarios | Genuine current cohort: 89 passes and nine justified N/A slots across both targets, with eight explicit qualifications |
| Read+Update profile | D1–D40 ruled; wire from #19 plus local admission, Resource/alias evaluators, exact member identity, durable SQLite state, member execution, retained disclosure and private joint Read/sequence lifecycle | Component tests cover admission, scheduled turns, replay/projection, maintenance, graceful drain and recovery; the complete source council disposition and independent correction review are complete. Full production authority/transport/schema installation and executable profile evidence remain open; no capability claim |
| Read+Update client | Eight mutations, sequences, all nine Read variants and explicit one-hop alias resolution | 658 client tests, including the additive History paths, plus independent source, lifecycle, URL and packaging reviews; this is client functionality, not a served write-profile claim |
| Transactional profile | Approved #20 batch, receipt, Event, snapshot and shared HTTP contracts integrated, including T57 canonicalization and independent vectors | Wire/catalog checks and shared Read runtime observations; no Transactional runtime capability claim |
| Optional History (all three profiles) | All 38 decisions recorded in merged #25 have owning text, mirrored schemas, protocol parsers, illustrative fixtures and 21 unbound catalog rows | Read-profile body client implements exact old Beads/Links and explicit versions paging; controlled HTTP walkthrough exercises the actual SDK. No History server/adapter realization, capability admission or executable History conformance evidence |

The current Read cohort observes the final diagnostic and citation corrections
at source `e5f7d0c43c151426350ceededdc77fe7e372db9b`, committed with its
matching capability constant at `dbaf63a24219e1ea3f80394746853598b0d4464a`.
The actual two-target run took 203.18 seconds and verifies 89 applicable rows,
with 38 packaged and 11 self-certified case definitions. Eight optional
variants remain explicitly uncovered. The full suite on that evidence successor
passed 7,868 tests across 117 files, with one optional skip.

The preceding common-provenance Read cohort was generated from
`919baf57897359287c5cbd4b7e8c0eae9dd03537` and committed with its matching
capability constant at `fccaa537c478b8f70046eb5b685326147714ad48`.
The actual two-target run took 234.36 seconds and verifies 89 applicable rows,
with 38 packaged and 11 self-certified case definitions. Eight optional
variants remain explicitly uncovered. Earlier cohort commits retain their
original observed sources and are historical evidence, not observations of
this representation. The gate re-derives the catalog, manifest, fixture and
Read-projection bindings and checks ancestry. Remaining bindings record
provenance and are checked for format, not re-derived from the current tree.
The final standalone provenance cohort observed source
`cca16bbe67faebddc9be6644b6002eee70be4895` and was sealed at
`c197096c475af70a631e39e026af71c1e60c8ec2` in 162.25 seconds.
It is preserved in the ordinary PR65 ancestry; the current integrated artifact
continues to name its own observed source above.
An earlier standalone provenance cohort observed source
`a68db90f995c1d3317c19acb0b6dcdf63cd21b0e` and was sealed at
`c8c8c2d2ab14cd93b677a87c19903eff519a79c7` in 229.33 seconds.
The earlier 187.06-second cohort observed source
`90228b35015f124a242345e10c4e8557289314fa` and was sealed at
`f1e83dc3ca6014d6fae3cea119ce1a521f33c277`; those historical observations
preceded the output-envelope nonemptiness constraint and do not certify it.

The common `revisionProvenance` envelope replaces the separate public
attribution and change-context fields. Private recovery-store format 4 refuses
older formats before claim cleanup or other recovery writes. Ordinary incompatible
files remain byte-identical on refusal; necessary SQLite hot-journal recovery may restore
physical bytes before metadata is readable and BDP startup is refused. Refusal
cannot silently reseed an existing database; there is no automatic migration. Format 4
adds exact installed-artifact capture and checks capture/inventory before claim cleanup; this also rejects existing
nonattesting development-facade stores. Preserve old stores for any separately
planned migration. Content-derived adapter revisions use the new projected
record bytes and are not relabeled as earlier revisions.

The private Transactional owner uses format
`bdp-private-transaction-provenance-5` and identity policy
`transaction-revision-provenance-4`; it refuses incompatible stored identities
before recovery maintenance. The development authority uses incarnation
`bdptest-development-2-revision-provenance`. These boundaries preserve the old
stores rather than reinterpret their prior-envelope bytes. Atomic Resource
mutations, alias witnesses, sequences, retained receipts and recovery have
component tests; Transactional HTTP serving and full required-profile evidence
remain unfinished. Read+Update diagnostic runs remain `claimEligible: false`.

Real-bd fixture provisioning now separates every consecutive Bead creation by
more than one second, matching the accepted baseline's timestamp granularity.
The original ordered readiness oracle is preserved. A measured same-second D/J
counterexample exposed the old seed's incomplete spacing; corrected real-bd
controls check both persisted creation order and the returned readiness order.
A separate controlled-clock seed test checks this setup contract without claiming
to implement or certify bd's readiness semantics. These are fixture corrections,
not changes to the domain comparator or protocol collection-order requirements.
The harness binding now includes the actual seeder source. This finite source list
records its identity; it does not establish transitive closure or automatic
current-harness drift rejection. Fresh generation and independent re-derivation
remain required. The spacing assumes ordinary clock progression, and existing
seed/command deadlines remain unchanged. Both concurrent-seed callers now abort
the sibling and await settlement of both seeds before shared-root deletion,
preserving the original failure. Seventeen focused lifecycle, spacing and publication
controls cover the real helper and discriminating no-cancel/no-drain failures. On the ordinary
POSIX test path, an independent owner records verified process identities before
releasing the driver and owns bounded fallback cleanup. Controls include actual
client/driver loss, success followed by a hang, and excess output after an
acknowledged success; fallback rescue cannot turn a failed subject green.
These controls do not establish Windows behavior, whole-host loss containment,
simultaneous loss of every owner, or cleanup of escaped/unkillable descendants.
Successful Read observations remain separate from this failure-path evidence.
The integration test run exposed an inherited exists-before-JSON race in lifecycle
receipt publication. The two remaining direct publications now use sibling
files and atomic rename, matching the driver identity record. Three deterministic
controls execute the actual generated publication statements and reject direct-write
mutants at the reader-visible prewrite boundary. This establishes complete process
visibility on the tested filesystem, not power-loss durability. Native and actual
Claude review are complete, including Claude's third-record coverage suggestion.
The original failed run and its eventual cleanup evidence remain retained.

The current Read projection covers 47 sealed definitions, of which 46 are
reachable from the Read parser and manifest roots. Its digest is
`bd7da0fc3f8082e0bfb6f4969c04409f2a610e12408dbc6a0bd14b4b351127cc`.
Coverage checks never choose digest inputs or turn old artifacts into new evidence.

The runtime components introduce no write capability grant. Lossless carrier and
numeric admission, complete Scope preflight, six Resource operations, alias
operations, durable single-owner SQLite state/recovery, owned-claim release and
exact semantic-value encoding are implemented. Member identity now pairs exact lossless
input with captured reference witnesses, numeric execution input and versioned
resolution metadata. Startup owners can visit installed Types and retained outcomes
row by row; alias diagnostic limits have a shared readiness check. Dependency
preparation now shares captured creator facts with normalization through a paired
private token. The existing codec format is exported, and each store exposes its
immutable canonical Scope. Member execution now composes these interfaces with
real Resource/alias evaluation and atomic outcome retention. It guards the original
carrier, principal/Admission/Scope pairing, transient dependencies, exact identities,
captured aliases, versioned outcome/creation metadata and retained fingerprints.
Permanent failures retain their disposition after rollback; transients release the
owned claim. Component tests use explicitly provisioned stores and scoped contracts.
These components do not implement complete startup qualification. Property validation
receives confirmed diagnostics through one aggregate actual-byte/count budget;
this does not establish bounded compiler internals or a complete offline schema installer.

Retained replay compares exact identity without re-execution or renewal. Current-view
disclosure checks the retained Resource postimage, preserving old inline Links and
using current state for distinct local endpoints. A forbidden replay preserves the
original success and its private creator binding; conflicts cannot acquire that
binding, and equal expired creators resolve through successful tombstone metadata.
The startup outcome consumer checks retained envelope/Problem shape and diagnostic
bounds but cannot inspect key metadata, fingerprints or expired normalization provenance.
The completed source correction guards retained Problems for replay in either
carrier, checks successful expired witnesses, rechecks the original principal and
limits context capture to expiring reader methods. Regression controls distinguish
aggregate capture/replacement and separately validate terminal retention clocks.
These defensive checks do not establish arbitrary callback containment.

Resource evaluation now captures an authority clock callable and observes one native
context instant after timestamp-independent preparation, before final checks on the
actual subject/source/inline postimages. This conditional logical commit instant
requires the retained exclusive single-connection synchronous store owner and immutable
member-turn inputs, policy and contracts; success escapes only after real COMMIT.
The member executor passes the captured clock callable into this path and observes
terminal retention time separately after outcome/metadata preparation. Neither
observation measures subsequent filesystem durability completion. The clock rejection
sink does not establish arbitrary callback purity. No-op versions and unchanged inline
Links preserve their previous context. Sequence tests now distinguish admission without
clock sampling, separately scheduled member turns, late context observation and terminal
retention. These observations
do not qualify production callbacks or authenticated ownership.

The shared member normalizer now treats omitted and empty context input equally,
while retaining meaningful null/string states and the original execution input.
This existing-law correction changes old explicit-empty identity fingerprints even
though the encoder grammar and metadata format remain unchanged. Affected or unknown
stores need new/unaffected provenance or separately reviewed compatibility before
using corrected equality. No migration or historical-population replay readiness is
established here. Member and internal sequence execution wire admission, context clocks
and terminal retention together; production owner qualification remains a gate. Tests
do not qualify mutable or hostile callbacks, authenticated principal provenance, full
installed contracts or configuration/retention agreement.

The conformance transport now supports exact raw HTTP/1 body bytes, ordered repeated
headers, configured credentials/routes/caps, and bounded cancellation/cleanup with
truthful write states. Manifest version 2 and report version 4 receive that path;
version 1/report version 3 behavior remains covered by legacy regressions. Missing
exact CORS observations are harness failures, while safe response outcomes remain
visible. Diagnostic raw runs keep claimEligible false and do not grant write
conformance or arbitrary programmable-executor confinement. The current Read
cohort continues to use its existing version-1 manifest.

The internal sequence owner admits all original keys before scheduling, executes one
real member per later turn and projects each result before advancing. A completed
creator prefix stays private. Referenced Node scheduling supports independent
maintenance and graceful drain; delivery observers do not own admitted work.
Fault controls cover stale callbacks, cleanup counts and nonrecursive fenced drains.
Emitted-process crash/reopen tests preserve the durable prefix, recover exactly
the unexecuted claims and retry through real retained outcomes. Controlled fixtures
and scheduler barriers retain their stated limits. Maintenance scans all key rows,
including permanent tombstones; no aggregate memory or pass-time bound is claimed.

The private dynamic Read component now reads current Resources, properties, Types,
collections and aliases through one synchronous owner entry and captured authorization
and Scope configuration. Resource and properties observations retain the same
captured authoritative Resource revision. Hidden Type conformance and descriptor
publication remain separate. Current alias lookup and retained mutation replay
remain distinct. A shared request kernel preserves static Read receiving behavior;
the new plane strictly snapshots its own request input.

Component controls cover real committed R2 before R1 delivery observation, current
aggregate replacement, deep owned-Link coherence, immutable Problems, required
request fields, genuine signal cancellation and error origin. Retained pagination
shares global state, byte and node budgets; positions are capped per snapshot.
Capacity pressure can refuse a new retaining page while admitted cursors and
ordinary point reads remain usable. These bounds do not constrain full transient
closure/parser work or establish a production latency limit.

The private S5/Read coordinator now combines actual scheduled Member execution and
principal-bound Read on the same qualified synchronous owner. S5 supplies checked
Scope identity, inert lifecycle inspection and a direct expiring S6 reader callback;
the Read result envelope is created only after that callback returns. Common entry
guards cover Member/Read callbacks and the actual idle pagination timer. Joint close
stops admission, disposes Read pagination and waits for the real admitted Member tail
and both fixed component completions. Invocation faults retain separate bounded
evidence; they do not replace genuine completion or establish a timeout guarantee.

Actual bridge controls cover all thirteen G11 groups, including five committed
prefixes, R2 before awaiting R1, shared current aggregate policy, timer reentry,
close at two of five Members, sticky Read fences and recovery, constructor cleanup,
and original/derived rejection ownership. The corrected controls additionally
discriminate owner-origin synchronous refusals during automatic drain and owner
completion failure before Read invocation failure. Hidden construction-joint
identity and once-settlement remain source-review proofs without a testing hook.

The private S5 handle has unfiltered, expiring StoreReader access. It must remain
inside the qualified exclusive owner; an HTTP/adapter seam must not expose it or
assume the principal-bound Read plane's visibility policy applies to that handle.
Checked Scope identity and contained callback guards do not qualify sole ownership,
immutable authority inputs or a complete authenticated service. Existing Read cohort
evidence still tests its named current targets; it does not establish a served
dynamic Read or ReadUpdate profile from this private bridge.

Production authority, full startup/engine qualification, server HTTP/auth/configuration
integration and executable ReadUpdate evidence remain separate gates. The internal
owner does not establish actual transport disconnect handling or served write authority.
The approved new-alias retry behavior is implemented as an internal component:
original alias locators retain their recorded targets or misses, while a previously
unrecorded locator resolves once in each retry turn for identity comparison only.
Original disposition and successful tombstone witnesses remain unchanged; current
Resource disclosure authorization still applies. Controls cover repoint/deletion,
distinct misses, equal retained/expired outcomes, operation mismatch, no re-execution,
per-turn lookup/binding behavior and real sequence continuation or fault cleanup.
The existing ReadUpdate catalog row remains unbound; this adds no served capability.
The approved 1/1/8 MiB request/properties/diagnostic defaults now have an explicit
reference configuration resolver. The private numerical receiver validates jointly
feasible captured bounds, and the create-only numeric adapter supplies complete
properties-relative locations before byte accounting. An owner-only compatibility
helper checks live own-properties and every retained diagnostic array after lawful
caller-owned expiry. Tests preserve old numeric locations and exact retained bytes
through reopen/current replay, and distinguish nested S5 read rejection without
fencing the owner. This does not enforce requests, settle the held update-location
convention, qualify installed emitters, require every startup path to scan, or
bound retained successful postimages and complete response envelopes. Those remain
production owner/installer/HTTP qualification gates. Local crash and evaluator tests
do not establish a complete served profile.
Private contract-artifact ingestion now captures exact submitted bytes into immutable
candidates, validates closed Type Descriptors and complete Type dependencies, and
records a deterministic URI-and-byte digest. Type-conformance indexing is iterative
with explicit administrative bounds and frozen work counters; ordinary Read callers
retain the minimal structural interface and add no hidden limits. Raw schema input
is checked only for UTF-8, lossless JSON syntax and configured admission bounds.
It is not compiled or qualified for instance validation. Tests cover exact numeric
conversion for descriptor fields, bounded traversal, nested immutability, dependency
failure isolation, duplicates and exact budget boundaries. The full source council,
finite corrections and independent correction review are complete. This private
candidate is not an installed registry or a production ownership/ready certificate;
full evaluator qualification, root openness, retained population checks and
startup installation remain unimplemented here.
The private schema-resource graph now indexes bounded Draft 2020-12 resources,
anchors and references while retaining exact numeric tokens and source locations.
It resolves static references and dynamic initial targets without evaluating instances.
Dependency-load containment, built-in aggregate integrity, origin metadata and safe
budget bounds are covered by source review and discriminating controls. Private
policy revision 2 has an explicit source-review tripwire; it is not runtime source
identity or proof of complete transitive closure. The pinned corpus retains 462
schema groups: 444 indexed and 18 named private-subset refusals. Structural locks
exclude retained values, so they do not establish corpus-wide losslessness or
schema validity. The graph slice itself evaluates none of the 2,322 instance cases.
Missing $schema uses the private 2020-12 default; legacy additionalItems and bare id
remain opaque. Complete source council and bounded followup reviews are disposed.
This graph is not an installed registry, complete JSON Schema evaluator, production
engine adapter or served capability; those remain separate implementation gates.
The private instance evaluator now applies a bounded static subset over this
graph, using exact decimal comparisons and invocation-local memoization.
It preserves successful occurrence paths and distinguishes evaluated results from
named compile/instance refusals. Diagnostics carry an explicit completeness flag;
complete annotation output, including escaped values and empty arrays, is charged
before exposure under private policy bounded-annotation-output-2. Raw coefficient
work and normalized retained width remain separate. Static contains/minContains/maxContains
evaluate every array element, compare exact counts and retain ascending matching-index
annotations, including empty arrays. Failed trials and failed branches do not leak
annotations or parent diagnostics; generated indexes and success links are charged
before retention. Static unevaluatedProperties and unevaluatedItems now inspect
only locations not covered by successful same-instance evaluations. Immutable
coverage summaries propagate through static references and applicable branches;
failed schemas export no coverage. Container, entry, candidate and traversal work
are charged, including discarded work. Already-invalid parents follow an explicit
private diagnostic/work convention, not a universal JSON Schema output rule.
Content keywords now retain exact immutable annotations for string instances:
contentMediaType is not parsed or certified, and contentSchema is annotated only
with contentMediaType in the same schema object. Absent encoding implies identity
encoding without synthesizing an annotation; bare contentSchema is ignored.
Embedded content is never decoded or validated. The existing graph still indexes
contentSchema and preserves reference/refusal closure. Private content policy
annotation-only-content-1 is separate from the unchanged output policy revision.
Static recursion is admitted when every cycle descends through a finite JSON
child: properties, patternProperties, additionalProperties, prefixItems, items, contains,
unevaluatedProperties or unevaluatedItems. The qualifier first discovers the
reachable evaluation graph, then proves that retained non-descending edges form
a DAG. Same-instance and propertyNames cycles remain conservatively refused;
unreferenced reserved definitions do not create evaluation edges. Qualification
uses bounded iterative work, logical storage, states and frames; the existing
runtime and output-budget policy remain unchanged. Private evaluation stage5
records this expanded subset, independently of graph/output/content policies.
Bounded pattern assertions now use a Unicode-aware, case-sensitive, unanchored
regular subset with explicit parser/compiler stacks and a finite-state matcher.
The private policy bounded-ecma2020-regular-subset-1 fixes 4,096 UTF-16 source
units and 4,096 compiled instructions; these are profile limits, not caller limit
keys. Every supplied declaration is qualified, including unused declarations;
trusted builtin patterns are registered only when reached. Each matcher invocation
charges cumulative logical scratch of 256 + 64 times its instruction count,
including misses. Other work and allocation limits may refuse earlier; this is
not a peak-heap guarantee. No native backtracking engine is invoked.
PatternProperties uses the same bounded matcher for object names. All matching
subschemas apply, including overlaps and adjacent properties. Recognition excludes
matching names from additionalProperties even when their subschemas fail; only
whole-keyword successful coverage feeds unevaluatedProperties. Empty maps emit
an empty matched-name annotation on objects, and nonobjects are unaffected.
Compile-owned immutable programs and invocation-owned matching state preserve
repeated references, strict child recursion and complete output accounting.
Dynamic-reference evaluation now specializes immutable first-binding contexts
before evaluation. Runtime memo identity uses the specialized state while
annotations and locations retain original schema identity. Termination is proved
on the expanded state graph; non-descending cycles remain refused. Private
evaluation stage5 records this bounded subset, not full dialect conformance.
The final corpus accounts for 1,386 official-validity comparisons, 859
annotation-policy outcomes, 19 evaluator refusals and 58 graph refusals.
Exactly 41 fixed official dynamic cases now compare; all 2,281 other complete
rows and 2,204 prior evaluated counter maps remain unchanged. The final 2,322
rows match the frozen source observation. Prewritten D1–D8 logical budget
controls passed unchanged; these are not peak-heap guarantees.
Native source review and independent correction review approve this source.
Actual Claude source review found two low issues: a missing discriminating
ready-stack budget test and a missing resource identity/index invariant.
Correction commit 8ad8bf0a addresses both; actual Claude correction review
completed with no findings. The new test rejects a mutant deleting only the
ready-stack bound. The invariant uses the existing work charge, preserving all
2,322 corpus records and counters byte-for-byte. Historical failed review
attempts remain retained; Gemini is excluded from the current review matrix.
Source commit 8ad8bf0a generated fresh Read evidence; its artifact/constant child
4cca889c passed all nine local gates, including 7,469 tests with zero failures
or skips, build, typecheck, lint, formatting, boundaries, smoke, readiness
preflight and evidence verification. The genuine Read cohort records 89 passes,
9 not-applicable rows and eight unchanged explicit qualifications, preserving
the packaged/in-process distinction. Its generator identity remains 8ad8bf0a,
not the later evidence child. Exact source maps and tool pins remained stable
through each run. Original failures and review limits remain retained. PR #54
subsequently passed exact-head hosted checks and merged ordinarily at
`8a918e90d4b72973bce760bcc88b1d5325dc5dfa`; this does not imply downstream
activation.
Unicode property escapes, full installation and production engine/receiver
qualification remain open.
Format retains its annotation policy; no held HTTP Content-Encoding ruling is
inferred.
This module exports no installed receiver or served write capability.
Resource validation now prepares complete installed endpoint prerequisites before
value diagnostics, applies effective properties before endpoint constraints, and
then reaches Scope aggregate checks. Generic visibility and unavailable-Type
failures retain their earlier stages. Controls distinguish a later unavailable
endpoint closure from an earlier mismatch, attempted revision allocation from
rolled-back state, and actual S6 failure retention through close/reopen. This is
an existing validation-order correction, not complete installed-engine or served
write-profile qualification. Per-address callback memoization remains outside
this change.
The authority must also qualify worst-case patch work under its actual finite
request and Resource bounds. An early patch-limit shortcut cannot bypass earlier
postimage validation or authorization; no new limit or refusal order is selected.
Storage format 4 uses an application-registered JSON syntax function for writes
and integrity checks, preserves deep JSON bytes, and refuses prior formats
before recovery writes. Generic logical SQLite restore is not a supported import.
The client now supports fresh Read+Update discovery, all eight singleton operations,
sequences, existing Read navigation and explicit current alias lookup. The shared
Read session preserves legacy errors, request URLs and continuation ownership;
caller timeout/abort releases an uncommitted lease before reuse, and successful
continuations commit at final delivery. Direct Type Descriptor GETs permit ordinary
HTTP caching; inventory/data, alias redirects and received Problems retain their
reviewed protections. Client transport keeps bounded byte ownership, selected HTTP
metadata, Scope-confined credentials and no-follow alias handling. These checks do
not establish authority admission, retained mutation identity or write conformance.

Evidence claims live only in `docs/design/evidence/read-cohort/read-v1.json`,
verified by `pnpm evidence:verify` under `packages/conformance/matrices/README.md`.
Runner reports keep `claimEligible` false by construction. Generic client and
fixture-publisher checks are not independent target-authorship evidence;
optional CORS/absent-limit branches retain their documented limits.

G1–G5 evidence boundary (2026-09-10): the shared negotiation, conditional-response,
HEAD and scalar/duplicate-member corrections and their 49-plan observations are
preserved. The History successor also exercises the current controlled Read
problem inventory. The HTTP fixture family remains illustrative. Read observations
do not establish Transactional mutation, retention/replay, concurrency or
persistent-consumer erasure behavior.

History wire integration (2026-09-10): `HISTORY_VALUE_SCHEMA_REFS` and a separate
write-root registry record the additional parser surface. Retained-address,
erasure, authorization and context semantics still require actual History
implementation and observations. No target may advertise History from these
artifacts alone. No historical artifact has been rehashed into new evidence.

Transactional #20 merged at `741829b6423ed70fd23676576459ad9f6215d027` and
History wire #30 at `1fe8cf32afabd02ca62d86548409f82dd756e357`, both with green
merged-main CI. This successor preserves their ordinary merge ancestry and every
reviewed foundation source. PR #54 is merged; its dynamic-schema evidence and
reviews remain historical provenance. The walkthrough branch incorporated that
main head with an ordinary merge, preserving its four reviewed demo files unchanged.
It adds the inherited lifecycle publication correction described above.

Final walkthrough source `17bbf7724c482d37c102221d52b93170f141c328` generated the
current genuine Read cohort. Its artifact/constant child
`53e62e9cf43b8fc98308a531c1b263823f1ebc4b` passed all nine local gates, including
7,476 tests across 104 files with zero failures or skips. All four walkthrough
tests executed, including the pinned real-bd path. The 2,322-row schema corpus,
including dispositions and counters, remains byte-identical to the historical
final observation. Tool pins and all 502 tracked source paths matched the exact
commits; the later STATUS-only reporting change is not misidentified as the gated
head. Native and actual Claude review findings are addressed.

An earlier generation attempt hit the unchanged real-bd matrix's 90-second test
limit. Its failure and private cleanup evidence remain retained; the precise cause
is unresolved. An unchanged focused matrix then passed 15/15, followed by the
successful fresh generation and nine gates under the original deadlines. No timeout
was enlarged to obtain this release proof. Exact hosted checks and the release
decision for the walkthrough remain open; no downstream activation is implied.

The walkthrough shows dependency Links and readiness through BDP HTTP and the
packaged client. It does not exercise dynamic schema validation, the new Beads
graph rows, linked Memories, History traversal or served writes. Existing Read
qualifications and numeric-model, Encoding and NM4 holds remain unchanged.


History client and walkthrough integration (2026-09-20): the additive Read-profile
body client supports exact historical Beads and Links plus explicit versions-page
continuations. Opaque revisions are encoded once; continuation ownership, selection,
limits, cycles and lifecycle are checked without inventing cross-page ancestry or
snapshot rules. Unexpected body inspection faults remain separate from lifecycle
and protocol Problems. The default Read+Update session behavior is preserved.
This does not implement History HTTP metadata, HEAD/cache/CORS behavior, Lineage,
a retained-history backend, or an advertised History capability.

The [controlled History walkthrough](docs/history-client-demo.md) sends seven real
HTTP requests through the actual SDK and reports five observations: two versions
pages, an exact old Bead, a separately selected old Link with its opaque target pin,
and revision-unretained without retry or current fallback. Its source-defined
responses are deliberate fixture data. Nine acceptance tests cover the successful
walkthrough, startup cancellation, original failure identity, fresh output ownership
and artifact publication before PASS. Actual Beads managed graph persistence is a
separate demonstration; this fixture does not connect retained History to Beads.

A failed first reseal exposed a missing total cancellation/drain path in the real-bd
matrix test. Its reviewed correction preserves the 90-second work budget, propagates
one signal through all phases, waits for work settlement and attempts every cleanup
step before reporting failure. The 180-second Vitest emergency bound reserves a
separate 90 seconds for cleanup. Monotonic phase diagnostics identify future stalls;
the original slow phase remains unknown. The helper bytes are now included in the
matrix harness binding. Focused controls and the actual matrix passed; the failed
run remains historical evidence, not a successful observation.

The clean combined source and evidence child above passed all nine local gates:
7,566 tests across 108 files, zero failures/skips/todos, build, typecheck, lint,
format, package boundaries, executable smoke, readiness preflight and evidence
verification. The 2,322-row schema corpus is byte-identical to the preceding final
corpus. All 89 Read pass rows, nine N/A slots, eight qualifications and the existing
self-certification distinction remain intact. These remain Read observations and
do not grant History or write-profile conformance.
