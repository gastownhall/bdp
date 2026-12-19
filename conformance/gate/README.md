# `conformance/gate/` — the BDP wire-conformance gate

**What this is.** The gate decides whether a BDP implementation conforms by talking to it **only
over HTTP** — it makes real requests against a running BDP endpoint and checks the responses against
the spec. It is black-box: nothing here reaches into the implementation through a language API, so
the same cases judge any conformant server the same way, whatever it's written in.

It does two things:

- **Coverage (tier 1).** It derives — live from the spec — the whole wire surface an implementation
  must honour (every operation, and every declared `>=400` fault) and fails CI the moment the spec
  grows a wire shape that no case exercises (`fail-if-no-coverage`). Because the surface is read from
  the spec at run time rather than from a frozen copy, the gate stays in lockstep: move the spec's
  wire surface and the uncovered rows surface here.
- **Obligations (tier 2).** A ledger that tracks every normative obligation's registration and
  coverage.
- **Request paths.** It cross-checks the (method, path) at which the spec *declares* each operation
  against the path the subject *serves* it at and the path the typed client *sends* it to — in both
  directions, so a declared path that nothing answers and an operation answered at a path the spec
  does not declare are both red. Before #637 the gate read the operations under each path and
  discarded the path itself, so a subject/spec route divergence stayed green: the cases hardcode
  URLs that match the subject's own routing, and both halves are authored here, so they corroborate
  *each other* rather than the spec. This cross-check is **one-sided** — subject against the
  generated catalog. It cannot check the generated paths against `core.lumen`, because the
  `/// openapi =` annotations carry a `pathItem` *category*, never a literal path; a wrong path that
  the generator and the subject both implement is still invisible, and closing that needs a spec
  pass (#637).

**Running it.** Today the suite starts its own reference endpoint and drives the cases against it
over loopback HTTP:

```
cd conformance && cargo test -p bdp-gate -- --nocapture
```

The cases are just an HTTP client; the `cargo` command is only how *this repo* builds and launches
the endpoint they talk to — an implementation detail of running the bundled suite, not of what the
gate checks. (Aiming the cases at an *external* BDP endpoint is not yet wired — see the last section.)

Every count the run prints is derived at run time from the live spec — this README pins none, and
`git rev-parse HEAD` is the only coordinate a figure needs. When you read the output, quote the
**per-row delta**, never a whole-file digest or a hardcoded count: the gate reads only the spec's
`paths`, so a `paths` change is the signal and everything else is noise. All of `paths`, mind — the
path keys as well as the operations under them, since #637. A moved path literal does not move the
denominator, but it does move the gate.

## Files in this directory

Reference, below the fold — the substance above is what the gate *does*.

| Path | What it is |
| --- | --- |
| `src/lib.rs` | The tier-1 coverage surface and the tier-2 obligation ledger. The surface is read live from the generated spec artifacts and cross-checked against the spec source, so both are live dependencies — move either and the build fails. |
| `tests/gate.rs` | The conformance **cases**: each one is an HTTP client that drives the endpoint and records which wire rows it covers. Black-box — no dependency on the subject's internals. |
| `src/http_problem_codes.rs` | A guard over the HTTP layer's *own* error responses — the ones it writes directly (an unroutable path, a malformed envelope, a refused parameter) that never pass through the typed-error path a probe can see. It pins the population so an unreadable call site fails the build rather than going silently uncounted. |
| `src/subsumption.rs` | A tripwire over the legacy TypeScript suite being retired: it pins each file's disposition (ported / dropped / pending) and requires the directory to match the non-dropped entries exactly. It holds no ported assertions by design. |
| `Cargo.toml` | Build manifest. Suite-internal, `publish = false`. |

## Not yet: aiming the gate at an external endpoint

The cases are a black-box HTTP client, so in principle they judge any BDP server — which is the whole
point of a conformance gate for downstream implementers. Today the harness always starts its own
reference endpoint on loopback rather than reading an endpoint from the environment, so you can't yet
point `cargo test -p bdp-gate` at an arbitrary URL. Wiring that in is real, worthwhile work, with one
wrinkle to design around: full coverage currently needs two reference subjects (a permissive one and
a restricted one, for the guard-refusal rows) plus a do-nothing subject for the anti-vacuity check,
so "aim at one URL" is not a drop-in.
