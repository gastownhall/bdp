# Optional BDP extensions

All three extensions provisionally target 0.1.0. Each evolves independently under the [target version policy](packages/README.md#target-version-policy). These files create no obligations for existing BDP implementations or release gates.

| Draft | Proposed conformance unit |
| --- | --- |
| [Local transports](local-transports/v0.1.0/src/transports.lumen.md) | One channel, platform and role at a time |
| [Remote](packages/remote/v0.1.0/src/remote.lumen.md) | Client-owned personal registry |
| [Client authentication](packages/authn/v0.1.0/src/authn.lumen.md) | Authentication provider and each advertised method |
| [CLI bindings](packages/remote/v0.1.0/src/cli.md) | Informative client design and examples |

## Governance and provenance

Proposed policy for review. [Base BDP governance](../specs/README.md#governance-and-provenance)
remains independent. An extension defines obligations only for implementers
claiming its named version, role and options. It cannot override BDP or
require additional bootstrap from other implementations. A local channel
claim alone confers no network HTTP qualification.

### Ownership and decisions

Each extension names an owner and editor. The versioned manifest identifies
the normative sources, informative examples, dependencies, supported roles,
activation, fallback and compatible BDP range. Relative links and examples
do not silently import requirements. CLI examples are informative.
Defining syntax for a name in a reference does not, by itself, require a
specific registry implementation.

| Transition | Evidence and decision |
| --- | --- |
| Draft to candidate | Editor records scope, review by a Protocol reviewer and an independent implementer for each role, corpus review and positive and negative controls. Security review covers authentication and trust changes. |
| Candidate to stable | Independent implementations replay the applicable cases successfully. Resolve normative conflicts and obtain release owner approval. |
| Supersession | Retain prior records. Link the replacement and explain compatibility and migration. |

Record actual reviewer names, decision, date and review link. The release owner records appointments before candidate review. Moving an extension into BDP requires separate base review.

### Versions and immutable evidence

Choose a [target version](packages/README.md#target-version-policy) before
authoring. Increment major for breaking requirements, minor for compatible
additions and patch for editorial fixes. Draft and candidate directories can evolve. Pin every draft
or candidate claim to the exact full commit SHA, even when it also names
a tag or label. Freeze a directory only upon stable promotion. Extension releases never move
a BDP tag, base manifest or imported package pin implicitly.

Keep evidence in a separate record so a source never hashes itself.

| Record | Required provenance |
| --- | --- |
| Extension | Stable ID, exact version, status, role, options, source commit, manifest SHA-256, generator version and artifact digests |
| Dependencies | Tested BDP version, source commit, manifest digests and exact imported authorities, separately from declared compatibility |
| Execution | Implementation and binary digests, runner revision, corpus revision and digest, fixture and launch profile digests, platform, case outcomes, result digests and limitations |

A Model package revision needs its own immutable absolute authority URI.
A launch address, extension ID or directory cannot establish package authority.
An extension that only defines a transport needs no package authority.

### Conformance claims

Map each requirement to responsible roles, qualified case IDs, expected
outcomes and gaps. Include refusal cases. The [Core policy](../conformance/GOVERNANCE.md)
governs Core separately. Claim conformance only when every applicable mandatory
case passes and all normative obligations are met. Report skipped, blocked,
synthetic and interop-only coverage explicitly. Never transfer scores between
channels, roles, packages or revisions.

## Placement during the current release

For now keep the entire v0 HTTP surface under `specs/src/` and leave Operation in place. Keep Protocol, Model, Core and Stdlib under [specs/src](../specs/src/). Leave Annotation, Issue, Memory and beads-common in their current locations with existing pins and build paths. Do not migrate or duplicate existing package sources during this release. Put new independently governed packages under [packages](packages/README.md). Keep transport bindings separate from packages. The declared distribution governs common and product packages wherever their sources live.

## Conformance pilot

V3 requires an adapter and an explicit offline registry of reviewed conformance/index.json files. Each index pins schema version, qualified case IDs, clauses, relative paths and digests, fixture names, required capabilities and wire profile. Reject duplicates, path escapes and unknown versions. Corpus data never selects code, arguments, sockets or plugins. An operator-owned launch manifest binds fixture names to verified binary digests, arguments, working directory, allowed environment, endpoint and disposable state.

First qualify the channel. Exercise real HTTP/2 child sessions and HTTP/1.1 over owned Unix sockets separately. Preserve encoded paths, repeated headers, raw bytes and stream boundaries. Check concurrent streams, cancellation, flow control, timeouts, EOF and child reaping. Then run Protocol discovery at root and mounted paths before package cases. Specify authority, scheme and link resolution before grading. Never follow links off channel.

Pilot a shared show and list plus a guarded update with rollback in a disposable store. Inject the session into request executors and reuse graders on captured observations. A blocked channel blocks dependent tests without scoring them. Report Protocol and package verdicts separately per channel, role, implementation and fixture. Record lifecycle, effects, cleanup, failures and skips. Use sanitized synthetic traces for secret-bearing tests. Reserve conformance claims for complete applicable mandatory coverage.

## Version layout and regeneration

Each target owns its hand-authored contracts in `src/`, checked-in derivatives
in `generated/` when applicable, and offline data under `conformance/`.
The manifest lists distribution inputs and outputs relative to this directory.
Sources govern meaning. Never edit derivatives by hand. A prose-only transport
has no generated directory. An operation index is a finding aid, not an
installed package or evidence of interoperability.

Run `python3 scripts/check-extensions.py --write` to refresh operation indexes, callable catalogs and the [CLI appendix](packages/remote/v0.1.0/generated/cli.md).
Review the diff, then run `python3 scripts/check-extensions.py` as CI does.
The checker uses `lumen-md-extract.py --lower` and `lumen-to-callables.py`. Pin all scripts at the exact tested repository commit and record the Python
version. Keep the generator used for a stable target available at that pin.
Use a new version directory for later changes. Case digests require explicit
review when fixtures change. The pilot indexes describe scenarios, without
an executable runner or a claim of complete coverage.
