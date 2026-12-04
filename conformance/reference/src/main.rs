//! `bdp-ref` — the conformance gate's single reference endpoint.
//!
//! Serves an in-memory BDP scope over HTTP — the single reference endpoint a wire-level harness
//! can point a `RemoteScope` at. Today CI builds this binary (`cargo build --workspace`) and runs
//! the liveness test (`cargo test -p bdp-ref`), which stands up its OWN in-process `Server(InMemScope)`
//! over loopback; the tier-1 gate's cases likewise spin up their own in-process server rather than
//! dialling this binary. The re-derived spec cases slot onto this endpoint via `$BDP_REF_ADDR` later.
//!
//! Pin-agnostic by construction: it wires `Server` to `InMemScope` and serves whatever that
//! scope implements — the spec pin (`ca298b04`) governs the CASES, never this binary.

use bdp_inmem::InMemScope;
use bdp_protocol::Server;
use tokio::net::TcpListener;

#[tokio::main(flavor = "current_thread")]
async fn main() -> std::io::Result<()> {
    // Default to a fixed port for CI; `127.0.0.1:0` lets the OS pick an ephemeral one locally.
    let addr = std::env::var("BDP_REF_ADDR").unwrap_or_else(|_| "127.0.0.1:8787".to_string());
    let listener = TcpListener::bind(&addr).await?;
    let local = listener.local_addr()?;
    let base = format!("http://{local}");

    // Announce the bound address on stderr so a CI runner / local script can read it back.
    eprintln!("bdp-ref: serving InMemScope(\"gate\") at {base}");

    let server = Server::new(InMemScope::new("gate")).with_public_base(base);
    server.serve(listener).await
}
