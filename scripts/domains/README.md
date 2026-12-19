# Issue and Memory candidate checks

Use Python 3.11 with PyYAML and a checkout of [Lumen #119](https://github.com/donnabox/lumen/pull/119)
at `aa4f9a25e757c5e54079783f34af142636dd4501`. From the BDP root, set
`LUMEN` to the checkout's absolute path.

```sh
(cd "$LUMEN" && cargo build --locked -p lumen-parse --bin lumen -p lumen-eval --bin lumen-eval)
PATH="$LUMEN/target/debug:$PATH" PYTHONPATH="$LUMEN/python" python3 -B scripts/domains/check.py
```

The two parsers must agree on all four files. Binding uses the real
Model and Core, test-only nominal Comment and Label declarations pending
Annotation, and ambient names for `set`, `inverse` and the receiver `value`.
Draft versions are placeholders. This check does not validate installation.

The test compares operation names, effects, paths, CLI hints, parameter
order, defaults and optionality with the older inputs. The new optional
dependency metadata parameter stays hidden. Result types intentionally
change for owner writes and source-qualified dependency reads.

The evaluator runs the authored Issue and Memory records against a small
snapshot. It follows children, a two-hop replacement and its immediate
inverse. The fixture supplies direct blockers. Provider computations such
as readiness and terminal `current`, writes, constraints and authorization
still need provider tests.
