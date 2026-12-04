# `conformance/gate/` — `bdp-gate`: the coverage gate and obligation ledger

**New here?** This crate is the gate's *measuring instrument*. It derives the wire surface the
suite is obliged to cover, runs the wire-level cases that cover it, and fails CI when the spec's
wire surface moves to something no case exercises (`fail-if-no-coverage`). It also carries the
tier-2 ledger that tracks every normative obligation's registration and coverage.

Run all of it, with the denominator and ledger reports printed:

```
cd conformance && cargo test -p bdp-gate -- --nocapture
```

Every count the run prints is **derived at run time** from the live spec tree — this README pins
none, and `git rev-parse HEAD` is the only coordinate a figure needs.

## What's in here

| Path | What it is |
| --- | --- |
| `src/lib.rs` | The **tier-1 denominator** and the **tier-2 obligation ledger**. `denominator()` reads the generated `specs/generated/openapi/core.openapi.json` `paths` block (one row per operation plus each declared `>=400` fault); `source_surface()` cross-checks it against `specs/src/core/core.lumen`; `spec_version()` reports the version read from the catalog. Both spec paths are live dependencies — move either and the build fails. That live read is what makes the gate *lockstep*: a vendored snapshot would freeze the denominator and silently stop catching spec drift. |
| `tests/gate.rs` | The wire-level **cases**. Each drives a `RemoteScope` against an in-process `Server(InMemScope)` over real loopback HTTP and reports which denominator rows it covers — black-box, no trait dependency on the subject. |
| `src/http_problem_codes.rs` | A source-parse guard over the HTTP binding's *own* Problem-code call sites — the producer that writes Problems directly, which the trait-level probe cannot see. It **pins the population** so a call site written in a form the parser cannot read fails the build rather than going silently uncounted. |
| `src/subsumption.rs` | The TS-`bdptest` subsumption **tripwire**. It pins the exact set of TS files and each one's disposition (ported / dropped / pending) and fails if the real directory and the table disagree in either direction. It holds no ported assertions by design: the TS suite's value was that it was written independently of the Rust subject, so the two could disagree. |
| `Cargo.toml` | Crate manifest (`bdp-gate`). Suite-internal, `publish = false`. |

## Reading the output honestly

Quote the **per-row delta**, never a whole-file digest or a hardcoded count. The whole-file OpenAPI
digest moves for reasons this gate does not care about (it reads only `paths`); a `paths` change is
the signal. A surface claim that drifted once sat for days as the first line anyone read — so the
numbers now carry their derivation, not a pin.
