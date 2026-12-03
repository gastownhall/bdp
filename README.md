# Beads Protocol (BDP)

BDP is an HTTP and JSON protocol for interacting with graphs of structured information resources. The access mechanisms are conventions over HTTP and REST that support features like provenance, revision history, and metadata.

BDP is based on Resources. As with HTTP, the representation/body of a Resource is opaque. The interpretation of the body is aided somewhat by the Content-Type (e.g., `text/html`, `image/jpeg`), but any other interpretation requires additional context.

BDP also defines a kind of resource called a *Bead*. A bead is a resource whose representation/body is nominally typed: it defines the representation's schematized properties and supports uniform mechanisms to read, filter, and update individual properties of the resource.

This repository — [gastownhall/bdp](https://github.com/gastownhall/bdp) — is the canonical source of truth for BDP. Any vendored copy originates here.

**Status:** Core is at **v0.2.3** (release candidate); the Core wire protocol is frozen for 0.2.3 while implementations stabilize.

## Start here

- **The specification.** The normative specification lives under [`specs/generated/`](specs/generated/): start with the narrative [`bdp.md`](specs/generated/bdp.md) (the model and the rules that span operations), then the Core reference [`core.md`](specs/generated/core.md) (types, primitives, HTTP mappings, and schemas), with the OpenAPI catalog and JSON Schema bundle beside it. The [`specs/`](specs/README.md) guide orients you.
- **The conformance suite.** [`conformance/`](conformance/README.md) is the wire-level, black-box gate: cases run over HTTP against a reference endpoint, and a spec change that moves a wire shape with no covering case fails CI and cannot merge. It is how "conformant" is made checkable rather than asserted.
- **An implementation to build against or run.** The [bdp-rs](https://github.com/donnabox/bdp-rs) repository holds reference implementations of the protocol: a canonical CLI BDP client, and two reference BDP services (one on Postgres, one on filesystem + GitHub + Obsidian).

The standard packs — `stdlib`, `issue`, `memory`, `ops` — are optional capabilities a service may advertise on top of Core, each with a reference under [`specs/generated/`](specs/generated/). Core works without the packs; a pack adds its stated responsibilities without changing Core identity or read meanings.

## What is authoritative

Everything BDP *is* — all of its syntax and semantics — is defined inside the [`specs/`](specs/README.md) directory. **Nothing outside `specs/` is normative.**

Within `specs/`, the normative specification is the generated output under [`specs/generated/`](specs/generated/). It is **deterministically generated** from the authoring sources under `specs/src/`, and CI fails on any drift ([`scripts/check-generated.py`](scripts/check-generated.py)) — so the generated specification and its source cannot disagree. Read and cite the generated specification; the `specs/src/` sources are the authoring form and are not meant to be read directly. Nothing under `specs/generated/` is hand-edited: to change the specification, edit the source and regenerate.

## Building and checking

```sh
pnpm install --frozen-lockfile
python3 scripts/check-generated.py   # regenerate specs/generated and fail on any drift
pnpm test                            # the full artifact, schema, markdown and boundary checks
```

Specification-artifact checks (schemas, generated projections and authored contracts agree) are distinct from endpoint-interoperability checks (behaviour exercised through public HTTP). A specification edit does not by itself qualify an implementation.
