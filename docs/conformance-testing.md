# BDP conformance testing

The [Rust gate](https://github.com/gastownhall/bdp/tree/main/conformance) checks wire behavior against the current reference subject. To reproduce CI, run these commands from the repository root.

```sh
cd conformance
cargo build --workspace --locked
cargo test -p bdp-ref --locked
cargo test -p bdp-gate --locked
node ../scripts/kit-against-subject.mjs
```

For a separate provider, choose the [read-only kit](v02-read-only-provider-kit.md) or the [read/write kit](v02-read-write-provider-kit.md). The latter mutates the selected endpoint. Use a disposable store.

For the current Set 1 [Call refusal profile](../conformance/v3/service/CALL.md), exercise authentication, permission denial and conflicting idempotency-key reuse with an instrumented provider adapter. The profile includes a separate OpenAPI fixture. The compatibility kit and its OpenAPI denominator stay pinned.

Specification checks and endpoint qualification answer different questions. Run `python3 -B scripts/check-generated.py` at the repository root after installing the locked Node dependencies to verify generated schemas and documents. This does not test a running service.

The old TypeScript service has retired. Its [test inventory and replay instructions](https://github.com/gastownhall/bdp/tree/main/apps/bdptest) support review of outstanding cases.
