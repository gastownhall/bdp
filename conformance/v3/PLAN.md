# V3 package conformance plan

Build in order **Issue → Core → Stdlib**. Use the Beads OSS tests to find
important behavior. Independently derive expectations from the corresponding
pinned BDP or package contract. Keep the Protocol wire suite separate.

1. **Issue.** Start with the [served corpus crosswalk](issue/README.md) and
   backend role contracts. Expand the paired dependency pilot to guards,
   activation, claims, leases and retirement as fixtures and operations land.
   Record the first mismatching observation, including refusal effects.
2. **Core.** Extract the shared create, show, list, update and delete tests
   used for Issue setup and verification. Include missing versus null, guards,
   selector and sort behavior, retirement, replay and independent readback.
3. **Stdlib.** Use the same fixtures for query, count, search and graph.
   Check identity, multiplicity, ordering and agreement across views.

For each family publish a pinned test inventory, cases, crosswalk and results
by adapter. Preserve separate rows for product policy, conflicting contracts,
unimplemented operations, fixture limitations and transport-only assertions.
Green controls and matching test counts cannot establish behavioral parity.

## One scenario, independent executions

Use trusted Python for control flow, races, clocks, state and assertions.
Keep simple vectors as data and use operation Blocks where their semantics
fit. Execute Python only from explicitly selected trusted code. A discovered
package must never trigger arbitrary Python execution.

Run each portable case on equivalent fresh fixtures. Give each driver only
the requested action. Check both against independent expectations.

* HTTP owns request paths, headers, settlement, wire types and replay.
* A CLI driver converts logical arguments to argv and stdin. Capture exit,
  stdout and stderr. Check the projected value and verify effects through
  independent HTTP reads. Keep native and projected command profiles distinct.
* Do not fabricate a Reply from CLI output, fall back to HTTP on a failed
  command, or treat two identical wrong answers as a pass. Add wire capture
  when claiming exact request routing. Compare stable logical values across
  runs, keeping generated IDs, timestamps and revisions local to each fixture.

The [paired pilot](issue/paired.py) runs a success subset. Expand toward a
shared Python driver API after a second CLI demonstrates which conversions
are portable. Cancellation, failures, faults and streams need separate CLI
expectations. The existing client capture suite remains independent.

## Go reuse experiment in Beads OSS

At Beads bbe457ac, start in the Beads module with a test-only implementation
of individual issueops interfaces. The test fixtures also use internal Go
types. Leave the original assertions intact. Supply independent native fixture
hooks for seeding and observation of the same disposable store. Never answer
a missing BDP operation through a native implementation.

| Contract file under backend/conformance | Run functions | Main compatibility question |
| --- | ---: | --- |
| dependency_editor_contract.go | 43 | Can one add or remove preserve the result, typed errors and atomicity? An atomic multi-edge request cannot be translated into independent Calls. |
| tree_walker_contract.go | 18 | Native walks expose depth-first order, parent and depth. Issue returns breadth-first representations. Upward traversal and pruning require additional evidence. |
| cycle_detector_contract.go | 11 | The native tracks option and partial-report accounting have no direct Issue equivalent. |

First exercise a root-only walk and a single durable edge. Use compile-time
interface checks. Run unchanged tests in native and BDP modes and report
direct passes, explicit translations, incompatible semantics, fixture gaps
and unexpected failures. SQL probes, journal toggles and history counts
remain white-box product evidence. Do not add these dependencies to V3.

See the [Go adapter viability assessment](issue/GO-ADAPTER.md) for the measured results and limits.
