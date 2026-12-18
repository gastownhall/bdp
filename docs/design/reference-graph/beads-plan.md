# Beads OSS implementation and qualification plan

Companion to the [storage contract](beads-oss.md). These are proposed
work packages. No team assignment, cutover or production migration is
implied. Keep the [BDP descriptor experiment](constraints.md) separate
from the product schema and the frozen RC6 profile.

## Start with two independent changes

**Storage** should prove that an installed Memory can be created, read,
edited and retired through the real version writer without appearing
as a task. **Integrity** should reproduce and fix the native scheduling
race against a stock database. Begin both immediately after design
approval. Neither depends on a new expression parser. In parallel the
Model and conformance owners can freeze one Memory fixture and an
independent expected occurrence table.

The first joint demonstration is a SupersededBy chain. Two writers
attempt to close it. Exactly one conflicting edit can commit, a pinned
read still returns its original body, and ordinary Issue output remains
unchanged. No dependency migration is needed for this demonstration.

## Evidence that motivates the plan

The prototype ran on Beads
[4c21ddec8](https://github.com/donnabox/beads/tree/4c21ddec803fe9c9c36e23d4605b0eade98af753)
with disposable embedded and server Dolt stores. The initial combined
probe used local tree `25ae92a75aef20aebe0a9081927f509c1e5442be`.
These measurements guide the work. They are too small for capacity
planning and do not qualify either engine.

| Observation | Required response |
| --- | --- |
| Nine declared occurrences rebuilt exactly. Indexed forward, reverse and bounded recursive probes worked. | Replace fixture mappings with installed schema traversal. Compare against an independent extractor. |
| An injected write failure restored compared bodies, history, edges and scheduling state. Pins survived edits and retirement. | Repeat at each real commit boundary, including reopen and replay. |
| Three Issues and three generic rows yielded 6 list results, 1 search hit and 5 ready items. A fixture guard restored 3, 0 and 2. | Centralize row-kind selection before pagination and guard writes. Never ship the test SQL substitution. |
| A body-only edit missed the Issue content hash. Adding public Issue fields tripped API and clone checks. | Implement a private storage envelope with explicit hashing and history coverage. |
| Native comment deletion cascaded. An independent Comment owner survived. | Preserve independent history and defer native comment mirroring. |
| On a fresh stock schema, opposing Blocks both committed in 4/4 server pairs and 0/4 embedded pairs. | Add a deterministic regression test. Require a serialized invariant check on both engines. |

The probes measured outcomes, including bad ones. A green measurement
test does not establish a passing invariant. The subsequent broader run recorded 143
passes, six failures and 59 skips. Failures covered the Dolt server,
host policy, build tags, WinGet alias, hook timeout and legacy migration
tests. Compare against the same unmodified host and base before assigning
cause. The prototype did not validate full CLI, sync or merge behavior.

## Work sequence

| Step | Proposed lead | Starts after | Reviewable result |
| --- | --- | --- | --- |
| A. Baseline | Product tests | Now | Reproducible disposable fixtures and parity snapshots |
| B. Native race | Storage transaction owner | A race fixture | Independent fix and failing-before, passing-after regression |
| C. Generic owner | Persistence owner | A Issue fixture | Additive schema, private codec, guarded CRUD and history |
| D. Reference index | Model and storage | C plus descriptor fixture | Schema-driven extraction, inverse reads, rebuild and repair |
| E. Enforced graph | Storage and conformance | B and D | Atomic keys, cycle checks, deletion and two-writer evidence |
| F. Product integration | CLI and provider | E | Memory through real clients, search and annotation behavior |
| G. Publication | Sync and release engineering | E, in parallel with F | Upgrade, backup, import, merge, recovery and writer compatibility |
| H. Dependency adoption | Scheduler owner | F and G plus separate approval | Native parity, reversible shadow transition and measured costs |

### A. Establish independent fixtures

Capture the native database schema, migration head, engine versions,
test binaries and exact Git SHA. Seed three Issues with one scheduling
dependency. Record list, point reads, search, ready, counts, blocked
state, revision bytes, labels, comments, events and export. Reopen each
store before comparing. Keep unmodified, migrated-empty and populated
stores separate. Use independent expected data, never an index generated
by the implementation as its own oracle.

For the first generic fixture, publish an immutable test package binding,
two Memory versions, parallel References, a replacement chain and a
declared array with duplicates, escaped names, distinct pins and a
foreign ID collision. Include an untyped look-alike. Capture expected
JSON, pointers, inverse owners, projected text and refusal categories.

### B. Fix concurrency on the native path

Start in [issueops/dependencies.go](https://github.com/donnabox/beads/blob/4c21ddec803fe9c9c36e23d4605b0eade98af753/internal/storage/issueops/dependencies.go#L587)
and the two engine transaction adapters. Force both writers to enter
from the same initial graph using independent connections. Synchronize
before lock acquisition, then instrument admission and validation.
Avoid a barrier that waits for two writers inside a serialized section.

Test opposing arcs, a three-writer ring, competing inserts with a shared
key, disjoint writes and a mixed scheduling cycle. Check stored rows,
versions, events and blocked state after reopening. A failed contender
must leave no effects. Disjoint writes must make progress. Repeat with
separate processes on the server. Record retry counts and latency.
Keep this change separately reviewable and usable by existing Issues.

### C. Prove the owner path

Start with the shared issueops create, update, delete, point read,
search, ready and count paths, the
[version writer](https://github.com/donnabox/beads/blob/4c21ddec803fe9c9c36e23d4605b0eade98af753/internal/storage/issueops/version_history.go#L480)
and [content hash](https://github.com/donnabox/beads/blob/4c21ddec803fe9c9c36e23d4605b0eade98af753/internal/types/types.go#L273).
Inventory every other SQL reader and writer, including batch paths,
hooks, maintenance, direct CLI and HTTP routes. Classify each as Issue
only, typed resource access or full workspace maintenance. Fail review
on unclassified paths. Test inserts and scans against upgraded wisps.

Implement C in two small changes. First ship the additive migration
in disposable fixtures with no generic writers enabled. Then exercise
the private envelope and real version writer with exactly one test
binding. Change a field absent from all projections. Check digest and
history diffs, a stale guard, a no-op, an old pin after delete, missing
history, an invalid epoch and a denied point read. Compare old Issue
bytes, command output and public API schemas against A.

### D–E. Index and enforce

Compile a reference extraction plan from the complete installed type
closure. Compare the expected tuples with persisted tuples after create,
array reorder, pin change, type change, edit and retirement. Inject an
extra row and a missing row separately. Demonstrate detection and rebuild
without touching owner history. Fail installation of an unsupported
constraint before making the descriptor visible.

Add the guard from B to every participating path. Check candidate state
including all edits and retirements in a transaction. Prove the same
behavior through a package operation, generic write and batch writer.
Exercise hidden owners, invalid merges, duplicate keys across subtypes,
mixed cycles, parallel links, unsupported remote integrity, and a chain
of cascading owners. In preview, compare state before and after. In
commit, compare the full affected set to preview on an unchanged snapshot.
Change a guard between them and require revalidation.

### F–G. Integrate and recover

Prove the Memory scenario through local and connected clients against a
real provider, including authorization, capability discovery, title search,
list pagination and history. Compare labels and comments on native rows.
Exercise the independent comment lifetime even when a native target
disappears. Keep unsupported projections visibly unavailable.

Run backup → restore, export → import, concurrent branch merge and live
sync in private workspaces. Ensure type bindings remain resolvable with
the original authority even after upgrade. Reject a combined graph
violating a key or cycle rule before publication. Crash after staging each
derived table and around the commit response. Reopen and compare with
either the complete prior state or the complete committed state. Demonstrate
that a legacy writer cannot modify a populated workspace.

### H. Decide whether to adopt dependency shadows

Inventory local, wisp and external rows, hierarchy semantics, status,
thread, metadata, creation attribution and any unmappable states. Define
an explicit conversion table before backfill. Preserve unknown historical
provenance as unknown. Do not invent original authors or revisions.

1. Build an unpublished mapping from each supported pair to one stable
   owner. Preserve native rows. Compare scheduler output and reverse reads.
2. Run shadow comparison with native authority. Refuse divergence and
   recheck scheduling, delete, undo and revision behavior under contention.
3. Only after approval, switch both mutation surfaces together. Keep the
   dependency table as the native scheduler projection. Rehearse rollback
   before enabling conversions that native-only writers cannot represent.

## Release gates and rollback

- Run each applicable gate on both engines. Require positive coverage,
  explicit results for skipped cases and a baseline comparison for every
  product suite failure. Never count an unavailable engine as passing.
- Measure a native-only baseline and mixed workspaces at increasing sizes.
  Include sparse arrays, high fan-in, long chains and hot concurrent keys.
  Report query plans, p50/p95/p99 latency, throughput, index bytes,
  history growth, rebuild time, conflict rate and write amplification.
  Agree on budgets against the native baseline before adoption. A scan
  of all JSON bodies on a routine inverse lookup fails the design.
- Start with isolated stores and an opt-in workspace format. Back up and
  verify restoration before any real upgrade. After a failed migration,
  keep the old published head. Before the first generic write, disable
  the feature and retain compatible empty columns if safe.
- After generic writes, fence writers, preserve canonical data, history and
  bindings and use a compatible reader or verified restore. Reconcile
  writes after the backup before reopening. Never downgrade by dropping
  columns. A failed index rebuild leaves the old generation in place.
- Publish exact source, migration, package and test pins, fixture hashes,
  before/after results and unresolved blockers for independent replay.

## Decisions before implementation approval

1. Can the product enforce exclusive writer admission across CLI, server,
   sync and older binaries? Without it, qualification stops at scratch stores.
2. Should the first provider refuse strong constraints on pinned endpoints
   or implement the broader Model rule immediately? Start with refusal.
3. Should labels keep current mutation semantics and independent comments
   initially skip shadows? Both preserve the smallest compatibility surface.
4. Which measured performance budgets and upgrade guarantees authorize
   a populated workspace? Establish these before enabling generic writes
   outside the pilot.
