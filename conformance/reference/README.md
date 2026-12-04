# `conformance/reference/` — `bdp-ref`: the reference endpoint

**New here?** This is a standalone binary that serves one in-memory BDP scope over HTTP — the
single reference endpoint a wire-level harness can point a `RemoteScope` at. It is **pin-agnostic**:
it wires `Server` to `InMemScope` and serves whatever that scope implements, so the spec pin governs
the *cases*, never this binary.

Run the liveness test (what CI runs), or the binary by hand:

```
cd conformance && cargo test -p bdp-ref            # build + run the liveness test
cd conformance && cargo run -p bdp-ref             # serve; then point a client at $BDP_REF_ADDR
```

## What's in here

| Path | What it is |
| --- | --- |
| `src/main.rs` | The `bdp-ref` binary. Binds `$BDP_REF_ADDR` (default `127.0.0.1:8787`; set `127.0.0.1:0` for an OS-picked ephemeral port), serves `Server(InMemScope)`, and announces the bound address on stderr. |
| `tests/liveness.rs` | End-to-end **liveness** over real loopback HTTP: a `RemoteScope` does capability discovery on connect plus a `create` → `get` round-trip, and a second case proves a base-URL *prefix* actually reaches the wire (not just composes in the client). It asserts the mechanism — a write and a read crossing a socket — not any normative behaviour. |
| `Cargo.toml` | Crate manifest (`bdp-ref`, library + binary). Suite-internal, `publish = false`. |

## How CI exercises it

CI builds the whole workspace, then runs `cargo test -p bdp-ref --locked`. That test spins up its
**own** in-process `Server(InMemScope)` on an ephemeral loopback port and drives it — it does not
launch the `bdp-ref` binary as a background service. The tier-1 gate's cases (in `../gate`) likewise
stand up their own in-process server rather than dialling this binary. The binary is the endpoint the
re-derived spec cases will slot onto via `$BDP_REF_ADDR` once the `lumendoc --to surfaces` emitter
lands them.
