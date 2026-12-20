# Annotation, Issue and Memory candidate checks

Use Python 3.11 with PyYAML and a checkout of [Lumen #119](https://github.com/donnabox/lumen/pull/119)
at `aa4f9a25e757c5e54079783f34af142636dd4501`. From the BDP root, set
`LUMEN` to the checkout's absolute path.

```sh
(cd "$LUMEN" && cargo build --locked -p lumen-parse --bin lumen -p lumen-eval --bin lumen-eval)
export PATH="$LUMEN/target/debug:$PATH" PYTHONPATH="$LUMEN/python"
python3 -B scripts/domains/check.py
python3 -B scripts/domains/test_annotation.py
```

The two parsers must agree on all five files. Binding uses the real
Model, Core and Annotation packages, and ambient names for `set`, `inverse` and the receiver `value`.
Annotation uses the former binding fixture's 0.1.0 placeholder because
the pinned loader rejects prerelease imports under ^0.1. No version is assigned for release. This check does not validate installation.

The test compares operation names, effects, paths, CLI hints, parameter
order, defaults and optionality with the older inputs. The new optional
dependency metadata parameter stays hidden. The comment operation
adds optional author and the comments add alias. Result types intentionally
change for owner writes and source-qualified dependency reads.

The evaluator runs the authored Issue and Memory records against a small
snapshot. It follows children, a two-hop replacement and its immediate
inverse. The snapshot supplies direct blockers, dependents and comment references.
Only this standalone evaluator needs a nominal Comment stub for reference
resolution because it does not load inherited records. Provider computations such
as readiness and terminal `current`, writes, constraints and authorization
still need provider tests.

The independent SQLite examples exercise label-live-key with two writers,
label-key-upsert, label-remove-absent, label-new-application, comment-order,
comment-attribution, annotation-live-target, annotation-retirement and
issue-list-computed. Repeat these against a provisioned service. Capture
one ordinary list request per caller, compare its projected fields with
point reads under the same visibility, and repeat after closing a blocker.
Exercise preview, missing cascade consent and commit with an intervening
annotation. Verify a denied deletion rolls back the entire set. Resolve
the old pin after re-add and compare opaque revision IDs verbatim.

For bulk labels, replay label-rename-selection and label-rename-coalesce
across an issue and a wisp. Preview, add the destination to one target,
then execute. Compare the committed counts and the retained destination
ID, revision and provenance. Deny a later update and verify full rollback.
For label-propagate-direct include a grandchild, a non-parent dependency
and an already labelled child. For label-remove-prefix give the targets
different matching names and include a literal wildcard character.
Verify label-bulk-selection by withholding permission on a later target.
Capture one dedicated operation call for each command form.
