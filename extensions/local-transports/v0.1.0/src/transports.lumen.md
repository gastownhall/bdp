# Local BDP transports

**Proposed target 0.1.0 · Unreleased**

The examples and implementation notes before [Channel contract](#channel-contract) are informative.

Use `--scope` to select a private provider or attach to a Unix socket. Quote the entire scope so the CLI receives a single argument.

| Scope | Action | Wire |
|---|---|---|
| `pipe:/absolute/program --flag1 do it` | Launch a provider on a dedicated bidirectional channel | HTTP/2 |
| `stdio:/absolute/program --flag1 do it` | Launch a provider on stdin and stdout | HTTP/2 |
| `uds:/absolute/path/to/socket` | Attach to a service that already listens at this path | HTTP/1.1 |

`pipe:` carries HTTP independently of the child’s standard streams. It never falls back to `stdio:`. The name describes one logical channel. The reference implementation currently supports `pipe:` and `uds:` on Unix only. Replace the prototype prefix `usp:` with `pipe:` in saved commands.

The proposed Windows mapping uses two anonymous pipes, one per direction. The launcher passes only the child’s read and write ends for this channel through an explicit handle inheritance list. This mapping is unimplemented.

Prefer `pipe:` for a local extension that may print messages. The CLI forwards the child's stdout to stderr so the parent's JSON remains clean. The child inherits stdin and stderr. With stdio, reserve stdout for HTTP and write diagnostics to stderr.

## Try it

Build the reference CLI. The first two calls use the same binary as client and provider. The third uses the stdio alternative.

```sh
cargo build --locked -p bdp-cli
bdp="$PWD/target/debug/bdp"
"$bdp" --scope "pipe:'$bdp' serve --rc7" service
"$bdp" --scope "pipe:'$bdp' serve --rc7" list --output-mode json
"$bdp" --scope "stdio:'$bdp' serve --stdio --rc7" show sys/capabilities --output-mode json
```

The client starts one child for the entire command. The provider defaults to a fresh in-memory store. To keep data across invocations, pass an explicit backend to the child.

```sh
store=$(mktemp -d)
scope="pipe:'$bdp' --scope 'rust:fs:$store' serve"
"$bdp" --scope "$scope" core put note-1 --type issue/task --authority pkg:test --body '{"n":77}'
"$bdp" --scope "$scope" core show note-1 --output-mode json
```

To use a separately managed service, supply its socket path directly.

```sh
"$bdp" --scope uds:/run/user/1000/bdp.sock service
```

## Activation and trust

Only explicit scope selection or a trusted personal registration activates a local transport. They conflict with `--store`. Executable specifications use shell-style quoting for individual words. The launcher performs no shell expansion, substitution, pipeline processing or PATH lookup. It clears the child's environment and inherits the working directory. Run only trusted executables. The program runs with the caller's privileges. Keep secrets out of arguments. Never accept an inherited descriptor as a named destination.

On Unix the `pipe:` launcher creates a fresh connected socket pair, makes the child endpoint inheritable only in the forked child and tells it the descriptor number through `BDP_USP_FD`. There is no listening socket or rendezvous. The reference `serve` command automatically detects this variable, rejects conflicting listener flags and checks the descriptor. Other implementations should adopt the connected stream and mark it close-on-exec before spawning descendants. There is no user-facing FD option.

For UDS, the owner of the listener controls directory permissions, access and cleanup. The reference client uses a Unix socket exclusively. It refuses redirects and does not use HTTP proxies or fall back to TCP.

## Embed in Rust

In a Tokio runtime with process, I/O and time support, use the same `RemoteScope` implementation of `BdpScope` for each channel.

```rust
use bdp_protocol::{BdpScope, RemoteScope};
use tokio::process::Command;

#[cfg(unix)]
async fn read(program: &std::path::Path) -> Result<(), bdp_primitives::BdpError> {
    let mut child = Command::new(program);
    child.env_clear().args(["serve", "--rc7"]);
    let scope = RemoteScope::connect_usp(child).await?;
    println!("{:?}", scope.capabilities());
    scope.close().await
}
```

| Client | Server |
|---|---|
| `RemoteScope::connect_usp(command)` | `Server::new(backend).serve_usp()` |
| `RemoteScope::connect_stdio(command)` | `Server::new(backend).serve_stdio()` |
| `RemoteScope::connect_uds(path)` | `Server::new(backend).serve_uds(listener)` |

Library callers control argv, environment and standard streams. Child transports use prior-knowledge HTTP/2 with concurrent streams. The existing binding buffers complete bodies. Discovery has a 30-second deadline for child transports. Use `close().await` to wait for the child and check its exit status. Dropping the scope starts best-effort cleanup. The supervisor allows two seconds for exit after closing the write half, then kills the direct child. No failed request is replayed on a new process.

The logical authorities `http://usp.invalid`, `http://stdio.invalid` and `http://uds.invalid` are placeholders for HTTP requests and self-links. They cannot identify a durable scope or credential audience. Do not resolve them over the network. This reference extension makes no normative protocol changes.

Run `cargo test --locked -p bdp-cli --test stdio` for local transport coverage.

## Channel contract

The proposed client and service roles opt in per channel. The CLI and Rust
examples above are informative. On pipe and stdio the peers use HTTP/2 prior
knowledge on a single connected stream. Reserve stdout for frames only on
stdio. On pipe the receiver ignores stdout for framing. On UDS the peers use
HTTP/1.1 over the selected socket. Use the logical HTTP origins above for
the request authority (Host on HTTP/1.1) and scheme. Preserve the mount
when resolving relative links. Only follow links inside the selected origin
and mount on the same channel. Reject a change of channel or authority.

Channel selection alone grants no provider trust. The [authn private Call rules](../../../packages/authn/v0.1.0/src/authn.lumen.md#destination-and-private-values) exclude attached sockets and require isolation of private input and diagnostics.

End of stream before a complete response fails the affected request.
Never reconnect or retry implicitly. Bound startup and shutdown, close owned
handles, and terminate and reap owned children on timeout. Cancellation of
one HTTP/2 stream leaves unrelated streams usable. An attached service
remains owned by its operator.
