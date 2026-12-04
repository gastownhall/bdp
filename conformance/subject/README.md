# `conformance/subject/` — the subject under test

**New here?** These crates are the **subject** the conformance cases measure: an in-memory BDP scope
plus the framework-free HTTP server and client that drive it over the wire. They are exercised, not
run on their own — the gate in `../gate` stands a `Server` over one of these scopes and drives it
with a `RemoteScope`.

They were once under `vendor/`, which was the wrong name: nothing here tracks an upstream. **These
crates are suite-internal and carry no external contract** — no semver, no published API, no
stability promise (`publish = false`). An implementation may copy them and then owns whatever churn
follows; divergence from any similarly-named crate elsewhere is expected, not a defect to reconcile.

Run the subject's own in-crate tests, or let the gate drive them black-box:

```
cd conformance && cargo test -p bdp-inmem          # the backend's own behavioural tests
cd conformance && cargo test -p bdp-gate           # drive the subject over the wire (the gate)
```

## The crates

| Crate | What it is |
| --- | --- |
| `bdp-primitives` | The runtime-native Rust surface for a BDP scope: the one `BdpScope` trait (à la carte, not profiles — `get` is the only required method; every other primitive defaults to `not_implemented()`), real `ResourceId`/`Rev`/`Kind` types, and the open `Representation` enum. The read + state-mutation interface; `/sys/` name routing lives above it. |
| `bdp-jsonpatch` | The single shared RFC 6902 (JSON Patch) applier over `serde_json::Value`, with the RFC 6901 pointer resolution it needs. Kept as the **only** copy so every backend shares identical patch semantics — divergent per-backend patch behaviour is exactly what the suite exists to flag. |
| `bdp-protocol` | The framework-free HTTP binding, two symmetric halves over the one trait: `Server` wraps any `impl BdpScope` and exposes it over HTTP; `RemoteScope` *is* a `BdpScope` that calls a `Server` over HTTP, so a remote scope is drop-in for a local one. Includes the hand-rolled HTTP/1.1 layer (`http.rs`), wire DTOs (`wire.rs`), and the routing spike (`route.rs`). A spike to surface trait↔wire friction, not a conformant server. |
| `bdp-inmem` | The in-memory, event-sourced BDP scope the gate and reference run against — an append-only revision log is the source of truth, fully versioned, no external deps, so tests are instant. The first **ephemeral** backend. |

## Two rules that keep the subject honest

- **Author expectations from the spec, not from the subject's output.** A test derived from what the
  code happens to emit only agrees with itself. The surface (ops, faults, schemas) is derived by
  construction; every behavioural expectation is written from `core.lumen`.
- **Flag an ambiguity; don't resolve it in the subject.** Where the spec is silent or a wire encoding
  is unpinned, the subject declines the capability (e.g. ref-dependent graph ops stay unexposed until
  Donna pins the ref encoding) rather than guessing — a guess would launder an unresolved ruling into
  a green test.

Fixing a defect **in the subject** is in scope when a case needs it; changing normative behaviour is
not — that routes to the spec owner.
