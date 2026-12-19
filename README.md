# Beads Protocol (BDP)

BDP is an HTTP and JSON protocol for interacting with graphs of structured information. The access mechanisms are conventions over HTTP and REST that support features like provenance, revision history, and metadata.

BDP is based on Resources. As with HTTP, the representation/body of a Resource is opaque. The interpretation of the body is aided somewhat by the Content-Type (e.g., `text/html`, `image/jpeg`), but any other interpretation requires additional context.

BDP also defines a kind of resource called a *Bead*. A bead is a resource whose representation/body is nominally typed: it defines the representation's schematized properties and supports uniform mechanisms to read, filter, and update individual properties of the resource.

This repository — [gastownhall/bdp](https://github.com/gastownhall/bdp) — is the canonical source of truth for BDP. Any vendored copy originates here.

**BDP 0.2.3** · Use [Protocol](specs/src/protocol.lumen.md) and
[Model, Core and Stdlib](specs/src/packages/README.md) for current work.
Use the [RC6 tag](https://github.com/gastownhall/bdp/tree/bdp-core-0.2.3-rc6)
for frozen RC6 behavior.

## Start here

- **Legacy single-file build.** Its generated specification lives under [`specs/generated/`](specs/generated/): start with the narrative [`bdp.md`](specs/generated/bdp.md) (the model and the rules that span operations), then the Core reference [`core.md`](specs/generated/core.md) (types, primitives, HTTP mappings, and schemas), with the OpenAPI catalog and JSON Schema bundle beside it. The [`specs/`](specs/README.md) guide orients you.
- **The conformance suite.** [`conformance/`](conformance/README.md) is the wire-level, black-box gate: cases run over HTTP against a reference endpoint, and a spec change that moves a wire shape with no covering case fails CI and cannot merge. It is how "conformant" is made checkable rather than asserted.
- **Reference implementations.** The [bdp-rs](https://github.com/donnabox/bdp-rs) repository holds reference implementations of the protocol: a canonical CLI BDP client, and two reference BDP services (one on Postgres, one on filesystem + GitHub + Obsidian). These implementations are INFORMATIVE and not NORMATIVE. When they disagree, the spec and conformance suite in this repo are authoritative. Feel free to file GitHub issues noting discrepancies between the implementation and the spec. Spec bugs should be filed in this repo.

Current HTTP conventions live in [Protocol](specs/src/protocol.lumen.md).

BDP also specifies a number of schemas, operations, and channels that provide useful domain-specific capabilities that are organized into profiles. Profiles do not specify ANY protocol specifics. They are just applications on top of the core protocol.

Support for these profiles is optional, but likely of use:

- **`stdlib`** — a set of operations that are useful across multiple domains.
- **`issue`** — BDP projections of task-management types and operations that are implemented by the beads open source project.
- **`memory`** — a set of foundational types and operations for including memories in a BDP graph.
- **`ops`** — a set of utility operations useful to do operational work with a scope.

/// todo: the profile names should link to their specs, but no reader-facing per-profile reference exists yet (only the generated callables/schema JSON, which aren't it). Proper fix is to generate a per-profile markdown reference (deferred, structural). Also need the public "beads" project URL for `issue` (donnabox/beads or gastownhall/beads?).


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
