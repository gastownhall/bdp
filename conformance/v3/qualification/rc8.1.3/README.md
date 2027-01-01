# RC8.1.3 implementation qualification

**Unified builds pending.** The corrected historical run passed 24 of 24
scheduled read combinations. Its Go client and Dolt service used different
patches. Its Rust client and PostgreSQL service used different local commits.
No unified implementation inherits these results.

[Inputs and receipt digests](implementations.json) · [Read matrix](matrix.tsv) ·
[Discrepancies and limits](DISCREPANCIES.md) · [Qualification process](../../../../QUALIFICATION.md)

Use the [pinned native suite](https://github.com/gastownhall/bdp/tree/abb4eb5466f8e5155543e8ddb989fce7d3bf994f/conformance/v3/native813)
for wire `0.2.3-rc.8.1.3`. The suite commit and tree in the input record
identify what ran even if this documentation moves.

## Expanded qualification plan

The unified run schedules **48 combinations** across four clients, six services
and two mounts. All are pending. The three additional targets are the Wasm
reference client and the native and Wasm in-memory services. See the
[readiness gaps](DISCREPANCIES.md) before scheduling them. A dash means
unmeasured.

## Corrected historical results

| Standalone checks | Inputs | Result |
|---|---|---|
| Client full | bd M, bdp Explicit, Quartz | 1,328/1,328 each across two mounts |
| Client stress, including full | Same three clients | 1,898/1,898 each across two mounts |
| Service reads and refusals | Dolt B, PostgreSQL, Cedar, Indigo v2 | 8/8 per service per mount |

The original scorecard supplies only Quartz and the standalone services.
The successor scorecard supplies both product clients. The supplemental
placement checks remain separate from the frozen inventories.

Each matrix row joins a client and service by cohort and role in the input
record. Three clients × four services × two mounts gave 24 historical rows. The initial ten checks save the target and inspect
scope, Types, Operations, Core help, ordinary Show and List, explicit Core
Show and List, and local status. The same nine checks after saving ran again
after a service restart at the same address without reconnecting. All 240
initial and 216 reopened observations passed. Cedar reset in memory.
Indigo retained its edit. Dolt reused its journal and PostgreSQL its cluster.

## Other evidence from the corrected run

Across the two product services, independent state review confirmed 12
creates, 12 guarded edits, 12 stale refusals (HTTP 412, exit 4) and 72
current or pinned reads after reopen. Twelve truncated inputs failed with
exit 5. Each of 12 previews and 12 fail-policy commits reported nine
unchanged records, no writes and no conflicts. Each transfer returned to
the same store, with a different client consuming the export.

Separate direct HTTP checks covered 236 GETs and 24 POSTs, including paged
Types and guarded edits on the reference services. The read matrix counts
only the listed CLI observations. See the limits before citing a result.
