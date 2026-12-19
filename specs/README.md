# BDP specification — `specs/`

**Nothing outside this `specs/` directory is normative.** `specs/` is the fence for what BDP *is* — all of its syntax and semantics.

For current 0.2.3 development, start with [Protocol](src/protocol.lumen.md)
and the [Model, Core and Stdlib sources](src/packages/README.md). The
`bdp-core-0.2.3-rc6` tag preserves the RC6 contract. The single-file
build below still uses [legacy Core](src/core/core.lumen.md).

For that build, the normative specification is the generated output under **[`generated/`](generated/)**. It is deterministically generated from the authoring sources under `src/`, and CI fails on any drift. Read and cite the generated specification; the `src/` sources are the authoring form and are not read directly — to change the spec, edit the source and regenerate.

See the [authoring guide](authoring.md) for operation and type sections, generated tables and stable requirement IDs.

## Single-file build — `generated/`

- **[`generated/bdp.md`](generated/bdp.md)** — the protocol narrative: the model, the semantics, and the rules that span operations. Start here.
- **[`generated/core.md`](generated/core.md)** — the Core reference: the type system, the fixed primitives, and each operation's HTTP mapping, schema, and status codes. The JSON Schema bundle and the OpenAPI catalog sit beside it under [`generated/`](generated/).
- **[`generated/callables/`](generated/callables/)** — the callable catalogs for the standard packs (`stdlib`, `issue`, `memory`, `ops`), each an optional capability a service may advertise on top of Core.

## Reading a specification's front matter

The source tree includes proposals and experiments alongside published work.
Use three independent properties in each specification file's YAML front
matter to describe where it belongs, how settled its design is, and what
implementation evidence exists.

For example, the Issue Sync module can carry its own assessment even if
the rest of the Issue package is stable.

```yaml
---
distribution: BDP Common Packages
status: experimental
implementation: prototype
---
```

These properties describe the contents of that file. A module's assessment
does not change its parent package's status. These are authoring and
publication metadata. They do not change wire formats, resource identity,
or which documents a release includes.

### `distribution` — publication group

Use the exact distribution name below. Omit this property for a proposal
that has yet to be assigned to a distribution.

| Value | Contents |
| --- | --- |
| `BDP` | Protocol, Model, Core and Stdlib. All four version together. Protocol sits outside the package system. |
| `BDP Common Packages` | Annotation, Issue and Memory. These domain packages version independently of BDP. |
| `Beads Common` | `beads-common`, shared across Beads products. |
| `Beads OSS` | `beads-oss`, the open source product package. |

Beads Cloud defines its own packages outside these four distributions.

### `status` — design maturity

| Value | Meaning |
| --- | --- |
| `proposed` | An idea worth exploring. Feasibility may still be unknown. |
| `draft` | Design is underway. Significant questions remain open. |
| `experimental` | Detailed enough to try implementing. Expect breaking changes as we learn. |
| `candidate` | Design is complete and ready for final review and validation. |
| `stable` | Published with compatibility commitments. |
| `deprecated` | Supported for compatibility. New consumers should use the replacement where available. |
| `withdrawn` | Abandoned. No further implementation is intended. |

Release candidate numbers belong to release planning. A file can remain
a `draft` while another file in the same distribution reaches `candidate`.

A deprecated source can list its replacements under `supersededBy` as
paths relative to that file. Follow those paths for new work.

### `implementation` — evidence of support

| Value | Meaning |
| --- | --- |
| `none` | No known implementation. |
| `prototype` | An experimental implementation demonstrates feasibility. |
| `partial` | A supported implementation covers part of the required contract. |
| `complete` | At least one implementation covers the full required contract. |
| `interoperable` | Independent implementations have demonstrated that they work together against the contract. |

Assess implementation evidence independently of design maturity. A
`candidate` may still have `implementation: none`. A `draft` may already
have a complete implementation. A missing assessment in an older file
means its implementation status is unknown.

## Guidance — `guidance/`

[`guidance/`](guidance/) holds non-normative guidance notes. A note explains how to build on BDP in an area Core deliberately leaves to the deployment; it binds nobody. It is not part of the normative specification under `generated/`, and nothing in it qualifies a conformance result. Each note states in its own header which of its statements merely restate a rule already in force, which are proposals not yet landed, and which are advice.

## Changing the spec

The specification is authored under `src/` and regenerated into `generated/`. [`formats/`](formats/) holds the Markdown ↔ JSON Schema / OpenAPI conventions the generated documents follow. A hand-edit to anything under `generated/` fails CI; edit the source and regenerate.
