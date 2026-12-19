# Core write review

Start with [the three signatures](../../../specs/src/packages/core/core.lumen.md#writes).
The earlier [Core sketch](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/docs/design/basis/core-package.lumen.md) and [Call examples](review.md)
remain historical comparisons. Stdlib owns plural writes. The published
service and CLI have not switched to these draft contracts.

## Peer review

Brianna and Rachel reviewed `84ff4a01`. Brianna identified the difference
between private revival and a public create targeting an occupied ID. She
also caught the need to preview overlapping deletes in order. Rachel
traced local member names through package bindings and identified a
merge schema that allowed scalar inputs. The revision at `6499cf1b`
incorporates both reviews.

## Council

Three independent Codex reviews examined `6499cf1b`. The external Claude
and Gemini reviews were unavailable. All findings below concern the draft.

### Findings raised by multiple reviewers

- **High · Deletion.** Two reviewers could not derive the dependent set.
  The draft now uses the published relationship policy. Each cascade edge
  depends on both endpoints. Consent covers the edge and transitively
  dependent edges. See the cyclic [acceptance case](../../../specs/src/packages/core/core.lumen.md#acceptance-cases).
- **High · Name resolution.** Two reviewers found a rebinding hazard.
  Compare against the stored name literally. Repeating a local alias
  that differs from the stored name can select a new authority. Omit
  the name to retain the current type, or pass the stored pair.

### Findings raised by one reviewer

- **Write review · High.** Clarified direct upsert routing, preservation
  of managed values and authorization before disclosing the affected set.
  **Medium.** Oversize cascades fail before commit.
- **Transaction review · High.** Clarified tombstone decoding. The
  existing Resource envelope retains the last type name. Its null body
  is decoded as untyped. This preserves the wire schema.
- **Binding review · High.** Clarified registration checks on operation
  replacement. Protocol now treats a reference's type argument as intent.
  An explicitly enforced schema target remains a separate constraint.

## Before publication

1. Check registration metadata and root bindings against the final
   [Package draft](https://github.com/gastownhall/bdp/pull/968). Verify
   the reader preserves the distinction between intent and enforcement.
2. Exercise the [acceptance cases](../../../specs/src/packages/core/core.lumen.md#acceptance-cases)
   on a provider. Test the CLI's explicit preview flag, mixed outcomes
   and overlapping roots with the Stdlib adapter. The new DeleteResult
   differs from the published shape. Migrate existing callers explicitly.
3. Run `node docs/design/basis/check.cjs` for signature and schema
   regression coverage. Those checks do not execute provider behavior.
