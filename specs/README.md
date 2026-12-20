# BDP specification — `specs/`

**Nothing outside this `specs/` directory is normative.** `specs/` is the fence for what BDP *is* — all of its syntax and semantics.

Read [Protocol](src/protocol.lumen.md) and the [Model, Core and Stdlib
sources](src/packages/README.md) for current 0.2.3 work. See the
[authoring guide](authoring.md) for declarations and requirements.

## Current machine-readable contracts

Use [Set 1](generated/set1/) for the current Model, Core and Stdlib contracts.
The [public verification guide](../scripts/set1/PUBLIC.md) covers the schema,
operation catalog and release gate.

## Reproducing RC6

The [RC6 tag](https://github.com/gastownhall/bdp/tree/bdp-core-0.2.3-rc6)
preserves the old source and rendered reference. Compatibility tools
use Git history. In a shallow clone run
`git fetch origin tag bdp-core-0.2.3-rc6` first. The compiled Lumen,
schema bundles, OpenAPI and catalogs outside Set 1 under [generated/](generated/)
remain inputs for existing consumers. Use the [Set 1 build](../scripts/set1/README.md)
for the working edition.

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
