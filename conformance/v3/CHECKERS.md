# Checker inventory for [#1459](https://github.com/gastownhall/bdp/issues/1459#issuecomment-8212845858)

Scope at `d53650116847aded72432d669de40bdcf77e9d1d`. No deployed run.
Keep each observation with its profile, source, subject and case.
Historical passes retain their original wire version. Port a case only
after checking the current contract and demonstrating that an appropriate
fault changes its outcome.

## Starting points

| Asset | Reuse or port | Boundary |
| --- | --- | --- |
| [bdp-check](service/GET.md), [Calls](service/CALL.md), [tests](service/test_provider.py) | Reuse URL handling, strict decoding, HTTP exchange and case reporting. Port discovery, inventories, collections and opted-in read Calls. | Frozen RC6. [#1184](https://github.com/gastownhall/bdp/pull/1184) proposes anonymous candidate reads on a distinct profile. Neither selects current Set 1. |
| [Selected discovery](service/witness/selected_discovery.py), [Set 1](set1_gate.py), [combined](combined_gate.py) | Reuse independent pins, profile checks and example mutations. | An offline example cannot demonstrate deployed reads. Never infer the selected profile from a response. |
| [CLI runner](client/product_ci.py), [coverage](client/COVERAGE.md), [peer and replay](client/README.md), [client contrasts](../rc8-client/README.md) | Keep seeded peers, real process traces, prerequisite checks, discrepancy replay, typed inputs, transfer framing and paired option refusals from #1470–#1473. Port useful malformed requests separately. | CLI observations establish neither authorization nor durable provider state. Keep seed and fixture authority with the trace. |
| [Earlier provider kit](../../scripts/current-provider-kit.mjs), [contract](../../scripts/v02-provider-kit/contract.mjs), [subject](../../scripts/kit-against-subject.mjs) | Mine refusal and schema checks. Preserve historical routing and fixtures for reproduction. | Pre-Call routes and capability discovery need fresh bindings. Well-formed type declarations alone cannot validate bodies. |
| [Rust gate and reference](../README.md), [old ledger](../requirements.tsv) | Retain wire liveness and regression witnesses. Port mutation controls and independent enumeration techniques. | Internal reference and older Core keys cannot supply current endpoint results. |
| [OpenAPI interop](../openapi-interop/README.md), [fixtures](../../fixtures/README.md), [qualification](qualification/README.md) | Keep generated-client contrasts, mount and path cases, historical identity tuples and discrepancies. | Loopback and past pairings need fresh matched peers for current interoperability. |
| [V3 suites](ci.py), [PR evidence](../quality/README.md), [Issue checkpoint](issue/checkpoint.py) | Keep offline model, service, issue and client controls and positive/adverse evidence checks. | Test counts and mentions cannot establish clause coverage. Separate inventory, suite evidence and observed results (#1462). |

## Outstanding checks for joint design

- #1459 needs a URL target, explicit current pins, mandatory safe reads,
  advertised limits, opt-in scans and Calls, and bounded after-delay 503
  handling honoring Retry-After with separate wait evidence. Account for
  every advertised capability and distinguish incomplete observations.
- #1461 needs declared-body checks independent of package agreement.
  [Stored records](stored_records.py) and [refinement](refinement.py)
  supply examples. A hidden definition blocks its dependent checks.
- #1460 can reuse [revision comparisons](revision_effects.py) and
  [restrictions](restrict.py). Disposable opted-in writes need fresh IDs,
  preview and stale no-effect evidence, bystanders, and cleanup verification
  even on failure.
- #1463 can port [recovery controls](recovery/controls.py) and
  [transfer cases](client/witness/transfer.py). Check advertised refusals,
  export boundaries and disposable import conflicts, invalid IDs, state and cleanup.
- #1464 needs independent direct and intermediary observations. Compare
  negotiated variants and visibility across cache boundaries. A local
  [discovery media](service/witness/discovery_media.py) case cannot prove CDN behavior.
- #1465 needs matched disposable stores, independent visibility contexts,
  media and operation coverage. Preserve all comparisons outside the
  specific permitted disclosures. Missing observations remain incomplete.
- #1466 can reuse [race inputs](service/cases/stdlib-race.json) and
  [replica exercises](recovery/replica.py). Measure actual overlap, iterations,
  independent reads and durable effects, then separately verify operator
  restore and old epoch refusal.
- #1467 can port [Call refusals](service/witness/call_refusals.py) and
  [generated argument controls](client/witness/generated.py). Distinguish
  local rejection from an observed service refusal and check for side effects.

Before replacing any entry point, compare its cases and deliberate faults
on equivalent inputs, retain replayable sanitized evidence, and record
unmatched behavior. This inventory selects no implementation or interface.
