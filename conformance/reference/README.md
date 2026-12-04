# `conformance/reference/` — the reference BDP server

**What this is.** A small program that serves one BDP scope over plain HTTP. It is the endpoint the
conformance cases talk to, and it is useful on its own as a live BDP server to point a client or a
tool at. It makes no spec claims of its own — it simply serves whatever the in-memory subject
implements.

**Start it at an address you choose:**

```
cd conformance && BDP_REF_ADDR=127.0.0.1:8787 cargo run -p bdp-ref
```

It then serves a BDP scope over HTTP at `http://127.0.0.1:8787`. Set `BDP_REF_ADDR` to any
`host:port`; use `127.0.0.1:0` to let the OS pick a free port, which it prints on startup. Point any
BDP client or HTTP tool at that URL.

## Does CI run against the HTTP path?

**Yes — that is the important signal.** The conformance cases talk to the subject *only over HTTP*:
every case opens a real socket, sends an HTTP request, and checks the response. There is no in-memory
shortcut and no language-level back door. CI runs the end-to-end liveness check (`cargo test -p
bdp-ref` — a write and a read actually crossing a socket) and the full conformance suite
(`cargo test -p bdp-gate`), both over real loopback HTTP.

Today those cases drive a reference endpoint the suite starts itself, on loopback — the same cases
would run unchanged against an external endpoint once the harness takes one (see `../gate`).

## Files in this directory

| Path | What it is |
| --- | --- |
| `src/main.rs` | The server program: binds `$BDP_REF_ADDR` (default `127.0.0.1:8787`) and serves a BDP scope over HTTP, printing the address it bound. |
| `tests/liveness.rs` | An end-to-end check that a write and a read actually cross a socket, and that a base-URL prefix reaches the wire rather than only composing in the client. It asserts the mechanism, not any spec behaviour. |
| `Cargo.toml` | Build manifest. Suite-internal, `publish = false`. |
