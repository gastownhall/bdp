# Beads Protocol (BDP)

BDP is an HTTP and JSON protocol for reading and changing **beads** and **links** across independently implemented stores. A *bead* is an addressable, versioned resource; a *link* is a typed relationship between beads. A service exposes a fixed set of primitive operations over them and advertises which it supports through discovery.

This repository — [gastownhall/bdp](https://github.com/gastownhall/bdp) — is the canonical source of truth for BDP. Any vendored copy originates here.

**Status:** Core is at **v0.2.3** (release candidate); the Core wire protocol is frozen for 0.2.3 while implementations stabilize. Unfamiliar terms are defined in the [glossary](CONTEXT.md).

## Start here

- **New to BDP — want the model and the rules?** Read **[`specs/src/bdp.md`](specs/src/bdp.md)**: the protocol narrative — identity, reads, writes, change events, authorization, and the wire rules that span operations.
- **Implementing a service?** Read the generated reference **[`specs/generated/core.md`](specs/generated/core.md)** — the type system, the fixed primitives, and each operation's HTTP mapping and schema — alongside the [`specs/`](specs/README.md) guide.
- **Using the CLI?** See **[`docs/cli-design/bdp-cli.md`](docs/cli-design/bdp-cli.md)**: the `bdp` command-line surface, a client specification over the protocol (not a separate wire profile).
- **Looking up a term?** The [glossary](CONTEXT.md).

The standard packs — `stdlib`, `issue`, `memory`, `ops` — are optional capabilities a service may advertise on top of Core, each with a reference under [`specs/generated/`](specs/generated/). Core works without the packs: a pack adds its stated responsibilities without changing Core identity or read meanings.

## What is authoritative

The references under [`specs/generated/`](specs/generated/) — Core and packs, the JSON Schema bundle, the OpenAPI catalog — are **generated** from the authoring sources in [`specs/src/`](specs/src/) (`core/core.lumen`, `packs/*.lumen`, and the authored `bdp.md`). **Read the generated references; the `.lumen` files are the authoring form and are not meant to be read directly.** Nothing under `specs/generated/` is hand-edited. [`specs/formats/`](specs/formats/) holds the Markdown ↔ JSON Schema / OpenAPI conventions those documents follow.

Earlier per-profile and type documents have been consolidated into the sources above; the retired structure is kept for history only under [`docs/history/`](docs/history/) and must not be read as current.

## Building and checking

```sh
pnpm install --frozen-lockfile
pnpm openapi:check   # regenerate the OpenAPI catalog and verify it matches the sources
pnpm test            # the full artifact, schema, markdown and boundary checks
```

Specification-artifact checks (schemas, generated projections and authored contracts agree) are distinct from endpoint-interoperability checks (behaviour exercised through public HTTP). A specification edit does not by itself qualify an implementation.
