# `conformance/subject/` — the subject under test

The BDP conformance suite is built as a set of Rust crates that implement and instrument the
protocol. These crates **may** be used outside this repo, but expect no API stability from build to
build: the code may be useful, yet it exists to enable conformance testing and will be reshaped
whenever a case needs it. `publish = false` enforces the mechanical half of that; divergence from any
similarly-named crate elsewhere is expected, not a defect to reconcile.

These crates are the **subject** the cases measure — a BDP scope plus the framework-free HTTP server
and client used to drive it over the wire. They are exercised by the gate in `../gate`, not run on
their own.

Run the subject's own behavioural tests, or let the gate drive it over HTTP:

```
cd conformance && cargo test -p bdp-inmem          # the backend's own behavioural tests
cd conformance && cargo test -p bdp-gate           # drive the subject over the wire (the gate)
```

## The crates

| Crate | What it is |
| --- | --- |
| `bdp-primitives` | The native surface of a BDP scope: one trait where `get` is the only required operation and every other primitive defaults to "not implemented", so a scope declares exactly what it supports. Defines the resource/representation types the rest build on. |
| `bdp-jsonpatch` | The single shared RFC 6902 (JSON Patch) applier, kept as the **only** copy so every backend patches with identical semantics — divergent per-backend patch behaviour is exactly what the suite exists to flag. |
| `bdp-protocol` | The framework-free HTTP binding, in two symmetric halves: a server that exposes any scope over HTTP, and a client that *is* a scope, so a remote endpoint is drop-in for a local one. Includes the hand-rolled HTTP layer and the wire encodings — deliberately small so every wire choice is the protocol code's own. |
| `bdp-inmem` | The in-memory BDP scope the gate and the reference server run against: an append-only revision log is the source of truth, fully versioned, no external dependencies, so tests are instant. |

## Two rules that keep the subject honest

- **Author expectations from the spec, not from the subject's output.** A test derived from what the
  code happens to emit only agrees with itself. The wire surface is derived by construction; every
  behavioural expectation is written from the spec.
- **Flag an ambiguity; don't resolve it in the subject.** Where the spec is silent or a wire encoding
  is unpinned, the subject declines the capability rather than guessing — a guess would launder an
  unresolved ruling into a green test.

Fixing a defect **in the subject** is in scope when a case needs it; changing normative behaviour is
not — that routes to the spec owner.
