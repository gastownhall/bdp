# Where constraints belong

A proposed successor to the RC6 contract. The [source patch](reference-graph.patch)
edits the actual literate Model, Core, Stdlib, Issue and Memory sources and
leaves only aliases in Stdlib Proposed. It can be reviewed and compiled
without changing the release branch. The frozen pipeline remains on its
own schema and authority.

## Can I check one value by itself?

A BeadSchema describes one value. Keep compact numeric bounds and array
constraints. For a local predicate, check the base and then evaluate a
BeadExpression against the value. Here is the expanded form of
`integer where value > 0`.

```yaml
kind: constrained
base: {kind: scalar, of: integer}
predicate:
  kind: compare
  op: gt
  left: {kind: value}
  right: {kind: literal, value: 0}
```

A record field literally named `value` uses `{kind: field, path: [value]}`.
A local predicate cannot read another bead. A set of references checks
distinct stored addresses, including revisions. An array can retain two
copies of the same address at different positions.

## Which other instances matter?

BeadType carries constraints over the live instances of that type and
its refinements in one scope. For Issue's abstract Dependency the
descriptor fragment is

```yaml
constraints:
  - kind: unique
    fields: [source, target]
  - kind: acyclic
    from: source
    to: target
    types:
      - {type: Blocks}
      - {type: ConditionalBlocks}
      - {type: ParentChild}
```

An A → B block and B → C parent link prevent C → A conditional blocking.
A wait from C to A remains legal. A wait from A to B would violate the
shared pair key. Adding a new subtype requires an explicit decision
about membership in the cycle check. Keys do not generate IDs.

With `{kind: acyclic, to: parent}` the owner is the implicit source.
This also works for an optional parent with no parent at the root.
The explicit two-field form checks a projection through connection
beads. A raw walk visits the connection bead and then its target.
Cycle detection sees a single arc between the two participants.

| Memory type | Key | Projection checked for cycles |
| --- | --- | --- |
| References | None | None |
| SupersededBy | source | source → target |
| Requires | None | None |
| Subrequirement | target | source → target |

Thus two replacements for one old Memory conflict. Two parents for one
Subrequirement child conflict. Check keys and cycles using normalized
scope and ID even when the addresses select different revisions.
The experiment permits resolvable local pins for graph checks. The
[storage prototype](storage.md) can initially refuse those declarations.
Foreign edges can be read as data. Cross-store acyclicity is outside
this model. Declaring an accurate target type still requires Ref.to.

The first draft covers required scalar and reference keys and a restricted
class of graphs. Self-exclusion on an otherwise cyclic References graph,
at least one Memory endpoint, symmetric edges and arbitrary computed paths
still need separate rules. Do not infer acyclicity from a ref field.
A surviving owner can dangle by default. An explicit cascade on an
unpinned local reference retires the owner, leaving sibling targets alive.
The broader detach and restrict designs remain exploratory.

## Reproduce the draft

Use the RC6 Set 1 dependencies (Lumen 93fb35fb, PyYAML 6.0.5, Node with
Ajv 8). From the BDP root with the base commit available locally, run

```sh
export PYTHONPATH="$LUMEN/python"
out=$(mktemp -d)
python3.11 -B docs/design/reference-graph/experiment.py "$out/a"
python3.11 -B docs/design/reference-graph/experiment.py "$out/b"
diff -qr "$out/a" "$out/b"
python3.11 -B docs/design/reference-graph/examples.py
```

The script extracts 57f0fbefa703bc54e99109b379be9ee2859a0dbf, checks
and applies the patch in each new output directory, and binds Model,
Core and Stdlib. Read the resulting `specs/src/packages` alongside the
three YAML files, schema, operation index and dependency graphs.
Experimental URNs and a digest of the base and patch separate these
outputs from RC6. The compiler retains the baseline version field.
Never install the experiment as a released 0.2.3 package.

The checks parse Issue and Memory separately. Their proposed constraint
fragments are examples, pending authoring syntax and automatic lowering.
The generated schemas validate descriptor shape. The [test oracle](constraints.cjs)
checks reference keys and cycles on pre-resolved inputs. It does not
implement installation, concurrent enforcement, a predicate evaluator
or a live provider. Changing via and GraphEdge requires versioned client
support even though the operation names are unchanged.
