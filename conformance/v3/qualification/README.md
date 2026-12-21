# RC7 independent qualification

**Open.** The spec determines the expected behavior. A Go test supplies
a scenario. A match between two providers alone cannot establish correctness.
Keep the original result when a new pin arrives. Close a discrepancy only
after independent replay. See the [register](DISCREPANCIES.md) and
[Issue instructions](../issue/README.md). The [storage comparison](STORAGE.md)
records the separate cross-provider Memory and guard exercises.

## Beads 83fec9ee retest

The [matrix](rc7-361.tsv) now includes three more independent selections.
All 237 earlier default passes held and all seven earlier failures passed.
Across the three selections, 263 distinct cases passed, 98 were untested
and 12 of 25 Issue paths had a pass. The unchanged PostgreSQL d9629977
capture shares 240 default passes and 259 passes across the selections.
These are intersections of case IDs. Each Beads command exited 2 because
it skipped cases. RC7 qualification remains open.

| Selection | Pass | Fail | Skip | Inconclusive | Whole GETs with findings | Matching adjacent writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Default | 244 | 0 | 117 | 0 | 0/696 | 258/258 |
| Queues | 12 | 0 | 349 | 0 | 0/10 | 5/5 |
| Metadata | 7 | 0 | 354 | 0 | 0/25 | 13/13 |

Use the [Issue runner](../issue/README.md) at 56130381 with a fresh
disposable Dolt setup for each selection. Regrading all five captures
at 5f690994 reproduced the reports byte for byte. The two binding runs
each passed three cases and skipped twelve, leaving nine distinct binding
cases untested. They are outside the 361 cases.

- Beads source `83fec9eecaf25937b131d146e5001b0dc9ba6bae`
- Binary SHA-256 `2416dc22ce9f9124b6353b148d9ee0b3ff36c4748f2b326dfc47031488ef5881`
- Snapshot manifest SHA-256 `ffd5072a8279d30cd1633c50ce87f369b6891227b2715b9b16a0f3ab068153ab`

| Selection | Report SHA-256 |
| --- | --- |
| --bd | `609e5b197cecc8de9314e6f87f08a85f1ce34600e6e2860b33ff48f4fc2333f6` |
| --bd-queues | `447b97ad87a3aa6ddf7a223c3b32506607bb96c3c21602040ba93d57e8de2a0c` |
| --bd-cas | `03c94010ccc0871196ed6e5d7a2b83fa4e365211271c07f1a869f4edc1df0776` |
| --bindings --bd-queues | `d8e520a3359013d2ef3bda1602212f2ab10701b75f057281c45a37e254de9c95` |
| --bindings --bd-cas | `4cac4d6c954f0bc5a2a974ea62c546c806b886e313a26d65f74c76fb4e97f150` |

Separate inventory checks matched 53 of 73 Common members. All 23
advertised types and 35 operations matched their point GETs. Installed
package maps remain unverified. The [register](DISCREPANCIES.md#beads-83fec9ee-and-postgresql-upgrade-retests)
records the Policy fix, open Memory receipt failures and focused PostgreSQL
upgrade result separately.

## Replacement builds on the 361-case inventory

[Per-case results](rc7-361.tsv) preserve each selection. The two
full profiles at 35bcddd6 and d9629977 share 233 passing cases. Neither qualifies RC7. Whole-read
and immediate write comparisons inspect the same captures independently
and do not add scenarios to the totals.

| Provider and selection | Pass | Fail | Skip | Inconclusive | Whole GETs with field findings | Matched adjacent writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Beads 67597b03 | 236 | 8 | 117 | 0 | 1/691 | 252/252 |
| Beads 35bcddd6 | 237 | 7 | 117 | 0 | 1/691 | 252/252 |
| Beads 35bcddd6 queues | 12 | 0 | 349 | 0 | 0/10 | 5/5 |
| Beads 35bcddd6 metadata | 7 | 0 | 354 | 0 | 0/25 | 13/13 |
| PostgreSQL d9629977 | 345 | 8 | 8 | 0 | 999/999 | 377/377 |

Both Beads builds retained all 185 previous default passes. The newer one
also passed filter-updated-after. Across its three selections 12 of 25 Issue
paths had a passing case. PostgreSQL retained all 340 previous passes, gained
five and covered 22 paths. Its eight raw failures include one unsupported
optional predicate, three force cases without authorization, one missing
actor fixture and three calls to absent operations. See the
[retest register](DISCREPANCIES.md#replacement-build-findings) for details.

On the separate 15-case [binding supplement](../issue/README.md#exercise-issue-argument-binding-separately)
PostgreSQL d9629977 passed 15/15. Each Beads build passed the three
ready-count cases and the three metadata cases in independent runs, each
excluding twelve scenarios. Nine distinct cases remain untested on Beads.

Use the [Issue runner](../issue/README.md) at c91f4459 for the default
Beads captures and queue selections, 42c0cf65 for PostgreSQL and the
binding supplement, and f2455320 for Beads metadata selections. The
361-case digest below is unchanged. Use the reviewed ffd5072a combined
snapshot for Beads. These private engineering binaries are identified by
digest so later builds can be tested separately.

| Build | Binary SHA-256 | Default report SHA-256 |
| --- | --- | --- |
| Beads 67597b03 | `b08cb17c9ee97b155b6999296ef94205c3cd81d33fcf7467eb091c1e80d338b3` | `93ef2fc1473e81f71573929dad95c155a20423da0a0bbbeb4289a1d11bc3d7db` |
| Beads 35bcddd6 | `a0941b8f53a3ada6e05189029de777879a3ff081b6643007e595fe3534d3cfc5` | `f5fabbe36f98e9ac4a9a429d52a129bef902569db90ecf50e32f39337e0b571a` |
| PostgreSQL comments1 | `d9629977558c8ae8b1f7dcfbacb7bc0d18b13c6de64eebfe02ef3f9c2443ade7` | `e38173fe83e2dc048127548766cc957d0cb03696421bcacf29a0420007e81399` |

The queue and metadata report digests for 35bcddd6 are
`611e692a9f9028773b4019d4483b69f58c3b6ca8e2e2c293ce7fe190dcdf3b82` and
`11e6e2365dbe0f86c289a7f4101a85258db0e558e220368059e7e36535edaffb`.

## Earlier 361-case engineering comparison

Harness `b2c3f2a5`, regraded at `43134bdf`, corpus SHA-256
`b74429a406eefa0c449878771ec9b948903357495bd83c71cb6d4d66ab5818bf`.
The first four counts grade individual scenarios. The last column is
a separate [whole-read audit](../issue/README.md#check-whole-issue-reads-from-a-saved-capture)
on the same captures. It counts responses, including repeated GETs.
A scenario can pass its assertions while omitting required fields.

| Profile | Passed | Failed | Skipped | Inconclusive | Successful Issue GETs missing required fields |
| --- | ---: | ---: | ---: | ---: | ---: |
| Beads 9fb51a2e, --bd | 185 | 52 | 117 | 7 | 664/664 |
| Beads 9fb51a2e, --bd-queues | 12 | 0 | 349 | 0 | 10/10 |
| Rust PostgreSQL 5a223513, --pg-extended | 340 | 11 | 8 | 2 | 999/999 |

Keep the isolated queue selection separate. The two main profiles passed
181 common scenarios. Across the two Beads selections 11 of 25 Issue
operations had at least one success in a passing case. PostgreSQL had 22.
Neither installation supplies all reviewed domain members.

- Beads binary SHA-256
  `55cf55594a2a444226367b4857884a5121089c20a115f06ee8b4ec5f9a56ae22`
  used combined manifest `ffd5072a`. Reports in table order
  `0eaab0ac7f8a9484bbe8a36a7980197d8176d5b6c38f0c5febdc5ccee86bc633`
  and `9bfc5b668ce651674be568d5015b2deae543c1cc4fbe6ea9d54469f247d663c0`.
  The main profile retains B1 and B2. Both successful-close controls
  failed. The refusals of child and blocker cases are inconclusive.
  The audit separately records 32 unexpected 404s following failed creates.
- PostgreSQL binary SHA-256
  `5a223513158898c95060101da28eed727230b1cf757e2044eed3779ccf65dc9f`.
  Report `974c72a7571324bebee04898e53e88c24d811c2d09504ed30b82d788b32aca55`.
  The eleven raw failures comprise four missing-operation cases (P10),
  two ifAbsent cases (P6), one updatedAt filter (B2), three unavailable
  force overrides (T4) and one unsupported substring condition (T5).
  The latter four need different fixtures. Three unversioned controls,
  three clock-dependent scenarios and two defaults profiles were skipped.

See the [whole-read findings](DISCREPANCIES.md#whole-issue-reads).
No grade transfers to a replacement binary without replay.

## Earlier 342-case installation

PostgreSQL engineering binary SHA-256
`162ec9d8f1bef1362b31445f96f2e359257c8a1602225ee0bfeae9ce454714c3`
matched 61/73 domain definitions under the reviewed index. Missing were
all nine Annotation members plus Issue addComment, advanceMolecule and
sweepIssues. The remaining 18 standard descriptors had identity differences.
Point GET matched every advertised row (29 types and 50 operations).
No live Package maps are available to validate alias installation.

At `9ca4cf00` the 342-case Issue corpus on this binary with
`--pg-extended` produced 302 passes, 30 failures, 8 skips and 2
inconclusive cases. Regrade reproduced report SHA-256
`75bce6cde5455b0d6404ded6078616c99b0c1dbca8499db30e19b5f00e0e94c5`.
The five new close cases and ten Unicode cases passed. The three new
unversioned cases do not exercise this versioned store.

## Engineering comparisons on the 324-case corpus

| Provider and mode | Harness | Passed | Failed | Skipped | Inconclusive |
| --- | --- | ---: | ---: | ---: | ---: |
| PostgreSQL private P8, --pg-extended | 32d2d662 | 287 | 30 | 5 | 2 |
| Beads 85877abc, --bd | 2843b8ca | 153 | 50 | 116 | 5 |
| Beads 85877abc, --bd-queues | 2843b8ca | 12 | 0 | 312 | 0 |

The Beads runs use the f27d1acf snapshot and include the closedAt source
change. The PostgreSQL run retains the earlier source lock. The queue
run uses fresh stores and a separate selection. Do not sum the rows.
No row qualifies the current installation. Retain all earlier results.

- P8 binary SHA-256 `441b83e079cf3253ae485fc16b4de96c2e220d522ea1f7ee4f77015929beaa7e`.
  Report `4247ad12ed735384653a29ec89b394530dd5313adbe298f2ad1c555b03dfb32b`.
  Exactly six gains over M5, no lost passes. Invalid owner, assignee and
  estimate now give 400 then GET 404 on create and 400 with the entire
  previous GET unchanged on edit. Repeat on the integrated build.
- Beads `85877abc7ab418bd657513194b6b9298eee2ef28` binary SHA-256
  `327cb55ca9ec574cac4be25211c8d1997bfceb28df6b04c66fc18425e802aea5`.
  Reports `a98b820876bc1286675370ab1c299fa07bdf0934eb09384bef4a82af489b2354`
  and `9392f4630c3092ae229b4798c44e25cc5b61a7aa01f70c98973e1bf5bf43519e`.
  B6 passed including both endpoints and the four queue Calls. Both
  255-character lambda title controls passed. Unsupported field writes
  and missing subtype support remain open.

## Installation evidence

The combined engineering fixture for `58d2eee6` has manifest SHA-256
`ffd5072a8279d30cd1633c50ce87f369b6891227b2715b9b16a0f3ab068153ab`.
An independent rebuild matched byte for byte. All 13 source files match
at that pin. Offline controls resolve 39 Issue, 25 Memory and 9 Annotation
definitions across three maps. Neither earlier inventory described below
matches any of these 73 exact identities. That indicates incompatible
snapshots and says nothing about the availability of same-named operations.

Add `--packages packages.json` to the identity comparison below. Supply
an array of whole Package GET representations for **all** selected
Issue, Memory and Annotation mounts taken alongside the inventories.
The check validates each complete map independently, including an alias
of an already matched definition. It reports missing packages, key or
target errors and unbound descriptors. Without these GETs, bindings are
untested and reported as null. Bundle mode also checks the fixture maps. The public identity
index contains no local addresses. This does not prove the server can install arbitrary aliases.

### Verify direct imports

For the combined `ffd5072a` profile, add `--import-reads reads.json`
alongside `--packages packages.json` to check direct imports. Without this
option, a passing member map says nothing about the imported definitions.
Use one principal and one installation snapshot. For each domain Package
GET, follow every reference in `body.imports`, preserving its scope and
revision. Record the returned Package under the importing Package's
full local ID and the literal alias. For example, if the Package at
`projects/42` imports Annotation as `annotation`, put that unmodified
JSON response at `reads["projects/42"]["annotation"]`. Include a separate
entry for each mount, even when two mounts share an authority.

If a direct GET returns a Problem, keep its JSON body at that alias.
For example, a 404 at the Core import of `projects/42` produces
`["projects/42", "core", "unverified-404"]` in `bindings.importErrors`.
The checker retains the other results and exits nonzero. The number comes
from the body. Check the HTTP status and Problem format separately.
Under Model `package-visibility`, a caller may see an import identity
without permission to read the imported map. To distinguish access limits
from a missing installation, repeat with a caller who can read the complete
maps or obtain trusted installation evidence.

The checker compares the direct target ID, scope and any requested pin,
the Model envelope, defining authority and package version. It also
compares repeated observations of the same target. An older pinned
Package may have a different binding map from the current one. Omitted
and null scopes both mean local. Use explicit matching scope evidence for
nonlocal reads. Inspect `bindings.importErrors` for mismatches. A clean
result covers direct import identities only. It cannot verify the act
of installation, transitive bindings or the authenticity of a capture.

An ID local to a foreign GET is relative to the service that answered.
When the response omits its scope or gives null, place the unchanged
Package GET in `response` alongside `observedScope` at that alias.
For example, use `{"observedScope":"https://example.org/catalog/","response":…}`.
Record the absolute scope independently from the trusted test setup.
Never copy it from the import being checked. The scope must match the
import and any explicit scope in the response. Keep the original revision.
The checker only reads files and never contacts an imported service.

For #991 and #997 retain separate evidence for installation changes.
On a disposable fixture capture both inventories, each Package map, one
typed resource, a pinned GET when supported and a passing and failing type
guard. Attempt an installation with unchanged authority and a changed
import. Require explicit refusal and repeat the observations against
unchanged bindings and state. For legacy scoped or pinned authorities
require a verified complete mapping or explicit refusal. An absent
installer or upgrade fixture remains inconclusive. Neither provider has
earned migration or atomic rollback credit from static comparisons.

## Earlier extended comparison

Harness `2aa9bfc6`, corpus `d90068a332f9d6f116aa2087ba3826017ed0869ee1441e183a3333a99c596e06`.
The [289-case index](extended.json) pins the seven sources, both binaries,
snapshot where supplied, and graded report digests. Use the [Issue
runner](../issue/README.md) with `--bd` or `--pg-extended` on the replacement
binaries below. Regrading both captures at this pin reproduced each report
byte for byte. The extended capture started before the failed-setup stop
control was added. It completed all scheduled requests. No provider has a
verified matching current installation.

| Provider | Passed | Failed | Skipped | Inconclusive |
| --- | ---: | ---: | ---: | ---: |
| Beads 4701d9cc | 143 | 28 | 116 | 2 |
| Rust PostgreSQL private comparison | 249 | 33 | 5 | 2 |

Both retained 57/57 on the dependency pilot. All eight new contention and
transfer scenarios passed on PostgreSQL. Beads lacks the required workflow
or revision fixtures. Three force cases and one unsupported predicate
contribute to the raw PostgreSQL failure count. Keep the original verdicts
visible while resolving these fixture gaps. See [triage](DISCREPANCIES.md#extended-profile).

## Evidence boundaries

- Integrated BDP source `2bcc5e18b4b3425bd7a6324d6e8e8b5546fcfc52`.
  [Model](../../../specs/src/packages/model/model.lumen.md) defines type
  identity, lookup, ancestry, installation and Markdown. See also
  [Memory](../../../specs/src/packages/memory/rc7/memory.lumen.md).
- With Lumen `8890fdb718c83e2c508cc3bd2ee8cc3be46b3424`, Python 3.11
  and PyYAML 6.0.5, two independent builds using
  `python3 -B scripts/set1/rc7.py --memory OUT` matched. The manifest SHA-256
  was `47af87ebb3bd2987a97ba87454f7a69cce6ac2929d08da48ba26a1713956ad98`.
  Eleven tests in `scripts/set1/test_rc7.py` and
  `node scripts/set1/check-memory.cjs OUT` passed (215 definitions, 26
  representations). The prior 24c63433 build yielded `c04bf5a7`. These
  are offline checks. Do not infer runtime installation from them.
- Beads OSS engineering source `26c952f36642eed1bc00d6229dadc83644552044`,
  arm64 SHA-256 `929a35433931d5ce03e08e79fc47abea8d56b88ed465f60ad662845508b4aa3e`,
  combined snapshot manifest `f27d1acf5151c07f20b980aaf010effaefd7ed94bd05bd03fd3f6c6f879d4d48`.
  Fresh external Dolt, provision mode, index enabled, native and Stdlib
  switches off. Only seven dependency Calls and 18 Memory Calls in those
  two packages. Do not infer support from the number of declarations.
- Rust PostgreSQL `690fc1c5c9c07a547be57dfde1eab44445e6a66c`, arm64 SHA-256
  `728bc3276659a09c85ee3c50cc4839dedbf0d9d194449c90a96dd1aad7c018b6`.
  Fresh PostgreSQL 17 socket-only cluster, `serve --rc7`. Older embedded
  Common definition `09735a43`. No arbitrary installer exercised.

Neither provider demonstrated the same verified authority closure as the
integrated reference. **All live counts are compatibility results.** Require
a verified authority match before scoring a provider for release. Keep
unsupported profiles explicit. A skipped or inconclusive required case
blocks qualification.

## Offline authority controls

Run `python -B conformance/v3/set1_gate.py` from the repository root with the
[service dependencies](../service/requirements.txt). For #991.2 the gate
rejects a staged change to Core's Model import under unchanged Stdlib and
a Model definition inconsistent with the published projection. Both staged
copies have fresh checksums. The original bundle must still validate.

For #991.5 the gate uses the frozen RC6 Model authority and variants
differing only in scope or revision. The current schemas reject those
objects as authorities in a type reference, create or update guard, while
retaining them as ordinary resource references. This covers refusal at
the schema boundary. A live installation rollback, persisted guards,
client migration and explicit legacy mapping still need separate evidence.

## Acceptance checklist

| Criterion | Beads OSS | Rust PostgreSQL | Remaining evidence |
| --- | --- | --- | --- |
| #991.1 absolute URI, exact spelling, absence | URI returned. Relative and legacy inputs refused | Object authority returned | Exact spelling variants, informal adoption, omitted versus null edits |
| #991.2 immutable import closure | Fixed snapshot | Fixed snapshot | Install twice with one changed transitive import. Require atomic refusal and intact old lookup, writes and guards |
| #991.3 identity across descriptors, limits and guards | Policy ancestry works on list and update. Empty type inventory | Declared names disagree with stored names and guards | Verify the complete Model envelope, member, limits and ResourceRef matrix on current pins |
| #991.4 equal names, aliases, rebinding and foreign pin | Foreign property refused, query and count absent | Foreign property refused, case mismatch across reads and guards | Two definitions, two mounts, explicit lookup, historical reads across upgrade |
| #991.5 generation, clients and upgrade | Named remote recall and show work | Descriptor ID became informal | Verify current clients, complete legacy migration or refusal and unchanged RC6 fixtures |
| #997.1 shared type checks | Positive and negative guards exercised | Negative guard works, declared positive fails | Same contract and full read matrix |
| #997.2 storage | SQL row and public Memory agree. Task unchanged. No private key observed | Typed public readback | Existing native project coexistence unverified |
| #997.3 projection and history | Missing, empty and overflow preserved. Invalid null rejected. Unversioned | Values preserved. Historical GET drops derived properties | Both lack title in Markdown front matter. Nullable fixture and protected projections pending |
| #997.4 workflow isolation | Reserved workspace fences native commands | Outside Beads-specific check | Native counts, export, sync, import, bulk writes, restore and old writers |
| #997.5 2.0 comparison | Reserved JSON and fallback columns require decoding and writer isolation | No Beads layout | At close measure scan versus indexed query cost, concurrent writes, fidelity and isolation. Do not assume new columns fix old writers |

The 1.5 design uses a private discriminator, ID, authority and slot states.
The proposed 2.0 layout separates indexed public ID, type identity and the full
body. These are adapter choices. The Model contract mandates neither layout.

## Portable Issue and Core matrix

Harness `10f01300`, corpus `53f2c33ddece6547150f14289a0ddd4dcbdc630ee62a7c8eca9e0fc0c5f5f3b3`.
Use the disposable [Issue runner](../issue/README.md). The count is by
scenario, including setup. Failed setup cannot prove a downstream behavior.
Each row partitions 281 cases. The HTTP pilot is a subset.

| Provider | Passed | Failed | Skipped | Inconclusive | HTTP pilot |
| --- | ---: | ---: | ---: | ---: | ---: |
| Beads 26c952f3 | 142 | 29 | 108 | 2 | 57/57 |
| PostgreSQL 690fc1c5 | 72 | 54 | 153 | 2 | 48/57 |
| Earlier PostgreSQL a87575aea2 | 124 | 2 | 153 | 2 | 57/57 |

The earlier isolated PostgreSQL build carried different package code.
Do not transplant its passes to main. See [per-case results](results.json)
for first errors and skip reasons on the current engineering runs. Run
`python3 conformance/v3/issue/run.py --grade CAPTURE` to reproduce a full
report. A failing full report exits 1 even when the pilot passes.

The full reports were captured with the pre-Annotation contract at the
harness pin above. Regrade them at that pin. The subsequent 0d26ee44
source added issue-comment-author. Neither provider earned Annotation
credit. Use fresh captures for the new source lock.

## Repeatability checkpoint

BDP `3b807243`, same 281-case corpus, Python 3.11.15, arm64 Mac,
PostgreSQL 17.12 and Dolt 2.8.3. Repeat the documented disposable
`--bd` and `--pg` invocations three times with a new save path each time.
Hash the JSON written to standard output, keeping stderr separate.
The runs exited 1 for the known failures. Every per-case verdict was
stable. See [deltas](DISCREPANCIES.md#replacement-builds-on-the-281-case-inventory).

| Provider | Passed | Failed | Skipped | Inconclusive | HTTP pilot |
| --- | ---: | ---: | ---: | ---: | ---: |
| Beads 4701d9cc | 143 | 28 | 108 | 2 | 57/57 |
| Rust PostgreSQL private comparison | 124 | 2 | 153 | 2 | 57/57 |

- Beads `4701d9ccebec9902d3129dcb3b72110c747feabd`, snapshot
  `f27d1acf5151c07f20b980aaf010effaefd7ed94bd05bd03fd3f6c6f879d4d48`.
  Binary SHA-256 `5a6f58bb0d568bf716d7b10958876b26d9c0b303fe3e96abd5590d95ec871836`.
  Report SHA-256 `2f9db889c75efcdf70b9ea738f6a7e68a98b62cda685f9ae086f985802caf2fb`.
  A separate paired run passed all five cases on each of HTTP and CLI.
- Rust `a87575aea2e431cc70fcd671bce2b7e9b532976f` with local Memory and
  graph patches. This is a private binary comparison, without a public
  rebuild claim. Binary SHA-256
  `1aa47f6a75ed3551ff5ab129a5e267acb3b1b62cb14460a3af5a02b8cb2b8c9c`.
  Report SHA-256 `040c183862e3bb61074b2631c94d3bd4c1a0af5552f372b6ce908cb614001771`.

Neither runtime establishes qualification against current RC7 authorities.

## Check current discovery without the compiler

Use the [reviewed identity index](identities.json) with Python 3.11
from the repository root. Supply complete JSON arrays from the two
discovery GETs using one principal and installation.

```sh
python3.11 -B conformance/v3/issue/identities.py \
  conformance/v3/qualification/identities.json \
  917ea0eb85f0cc941aafb776109b98ec0eb3863bf5425a4df222ad5d02d434a6 \
  types.json operations.json
```

This compares the 13 source hashes and 73 domain identities (23 types
and 50 operations). The six additions since the earlier comparison are
Annotation operations. The index omits every installed ID. The same
definition can be mounted at different addresses. Reusing an earlier
URI for changed source does not count as a match.

The index authenticates neither the service nor its operation signatures.
It records the manifest digest for provenance. Checking the index digest
does not verify an external bundle. Keep the full bundle check separate.

### Reproduce the index from the full engineering bundle

The producer used BDP `58d2eee69bc294d7b725e2947a91c536ed347319`, Python
3.11, PyYAML 6.0.5 and Lumen `4560e842bc81054e0bb5cc126d34093f247c661a`.
Generating the bundle requires access to that compiler. With its Python
package on PYTHONPATH and the repository Node dependencies installed,
run these commands from the BDP root.

```sh
out=$(mktemp -d)
pin=ffd5072a8279d30cd1633c50ce87f369b6891227b2715b9b16a0f3ab068153ab
python3.11 -B -m lumen.backends.packages . "$out/combined" --profile combined --expect "$pin"
node scripts/set1/check-issue.cjs "$out/combined" "$pin"
```

The checker compares the index with the generated names, authorities
and sources. It independently verifies package bindings and dependency
tags. Keep the identity index, test digest and these instructions in sync
when reviewing a new combined build. No release or provider installation
is implied.

### Check nested relationship references

Run this additional check with the same bundle directory and independently
verified manifest digest. It reads the three Common member documents and
the relationship definitions offline.

```sh
python3.11 -B conformance/v3/issue/relationship_refs.py "$out/combined" "$pin"
```

**Known failure on the historical bundle.** The command exits 1 on
`ffd5072a`. Of 271 links, one fails to resolve. In the success type of
`issue/addComment` (installed at `sys/packages/issue/comment` in this
fixture), the Comment body’s target names `AnnotationTarget` under the
Issue authority. The timeline operation `annotation/listComments` names
the defining Annotation authority. Matching the member inventory alone
cannot detect this discrepancy.

For a new candidate with the same source and member identities, supply
its own trusted digest. Expect exit zero, no failures and 243 Issue,
24 Memory and four Annotation links. The checker visits BeadType body
schemas and operation parameter, success and failure types. Both Comment
results must name Annotation’s definition even if another package defines
a relationship of the same name. It does not interpret defaults, metadata
or arbitrary JSON as Model types. Changed identities or counts require
review. This check does not update any pin or grade a live installation.

## Compare engineering identities offline

Supply a trusted combined snapshot directory and the independently
recorded SHA-256 of its manifest.json. Save the JSON arrays from successful
`GET /-/types` and `GET /-/operations` over the same mount, principal and
stable installation. Check response status and completeness before saving.

```sh
python3 -B conformance/v3/issue/identities.py "$SNAPSHOT" "$DIGEST" \
  types.json operations.json
```

The command verifies the manifest pin and all three member file hashes,
then compares the known repository source files. It reports unverified
inputs separately. Member matching requires a Model envelope and the exact
declaring package URI, kind and relative member name. Multiple mounts may
represent the same definition. An installed ID can be arbitrary. The
command never treats the address as the relative member name and never
fetches a referenced URI. It exits nonzero for differences, including
unverified sources or members outside the trusted authority set. Review
extra installations separately. This is a strict snapshot comparison,
without signature, transitive closure, limits or runtime behavior credit.

On BDP `e7b7f2ad` the `f27d1acf` combined manifest differed for Core,
Issue operations, Model and Stdlib. It lacked the current Annotation input.
The older Annotation path and an Issue key file remain unverified. The
snapshot contains 67 domain member definitions including 23 types.

| Discovery comparison | Matched definitions | Unmatched | Descriptor rows with differences |
| --- | ---: | ---: | ---: |
| Beads 581e5571 | 52 | 15 | 5 |
| Rust PostgreSQL 3211723c | 41 | 26 | 38 |

Beads matched all 23 domain types and 29 operations. The 15 unmatched
definitions were 14 Issue operations and Memory forget. All five Core
operation descriptors retained legacy authority objects. Rust matched 41
operations. Its 20 advertised domain types differed and the three Annotation types were absent. Issue advance,
comment and sweep were absent. A mismatch is distinct from an absent
resource. These observations do not establish an RC7 authority match.

## Scalar and queue supplements

The [scalar suite](https://github.com/gastownhall/bdp/pull/1067) at
`3f3943c6` and the [queue adapter](https://github.com/gastownhall/bdp/pull/1068)
at `32d2d662` use corpus
`85f4b3ed8f8d3820b73ed62eb7df5c3e6e2102ef0202210374683bf89427f43f`.
These runs predate the separate closedAt invariant. Regrade at the original
pins. The 324 scenarios include the 289 above. Each report reproduced
exactly on regrade. Do not aggregate different provider builds.

| Provider and mode | Passed | Failed | Skipped | Inconclusive |
| --- | ---: | ---: | ---: | ---: |
| Beads 4701d9cc, --bd | 150 | 52 | 116 | 6 |
| Rust PostgreSQL 3211723c, --pg-extended | 281 | 36 | 5 | 2 |
| Beads 581e5571, --bd-queues | 7 | 5 | 312 | 0 |

Both full runs retained the 57/57 dependency pilot. The replacement Beads
binary at `581e557158ed3048c85839180d15b70091359b65` has SHA-256
`d4a2cce4d36929108d050a8ac41423ced103f229b5ea15e7560478eaa1647e50`
and uses the same f27d1acf snapshot. See [scalar and queue findings](DISCREPANCIES.md#scalar-and-queue-retests).

Report SHA-256 in table order

- `840d4f0a566b3404b6a1a48fa90ac95da5e404b1008b170c1abafe48e01e70d6`
- `ff4d091c28a755b033561e55d8f109170a545742de77807e4d2a612c92dea3a5`
- `e89954edf4b00f13face5b201679c7d3cd16c62580ae9ca57cfd8ae0f0368457`

## Dependency input supplement

On fresh disposable stores Beads 83fec9ee and PostgreSQL d9629977 each
passed [35 of 35 cases](dependency-inputs.tsv) across the seven dependency
operations. Neither run skipped a case or reported an inconclusive result.
These are separate [dependency input runs](../issue/README.md#exercise-dependency-inputs-and-exact-ids)
on the engineering binaries identified above. They do not establish full
installation, general workflow support or a new default profile score.

| Artifact | SHA-256 |
| --- | --- |
| Dependency corpus | `0bbc101b69bed4a371faab70454aec6f6f46e6b6da51d4076401558a25412fb7` |
| Beads report | `6d742b65ce33d1d11a7f6bde332d83759b1f215d1a32e817edb6d75b00740cac` |
| PostgreSQL report | `f9ecee4e4d213ec0d62515d4536d09b9848d4df05b7151c457a846e93848b22a` |

For the well-formed reference to a missing source, Beads returned a Reply
fault and PostgreSQL returned a bare Problem. Both returned 404
resource-not-found and preserved the live endpoints. In contrast, all
30 malformed argument cases required a bare 400 invalid-parameter.

## Core edit supplement

[Independent results](core-edits.tsv) cover the
[Core edits on Issue resources](../issue/README.md#exercise-core-edits-on-issue-resources)
selection. Both Beads builds passed nine cases and skipped the three
versioned guards. PostgreSQL passed all twelve on two fresh stores.
The earlier Beads and first PostgreSQL captures came from the pilot
adapter. The published grader reproduced both reports byte for byte.
The second PostgreSQL run and the Beads replacement used the integrated
command. Each report uses corpus SHA-256
`92d6d6a92a852021cf5b8b565124c8066f33cfd84efc8ec69fa51ea82d0e9f60`.

| Selection | Report SHA-256 |
| --- | --- |
| Beads 83fec9ee | `abc31bc06239779f70a3e2bf6c50c3f79d96e75776401c396c9e0d432158b94d` |
| Beads c23b4938 | `095c2f4843971b1544c7a62d6a8870c3e5a745071398cfeeeda6b47ad1cb114a` |
| PostgreSQL d9629977 | `20a2d77da8bebb2a934f8bda9f53388b65c90ce82be0b58f3c6c2dd2ed572856` |

The replacement Beads source was `c23b4938ff068700d0f8921bdb67fe07999f8751`
with executable SHA-256
`5b72fa160e91a093b7be2d65ca109c5b8d556a7a4c9caacbf20a66891640a2f9`
and the same ffd5072a manifest. A separate default Issue replay retained
the exact 244 passes and 117 exclusions of 83fec9ee. All 696 whole reads
and 258 immediate write comparisons passed. The default report SHA-256
was `5a2d7ef344ef6e7a138b29b61fef5b5cf7b392936ee6176ecbf673c2a9c83c8d`.
Queue and metadata selections from earlier builds do not transfer.
