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
inverse. The fixture supplies direct blockers. Provider computations such
as readiness and terminal `current`, writes, constraints and authorization
still need provider tests.

The independent SQLite examples exercise label-live-key with two writers,
label-key-upsert, label-remove-absent, label-new-application, comment-order,
comment-attribution, annotation-live-target and annotation-retirement.
Repeat these against a provisioned service. Compare rapid appends through
separate timeline reads with tied timestamps. Verify a denied target deletion
rolls back the target and all its Labels and Comments. A committed retirement
includes all live Labels and Comments on that target. Check that another
target keeps its own annotations. Resolve the old pin after re-add and
compare opaque revision IDs verbatim. Additional consent remains open.

For bulk labels, replay label-rename-selection and label-rename-coalesce
across an issue and a wisp. Preview, add the destination to one target,
then execute. Compare the committed counts and the retained destination
ID, revision and provenance. Deny a later update and verify full rollback.
For label-propagate-direct include a grandchild, a non-parent dependency
and an already labelled child. For label-remove-prefix give the targets
different matching names and include a literal wildcard character.
Verify label-bulk-selection by withholding permission on a later target.
Capture one dedicated operation call for each command form.

### Portable dependency tags

From the repository root with Python 3.11, PyYAML 6.0.5 and the workspace
Node dependencies installed, run the following command.

```sh
python3.11 -B scripts/domains/check-dependency-tags.py
```

An optional directory argument selects a freshly generated combined bundle.
The check derives tags from the concrete relationship names in issue.yaml
before comparing them with Issue source, reflected members and JSON Schema.
It checks matching, mismatched, unknown and absent tags. This exercises
the Issue distribution convention without adding a writable discriminator.
It makes no claim about generic union lowering or provider behavior.
