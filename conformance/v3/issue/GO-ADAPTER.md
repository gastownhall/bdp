# Can Beads OSS Go tests run against BDP?

**Yes for selected compatibility checks. Keep the independent Python tests as
the portable suite.** A Go result measures a Go interface plus an adapter,
often including a significant amount of behavior implemented in the adapter.
The most useful place for this work is Beads' own backend tests. V3 should
not need a Go module, SQL access or the Beads implementation.

## What was measured

The experiment used Beads `bbe457ac0e4d8b7bf998ef2ee963556ae6760cbd`, the
[Issue pilot executable](README.md#first-disposable-beads-run), Go 1.27.5 on
macOS arm64 and BDP `09640b00`. The five Go contract files and the five
corresponding interface files were byte-identical to the ones in
[Beads OSS](https://github.com/gastownhall/beads/tree/d021f43ba033056bf87a02768f85747f418f96b8/backend/conformance).
The executable was the experimental Beads build with seven Issue operations.
All writes went to disposable local stores.

There are 761 top-level Run functions in 51 backend/conformance/*_contract.go
files in the tested fork. That inventory includes unrelated product features.
I selected all 100 functions in five graph families because those are the
installed Issue operations. The results below cannot be extrapolated to the
other 661 functions, the CLI corpus or an arbitrary server.

A Go test overlay added a fixture in the Beads module. It compiled against
four real issueops interfaces and invoked the original Run functions without
editing their bodies, expectations or helpers. Public setup used Core create
and Issue dependency add. The adapter did not use fixture state as an answer.
Tests used separate ID prefixes. Only the four explicitly labeled hybrid
cases received database access.

| Go role | Functions | Require extra hooks | Attempted per mode | Issue passes | Snapshot passes |
| --- | ---: | ---: | ---: | ---: | ---: |
| DependencyEditor | 43 | 42 | 1 | 1 | 1 |
| CycleDetector | 11 | 11 | 0 | — | — |
| TreeWalker | 18 | 4 | 14 | 10 | 12 |
| EdgeReader | 14 | 2 | 12 | 11 | 11 |
| GraphCounter | 14 | 3 | 11 | 6 | 9 |
| **Total** | **100** | **62** | **38** | **28** | **33** |

The extra-hook screen follows calls into same-file Go helpers and records
fixture fields. It is a conservative source review. An optional hook can
guard a skip or affect only one branch. Of the 62 excluded from HTTP-only
execution, 41 reach QueryScalar, 11 reach Exec, five more need history
counts alone and five more need wisp creation alone. This partition counts
each function once. Some require several hooks. All cycle tests reach raw
fixture SQL or history. Creating a prohibited cycle through the normal
write API would invalidate the test.

## Why the numbers differ

* **Issue mode** translated requests to dep/add, dep/tree, dep/edges and
  dep/count. It used one request per distinct anchor for grouped reads,
  sorted and filtered edges locally, translated missing-resource errors and
  rebuilt native tree nodes from returned owner bodies. It did not issue
  several independent writes to approximate one atomic batch.
* **Snapshot mode** replaced the reads with one Core list per Go read and
  rebuilt the answers in Go. The editor still used dep/add. This gained
  upward and bidirectional walks, inbound counts, multiple edge kinds and
  arbitrary type filters. It tests the small-store list projection. It
  provides no execution evidence for the named Issue reads.
* In both modes **five green tests made zero calls for the method being
  tested**. Two concerned empty requests and three concerned local
  validation. Fixture writes do not change that result. The remaining 23
  and 28 green tests respectively reached a service operation. The single
  editor case checks input and returned slice independence. Its response
  echo is built locally, so even reaching a server is insufficient to prove
  the intended effect.
* Five setups failed in both modes. Three needed already-closed issues and
  two needed external dependency endpoints. These are separate from the
  methods being exercised. In Issue mode four more stopped at unsupported
  direction or multi-kind requests. The tenth failure asked for a
  workspace-defined dependency kind. Native counting expects zero and the
  closed Issue vocabulary rejects it with 400.
* The two modes have the same denominator. They must not be added together.
  Both full Go runs remain red. The scores describe a feasibility experiment.

### A negative control that matters

I reversed the non-root rows of the tree reply inside the adapter before
translation on a fresh store. The chain and diamond tests both still passed.
The chain had a grandchild before its parent in the altered response. The
Go adapter reconstructed depth-first order from embedded dependencies,
hiding the error. The independent V3 layer checks would reject that order.
A passing Go test here cannot certify breadth-first ordering on the wire.

## What it costs to preserve the Go contract

| Role | Work a faithful adapter must do | Practical consequence |
| --- | --- | --- |
| TreeWalker | Convert a root counted as level one to depth zero. Rebuild parent, edge, depth, duplicate stubs, direction, pruning and caps. Native traversal excludes relates-to. | Test projection and native compatibility separately. A single outgoing tree cannot answer an incoming walk. |
| EdgeReader | Preserve first anchor order, collapse duplicates, distinguish a missing anchor from zero edges, sort targets and filter multiple kinds. | Seven green edge-reader tests used multiple role requests. Independent requests cannot guarantee the required single consistent view under another writer. |
| GraphCounter | Provide one answer per anchor including misses, inbound direction, source status, multiple kinds and an open vocabulary. | Four green count tests used multiple requests. Computing from a complete snapshot avoids skew only within that snapshot. Validate completeness, caller visibility and limits before using this approach. |
| DependencyEditor | Preserve request order, actor, typed conflicts, idempotent remove, atomic batch refusal and durable effects. | The owner-value API accepts one pair. A sequence of Calls plus compensating deletes cannot provide atomicity or one history entry. A caller string is not an authenticated actor. |
| CycleDetector | Supply imported cycles, raw setup of dangling endpoints, stable reports, partial accounting and tracks options. | Keep corruption fixtures in product tests. Test portable cycle prevention and authorized imported graphs independently. |

The snapshot trial used small disposable inventories. Full-store reads can
exceed configured limits or omit hidden rows. Paginating across changing
state also requires a consistent snapshot. The prototype does not implement
production authorization, actor delegation, complete field hydration,
versioned history, high concurrency or arbitrary provider layouts.

## Can a native fixture help?

Yes. A separate four-case probe kept writes on BDP and provided a real
read-only QueryScalar callback against the same disposable Dolt database.
These four are drawn from the 62 above.

| Unchanged DependencyEditor case | Outcome |
| --- | --- |
| RetypeRefusalLeavesTheOriginalEdge | Passed. A declared conflict mapped to the Go typed error. Three SQL checks verified the original edge survived. |
| AcceptsATypeOutsideTheConstants | Passed with three SQL reads. The example is caused-by, which is outside the Go constant list but inside Issue's enum. This does not prove arbitrary type support. |
| AddedEchoesTheRequestOrder | Blocked before dispatch. The request required a multi-edge write. |
| AttributesItsEventsToTheActor | A successful add was followed by an SQL lookup with no matching event. This anonymous profile cannot establish the native audit promise. |

That is a useful Beads integration test. It requires local observation of the
actual backing store. Do not simulate SQL results from the same adapter.

## Decision and next steps

1. **Keep a small Go lane in Beads if native compatibility is a goal.**
   Start with a conflict plus independent state check, root-only reads,
   exact missing IDs and a single-anchor edge lookup. Track which remote
   operation ran. Include a deliberately wrong response for every claim.
   Keep tests that pass entirely locally in adapter unit tests.
2. **Keep the existing backend gates.** Retain real SQL, history, actor,
   wisp and cross-plane tests. For unsupported cases record the reason
   before dispatch. Never silently fall back to a local backend.
3. **Harvest the rest as independent Python scenarios.** Use the native
   tests to identify invariants. Check the pinned Issue semantics over HTTP
   first, then run portable cases through a CLI with independent readback.
   Continue Issue → Core → Stdlib. The Go experiment need not block that.
4. **Reassess broader reuse only with a second fixture and a real need.**
   For example, ready-counter tests use labels and compare with Reader.Ready,
   while close/reopen and metadata CAS inspect history or SQL. Those families
   need their own inventory once installed. Do not infer a migration rate
   from the five graph families.

A general Go backend would need a stated contract for a consistent grouped
read, atomic multi-edge writes and identity propagation. Those are product
decisions. No BDP changes are required merely to reuse tests.
